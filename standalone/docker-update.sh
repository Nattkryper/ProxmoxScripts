#!/usr/bin/env bash
# Backup-first docker.io package update for an installer-owned Debian 13 VM.
set -euo pipefail
export LC_ALL=C

usage() {
  cat <<'HELP'
Usage: bash docker-update.sh VMID --backup-storage STORAGE [--dry-run|--apply]
Preview uses the guest's cached apt metadata. Apply requires root, a verified
ownership marker and working guest agent, and the typed phrase UPDATE VMID.
Expect downtime. The updater runs vzdump stop-mode and retains existing backups.
HELP
}
fail() { printf '[ERROR] %s\n' "$*" >&2; exit 1; }
need() { for cmd; do command -v "$cmd" >/dev/null || fail "Missing required command: $cmd"; done; }

guest() {
  local response
  response=$(qm guest exec "$vmid" --timeout 120 -- "$@") || return 1
  jq -er 'select(.exited == 1 and .exitcode == 0 and
    (.["out-truncated"] != 1 and .["out-truncated"] != true) and
    (.["err-truncated"] != 1 and .["err-truncated"] != true)) | .["out-data"] // ""' <<<"$response"
}

identity() {
  local config row uuid='' description='' scsi=0
  config=$(qm config "$vmid" --current) || fail 'Could not read VM config.'
  while IFS= read -r row; do
    case $row in
      'smbios1: uuid='*) uuid=${row#smbios1: uuid=} ;;
      'description: '*) description=${row#description: } ;;
      'scsi0: '*) scsi=1 ;;
    esac
    case $row in
      *backup=0*|hostpci*|virtiofs*|args:*|hookscript:*)
        fail 'Backup exclusions, raw QEMU args, hooks and passthrough are unsupported.' ;;
    esac
  done <<<"$config"
  [[ $uuid =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ && $scsi == 1 ]] ||
    fail 'Unrecognized VM layout.'
  marker="proxmoxscripts-docker-$vmid-$uuid"
  [[ $description == "$marker" && $(guest cat /etc/proxmoxscripts-docker-id) == "$marker" ]] ||
    fail 'Installer ownership could not be verified.'
  [[ $(guest cat /etc/debian_version) =~ ^13(\.[0-9]+)?$ ]] ||
    fail 'Requires a Debian 13 guest.'
}

plan() {
  local policy simulation operation package
  local version_pattern='^[0-9][A-Za-z0-9.+:~-]*$'
  current=$(guest dpkg-query -W "-f=\${Version}" docker.io) || fail 'Could not query installed Docker.'
  [[ $current =~ $version_pattern ]] || fail 'Invalid installed version.'
  policy=$(guest env LC_ALL=C apt-cache policy docker.io) || fail 'Could not query cached apt policy.'
  target=$(awk '$1 == "Candidate:" && NF == 2 { print $2 }' <<<"$policy")
  [[ $target =~ $version_pattern ]] || fail 'No valid cached Docker candidate.'
  [[ $target != "$current" ]] || return 0
  guest dpkg --compare-versions "$target" gt "$current" >/dev/null ||
    fail 'The candidate is not an upgrade.'
  simulation=$(guest env LC_ALL=C apt-get -s --no-remove install "docker.io=$target") ||
    fail 'Could not simulate package changes.'
  local installed=0
  while read -r operation package _; do
    case $operation in
      Inst|Conf|Remv|Purg)
        [[ $package == docker.io && ( $operation == Inst || $operation == Conf ) ]] ||
          fail 'Upgrade needs changes to other packages or package removal.'
        if [[ $operation == Inst ]]; then (( installed += 1 )); fi ;;
    esac
  done <<<"$simulation"
  (( installed == 1 )) || fail 'Simulation did not plan a single Docker installation.'
}

(( $# )) || { usage >&2; exit 2; }
case $1 in --help|-h) usage; exit ;; esac
vmid=$1; shift
storage='' apply=0
mode=''
while (( $# )); do
  case $1 in
    --backup-storage) (( $# >= 2 )) || fail 'Missing backup storage.'; storage=$2; shift 2 ;;
    --dry-run|--apply)
      [[ -z $mode || $mode == "$1" ]] || fail 'Choose one of --dry-run and --apply.'
      mode=$1
      if [[ $mode == --apply ]]; then apply=1; fi
      shift ;;
    *) fail 'Unknown option. Use --help.' ;;
  esac
done
[[ $vmid =~ ^[1-9][0-9]{2,8}$ && $storage =~ ^[A-Za-z][A-Za-z0-9-]{0,30}$ ]] ||
  fail 'Invalid VM ID or backup storage.'
need pveversion qm jq awk
[[ $(pveversion) == pve-manager/9.* ]] || fail 'Requires Proxmox VE 9.'
identity
plan
printf 'VM %s. docker.io %s -> %s. Stop-mode backup to %s. Expect downtime.\n' "$vmid" "$current" "$target" "$storage"
[[ $current != "$target" ]] || exit 0
(( apply )) || exit 0
need id vzdump
[[ $(id -u) == 0 ]] || fail 'Apply requires root.'
read -r -p "Type UPDATE $vmid to proceed: " answer || exit 0
[[ $answer == "UPDATE $vmid" ]] || exit 0
reviewed_marker=$marker reviewed_current=$current reviewed_target=$target
identity
[[ $marker == "$reviewed_marker" ]] || fail 'Guest identity changed.'
vzdump "$vmid" --mode stop --storage "$storage" --remove 0 || fail 'Backup failed. Docker was not modified.'
identity
plan
[[ $marker == "$reviewed_marker" && $current == "$reviewed_current" && $target == "$reviewed_target" ]] ||
  fail 'Guest identity or package plan changed after backup.'

# The guest uses its own authenticated apt repositories. Limit writes to the exact
# reviewed package and retain modified conffiles. Never run this code on the host.
guest_update=$(cat <<'GUEST'
set -eu
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
cd "$dir"
export LC_ALL=C
test "$(cat /etc/proxmoxscripts-docker-id)" = "$3"
test "$(dpkg-query -W -f='${Version}' docker.io)" = "$2"
apt-get --no-allow-unauthenticated download "docker.io=$1"
set -- "$1" "$2" "$3" ./*.deb
test "$#" -eq 4
test "$(dpkg-deb -f "$4" Package)" = docker.io
test "$(dpkg-deb -f "$4" Version)" = "$1"
test "$(dpkg-query -W -f='${Version}' docker.io)" = "$2"
DEBIAN_FRONTEND=noninteractive dpkg --force-confold -i "$4"
systemctl is-active docker
GUEST
)
guest bash -c "$guest_update" docker-update "$target" "$current" "$marker" ||
  fail 'Package update failed or timed out. Inspect the guest and backup before retrying.'
[[ $(guest dpkg-query -W "-f=\${Version}" docker.io) == "$target" ]] || fail 'Version verification failed.'
printf 'Docker package and service verified. Verify workload health separately.\n'
