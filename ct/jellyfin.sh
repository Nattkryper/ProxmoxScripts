#!/usr/bin/env bash
[[ ${PXS_MODE:-} == jellyfin || ${PXS_MODE:-} == update-jellyfin ]] || exit 115
source "${PXS_ROOT:?use the verified launcher}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func core/build.func
# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://jellyfin.org/

APP="Jellyfin"
var_tags="${var_tags:-media}"
var_cpu="${var_cpu:-2}"
var_ram="${var_ram:-2048}"
var_disk="${var_disk:-16}"
var_os="${var_os:-ubuntu}"
var_version="${var_version:-24.04}"
var_arm64="${var_arm64:-yes}"
var_unprivileged="${var_unprivileged:-1}"
var_gpu="${var_gpu:-yes}"

header_info "$APP"
variables
color
catch_errors

function update_script() {
  header_info
  check_container_storage
  check_container_resources
  if [[ ! -d /usr/lib/jellyfin ]]; then
    msg_error "No ${APP} Installation Found!"
    exit
  fi

  [[ -s /etc/apt/sources.list.d/jellyfin.sources && -s /etc/apt/keyrings/jellyfin.asc ]] || exit 115
  $STD apt-get update
  $STD apt-get upgrade -y
  systemctl restart jellyfin
  msg_ok "Updated successfully!"
  exit
}

start
build_container
description

msg_ok "Completed successfully!\n"
echo -e "${CREATING}${GN}${APP} setup has been successfully initialized!${CL}"
echo -e "${INFO}${YW}Access it using the following URL:${CL}"
echo -e "${GATEWAY}${BGN}http://${IP}:8096${CL}"
