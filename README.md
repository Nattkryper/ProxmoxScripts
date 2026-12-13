# ProxmoxScripts

An independently maintained downstream of Proxmox Community Scripts. We keep the upstream terminal menus and installation engine, vendor the shared framework and remove its external reporting.

## Lab branch only · four unsigned LXC candidates

Use a disposable Proxmox node and an isolated network. Paste the block into the root Bash shell to define a temporary helper and check the download. The immutable URL and SHA-256 come from the candidate review. This build has no YubiKey signature. Never use the production launcher for an unsigned test. Closing the shell removes the helper. Created guests remain.

```bash
pxstest() {
  local p
  p=$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/beb0f78ccc477483c1e28f0413049d62f91bb2d7/lab.sh) || return 1
  [[ $(sha256sum <<<"$p") == ffc1010a8245644b10c6b9b246d0d680530b98323bae1c115082e1cb503c48ba* ]] || { echo "Checksum failed"; return 1; }
  bash -pc "$p" -- "$@"
}
pxstest verify
```

Run one at a time in the same shell.

```bash
pxstest mqtt
pxstest zigbee2mqtt
pxstest calibre-web-automated
pxstest jellyfin
```

Read the [lab checklist and dependency review](docs/four-lxcs.md) before installing. Port 1883 is unencrypted. Use a test coordinator and private management network. Calibre-Web-Automated deletes staged imports. Use copies only. The instructions below are for the separate production release.

## v0.1.0 · Signed fresh installs

Open **Node → Shell** on Proxmox VE as root. Choose an app by number or press Enter to cancel.

### One-time setup for pxs1

Paste this block once per node, including nodes with the previous fixed v0.1.0 launcher. Setup verifies the launcher checksum and a live signed release before atomically installing the command for root. It accepts the previous official launcher or an identical copy, refuses unknown files and leaves `pxs` untouched.

```bash
(
  set -e
  cd /usr/local/bin
  f=$(mktemp .pxs1.XXXXXXXX)
  trap 'rm -f "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/15027b4ee0f19b860e65d4ddbd1c0973e2d3b818/pxs1 -o "$f"
  echo "92beb43d3aa9c48a82657df2b7b659c93af596d14101ac521d957e39bf8b2974  $f" | sha256sum -c -
  if [[ -L pxs1 || -e pxs1 ]]; then
    [[ -f pxs1 && ! -L pxs1 ]] || exit 1
    cmp -s "$f" pxs1 || echo "4452832d1435e16c3e93f1b5f89354e345a2762c4c800df8a52de0b67861f89c  pxs1" | sha256sum -c - || exit 1
  fi
  chmod 700 "$f"
  "./$f" verify
  mv -fT "$f" pxs1
)
```

Then open the menu with

```bash
pxs1
```

Use `pxs1 list`, `pxs1 verify` or an application name such as `pxs1 vaultwarden`. The signing key stays with the maintainer. No hardware key is needed on the node.

**Updates.** Each run asks [GitHub for the latest published release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release). Only stable version tags with a valid signature from the embedded key, matching verifier and verified bundle are accepted. Future compatible signed releases automatically supply the menu and framework. Pushing to main has no effect. Existing guests and their updaters stay unchanged. The launcher itself stays pinned.

The node needs access to api.github.com and raw.githubusercontent.com. Network errors, API limits, missing signatures and invalid files stop the launch. There is no fallback. A private record in `/var/lib/pxs1/highest` prevents downgrades below the highest release verified on this node and detects changes to that version. Preserve this state. A new node starts at v0.1.0. An unavailable or stale discovery service can hide newer releases. Check withdrawals independently. See [release compatibility and key rotation](docs/signing.md).

### Fixed v0.1.0 without setup

```bash
(p=$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/v0.1.0/pxs) && [[ $(sha256sum <<<"$p") == 4452832d1435e16c3e93f1b5f89354e345a2762c4c800df8a52de0b67861f89c* ]] && bash -pc "$p")
```

Bash checks the launcher in memory before executing it. The release tag shortens the URL. Its contents must still match the fixed SHA-256. A mismatch stops the command before the menu opens.

