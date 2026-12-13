#!/usr/bin/env bash
[[ ${PXS_MODE:-} == calibre-web-automated || ${PXS_MODE:-} == update-calibre-web-automated ]] || exit 115
source "${PXS_ROOT:?use the verified launcher}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func core/build.func
# Copyright (c) 2021-2026 community-scripts ORG and ProxmoxScripts contributors
# License: MIT. Downstream integration using the shared LXC engine.
# Application: https://github.com/crocodilestick/Calibre-Web-Automated

APP="Calibre-Web-Automated"
var_tags="${var_tags:-books;library}"
var_cpu="${var_cpu:-2}"
var_ram="${var_ram:-2048}"
var_disk="${var_disk:-16}"
var_os="${var_os:-debian}"
var_version="${var_version:-13}"
var_arm64="${var_arm64:-yes}"
var_unprivileged="${var_unprivileged:-1}"
var_nesting="${var_nesting:-1}"

header_info "$APP"
variables
color
catch_errors

function update_script() {
  header_info
  check_container_storage
  check_container_resources
  docker inspect calibre-web-automated >/dev/null || exit 1
  $STD apt-get update
  $STD apt-get upgrade -y
  docker restart calibre-web-automated
  msg_warn "The image stays pinned until a reviewed migration."
}

start
build_container
description

msg_ok "Completed successfully!\n"
echo -e "${GATEWAY}${BGN}http://${IP}:8083${CL}"
msg_warn "Change the default admin password immediately. Use copies only in /srv/cwa/ingest. Imports delete staged files."
