#!/usr/bin/env bash
# Standalone experimental Mosquitto installer for Proxmox VE 9.
set +x
set -euo pipefail

usage() {
  printf '%s\n' 'Usage: bash mosquitto.sh [--dry-run | --apply | --help]' \
    'Dry run is the default. --apply requires root and explicit confirmation.' \
    'Requires an interactive PVE 9 shell, Whiptail, jq and a local Debian 12 or 13 template.'
}

error() { printf '[ERROR] %s\n' "$*" >&2; }

require_commands() {
  local program
  for program; do
    command -v "$program" >/dev/null || { error "Required command is missing: $program"; return 2; }
  done
}

dialog() {
  local status=0
  whiptail --title 'Mosquitto LXC (experimental)' "$@" 3>&1 1>&2 2>&3 || status=$?
  case "$status" in
    0|1|255) return "$status" ;;
    *) error "Whiptail failed (exit $status)."; return 2 ;;
  esac
}

choose() {
  local prompt=$1 item reply
  local -a options=()
  shift
  for item; do
    [[ -n $item ]] && options+=("$item" '')
  done
  if (( ${#options[@]} == 0 )); then
    error "No eligible choices for: $prompt"
    return 2
  fi
  reply=$(dialog --menu "$prompt" 18 76 9 "${options[@]}") || return "$?"
  for item; do
    if [[ -n $item && $reply == "$item" ]]; then
      printf '%s\n' "$reply"
      return 0
    fi
  done
  error 'Whiptail returned an unknown selection.'
  return 2
}

input() { dialog --inputbox "$1" 10 76 "$2"; }

pve_json() {
  local endpoint=$1
  shift
  if ! pvesh get "$endpoint" "$@" --output-format json 2>/dev/null; then
    error "Could not query $endpoint. Check PVE permissions and node or cluster health."
    return 2
  fi
}

readonly NAME_PATTERN='\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\z'
readonly TEMPLATE_PATTERN='\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}:vztmpl/debian-(12|13)-[A-Za-z0-9_.+-]+\.tar\.(zst|gz|xz)\z'

storage_choices() {
  local content=$1 disk=${2:-0}
  jq -r --arg content "$content" --arg pattern "$NAME_PATTERN" --argjson disk "$disk" '
    if type != "array" then error("invalid storage response") else . end
    | map(select(.active == 1 and .enabled == 1)
          | select((.content | split(",") | index($content)) != null)
          | select(.storage | test($pattern))
          | select($content != "rootdir" or ((.avail | type) == "number" and .avail >= ($disk * 1073741824)))
          | .storage)
    | unique[]'
}

bridge_choices() {
  pve_json "/nodes/$NODE/network" |
    jq -r --arg pattern "$NAME_PATTERN" '
      if type != "array" then error("invalid network response") else . end
      | map(select(.active == 1 and (.type == "bridge" or .type == "OVSBridge"))
            | .iface | select(test($pattern)))
      | unique[]'
}

template_choices() {
  local store=$1
  pve_json "/nodes/$NODE/storage/$store/content" --content vztmpl |
    jq -r --arg pattern "$TEMPLATE_PATTERN" --arg store "$store" '
      if type != "array" then error("invalid template response") else . end
      | map(.volid | select(test($pattern) and startswith($store + ":")))
      | unique[]'
}

in_choices() {
  local choice
  while IFS= read -r choice; do
    [[ $choice != "$1" ]] || return 0
  done <<< "$2"
  return 1
}

integer() {
  [[ $1 =~ ^[1-9][0-9]{0,8}$ ]] && (( $1 >= $2 && $1 <= $3 ))
}

next_guest_id() {
  local id
  id=$(pve_json /cluster/nextid "$@" | jq -r 'if type == "number" or type == "string" then . else error("invalid guest ID") end') ||
    return 2
  integer "$id" 100 999999999 || { error 'Invalid guest ID from Proxmox.'; return 2; }
  printf '%s\n' "$id"
}

guest_id_available() {
  local available
  if ! available=$(next_guest_id --vmid "$1") || [[ $available != "$1" ]]; then
    error "Guest ID $1 could not be confirmed free."
    return 2
  fi
}

ipv4_number() {
  local address=$1 octet number=0
  local -a octets
  [[ $address =~ ^(0|[1-9][0-9]{0,2})(\.(0|[1-9][0-9]{0,2})){3}$ ]] || return 1
  IFS=. read -ra octets <<< "$address"
  for octet in "${octets[@]}"; do
    (( octet <= 255 )) || return 1
    number=$(( (number << 8) | octet ))
  done
  # Reject unspecified, loopback, multicast and the limited broadcast address.
  (( number != 0 && number != 0xffffffff && number >> 24 != 127 && number >> 28 != 14 )) || return 1
  printf '%s\n' "$number"
}

valid_network() {
  local ip=$1 gateway=$2 address prefix mask network broadcast router
  if [[ $ip == dhcp ]]; then
    [[ -z $gateway ]]
    return
  fi
  [[ $ip =~ ^([0-9.]+)/(0|[1-9][0-9]?)$ ]] || return 1
  prefix=${BASH_REMATCH[2]}
  address=$(ipv4_number "${BASH_REMATCH[1]}") || return 1
  (( prefix <= 32 )) || return 1
  mask=$(( (0xffffffff << (32 - prefix)) & 0xffffffff ))
  network=$(( address & mask ))
  broadcast=$(( network | (0xffffffff ^ mask) ))
  if (( prefix < 31 && (address == network || address == broadcast) )); then
    return 1
  fi
  [[ -n $gateway ]] || return 0
  router=$(ipv4_number "$gateway") || return 1
  (( (router & mask) == network && router != address &&
     (prefix >= 31 || (router != network && router != broadcast)) ))
}

validate_settings() {
  local guest_name=$2 label
  local -a labels
  if ! integer "$1" 100 999999999 || ! integer "$3" 1 128 ||
      ! integer "$4" 128 1048576 || ! integer "$5" 1 65536; then
    error 'Invalid guest ID, CPU, memory or disk size.'; return 2
  fi
  if [[ ! $guest_name =~ ^[A-Za-z0-9.-]{1,253}$ || $guest_name == *. ]]; then
    error 'Enter a valid DNS hostname.'; return 2
  fi
  IFS=. read -ra labels <<< "$guest_name"
  for label in "${labels[@]}"; do
    [[ $label =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$ ]] ||
      { error 'Enter a valid DNS hostname.'; return 2; }
  done
  if ! valid_network "$6" "$7"; then
    error 'Enter DHCP or a usable IPv4 CIDR with an optional same-subnet gateway.'; return 2
  fi
  if [[ -n $8 ]] && ! integer "$8" 1 4094; then
    error 'VLAN must be 1 to 4094.'; return 2
  fi
  if [[ $9 != UTC && $9 != host ]]; then
    if [[ ! $9 =~ ^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$ ]] ||
       ! awk -F '\t' -v zone="$9" '$0 !~ /^#/ && $3 == zone { found=1 } END { exit !found }' /usr/share/zoneinfo/zone.tab; then
      error 'Enter UTC, host, or a zone listed in /usr/share/zoneinfo/zone.tab.'; return 2
    fi
  fi
}

configure_guest() {

  pct exec "$1" --keep-env 0 -- bash -s <<'GUEST'
#!/usr/bin/env bash
# Executed only inside the newly created Debian guest.
set +x
set -euo pipefail
[[ ! -e /etc/mosquitto && ! -e /root/mqtt-client.conf ]] || {
  echo 'Existing broker configuration or client credential found. Inspect the guest.' >&2
  exit 1
}
systemctl mask mosquitto.service
export DEBIAN_FRONTEND=noninteractive
apt-get -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends mosquitto mosquitto-clients openssl ca-certificates
umask 077
work=$(mktemp -d /run/mosquitto-setup.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
password=$(openssl rand -hex 32)
printf 'mqtt-client:%s\n' "$password" > "$work/passwd"
if ! mosquitto_passwd -U "$work/passwd" >/dev/null 2>&1; then
  echo 'Could not generate the broker password hash.' >&2
  exit 1
fi
install -o root -g mosquitto -m 0640 "$work/passwd" /etc/mosquitto/passwd
printf '%s\n' '-u mqtt-client' "-P $password" > /root/mqtt-client.conf
unset password
cat > /etc/mosquitto/conf.d/local-network.conf <<'CONFIG'
listener 1883 0.0.0.0
allow_anonymous false
password_file /etc/mosquitto/passwd
CONFIG
chmod 0644 /etc/mosquitto/conf.d/local-network.conf
systemctl unmask mosquitto.service
systemctl enable --now mosquitto.service
systemctl is-active --quiet mosquitto.service

# Use client config files so the credential is absent from process arguments.
# Check a QoS 1 acknowledgement on a non-retained loopback publish.
opts=(-h 127.0.0.1 -p 1883 -V mqttv311 -q 1 -t 'proxmoxscripts/install-check' -n)
mkdir "$work/anonymous"
status=0
XDG_CONFIG_HOME="$work/anonymous" timeout 10 mosquitto_pub "${opts[@]}" >/dev/null 2>&1 || status=$?
if [[ $status != 5 ]]; then
  echo 'Expected the broker to refuse an anonymous MQTT connection.' >&2
  exit 1
fi
install -m 0600 /root/mqtt-client.conf "$work/mosquitto_pub"
if ! XDG_CONFIG_HOME="$work" timeout 10 mosquitto_pub "${opts[@]}" >/dev/null 2>&1; then
  echo 'Authenticated MQTT loopback check failed.' >&2
  exit 1
fi
echo 'MQTT loopback checks passed: anonymous refused, authenticated publish acknowledged.'
GUEST
}

create_guest() {
  local vmid=$1 hostname=$2 cores=$3 memory=$4 disk=$5 storage=$6 template=$7 net=$8 zone=$9
  if ! pct create "$vmid" "$template" --hostname "$hostname" --unprivileged 1 \
      --cores "$cores" --memory "$memory" --rootfs "$storage:$disk" --net0 "$net" --timezone "$zone"; then
    error "Creation failed. Inspect CT $vmid and the PVE task log before retrying."
    return 2
  fi
  if ! pct start "$vmid" || ! configure_guest "$vmid"; then
    error "Setup incomplete in CT $vmid. Inspect the PVE task log, guest service and docs/mosquitto.md."
    return 2
  fi
  printf '[INFO] Broker active in CT %s. Initial credential is in guest /root/mqtt-client.conf.\n' "$vmid"
}

plan() {
  local action=$1 mode vmid hostname storage template bridge store
  local storage_json root_stores template_stores templates bridges preview net
  local cores=2 memory=1024 disk=8 ip=dhcp gateway='' vlan='' zone=UTC
  local -a options=() discovered=()
  mode=$(choose 'LXC configuration mode' default advanced) || return "$?"
  vmid=$(next_guest_id) || return 2
  storage_json=$(pve_json "/nodes/$NODE/storage") || return 2
  root_stores=$(storage_choices rootdir <<<"$storage_json") || return 2
  template_stores=$(storage_choices vztmpl <<<"$storage_json") || return 2
  while IFS= read -r store; do
    [[ -n $store ]] || continue
    templates=$(template_choices "$store") || return 2
    [[ -z $templates ]] || discovered+=("$templates")
  done <<< "$template_stores"
  bridges=$(bridge_choices) || return 2

  mapfile -t options <<< "$root_stores"
  storage=$(choose 'Container storage' "${options[@]}") || return "$?"
  mapfile -t options <<< "$(printf '%s\n' "${discovered[@]}")"
  template=$(choose 'Local Debian template' "${options[@]}") || return "$?"
  mapfile -t options <<< "$bridges"
  bridge=$(choose 'Active network bridge' "${options[@]}") || return "$?"

  hostname="mosquitto-$vmid"
  if [[ $mode == advanced ]]; then
    vmid=$(input 'Guest ID' "$vmid") || return "$?"
    hostname=$(input 'Hostname' "mosquitto-$vmid") || return "$?"
    cores=$(input 'CPU cores' "$cores") || return "$?"
    memory=$(input 'Memory (MiB)' "$memory") || return "$?"
    disk=$(input 'Disk (GiB)' "$disk") || return "$?"
    ip=$(input 'IPv4 CIDR or dhcp' "$ip") || return "$?"
    if [[ $ip != dhcp ]]; then gateway=$(input 'IPv4 gateway (optional)' "$gateway") || return "$?"; fi
    vlan=$(input 'VLAN tag (optional)' "$vlan") || return "$?"
    zone=$(input 'Proxmox timezone' "$zone") || return "$?"
  fi
  if [[ $zone == Etc/UTC ]]; then zone=UTC; fi
  validate_settings "$vmid" "$hostname" "$cores" "$memory" "$disk" "$ip" "$gateway" "$vlan" "$zone" || return 2
  guest_id_available "$vmid" || return 2
  root_stores=$(storage_choices rootdir "$disk" <<<"$storage_json") || return 2
  in_choices "$storage" "$root_stores" || { error 'Selected storage has insufficient free space.'; return 2; }

  net="name=eth0,bridge=$bridge,ip=$ip,firewall=1"
  [[ -z $gateway ]] || net+=",gw=$gateway"
  [[ -z $vlan ]] || net+=",tag=$vlan"
  printf -v preview '%s\n' \
    "Node: $NODE" "Guest ID: $vmid" "Hostname: $hostname" "CPU cores: $cores" \
    "Memory: $memory MiB" "Disk: $disk GiB on $storage" "Template: $template" \
    "Network: $net" "Timezone: $zone" 'Container: unprivileged' \
    'Start guest and install Mosquitto from its Debian package sources.' \
    'TCP 1883 on guest IPv4. Password required. No TLS.' \
    'Initial credential stays in the guest. Use a trusted LAN and firewall.'
  if [[ $action == dry-run ]]; then
    dialog --msgbox "Dry run. No changes."$'\n'"$preview" 24 78
    return "$?"
  fi
  dialog --msgbox "$preview" 24 78 || return "$?"
  dialog --defaultno --yesno "Create and start new guest $vmid and enable this LAN listener now?" 10 76 || return "$?"

  store=${template%%:*}
  storage_json=$(pve_json "/nodes/$NODE/storage") || return 2
  root_stores=$(storage_choices rootdir "$disk" <<<"$storage_json") || return 2
  template_stores=$(storage_choices vztmpl <<<"$storage_json") || return 2
  bridges=$(bridge_choices) || return 2
  if ! in_choices "$storage" "$root_stores" || ! in_choices "$store" "$template_stores" ||
      ! in_choices "$bridge" "$bridges"; then
    error 'Storage capacity, template storage or bridge availability changed. Review a new plan.'
    return 2
  fi
  templates=$(template_choices "$store") || return 2
  in_choices "$template" "$templates" || { error 'Template is no longer available.'; return 2; }
  guest_id_available "$vmid" || return 2
  create_guest "$vmid" "$hostname" "$cores" "$memory" "$disk" "$storage" "$template" "$net" "$zone"
}

main() {
  local action=dry-run version status=0
  if (( $# > 1 )); then usage >&2; return 2; fi
  case "${1:---dry-run}" in
    --help|-h) usage; return 0 ;;
    --dry-run) ;;
    --apply) action=apply ;;
    *) usage >&2; return 2 ;;
  esac
  require_commands whiptail jq pveversion pvesh hostname || return 2
  [[ -t 0 && -t 2 ]] || { error 'An interactive terminal is required for Whiptail.'; return 2; }
  version=$(pveversion 2>/dev/null) || { error 'Could not read the Proxmox VE version.'; return 2; }
  [[ $version =~ ^pve-manager/9\. ]] || { error 'Proxmox VE 9 is required.'; return 2; }
  NODE=$(hostname -s) || return 2
  [[ $NODE =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ ]] || { error 'Invalid local node name.'; return 2; }
  if [[ $action == apply ]]; then
    require_commands pct id || return 2
    [[ $(id -u) == 0 ]] || { error 'Apply requires root on the PVE node.'; return 2; }
  fi
  plan "$action" || status=$?
  case "$status" in
    0|1|255) return 0 ;;
    *) return "$status" ;;
  esac
}

main "$@"
