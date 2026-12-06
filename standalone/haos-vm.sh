#!/usr/bin/env bash
# Standalone Home Assistant OS VM installer for AMD64 Proxmox VE 9.
set -euo pipefail
export LC_ALL=C

usage() {
  cat <<'HELP'
Usage: bash haos-vm.sh --id ID --name NAME --storage STORAGE --bridge BRIDGE
       [--cores N] [--memory MIB] [--disk GIB] [--vlan TAG] [--dry-run|--apply]
Defaults are 2 cores, 4096 MiB, 32 GiB and DHCP. Preview is the default.
Apply requires root, jq and PVE tooling. Type CREATE ID after reviewing the plan.
HELP
}

fail() { printf '[ERROR] %s\n' "$*" >&2; exit 1; }
need() { for cmd; do command -v "$cmd" >/dev/null || fail "Missing required command: $cmd"; done; }
pve() { local endpoint=$1; shift; pvesh get "$endpoint" "$@" --output-format json; }
number() { [[ $1 =~ ^[1-9][0-9]{0,8}$ ]] && (( $1 >= $2 && $1 <= $3 )); }

preflight() {
  pve /cluster/nextid --vmid "$vmid" | jq -e --arg id "$vmid" 'tostring == $id' >/dev/null ||
    fail "Guest ID $vmid is unavailable."
  pve "/nodes/$node/storage" --content images --enabled 1 |
    jq -e --arg s "$storage" --argjson size "$(( (disk + 1) * 1073741824 ))" \
      'any(.[]; .storage == $s and .active == 1 and .avail >= $size)' >/dev/null ||
    fail 'Image storage unavailable or insufficient capacity.'
  pve "/nodes/$node/network" |
    jq -e --arg b "$bridge" 'any(.[]; .iface == $b and .active == 1 and
      (.type == "bridge" or .type == "OVSBridge"))' >/dev/null || fail 'Selected bridge is unavailable.'
}

vmid='' name='' storage='' bridge='' vlan=''
cores=2 memory=4096 disk=32 apply=0

mode=''
while (( $# )); do
  case $1 in
    --help|-h) usage; exit ;;
    --dry-run|--apply)
      [[ -z $mode || $mode == "$1" ]] || fail 'Choose one of --dry-run and --apply.'
      mode=$1
      if [[ $mode == --apply ]]; then apply=1; fi
      shift ;;
    --id|--name|--storage|--bridge|--cores|--memory|--disk|--vlan)
      (( $# >= 2 )) || fail "Missing value for $1."
      case $1 in
        --id) vmid=$2 ;; --name) name=$2 ;; --storage) storage=$2 ;; --bridge) bridge=$2 ;;
        --cores) cores=$2 ;; --memory) memory=$2 ;; --disk) disk=$2 ;; --vlan) vlan=$2 ;;

      esac
      shift 2 ;;
    *) fail 'Unknown option. Use --help.' ;;
  esac
done

if ! number "$vmid" 100 999999999 || ! number "$cores" 2 64 ||
   ! number "$memory" 2048 262144 || ! number "$disk" 32 2048; then
  fail 'Invalid ID, core count, memory or disk size.'
fi
for label in "$name" "$storage" "$bridge"; do
  [[ $label =~ ^[A-Za-z][A-Za-z0-9-]{0,30}$ ]] || fail 'Invalid name, storage or bridge.'
done
[[ -z $vlan ]] || number "$vlan" 1 4094 || fail 'Invalid VLAN.'
readonly version=16.3
url="https://github.com/home-assistant/operating-system/releases/download/$version/haos_ova-$version.qcow2.xz"
digest=f3f56cae72cdc1732c35b1b2a7547a11397eaaac8c4de2ff63bb10f45721c8ce

need dpkg pveversion pvesh jq hostname
[[ $(pveversion) == pve-manager/9.* && $(dpkg --print-architecture) == amd64 ]] ||
  fail 'Requires AMD64 Proxmox VE 9.'
node=$(hostname -s)
[[ $node =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ ]] || fail 'Invalid node name.'
preflight

net="virtio,bridge=$bridge"
[[ -z $vlan ]] || net+=",tag=$vlan"
IFS= read -r token </proc/sys/kernel/random/uuid
[[ $token =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || fail 'Could not allocate guest identity.'
marker="proxmoxscripts-haos-$vmid-$token"
build_command() {
  create=(qm create "$vmid" --name "$name" --memory "$memory" --cores "$cores"
    --net0 "$net" --scsihw virtio-scsi-single --scsi0 "$storage:0,import-from=$1"
    --boot order=scsi0 --description "$marker" --smbios1 "uuid=$token" --ostype l26
    --bios ovmf --machine q35 --efidisk0 "$storage:0,efitype=4m,pre-enrolled-keys=0")
}
build_command '<verified-image>'
printf 'Image %s\nSHA-256 %s\n' "$url" "$digest"
printf 'Verify the image, expand virtual disk to %s GiB and leave the VM stopped. DHCP.\n' "$disk"

printf '%q ' "${create[@]}"; printf '\n'
(( apply )) || exit 0

need id qm curl sha256sum qemu-img mktemp rm df awk xz
[[ $(id -u) == 0 ]] || fail 'Apply requires root.'
read -r -p "Type CREATE $vmid to proceed: " answer || exit 0
[[ $answer == "CREATE $vmid" ]] || exit 0
umask 077
stage=$(mktemp -d /var/tmp/proxmoxscripts-vm.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
[[ $stage =~ ^/[A-Za-z0-9./_-]+$ ]] || fail 'Invalid private staging path.'
available=$(df -B1 --output=avail "$stage" | awk 'NR == 2 {print $1}')
if [[ ! $available =~ ^[0-9]{1,16}$ ]] || (( available < (disk + 2) * 1073741824 )); then
  fail 'Insufficient staging capacity.'
fi
image="$stage/disk.qcow2"
curl --disable -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 --connect-timeout 10 \
  --max-time 1800 --max-filesize 4294967296 -o "$stage/download.xz" "$url" || fail 'Image download failed.'
printf '%s  %s\n' "$digest" "$stage/download.xz" | sha256sum --check --status || fail 'Image checksum mismatch.'
xz -dc -- "$stage/download.xz" >"$image" || fail 'Image decompression failed.'
qemu-img info --output=json -f qcow2 "$image" |
  jq -e --argjson size "$(( disk * 1073741824 ))" '.format == "qcow2" and
      .["backing-filename"] == null and .["format-specific"].data["data-file"] == null and
      .["virtual-size"] > 0 and .["virtual-size"] <= $size' >/dev/null ||
  fail 'Image format, external data or virtual size is incompatible.'

qemu-img resize -f qcow2 "$image" "${disk}G" || fail 'Could not prepare expanded image.'
preflight
build_command "$image"
"${create[@]}" || fail 'Import or VM creation failed. Inspect the Proxmox task before retrying. Partial resources may remain.'
printf 'Created stopped VM %s. Review it in Proxmox before starting.\n' "$vmid"
