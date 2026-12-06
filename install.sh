#!/usr/bin/env bash
set -euo pipefail

ROOT=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib/common.sh
source "$ROOT/lib/common.sh"
# shellcheck source=lib/host.sh
source "$ROOT/lib/host.sh"
# shellcheck source=lib/ui.sh
source "$ROOT/lib/ui.sh"
# shellcheck source=lxc/plan.sh
source "$ROOT/lxc/plan.sh"

usage() {
  printf '%s\n' 'Usage: bash install.sh [--dry-run | --apply | --help]' \
    '       bash install.sh --app APPLICATION [--dry-run | --apply]' \
    'Open the read-only Proxmox VE 9 planning menu or an experimental installer.'
}

if [[ ${1:-} == --app ]]; then
  case ${2:-} in
    jellyfin|zigbee2mqtt|vaultwarden|nginx-proxy-manager)
      application=$2
      shift 2
      exec bash "$ROOT/lxc/$application.sh" "$@" ;;
    *) log ERROR 'Unknown application.'; exit 2 ;;
  esac
fi

action=dry-run
case "${1:-}" in
  --help|-h) usage; exit 0 ;;
  --apply) [[ $# == 1 ]] || exit 2; action=apply ;;
  --dry-run|'') [[ $# -le 1 ]] || { usage >&2; exit 2; } ;;
  *) usage >&2; exit 2 ;;
esac

require_commands whiptail || exit 1
if [[ ! -t 0 || ! -t 2 ]]; then
  log ERROR 'An interactive terminal is required for Whiptail.'
  exit 1
fi
host_preflight || exit 1

while true; do
  status=0
  choice=$(choose 'Development preview' host lxc mosquitto vm tools exit) || status=$?
  case "$status" in
    1|255) exit 0 ;;
    0) ;;
    *) exit 1 ;;
  esac
  case "$choice" in
    host) dialog --msgbox "$HOST_VERSION" 10 72 || status=$? ;;
    lxc) lxc_plan || status=$? ;;
    mosquitto) bash "$ROOT/lxc/mosquitto.sh" "--$action" || status=$? ;;
    vm|tools) dialog --msgbox 'This category is planned.' 10 72 || status=$? ;;
    exit) exit 0 ;;
  esac
  case "$status" in
    0|1|255) ;;
    *)
      log ERROR 'The requested operation failed. Review the terminal diagnostics.'
      exit 1
      ;;
  esac
done
