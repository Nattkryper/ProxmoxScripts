#!/usr/bin/env bash
set -euo pipefail

ROOT=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
# shellcheck source=lib/common.sh
source "$ROOT/lib/common.sh"
# shellcheck source=lib/ui.sh
source "$ROOT/lib/ui.sh"

nic_offload_preview() {
  local net=${NIC_SYS_CLASS_NET:-/sys/class/net} path iface report line feature
  local -a interfaces=() changes=()
  local -a features=(tcp-segmentation-offload generic-segmentation-offload generic-receive-offload large-receive-offload)
  local -A states=()
  if [[ ! -d $net || ! -r $net || ! -x $net ]]; then
    log ERROR 'Cannot read the network interface directory.'
    return 2
  fi
  for path in "$net"/*; do
    [[ -d $path/device ]] || continue
    iface=${path##*/}
    [[ $iface =~ ^[[:alnum:]_][[:alnum:]_.-]{0,14}$ ]] && interfaces+=("$iface")
  done
  if (( ${#interfaces[@]} == 0 )); then
    dialog --msgbox 'No eligible physical interfaces found.' 10 72
    return $?
  fi
  iface=$(choose 'Select one physical NIC' "${interfaces[@]}") || return "$?"
  if [[ $action != preview ]]; then
    python3 -I "$ROOT/tools/nic_runtime.py" "$action" "$iface" || return 2
    return 0
  fi
  require_commands ethtool || return 2
  if ! report=$(LC_ALL=C ethtool -k "$iface"); then
    log ERROR "Could not read offloads for $iface. Check the interface and driver."
    return 2
  fi
  if [[ ${report%%$'\n'*} != "Features for $iface:" ]]; then
    log ERROR "Unexpected ethtool report for $iface."
    return 2
  fi
  while IFS= read -r line; do
    for feature in "${features[@]}"; do
      [[ $line == "$feature:"* ]] || continue
      states[$feature]=${line#*: }
    done
  done <<< "$report"
  local message="Current offloads on $iface" state
  for feature in "${features[@]}"; do
    state=${states[$feature]-unsupported / unreported}
    case $state in
      on) changes+=("$feature: on -> off") ;;
      off|'off [fixed]'|'on [fixed]'|'unsupported / unreported') ;;
      *) state='unrecognized driver state (skipped)' ;;
    esac
    message+=$'\n'"$feature: $state"
  done
  message+=$'\n\n'"Proposed changes on $iface (preview only)"
  printf -v report '\n%s' "${changes[@]:-None}"
  dialog --msgbox "$message$report" 20 76
}

action=preview
case ${1:-} in
  --apply|--restore) action=${1#--}; shift ;;
esac
if (( $# )); then
  printf 'Usage: bash tools/nic-offload.sh [--apply | --restore]\n' >&2
  exit 2
fi
require_commands whiptail || exit 2
if [[ ! -t 0 || ! -t 2 ]]; then
  log ERROR 'An interactive terminal is required for Whiptail.'
  exit 2
fi
status=0
nic_offload_preview || status=$?
case $status in
  1|255) exit 0 ;;
  *) exit "$status" ;;
esac
