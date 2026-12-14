# ProxmoxScripts

An independently maintained downstream of Proxmox Community Scripts. We keep the upstream terminal menus and installation engine, vendor the shared framework and remove its external reporting.

**Lab branch** · The [Intel NIC offloading tool](docs/intel-nic.md) and [nine-app update menu](updates/README.md) are experimental. The signed command below still installs v0.2.0.

## Graphical pxs1 and update · test branch

Run this once in the node's root Bash shell for pxs1. Run it separately inside each supported test LXC or Docker VM for update. It recognizes existing installations, checks pinned file hashes and asks before installing missing prerequisites. It never walks the node's guests. Do not run this inside Home Assistant OS.

```bash
(
  set -e
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/fd02af983c8f24b6b85c1936cf71d422c7715aec/tools/setup-graphical.sh -o "$f"
  echo "8586ee9a9c279332e10f8bf978a80cee5fda4acd668f50dcb9b16c5c4eda2182  $f" | sha256sum -c -
  /bin/bash -p "$f"
)
```

Run `pxs1` in a terminal at least 64 columns by 18 rows with whiptail installed. Choose an item with the arrow keys and Enter. The blue confirmation defaults to Back. Start re-verifies the pinned kit, checks that the chosen entry belongs to the signed inventory and runs the verified installer. Direct application commands also use the confirmation. Small terminals and missing whiptail retain the signed text interface. The signed verifier and local rollback record are unchanged.

Inside a test guest run `update` and choose option 2. See [guest update behavior](updates/README.md). The setup uses unsigned, checksum-pinned lab UI files. The graphical v0.2.0 menu adds **10 · Intel e1000e NIC Offloading Fix** as a separately signed host lab tool. Open it for a read-only preview. Leave healthy NICs unchanged. See [trial precautions](docs/intel-nic.md). The v0.2.0 installers retain their own titles and console output. This branch's installer branding, default guest provisioning and production inclusion of the Intel tool require a future approved release. The host setup accepts the previous permanent text and graphical launchers. To return to the permanent text launcher, independently verify the installed lab launcher matches SHA-256 e6f32f596c111da4355cf7d0320d2252c3db99ae3fb01c4c2a88c6eedbd49b8b and use that hash in the existing-file check in the original setup below.

## v0.2.0 · Signed fresh installs

Open **Node → Shell** on Proxmox VE as root. Choose an app by number or press Enter to cancel.

Already using the permanent launcher? Run `pxs1 list` to check for nine entries, then `pxs1` to open the menu. If your copy still reports v0.1.0 after publication, check GitHub Latest and use setup below if you have the old fixed launcher.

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

### Verify before installing

Use `pxs1 verify` to download and check the latest signed bundle without creating a guest. Requires Bash, curl, coreutils, Python 3.9+ and OpenSSH with SSH signature verification. Independently confirm the trusted signing fingerprint `SHA256:Jx7ve6tGZsaX29mp43kS00443W2hvftu3qrejVRqTGw`. Check [signed files](release/v0.2.0) and [withdrawal instructions](docs/signing.md). The old fixed [v0.1.0 instructions](https://github.com/Nattkryper/ProxmoxScripts/tree/v0.1.0) cover the original five applications only.

**Scope.** The owner reported successful installs for all nine applications across three builds. The four additions were tested with this exact payload using the lab launcher. Signed delivery was checked off-host. Full OS, architecture, reboot, update, rollback and network behavior remain unverified. The tested payload retains its original lab warnings. Back up before installing.

**Before deploying.** Restrict management access and claim admin accounts immediately. Check Docker VM root login settings, configure trusted TLS for Vaultwarden and keep port 81 private. Mosquitto uses plaintext port 1883. Use copies for Calibre imports. Read the [four new application notes](docs/four-lxcs.md).

## Applications

| Application | Imported paths | Current verification |
| --- | --- | --- |
| AdGuard Home LXC | [Container](ct/adguard.sh) and [installer](install/adguard-install.sh) | Debian and Alpine logic, static checks and shared LXC mocks |
| Docker VM | [VM](vm/docker-vm.sh) and [guest provisioning](install/docker-guest.sh) | Debian and Ubuntu image mapping, static checks and shared VM mocks |
| Home Assistant OS VM | [VM](vm/haos-vm.sh) | One stable x86-64 image pin, static checks and shared VM mocks |
| Vaultwarden LXC | [Container](ct/vaultwarden.sh) and [installer](install/vaultwarden-install.sh) | Debian 13 source build or Alpine 3.24 packages. Static and shared mock checks |
| Nginx Proxy Manager LXC | [Container](ct/nginxproxymanager.sh) and [installer](install/nginxproxymanager-install.sh) | Debian 13 source build. Static and shared mock checks |
| Mosquitto MQTT LXC | [Installer](install/mqtt-install.sh) | `pxs1 mqtt` |
| Zigbee2MQTT LXC | [Installer](install/zigbee2mqtt-install.sh) | `pxs1 zigbee2mqtt` |
| Jellyfin LXC | [Installer](install/jellyfin-install.sh) | `pxs1 jellyfin` |
| Calibre-Web-Automated LXC | [Installer](install/calibre-web-automated-install.sh) | `pxs1 calibre-web-automated` |

Read [the pilot report](docs/pilot.md) for the exact limitations, dependency decisions, test commands and next milestone. Privacy checks on the framework do not establish what an installed application sends.

## Review and maintenance

* [Shared framework and application onboarding](docs/framework.md) explains how to register apps, package their files and pin downloads. [The registry](policy/applications.tsv) defines the available applications.

* [Architecture and original installation traces](docs/architecture.md) and [upstream dependency review](docs/dependencies.md) document the unmodified upstream revisions.
* [Version manifest](upstream/manifest.json), [pristine inventory](upstream/files.json) and [investigation index](docs/source-index.md) identify the source material.
* [Roadmap and acceptance criteria](docs/roadmap.md) define the import, test, approval and rollback process. [Project instructions](AGENTS.md) apply to contributions.

## Credit

Built on the work of tteck and the Community Scripts contributors. See [NOTICE](NOTICE.md), the [ProxmoxVE MIT notice](LICENSE) and the [core MIT notice](vendor/core/LICENSE). This project is independent of the upstream maintainers.
