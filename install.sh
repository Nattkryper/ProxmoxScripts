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

# shellcheck source=lxc/adguard-home.sh
source "$ROOT/lxc/adguard-home.sh"

usage() {
  printf '%s\n' 'Usage: bash install.sh [--dry-run | --apply | --help]' \
    'Open the Proxmox VE 9 menu. Dry run is the default. Apply requires confirmation.'
}

[[ $# -le 1 ]] || { usage >&2; exit 2; }
APPLY=0
case "${1:-}" in
  --help|-h) usage; exit 0 ;;
  --dry-run|'') ;;
  --apply) APPLY=1 ;;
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
  choice=$(choose 'Proxmox VE 9' host lxc adguard-home vm tools exit) || status=$?
  case "$status" in
    1|255) exit 0 ;;
    0) ;;
    *) exit 1 ;;
  esac
  case "$choice" in
    host) dialog --msgbox "$HOST_VERSION" 10 72 || status=$? ;;
    lxc) lxc_plan debian || status=$? ;;
    adguard-home) lxc_plan adguard-home || status=$? ;;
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
