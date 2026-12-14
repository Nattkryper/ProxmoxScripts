#!/bin/bash -p
# Setup for the graphical launcher and existing guest menus.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
(( EUID == 0 )) || { echo 'Run as root.' >&2; exit 77; }
base=https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/116b483b04df60e86bd834ab1a49aee15f24b3da
if command -v pveversion >/dev/null && command -v qm >/dev/null; then
  file=pxs1
  sha=98a6b89b5715c93ac4333b84ee834db6c4bff00ac783ef9bbfd3dbd15f8ac3c9
  cd /usr/local/bin
  if [[ -e pxs1 || -L pxs1 ]]; then
    [[ -f pxs1 && ! -L pxs1 ]] || exit 1
    read -r current _ < <(sha256sum pxs1)
    case "$current" in
      "$sha"|e6f32f596c111da4355cf7d0320d2252c3db99ae3fb01c4c2a88c6eedbd49b8b|f4be410cd4c7c141b5f6198dc074ed8b5b97f2aaaa5716b33db9f134c4fdd372|1eb8cbc0f5eb384a53a57b2c05c08cda42af1216a040ebe044aac367b06628d2|92beb43d3aa9c48a82657df2b7b659c93af596d14101ac521d957e39bf8b2974) ;;
      *) echo "Unknown pxs1 file. No changes." >&2; exit 1 ;;
    esac
  fi
  tmp=$(mktemp .pxs1.XXXXXXXX)
elif [[ -f /usr/bin/update ]] && grep -Eq '^exec /bin/bash -p /opt/proxmoxscripts/[0-9a-f]{64}/pilot\.sh [0-9a-f]{64} update-[a-z0-9-]+$' /usr/bin/update ||
     [[ -f /etc/apt/sources.list.d/docker.sources && -f /etc/docker/daemon.json ]]; then
  file=updates/guest.py
  sha=5be71a92224069832af25665674d8c85df0111f3de79cc28af8589c719566e01
  tmp=$(mktemp /tmp/pxs-ui.XXXXXXXX)
else
  echo "Expected a Proxmox node or a supported ProxmoxScripts guest." >&2
  exit 1
fi
trap 'rm -f -- "$tmp"' EXIT
curl -qfsS --proto '=https' --connect-timeout 15 --max-time 90 "$base/$file" -o "$tmp"
echo "$sha  $tmp" | sha256sum -c -
packages=()
if [[ $file != pxs1 && -f /usr/bin/update ]] && grep -q ' update-adguard$' /usr/bin/update; then
  command -v gpgv >/dev/null || packages+=(gpgv)
fi
if [[ -f /etc/alpine-release ]]; then
  [[ -x /usr/bin/whiptail ]] || packages+=(newt)
  command -v ssh-keygen >/dev/null || packages+=(openssh-keygen)
else
  [[ -x /usr/bin/whiptail ]] || packages+=(whiptail)
  command -v ssh-keygen >/dev/null || packages+=(openssh-client)
  if [[ $file != pxs1 && -f /usr/bin/update ]] && grep -q ' update-vaultwarden$' /usr/bin/update; then
    command -v git >/dev/null || packages+=(git)
    command -v gpgv >/dev/null || packages+=(gpgv)
  fi
fi
[[ -x /usr/bin/python3 ]] || packages+=(python3)
if (( ${#packages[@]} )); then
  printf 'Missing packages: %s\n' "${packages[*]}"
  read -r -p 'Install these from configured repositories? [y/N] ' reply
  [[ $reply == [Yy] ]] || exit 1
  if [[ -f /etc/alpine-release ]]; then
    apk add --no-cache "${packages[@]}"
  else
    apt-get --error-on=any update
    apt-get install --no-remove "${packages[@]}"
  fi
fi
[[ -x /usr/bin/whiptail ]] || exit 1
if [[ $file == pxs1 ]]; then
  chmod 700 "$tmp"
  "./$tmp" verify
  mv -fT "$tmp" pxs1
  echo 'Verified the signed release. Run pxs1 to open the menu.'
else
  /usr/bin/python3 -I "$tmp" --install
  echo 'Open a new root shell. Run update --verify to check the signed release, then update for the menu.'
fi
