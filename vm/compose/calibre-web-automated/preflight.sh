#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if (( EUID == 0 )) || [[ ${CWA_UID:-} != "$EUID" || ${CWA_GID:-} != "$(id -g)" ]]; then
  printf '%s\n' 'Use the dedicated non-root VM account and export its numeric CWA_UID and CWA_GID.' >&2
  exit 1
fi
for directory in state state/config state/ingest state/library; do
  if [[ ! -d $directory || -L $directory || ! -O $directory || ! -w $directory ]]; then
    printf 'Expected a writable local directory owned by the current VM account: %s\n' "$directory" >&2
    exit 1
  fi
done
docker compose config -q
docker compose config --images
