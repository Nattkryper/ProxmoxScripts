#!/usr/bin/env bash
# Experimental standalone Calibre-Web-Automated deployment for a Docker VM.
set -euo pipefail

readonly IMAGE='docker.io/crocodilestick/calibre-web-automated:v4.0.8@sha256:5e00373854247750cc3e4479b492ae09293ff5e06ed10177f226634d97888679'

usage() {
  printf '%s\n' 'Usage: bash calibre-web-automated.sh [--dry-run | --apply] PROJECT_DIRECTORY' \
    'Dry run is the default. Run from a dedicated non-root account in a VM with Docker Compose.' \
    'Optional environment: CWA_PORT (8083) and CWA_TZ (Etc/UTC).'
}

fail() {
  printf '[ERROR] %s\n' "$*" >&2
  return 1
}

compose_yaml() {
  cat <<YAML
name: $project
services:
  cwa:
    image: $IMAGE
    restart: unless-stopped
    environment:
      PUID: "$uid"
      PGID: "$gid"
      TZ: "$zone"
      NETWORK_SHARE_MODE: "false"
    ports:
      - "127.0.0.1:$port:8083"
    volumes:
      - type: bind
        source: ./state/config
        target: /config
        bind:
          create_host_path: false
      - type: bind
        source: ./state/ingest
        target: /cwa-book-ingest
        bind:
          create_host_path: false
      - type: bind
        source: ./state/library
        target: /calibre-library
        bind:
          create_host_path: false
YAML
}

local_docker() {
  env -u DOCKER_CONTEXT -u DOCKER_TLS -u DOCKER_TLS_VERIFY -u DOCKER_CERT_PATH \
    -u COMPOSE_REMOVE_ORPHANS \
    docker --host "$docker_host" "$@"
}

check_project() {
  local path mode
  if [[ -e $directory || -L $directory ]]; then
    [[ -d $directory && ! -L $directory && -O $directory && -w $directory ]] ||
      fail 'The project directory must be a writable, locally owned directory.'
    mode=$(stat -c %a -- "$directory")
    if (( 8#$mode & 0022 )); then
      fail 'The project directory must restrict write access to its owner.'
      return 1
    fi
  fi
  for path in state state/config state/ingest state/library; do
    if [[ -e $directory/$path || -L $directory/$path ]]; then
      [[ -d $directory/$path && ! -L $directory/$path && -O $directory/$path && -w $directory/$path ]] ||
        fail "Expected an owned, writable directory at $path."
    fi
  done
  if [[ -e $directory/compose.yaml || -L $directory/compose.yaml ]]; then
    if [[ ! -f $directory/compose.yaml || -L $directory/compose.yaml ||
          ! -O $directory/compose.yaml ]] || ! cmp -s "$directory/compose.yaml" <(compose_yaml); then
      fail 'An existing Compose file differs from this reviewed configuration. Select a fresh directory or use the existing project.'
    fi
  elif [[ -d $directory ]]; then
    # A previous cancelled or failed first apply can leave an empty directory or its lock.
    local unexpected
    unexpected=$(find "$directory" -mindepth 1 -maxdepth 1 ! -name .install.lock -print -quit)
    [[ -z $unexpected ]] || fail 'Choose an empty project directory.'
  fi
}

apply_project() {
  local answer lock_fd
  [[ -t 0 ]] || fail 'Apply requires an interactive terminal.'
  printf 'Type %s to create or start this project: ' "$project"
  IFS= read -r answer || return 1
  [[ $answer == "$project" ]] || { printf '%s\n' 'Cancelled.'; return 0; }

  umask 077
  mkdir -p -- "$directory"
  check_project
  if [[ -e $directory/.install.lock || -L $directory/.install.lock ]]; then
    [[ -f $directory/.install.lock && ! -L $directory/.install.lock && -O $directory/.install.lock ]] ||
      fail 'The project lock must be a regular, locally owned file.'
  fi
  exec {lock_fd}>>"$directory/.install.lock"
  flock -n "$lock_fd" || { fail 'Another invocation is using this project directory.'; return 1; }
  check_project

  if [[ ! -e $directory/compose.yaml ]]; then
    (set -o noclobber; compose_yaml >"$directory/compose.yaml")
  fi
  mkdir -p -- "$directory/state/config" "$directory/state/ingest" "$directory/state/library"
  if ! local_docker compose --env-file /dev/null --project-name "$project" --project-directory "$directory" \
       -f "$directory/compose.yaml" up -d; then
    fail 'Start failed. Review Compose logs. The project and its state are available for inspection.'
    return 1
  fi
  printf 'Project %s started. Check HTTP at http://127.0.0.1:%s/ inside the VM.\n' "$project" "$port"
}

main() {
  local action=--dry-run directory project uid gid port zone docker_host digest
  case ${1:-} in
    --help|-h) usage; return 0 ;;
    --dry-run|--apply) action=$1; shift ;;
    --*) usage >&2; return 2 ;;
  esac
  if (( $# != 1 )) || [[ -z $1 || $1 =~ [[:cntrl:]] || -L $1 ]]; then
    usage >&2
    return 2
  fi
  local tool
  for tool in docker realpath id sha256sum cmp find stat; do
    command -v "$tool" >/dev/null || { fail "Missing command: $tool"; return 1; }
  done
  if [[ $action == --apply ]]; then
    command -v flock >/dev/null || { fail 'Missing command: flock'; return 1; }
  fi
  uid=$(id -u)
  gid=$(id -g)
  [[ $uid =~ ^[1-9][0-9]*$ && $gid =~ ^[1-9][0-9]*$ ]] ||
    fail 'Use a dedicated non-root VM account with a non-root group.'
  # Older Compose documentation exported these variables. Accept only the current identity.
  [[ ${CWA_UID:-$uid} == "$uid" && ${CWA_GID:-$gid} == "$gid" ]] ||
    fail 'CWA_UID and CWA_GID must match the dedicated VM account.'
  port=${CWA_PORT:-8083}
  if [[ ! $port =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
    fail 'CWA_PORT must be an integer from 1 to 65535.'
    return 1
  fi
  zone=${CWA_TZ:-Etc/UTC}
  [[ $zone =~ ^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$ && -f /usr/share/zoneinfo/$zone ]] ||
    fail 'CWA_TZ must be an installed IANA timezone.'
  directory=$(realpath -m -- "$1")
  [[ -d ${directory%/*}/ ]] || fail 'The project directory must have an existing parent.'
  [[ $directory != / && ! $directory =~ [[:cntrl:]] ]] || fail 'Invalid project directory.'
  digest=$(printf '%s' "$directory" | sha256sum)
  project="proxmoxscripts-cwa-${digest:0:16}"
  if [[ -n ${DOCKER_CONTEXT:-} || -z ${DOCKER_HOST:-} ]]; then
    docker_host=$(docker context inspect --format '{{.Endpoints.docker.Host}}')
  else
    docker_host=$DOCKER_HOST
  fi
  [[ $docker_host =~ ^unix:///[^[:space:]]+$ ]] || fail 'Select a local Unix Docker socket in the VM.'
  local_docker compose version --short >/dev/null
  check_project
  compose_yaml | local_docker compose --env-file /dev/null --project-name "$project" --project-directory "$directory" -f - config -q

  printf '%s\n' "Experimental Calibre-Web-Automated ($action)" \
    "Project: $project" "Directory: $directory" "Local listener: 127.0.0.1:$port"
  compose_yaml
  if [[ $action == --apply ]]; then
    apply_project
  fi
}

main "$@"
