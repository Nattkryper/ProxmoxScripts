#!/usr/bin/env bash

# Copyright (c) 2021-2026 community-scripts ORG
# Author: MickLesk (CanbiZ)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://jellyfin.org/

source "${PXS_ROOT:?}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func lxc/install.func
_cs_source_func lib/forge.func
color
verb_ip6
catch_errors
setting_up_container
network_check
update_os
umask 022

msg_info "Installing Dependencies"
$STD apt-get install -y libjemalloc2 logrotate
if [[ ! -f /usr/lib/libjemalloc.so ]]; then
  ln -sf "/usr/lib/$(arch_resolve "x86_64-linux-gnu" "aarch64-linux-gnu")/libjemalloc.so.2" /usr/lib/libjemalloc.so
fi
msg_ok "Installed Dependencies"

msg_info "Setting up Jellyfin Repository"
source /etc/os-release || exit 115
case "$ID:$VERSION_CODENAME" in
  ubuntu:noble) repo=https://repo.jellyfin.org/ubuntu suite=noble ;;
  debian:trixie) repo=https://repo.jellyfin.org/debian suite=trixie ;;
  *) msg_error "Expected Ubuntu 24.04 or Debian 13"; exit 115 ;;
esac
pxs_apt_repo jellyfin "https://repo.jellyfin.org/jellyfin_team.gpg.key" "$repo" "$suite" asc || exit 115
msg_ok "Set up Jellyfin Repository"

msg_info "Installing Jellyfin"
$STD apt-get install -y jellyfin jellyfin-ffmpeg8
ln -sf /usr/lib/jellyfin-ffmpeg/ffmpeg /usr/bin/ffmpeg
ln -sf /usr/lib/jellyfin-ffmpeg/ffprobe /usr/bin/ffprobe
msg_ok "Installed Jellyfin"

for group in render video; do
  if getent group "$group" >/dev/null; then usermod -aG "$group" jellyfin; fi
done
if [[ -e /dev/nvidia0 ]]; then
  msg_warn "NVIDIA driver installation is manual. Use a driver matching the host."
fi

msg_info "Configuring Jellyfin"
# Configure log rotation to prevent disk fill (keeps fail2ban compatibility) (PR: #1690 / Issue: #11224)
cat <<EOF >/etc/logrotate.d/jellyfin
/var/log/jellyfin/*.log {
    daily
    rotate 3
    maxsize 100M
    missingok
    notifempty
    compress
    delaycompress
    copytruncate
}
EOF
chown -R jellyfin:adm /etc/jellyfin
sleep 10
systemctl restart jellyfin
curl -qfsS --retry 20 --retry-delay 3 --retry-connrefused --max-time 5 http://127.0.0.1:8096/health >/dev/null || exit 115
msg_ok "Configured Jellyfin"

motd_ssh
customize
cleanup_lxc
