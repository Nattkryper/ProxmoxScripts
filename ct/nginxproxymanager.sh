#!/usr/bin/env bash
[[ ${PXS_MODE:-} == nginxproxymanager || ${PXS_MODE:-} == update-nginxproxymanager ]] || exit 115
source "${PXS_ROOT:?use the verified launcher}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func core/build.func
# Copyright (c) 2021-2026 community-scripts ORG
# Author: tteck (tteckster) | Co-Author: CrazyWolf13, MickLesk (CanbiZ)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://nginxproxymanager.com/ | Github: https://github.com/NginxProxyManager/nginx-proxy-manager

APP="Nginx Proxy Manager"
var_tags="${var_tags:-proxy}"
var_cpu="${var_cpu:-2}"
var_ram="${var_ram:-2048}"
var_disk="${var_disk:-8}"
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
  [[ -f /etc/npm.env && -f /app/index.js ]] || exit 1
  $STD apt-get update
  $STD apt-get upgrade -y
  systemctl restart openresty npm
  msg_warn "Application, Node and OpenResty stay pinned. New versions require a reviewed migration."
}

start
build_container
description

msg_ok "Completed successfully!\n"
echo -e "${CREATING}${GN}${APP} setup has been successfully initialized!${CL}"
echo -e "${INFO}${YW}Access it using the following URL:${CL}"
echo -e "${GATEWAY}${BGN}http://${IP}:81${CL}"
msg_warn "Keep port 81 private and claim the first administrator account immediately."
