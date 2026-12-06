#!/usr/bin/env bash
set -euo pipefail

if [[ ! ${1:-} =~ ^[0-9a-f]{40}$ ]]; then
  printf '%s\n' 'Usage: bash bootstrap.sh REVIEWED_40_CHARACTER_COMMIT [--dry-run | --apply | --help]' >&2
  exit 2
fi
revision=$1
shift
for tool in curl mktemp mkdir rm bash; do
  command -v "$tool" >/dev/null || {
    printf '[ERROR] Required command is missing: %s\n' "$tool" >&2
    exit 1
  }
done

umask 077
directory=$(mktemp -d "${TMPDIR:-/tmp}/proxmoxscripts.XXXXXXXX")
trap 'rm -rf -- "$directory"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir -- "$directory/lib" "$directory/lxc"
base="https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/$revision"
entry=install.sh
files=(install.sh lib/common.sh lib/host.sh lib/ui.sh lib/config.py lxc/plan.sh lxc/mosquitto.sh)
if [[ ${1:-} == --app ]]; then
  case ${2:-} in
    jellyfin|zigbee2mqtt|vaultwarden|nginx-proxy-manager)
      entry="lxc/$2.sh"
      files=("$entry")
      shift 2 ;;
    *) exit 2 ;;
  esac
fi
for file in "${files[@]}"; do
  if ! curl --disable --fail --silent --show-error --proto '=https' --tlsv1.2 \
      --connect-timeout 10 --max-time 60 --max-filesize 1048576 \
      --output "$directory/$file" "$base/$file" || [[ ! -s $directory/$file ]]; then
    printf '[ERROR] Could not download %s from the requested commit.\n' "$file" >&2
    exit 1
  fi
done

bash "$directory/$entry" "$@"
