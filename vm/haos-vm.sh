#!/usr/bin/env bash
# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster) | MickLesk (CanbiZ)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE

[[ ${PXS_MODE:-} == haos ]] || exit 115
source "${PXS_ROOT:?use the verified launcher}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func pve/vm-core.func
load_functions

GEN_MAC=02:$(openssl rand -hex 5 | awk '{print toupper($0)}' | sed 's/\(..\)/\1:/g; s/.$//')
METHOD=""
APP="Home Assistant OS"
APP_TYPE="vm"
NSAPP="haos-vm"
var_os="homeassistant"
DISK_SIZE="32G"

stable=18.4
pxs_selection || exit 115
[[ $PXS_VERSION =~ ^[0-9]+\.[0-9]+$ ]] || exit 115
stable=$PXS_VERSION
HA=$(echo "\033[1;34m")

THIN="discard=on,ssd=1,"

header_info
echo -e "\n Loading..."
set -e
trap 'error_handler $LINENO "$BASH_COMMAND"' ERR
trap cleanup EXIT
trap 'exit 130' SIGINT
trap 'exit 143' SIGTERM
trap 'exit 129' SIGHUP

TEMP_DIR=$(mktemp -d)
pushd $TEMP_DIR >/dev/null

function host_supports_cpu_model() {
  local flags f need=()
  flags=" $(grep -m1 '^flags' /proc/cpuinfo | cut -d: -f2) "
  local v2=(cx16 lahf_lm popcnt sse4_1 sse4_2 ssse3)
  local v3=(avx avx2 bmi1 bmi2 f16c fma abm movbe xsave)
  local v4=(avx512f avx512bw avx512cd avx512dq avx512vl)
  case "$1" in
  "" | host | kvm64) return 0 ;;
  x86-64-v2) need=("${v2[@]}") ;;
  x86-64-v2-AES) need=("${v2[@]}" aes) ;;
  x86-64-v3) need=("${v2[@]}" "${v3[@]}") ;;
  x86-64-v4) need=("${v2[@]}" "${v3[@]}" "${v4[@]}") ;;
  *) return 0 ;;
  esac
  for f in "${need[@]}"; do
    [[ "$flags" == *" $f "* ]] || return 1
  done
}

function detect_cpu_model() {
  local model
  for model in x86-64-v3 x86-64-v2-AES x86-64-v2; do
    if host_supports_cpu_model "$model"; then
      echo "$model"
      return 0
    fi
  done
}

function check_cpu_model() {
  [[ "$(vm_arch)" == "amd64" ]] || return 0
  local model="${CPU_TYPE# -cpu }" best
  if ! host_supports_cpu_model "$model"; then
    best="$(detect_cpu_model)"
    msg_error "The host CPU ($(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs)) does not support the ${model} CPU model. Choose host, ${best:-kvm64} or a lower model."
    exit 106
  fi
}

function default_settings() {
  BRANCH="$stable"
  var_version="${BRANCH}"
  VMID=$(get_valid_nextid)
  vm_apply_machine_type "q35"
  DISK_SIZE="32G"
  DISK_CACHE=""
  HN="homeassistant"
  CPU_MODEL="$(detect_cpu_model)"
  CPU_TYPE="${CPU_MODEL:+ -cpu $CPU_MODEL}"
  CORE_COUNT="2"
  RAM_SIZE="4096"
  BRG="vmbr0"
  MAC="$GEN_MAC"
  VLAN=""
  MTU=""
  START_VM="yes"
  METHOD="default"
  vm_echo_default_settings
}

function advanced_settings() {
  METHOD="advanced"
  if vm_dialog radiolist "Homeassistant OS Version" --cancel-button Exit-Script "Choose a locked version" 10 58 1 \
    "$stable" "Stable" ON; then
    BRANCH="$VM_DIALOG_RESULT"
    var_version="${BRANCH}"
    echo -e "${DGN}Using HAOS Version: ${BGN}$BRANCH${CL}"
  else
    exit_script
  fi

  vm_prompt_vmid "${VMID:-$(get_valid_nextid)}"
  vm_prompt_machine_type "q35"
  vm_prompt_disk_size "$DISK_SIZE" "Set Disk Size in GiB (e.g., 10, 20)"
  vm_prompt_disk_cache "writethrough"
  vm_prompt_hostname "homeassistant"
  vm_prompt_cpu_model "$(detect_cpu_model)"
  vm_prompt_cpu_cores "2"
  vm_prompt_ram "4096"
  vm_prompt_bridge "vmbr0"
  vm_prompt_mac "$GEN_MAC"
  vm_prompt_vlan
  vm_prompt_mtu
  vm_prompt_verbose "no"
  vm_prompt_start_vm "yes"

  if vm_confirm_advanced_settings "Ready to create Homeassistant OS ${BRANCH} VM?"; then
    echo -e "${CREATING}${BOLD}${DGN}Creating a Homeassistant OS VM using the above advanced settings${CL}"
  else
    header_info
    echo -e "${ADVANCED}${BOLD}${RD}Using Advanced Settings${CL}"
    advanced_settings
  fi
}

