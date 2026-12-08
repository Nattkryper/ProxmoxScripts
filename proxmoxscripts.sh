#!/usr/bin/env bash
# Optional launcher. Every listed tool also runs directly as a standalone file.
set -euo pipefail

readonly RELEASE=v0.1.0-beta.3
readonly RAW=https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts
readonly BASE="$RAW/refs/tags/$RELEASE"
# The AdGuard status/confirmation fix is pinned to a PR commit. Other tools still use the beta.
readonly ADGUARD_REV=122ee0a551fc480667b8a1aa58a41bcb141b6e94
# ID | label | repository path | action for blank interactive input | SHA-256
readonly -a TOOLS=(
  'adguard-home|AdGuard Home LXC|standalone/adguard-home.sh|--list|d618442216cdfcd8a4e8305ff4bc5c27ddc5338c26920a857b3706822061e59a'
  'mosquitto|Mosquitto LXC|lxc/mosquitto.sh|--dry-run|8f93192090a22dfeb1fc88b571c265c8dd74f090c7468bedfb02880b756269f9'
  'zigbee2mqtt|Zigbee2MQTT LXC|lxc/zigbee2mqtt.sh|--dry-run|98dca350878ee006685fd6dbc528e896a4bee5809f1ec7831523d6e67583a234'
  'vaultwarden|Vaultwarden LXC|lxc/vaultwarden.sh|--dry-run|c3f0020abfe6d9926362331d72a625201b530c7e32ee7ee871fb9914dacef572'
  'jellyfin|Jellyfin LXC|lxc/jellyfin.sh|--dry-run|a1a8d1ade53c68da72025d3920fb28935acbb5e6e64ba1fe5515f0a50724072e'
  'nginx-proxy-manager|Nginx Proxy Manager LXC|lxc/nginx-proxy-manager.sh|--dry-run|13c77edb8c304b16ca07da588a6ed531c81bf4ac95aaae6c9f8cf6927f66f845'
  'docker-vm|Docker VM|standalone/docker-vm.sh|--help|fe3c363cc8acd2ccd5739b1426cefec593567845f37c2b1ef9d2c1275f330f29'
  'haos-vm|Home Assistant OS VM|standalone/haos-vm.sh|--help|40ac59d19c9bf7c61c98ac44c74b3a750c11af43b52a1571a815392bd0ed7ff8'
  'calibre-web-automated|Calibre-Web-Automated (run inside the Docker VM)|vm/calibre-web-automated.sh|--help|bd99595b1c0a399c05537a9ba8609a40236cf5b22e2068812aea755dee321bd2'
  'docker-update|Docker package update|standalone/docker-update.sh|--help|bfe960d5120ff713b5345e87ee62d93d104428c69b8708e2f2f53e53ec855aba'
  'nic-offload|NIC offloading|standalone/nic-offload.sh|--list|fa8696c2dd9bb8a89a02517075080de0d49969970cd06bc4779797d2aa3eb7a2'
  'lxc-update-plan|LXC update planner|update/lxc-plan.sh|--help|48949a21e1dac9f5fbeb78b2e34239f2fa46ec8bbbe23ee34087c3b4be492397'
)

usage() {
  printf '%s\n' "ProxmoxScripts $RELEASE — no live Proxmox validation" \
    'Usage: bash proxmoxscripts.sh [--local] [--list | --tool ID [ARG ...] | --help]' \
    'Run without arguments to open the interactive catalogue.'
}

list_tools() {
  local entry key label _
  for entry in "${TOOLS[@]}"; do
    IFS='|' read -r key label _ <<<"$entry"
    printf '%-24s %s\n' "$key" "$label"
  done
}

find_tool() {
  local entry
  for entry in "${TOOLS[@]}"; do
    if [[ ${entry%%|*} == "$1" ]]; then
      IFS='|' read -r tool label relative default digest <<<"$entry"
      return 0
    fi
  done
  printf 'Unknown tool. Use --list to see tool IDs.\n' >&2
  return 2
}

