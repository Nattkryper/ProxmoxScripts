#!/usr/bin/env bash
set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates extrepo
extrepo enable jellyfin
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
# Resolve the distro-specific package revision from the signed upstream index.
version=$(apt-cache madison jellyfin | awk -F'|' '
  $3 ~ /https:\/\/repo\.jellyfin\.org\// {
    gsub(/[[:space:]]/, "", $2)
    if ($2 ~ /^12\.4(\.0)?(\+|$)/ && !found) { print $2; found=1 }
  }
')
[[ -n $version ]] || { echo 'Jellyfin 12.4 is absent from the signed upstream index.' >&2; exit 1; }
apt-get install -y "jellyfin=$version"
systemctl enable --now jellyfin
systemctl is-active --quiet jellyfin
printf '%s\n' jellyfin-debian-apt | install -m 0644 /dev/stdin /etc/proxmoxscripts-app
