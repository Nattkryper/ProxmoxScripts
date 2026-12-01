#!/usr/bin/env bash

lxc_plan() {
  local application=$1 label header
  local mode storage_json storage_data template_stores template_data store entry free
  local bridge_data vmid hostname cores memory disk bridge ip gateway vlan zone storage template available
  local -a storages=() templates=() bridges=()
  local -A free_bytes=()

  mode=$(choose 'LXC configuration mode' default advanced) || return "$?"
  vmid=$(next_guest_id) || return 2
  storage_json=$(pve_json "/nodes/$NODE/storage") || return 2
  storage_data=$(python3 "$ROOT/lib/config.py" rootdir <<<"$storage_json") || return 2
  while read -r store free; do
    [[ -n $store ]] || continue
    storages+=("$store")
    free_bytes[$store]=$free
  done <<<"$storage_data"
  template_stores=$(python3 "$ROOT/lib/config.py" vztmpl <<<"$storage_json") || return 2
  while read -r store; do
    [[ -n $store ]] || continue
    template_data=$(pve_json "/nodes/$NODE/storage/$store/content" --content vztmpl |
      python3 "$ROOT/lib/config.py" template) || return 2
    while read -r entry; do
      [[ -z $entry ]] || templates+=("$entry")
    done <<<"$template_data"
  done <<<"$template_stores"
  bridge_data=$(discover bridge "/nodes/$NODE/network") || return 2
  mapfile -t bridges <<<"$bridge_data"

  storage=$(choose 'Container storage' "${storages[@]}") || return "$?"
  template=$(choose 'Local Debian template' "${templates[@]}") || return "$?"
  bridge=$(choose 'Active network bridge' "${bridges[@]}") || return "$?"
  hostname="$application-$vmid"
  cores=2 memory=1024 disk=8 ip=dhcp gateway='' vlan='' zone=Etc/UTC
  if [[ $mode == advanced ]]; then
    vmid=$(input 'Guest ID' "$vmid") || return "$?"
    hostname="$application-$vmid"
    hostname=$(input 'Hostname' "$hostname") || return "$?"
    cores=$(input 'CPU cores' "$cores") || return "$?"
    memory=$(input 'Memory (MiB)' "$memory") || return "$?"
    disk=$(input 'Disk (GiB)' "$disk") || return "$?"
    ip=$(input 'IPv4 CIDR or dhcp' "$ip") || return "$?"
    if [[ $ip != dhcp ]]; then
      gateway=$(input 'IPv4 gateway (optional)' "$gateway") || return "$?"
    fi
    vlan=$(input 'VLAN tag (optional)' "$vlan") || return "$?"
    zone=$(input 'IANA timezone' "$zone") || return "$?"
  fi

  if ! python3 "$ROOT/lib/config.py" validate "$vmid" "$hostname" "$cores" "$memory" "$disk" \
      "$bridge" "$ip" "$gateway" "$vlan" "$zone" "$storage" "$template"; then
    dialog --msgbox 'Invalid configuration. See the terminal diagnostics and start a new plan.' 9 72 || return "$?"
    return 0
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

  local preview
  header='Dry run. Closing this preview makes no Proxmox changes.'
  label='Debian LXC'
  if [[ $application == adguard-home ]]; then
    label="AdGuard Home $ADGUARD_VERSION"
    if (( APPLY )); then
      header='Review the planned commands and confirm separately to create this guest.'
    fi
  fi
  printf -v preview '%s\n' "$header" "Application: $label" \
    "Node: $NODE" "Guest ID: $vmid" "Hostname: $hostname" "CPU cores: $cores" \
    "Memory: $memory MiB" "Disk: $disk GiB on $storage" "Template: $template" \
    "Bridge: $bridge" "IPv4: $ip" "Gateway: ${gateway:-none}" \
    "VLAN: ${vlan:-none}" "Timezone: $zone" 'Container: unprivileged'
  log INFO 'LXC plan validated for preview.'
  if [[ $application == adguard-home ]] && (( APPLY )); then
    adguard_home_install "$vmid" "$hostname" "$cores" "$memory" "$disk" "$bridge" "$ip" "$gateway" \
      "$vlan" "$zone" "$storage" "$template" "$preview"
    return "$?"
  fi
  dialog --msgbox "$preview" 22 76
}
