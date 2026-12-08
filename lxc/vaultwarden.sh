#!/usr/bin/env bash
# Experimental standalone vaultwarden LXC installer for Proxmox VE 9.
set -euo pipefail

readonly APP='vaultwarden' DEFAULT_CORES=4 DEFAULT_MEMORY=4096 DEFAULT_DISK=32
readonly SUMMARY='Compile Vaultwarden 1.37.5 with SQLite and install web vault 2026.10.1. Leave service stopped for HTTPS setup.'

# This block runs only inside the newly created guest after confirmation.
install_in_guest() {
  pct exec "$1" --keep-env 0 -- bash -seu -o pipefail <<'GUEST_SETUP'
set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates curl git build-essential pkg-config libssl-dev libsqlite3-dev gnupg
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
base=https://github.com/dani-garcia/bw_web_builds/releases/download/v2026.10.1
curl -fsSLo web.tgz "$base/bw_web_v2026.10.1.tar.gz"
echo '354de9056c871e48db84975985e7d57c111ac6537bd4e4720488019e8638060f  web.tgz' | sha256sum -c -
curl -fsSLo web.asc "$base/bw_web_v2026.10.1.tar.gz.asc"
key=13BB3A34C9E380258CE43D595CB150B31F6426BC
curl -fsSLo signer.asc "https://keys.openpgp.org/vks/v1/by-fingerprint/$key"
gpg --batch --homedir "$tmp" --import signer.asc
gpg --batch --homedir "$tmp" --export "$key" > trusted.gpg
[[ -s trusted.gpg ]]
gpgv --keyring "$tmp/trusted.gpg" web.asc web.tgz
useradd --system --user-group --create-home --home-dir /var/lib/vw-build --shell /usr/sbin/nologin vw-build
as_builder() { runuser -u vw-build -- env HOME=/var/lib/vw-build "$@"; }
cd /var/lib/vw-build
as_builder curl -fsSLo rustup-init https://static.rust-lang.org/rustup/archive/1.29.3/x86_64-unknown-linux-gnu/rustup-init
echo 'b1c8cb14e30889e7e2999e6b69e62d9e9b9ffc0f4df8180564d306d9680e6c55  rustup-init' | sha256sum -c -
as_builder chmod 0700 rustup-init
as_builder ./rustup-init -y --profile minimal --no-modify-path --default-toolchain 1.99.1
as_builder git clone --depth 1 --branch 1.37.5 https://github.com/dani-garcia/vaultwarden.git source
cd source
[[ $(as_builder git rev-parse HEAD) == 6ed6921cc2b0e03b4d74189574d2a5e71c512e97 ]]
as_builder /var/lib/vw-build/.cargo/bin/cargo +1.99.1 build --locked --release --features sqlite --jobs 2
install -d /opt/vaultwarden
install -m 0755 target/release/vaultwarden /opt/vaultwarden/vaultwarden
cd "$tmp"
tar xf web.tgz --no-same-owner -C /opt/vaultwarden
test -f /opt/vaultwarden/web-vault/index.html
useradd --system --user-group --home-dir /var/lib/vaultwarden --shell /usr/sbin/nologin vaultwarden
install -d -m 0700 -o vaultwarden -g vaultwarden /var/lib/vaultwarden
install -m 0600 /dev/null /etc/vaultwarden.env
cat >/etc/vaultwarden.env <<'ENVFILE'
ROCKET_ADDRESS=127.0.0.1
ROCKET_PORT=8000
SIGNUPS_ALLOWED=false
WEB_VAULT_FOLDER=/opt/vaultwarden/web-vault
DATA_FOLDER=/var/lib/vaultwarden
ENVFILE
cat >/etc/systemd/system/vaultwarden.service <<'UNIT'
[Unit]
Description=Vaultwarden
After=network.target
[Service]
User=vaultwarden
Group=vaultwarden
UMask=0077
EnvironmentFile=/etc/vaultwarden.env
WorkingDirectory=/var/lib/vaultwarden
ExecStart=/opt/vaultwarden/vaultwarden
NoNewPrivileges=yes
ProtectSystem=full
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
printf '%s\n' vaultwarden-native-sqlite | install -m 0644 /dev/stdin /etc/proxmoxscripts-app
GUEST_SETUP
}

# Log only fixed messages and validated, non-secret context.
log() {
  local level=$1
  shift
  printf '[%s] %s\n' "$level" "$*" >&2
}

