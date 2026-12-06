#!/usr/bin/env bash
# Review, apply, restore or enroll one physical NIC's offload settings on PVE 9.
set -euo pipefail
export LC_ALL=C

usage() {
  cat <<'HELP'
Usage: bash nic-offload.sh [--list | --iface IFACE [--dry-run|--apply|--restore|--persist]]
Select exactly one physical NIC. Preview is the default.
Apply and restore require a console, root and typed confirmation.
Persist enrolls the already-tested runtime state for future boots only.
Disable from the console or offline root filesystem by renaming
/etc/proxmoxscripts-nic-profile/profile.json to profile.disabled.
To restore now, use --restore on the same NIC with its boot-local snapshot.
Requires Bash, jq, ethtool and standard PVE/Linux commands. No dependency installation.
HELP
}

defaults() {
  net=/sys/class/net store=/run/proxmoxscripts-nic
  profile_dir=/etc/proxmoxscripts-nic-profile units=/etc/systemd/system
  unit=proxmoxscripts-nic-profile.service
  targets=(tcp-segmentation-offload generic-segmentation-offload generic-receive-offload large-receive-offload)
}
fail() { printf '[ERROR] %s\n' "$*" >&2; exit 1; }
need() { for cmd; do command -v "$cmd" >/dev/null || fail "Missing required command: $cmd"; done; }
valid_iface() { [[ $1 =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}$ ]]; }
host_check() {
  need pveversion ethtool jq cat readlink
  [[ $(pveversion) == pve-manager/9.* ]] || fail 'Requires Proxmox VE 9.'
}

