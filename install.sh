#!/usr/bin/env bash
set -euo pipefail
# Read-only development preview.
if ! command -v pveversion >/dev/null || ! command -v pct >/dev/null; then
  printf '%s\n' 'This script requires a Proxmox VE host.' >&2
  exit 1
fi
if ! command -v whiptail >/dev/null; then
  printf '%s\n' 'whiptail is required; install it manually if desired.' >&2
  exit 1
fi
while true; do
  if ! choice=$(whiptail --title 'ProxmoxScripts | Development preview' --menu 'Choose an option' 18 72 8 \
    host 'Read-only host information' \
    lxc 'LXC installers (planned)' \
    vm 'VM installers (planned)' \
    tools 'Host utilities (planned)' \
    exit 'Exit' 3>&1 1>&2 2>&3); then
    exit 0
  fi
  case "$choice" in
    host)
      info=$(pveversion)
      whiptail --title 'Host information' --msgbox "$info" 12 72 || true
      ;;
    lxc|vm|tools)
      whiptail --msgbox 'Not implemented yet. No changes made.' 10 65 || true
      ;;
    exit) exit 0 ;;
  esac
done
