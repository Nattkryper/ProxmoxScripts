#!/usr/bin/env bash

# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://www.zigbee2mqtt.io/ | Github: https://github.com/Koenkk/zigbee2mqtt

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

setup_deb_based() {
  msg_info "Installing Dependencies"
  $STD apt-get install -y build-essential git python3 xz-utils util-linux
  msg_ok "Installed Dependencies"

  local arch
  arch=$(arch_resolve x64 arm64) || exit 115
  pxs_unpack "https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-$arch.tar.xz" /opt/node || exit 115
  pxs_unpack "https://registry.npmjs.org/pnpm/-/pnpm-11.26.0.tgz" /opt/pnpm || exit 115
  pxs_selection || exit 115
  if [[ $PXS_VERSION == 2.14.4 ]]; then
    pxs_unpack "https://codeload.github.com/Koenkk/zigbee2mqtt/tar.gz/refs/tags/2.14.4" /opt/zigbee2mqtt || exit 115
  else
    pxs_fresh /opt/zigbee2mqtt "$PXS_VERSION" "$PXS_PIN" || exit 115
  fi

  msg_info "Setting up Zigbee2MQTT"
  useradd --system --user-group --home-dir /var/lib/zigbee2mqtt --create-home \
    --groups dialout --shell /usr/sbin/nologin zigbee2mqtt
  useradd --system --user-group --no-create-home --shell /usr/sbin/nologin z2m-build
  cd /opt/zigbee2mqtt || exit 115
  mkdir .build-home
  chown -R z2m-build: /opt/zigbee2mqtt
  # The distribution's lockfile and pnpm-workspace.yaml select native builds.
  local -a build=(runuser -u z2m-build -- env HOME=/opt/zigbee2mqtt/.build-home
    PATH=/opt/node/bin:/opt/pnpm/bin:/usr/bin:/bin CI=true NO_UPDATE_NOTIFIER=1
    npm_config_nodedir=/opt/node node /opt/pnpm/bin/pnpm.mjs)
  "${build[@]}" install --frozen-lockfile || exit 115
  "${build[@]}" run build || exit 115
  [[ -s dist/.hash && -s dist/controller.js ]] || exit 115
  userdel z2m-build
  chown -R root:root /opt/zigbee2mqtt
  rm -rf -- /opt/zigbee2mqtt/.build-home
  chmod -R a+rX /opt/zigbee2mqtt
  # A missing configuration triggers Zigbee2MQTT's own onboarding wizard.
  install -d -m 700 -o zigbee2mqtt -g zigbee2mqtt /opt/zigbee2mqtt/data
  msg_ok "Setup Zigbee2MQTT"

  msg_info "Creating Service"
  cat <<EOF >/etc/systemd/system/zigbee2mqtt.service
[Unit]
Description=zigbee2mqtt
After=network.target

[Service]
Environment=NODE_ENV=production
Environment=ZIGBEE2MQTT_DATA=/opt/zigbee2mqtt/data
Environment=Z2M_ONBOARD_URL=http://0.0.0.0:8080
Environment=PATH=/opt/node/bin:/usr/bin:/bin
ExecStart=/opt/node/bin/node index.js
WorkingDirectory=/opt/zigbee2mqtt
StandardOutput=inherit
StandardError=inherit
Restart=always
User=zigbee2mqtt
Group=zigbee2mqtt
UMask=0077
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable -q --now zigbee2mqtt
  msg_ok "Created Service"
}

setup_alpine() {
  msg_info "Installing Alpine-Zigbee2MQTT"
  $STD apk add --no-cache zigbee2mqtt zigbee2mqtt-openrc || exit 115
  echo 'onboard_url="http://0.0.0.0:8080"' >>/etc/conf.d/zigbee2mqtt
  if grep -q '^dialout:' /etc/group; then addgroup zigbee2mqtt dialout; fi
  $STD rc-update add zigbee2mqtt
  $STD rc-service zigbee2mqtt restart
  msg_ok "Installed Alpine-Zigbee2MQTT"
}

run_os_setup
curl -qfsS --retry 12 --retry-delay 3 --retry-connrefused --max-time 5 http://127.0.0.1:8080/ >/dev/null || exit 115

motd_ssh
customize
cleanup_lxc
