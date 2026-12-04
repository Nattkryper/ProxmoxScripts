#!/usr/bin/env bash

app_main() {
  if (( $# < 1 || $# > 2 )); then
    log ERROR 'Usage: bash install.sh --app APPLICATION [--dry-run|--apply]'
    return 2
  fi
  local app=$1 action=${2:---dry-run} summary cores memory disk
  case $app in
    jellyfin) cores=2 memory=2048 disk=16
      summary='Install Jellyfin 12.4 from its signed APT repository. Start HTTP on port 8096. Software transcoding, guest-local media.' ;;
    zigbee2mqtt) cores=2 memory=2048 disk=12
      summary='Build Zigbee2MQTT 2.14.4 with Node 24.23.0. Leave service stopped for private broker and coordinator configuration.' ;;
    vaultwarden) cores=4 memory=4096 disk=32
      summary='Compile Vaultwarden 1.37.5 (SQLite), install web vault 2026.10.1. Leave service stopped for HTTPS setup.' ;;
    nginx-proxy-manager) cores=4 memory=4096 disk=24
      summary='Build native Nginx Proxy Manager 2.17.1 on Debian 13. Leave both services stopped for setup.' ;;
    *) log ERROR 'Unknown application.'; return 2 ;;
  esac
  case $action in --apply|--dry-run) ;; *) return 2 ;; esac
  [[ -s $ROOT/lxc/$app.guest.sh ]] || { log ERROR "Module is unavailable in this checkout."; return 2; }
  require_commands whiptail pct dpkg
  [[ -t 0 && -t 2 ]] || { log ERROR 'Interactive terminal required.'; return 1; }
  if [[ $action == --apply && $EUID != 0 ]]; then log ERROR 'Apply requires root.'; return 1; fi
  [[ $(dpkg --print-architecture) == amd64 ]] || { log ERROR 'An amd64 PVE host is required.'; return 1; }
  host_preflight
  lxc_plan "$app" "$cores" "$memory" "$disk"
}

app_finish() {
  local id=$1 hostname=$2 cores=$3 memory=$4 disk=$5 storage=$6 template=$7 bridge=$8 ip=$9
  local gateway=${10} vlan=${11} zone=${12} answer net preview
  [[ $template == *_amd64.tar.* ]] || { log ERROR 'Choose an amd64 Debian template.'; return 2; }
  if [[ $app == nginx-proxy-manager && $template != *:vztmpl/debian-13-* ]]; then
    log ERROR 'Nginx Proxy Manager requires Debian 13.'
    return 2
  fi
  net="name=eth0,bridge=$bridge,ip=$ip${gateway:+,gw=$gateway}${vlan:+,tag=$vlan},firewall=1"
  printf -v preview '%s\n' "Experimental $app ($action)" "Create and start unprivileged CT $id ($hostname) on $NODE" \
    "Template: $template" "CPU: $cores  RAM: $memory MiB  Disk: $storage / $disk GiB" \
    "$net" "Timezone: $zone" "$summary" 'No host mounts, devices, nesting or host firewall changes.'
  if [[ $action == --dry-run ]]; then dialog --msgbox "$preview" 20 78; return; fi
  dialog --msgbox "$preview" 20 78 || return "$?"
  answer=$(input "Type guest ID $id to create and provision it." '') || return "$?"
  [[ $answer == "$id" ]] || { log INFO 'Cancelled.'; return 0; }
  [[ $(next_guest_id --vmid "$id") == "$id" ]] || { log ERROR 'Guest ID unavailable.'; return 1; }
  pct create "$id" "$template" --unprivileged 1 --arch amd64 --ostype debian --hostname "$hostname" --cores "$cores" \
    --memory "$memory" --rootfs "$storage:$disk" --net0 "$net" --timezone "$zone" || return 1
  if ! pct start "$id" || ! pct exec "$id" --keep-env 0 -- bash -seu -o pipefail < "$ROOT/lxc/$app.guest.sh"; then
    log ERROR "Provisioning failed. Inspect CT $id and its journal. No automatic destruction."
    return 1
  fi
  log INFO "Provisioned CT $id. Follow docs/$app.md for first use."
}
