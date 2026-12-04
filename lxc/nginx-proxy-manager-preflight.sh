#!/usr/bin/env bash
set -euo pipefail

revision=89c43f564422a78bd0732046b636cbcd5e566b03
if (( $# != 1 )); then
  printf '%s\n' 'Usage: bash lxc/nginx-proxy-manager-preflight.sh REVIEWED_UPSTREAM_CHECKOUT' >&2
  exit 2
fi

source_dir=$1
if ! command -v git >/dev/null ||
   [[ $(git -C "$source_dir" rev-parse HEAD 2>/dev/null) != "$revision" ]] ||
   [[ -n $(git -C "$source_dir" status --porcelain --untracked-files=no) ]] ||
   [[ ! -s $source_dir/backend/yarn.lock || ! -s $source_dir/frontend/yarn.lock ]]; then
  printf 'Expected a clean upstream 2.17.1 checkout at %s with both Yarn lockfiles.\n' "$revision" >&2
  exit 1
fi

missing=0
for dependency in node yarn make g++ python3 nginx certbot; do
  if ! command -v "$dependency" >/dev/null; then
    printf 'Missing dependency: %s\n' "$dependency" >&2
    missing=1
  fi
done

if command -v node >/dev/null && [[ $(node --version) != v24.23.0 ]]; then
  printf '%s\n' 'The native build probe uses Node v24.23.0.' >&2
  missing=1
fi
if command -v yarn >/dev/null && [[ $(yarn --version) != 1.22.22 ]]; then
  printf '%s\n' 'The upstream lockfiles require the reviewed Yarn Classic 1.22.22 build tool.' >&2
  missing=1
fi
if (( missing )); then
  exit 1
fi

printf '%s\n' 'Dependencies are present. Native runtime compatibility is still unverified.' \
  'Use a disposable guest to validate the generated configuration, local admin UI, proxied HTTP, nginx reload and certificate handling.' \
  'See docs/nginx-proxy-manager.md for the reproducible probe and build findings.'
