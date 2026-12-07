#!/usr/bin/env bash
# Optional launcher. Every listed tool also runs directly as a standalone file.
set -euo pipefail

readonly RELEASE=v0.1.0-beta.3
readonly BASE="https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/$RELEASE"
# ID | label | repository path | action for blank interactive input | SHA-256
readonly -a TOOLS=(
  'adguard-home|AdGuard Home LXC|standalone/adguard-home.sh|--list|2cf646d7cc284a5c61263533f15ce877d760c1bd79bd738c26600fa4832b1d64'
  'mosquitto|Mosquitto LXC|lxc/mosquitto.sh|--dry-run|8f93192090a22dfeb1fc88b571c265c8dd74f090c7468bedfb02880b756269f9'
  'zigbee2mqtt|Zigbee2MQTT LXC|lxc/zigbee2mqtt.sh|--dry-run|98dca350878ee006685fd6dbc528e896a4bee5809f1ec7831523d6e67583a234'
  'vaultwarden|Vaultwarden LXC|lxc/vaultwarden.sh|--dry-run|c3f0020abfe6d9926362331d72a625201b530c7e32ee7ee871fb9914dacef572'
  'jellyfin|Jellyfin LXC|lxc/jellyfin.sh|--dry-run|a1a8d1ade53c68da72025d3920fb28935acbb5e6e64ba1fe5515f0a50724072e'
  'nginx-proxy-manager|Nginx Proxy Manager LXC|lxc/nginx-proxy-manager.sh|--dry-run|13c77edb8c304b16ca07da588a6ed531c81bf4ac95aaae6c9f8cf6927f66f845'
  'docker-vm|Docker VM|standalone/docker-vm.sh|--help|fe3c363cc8acd2ccd5739b1426cefec593567845f37c2b1ef9d2c1275f330f29'
  'haos-vm|Home Assistant OS VM|standalone/haos-vm.sh|--help|40ac59d19c9bf7c61c98ac44c74b3a750c11af43b52a1571a815392bd0ed7ff8'
  'calibre-web-automated|Calibre-Web-Automated (run inside the Docker VM)|vm/calibre-web-automated.sh|--help|bd99595b1c0a399c05537a9ba8609a40236cf5b22e2068812aea755dee321bd2'
  'docker-update|Docker package update|standalone/docker-update.sh|--help|bfe960d5120ff713b5345e87ee62d93d104428c69b8708e2f2f53e53ec855aba'
  'nic-offload|NIC offloading|standalone/nic-offload.sh|--list|fa8696c2dd9bb8a89a02517075080de0d49969970cd06bc4779797d2aa3eb7a2'
  'lxc-update-plan|LXC update planner|update/lxc-plan.sh|--help|48949a21e1dac9f5fbeb78b2e34239f2fa46ec8bbbe23ee34087c3b4be492397'
)

usage() {
  printf '%s\n' "ProxmoxScripts $RELEASE — no live Proxmox validation" \
    'Usage: bash proxmoxscripts.sh [--local] [--list | --tool ID [ARG ...] | --help]' \
    'Run without arguments to open the interactive catalogue.'
}

list_tools() {
  local entry key label _
  for entry in "${TOOLS[@]}"; do
    IFS='|' read -r key label _ <<<"$entry"
    printf '%-24s %s\n' "$key" "$label"
  done
}

find_tool() {
  local entry
  for entry in "${TOOLS[@]}"; do
    if [[ ${entry%%|*} == "$1" ]]; then
      IFS='|' read -r tool label relative default digest <<<"$entry"
      return 0
    fi
  done
  printf 'Unknown tool. Use --list to see tool IDs.\n' >&2
  return 2
}

prepare_tool() {
  if (( use_checkout )); then
    script="$ROOT/$relative"
    [[ -f $script ]] && return 0
    printf 'Local tool is missing: %s\n' "$relative" >&2
    return 1
  fi
  script="$stage/$tool.sh"
  [[ -f $script ]] && return 0

  if ! command -v curl >/dev/null || ! command -v sha256sum >/dev/null; then
    printf 'The remote launcher requires curl and sha256sum.\n' >&2
    return 1
  fi
  if ! curl --disable --fail --silent --show-error --proto '=https' --tlsv1.2 \
      --connect-timeout 10 --max-time 60 --max-filesize 1048576 \
      --output "$script.partial" "$BASE/$relative" ||
    ! printf '%s  %s\n' "$digest" "$tool.sh.partial" | (cd -- "$stage" && sha256sum --check --status); then
    printf 'Could not download and verify %s from %s.\n' "$tool" "$RELEASE" >&2
    return 1
  fi
  mv -- "$script.partial" "$script"
}

open_stage() {
  stage=$(umask 077; mktemp -d "${TMPDIR:-/tmp}/proxmoxscripts.XXXXXXXX")
  trap 'rm -rf -- "$stage"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
}

interactive_catalogue() {
  local choice line status
  local -a args
  command -v python3 >/dev/null || { printf 'The interactive launcher requires Python 3.\n' >&2; return 1; }
  while true; do
    printf '\nProxmoxScripts %s — no live Proxmox validation\n' "$RELEASE"
    list_tools
    printf '\nTool ID (Enter to quit): '
    IFS= read -r choice && [[ -n $choice ]] || return 0
    find_tool "$choice" || continue
    prepare_tool || continue
    printf '\n%s\n' "$label"
    bash "$script" --help || true
    printf '\nArguments (Enter for %s, :back for menu): ' "$default"
    IFS= read -r line || return 0
    [[ $line != :back ]] || continue
    if ! python3 -c '
import os, shlex, sys
try:
    args = shlex.split(sys.stdin.read())
except ValueError:
    sys.exit("Unmatched quote or escape. Enter options again.")
sys.stdout.buffer.writelines(os.fsencode(arg) + b"\0" for arg in args)
' <<<"$line" >"$stage/args"; then
      continue
    fi
    mapfile -d '' -t args <"$stage/args"
    rm -f -- "$stage/args"
    if (( ${#args[@]} == 0 )); then args=("$default"); fi
    status=0
    bash "$script" "${args[@]}" || status=$?
    (( status == 0 )) || printf 'Tool exited with status %s.\n' "$status" >&2
  done
}

use_checkout=0
if [[ ${1:-} == --local ]]; then
  if [[ -z ${BASH_SOURCE[0]:-} ]]; then
    printf 'Run bash proxmoxscripts.sh --local from a checkout to use local tools.\n' >&2
    exit 2
  fi
  ROOT=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
  readonly ROOT
  use_checkout=1
  shift
fi
case "${1:-}" in
  '')
    if [[ ! -t 0 || ! -t 1 ]]; then
      printf 'Open the interactive launcher in a terminal, or select a tool with --tool ID.\n' >&2
      exit 2
    fi
    open_stage
    interactive_catalogue
    ;;
  --help|-h) usage ;;
  --list) list_tools ;;
  --tool)
    if (( $# < 2 )); then usage >&2; exit 2; fi
    find_tool "$2"
    shift 2
    if (( $# == 0 )); then set -- --help; fi
    open_stage
    prepare_tool
    bash "$script" "$@"
    ;;
  *) usage >&2; exit 2 ;;
esac
