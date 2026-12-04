#!/usr/bin/env bash
set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates curl git build-essential pkg-config libssl-dev libsqlite3-dev gnupg
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
base=https://github.com/dani-garcia/bw_web_builds/releases/download/v2026.10.1
curl -fsSLo web.tgz "$base/bw_web_v2026.10.1.tar.gz"
echo '354de9056c871e48db84975985e7d57c111ac6537bd4e4720488019e8638060f  web.tgz' | sha256sum -c -
curl -fsSLo web.asc "$base/bw_web_v2026.10.1.tar.gz.asc"
key=13BB3A34C9E380258CE43D595CB150B31F6426BC
curl -fsSLo signer.asc "https://keys.openpgp.org/vks/v1/by-fingerprint/$key"
gpg --batch --homedir "$tmp" --import signer.asc
gpg --batch --homedir "$tmp" --export "$key" > trusted.gpg
[[ -s trusted.gpg ]]
gpgv --keyring "$tmp/trusted.gpg" web.asc web.tgz
useradd --system --user-group --create-home --home-dir /var/lib/vw-build --shell /usr/sbin/nologin vw-build
as_builder() { runuser -u vw-build -- env HOME=/var/lib/vw-build "$@"; }
cd /var/lib/vw-build
as_builder curl -fsSLo rustup-init https://static.rust-lang.org/rustup/archive/1.29.3/x86_64-unknown-linux-gnu/rustup-init
echo 'b1c8cb14e30889e7e2999e6b69e62d9e9b9ffc0f4df8180564d306d9680e6c55  rustup-init' | sha256sum -c -
as_builder chmod 0700 rustup-init
as_builder ./rustup-init -y --profile minimal --no-modify-path --default-toolchain 1.99.1
as_builder git clone --depth 1 --branch 1.37.5 https://github.com/dani-garcia/vaultwarden.git source
cd source
[[ $(as_builder git rev-parse HEAD) == 6ed6921cc2b0e03b4d74189574d2a5e71c512e97 ]]
as_builder /var/lib/vw-build/.cargo/bin/cargo +1.99.1 build --locked --release --features sqlite --jobs 2
install -d /opt/vaultwarden
install -m 0755 target/release/vaultwarden /opt/vaultwarden/vaultwarden
cd "$tmp"
tar xf web.tgz --no-same-owner -C /opt/vaultwarden
test -f /opt/vaultwarden/web-vault/index.html
useradd --system --user-group --home-dir /var/lib/vaultwarden --shell /usr/sbin/nologin vaultwarden
install -d -m 0700 -o vaultwarden -g vaultwarden /var/lib/vaultwarden
install -m 0600 /dev/null /etc/vaultwarden.env
cat >/etc/vaultwarden.env <<'ENVFILE'
ROCKET_ADDRESS=127.0.0.1
ROCKET_PORT=8000
SIGNUPS_ALLOWED=false
WEB_VAULT_FOLDER=/opt/vaultwarden/web-vault
DATA_FOLDER=/var/lib/vaultwarden
ENVFILE
cat >/etc/systemd/system/vaultwarden.service <<'UNIT'
[Unit]
Description=Vaultwarden
After=network.target
[Service]
User=vaultwarden
Group=vaultwarden
UMask=0077
EnvironmentFile=/etc/vaultwarden.env
WorkingDirectory=/var/lib/vaultwarden
ExecStart=/opt/vaultwarden/vaultwarden
NoNewPrivileges=yes
ProtectSystem=full
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
printf '%s\n' vaultwarden-native-sqlite | install -m 0644 /dev/stdin /etc/proxmoxscripts-app
