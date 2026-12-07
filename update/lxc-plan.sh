#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:-} == --help && $# == 1 ]]; then
  printf '%s\n' 'Usage: bash lxc-plan.sh APPLICATION CTID' \
    'Supported applications: jellyfin, zigbee2mqtt, vaultwarden, nginx-proxy-manager.' \
    'Print a read-only backup, upgrade and recovery plan for an installed LXC.'
  exit 0
fi

if (( $# != 2 )) || [[ ! $2 =~ ^[1-9][0-9]{2,8}$ ]]; then
  printf '%s\n' 'Usage: bash update/lxc-plan.sh APPLICATION CTID' >&2
  exit 2
fi
app=$1
id=$2
case $app in
  jellyfin)
    variant=jellyfin-debian-apt
    service=jellyfin
    target='Review the upstream release notes and simulate APT with the exact matching jellyfin-server and jellyfin-web versions. Check Jellyfin FFmpeg compatibility and apply one supported major upgrade at a time.'
    checks='Confirm the server starts and play a test title using software transcoding.' ;;
  zigbee2mqtt)
    variant=zigbee2mqtt-native
    service=zigbee2mqtt
    target='Stage the reviewed source commit, Node version and frozen dependencies in a fresh CT. Import the backed-up data only after stopping the original service. Preserve the network key and coordinator backup.'
    checks='Check broker authentication and coordinator access, then verify an existing test device. Give only one instance access to the coordinator.' ;;
  vaultwarden)
    variant=vaultwarden-native-sqlite
    service=vaultwarden
    target='Build the reviewed release and verify its matching signed web vault in a fresh CT. Restore the backed-up SQLite data and private environment together. Keep the old CT stopped before binding the original HTTPS hostname.'
    checks='Check /alive via the HTTPS proxy, then sign in and decrypt a test entry.' ;;
  nginx-proxy-manager)
    variant=nginx-proxy-manager-native-sqlite
    service=npm-native
    target='Stage the reviewed NPM revision and rebuilt dependencies in a fresh Debian 13 CT. Back up /data, /etc/letsencrypt, nginx and service configuration together. Restore compatible application state into the staged guest.'
    checks='Check localhost admin and API, a representative proxy and reload, and your certificate workflow before switching traffic.' ;;
  *) printf '%s\n' 'Unknown or unsupported LXC application variant.' >&2; exit 2 ;;
esac
command -v pct >/dev/null || { printf '%s\n' 'Run this read-only check on a Proxmox node with pct.' >&2; exit 1; }
config=$(pct config "$id")
if ! grep -qx 'unprivileged: 1' <<<"$config" || ! grep -qx 'ostype: debian' <<<"$config"; then
  printf '%s\n' 'Expected an unprivileged Debian CT.' >&2
  exit 1
fi
# Use exact marker contents and check the matching unit without printing guest configuration.
if ! actual=$(pct exec "$id" --keep-env 0 -- cat /etc/proxmoxscripts-app) || [[ $actual != "$variant" ]] ||
   ! pct exec "$id" --keep-env 0 -- systemctl cat "$service" >/dev/null; then
  printf '%s\n' 'Expected an identified, provisioned CT with its matching unit. Start the CT for this read-only check.' >&2
  exit 1
fi
printf '%s\n' "Read-only update plan for $app in CT $id" \
  'Review data placement and back up application state, configuration, external mounts and devices separately.' \
  "Schedule downtime and take a complete stopped backup with vzdump $id --mode stop --storage REVIEWED_BACKUP_STORAGE." \
  'Verify the backup by restoring to a spare CT ID on an isolated network before changing the original.' \
  "$target" "$checks" \
  'On failure, stop the upgraded instance and restore the matching pre-upgrade data and binaries. Keep only one instance connected to production resources.'
