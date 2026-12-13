#!/bin/bash -p
# For isolated testing only. Authenticate this launcher and the archive first.
set -e
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
root=$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cd "$root"
[[ $# == 2 && $1 =~ ^[a-f0-9]{64}$ ]] || { echo "Expected a candidate ID and pilot name" >&2; exit 64; }
[[ -f SHA256SUMS && ! -L SHA256SUMS ]] || exit 115
[[ $(sha256sum SHA256SUMS | cut -d' ' -f1) == "$1" ]] || exit 115
while read -r digest path; do
  [[ $digest =~ ^[a-f0-9]{64}$ && $path =~ ^[a-zA-Z0-9_./-]+$ && $path != /* && $path != *..* ]] || exit 115
  [[ -f $path && ! -L $path && $(readlink -f "$path") == "$root/$path" ]] || exit 115
done <SHA256SUMS
sha256sum -c SHA256SUMS >/dev/null || exit 115
case $2 in
  verify) printf 'Verified pilot %s\n' "$1"; exit 0 ;;
  list) cut -f1 policy/applications.tsv; exit 0 ;;
esac
export PXS_ROOT="$root" PXS_ID="$1"
source "$root/lib/local.func" || exit 115
pxs_select "$2" || exit 115
(( EUID == 0 )) || { echo 'Root required' >&2; exit 77; }
if [[ $2 == update-* ]]; then
  [[ $root == "/opt/proxmoxscripts/$1" ]] && ! command -v pveversion >/dev/null || exit 77
else
  command -v pveversion >/dev/null || { echo 'A Proxmox VE lab host is required' >&2; exit 77; }
fi
echo "Experimental pilot $2. Not approved for production." >&2
exec env -i PATH="$PATH" HOME=/root TERM="${TERM:-xterm}" LANG=C.UTF-8 \
  PXS_ID="$1" PXS_ROOT="$root" PXS_MODE="$2" SSH_CONNECTION="${SSH_CONNECTION:-}" \
  /bin/bash -p "$root/$PXS_ENTRY"
