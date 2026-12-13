#!/bin/bash -p
# Experimental bootstrap. Verify this file before invoking it.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
unset TAR_OPTIONS GZIP CDPATH
umask 077
[[ $# == 1 ]] || { echo 'Specify list, verify or a registered application' >&2; exit 64; }
case "$1" in
  list|verify) ;;
  update-*) exit 64 ;;
  *)
    [[ $1 =~ ^[a-z][a-z0-9-]*$ ]] || exit 64
    if (( EUID != 0 )) || ! command -v pveversion >/dev/null || [[ ! -t 0 ]]; then
      echo 'Open an interactive root shell on a disposable Proxmox VE lab node.' >&2
      exit 77
    fi
    ;;
esac

for tool in curl sha256sum tar python3 mktemp; do
  command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 127; }
done
readonly commit=335d3b63c725c4e3e1ee8f32d44546049624540d
readonly source_sha=58b22cc4463cae3cc919f7e4758393ab9c05d0bb16e2c61e9df585bfbcebede6
readonly archive_sha=e1cfd9ac68613c3d9c019a460dbaba45fa353d5caa3e552c9b175c2f00bdaa3a
readonly id=ead998b8fee7fa9cbb65aa3a8d810f1447a21487bf1542348b9b7affa3bf513f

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
if [[ $1 == list || $1 == verify ]]; then
  /bin/bash -p pilot.sh "$id" "$1"
else
  /bin/bash -p pilot.sh "$id" verify
  cut -f1 policy/applications.tsv | grep -Fx -- "$1" >/dev/null || {
    echo 'Unknown application. Use list to see available pilots.' >&2
    exit 64
  }
  echo 'Experimental installer. It can change host packages, storage and networking.' >&2
  read -r -p "Start $1 on this disposable lab node? [y/N] " answer || exit 1
  [[ $answer == [yY] ]] || exit 0
  umask 022
  /bin/bash -p pilot.sh "$id" "$1"
fi
