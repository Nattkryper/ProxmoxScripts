#!/usr/bin/env bash
# Standalone AdGuard Home installer for an unprivileged Debian LXC on PVE 9.
set -euo pipefail
export LC_ALL=C

readonly release=v1.0.0 asset=AdGuardHome_linux_amd64.tar.gz
readonly checksum=19e023d98eb42eb1cdbfd6e4b6ebc937dade59e969506c62eafb3a3d6d2c1e4f
readonly release_url="https://github.com/AdguardTeam/AdGuardHome/releases/download/$release/$asset"

usage() {
  cat <<'HELP'
Usage: bash adguard-home.sh --id ID --name NAME --storage STORAGE --bridge BRIDGE
       --template TEMPLATE_STORAGE:debian-13-standard_VERSION_amd64.tar.zst [options]
Options:
  --list                     List available IDs, storage and bridges
  --cores N --memory MIB --disk GIB       Defaults are 2 / 1024 / 8
  --ip dhcp|ADDRESS/PREFIX --gateway IP --vlan TAG --timezone ZONE (default: UTC)
  --download-template        Permit the previewed pveam download if missing locally
  --dry-run                  Default. Print the plan without downloads or writes
  --apply                    Type CREATE ID to authorize the reviewed plan
Run on x86-64 Proxmox VE 9 with Bash, jq, and the standard PVE commands.
HELP
}
fail() { printf '[ERROR] %s\n' "$*" >&2; exit 1; }
need() { for cmd; do command -v "$cmd" >/dev/null || fail "Missing required command: $cmd"; done; }
pve() { local endpoint=$1; shift; pvesh get "$endpoint" "$@" --output-format json; }
print_command() { printf '%q ' "$@"; printf '\n'; }
name_ok() { [[ $1 =~ ^[A-Za-z][A-Za-z0-9-]{0,30}$ ]]; }
number() { [[ $1 =~ ^[1-9][0-9]{0,8}$ ]] && (( $1 >= $2 && $1 <= $3 )); }

