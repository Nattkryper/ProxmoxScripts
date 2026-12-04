#!/usr/bin/env bash
set -euo pipefail

if [[ ! ${1:-} =~ ^[0-9a-f]{40}$ ]]; then
  printf '%s\n' 'Usage: bash bootstrap.sh REVIEWED_40_CHARACTER_COMMIT [--dry-run | --nic-apply | --nic-restore | --help]' >&2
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
mkdir -- "$directory/lib" "$directory/lxc" "$directory/tools"
base="https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/$revision"
for file in install.sh lib/common.sh lib/host.sh lib/ui.sh lib/config.py lxc/plan.sh tools/nic-offload.sh tools/nic_runtime.py; do
  if ! curl --disable --fail --silent --show-error --proto '=https' --tlsv1.2 \
      --connect-timeout 10 --max-time 60 --max-filesize 1048576 \
      --output "$directory/$file" "$base/$file" || [[ ! -s $directory/$file ]]; then
    printf '[ERROR] Could not download %s from the requested commit.\n' "$file" >&2
    exit 1
  fi
done

bash "$directory/install.sh" "$@"
