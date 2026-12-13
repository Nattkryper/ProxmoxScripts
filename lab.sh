#!/bin/bash -p
# Experimental bootstrap. Verify this file before invoking it.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
unset TAR_OPTIONS GZIP CDPATH
umask 077
[[ $# == 1 ]] || { echo 'Specify verify, adguard, docker or haos' >&2; exit 64; }
case "$1" in
  verify) ;;
  adguard|docker|haos)
    if (( EUID != 0 )) || ! command -v pveversion >/dev/null || [[ ! -t 0 ]]; then
      echo 'Open an interactive root shell on a disposable Proxmox VE lab node.' >&2
      exit 77
    fi
    ;;
  *) echo 'Unsupported pilot' >&2; exit 64 ;;
esac

for tool in curl sha256sum tar python3 mktemp; do
  command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 127; }
done
readonly commit=6e471d72be62895b51ee598608df7bdad89a603b
readonly source_sha=25f47b0252f6872e03ea7db6282fef22232f82f3e9f613e316e625d8cf6b309f
readonly archive_sha=db447e5962c2cd3fc8f5d42ec05324caa0ae43ed37dc20703371e4a0341d3738
readonly id=baa3976eb4d058f0feb4f19bff71b3c7a33cd2e10fa9f843403b83821d7e20af

work=$(mktemp -d /tmp/proxmoxscripts.XXXXXXXXXX)
readonly work
trap 'rm -rf -- "$work"' EXIT
cd "$work"
echo "Fetching experimental ProxmoxScripts $commit"
curl -qfsS --proto '=https' --connect-timeout 15 --max-time 90 --retry 2 \
  "https://codeload.github.com/Nattkryper/ProxmoxScripts/tar.gz/$commit" -o source.tar.gz
echo "$source_sha  source.tar.gz" | sha256sum -c -
tar -xzf source.tar.gz --no-same-owner
cd "ProxmoxScripts-$commit"
python3 -I tools/bundle.py
archive="dist/experimental-$id.tar"
echo "$archive_sha  $archive" | sha256sum -c -
mkdir "$work/pilot"
tar -xf "$archive" --no-same-owner -C "$work/pilot"
cd "$work/pilot"
/bin/bash -p pilot.sh "$id" verify
if [[ $1 != verify ]]; then
  echo 'Experimental installer. It can change host packages, storage and networking.' >&2
  read -r -p "Start $1 on this disposable lab node? [y/N] " answer || exit 1
  [[ $answer == [yY] ]] || exit 0
  umask 022
  /bin/bash -p pilot.sh "$id" "$1"
fi
