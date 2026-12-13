#!/usr/bin/env bash

# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://mosquitto.org/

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

pxs_apt_repo mqtt "https://repo.mosquitto.org/debian/mosquitto-repo.gpg" \
  "https://repo.mosquitto.org/debian" trixie gpg || exit 115

msg_info "Installing Mosquitto MQTT Broker"
$STD apt install -y \
  mosquitto \
  mosquitto-clients openssl
msg_ok "Installed Mosquitto MQTT Broker"

msg_info "Configuring Mosquitto MQTT Broker"
# No password in command arguments, host output or the installation log.
(
  umask 077
  set -C
  openssl rand -hex 24 >/root/mqtt-password || exit 1
  work=$(mktemp -d /run/mqtt.XXXXXXXX) || exit 1
  trap 'rm -rf -- "$work"' EXIT
  { printf 'mqtt:'; cat /root/mqtt-password; } >"$work/passwd" || exit 1
  mosquitto_passwd -U "$work/passwd" || exit 1
  install -o mosquitto -g mosquitto -m 600 "$work/passwd" /etc/mosquitto/passwd || exit 1
) || exit 115
cat <<EOF >/etc/mosquitto/conf.d/default.conf
allow_anonymous false
password_file /etc/mosquitto/passwd
listener 1883
EOF
# Debian's main configuration normally enables persistence already.
if ! grep -Eq '^[[:space:]]*persistence[[:space:]]' /etc/mosquitto/mosquitto.conf; then
  echo "persistence true" >>/etc/mosquitto/conf.d/default.conf
fi
systemctl enable -q mosquitto
systemctl restart mosquitto
sleep 2
systemctl is-active --quiet mosquitto || exit 115
msg_ok "Configured Mosquitto MQTT Broker"

motd_ssh
customize
cleanup_lxc
