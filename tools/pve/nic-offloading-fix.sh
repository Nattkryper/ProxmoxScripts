#!/bin/bash -p

# Creates a systemd service to disable NIC offloading features for Intel e1000e and e1000 interfaces
# Author: rcastley
# License: MIT

# ProxmoxScripts adaptation. Retain upstream header and whiptail navigation.
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
function header_info {
  clear
  cat <<"EOF"

    _   ____________   ____  __________                ___                ____  _            __    __
   / | / /  _/ ____/  / __ \/ __/ __/ /___  ____ _____/ (_)___  ____ _   / __ \(_)________ _/ /_  / /__  _____
  /  |/ // // /      / / / / /_/ /_/ / __ \/ __ `/ __  / / __ \/ __ `/  / / / / / ___/ __ `/ __ \/ / _ \/ ___/
 / /|  // // /___   / /_/ / __/ __/ / /_/ / /_/ / /_/ / / / / / /_/ /  / /_/ / (__  ) /_/ / /_/ / /  __/ /
/_/ |_/___/\____/   \____/_/ /_/ /_/\____/\__,_/\__,_/_/_/ /_/\__, /  /_____/_/____/\__,_/_.___/_/\___/_/
                                                             /____/
Enhanced version supporting both e1000e and e1000 drivers

EOF
}

[[ ${PXS_MODE:-} == nic-offloading-fix ]] || exit 115
source "${PXS_ROOT:?}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
helper=$(_pxs_file tools/pve/nic-offloading.py) || exit 115
if [[ ${1:-} == --check ]]; then
  exec /usr/bin/python3 -I "$helper" --check
fi
[[ -t 0 && -t 1 ]] || exit 1
command -v whiptail >/dev/null || { echo "Install whiptail to use this menu." >&2; exit 1; }
export NEWT_COLORS=$'root=white,blue\nroottext=white,blue'
title="Intel e1000e NIC Offloading Fix"
brand="Dystem's Proxmox Scripts"
if ! preview=$(/usr/bin/python3 -I "$helper" --check 2>&1); then
  whiptail --backtitle "$brand" --title "$title" --scrolltext --msgbox "Preview failed: $preview" 17 60
  exit 1
fi
whiptail --backtitle "$brand" --title "$title" --scrolltext --msgbox "Read-only preview\n\n$preview" 17 60 || exit 0
if ! columns=$(tput cols) || (( columns < 80 )); then
  whiptail --backtitle "$brand" --title "$title" --msgbox "Widen to 80 columns for trials or restore." 8 60
  exit 0
fi
rows=$(/usr/bin/python3 -I "$helper" --list) || exit 1
INTERFACES_CHECKLIST=()
declare -A identities=()
while read -r interface driver pci mac; do
  [[ $interface =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}$ ]] || exit 115
  identities[$interface]="$driver $pci $mac"
  INTERFACES_CHECKLIST+=("$interface" "Intel $driver NIC ($mac)" "OFF")
done <<<"$rows"

SELECTED_INTERFACES=$(whiptail --backtitle "$brand" --title "Network Interfaces" \
  --separate-output --checklist "Select NICs to test or restore. Each requires confirmation.\n(Space to toggle, Enter to confirm):" 15 80 6 \
  "${INTERFACES_CHECKLIST[@]}" 3>&1 1>&2 2>&3) || exit 0
[[ -n $SELECTED_INTERFACES ]] || exit 0
readarray -t INTERFACE_ARRAY <<<"$SELECTED_INTERFACES"
for iface in "${INTERFACE_ARRAY[@]}"; do
  [[ $iface =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}$ ]] || exit 115
  read -r driver pci mac <<<"${identities[$iface]:?}"
  /usr/bin/python3 -I "$helper" --select "$iface" "$driver" "$pci" "$mac" || exit 1
done
/usr/bin/python3 -I "$helper" --check
