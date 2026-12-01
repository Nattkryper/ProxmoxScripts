#!/usr/bin/env bash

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
