# ProxmoxScripts

An independently maintained downstream of Proxmox Community Scripts. We keep the upstream terminal menus and installation engine, vendor the shared framework and remove its external reporting.

## v0.1.0 · Signed fresh installs

Open **Node → Shell** on Proxmox VE as root. Choose an app by number or press Enter to cancel.

### Short command for repeat use

After the one-time setup below, open the menu with

```bash
pxs1
```

<details>
<summary>One-time setup per node</summary>

Paste this block once. It checks the launcher SHA-256 before installing it for root. It keeps the older `pxs` pilot intact and refuses to overwrite `pxs1`. This copy stays pinned to v0.1.0. Every run verifies the downloaded release against the embedded YubiKey public key.

```bash
(
  set -e
  cd /usr/local/bin
  f=$(mktemp .pxs.XXXXXXXXXX)
  trap 'rm -f -- "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/v0.1.0/pxs -o "$f"
  echo "4452832d1435e16c3e93f1b5f89354e345a2762c4c800df8a52de0b67861f89c  $f" | sha256sum -c -
  chmod 700 "$f"
  ln -T "$f" pxs1
)
```

Run `pxs1 verify` to verify without creating a guest. Use `pxs1 vaultwarden` or another app name to skip the selection menu.

**What happens after an update?** `pxs1 list` shows the five apps in v0.1.0. Adding guests to your node or pushing changes to GitHub leaves that menu unchanged. New installers and framework fixes require a new signed release and a deliberate launcher upgrade. Rerunning this setup will leave an existing `pxs1` untouched. Each run requires GitHub access, and installs also depend on the availability of external packages and images.

</details>

### One paste without setup

```bash
(p=$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/v0.1.0/pxs) && [[ $(sha256sum <<<"$p") == 4452832d1435e16c3e93f1b5f89354e345a2762c4c800df8a52de0b67861f89c* ]] && bash -pc "$p")
```

Bash checks the launcher in memory before executing it. The release tag shortens the URL. Its contents must still match the fixed SHA-256. A mismatch stops the command before the menu opens.

The launcher verifies the release with OpenSSH and asks for confirmation before starting an installer. Requires Bash, curl, coreutils, Python 3.9+, OpenSSH with SSH signature verification and HTTPS access to raw.githubusercontent.com. The bootstrap checksum must come from a trusted source. Existing `pxs` commands and guest updaters remain on their original pins.

**Scope.** The owner approved fresh installs after testing all five applications across two builds. Vaultwarden and Nginx Proxy Manager were tested with the current payload. AdGuard, Docker and HAOS were tested on the previous shared build. Specific OS and architecture combinations are unconfirmed. The signed wrapper was checked off-host. The original installer still prints experimental warnings because the signed bundle preserves the tested bytes. Reboots, upgrades, recovery, live traffic and all advanced options remain unqualified. Back up first. Do not rely on this release for production recovery.

**Before deploying.** Restrict management access. Docker can allow automatic root console login or SSH password login. Claim the first Nginx Proxy Manager account privately on port 81. Replace Vaultwarden's localhost certificate before entering real credentials. See the [review](docs/pilot.md) for additional risks. Framework checks cannot establish third-party application privacy.

### Download and verify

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
