#!/usr/bin/env bash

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
  pve_json "$endpoint" | python3 "$ROOT/lib/config.py" "$kind"
}

next_guest_id() {
  pve_json /cluster/nextid "$@" | python3 "$ROOT/lib/config.py" id
}
