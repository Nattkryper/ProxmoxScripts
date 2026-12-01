#!/usr/bin/env bash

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