The launcher verifies the release with OpenSSH and asks for confirmation before starting an installer. Requires Bash, curl, coreutils, Python 3.9+, OpenSSH with SSH signature verification and HTTPS access to raw.githubusercontent.com. The bootstrap checksum must come from a trusted source. Existing `pxs` commands and guest updaters remain on their original pins.

**Scope.** The owner approved fresh installs after testing all five applications across two builds. Vaultwarden and Nginx Proxy Manager were tested with the current payload. AdGuard, Docker and HAOS were tested on the previous shared build. Specific OS and architecture combinations are unconfirmed. The signed wrapper was checked off-host. The original installer still prints experimental warnings because the signed bundle preserves the tested bytes. Reboots, upgrades, recovery, live traffic and all advanced options remain unqualified. Back up first. Do not rely on this release for production recovery.

**Before deploying.** Restrict management access. Docker can allow automatic root console login or SSH password login. Claim the first Nginx Proxy Manager account privately on port 81. Replace Vaultwarden's localhost certificate before entering real credentials. See the [review](docs/pilot.md) for additional risks. Framework checks cannot establish third-party application privacy.

### Download and verify v0.1.0

Independently confirm the release key fingerprint `SHA256:Jx7ve6tGZsaX29mp43kS00443W2hvftu3qrejVRqTGw` and check for withdrawals with the owner. Use a new private directory. This example stops after verification. For installation run `bash -p pxs menu` in that directory. Individual modes include `adguard`, `docker`, `haos`, `vaultwarden`, `nginxproxymanager` and `list`.

```bash
(
  set -eu
  umask 077
  mkdir pxs-v0.1.0
  cd pxs-v0.1.0
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/282b3e33ef1e818fc40b43e09a24504da3cf72db/pxs -o pxs
  echo '4452832d1435e16c3e93f1b5f89354e345a2762c4c800df8a52de0b67861f89c  pxs' | sha256sum -c -
  bash -p pxs verify
)
```

The [signed files](release/v0.1.0) bind the application list, upstream revisions, dependency locks, notices, scope, bundle and file inventory. The pinned launcher contains the trusted public key and verifier digest. Never bypass a mismatch. See [signing and withdrawal](docs/signing.md). The [unsigned lab commands](docs/old-lab.md) are retained only for historical review.

## Applications

| Application | Imported paths | Current verification |
| --- | --- | --- |
| AdGuard Home LXC | [Container](ct/adguard.sh) and [installer](install/adguard-install.sh) | Debian and Alpine logic, static checks and shared LXC mocks |
| Docker VM | [VM](vm/docker-vm.sh) and [guest provisioning](install/docker-guest.sh) | Debian and Ubuntu image mapping, static checks and shared VM mocks |
| Home Assistant OS VM | [VM](vm/haos-vm.sh) | One stable x86-64 image pin, static checks and shared VM mocks |
| Vaultwarden LXC | [Container](ct/vaultwarden.sh) and [installer](install/vaultwarden-install.sh) | Debian 13 source build or Alpine 3.24 packages. Static and shared mock checks |
| Nginx Proxy Manager LXC | [Container](ct/nginxproxymanager.sh) and [installer](install/nginxproxymanager-install.sh) | Debian 13 source build. Static and shared mock checks |

Read [the pilot report](docs/pilot.md) for the exact limitations, dependency decisions, test commands and next milestone. Privacy checks on the framework do not establish what an installed application sends.

## Review and maintenance

* [Shared framework and application onboarding](docs/framework.md) explains how to register apps, package their files and pin downloads. [The registry](policy/applications.tsv) defines the available applications.

* [Architecture and original installation traces](docs/architecture.md) and [upstream dependency review](docs/dependencies.md) document the unmodified upstream revisions.
* [Version manifest](upstream/manifest.json), [pristine inventory](upstream/files.json) and [investigation index](docs/source-index.md) identify the source material.
* [Roadmap and acceptance criteria](docs/roadmap.md) define the import, test, approval and rollback process. [Project instructions](AGENTS.md) apply to contributions.

## Credit

Built on the work of tteck and the Community Scripts contributors. See [NOTICE](NOTICE.md), the [ProxmoxVE MIT notice](LICENSE) and the [core MIT notice](vendor/core/LICENSE). This project is independent of the upstream maintainers.
