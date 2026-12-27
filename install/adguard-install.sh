#!/usr/bin/env bash

# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://adguard.com/ | Github: https://github.com/AdguardTeam/AdGuardHome

source "${PXS_ROOT:?}/lib/local.func" || exit 115
pxs_select "$PXS_MODE" || exit 115
_cs_source_func lxc/install.func
color
verb_ip6
catch_errors
setting_up_container
network_check
update_os

_cs_source_func lib/forge.func

setup_deb_based() {
  $STD apt-get install -y gpgv python3 || exit 115
  pxs_fresh /opt/AdGuardHome - - || exit 115

  msg_info "Creating Service"
  cat <<EOF >/etc/systemd/system/AdGuardHome.service
[Unit]
Description=AdGuard Home: Network-level blocker
ConditionFileIsExecutable=/opt/AdGuardHome/AdGuardHome
After=syslog.target network-online.target

[Service]
StartLimitInterval=5
StartLimitBurst=10
ExecStart=/opt/AdGuardHome/AdGuardHome "-s" "run"
WorkingDirectory=/opt/AdGuardHome
StandardOutput=file:/var/log/AdGuardHome.out
StandardError=file:/var/log/AdGuardHome.err
Restart=always
RestartSec=10
EnvironmentFile=-/etc/sysconfig/AdGuardHome

[Install]
WantedBy=multi-user.target
EOF
  systemctl enable -q --now AdGuardHome
  msg_ok "Created Service"
}

setup_alpine() {
  $STD apk add --no-cache gpgv python3 || exit 115
  pxs_fresh /opt/AdGuardHome - - || exit 115
  msg_ok "Installed AdGuard Home"

  msg_info "Creating AdGuard Home Service"
  cat <<EOF >/etc/init.d/adguardhome
#!/sbin/openrc-run
name="AdGuardHome"
description="AdGuard Home Service"
command="/opt/AdGuardHome/AdGuardHome"
command_background="yes"
pidfile="/run/adguardhome.pid"
EOF
  $STD chmod +x /etc/init.d/adguardhome
  msg_ok "Created AdGuard Home Service"

  msg_info "Enabling AdGuard Home Service"
  $STD rc-update add adguardhome default
  msg_ok "Enabled AdGuard Home Service"

  msg_info "Starting AdGuard Home"
  $STD rc-service adguardhome start
  msg_ok "Started AdGuard Home"
}

run_os_setup

motd_ssh
customize
cleanup_lxc