function check_avx2() {
  [[ "$(vm_arch)" == "amd64" ]] || return 0
  local reason
  if ! grep -qw avx2 /proc/cpuinfo; then
    reason="The host CPU ($(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs)) does not support AVX2."
  else
    case "${CPU_TYPE# -cpu }" in
    host | x86-64-v3 | x86-64-v4) return 0 ;;
    *) reason="The CPU model $(vm_cpu_model_label) hides AVX2 from the VM. Select host (or x86-64-v3 if the host supports it) to pass it through." ;;
    esac
  fi
  msg_warn "${reason} Home Assistant OS works without AVX2, but some add-ons (e.g. Music Assistant) require it and will not run."
  [[ "${VM_UNATTENDED:-0}" == "1" ]] && return 0
  if ! vm_dialog yesno "NO AVX2" "${reason}

Home Assistant OS works without AVX2, but some add-ons (e.g. Music Assistant) require it and will not run.

Continue anyway?" 15 68; then
    exit_script "Aborted: no AVX2 available to the VM"
  fi
}

vm_preflight
vm_start_script "Use Default Settings?" 10 58
check_cpu_model
check_avx2

vm_select_storage "$HN"

var_version="${BRANCH}"
msg_info "Retrieving the URL for Home Assistant ${BRANCH} Disk Image"
URL="https://github.com/home-assistant/operating-system/releases/download/${BRANCH}/haos_ova-${BRANCH}.qcow2.xz"

[[ $(pxs_digest "$URL") == "$PXS_PIN" ]] || exit 115
CACHE_FILE="$(vm_image_cache_path "$URL")"
msg_ok "${CL}${BL}${URL}${CL}"

vm_fetch_image "$URL" "$CACHE_FILE" --cache --verify-xz || exit 115

msg_info "Creating Home Assistant OS VM shell"
qm create $VMID${MACHINE} -bios ovmf -agent 1 -tablet 0 -localtime 1 ${CPU_TYPE} \
  -cores "$CORE_COUNT" -memory "$RAM_SIZE" -name "$HN" -tags community-script \
  -net0 "virtio,bridge=$BRG,macaddr=$MAC$VLAN$MTU" -onboot 1 -ostype l26 -scsihw virtio-scsi-pci >/dev/null
msg_ok "Created VM shell"

vm_extract_image "$CACHE_FILE" || { cleanup_vmid; exit 115; }
FILE_IMG="$VM_IMAGE_FILE"

vm_import_disk "$VMID" "$FILE_IMG" "$STORAGE" raw || { cleanup_vmid; exit 226; }

rm -f "$FILE_IMG"

msg_info "Attaching EFI and root disk"
qm set $VMID \
  --efidisk0 ${STORAGE}:0,efitype=4m \
  --scsi0 ${VM_IMPORTED_DISK},${DISK_CACHE}ssd=1,discard=on \
  --boot order=scsi0 \
  --serial0 socket >/dev/null
qm set $VMID --agent enabled=1 >/dev/null
msg_ok "Attached EFI and root disk"

vm_resize_disk

vm_mark_created
set_description
msg_ok "Created Homeassistant OS VM ${CL}${BL}(${HN})"

# vm_fetch_image --cache keeps it, as it does for every other VM script.
if [[ "${VM_KEEP_IMAGE:-yes}" != "yes" ]]; then
  rm -f "$CACHE_FILE"
  msg_ok "Deleted cached image"
fi

if [ "$START_VM" == "yes" ]; then
  msg_info "Starting Home Assistant OS VM"
  $STD qm start $VMID
  msg_ok "Started Home Assistant OS VM"
fi
# HAOS is an appliance. Keep the VM-specific CLI on the host, outside its OS partitions.
menu_source=$(_pxs_file updates/guest.py) || exit 115
[[ $VMID =~ ^[1-9][0-9]{2,8}$ && $MAC =~ ^([a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}$ ]] || exit 115
menu_home="/opt/proxmoxscripts/haos/$VMID"
install -d -m 700 "$menu_home" || exit 115
install -m 600 "$menu_source" "$menu_home/guest.py" || exit 115
menu_digest=$(sha256sum "$menu_source" | cut -d' ' -f1) || exit 115
cat >"$menu_home/update" <<EOF
#!/bin/bash -p
set -e
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo "$menu_digest  $menu_home/guest.py" | sha256sum -c - >/dev/null
exec /usr/bin/python3 -I "$menu_home/guest.py" --haos "$VMID" "$MAC" "\$@"
EOF
chmod 700 "$menu_home/update" || exit 115
msg_ok "Home Assistant maintenance on this Proxmox node: $menu_home/update"
msg_ok "Completed successfully!\n"
