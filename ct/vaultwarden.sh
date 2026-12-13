#!/usr/bin/env bash
[[ ${PXS_MODE:-} == vaultwarden || ${PXS_MODE:-} == update-vaultwarden ]] || exit 115
source "${PXS_ROOT:?use the verified launcher}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func core/build.func
# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://github.com/dani-garcia/vaultwarden

APP="Vaultwarden"
var_tags="${var_tags:-password-manager}"
var_arm64="${var_arm64:-yes}"
var_unprivileged="${var_unprivileged:-1}"
if [[ -z "${var_os:-}" ]] && command -v pveversion >/dev/null 2>&1; then
  var_os=$(msg_menu "Choose the container OS" \
    "debian" "Debian 13" \
    "alpine" "Alpine (smaller footprint)")
fi

if [[ "${var_os:-}" == "alpine" ]]; then
  var_cpu="${var_cpu:-1}"
  var_ram="${var_ram:-256}"
  var_disk="${var_disk:-1}"
  var_version="${var_version:-3.24}"
else
  var_cpu="${var_cpu:-4}"
  var_ram="${var_ram:-6144}"
  var_disk="${var_disk:-20}"
  var_version="${var_version:-13}"
fi

header_info "$APP"
variables
color
catch_errors

vaultwarden_maintenance() {
  local config=$1 data=$2 prefix=$3 choice token hash salt
  choice=$(msg_menu "Vaultwarden Update Options" \
    "1" "Update distribution packages and restart" \
    "2" "Set admin token for invitations")
  case "$choice" in
    1)
      if [[ -f /etc/alpine-release ]]; then
        $STD apk -U upgrade
      else
        $STD apt-get update
        $STD apt-get upgrade -y
        msg_warn "Vaultwarden and Web Vault stay pinned. A new application version needs a reviewed migration."
      fi
      ;;
    2)
      [[ -t 0 && ${PHS_SILENT:-0} != 1 ]] || exit 1
      if [[ -e $data/config.json ]]; then
        msg_error "Saved admin settings take precedence. Change the admin token from the admin panel."
        exit 1
      fi
      read -r -s -p "New admin token (at least 24 characters): " token
      echo
      (( ${#token} >= 24 )) || { msg_error "Token too short"; exit 1; }
      salt=$(openssl rand -hex 16) || exit 1
      hash=$(printf '%s' "$token" | argon2 "$salt" -id -t 2 -m 16 -p 1 -e) || exit 1
      unset token
      [[ $hash == '$argon2id$'* ]] || exit 1
      grep -q "^${prefix}ADMIN_TOKEN=" "$config" || exit 1
      sed -i "s|^${prefix}ADMIN_TOKEN=.*|${prefix}ADMIN_TOKEN='$hash'|" "$config"
      unset hash
      ;;
    *) exit 1 ;;
  esac
  if [[ -f /etc/alpine-release ]]; then
    rc-service vaultwarden restart
  else
    systemctl restart vaultwarden
  fi
}

update_deb_based() {
  vaultwarden_maintenance /opt/vaultwarden/.env /opt/vaultwarden/data ""
}

update_alpine() {
  vaultwarden_maintenance /etc/conf.d/vaultwarden /var/lib/vaultwarden "export "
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
echo -e "${GATEWAY}${BGN}https://${IP}:8000${CL}"
msg_warn "Signups are off. Configure trusted TLS, then use update in the guest to set the admin token and invite users via /admin."