prepare_tool() {
  local source_base=$BASE
  if [[ $tool == adguard-home ]]; then source_base="$RAW/$ADGUARD_REV"; fi
  if (( use_checkout )); then
    script="$ROOT/$relative"
    [[ -f $script ]] && return 0
    printf 'Local tool is missing: %s\n' "$relative" >&2
    return 1
  fi
  script="$stage/$tool.sh"
  [[ -f $script ]] && return 0

  if ! command -v curl >/dev/null || ! command -v sha256sum >/dev/null; then
    printf 'The remote launcher requires curl and sha256sum.\n' >&2
    return 1
  fi
  if ! curl --disable --fail --silent --show-error --proto '=https' --tlsv1.2 \
      --connect-timeout 10 --max-time 60 --max-filesize 1048576 \
      --output "$script.partial" "$source_base/$relative" ||
    ! printf '%s  %s\n' "$digest" "$tool.sh.partial" | (cd -- "$stage" && sha256sum --check --status); then
    printf 'Could not download and verify %s from its pinned source.\n' "$tool" >&2
    return 1
  fi
  mv -- "$script.partial" "$script"
}

open_stage() {
  stage=$(umask 077; mktemp -d "${TMPDIR:-/tmp}/proxmoxscripts.XXXXXXXX")
  trap 'rm -rf -- "$stage"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
}

dialog() {
  whiptail --backtitle 'ProxmoxScripts' "$@" 3>&1 1>&2 2>&3
}

