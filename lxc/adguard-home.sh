#!/usr/bin/env bash

readonly ADGUARD_VERSION=v1.0.0
readonly ADGUARD_ASSET=AdGuardHome_linux_amd64.tar.gz
readonly ADGUARD_SHA256=19e023d98eb42eb1cdbfd6e4b6ebc937dade59e969506c62eafb3a3d6d2c1e4f

adguard_download() {
  local directory=$1 url
  url="https://github.com/AdguardTeam/AdGuardHome/releases/download/$ADGUARD_VERSION/$ADGUARD_ASSET"
  curl --disable --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --tlsv1.2 --connect-timeout 10 --max-time 120 --max-filesize 16000000 \
    --output "$directory/$ADGUARD_ASSET" "$url" || return 1
  (
    cd -- "$directory" || exit 1
    printf '%s  %s\n' "$ADGUARD_SHA256" "$ADGUARD_ASSET" | sha256sum --check --status
  ) || return 1
  # Extract only the verified binary to a fixed private path.
  tar -xOzf "$directory/$ADGUARD_ASSET" ./AdGuardHome/AdGuardHome >"$directory/AdGuardHome" &&
    [[ -s $directory/AdGuardHome ]]
}

adguard_home_install() (
  local vmid=$1 hostname=$2 cores=$3 memory=$4 disk=$5 bridge=$6 ip=$7 gateway=$8 vlan=$9
  shift 9
  local zone=$1 storage=$2 template=$3 preview=$4
  local directory net available fresh_storage free_bytes fresh_bridges candidate free
  local -a create start account binary unit enable

  if [[ $(id -u) != 0 ]]; then
    log ERROR 'Run the apply workflow as root on Proxmox VE.'
    return 2
  fi
  require_commands pct curl sha256sum tar mktemp rm dpkg grep || return 2
  if [[ $(dpkg --print-architecture) != amd64 || $template != *_amd64.tar.* ]]; then
    log ERROR 'AdGuard Home installation requires an AMD64 host and AMD64 Debian template.'
    return 2
  fi
  umask 077
  directory=$(mktemp -d "${TMPDIR:-/tmp}/proxmox-adguard.XXXXXXXX") || return 2
  trap 'rm -rf -- "$directory"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  net="name=eth0,bridge=$bridge,ip=$ip,ip6=manual"
  [[ -z $gateway ]] || net+=",gw=$gateway"
  [[ -z $vlan ]] || net+=",tag=$vlan"
  create=(pct create "$vmid" "$template" --arch amd64 --ostype debian --unprivileged 1
    --hostname "$hostname" --cores "$cores" --memory "$memory" --rootfs "$storage:$disk"
    --net0 "$net" --timezone "$zone")
  start=(pct start "$vmid")
  account=(pct exec "$vmid" -- useradd --system --user-group --no-create-home
    --shell /usr/sbin/nologin adguardhome)
  binary=(pct push "$vmid" "$directory/AdGuardHome" /usr/local/bin/AdGuardHome --perms 0755)
  unit=(pct push "$vmid" "$ROOT/lxc/adguard-home.service" /etc/systemd/system/adguard-home.service --perms 0644)
  enable=(pct exec "$vmid" -- systemctl enable --now adguard-home.service)

  {
    printf '%s\n\n' "$preview"
    printf 'Download and verify AdGuard Home %s before running:\n' "$ADGUARD_VERSION"
    printf '%q ' "${create[@]}"; printf '\n'
    printf '%q ' "${start[@]}"; printf '\n'
    printf '%q ' "${account[@]}"; printf '\n'
    printf '%q ' "${binary[@]}"; printf '\n'
    printf '%q ' "${unit[@]}"; printf '\n'
    printf '%q ' "${enable[@]}"; printf '\n'
  } >"$directory/plan" || return 2
  dialog --textbox "$directory/plan" 22 78 || return "$?"
  dialog --defaultno --yesno "Create guest $vmid and start AdGuard Home on the selected network?" 10 72 ||
    return "$?"

  if ! adguard_download "$directory"; then
    log ERROR 'AdGuard Home download, checksum verification, or binary extraction failed.'
    return 2
  fi
  fresh_storage=$(discover rootdir "/nodes/$NODE/storage") || return 2
  while read -r candidate free; do
    if [[ $candidate == "$storage" ]]; then
      free_bytes=$free
      break
    fi
  done <<<"$fresh_storage"
  if [[ -z ${free_bytes:-} ]] || (( disk * 1073741824 > free_bytes )); then
    log ERROR 'The selected storage is unavailable or no longer has enough capacity.'
    return 2
  fi
  if ! fresh_bridges=$(discover bridge "/nodes/$NODE/network") ||
      ! grep -Fxq -- "$bridge" <<<"$fresh_bridges"; then
    log ERROR 'The selected bridge is no longer available.'
    return 2
  fi
  if ! available=$(next_guest_id --vmid "$vmid") || [[ $available != "$vmid" ]]; then
    log ERROR 'The guest ID could not be confirmed free.'
    return 2
  fi
  # pct create uses Proxmox's guest locking and is invoked without force.
  if ! "${create[@]}"; then
    log ERROR 'Guest creation failed. Inspect Proxmox task output and guest ownership before retrying.'
    return 2
  fi
  if ! "${start[@]}" || ! "${account[@]}" || ! "${binary[@]}" || ! "${unit[@]}" || ! "${enable[@]}"; then
    log ERROR "Setup failed after creating guest $vmid. Inspect it in Proxmox before retrying. It was left in place."
    return 2
  fi
  log INFO "Started the AdGuard Home service in guest $vmid. Open its address on TCP port 3000 for setup."
  dialog --msgbox "Started the AdGuard Home service in guest $vmid. Find its address in Proxmox and open http://GUEST_IP:3000 from your management network." 12 72
)
