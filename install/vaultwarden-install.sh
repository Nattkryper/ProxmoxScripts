#!/usr/bin/env bash

# Copyright (c) 2021-2026 tteck
# Author: tteck (tteckster)
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://github.com/dani-garcia/vaultwarden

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

setup_deb_based() {
  msg_info "Installing Dependencies"
  $STD apt install -y \
    git gpgv python3 \
    build-essential \
    xz-utils \
    pkgconf \
    libssl-dev \
    libmariadb-dev-compat \
    libpq-dev \
    argon2 \
    openssl \
    util-linux
  msg_ok "Installed Dependencies"

  msg_info "Preparing locked Rust toolchain and Vaultwarden source"
  local triple component work dir
  triple="$(arch_resolve x86_64 aarch64)-unknown-linux-gnu"
  work=$(mktemp -d /var/tmp/vw-build.XXXXXXXXXX) || exit 1
  chmod 755 "$work"
  for component in rustc cargo rust-std; do
    pxs_unpack "https://static.rust-lang.org/dist/2026-10-15/$component-1.99.1-$triple.tar.xz" "$work/$component" || exit 115
    dir=$component
    [[ $dir != rust-std ]] || dir="rust-std-$triple"
    mkdir -p "$work/toolchain"
    cp -a "$work/$component/$dir/." "$work/toolchain/"
  done
  pxs_fresh "$work/verified" - - || exit 115
  local release
  release=$(<"$work/verified/version")
  [[ $release =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 115
  mv "$work/verified/source" "$work/source" || exit 115
  msg_info "Building Vaultwarden (Patience)"
  useradd --system --user-group --no-create-home --shell /usr/sbin/nologin vw-build
  mkdir "$work/home"
  chown -R vw-build: "$work/source" "$work/home"
  (
    cd "$work/source" || exit 1
    runuser -u vw-build -- env HOME="$work/home" PATH="$work/toolchain/bin:/usr/bin:/bin" \
      VW_VERSION="$release" CARGO_BUILD_JOBS="$(nproc)" CARGO_PROFILE_RELEASE_LTO=false \
      CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 cargo build --locked --features sqlite,mysql,postgresql --release
  ) || exit 115
  msg_ok "Built Vaultwarden"

  msg_info "Setting up Vaultwarden"
  $STD addgroup --system vaultwarden
  $STD adduser --system --home /opt/vaultwarden --shell /usr/sbin/nologin --no-create-home --gecos 'vaultwarden' --ingroup vaultwarden --disabled-login --disabled-password vaultwarden
  install -d -m 755 /opt/vaultwarden/bin
  install -d -m 700 -o vaultwarden -g vaultwarden /opt/vaultwarden/data
  install -m 755 "$work/source/target/release/vaultwarden" /opt/vaultwarden/bin/
  userdel vw-build
  mv "$work/verified/web-vault" /opt/vaultwarden/web-vault || exit 115
  rm -rf -- "$work"
  [[ -s /opt/vaultwarden/web-vault/index.html ]] || exit 115
  msg_ok "Set up Vaultwarden"

  msg_info "Configuring Vaultwarden"
  cat <<EOF >/opt/vaultwarden/.env
ADMIN_TOKEN=''
SIGNUPS_ALLOWED=false
DISABLE_ICON_DOWNLOAD=true
PUSH_ENABLED=false
ROCKET_ADDRESS=0.0.0.0
ROCKET_TLS='{certs="/opt/vaultwarden/ssl-cert-snakeoil.pem",key="/opt/vaultwarden/ssl-cert-snakeoil.key"}'
DATA_FOLDER=/opt/vaultwarden/data
DATABASE_MAX_CONNS=10
WEB_VAULT_FOLDER=/opt/vaultwarden/web-vault
WEB_VAULT_ENABLED=true
EOF
  openssl req -x509 -nodes -days 365 -newkey rsa:4096 -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost" -keyout /opt/vaultwarden/ssl-cert-snakeoil.key \
    -out /opt/vaultwarden/ssl-cert-snakeoil.pem
  chgrp vaultwarden /opt/vaultwarden/{.env,ssl-cert-snakeoil.key}
  chmod 640 /opt/vaultwarden/{.env,ssl-cert-snakeoil.key}
  chmod -R a+rX /opt/vaultwarden/web-vault
  msg_ok "Configured Vaultwarden"

  msg_info "Creating Service"
  cat <<EOF >/etc/systemd/system/vaultwarden.service
[Unit]
Description=Bitwarden Server (Powered by Vaultwarden)
Documentation=https://github.com/dani-garcia/vaultwarden
After=network.target

[Service]
User=vaultwarden
Group=vaultwarden
EnvironmentFile=-/opt/vaultwarden/.env
ExecStart=/opt/vaultwarden/bin/vaultwarden
LimitNOFILE=65535
LimitNPROC=4096
PrivateTmp=true
PrivateDevices=true
ProtectHome=true
ProtectSystem=strict
DevicePolicy=closed
ProtectControlGroups=yes
ProtectKernelModules=yes
ProtectKernelTunables=yes
RestrictNamespaces=yes
RestrictRealtime=yes
MemoryDenyWriteExecute=yes
LockPersonality=yes
WorkingDirectory=/opt/vaultwarden
ReadWriteDirectories=/opt/vaultwarden/data
AmbientCapabilities=CAP_NET_BIND_SERVICE

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable -q --now vaultwarden
  msg_ok "Created Service"
}

setup_alpine() {
  msg_info "Installing Dependencies"
  $STD apk add --no-cache \
    openssl \
    argon2
  msg_ok "Installed Dependencies"

  msg_info "Installing Alpine-Vaultwarden"
  $STD apk add --no-cache vaultwarden vaultwarden-openrc
  sed -i 's|export WEB_VAULT_ENABLED=.*|export WEB_VAULT_ENABLED=true|' /etc/conf.d/vaultwarden
  printf '%s\n' 'export SIGNUPS_ALLOWED=false' 'export DISABLE_ICON_DOWNLOAD=true' 'export PUSH_ENABLED=false' >>/etc/conf.d/vaultwarden
  echo -e "export ADMIN_TOKEN=''" >>/etc/conf.d/vaultwarden
  chmod 600 /etc/conf.d/vaultwarden
  echo -e "export ROCKET_ADDRESS=0.0.0.0" >>/etc/conf.d/vaultwarden
  echo -e "export ROCKET_TLS='{certs=\"/etc/ssl/certs/vaultwarden-selfsigned.crt\",key=\"/etc/ssl/private/vaultwarden-selfsigned.key\"}'" >>/etc/conf.d/vaultwarden
  $STD openssl req -x509 -nodes -days 365 -newkey rsa:4096 -keyout /etc/ssl/private/vaultwarden-selfsigned.key -out /etc/ssl/certs/vaultwarden-selfsigned.crt -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost"
  chmod 600 /etc/ssl/private/vaultwarden-selfsigned.key
  chown vaultwarden:vaultwarden /etc/ssl/private/vaultwarden-selfsigned.key
  msg_ok "Installed Alpine-Vaultwarden"

  msg_info "Installing Web-Vault"
  $STD apk add --no-cache vaultwarden-web-vault
  msg_ok "Installed Web-Vault"

  msg_info "Starting Alpine-Vaultwarden"
  $STD rc-service vaultwarden start
  $STD rc-update add vaultwarden default
  msg_ok "Started Alpine-Vaultwarden"
}

run_os_setup
curl -qkfsS --retry 10 --retry-delay 2 --retry-connrefused --max-time 5 https://127.0.0.1:8000/alive >/dev/null || exit 115

motd_ssh
customize
cleanup_lxc
