#!/usr/bin/env bash
# Standalone Docker VM installer for AMD64 Proxmox VE 9.
set -euo pipefail
export LC_ALL=C

usage() {
  cat <<'HELP'
Usage: bash docker-vm.sh --id ID --name NAME --storage STORAGE --bridge BRIDGE
       --build YYYYMMDD-N --sha512 DIGEST --key ED25519_PUBLIC_KEY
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
build='' digest='' public_key=''
mode=''
while (( $# )); do
  case $1 in
    --help|-h) usage; exit ;;
    --dry-run|--apply)
      [[ -z $mode || $mode == "$1" ]] || fail 'Choose one of --dry-run and --apply.'
      mode=$1
      if [[ $mode == --apply ]]; then apply=1; fi
      shift ;;
    --id|--name|--storage|--bridge|--cores|--memory|--disk|--vlan|--build|--sha512|--key)
      (( $# >= 2 )) || fail "Missing value for $1."
      case $1 in
        --id) vmid=$2 ;; --name) name=$2 ;; --storage) storage=$2 ;; --bridge) bridge=$2 ;;
        --cores) cores=$2 ;; --memory) memory=$2 ;; --disk) disk=$2 ;; --vlan) vlan=$2 ;;
        --build) build=$2 ;; --sha512) digest=$2 ;; --key) public_key=$2 ;;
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
[[ $build =~ ^[0-9]{8}-[0-9]+$ && $digest =~ ^[0-9a-f]{128}$ ]] ||
  fail 'Provide a dated Debian 13 cloud build and its independently reviewed SHA-512 digest.'
need ssh-keygen
[[ -f $public_key && -r $public_key ]] || fail 'Provide a readable Ed25519 public key.'
mapfile -t key_lines <"$public_key"
(( ${#key_lines[@]} == 1 )) || fail 'Expected exactly one public key.'
key=${key_lines[0]}
if [[ ! $key =~ ^ssh-ed25519\ [A-Za-z0-9+/]+=*(\ [^[:cntrl:]]*)?$ ]] ||
   ! ssh-keygen -l -f "$public_key" >/dev/null; then
  fail 'Invalid Ed25519 public key.'
fi
url="https://cloud.debian.org/images/cloud/trixie/$build/debian-13-generic-amd64-$build.qcow2"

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
marker="proxmoxscripts-docker-$vmid-$token"
build_command() {
  create=(qm create "$vmid" --name "$name" --memory "$memory" --cores "$cores"
    --net0 "$net" --scsihw virtio-scsi-single --scsi0 "$storage:0,import-from=$1"
    --boot order=scsi0 --description "$marker" --smbios1 "uuid=$token" --ostype l26
    --ide2 "$storage:cloudinit" --ipconfig0 ip=dhcp --ciuser debian --sshkeys "$2" --agent 1 --serial0 socket)
}
build_command '<verified-image>' '<reviewed-public-key>'
printf 'Image %s\nSHA-512 %s\n' "$url" "$digest"
printf 'Verify the image, expand virtual disk to %s GiB and leave the VM stopped. DHCP.\n' "$disk"
printf 'At first boot, install Debian docker.io and qemu-guest-agent.\n'
printf '%q ' "${create[@]}"; printf '\n'
(( apply )) || exit 0

need id qm curl sha512sum qemu-img mktemp rm df awk virt-customize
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
  --max-time 1800 --max-filesize 4294967296 -o "$image" "$url" || fail 'Image download failed.'
printf '%s  %s\n' "$digest" "$image" | sha512sum --check --status || fail 'Image checksum mismatch.'
qemu-img info --output=json -f qcow2 "$image" |
  jq -e --argjson size "$(( disk * 1073741824 ))" '.format == "qcow2" and
      .["backing-filename"] == null and .["format-specific"].data["data-file"] == null and
      .["virtual-size"] > 0 and .["virtual-size"] <= $size' >/dev/null ||
  fail 'Image format, external data or virtual size is incompatible.'
printf '%s\n' "$key" >"$stage/public.key"
firstboot=$(cat <<'GUEST'
set -eu
grep -Fxq 'ID=debian' /etc/os-release
grep -Eq '^VERSION_ID=("13"|13)$' /etc/os-release
apt-get -o Acquire::Retries=3 update
DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=120 -o Acquire::Retries=3 \
  --no-allow-unauthenticated install -y docker.io qemu-guest-agent
systemctl enable --now docker
# On Debian the guest agent is activated by the virtio port through udev.
systemctl start qemu-guest-agent
systemctl is-active --quiet docker
systemctl is-active --quiet qemu-guest-agent
GUEST
)
printf -v firstboot '%s\nprintf "%%s\\n" %s > /etc/proxmoxscripts-docker-id\n' "$firstboot" "$marker"
virt-customize --format qcow2 -a "$image" --no-network --firstboot-command "$firstboot" ||
  fail 'Could not prepare first boot.'
qemu-img resize -f qcow2 "$image" "${disk}G" || fail 'Could not prepare expanded image.'
preflight
build_command "$image" "$stage/public.key"
"${create[@]}" || fail 'Import or VM creation failed. Inspect the Proxmox task before retrying. Partial resources may remain.'
printf 'Created stopped VM %s. Review it in Proxmox before starting.\n' "$vmid"
