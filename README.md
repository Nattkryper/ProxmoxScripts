# ProxmoxScripts

An independently maintained downstream of Proxmox Community Scripts. We keep the upstream terminal menus and installation engine, vendor the shared framework and remove its external reporting.

## Local mode · v0.9.0 lab candidate

Fresh installs now check the official stable release or the supported distribution repository during installation. Use the [local test instructions](docs/local-mode.md) on this branch. The test archive installs **pxs-test** on a Proxmox node or **update-test** inside a supported guest. Both run reviewed files locally. They never fetch our launcher, release metadata or migration catalog during use. The setup instructions below belong to v0.8.1 and still install the previous signed launchers.

## v0.8.1 · Graphical installs and maintenance

Open **Node → Shell** as root and run `pxs1`. Existing graphical launchers automatically resolve the signed inventory. Older permanent text launchers still work in text mode. Use the setup below for blue menus. The menu includes nine installers and two optional host tools. Select **10 · Intel e1000e NIC Offloading Fix**. The [optional host tool](docs/intel-nic.md) starts with a read-only preview. Leave healthy NICs alone.

Choose **11 · [PVE LXC & VM IP Tags](docs/ip-tags.md)** or run `pxs1 add-iptag`. Older launchers may show `add-iptag` until you repeat the node setup below. Choose option 1 to preview or option 3 to enable five-minute updates with yellow tags and black text. Colors apply across the datacenter for each matching IP. The tested yellow-tag timer needs no reinstall. VMs require a working QEMU guest agent.

New LXCs and Docker VMs come with the permanent `update` command. Each run fetches the latest compatible signed updater, verifies its SHA-256 and checks for rollback. Run `update --verify` to verify it without starting the menu or `update --check` for an application check. Internet access is required. No application updates run unattended.

Run `update` to check application versions, system packages and service health. **Update everything** appears when both stages are available. Each stage needs approval. A successful application update stays installed if the system step is cancelled or fails. Find Vaultwarden’s **Set or change admin token** and **Enable or disable admin panel** under **Advanced options**. Both work with saved settings and restart Vaultwarden after confirmation. Disabling keeps the token hash for reactivation. [Review the recovery instructions](updates/README.md#vaultwarden-admin-controls-v081) first.

For Home Assistant OS use `/opt/proxmoxscripts/haos/<VMID>/update` on the creating node. Existing guests are unchanged. Review the [nine update paths and recovery limits](updates/README.md) before making changes. The signed [catalog](release/v0.8.1/updates.json) contains no individual migrations. AdGuard Home can install newer stable versions after publisher verification. Nginx Proxy Manager, Debian Zigbee2MQTT and Calibre-Web-Automated can use official sources without per-version owner approval. Review the source link and pinned identifier carefully. Without a verified publisher signature, a compromised source could supply malicious code. **Cancel** is the default. Continuing requires a separate restart confirmation. Fresh Debian Zigbee2MQTT and Nginx Proxy Manager installs include Git. On existing guests, choose **Advanced options → Install missing Git** to review the package plan if needed. Check mode only reports the missing dependency. Alpine Zigbee2MQTT uses APK.

### Graphical setup

Use this once on a node without graphical `pxs1` or inside each older supported LXC or Docker VM with a fixed updater. Skip this step if you installed the permanent launcher from the test branch. Setup checks pinned file hashes, asks before installing missing prerequisites and runs a guest preview before replacing a recognized command. Open a fresh root shell afterward. Do not run setup inside Home Assistant OS.

```bash
(
  set -e
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/bb57fd711775718dd2c30b013e8cee1eb65e17f2/tools/setup-graphical.sh -o "$f"
  echo "ea6d61f6faeef9648bfb173127a084b788e2507decf6fb6caaa661d62afa6e39  $f" | sha256sum -c -
  /bin/bash -p "$f"
)
```

Run `pxs1` in a terminal at least 64 columns by 18 rows with whiptail installed. Choose an item with the arrow keys and Enter. The blue confirmation defaults to Back. Start re-verifies the pinned kit, checks that the chosen entry belongs to the signed inventory and runs the verified installer. Direct application commands also use the confirmation. Small terminals and missing whiptail retain the signed text interface. The signed verifier and local rollback record are unchanged.

The bootstrap and launcher have pinned SHA-256 hashes. Both are also listed in the signed v0.8.1 manifest. The setup block verifies its downloads by checksum. The installed launcher authenticates the release using the embedded owner key. Guest setup checks the pinned updater checksum. Independently verify the setup digest before first use.

Then open the menu with

```bash
pxs1
```

Use `pxs1 list`, `pxs1 verify` or an application name such as `pxs1 vaultwarden`. The signing key stays with the maintainer. No hardware key is needed on the node.

**Updates.** Each run asks [GitHub for the latest published release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release). Only stable version tags with a valid signature from the embedded key, matching verifier and verified bundle are accepted. Future compatible signed releases automatically supply the menu and framework. Pushing to main has no effect. Older fixed guest launchers need the one-time setup above. The launcher itself stays pinned.

The node needs access to api.github.com and raw.githubusercontent.com. Network errors, API limits, missing signatures and invalid files stop the launch. There is no fallback. A private record in `/var/lib/pxs1/highest` prevents downgrades below the highest release verified on this node and detects changes to that version. Preserve this state. A new node starts at v0.1.0. An unavailable or stale discovery service can hide newer releases. Check withdrawals independently. See [release compatibility and key rotation](docs/signing.md).

### Verify before installing

Use `pxs1 verify` to download and check the latest signed bundle without creating a guest. Requires Bash, curl, coreutils, Python 3.9+ and OpenSSH with SSH signature verification. Independently confirm the trusted signing fingerprint `SHA256:Jx7ve6tGZsaX29mp43kS00443W2hvftu3qrejVRqTGw`. Check [signed files](release/v0.8.1) and [withdrawal instructions](docs/signing.md). The old fixed [v0.1.0 instructions](https://github.com/Nattkryper/ProxmoxScripts/tree/v0.1.0) cover the original five applications only.

**Scope.** The owner reported successful testing of the nine apps and graphical lab menu on earlier builds. The owner also reported all four v0.4.0 updater tests and the permanent guest launcher trial worked. The owner previewed the v0.7.0 warning and source links. The owner previewed the Vaultwarden and Zigbee2MQTT menus. The owner reported success with the Vaultwarden admin controls on test build 9402aa0. The combined kit has offline coverage. Live v0.8.1 installs, Git repair and official-source upgrades remain unverified. Live hardware changes, rollback, every OS variant, network behavior and all upgrade paths remain unverified. Some scripts retain pilot warnings. Back up before installing.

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
