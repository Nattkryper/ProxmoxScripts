#!/usr/bin/env bash
set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates extrepo
extrepo enable jellyfin
apt-get update
# Explicit repository selection keeps the package source visible in the installation.
apt-cache policy jellyfin | grep -F 'repo.jellyfin.org'
apt-get install -y jellyfin
systemctl enable --now jellyfin
systemctl is-active --quiet jellyfin
