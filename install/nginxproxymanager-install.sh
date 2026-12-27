#!/usr/bin/env bash

# Copyright (c) 2021-2026 community-scripts ORG
# Author: tteck (tteckster) | Co-Author: CrazyWolf13
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://nginxproxymanager.com/ | Github: https://github.com/NginxProxyManager/nginx-proxy-manager

source "${PXS_ROOT:?}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func lxc/install.func
_cs_source_func lib/forge.func
color
verb_ip6
catch_errors
setting_up_container
network_check
update_os
umask 022

msg_info "Installing Dependencies"
$STD apt install -y \
  apache2-utils \
  logrotate \
  build-essential \
  git \
  libpcre2-dev \
  libssl-dev \
  zlib1g-dev \
  certbot \
  python3-certbot-dns-cloudflare \
  util-linux \
  openssl \
  xz-utils \
  python3 \
  python3-dev \
  python3-venv \
  python3-cffi
msg_ok "Installed Dependencies"

msg_info "Setting up Certbot"
$STD python3 -m venv --system-site-packages /opt/certbot
sed '1c#!/opt/certbot/bin/python3' /usr/bin/certbot >/opt/certbot/bin/certbot
chmod 755 /opt/certbot/bin/certbot
ln -sf /opt/certbot/bin/certbot /usr/local/bin/certbot
msg_ok "Set up Certbot"

OPENRESTY_VERSION="1.31.9.1"
pxs_unpack "https://openresty.org/download/openresty-1.31.9.1.tar.gz" /opt/openresty || exit 115

msg_info "Building OpenResty"
cd /opt/openresty || exit 1
$STD ./configure \
  --with-http_v2_module \
  --with-http_realip_module \
  --with-http_stub_status_module \
  --with-http_ssl_module \
  --with-http_sub_module \
  --with-http_auth_request_module \
  --with-pcre-jit \
  --with-stream \
  --with-stream_ssl_module
$STD make -j"$(nproc)"
$STD make install
echo "${OPENRESTY_VERSION}" >~/.openresty
cd /opt || exit 1
rm -rf /opt/openresty

cat <<'EOF' >/lib/systemd/system/openresty.service
[Unit]
Description=The OpenResty Application Platform
After=syslog.target network-online.target remote-fs.target nss-lookup.target
Wants=network-online.target

[Service]
Type=simple
ExecStartPre=-/bin/mkdir -p /tmp/nginx/body /run/nginx
ExecStartPre=/usr/local/openresty/nginx/sbin/nginx -t
ExecStart=/usr/local/openresty/nginx/sbin/nginx -g 'daemon off;'

[Install]
WantedBy=multi-user.target
EOF
msg_ok "Built OpenResty"

arch=$(arch_resolve x64 arm64) || exit 115
pxs_unpack "https://nodejs.org/dist/v22.24.0/node-v22.24.0-linux-$arch.tar.xz" /opt/node || exit 115
pxs_unpack "https://registry.npmjs.org/yarn/-/yarn-1.22.22.tgz" /opt/yarn || exit 115
pxs_selection || exit 115
if [[ $PXS_VERSION == 2.17.1 ]]; then
  pxs_unpack "https://codeload.github.com/NginxProxyManager/nginx-proxy-manager/tar.gz/refs/tags/v2.17.1" /opt/nginxproxymanager || exit 115
else
  pxs_fresh /opt/nginxproxymanager "$PXS_VERSION" "$PXS_PIN" || exit 115
fi
RELEASE=$PXS_VERSION

msg_info "Setting up Environment"
ln -sf /usr/bin/python3 /usr/bin/python
ln -sf /usr/local/openresty/nginx/sbin/nginx /usr/sbin/nginx
ln -sf /usr/local/openresty/nginx/ /etc/nginx
sed -i "0,/\"version\": \"[^\"]*\"/s|\"version\": \"[^\"]*\"|\"version\": \"$RELEASE\"|" /opt/nginxproxymanager/backend/package.json
sed -i "0,/\"version\": \"[^\"]*\"/s|\"version\": \"[^\"]*\"|\"version\": \"$RELEASE\"|" /opt/nginxproxymanager/frontend/package.json
sed -i 's+^daemon+#daemon+g' /opt/nginxproxymanager/docker/rootfs/etc/nginx/nginx.conf
NGINX_CONFS=$(find /opt/nginxproxymanager -type f -name "*.conf")
for NGINX_CONF in $NGINX_CONFS; do
  sed -i 's+include conf.d+include /etc/nginx/conf.d+g' "$NGINX_CONF"
done

