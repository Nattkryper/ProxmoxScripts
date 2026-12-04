#!/usr/bin/env bash
set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive
[[ $(dpkg --print-architecture) == amd64 && $(cut -d. -f1 /etc/debian_version) == 13 ]]
for path in /data /opt/npm-native /etc/npm-native.env /etc/nginx/nginx.conf; do
  if [[ -e $path || -L $path ]]; then
    printf '%s\n' 'Nginx Proxy Manager requires a fresh Debian 13 guest.' >&2
    exit 1
  fi
done

# Prevent Debian package hooks from starting a default website or certificate timer.
systemctl mask nginx.service certbot.timer
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates curl git xz-utils openssl build-essential \
  python3 nginx libnginx-mod-stream certbot logrotate

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
curl -fsSLo node.tar.xz https://nodejs.org/dist/v24.23.0/node-v24.23.0-linux-x64.tar.xz
echo '2fc22187ff0f84142061112bb34fa8e1f5161172f0735b8aa98ba45917fa2369  node.tar.xz' | sha256sum -c -
curl -fsSLo yarn.tgz https://registry.npmjs.org/yarn/-/yarn-1.22.22.tgz
[[ $(openssl dgst -sha512 -binary yarn.tgz | base64 -w0) == 'prL3kGtyG7o9Z9Sv8IPfBNrWTDmXB4Qbes8A9rEzt6wkJV8mUvoirjU0Mp3GGAU06Y0XQyA3/2/RQFVuK7MTfg==' ]]
install -d /opt/npm-native/{node,yarn}
tar xf node.tar.xz --strip-components=1 -C /opt/npm-native/node
tar xf yarn.tgz --strip-components=1 -C /opt/npm-native/yarn

useradd --system --user-group --no-create-home --home-dir /data --shell /usr/sbin/nologin npm-native
useradd --system --user-group --no-create-home --home-dir "$tmp/build" --shell /usr/sbin/nologin npm-build
chmod 0711 "$tmp"
install -d -m 0700 -o npm-build -g npm-build "$tmp/build"
as_builder() {
  runuser -u npm-build -- env HOME="$tmp/build" PATH="/opt/npm-native/node/bin:$PATH" \
    npm_config_nodedir=/opt/npm-native/node "$@"
}
as_builder git clone --depth 1 --branch v2.17.1 https://github.com/NginxProxyManager/nginx-proxy-manager.git "$tmp/build/source"
source_dir="$tmp/build/source"
[[ $(git -c safe.directory="$source_dir" -C "$source_dir" rev-parse HEAD) == 89c43f564422a78bd0732046b636cbcd5e566b03 ]]
for component in backend frontend; do
  cd "$source_dir/$component"
  # Use the npm origin for the same tarball paths. The upstream lock digests are preserved.
  as_builder sed -i 's|https://registry.yarnpkg.com/|https://registry.npmjs.org/|g' yarn.lock
  as_builder node /opt/npm-native/yarn/bin/yarn.js install --frozen-lockfile --non-interactive
done
as_builder node /opt/npm-native/yarn/bin/yarn.js locale-compile
as_builder node /opt/npm-native/yarn/bin/yarn.js build
cd /opt/npm-native
cp -R "$source_dir/backend" .
cp -R "$source_dir/frontend/dist" ./frontend

# Keep the API private. Only the setup wizard creates credentials on this variant.
grep -Fq 'app.listen(3000, ()' backend/index.js
sed -i "s/app.listen(3000, /app.listen(3000, '127.0.0.1', /" backend/index.js
sed -i '/Creating a new user:.*initialAdminPassword/d' backend/setup.js
sed -i 's|logrotate /etc/logrotate.d/nginx-proxy-manager|logrotate -s /data/logrotate.status /etc/npm-native-logrotate.conf|' backend/setup.js

install -d -m 0700 -o npm-native -g npm-native /data /data/logs /etc/letsencrypt
install -d -m 0700 -o npm-native -g npm-native /data/{access,custom_ssl,letsencrypt-acme-challenge} \
  /data/nginx/{default_host,default_www,proxy_host,redirection_host,dead_host,stream,temp,custom}
chown -R npm-native:npm-native /var/lib/nginx
install -d -m 0700 -o npm-native -g npm-native /var/lib/nginx/{body,cache/public,cache/private}

config="$source_dir/docker/rootfs/etc/nginx"
sed -e '/^user npm;$/d' \
  -e 's|/etc/nginx/modules/\*.conf|/etc/nginx/modules-enabled/*.conf|' \
  -e 's|/tmp/nginx/body|/var/lib/nginx/body|' \
  -e '/^[[:space:]]*set_real_ip_from /d' -e '/include conf.d\/include\/ip_ranges/d' \
  "$config/nginx.conf" >/etc/nginx/nginx.conf
cp -R "$config/conf.d/include" /etc/nginx/conf.d/
install -m 0644 "$config/conf.d/default.conf" /etc/nginx/conf.d/npm-default.conf
python3 - "$config/conf.d/production.conf.template" <<'PY'
import os
import secrets
import sys
from pathlib import Path

secret = secrets.token_hex(32)
template = Path(sys.argv[1]).read_text()
template = template.replace("listen {{NPM_ADMIN_PORT}} default;", "listen 127.0.0.1:81;")
template = template.replace("listen [::]:{{NPM_ADMIN_PORT}} default;", "")
template = template.replace("{{NPM_PEER_SECRET}}", secret).replace("/app/frontend", "/opt/npm-native/frontend")
assert "{{NPM_" not in template
os.umask(0o077)
Path("/etc/nginx/conf.d/npm-admin.conf").write_text(template)
Path("/etc/npm-native.env").write_text(f"NPM_PEER_SECRET={secret}\n")
PY
chgrp npm-native /etc/nginx/conf.d/npm-admin.conf
chmod 0640 /etc/nginx/conf.d/npm-admin.conf

cat >/etc/npm-native-logrotate.conf <<'ROTATE'
/data/logs/*.log {
    size 10M
    rotate 4
    missingok
    notifempty
    copytruncate
    compress
}
ROTATE
cat >/etc/systemd/system/npm-native-nginx.service <<'UNIT'
[Unit]
Description=Nginx Proxy Manager frontend and proxy
After=network.target

[Service]
User=npm-native
Group=npm-native
RuntimeDirectory=nginx
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=yes
UMask=0077
ExecStartPre=/usr/sbin/nginx -t
ExecStart=/usr/sbin/nginx
Restart=on-failure

[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/systemd/system/npm-native.service <<'UNIT'
[Unit]
Description=Nginx Proxy Manager backend
Requires=npm-native-nginx.service
After=npm-native-nginx.service

[Service]
User=npm-native
Group=npm-native
WorkingDirectory=/opt/npm-native/backend
EnvironmentFile=/etc/npm-native.env
Environment=NODE_ENV=production
Environment=IP_RANGES_FETCH_ENABLED=false
UnsetEnvironment=INITIAL_ADMIN_EMAIL INITIAL_ADMIN_PASSWORD DB_MYSQL_HOST DB_POSTGRES_HOST
NoNewPrivileges=yes
UMask=0077
ExecStart=/opt/npm-native/node/bin/node /opt/npm-native/backend/index.js
Restart=on-failure

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
printf '%s\n' nginx-proxy-manager-native-sqlite | install -m 0644 /dev/stdin /etc/proxmoxscripts-app