pick_one() {
  local title=$1 prompt=$2 key description state=ON
  local -a choices=()
  shift 2
  while (( $# >= 2 )); do
    key=$1 description=$2
    choices+=("$key" "$description" "$state")
    state=OFF
    shift 2
  done
  dialog --title "$title" --notags --radiolist "$prompt
↑/↓ Move · Space Select · Enter Continue · Esc Back" 20 76 12 "${choices[@]}"
}

input_box() {
  dialog --title "$1" --inputbox "$2" 11 76 "$3"
}

number_box() {
  local title=$1 recommended=$2 min=$3 max=$4 value
  while true; do
    value=$(input_box "$title" "Recommended: $recommended. Allowed: $min to $max.
Press Enter to keep the shown value, or edit it." "$recommended") || return 10
    if [[ $value =~ ^[1-9][0-9]{0,8}$ ]] && (( value >= min && value <= max )); then
      printf '%s\n' "$value"
      return
    fi
    dialog --msgbox "Enter a whole number from $min to $max." 8 56 || return 10
  done
}

pve_get() {
  local endpoint=$1
  shift
  pvesh get "$endpoint" "$@" --output-format json
}

available_guest_id() {
  local title=$1 recommended=$2 candidate
  while true; do
    candidate=$(number_box "$title" "$recommended" 100 999999999) || return 10
    if pve_get /cluster/nextid --vmid "$candidate" 2>/dev/null |
       jq -e --arg id "$candidate" 'tostring == $id' >/dev/null; then
      printf '%s\n' "$candidate"
      return
    fi
    dialog --msgbox "ID $candidate could not be confirmed available. Choose another ID." 8 65 || return 10
  done
}

adguard_template() {
  local sid data volumes selected file
  local -a repositories=() installed=() downloads=()
  local pattern='^debian-(12|13)-standard_[0-9][0-9A-Za-z.+~_-]*_amd64\.tar\.(zst|gz|xz)$'
  data=$(pve_get "/nodes/$1/storage" --content vztmpl --enabled 1 | jq -r '
    [.[] | select(.active == 1 and ((.enabled // 1) == 1) and
      ((.storage // "") | test("^[A-Za-z][A-Za-z0-9-]{0,30}$")))] |
    sort_by(if .storage == "local" then 0 else 1 end, .storage)[] | .storage') || return 1
  while IFS= read -r sid; do
    [[ -n $sid ]] || continue
    repositories+=("$sid" "$sid")
    volumes=$(pve_get "/nodes/$1/storage/$sid/content" --content vztmpl |
      jq -r --arg sid "$sid" --arg re "$pattern" '
        [ .[] | .volid? // "" | select(startswith($sid + ":vztmpl/")) |
        split("/") | .[1] | select(test($re)) ] | sort | reverse[]') || return 1
    while IFS= read -r file; do
      [[ -z $file ]] || installed+=("$sid:$file" "$file ($sid)")
    done <<<"$volumes"
  done <<<"$data"
  if (( ${#repositories[@]} == 0 )); then
    printf 'No active storage accepts CT templates. Enable content type Container template on a test-node storage.\n' >&2
    return 1
  fi
  if (( ${#installed[@]} )); then
    selected=$(pick_one 'Debian container template' 'Select a locally stored Debian 12 or 13 template. Debian 13 is preferred.' "${installed[@]}") || return 10
    args+=(--template "$selected")
    return
  fi
  if command -v pveam >/dev/null && data=$(pveam available --section system); then
    while IFS= read -r file; do
      [[ $file =~ $pattern ]] || continue
      downloads+=("$file" "$file")
    done < <(awk '$1 == "system" {print $2}' <<<"$data" | sort -Vr)
  fi
  if (( ${#downloads[@]} == 0 )); then
    printf 'No suitable Debian template found. In the Proxmox web UI open node > local > CT Templates > Templates and download a Debian 13 standard AMD64 template, then retry.\n' >&2
    return 1
  fi
  sid=$(pick_one 'Template storage' 'No Debian template is installed. Select where Proxmox may save the template after confirmation.' "${repositories[@]}") || return 10
  file=$(pick_one 'Debian template to download' 'Choose an official template. Preview does not download anything.' "${downloads[@]}") || return 10
  args+=(--template "$sid:$file" --download-template)
}

guest_wizard() {
  local node id_hint data row description vmid name storage bridge cores memory disk vlan key
  local default_name=home-assistant guest=VM content=images margin=1
  local memory_default=4096 disk_default=32 cores_min=2 cores_max=64 memory_min=2048 disk_min=32
  if [[ $tool == adguard-home ]]; then
    default_name=adguard-home guest=CT content=rootdir margin=0
    memory_default=1024 disk_default=8 cores_min=1 cores_max=128 memory_min=512 disk_min=2
  fi
  local -a choices=()
  # The pinned, dated Debian image and SHA-512 are from Debian's published SHA512SUMS.
  local docker_build=20261130-2678
  local docker_sha=34df5beb4e112480ee30c205083cc0890ca2b9f27471b15dcf183799c3c5a547ce0b5fa75fcf1447a353ba077a9da1fee2820ef147027a977c57ffc3f8fe7af0
  if ! command -v pvesh >/dev/null || ! command -v jq >/dev/null ||
     ! command -v pveversion >/dev/null || [[ $(pveversion) != pve-manager/9.* ]]; then
    printf 'The installer wizard needs a Proxmox VE 9 shell with jq.\n' >&2
    return 1
  fi
  node=$(hostname -s) || return 1
  if [[ ! $node =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ ]]; then
    printf 'Could not determine the Proxmox node name.\n' >&2
    return 1
  fi
  id_hint=$(pve_get /cluster/nextid | jq -er 'tostring | select(test("^[1-9][0-9]{2,8}$"))') || {
    printf 'Could not find an available VM ID.\n' >&2; return 1;
  }
  [[ $tool != docker-vm ]] || default_name=docker
  vmid=$(available_guest_id "$guest ID" "$id_hint") || return 10
  while true; do
    name=$(input_box "$guest name" 'Use letters, numbers and hyphens. Start with a letter.' "$default_name") || return 10
    [[ $name =~ ^[A-Za-z][A-Za-z0-9-]{0,30}$ ]] && break
    dialog --msgbox 'Enter a name with at most 31 letters, numbers or hyphens.' 8 65 || return 10
  done
  cores=$(number_box 'CPU cores' 2 "$cores_min" "$cores_max") || return 10
  memory=$(number_box 'RAM in MiB (4096 MiB = 4 GiB)' "$memory_default" "$memory_min" 262144) || return 10
  disk=$(number_box 'Disk size in GiB' "$disk_default" "$disk_min" 2048) || return 10
  data=$(pve_get "/nodes/$node/storage" --content "$content" --enabled 1 |
    jq -r --argjson disk "$disk" --argjson margin "$margin" '
      [.[] | select(.active == 1 and ((.enabled // 1) == 1) and
        ((.storage // "") | test("^[A-Za-z][A-Za-z0-9-]{0,30}$")) and
        (.avail | type == "number") and .avail >= (($disk + $margin) * 1073741824))] |
      sort_by(if .storage == "local-lvm" then 0 else 1 end, .storage)[] |
      [.storage, ((.avail / 1073741824 | floor | tostring) + " GiB free")] | @tsv') || return 1
  while IFS=$'\t' read -r row description; do
    [[ -z $row ]] || choices+=("$row" "$row — $description")
  done <<<"$data"
  if (( ${#choices[@]} == 0 )); then
    printf 'No active %s storage has enough free space for %s GiB.\n' "$guest" "$disk" >&2
    return 1
  fi
  storage=$(pick_one "$guest storage" "Select where to store the $guest disk." "${choices[@]}") || return 10
  choices=()
  data=$(pve_get "/nodes/$node/network" | jq -r '
    [.[] | select(.active == 1 and (.type == "bridge" or .type == "OVSBridge")
      and ((.iface // "") | test("^[A-Za-z][A-Za-z0-9-]{0,30}$")))] |
    sort_by(if .iface == "vmbr0" then 0 else 1 end, .iface)[] | .iface') || return 1
  while IFS= read -r row; do [[ -z $row ]] || choices+=("$row" "$row"); done <<<"$data"
  if (( ${#choices[@]} == 0 )); then printf 'No supported active bridge found.\n' >&2; return 1; fi
  bridge=$(pick_one 'Network bridge' 'Select the bridge for your test network.' "${choices[@]}") || return 10
  while true; do
    vlan=$(input_box 'VLAN tag (optional)' 'Leave empty for no VLAN tag on the virtual NIC. The guest uses DHCP.' '') || return 10
    if [[ -z $vlan ]] || { [[ $vlan =~ ^[1-9][0-9]{0,3}$ ]] && (( vlan <= 4094 )); }; then break; fi
    dialog --msgbox 'Enter a VLAN tag from 1 to 4094, or leave it empty.' 8 65 || return 10
  done

  args=(--dry-run --id "$vmid" --name "$name" --cores "$cores" --memory "$memory"
        --disk "$disk" --storage "$storage" --bridge "$bridge")
  if [[ -n $vlan ]]; then args+=(--vlan "$vlan"); fi
  if [[ $tool == adguard-home ]]; then
    adguard_template "$node" || return $?
  elif [[ $tool == docker-vm ]]; then
    key="${HOME:-/root}/.ssh/id_ed25519.pub"
    while true; do
      key=$(input_box 'SSH public key for the Docker VM' 'Enter the full path on this Proxmox node to a readable Ed25519 public key. Copy your .pub file here first if needed. Never enter your private key.' "$key") || return 10
      [[ -f $key && -r $key ]] && break
      dialog --msgbox 'Public key file not found or unreadable on this node.' 8 68 || return 10
    done
    args+=(--build "$docker_build" --sha512 "$docker_sha" --key "$key")
  fi
}

manual_arguments() {
  local line
  dialog --title "$label" --msgbox "$(bash "$script" --help)" 22 76 >/dev/null || return 10
  line=$(input_box 'Advanced options' "Enter the standalone script's arguments, or leave empty for $default." '') || return 10
  command -v python3 >/dev/null || { printf 'Manual argument parsing requires Python 3.\n' >&2; return 1; }
  if ! python3 -c '
import os, shlex, sys
try:
    args = shlex.split(sys.stdin.read())
except ValueError:
    sys.exit("Unmatched quote or escape. Enter options again.")
sys.stdout.buffer.writelines(os.fsencode(arg) + b"\0" for arg in args)
' <<<"$line" >"$stage/args"; then
    return 1
  fi
  mapfile -d '' -t args <"$stage/args"
  rm -f -- "$stage/args"
  if (( ${#args[@]} == 0 )); then args=("$default"); fi
}

pause_menu() {
  printf '\nPress Enter to return to the catalogue... '
  IFS= read -r _ || return 0
}

show_guest_plan() {
  local plan="$stage/guest-preview.txt"
  if ! bash "$script" "${args[@]}" >"$plan"; then
    cat -- "$plan"
    return 1
  fi
  dialog --title "$1 (Tab to OK, then Enter)" --scrolltext --textbox "$plan" 22 78 || return 10
}

cancel_guest_install() {
  printf 'Installation cancelled. No guest was created.\n'
}

run_guided_guest() {
  local action=$1 reviewed_id=${args[2]} vmid status=0 guest=VM
  if [[ $tool == adguard-home ]]; then guest=CT; fi
  if [[ $action == preview && $guest == VM ]]; then
    bash "$script" "${args[@]}"
    return
  fi

  show_guest_plan "$guest $reviewed_id installation plan" || return "$?"
  if [[ $action == preview ]]; then
    dialog --title 'AdGuard Home preview complete' --defaultno \
      --yes-button 'Continue to install' --no-button 'Return to catalogue' --yesno \
      'No template was downloaded and no container was created. Continue to choose the ID for installation?' \
      12 76 || return 10
  fi

  if ! vmid=$(available_guest_id "$guest ID to create" "$reviewed_id"); then
    cancel_guest_install
    return
  fi

  if [[ $vmid != "$reviewed_id" ]]; then
    args[2]=$vmid
    show_guest_plan "Updated plan for $guest $vmid" || status=$?
    case $status in
      0) ;;
      10) cancel_guest_install; return ;;
      *) return "$status" ;;
    esac
  fi

  if ! dialog --title "Confirm $guest $vmid" --defaultno \
      --yes-button 'Create' --no-button 'Cancel' --yesno \
      "Create $guest $vmid with the reviewed settings? This can download artifacts and write to Proxmox." 10 76; then
    cancel_guest_install
    return
  fi

  args[0]=--apply
  # Only the affirmative dialog above can answer the standalone installer's guard.
  bash "$script" "${args[@]}" <<<"CREATE $vmid"
}

interactive_catalogue() {
  local entry key name choice action status guided
  local -a menu=() options=() args=()
  command -v whiptail >/dev/null || {
    printf 'The interactive catalogue requires whiptail. Install it explicitly or use --tool ID.\n' >&2; return 1;
  }
  for entry in "${TOOLS[@]}"; do
    IFS='|' read -r key name _ <<<"$entry"
    menu+=("$key" "$name")
  done
  while true; do
    choice=$(pick_one 'Choose an installer or tool' 'Select one app or tool, or press Esc to quit.' "${menu[@]}") || return 0
    find_tool "$choice" || continue
    case "$tool" in
      adguard-home)
        options=(preview 'Preview AdGuard Home and optionally continue to install'
                 apply 'Review and install AdGuard Home with confirmation') ;;
      docker-vm|haos-vm)
        options=(preview 'VM wizard: preview only (recommended first)'
                 apply 'VM wizard: review and create with confirmation') ;;
      mosquitto|zigbee2mqtt|vaultwarden|jellyfin|nginx-proxy-manager)
        options=(preview 'Preview installer (no changes)'
                 apply 'Review and install with confirmation') ;;
      *) options=(default "Run the safe default ($default)") ;;
    esac
    action=$(pick_one "$label" 'Choose how to run it.' "${options[@]}" manual 'Advanced: enter script arguments') || continue
    args=() status=0 guided=0
    if [[ $action == preview || $action == apply ]]; then
      local mode=--dry-run
      [[ $action != apply ]] || mode=--apply
      if [[ $tool == adguard-home || $tool == docker-vm || $tool == haos-vm ]]; then
        guided=1
        guest_wizard || status=$?
        if (( status != 0 )); then
          if (( status != 10 )); then pause_menu; fi
          continue
        fi
      else
        args=("$mode")
      fi
    fi
    prepare_tool || { pause_menu; continue; }
    if [[ $action == default ]]; then args=("$default"); fi
    if [[ $action == manual ]]; then
      manual_arguments || status=$?
      if (( status != 0 )); then
        if (( status != 10 )); then pause_menu; fi
        continue
      fi
    fi
    if (( guided )); then
      run_guided_guest "$action" || status=$?
      if (( status == 10 )); then continue; fi
    else
      bash "$script" "${args[@]}" || status=$?
    fi
    (( status == 0 )) || printf 'Tool exited with status %s.\n' "$status" >&2
    pause_menu
  done
}

use_checkout=0
if [[ ${1:-} == --local ]]; then
  if [[ -z ${BASH_SOURCE[0]:-} ]]; then
    printf 'Run bash proxmoxscripts.sh --local from a checkout to use local tools.\n' >&2
    exit 2
  fi
  ROOT=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
  readonly ROOT
  use_checkout=1
  shift
fi
case "${1:-}" in
  '')
    if [[ ! -t 0 || ! -t 1 ]]; then
      printf 'Open the interactive launcher in a terminal, or select a tool with --tool ID.\n' >&2
      exit 2
    fi
    open_stage
    interactive_catalogue
    ;;
  --help|-h) usage ;;
  --list) list_tools ;;
  --tool)
    if (( $# < 2 )); then usage >&2; exit 2; fi
    find_tool "$2"
    shift 2
    if (( $# == 0 )); then set -- --help; fi
    open_stage
    prepare_tool
    bash "$script" "$@"
    ;;
  *) usage >&2; exit 2 ;;
esac