ipv4() {
  local part a b c d
  [[ $1 =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || return 1
  IFS=. read -r a b c d <<<"$1"
  for part in "$a" "$b" "$c" "$d"; do
    [[ $part == 0 || $part != 0* ]] && (( 10#$part <= 255 )) || return 1
  done
  printf '%s\n' "$(( (10#$a << 24) + (10#$b << 16) + (10#$c << 8) + 10#$d ))"
}

validate_network() {
  local address bits host_ip mask subnet broadcast gateway_ip
  [[ -z $vlan ]] || number "$vlan" 1 4094 || fail 'Invalid VLAN.'
  if [[ $ip == dhcp ]]; then
    [[ -z $gateway ]] || fail 'A gateway requires static addressing.'
    return
  fi
  [[ $ip == */* ]] || fail 'Specify static IPv4 in CIDR notation.'
  address=${ip%/*}; bits=${ip##*/}
  number "$bits" 1 30 || fail 'Prefix must be between 1 and 30.'
  host_ip=$(ipv4 "$address") || fail 'Invalid static IPv4 address.'
  mask=$(( 0xffffffff ^ ((1 << (32 - bits)) - 1) ))
  subnet=$(( host_ip & mask )); broadcast=$(( subnet | (0xffffffff ^ mask) ))
  (( host_ip > subnet && host_ip < broadcast )) || fail 'Invalid host IPv4 address.'
  if [[ -n $gateway ]]; then
    gateway_ip=$(ipv4 "$gateway") || fail 'Invalid gateway IPv4 address.'
    (( gateway_ip > subnet && gateway_ip < broadcast && gateway_ip != host_ip )) ||
      fail 'Gateway must be a distinct usable IPv4 address in the same subnet.'
  fi
}

preflight() {
  pve /cluster/nextid --vmid "$vmid" | jq -e --arg id "$vmid" 'tostring == $id' >/dev/null ||
    fail "Guest ID $vmid is unavailable."
  pve "/nodes/$node/storage" --content rootdir --enabled 1 |
    jq -e --arg s "$storage" --argjson size "$(( disk * 1073741824 ))" \
      'any(.[]; .storage == $s and .active == 1 and .avail >= $size)' >/dev/null ||
    fail 'Root filesystem storage is inactive or lacks capacity.'
  pve "/nodes/$node/network" |
    jq -e --arg b "$bridge" 'any(.[]; .iface == $b and .active == 1 and
      (.type == "bridge" or .type == "OVSBridge"))' >/dev/null ||
    fail 'Selected bridge is unavailable.'
}

check_template() {
  local volumes
  pve "/nodes/$node/storage" --content vztmpl --enabled 1 |
    jq -e --arg s "$template_storage" 'any(.[]; .storage == $s and .active == 1)' >/dev/null ||
    fail 'Template storage is unavailable.'
  volumes=$(pve "/nodes/$node/storage/$template_storage/content" --content vztmpl) ||
    fail 'Could not query local templates.'
  jq -e 'type == "array"' <<<"$volumes" >/dev/null || fail 'Invalid template inventory.'
  found=0
  if jq -e --arg v "$volume" 'any(.[]; .volid == $v)' <<<"$volumes" >/dev/null; then
    found=1
  fi
}

write_unit() {
  cat >"$1" <<'UNIT'
[Unit]
Description=AdGuard Home DNS server
After=network-online.target
Wants=network-online.target

[Service]
Type=exec
User=adguardhome
Group=adguardhome
StateDirectory=adguardhome
StateDirectoryMode=0700
WorkingDirectory=/var/lib/adguardhome
ExecStart=/usr/local/bin/AdGuardHome --no-check-update -c /var/lib/adguardhome/AdGuardHome.yaml -w /var/lib/adguardhome
Restart=on-failure
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
UNIT
}

fetch_binary() {
  curl --disable -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 --connect-timeout 10 \
    --max-time 120 --max-filesize 16000000 -o "$stage/$asset" "$release_url" ||
    fail 'AdGuard Home release download failed.'
  printf '%s  %s\n' "$checksum" "$stage/$asset" | sha256sum --check --status ||
    fail 'AdGuard Home release checksum mismatch.'
  if ! tar -xOzf "$stage/$asset" ./AdGuardHome/AdGuardHome >"$stage/AdGuardHome" || [[ ! -s $stage/AdGuardHome ]]; then
    fail 'Could not extract the verified binary.'
  fi
}

setup_address() {
  local lines cidr
  if lines=$(pct exec "$vmid" -- ip -o -4 address show dev eth0 scope global); then
    while read -r _ _ _ cidr _; do
      if ipv4 "${cidr%/*}" >/dev/null; then
        printf 'Setup from the management network at http://%s:3000\n' "${cidr%/*}"
        return
      fi
    done <<<"$lines"
  fi
  printf 'Address pending. Check pct exec %s -- ip -4 addr show dev eth0, then open http://GUEST_IP:3000\n' "$vmid"
}

vmid='' hostname_arg='' storage='' bridge='' template='' gateway='' vlan=''
cores=2 memory=1024 disk=8 ip=dhcp zone=UTC apply=0 download=0 list=0
mode=''
while (( $# )); do
  case $1 in
    --help|-h) usage; exit ;;
    --dry-run|--apply)
      [[ -z $mode || $mode == "$1" ]] || fail 'Choose one of --dry-run and --apply.'
      mode=$1
      if [[ $mode == --apply ]]; then apply=1; fi
      shift ;;
    --list) list=1; shift ;;
    --download-template) download=1; shift ;;
    --id|--name|--storage|--bridge|--template|--cores|--memory|--disk|--ip|--gateway|--vlan|--timezone)
      (( $# >= 2 )) || fail "Missing value for $1."
      case $1 in
        --id) vmid=$2 ;; --name) hostname_arg=$2 ;; --storage) storage=$2 ;; --bridge) bridge=$2 ;;
        --template) template=$2 ;; --cores) cores=$2 ;; --memory) memory=$2 ;; --disk) disk=$2 ;;
        --ip) ip=$2 ;; --gateway) gateway=$2 ;; --vlan) vlan=$2 ;; --timezone) zone=$2 ;;
      esac
      shift 2 ;;
    *) fail 'Unknown option. Use --help.' ;;
  esac
done

need pveversion pvesh jq hostname dpkg
[[ $(pveversion) == pve-manager/9.* && $(dpkg --print-architecture) == amd64 ]] ||
  fail 'Requires AMD64 Proxmox VE 9.'
node=$(hostname -s)
[[ $node =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ ]] || fail 'Invalid node name.'
if (( list )); then
  printf 'Suggested ID\n'; pve /cluster/nextid
  printf 'Storage\n'; pve "/nodes/$node/storage"
  printf 'Network\n'; pve "/nodes/$node/network"
  exit
fi

if ! number "$vmid" 100 999999999 || ! number "$cores" 1 128 ||
   ! number "$memory" 512 262144 || ! number "$disk" 2 2048; then
  fail 'Invalid ID, core count, memory or disk size.'
