#!/usr/bin/env bash
[[ ${PXS_MODE:-} == adguard || ${PXS_MODE:-} == update-adguard ]] || exit 115
source "${PXS_ROOT:?use the verified launcher}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func core/build.func
# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://adguard.com/ | Github: https://github.com/AdguardTeam/AdGuardHome

APP="Adguard"
var_tags="${var_tags:-adblock}"
var_cpu="${var_cpu:-1}"
var_arm64="${var_arm64:-yes}"
var_unprivileged="${var_unprivileged:-1}"
if [[ -z "${var_os:-}" ]] && command -v pveversion >/dev/null 2>&1; then
  var_os=$(msg_menu "Choose the container OS" \
    "debian" "Debian 13" \
    "alpine" "Alpine (smaller footprint)")
fi

if [[ "${var_os:-}" == "alpine" ]]; then
  var_ram="${var_ram:-256}"
  var_disk="${var_disk:-1}"
  var_version="${var_version:-3.24}"
else
  var_ram="${var_ram:-512}"
  var_disk="${var_disk:-2}"
  var_version="${var_version:-13}"
fi

header_info "$APP"
variables
color
catch_errors

update_deb_based() {
  if [[ ! -d /opt/AdGuardHome ]]; then
    msg_error "No ${APP} Installation Found!"
    exit
  fi
  msg_error "Adguard Home can only be updated via the user interface."
}

update_alpine() {
  msg_info "Updating Alpine Packages"
  $STD apk -U upgrade
  msg_ok "Updated Alpine Packages"

  msg_info "Updating AdGuard Home"
  _cs_source_func lib/forge.func
  local version
  version=$(/opt/AdGuardHome/AdGuardHome --version) || exit 1
  [[ $version =~ v([0-9]+\.[0-9]+\.[0-9]+)([[:space:]]|$) ]] || exit 115
  version=${BASH_REMATCH[1]}
  if [[ $version != "${PXS_TAG#v}" ]]; then
    [[ $(printf '%s\n' "$version" "${PXS_TAG#v}" | sort -V | tail -1) == "${PXS_TAG#v}" ]] ||
      { msg_error "Refusing to downgrade AdGuard Home"; exit 115; }
    (
      tmp=$(mktemp -d) || exit 1
      trap 'rm -rf -- "$tmp"' EXIT
      pxs_install_prebuild "$tmp/AdGuardHome" || exit 115
      cp "$tmp/AdGuardHome/AdGuardHome" /opt/AdGuardHome/.verified-binary &&
        chmod 0755 /opt/AdGuardHome/.verified-binary &&
        mv -f /opt/AdGuardHome/.verified-binary /opt/AdGuardHome/AdGuardHome
    ) || exit 115
  fi
  msg_ok "Updated AdGuard Home"

  msg_info "Restarting AdGuard Home"
  $STD rc-service adguardhome restart
  msg_ok "Restarted AdGuard Home"
  msg_ok "Updated successfully!"
}

function update_script() {
  header_info
  check_container_storage
  check_container_resources
  run_os_update
}

start
build_container
description

msg_ok "Completed successfully!\n"
echo -e "${CREATING}${GN}${APP} setup has been successfully initialized!${CL}"
echo -e "${INFO}${YW}Access it using the following URL:${CL}"
echo -e "${GATEWAY}${BGN}http://${IP}:3000${CL}"