mkdir -p /var/www/html /etc/nginx/logs
cp -r /opt/nginxproxymanager/docker/rootfs/var/www/html/* /var/www/html/
cp -r /opt/nginxproxymanager/docker/rootfs/etc/nginx/* /etc/nginx/
cp /opt/nginxproxymanager/docker/rootfs/etc/letsencrypt.ini /etc/letsencrypt.ini
cp /opt/nginxproxymanager/docker/rootfs/etc/logrotate.d/nginx-proxy-manager /etc/logrotate.d/nginx-proxy-manager
ln -sf /etc/nginx/nginx.conf /etc/nginx/conf/nginx.conf
rm -f /etc/nginx/conf.d/dev.conf
peer=$(openssl rand -hex 32) || exit 115
install -m 600 /dev/null /etc/npm.env
printf 'NPM_PEER_SECRET=%s\n' "$peer" >/etc/npm.env
install -m 600 /dev/null /etc/nginx/conf.d/production.conf
sed "s/{{NPM_ADMIN_PORT}}/81/g;s/{{NPM_PEER_SECRET}}/$peer/g" \
  /etc/nginx/conf.d/production.conf.template >/etc/nginx/conf.d/production.conf
unset peer

mkdir -p /tmp/nginx/body \
  /run/nginx \
  /data/nginx \
  /data/custom_ssl \
  /data/logs \
  /data/access \
  /data/nginx/default_host \
  /data/nginx/default_www \
  /data/nginx/proxy_host \
  /data/nginx/redirection_host \
  /data/nginx/stream \
  /data/nginx/dead_host \
  /data/nginx/temp \
  /var/lib/nginx/cache/public \
  /var/lib/nginx/cache/private \
  /var/cache/nginx/proxy_temp

chown -R www-data:www-data /var/cache/nginx /tmp/nginx /var/lib/nginx/cache

echo resolver "$(awk 'BEGIN{ORS=" "} $1=="nameserver" {print ($2 ~ ":")? "["$2"]": $2}' /etc/resolv.conf);" >/etc/nginx/conf.d/include/resolvers.conf

if [ ! -f /data/nginx/dummycert.pem ] || [ ! -f /data/nginx/dummykey.pem ]; then
  $STD openssl req -new -newkey rsa:2048 -days 3650 -nodes -x509 -subj "/O=Nginx Proxy Manager/OU=Dummy Certificate/CN=localhost" -keyout /data/nginx/dummykey.pem -out /data/nginx/dummycert.pem
fi

mkdir -p /app/frontend/images
cp -r /opt/nginxproxymanager/backend/* /app
msg_ok "Set up Environment"

msg_info "Building Frontend"
useradd --system --user-group --no-create-home --shell /usr/sbin/nologin npm-build
build_home=$(mktemp -d /var/tmp/npm-build.XXXXXXXXXX)
chown -R npm-build: "$build_home" /opt/nginxproxymanager/frontend /app
build_node() {
  runuser -u npm-build -- env HOME="$build_home" PATH=/opt/node/bin:/usr/bin:/bin \
    YARN_DISABLE_SELF_UPDATE_CHECK=true NODE_OPTIONS=--max_old_space_size=2048 node "$@"
}
install_packages() {
  build_node /opt/yarn/bin/yarn.js install --frozen-lockfile --ignore-scripts \
    --non-interactive --no-progress --network-timeout 600000
}
cd /opt/nginxproxymanager/frontend || exit 1
install_packages || exit 115
build_node /opt/yarn/bin/yarn.js locale-compile || exit 115
build_node /opt/yarn/bin/yarn.js build || exit 115
cp -r /opt/nginxproxymanager/frontend/dist/* /app/frontend
cp -r /opt/nginxproxymanager/frontend/public/images/* /app/frontend/images
msg_ok "Built Frontend"

msg_info "Initializing Backend"
rm -rf /app/config/default.json
if [ ! -f /app/config/production.json ]; then
  cat <<'EOF' >/app/config/production.json
{
  "database": {
    "engine": "knex-native",
    "knex": {
      "client": "better-sqlite3",
      "connection": {
        "filename": "/data/database.sqlite"
      },
      "useNullAsDefault": true
    }
  }
}
EOF
fi
cd /app || exit 1
install_packages || exit 115
for module in better-sqlite3 sqlite3; do
  (
    cd "/app/node_modules/$module" || exit 1
    build_node /opt/node/lib/node_modules/npm/node_modules/node-gyp/bin/node-gyp.js rebuild --nodedir=/opt/node
  ) || exit 115
done
build_node -e 'require("better-sqlite3")(":memory:").close(); require("sqlite3"); require("bcrypt")' || exit 115
userdel npm-build
chown -R root:root /app
chmod -R a+rX /app/frontend
rm -rf -- "$build_home" /opt/nginxproxymanager
sed -i 's/app.listen(3000, ()/app.listen(3000, "127.0.0.1", ()/' /app/index.js
sed -i 's|^import gravatar from "gravatar";|const gravatar = { url: () => "/images/default-avatar.jpg" };|' /app/internal/user.js
grep -Fq 'app.listen(3000, "127.0.0.1"' /app/index.js || exit 115
grep -Fq 'const gravatar = ' /app/internal/user.js || exit 115
msg_ok "Initialized Backend"

msg_info "Creating Service"
if ! CERTBOT_VER=$(/opt/certbot/bin/certbot --version 2>&1 | awk '/^certbot [0-9]/{print $2; exit}') || [[ ! "$CERTBOT_VER" =~ ^[0-9]+(\.[0-9]+)*$ ]]; then
  msg_error "Unable to determine Certbot version"
  exit 1
fi
cat <<EOF >/lib/systemd/system/npm.service
[Unit]
Description=Nginx Proxy Manager
After=network.target
Wants=openresty.service

[Service]
Type=simple
Environment=NODE_ENV=production
EnvironmentFile=/etc/npm.env
Environment=IP_RANGES_FETCH_ENABLED=false
Environment=PATH=/opt/node/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
Environment=CERTBOT_VERSION=${CERTBOT_VER}
ExecStartPre=-mkdir -p /tmp/nginx/body /data/letsencrypt-acme-challenge
ExecStart=/opt/node/bin/node index.js --abort_on_uncaught_exception --max_old_space_size=250
WorkingDirectory=/app
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
msg_ok "Created Service"

msg_info "Starting Services"
sed -i 's/user npm/user www-data/g' /usr/local/openresty/nginx/conf/nginx.conf
sed -r -i 's/^([[:space:]]*)su npm npm/\1#su npm npm/g;' /etc/logrotate.d/nginx-proxy-manager
systemctl daemon-reload
systemctl enable -q --now openresty
systemctl enable -q --now npm
curl -qfsS --retry 12 --retry-delay 3 --retry-connrefused --max-time 5 http://127.0.0.1:81/api/ >/dev/null || exit 115
msg_ok "Started Services"

motd_ssh
customize
cleanup_lxc