fi
for label in "$hostname_arg" "$storage" "$bridge"; do name_ok "$label" || fail 'Invalid name, storage or bridge.'; done
# PVE accepts UTC, the special value host, or an exact zone.tab entry.
if [[ $zone == Etc/UTC ]]; then zone=UTC; fi
if [[ $zone != UTC && $zone != host ]]; then
  need awk
  if [[ ! $zone =~ ^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$ ]] ||
     ! awk -F '\t' -v zone="$zone" '$0 !~ /^#/ && $3 == zone { found=1 } END { exit !found }' /usr/share/zoneinfo/zone.tab; then
    fail 'Invalid Proxmox timezone. Use UTC, host, or a zone listed in /usr/share/zoneinfo/zone.tab.'
  fi
fi
validate_network
template_storage=${template%%:*}
template_file=${template#*:}
if ! name_ok "$template_storage" ||
   [[ ! $template_file =~ ^debian-(12|13)-standard_[0-9][0-9A-Za-z.+~_-]*_amd64\.tar\.(zst|gz|xz)$ ]]; then
  fail 'Specify TEMPLATE_STORAGE:FILE for an official Debian 12 or 13 AMD64 template.'
fi
volume="$template_storage:vztmpl/$template_file"
preflight
check_template
if (( ! found )); then
  (( download )) || fail 'Template absent. Install it separately or opt in with --download-template.'
  need pveam awk
  pveam available --section system |
    awk -v name="$template_file" '$1 == "system" && $2 == name { found=1 } END { exit !found }' ||
    fail 'Named template is absent from the local official PVE appliance catalogue.'
fi

net="name=eth0,bridge=$bridge,ip=$ip,ip6=manual"
[[ -z $gateway ]] || net+=",gw=$gateway"
[[ -z $vlan ]] || net+=",tag=$vlan"
create=(pct create "$vmid" "$volume" --arch amd64 --ostype debian --unprivileged 1
  --hostname "$hostname_arg" --cores "$cores" --memory "$memory" --rootfs "$storage:$disk"
  --net0 "$net" --timezone "$zone")
printf 'AdGuard Home %s using %s\nSHA-256 %s\n' "$release" "$release_url" "$checksum"
template_download_planned=$(( 1 - found ))
(( found )) || print_command pveam download "$template_storage" "$template_file"
print_command "${create[@]}"
print_command pct start "$vmid"
print_command pct exec "$vmid" -- useradd --system --user-group --no-create-home \
  --shell /usr/sbin/nologin adguardhome
print_command pct push "$vmid" '<verified-binary>' /usr/local/bin/AdGuardHome --perms 0755
print_command pct push "$vmid" '<inline-service>' /etc/systemd/system/adguard-home.service --perms 0644
print_command pct exec "$vmid" -- systemctl enable --now adguard-home.service
print_command pct exec "$vmid" -- systemctl is-active --quiet adguard-home.service
if (( ! apply )); then
  printf 'Preview complete. No template downloaded or container created.\n'
  exit 0
fi

need id pct curl sha256sum tar mktemp rm
[[ $(id -u) == 0 ]] || fail 'Apply requires root.'
if [[ -t 0 ]]; then
  printf 'Type CREATE %s to proceed, or press Enter to cancel: ' "$vmid"
fi
if ! IFS= read -r answer || [[ $answer != "CREATE $vmid" ]]; then
  printf '\nInstallation cancelled. No template downloaded or container created.\n'
  exit 0
fi
umask 077
stage=$(mktemp -d "${TMPDIR:-/tmp}/adguard-home.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
fetch_binary
write_unit "$stage/adguard-home.service"
preflight
check_template
if (( ! found )); then
  (( download )) || fail 'Template disappeared after confirmation.'
  # Only perform a template download that was specifically present in the preview.
  [[ $template_download_planned == 1 ]] || fail 'Template changed after confirmation. Review a fresh preview.'
  pveam download "$template_storage" "$template_file" || fail 'PVE template download failed.'
  check_template
  (( found )) || fail 'Downloaded template was not found on the selected storage.'
  preflight
fi
"${create[@]}" || fail 'Guest creation failed. Inspect task output before retrying.'
if ! pct start "$vmid" ||
   ! pct exec "$vmid" -- useradd --system --user-group --no-create-home --shell /usr/sbin/nologin adguardhome ||
   ! pct push "$vmid" "$stage/AdGuardHome" /usr/local/bin/AdGuardHome --perms 0755 ||
   ! pct push "$vmid" "$stage/adguard-home.service" /etc/systemd/system/adguard-home.service --perms 0644 ||
   ! pct exec "$vmid" -- systemctl enable --now adguard-home.service ||
   ! pct exec "$vmid" -- systemctl is-active --quiet adguard-home.service; then
  fail "Guest $vmid was left in place. Check the PVE task and pct exec $vmid -- journalctl -u adguard-home.service."
fi
printf 'Installation complete. Guest %s is running and adguard-home.service is active.\n' "$vmid"
setup_address
