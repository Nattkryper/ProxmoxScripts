#!/usr/bin/env bash
[[ ${PXS_MODE:-} == mqtt || ${PXS_MODE:-} == update-mqtt ]] || exit 115
source "${PXS_ROOT:?use the verified launcher}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func core/build.func
# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://mosquitto.org/

APP="MQTT"
var_tags="${var_tags:-mqtt}"
var_cpu="${var_cpu:-1}"
var_ram="${var_ram:-512}"
var_disk="${var_disk:-2}"
var_os="${var_os:-debian}"
var_version="${var_version:-13}"
var_arm64="${var_arm64:-yes}"
var_unprivileged="${var_unprivileged:-1}"

header_info "$APP"
variables
color
catch_errors

function update_script() {
  header_info
  check_container_storage
  check_container_resources

  if [[ ! -f /etc/mosquitto/conf.d/default.conf ]]; then
    msg_error "No ${APP} Installation Found!"
    exit
  fi

  [[ -s /etc/apt/sources.list.d/mqtt.sources && -s /etc/apt/keyrings/mqtt.gpg ]] || exit 115
  msg_info "Updating MQTT"
  apt_update_safe
  $STD apt upgrade -y
  msg_ok "Updated successfully!"
  exit
}

start
build_container
description

msg_ok "Completed successfully!\n"
echo -e "${CREATING}${GN}${APP} setup has been successfully initialized!${CL}"
echo -e "${INFO}${YW}Access it using the following IP:${CL}"
echo -e "${GATEWAY}${BGN}${IP}:1883${CL}"
msg_warn "Private LAN only. Username mqtt. Read /root/mqtt-password inside the guest. Port 1883 has no TLS."
