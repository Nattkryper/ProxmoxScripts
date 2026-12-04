#!/usr/bin/env bash
set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates git curl build-essential python3 openssl xz-utils libsystemd-dev
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
curl -fsSLo node.tar.xz https://nodejs.org/dist/v24.23.0/node-v24.23.0-linux-x64.tar.xz
echo '2fc22187ff0f84142061112bb34fa8e1f5161172f0735b8aa98ba45917fa2369  node.tar.xz' | sha256sum -c -
install -d /opt/zigbee-node /opt/zigbee-pnpm
tar xf node.tar.xz --strip-components=1 -C /opt/zigbee-node
curl -fsSLo pnpm.tgz https://registry.npmjs.org/pnpm/-/pnpm-11.26.0.tgz
[[ $(openssl dgst -sha512 -binary pnpm.tgz | base64 -w0) == '/A4r+JC5+YNhHxq2jAY3vOkUOQZTaZ+DwaeLAF7SXyyB53kgyP2O7i7PC1iyjNywCoTZf2m898VrLzRHECOGZA==' ]]
tar xf pnpm.tgz --strip-components=1 -C /opt/zigbee-pnpm
ln -s /opt/zigbee-pnpm/bin/pnpm.mjs /opt/zigbee-node/bin/pnpm
useradd --system --user-group --create-home --home-dir /var/lib/zigbee2mqtt --shell /usr/sbin/nologin zigbee2mqtt
chmod 0700 /var/lib/zigbee2mqtt
install -d -o zigbee2mqtt -g zigbee2mqtt /opt/zigbee2mqtt
cd /opt/zigbee2mqtt
as_app() { runuser -u zigbee2mqtt -- env HOME=/var/lib/zigbee2mqtt PATH="/opt/zigbee-node/bin:$PATH" "$@"; }
as_app git clone --depth 1 --branch 2.14.4 https://github.com/Koenkk/zigbee2mqtt.git .
[[ $(as_app git rev-parse HEAD) == 11eb3b11ecf942e1668ffefa250dc039734e30c6 ]]
as_app pnpm install --frozen-lockfile
as_app pnpm run build
chown -R root:root /opt/zigbee2mqtt
# Upstream compares its compiled hash with Git at startup.
as_app git config --global --add safe.directory /opt/zigbee2mqtt
install -o zigbee2mqtt -g zigbee2mqtt -m 0600 data/configuration.example.yaml /var/lib/zigbee2mqtt/configuration.yaml
cat >/etc/systemd/system/zigbee2mqtt.service <<'UNIT'
[Unit]
Description=Zigbee2MQTT
Wants=network-online.target
After=network-online.target
[Service]
User=zigbee2mqtt
Group=zigbee2mqtt
WorkingDirectory=/opt/zigbee2mqtt
Environment=ZIGBEE2MQTT_DATA=/var/lib/zigbee2mqtt
Environment=PATH=/opt/zigbee-node/bin:/usr/bin:/bin
ExecStart=/opt/zigbee-node/bin/node /opt/zigbee2mqtt/index.js
UMask=0077
NoNewPrivileges=yes
ProtectSystem=full
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
printf '%s\n' zigbee2mqtt-native | install -m 0644 /dev/stdin /etc/proxmoxscripts-app