require_commands() {
  local name
  for name; do
    command -v "$name" >/dev/null || {
      log ERROR "Required command is missing: $name"
      return 1
    }
  done
}

# Whiptail uses 1 for No/Cancel and 255 for Escape or dialog errors.
dialog() {
  local status=0
  whiptail --title ProxmoxScripts "$@" 3>&1 1>&2 2>&3 || status=$?
  case "$status" in
    0|1|255) return "$status" ;;
    *) log ERROR "Whiptail failed (exit $status)."; return 2 ;;
  esac
}

choose() {
  local prompt=$1 entry selected
  local -a options=()
  shift
  for entry; do
    [[ -n $entry ]] && options+=("$entry" '')
  done
  if (( ${#options[@]} == 0 )); then
    log ERROR "No eligible choices for: $prompt"
    return 2
  fi
  selected=$(dialog --menu "$prompt" 18 76 9 "${options[@]}") || return "$?"
  for entry; do
    if [[ -n $entry && $selected == "$entry" ]]; then
      printf '%s\n' "$selected"
      return 0
    fi
  done
  log ERROR 'Whiptail returned an unknown selection.'
  return 2
}

input() {
  dialog --inputbox "$1" 10 76 "$2"
}

host_preflight() {
  require_commands pveversion pvesh hostname python3 || return 1
  HOST_VERSION=$(pveversion 2>/dev/null) || {
    log ERROR 'Could not read the Proxmox VE version.'
    return 1
  }
  if [[ ! $HOST_VERSION =~ ^pve-manager/9\. ]]; then
    log ERROR 'Proxmox VE 9 is required.'
    return 1
  fi
  NODE=$(hostname -s) || return 1
  [[ $NODE =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ ]] || {
    log ERROR 'The local node name is invalid.'
    return 1
  }
}

pve_json() {
  local endpoint=$1
  shift
  if ! pvesh get "$endpoint" "$@" --output-format json 2>/dev/null; then
    log ERROR "Could not query $endpoint. Check local Proxmox API access and node or cluster health."
    return 1
  fi
}

discover() {
  local kind=$1 endpoint=$2
  pve_json "$endpoint" | parse_config "$kind"
}

next_guest_id() {
  pve_json /cluster/nextid "$@" | parse_config id
}

# Parse Proxmox JSON and validate IPv4 CIDR using the installed Python standard library.
parse_config() {
  python3 -c 'import ipaddress
import json
import re
import sys

NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
TEMPLATE = rf"{NAME}:vztmpl/debian-(?:12|13)-[A-Za-z0-9_.+-]+\.tar\.(?:zst|gz|xz)"
HOST_LABEL = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"


def integer(value, low, high, label):
    if not re.fullmatch(r"[1-9][0-9]{0,8}", str(value)) or not low <= int(value) <= high:
        raise ValueError(f"{label} must be an integer from {low} to {high}.")
    return int(value)


def validate(args):
    vmid, hostname, cores, memory, disk, bridge, ip, gateway, vlan, zone, storage, template = args
    integer(vmid, 100, 999999999, "Guest ID")
    integer(cores, 1, 128, "CPU cores")
    integer(memory, 128, 1048576, "Memory in MiB")
    integer(disk, 1, 65536, "Disk in GiB")
    if len(hostname) > 253 or any(not re.fullmatch(HOST_LABEL, label) for label in hostname.split(".")):
        raise ValueError("Enter a valid DNS hostname.")
    if not re.fullmatch(NAME, bridge) or not re.fullmatch(NAME, storage):
        raise ValueError("Enter a valid bridge and storage identifier.")
    if not re.fullmatch(TEMPLATE, template):
        raise ValueError("Choose a Debian 12 or 13 LXC template.")
    if vlan:
        integer(vlan, 1, 4094, "VLAN")
    if ip == "dhcp":
        if gateway:
            raise ValueError("Leave the gateway empty for DHCP.")
    else:
        try:
            if not re.fullmatch(r"[0-9.]+/[0-9]{1,2}", ip):
                raise ValueError
            interface = ipaddress.IPv4Interface(ip)
            router = ipaddress.IPv4Address(gateway) if gateway else None
        except ValueError:
            raise ValueError("Enter an IPv4 address in CIDR notation and an optional IPv4 gateway.") from None
        network = interface.network
        if (interface.ip.is_unspecified or interface.ip.is_multicast or interface.ip.is_loopback
                or (network.prefixlen < 31 and interface.ip in (network.network_address, network.broadcast_address))):
            raise ValueError("Enter a usable guest IPv4 address.")
        if router is not None and (router not in network or router == interface.ip
                                   or router.is_unspecified or router.is_multicast or router.is_loopback
                                   or (network.prefixlen < 31 and router in (network.network_address, network.broadcast_address))):
            raise ValueError("The gateway must be a different usable address on the guest subnet.")
    if zone in ("UTC", "host"):
        return
    try:
        with open("/usr/share/zoneinfo/zone.tab", encoding="utf-8") as table:
            if any(line.rstrip("\n").split("\t")[2:3] == [zone]
                   for line in table if not line.lstrip().startswith("#")):
                return
    except OSError:
        raise ValueError("Could not read the Proxmox timezone list.") from None
    raise ValueError("Enter UTC, host, or a zone listed in /usr/share/zoneinfo/zone.tab.")


def discover(kind, data):
    if kind == "id":
        print(integer(data, 100, 999999999, "Guest ID"))
        return
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise ValueError("Expected a list of Proxmox API records.")
    values = set()
    for row in data:
        if kind in ("rootdir", "vztmpl"):
            name = row.get("storage", "")
            if row.get("active") == 1 and row.get("enabled") == 1 and kind in row.get("content", "").split(","):
                if re.fullmatch(NAME, name):
                    if kind == "vztmpl":
                        values.add(name)
                    else:
                        free = row["avail"]
                        if not re.fullmatch(r"0|[1-9][0-9]{0,18}", str(free)) or int(free) >= 2**63:
                            raise ValueError("Invalid available storage capacity.")
                        values.add(f"{name} {int(free)}")
        elif kind == "bridge":
            name = row.get("iface", "")
            if row.get("active") == 1 and row.get("type") in ("bridge", "OVSBridge") and re.fullmatch(NAME, name):
                values.add(name)
        elif kind == "template":
            name = row.get("volid", "")
            if re.fullmatch(TEMPLATE, name):
                values.add(name)
    for value in sorted(values):
        print(value)


def main():
    kind, *args = sys.argv[1:]
    try:
        if kind == "validate":
            validate(args)
        else:
            discover(kind, json.load(sys.stdin))
    except (TypeError, ValueError, KeyError):
        if kind != "validate":
            print(f"[ERROR] Invalid response while discovering {kind}.", file=sys.stderr)
            return 1
        raise
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        sys.exit(1)
' "$@"
}

lxc_plan() {
  local mode storage_json storage_data template_stores template_data store entry free
  local bridge_data vmid hostname cores memory disk bridge ip gateway vlan zone storage template available
  local -a storages=() templates=() bridges=()
  local -A free_bytes=()

  mode=$(choose 'LXC configuration mode' default advanced) || return "$?"
  vmid=$(next_guest_id) || return 2
  storage_json=$(pve_json "/nodes/$NODE/storage") || return 2
  storage_data=$(parse_config rootdir <<<"$storage_json") || return 2
  while read -r store free; do
    [[ -n $store ]] || continue
    storages+=("$store")
    free_bytes[$store]=$free
  done <<<"$storage_data"
  template_stores=$(parse_config vztmpl <<<"$storage_json") || return 2
  while read -r store; do
    [[ -n $store ]] || continue
    template_data=$(pve_json "/nodes/$NODE/storage/$store/content" --content vztmpl |
      parse_config template) || return 2
    while read -r entry; do
      [[ -z $entry ]] || templates+=("$entry")
    done <<<"$template_data"
  done <<<"$template_stores"
  bridge_data=$(discover bridge "/nodes/$NODE/network") || return 2
  mapfile -t bridges <<<"$bridge_data"

  storage=$(choose 'Container storage' "${storages[@]}") || return "$?"
  template=$(choose 'Local Debian template' "${templates[@]}") || return "$?"
  bridge=$(choose 'Active network bridge' "${bridges[@]}") || return "$?"
  hostname="$APP-$vmid"
  cores=$DEFAULT_CORES memory=$DEFAULT_MEMORY disk=$DEFAULT_DISK ip=dhcp gateway='' vlan='' zone=UTC
  if [[ $mode == advanced ]]; then
    vmid=$(input 'Guest ID' "$vmid") || return "$?"
    hostname="$APP-$vmid"
    hostname=$(input 'Hostname' "$hostname") || return "$?"
    cores=$(input 'CPU cores' "$cores") || return "$?"
    memory=$(input 'Memory (MiB)' "$memory") || return "$?"
    disk=$(input 'Disk (GiB)' "$disk") || return "$?"
    ip=$(input 'IPv4 CIDR or dhcp' "$ip") || return "$?"
    if [[ $ip != dhcp ]]; then
      gateway=$(input 'IPv4 gateway (optional)' "$gateway") || return "$?"
    fi
    vlan=$(input 'VLAN tag (optional)' "$vlan") || return "$?"
    zone=$(input 'Proxmox timezone' "$zone") || return "$?"
  fi

  if [[ $zone == Etc/UTC ]]; then zone=UTC; fi
  if ! parse_config validate "$vmid" "$hostname" "$cores" "$memory" "$disk" \
      "$bridge" "$ip" "$gateway" "$vlan" "$zone" "$storage" "$template"; then
    dialog --msgbox 'Invalid configuration. See the terminal diagnostics and start a new plan.' 9 72 || return "$?"
    return 2
  fi
  available=$(next_guest_id --vmid "$vmid") || {
    log ERROR 'The requested guest ID could not be confirmed free.'
    return 2
  }
  if [[ $available != "$vmid" ]]; then
    log ERROR 'Proxmox returned a different guest ID from the one requested.'
    return 2
  fi
  if (( disk * 1073741824 > free_bytes[$storage] )); then
    log ERROR 'Selected storage has insufficient free space for the requested disk.'
    return 2
  fi

  app_finish "$vmid" "$hostname" "$cores" "$memory" "$disk" "$storage" "$template" "$bridge" "$ip" "$gateway" "$vlan" "$zone"
}

app_finish() {
  local id=$1 hostname=$2 cores=$3 memory=$4 disk=$5 storage=$6 template=$7 bridge=$8 ip=$9
  local gateway=${10} vlan=${11} zone=${12} answer net preview
  [[ $template == *_amd64.tar.* ]] || { log ERROR 'Choose an amd64 Debian template.'; return 2; }
  net="name=eth0,bridge=$bridge,ip=$ip${gateway:+,gw=$gateway}${vlan:+,tag=$vlan},firewall=1"
  printf -v preview '%s\n' "Experimental $APP ($action)" "Create and start unprivileged CT $id ($hostname) on $NODE" \
    "Template: $template" "CPU: $cores  RAM: $memory MiB  Disk: $storage / $disk GiB" \
    "$net" "Timezone: $zone" "$SUMMARY" 'No host mounts, devices, nesting or host firewall changes.'
  if [[ $action == --dry-run ]]; then dialog --msgbox "$preview" 20 78; return; fi
  dialog --msgbox "$preview" 20 78 || return "$?"
  answer=$(input "Type guest ID $id to create and provision it." '') || return "$?"
  [[ $answer == "$id" ]] || { log INFO 'Cancelled.'; return 0; }
  [[ $(next_guest_id --vmid "$id") == "$id" ]] || { log ERROR 'Guest ID unavailable.'; return 1; }
  # pct create uses Proxmox locking and does not force replacement.
  pct create "$id" "$template" --unprivileged 1 --arch amd64 --ostype debian --hostname "$hostname" --cores "$cores" \
    --memory "$memory" --rootfs "$storage:$disk" --net0 "$net" --timezone "$zone" || return 1
  if ! pct start "$id" || ! install_in_guest "$id"; then
    log ERROR "Provisioning failed. Inspect CT $id and its journal. No automatic destruction."
    return 1
  fi
  log INFO "Provisioned CT $id. Follow docs/$APP.md for first use."
}

main() {
  local action=${1:---dry-run}
  if (( $# > 1 )); then
    printf 'Usage: bash %s.sh [--dry-run | --apply | --help]\n' "$APP" >&2
    return 2
  fi
  case $action in
    --help|-h) printf 'Usage: bash %s.sh [--dry-run | --apply | --help]\n' "$APP"; return 0 ;;
    --apply|--dry-run) ;;
    *) log ERROR 'Expected --dry-run, --apply or --help.'; return 2 ;;
  esac
  require_commands whiptail pct dpkg id
  [[ -t 0 && -t 2 ]] || { log ERROR 'Interactive terminal required.'; return 1; }
  if [[ $action == --apply && $(id -u) != 0 ]]; then
    log ERROR 'Apply requires root.'
    return 1
  fi
  [[ $(dpkg --print-architecture) == amd64 ]] || { log ERROR 'An amd64 PVE host is required.'; return 1; }
  host_preflight
  lxc_plan
}

main "$@"
