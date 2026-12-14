# ProxmoxScripts

An independently maintained downstream of Proxmox Community Scripts. We keep the upstream terminal menus and installation engine, vendor the shared framework and remove its external reporting.

## Test branch · permanent guest launcher

Run once as root inside a backed-up ProxmoxScripts test LXC or Docker VM. This checksum-pinned launcher is experimental. Setup offers missing prerequisites and runs the latest signed updater in check mode before installing. Package checks can refresh indexes. Do not use inside Home Assistant OS.

```bash
(
  set -e
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/22fcd5673577f6ebccf62c6417f4f954157c5a4e/tools/setup-graphical.sh -o "$f"
  echo "dde1451fb6af70407a5cb208f49be0be603a9ede5048a71e794b7f393fd48754  $f" | sha256sum -c -
  /bin/bash -p "$f"
)
```

Open a new root shell. Run `update --verify` for verification alone, then `update` for the graphical menu. Choose option 2 for an application check. Each invocation needs network access. A newer compatible signed release supplies the next updater automatically. No applications update unattended. See [trust, recovery and compatibility](updates/README.md). The production setup below installs the previous fixed updater.

## v0.4.0 · Graphical installs and maintenance

Open **Node → Shell** as root and run `pxs1`. Existing graphical launchers automatically resolve the signed inventory. Older permanent text launchers still work in text mode. Use the setup below for blue menus. Choose one of nine installers or **10 · Intel e1000e NIC Offloading Fix**. The [optional host tool](docs/intel-nic.md) starts with a read-only preview. Leave healthy NICs alone.

New supported LXCs and Docker VMs include `update`. For Home Assistant OS use `/opt/proxmoxscripts/haos/<VMID>/update` on the creating node. Existing guests are unchanged. Review the [nine update paths and recovery limits](updates/README.md) before making changes. The separately signed [catalog](release/v0.4.0/updates.json) approves no application migrations for AdGuard Home, Nginx Proxy Manager, Calibre-Web-Automated or Debian Zigbee2MQTT. AdGuard Home can apply publisher-signed patches in the installed major and minor series after confirmation. The other three show upstream availability and still need signed approval to migrate. Alpine Zigbee2MQTT uses APK.

### Graphical setup

Run this once in the node's root Bash shell for pxs1 if you do not already have the graphical launcher. Run it separately inside each supported LXC or Docker VM for update. It recognizes existing installations, checks pinned file hashes and asks before installing missing prerequisites. If you used the temporary v0.4.0 test command, run this setup to keep the new updater. Open a fresh root shell and type `update`, then choose option 2 to check. Setup never walks the node's guests. Do not run this inside Home Assistant OS.

```bash
(
  set -e
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/03a58798d9cc7afe526c58ace9582e1f7419a3f3/tools/setup-graphical.sh -o "$f"
  echo "4cb308174607ca6df09d3486341e6a0cdc7c760d58d10589c3c7e24460111a11  $f" | sha256sum -c -
  /bin/bash -p "$f"
)
```

Run `pxs1` in a terminal at least 64 columns by 18 rows with whiptail installed. Choose an item with the arrow keys and Enter. The blue confirmation defaults to Back. Start re-verifies the pinned kit, checks that the chosen entry belongs to the signed inventory and runs the verified installer. Direct application commands also use the confirmation. Small terminals and missing whiptail retain the signed text interface. The signed verifier and local rollback record are unchanged.

The bootstrap and launcher have pinned SHA-256 hashes. Both are also listed in the signed v0.4.0 manifest. The setup block verifies its downloads by checksum. The installed launcher authenticates the release using the embedded owner key. Guest setup checks the pinned updater checksum. Independently verify the setup digest before first use.

Then open the menu with

```bash
pxs1
```

Use `pxs1 list`, `pxs1 verify` or an application name such as `pxs1 vaultwarden`. The signing key stays with the maintainer. No hardware key is needed on the node.

**Updates.** Each run asks [GitHub for the latest published release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release). Only stable version tags with a valid signature from the embedded key, matching verifier and verified bundle are accepted. Future compatible signed releases automatically supply the menu and framework. Pushing to main has no effect. Existing guests and their updaters stay unchanged. The launcher itself stays pinned.

The node needs access to api.github.com and raw.githubusercontent.com. Network errors, API limits, missing signatures and invalid files stop the launch. There is no fallback. A private record in `/var/lib/pxs1/highest` prevents downgrades below the highest release verified on this node and detects changes to that version. Preserve this state. A new node starts at v0.1.0. An unavailable or stale discovery service can hide newer releases. Check withdrawals independently. See [release compatibility and key rotation](docs/signing.md).

### Verify before installing

Use `pxs1 verify` to download and check the latest signed bundle without creating a guest. Requires Bash, curl, coreutils, Python 3.9+ and OpenSSH with SSH signature verification. Independently confirm the trusted signing fingerprint `SHA256:Jx7ve6tGZsaX29mp43kS00443W2hvftu3qrejVRqTGw`. Check [signed files](release/v0.4.0) and [withdrawal instructions](docs/signing.md). The old fixed [v0.1.0 instructions](https://github.com/Nattkryper/ProxmoxScripts/tree/v0.1.0) cover the original five applications only.

**Scope.** The owner reported successful testing of the nine apps and graphical lab menu on earlier builds. The owner also reported all four v0.4.0 updater tests worked. The combined signed kit has offline coverage. Live hardware changes, rollback, every OS variant, network behavior and all upgrade paths remain unverified. Some scripts retain pilot warnings. Back up before installing.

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