identity() {
  local path index address type
  path=$(readlink -e -- "$net/$iface/device") || return 1
  [[ $path == /sys/devices/* ]] || return 1
  type=$(cat -- "$net/$iface/type") || return 1
  [[ $type == 1 ]] || return 1
  index=$(cat -- "$net/$iface/ifindex") || return 1
  address=$(cat -- "$net/$iface/address") || return 1
  [[ $index =~ ^[1-9][0-9]*$ && $address =~ ^([0-9a-f]{2}:){5}[0-9a-f]{2}$ ]] || return 1
  jq -cn --arg path "$path" --arg index "$index" --arg mac "$address" '[$path,$index,$mac]'
}

ethtool_checked() {
  [[ $(identity) == "$device" ]] || fail 'NIC identity changed.'
  ethtool "$@"
}

stable_identity() {
  local path subsystem driver permanent mac
  path=$(jq -r '.[0]' <<<"$device") || return 1
  subsystem=$(readlink -e -- "$path/subsystem") || return 1
  [[ $subsystem == /sys/bus/pci && ! -e $path/physfn ]] || return 1
  driver=$(readlink -e -- "$path/driver") || return 1
  permanent=$(ethtool_checked -P "$iface") || return 1
  [[ $permanent =~ ^Permanent\ address:\ (([0-9a-f]{2}:){5}[0-9a-f]{2})$ ]] || return 1
  mac=${BASH_REMATCH[1]}
  [[ $mac != 00:00:00:00:00:00 ]] && (( (16#${mac:0:2} & 1) == 0 )) || return 1
  local ids=() name value
  for name in vendor device subsystem_vendor subsystem_device; do
    value=$(cat -- "$path/$name") || return 1
    [[ $value =~ ^0x[0-9a-f]{4}$ ]] || return 1
    ids+=("$value")
  done
  [[ $(identity) == "$device" ]] || return 1
  jq -cn --arg i "$iface" --arg path "$path" --arg driver "$driver" --arg mac "$mac" \
    --arg current "$(jq -r '.[2]' <<<"$device")" --args \
    '$ARGS.positional as $id | [$i,$path,$driver,$mac,$current,$id]' "${ids[@]}"
}

read_report() {
  local output
  output=$(ethtool_checked -k "$iface") || fail 'Could not read NIC features.'
  jq -RncS --arg iface "$iface" '
    [inputs] | if .[0] != ("Features for " + $iface + ":") or length < 2 then
      error("unexpected ethtool report") else .[1:] end |
    map(if test("^\\s*[a-z0-9][a-z0-9_-]*: (on|off)( \\[(fixed|requested (on|off))\\])?$")
      then capture("^\\s*(?<key>[^:]+): (?<value>.+)$") else error("invalid feature line") end) |
    if (group_by(.key) | any(length != 1)) then error("duplicate feature") else from_entries end
  ' <<<"$output"
}

validate_report() {
  jq -ecS 'select(type == "object" and length > 0 and all(to_entries[];
    (.key | test("^[a-z0-9][a-z0-9_-]*$")) and
    (.value | type == "string" and test("^(on|off)( \\[(fixed|requested (on|off))\\])?$"))))' <<<"$1"
}

off_plan() {
  jq -cS --args 'with_entries(select(.key as $k | (.value == "on") and
    ($ARGS.positional | index($k) != null))) | map_values("off")' "${targets[@]}" <<<"$1"
}

expected_report() {
  jq -cS --argjson changes "$2" --argjson observed "$3" '
    . as $before | . + $changes |
    if $changes["tcp-segmentation-offload"] == "off" then
      reduce ("tx-tcp-segmentation","tx-tcp-ecn-segmentation","tx-tcp-mangleid-segmentation",
              "tx-tcp6-segmentation") as $k (.;
        if $before[$k] == "on" and ($observed[$k] == "off" or $observed[$k] == "off [requested on]")
        then .[$k] = $observed[$k] else . end)
    else . end' <<<"$1"
}

change_states() {
  local changes=$1 output
  local -a args
  [[ $changes != '{}' ]] || return 0
  output=$(jq -r 'to_entries[] | .key, .value' <<<"$changes") || return 1
  mapfile -t args <<<"$output"
  ethtool_checked -K "$iface" "${args[@]}"
}

restore_plan() {
  jq -cS --argjson before "$2" '
    . as $current |
    if keys != ($before | keys) then error("driver feature inventory changed") else
      $before | with_entries(select(.key as $k | .value != $current[$k] and
        ($current[$k] | contains("[fixed]") | not)) |
        .value |= (if contains("[requested ") then capture("requested (?<v>on|off)").v
                   else split(" ")[0] end))
    end' <<<"$1"
}

recover() {
  local changes observed
  changes=$(restore_plan "$1" "$2") || fail 'Cannot plan restoration. Snapshot retained.'
  change_states "$changes" || printf 'Driver returned a restore error. Checking actual state.\n' >&2
  observed=$(read_report) || fail 'Cannot read restored state. Snapshot retained.'
  [[ $observed == "$2" ]] || fail 'Restore incomplete. Original snapshot retained.'
  printf 'Restoration verified against every original feature.\n'
}

private_dir() {
  [[ -d $1 && ! -L $1 && $(stat -c '%u:%a' -- "$1") == 0:700 ]] ||
    fail "Unsafe state directory: $1"
}

runtime_paths() {
  lock="$store/$iface.lock" snapshot="$store/$iface.json" receipt="$store/$iface.applied.json"
  [[ ! -L $lock && ! -L $snapshot && ! -L $receipt ]] || fail 'Unsafe state path.'
}

lock_runtime() {
  local create=$1
  if (( create )); then mkdir -p -- "$store"; fi
  private_dir "$store"
  runtime_paths
  [[ ! -e $lock || -f $lock ]] || fail 'Invalid NIC lock.'
  exec 9>>"$lock"
  flock -n 9 || fail 'An operation is already running for this NIC.'
}

publish() {
  local destination=$1 content=$2 temp
  temp=$(mktemp "${destination}.XXXXXXXX") || return 1
  if ! printf '%s\n' "$content" >"$temp" || ! sync -f -- "$temp" || ! ln -- "$temp" "$destination"; then
    rm -f -- "$temp"
    return 1
  fi
  rm -f -- "$temp"
}

save_before() {
  local content
  content=$(jq -cn --argjson device "$device" --argjson original "$1" '{$device,$original}') ||
    fail 'Could not form the runtime snapshot.'
  publish "$snapshot" "$content" || fail 'Could not save the original states.'
}

load_before() {
  local data original
  [[ -f $snapshot && $(stat -c '%u:%a' -- "$snapshot") == 0:600 ]] ||
    fail 'No trusted runtime snapshot for the selected NIC.'
  data=$(<"$snapshot")
  [[ $(jq -c '.device' <<<"$data") == "$device" ]] || fail 'Snapshot belongs to a different interface.'
  original=$(jq -c '.original' <<<"$data") || fail 'Invalid runtime snapshot.'
  validate_report "$original" || fail 'Invalid saved features.'
}

consent() {
  local phrase="$1 $iface" answer
  printf 'Type %s at the console. Offload changes may affect connectivity.\n' "$phrase"
  read -r answer && [[ $answer == "$phrase" ]]
}

apply_runtime() {
  local before=$1 changes=$2 after status=0
  [[ ! -e $snapshot ]] || fail 'Restore the existing snapshot before applying.'
  [[ $changes != '{}' ]] || { printf 'No changeable target features are enabled.\n'; return; }
  consent APPLY || return 0
  lock_runtime 1
  [[ ! -e $snapshot ]] || fail 'Restore the existing snapshot before applying.'
  [[ $(read_report) == "$before" ]] || fail 'Feature state changed after preview.'
  save_before "$before"
  change_states "$changes" || status=1
  after=$(read_report) || fail 'Cannot read the post-apply state. Snapshot retained.'
  if (( status )) || [[ $after != "$(expected_report "$before" "$changes" "$after")" ]]; then
    recover "$after" "$before"
    rm -- "$snapshot"
    fail 'Apply rejected. Original state verified.'
  fi
  printf 'Apply verified. Restore snapshot: %s\n' "$snapshot"
}

restore_runtime() {
  local current=$1 before changes
  before=$(load_before) || exit 1
  changes=$(restore_plan "$current" "$before") || fail 'Cannot plan restoration.'
  printf 'Original features: %s\nCurrent features: %s\nRestore commands: %s\n' "$before" "$current" "$changes"
  consent RESTORE || return 0
  [[ $(read_report) == "$current" ]] || fail 'Feature state changed after preview.'
  recover "$current" "$before"
  rm -- "$snapshot"
}

load_profile() {
  private_dir "$profile_dir"
  local profile="$profile_dir/profile.json"
  [[ -f $profile && ! -L $profile && $(stat -c '%u:%a' -- "$profile") == 0:600 ]] ||
    fail 'Profile missing, disabled or unsafe.'
  jq -ecS 'select(.version == 2 and (.identity | type == "array" and length == 6))' "$profile"
}

match_profile_identity() {
  [[ $(stable_identity) == "$(jq -c '.identity' <<<"$1")" ]] ||
    fail 'Persistent NIC identity does not match.'
}

boot_replay() {
  defaults
  iface=$1
  valid_iface "$iface" || fail 'Invalid interface.'
  host_check
  local profile before after changes observed status=0
  profile=$(load_profile) || fail 'No valid persistent profile.'
  device=$(identity) || fail 'Physical NIC is unavailable.'
  match_profile_identity "$profile"
  umask 077
  lock_runtime 1
  [[ $(load_profile) == "$profile" && ! -e $snapshot && ! -e $receipt ]] ||
    fail 'Profile changed or a boot-local record already exists.'
  before=$(validate_report "$(jq -cS '.before' <<<"$profile")") || fail 'Invalid profile baseline.'
  after=$(validate_report "$(jq -cS '.after' <<<"$profile")") || fail 'Invalid profile target.'
  changes=$(off_plan "$before") || fail 'Cannot derive saved changes.'
  [[ $changes != '{}' && $before != "$after" &&
     $after == "$(expected_report "$before" "$changes" "$after")" ]] || fail 'Invalid saved settings.'
  [[ $(read_report) == "$before" ]] || fail 'Boot feature baseline changed.'
  match_profile_identity "$profile"
  save_before "$before"
  change_states "$changes" || status=1
  observed=$(read_report) || fail 'Cannot read boot result. Snapshot retained.'
  match_profile_identity "$profile"
  if (( ! status )) && [[ $observed == "$after" ]] &&
     publish "$receipt" "$(jq -cn --argjson device "$device" --argjson observed "$observed" '{$device,$observed}')"; then
    printf 'Boot offload replay verified on %s.\n' "$iface"
    return
  fi
  recover "$observed" "$before"
  rm -- "$snapshot"
  fail 'Boot replay rejected and restored.'
}

write_boot_handler() {
  # Install readable Bash from the same implementation, with no need for the
  # invoking file, checkout, BASH_SOURCE, or network when systemd runs it.
  {
    printf '#!/usr/bin/env bash\nset -euo pipefail\nexport LC_ALL=C\n'
    declare -f defaults fail need valid_iface host_check identity ethtool_checked stable_identity \
      read_report validate_report off_plan expected_report change_states restore_plan recover \
      private_dir runtime_paths lock_runtime publish save_before load_profile match_profile_identity boot_replay
    printf 'boot_replay "$@"\n'
  } >"$1"
}

enroll() {
  local after=$1 before stable changes profile state wants
  before=$(load_before) || exit 1
  changes=$(off_plan "$before")
  [[ $changes != '{}' && $before != "$after" &&
     $after == "$(expected_report "$before" "$changes" "$after")" ]] ||
    fail 'Runtime state does not match the supported apply result.'
  stable=$(stable_identity) || fail 'Persistence requires a PCI Ethernet NIC with a verified permanent MAC.'
  profile=$(jq -cnS --argjson identity "$stable" --argjson before "$before" --argjson after "$after" \
    '{version:2,$identity,$before,$after}')
  printf 'Enroll one interface for future boots. Review the exact identity and feature states:\n'
  jq . <<<"$profile"
  consent PERSIST || return 0
  [[ $(stable_identity) == "$stable" && $(read_report) == "$after" ]] ||
    fail 'Device or settings changed after confirmation.'
  wants="$units/multi-user.target.wants/$unit"
  for path in "$profile_dir" "$units/$unit" "$wants"; do
    [[ ! -e $path && ! -L $path ]] || fail 'Dedicated paths already exist. Review and retire the prior profile first.'
  done
  state=$(systemctl show -p LoadState --value "$unit") || [[ $state == not-found ]] ||
    fail 'Cannot verify systemd unit availability.'
  [[ $state == not-found ]] || fail 'A unit with this name already exists.'
  mkdir -m 700 -- "$profile_dir"
  write_boot_handler "$profile_dir/replay.sh"
  printf '%s\n' "$profile" >"$profile_dir/profile.json"
  (
    set -o noclobber
    cat >"$units/$unit" <<UNIT
[Unit]
Description=Replay reviewed NIC offloads on $iface
After=network.target
ConditionPathExists=$profile_dir/profile.json

[Service]
Type=oneshot
ExecStart=/bin/bash $profile_dir/replay.sh $iface
UNIT
  )
  ln -s -- "$units/$unit" "$wants"
  printf 'Enrolled for the next boot. Use the local console recovery instructions in --help.\n'
}

main() {
  defaults
  local selected_mode='' candidate before changes
  action=preview iface='' list=0
  while (( $# )); do
    case $1 in
      --help|-h) usage; return ;;
      --list) list=1; shift ;;
      --iface) (( $# >= 2 )) || fail 'Missing interface.'; iface=$2; shift 2 ;;
      --dry-run|--apply|--restore|--persist)
        [[ -z $selected_mode || $selected_mode == "$1" ]] || fail 'Choose one NIC action.'
        selected_mode=$1
        if [[ $1 != --dry-run ]]; then action=${1#--}; fi
        shift ;;
      *) fail 'Unknown option. Use --help.' ;;
    esac
  done
  host_check
  if (( list )); then
    for candidate in "$net"/*; do
      iface=${candidate##*/}
      if valid_iface "$iface" && identity >/dev/null; then printf '%s\n' "$iface"; fi
    done
    return
  fi
  valid_iface "$iface" || fail 'Supply one interface with --iface. Use --list to discover devices.'
  device=$(identity) || fail 'Selected physical NIC is unavailable.'
  if [[ $action == preview ]]; then
    before=$(read_report) || fail 'Could not verify current features.'
    changes=$(off_plan "$before")
    printf 'Physical NIC: %s\nCurrent features: %s\nProposed changes: %s\n' "$iface" "$before" "$changes"
    return
  fi
  need id flock stat mkdir mktemp ln sync rm
  [[ $(id -u) == 0 && -t 0 && -t 2 ]] || fail 'Runtime changes and enrollment require root at a console.'
  umask 077
  if [[ $action == apply ]]; then runtime_paths; else lock_runtime 0; fi
  before=$(read_report) || fail 'Could not verify current features.'
  case $action in
    apply) changes=$(off_plan "$before"); printf 'Proposed changes: %s\n' "$changes"; apply_runtime "$before" "$changes" ;;
    restore) restore_runtime "$before" ;;
    persist) need systemctl; enroll "$before" ;;
  esac
}

main "$@"
