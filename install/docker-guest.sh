#!/bin/bash
# Run only in a disposable Debian/Ubuntu image or its first-boot service.
set -euo pipefail
case ${1:-} in
  image) ;;
  firstboot) exec >>/var/log/install-docker.log 2>&1 ;;
  *) exit 64 ;;
esac
if command -v pveversion >/dev/null; then exit 77; fi
. /etc/os-release
case $ID:$VERSION_CODENAME in
  debian:bookworm|debian:trixie|ubuntu:jammy|ubuntu:noble|ubuntu:resolute) ;;
  *) echo "Unsupported Docker package source" >&2; exit 1 ;;
esac

export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 update --error-on=any
apt-get -o Acquire::Retries=3 install -y qemu-guest-agent curl ca-certificates python3 whiptail openssh-client
base="https://download.docker.com/linux/$ID"
key=$(mktemp)
trap 'rm -f "$key"' EXIT
curl -q --proto '=https' -fsS --retry 3 "$base/gpg" -o "$key"
printf '%s  %s\n' 1500c1f56fa9e26b9b8f42452a553675796ade0807cdce11975eb98170b3a570 "$key" | sha256sum -c -
install -d -m 0755 /etc/apt/keyrings
install -m 0644 "$key" /etc/apt/keyrings/docker.asc
cat >/etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: $base
Suites: $VERSION_CODENAME
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
apt-get -o Acquire::Retries=3 update --error-on=any
apt-get -o Acquire::Retries=3 install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
mkdir -p /etc/docker
cat >/etc/docker/daemon.json <<'EOF'
{
  "storage-driver": "overlay2",
  "log-driver": "json-file",
  "log-opts": { "max-size": "10m", "max-file": "3" }
}
EOF
/usr/bin/python3 -I /root/pxs-menu.py --provision
systemctl enable docker qemu-guest-agent
if [[ $1 == firstboot ]]; then
  systemctl restart docker
  docker info >/dev/null
  touch /root/.docker-installed
fi
