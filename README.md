# ProxmoxScripts

An independently maintained downstream of Proxmox Community Scripts. We keep the upstream terminal menus and installation engine, vendor the shared framework and remove its external reporting.

**Experimental pilot for disposable Proxmox VE lab nodes only.** No stable release exists. The owner reported success with all three previous installers. This [five-app candidate](release/v0.1.0-rc.1.json) awaits [isolated testing](docs/lab.md). Use dummy data, keep Nginx Proxy Manager port 81 private and set up trusted TLS before using Vaultwarden credentials. The install commands can change host packages, storage and networking.

## One-line lab commands

Open **Node → Shell** as root on a disposable Proxmox VE node. Paste one command below. No setup is required. Press Enter at the confirmation prompt to cancel.

**Trust boundary.** These Community Scripts style commands run the launcher directly from GitHub over HTTPS at a fixed commit. They trust GitHub to serve the launcher correctly. The launcher verifies the source archive, rebuilt pilot and file inventory. To also verify the launcher SHA-256 before execution, use [the one-time setup](#one-time-setup) or the verified single-use commands below.

**AdGuard Home LXC**

```bash
bash -c "$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh)" -- adguard
```

**Docker VM**

```bash
bash -c "$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh)" -- docker
```

**Home Assistant OS VM**

```bash
bash -c "$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh)" -- haos
```

**Vaultwarden LXC**

```bash
bash -c "$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh)" -- vaultwarden
```

**Nginx Proxy Manager LXC**

```bash
bash -c "$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh)" -- nginxproxymanager
```

**Verify the pilot without creating a guest**

```bash
bash -c "$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh)" -- verify
```

### One-time setup

Paste this block once per node. It verifies the pinned launcher and installs it at `/usr/local/bin/pxs`. It stops if that name already exists. No guest is created, and the launcher never updates itself.

```bash
(
  set -e
  cd /usr/local/bin
  f=$(mktemp .pxs.XXXXXXXXXX)
  trap 'rm -f -- "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh -o "$f"
  echo "cf537da4f16258de3c93e44f9eec747855362de37ff6c98e3d4eff4ea7a5b2d6  $f" | sha256sum -c -
  chmod 700 "$f"
  ln -T "$f" pxs
  echo "Ready. Try pxs verify"
)
```

**Already installed an earlier pxs?** It stays pinned to the earlier framework. Use the direct commands above or the verified single-use commands below to test this version without replacing it. Existing guests keep their own pinned update files.

### Quick commands

**List the applications in this build**

```bash
pxs list
```

**Verify the pilot without creating a guest**

```bash
pxs verify
```

**AdGuard Home LXC**

```bash
pxs adguard
```

**Docker VM**

```bash
pxs docker
```

**Home Assistant OS VM**

```bash
pxs haos
```

**Vaultwarden LXC**

```bash
pxs vaultwarden
```

**Nginx Proxy Manager LXC**

```bash
pxs nginxproxymanager
```

Press Enter at the confirmation prompt to cancel. For the first test, try AdGuard Home with Debian 13 and Default Settings. Keep Docker isolated because its login settings may allow root access.

<details>
<summary>Single-use commands with launcher SHA-256 verification</summary>

Open **Node → Shell** as root and paste one complete line. Start with **Verify only** if you want to check the download without creating a guest. An installation asks for confirmation before opening the upstream menus. Press Enter at that prompt to cancel.

### Verify only

```bash
(f=$(mktemp /tmp/pxs.XXXXXXXXXX) && trap 'rm -f "$f"' EXIT && curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh -o "$f" && echo "cf537da4f16258de3c93e44f9eec747855362de37ff6c98e3d4eff4ea7a5b2d6  $f" | sha256sum -c - && bash -p "$f" verify)
```

### AdGuard Home LXC

```bash
(f=$(mktemp /tmp/pxs.XXXXXXXXXX) && trap 'rm -f "$f"' EXIT && curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh -o "$f" && echo "cf537da4f16258de3c93e44f9eec747855362de37ff6c98e3d4eff4ea7a5b2d6  $f" | sha256sum -c - && bash -p "$f" adguard)
```

For the first lab run, select Debian 13 and Default Settings.

### Docker VM

```bash
(f=$(mktemp /tmp/pxs.XXXXXXXXXX) && trap 'rm -f "$f"' EXIT && curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh -o "$f" && echo "cf537da4f16258de3c93e44f9eec747855362de37ff6c98e3d4eff4ea7a5b2d6  $f" | sha256sum -c - && bash -p "$f" docker)
```

Keep the VM isolated. Depending on the cloud-init choice, the pilot can enable root console autologin or request root SSH password login.

### Home Assistant OS VM

```bash
(f=$(mktemp /tmp/pxs.XXXXXXXXXX) && trap 'rm -f "$f"' EXIT && curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh -o "$f" && echo "cf537da4f16258de3c93e44f9eec747855362de37ff6c98e3d4eff4ea7a5b2d6  $f" | sha256sum -c - && bash -p "$f" haos)
```

### Vaultwarden LXC

```bash
(f=$(mktemp /tmp/pxs.XXXXXXXXXX) && trap 'rm -f "$f"' EXIT && curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh -o "$f" && echo "cf537da4f16258de3c93e44f9eec747855362de37ff6c98e3d4eff4ea7a5b2d6  $f" | sha256sum -c - && bash -p "$f" vaultwarden)
```

### Nginx Proxy Manager LXC

```bash
(f=$(mktemp /tmp/pxs.XXXXXXXXXX) && trap 'rm -f "$f"' EXIT && curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh -o "$f" && echo "cf537da4f16258de3c93e44f9eec747855362de37ff6c98e3d4eff4ea7a5b2d6  $f" | sha256sum -c - && bash -p "$f" nginxproxymanager)
```

</details>

### What the command checks

Requires Bash, curl, coreutils, tar, gzip, Python 3.9+ and HTTPS access to raw.githubusercontent.com and codeload.github.com. No Windows transfer or Git checkout is needed. The one-time setup and verified single-use commands check the [launcher](https://github.com/Nattkryper/ProxmoxScripts/blob/9a4626088819dd9327d45a0d8c4db518fb6bfa38/lab.sh) before running it. The launcher authenticates the [pinned source archive](https://github.com/Nattkryper/ProxmoxScripts/tree/0e13c45cd3ba7786d5ebb8473b50978a8dcda3a3) against its embedded SHA-256, rebuilds the pilot locally and checks both the archive and its file manifest against the [recorded pilot hashes](docs/pilot.md#recorded-local-result). The terminal stays available for menu input.

These are unsigned lab builds. Trust in the initial command matters. A compromised page could replace both URL and checksum. If any check fails, stop. GitHub can also change archive compression. Recheck the source independently before updating a pin. Never bypass a failed check or run the pristine import directly.

**Verify only** checks launcher and framework integrity. It skips Proxmox changes, guest creation, application downloads and service tests. Installations may make additional requests as described in the [dependency review](docs/pilot.md#remaining-trust-and-traffic).

## Pilot

| Application | Imported paths | Current verification |
| --- | --- | --- |
| AdGuard Home LXC | [Container](ct/adguard.sh) and [installer](install/adguard-install.sh) | Debian and Alpine logic, static checks and shared LXC mocks |
| Docker VM | [VM](vm/docker-vm.sh) and [guest provisioning](install/docker-guest.sh) | Debian and Ubuntu image mapping, static checks and shared VM mocks |
| Home Assistant OS VM | [VM](vm/haos-vm.sh) | One stable x86-64 image pin, static checks and shared VM mocks |
| Vaultwarden LXC | [Container](ct/vaultwarden.sh) and [installer](install/vaultwarden-install.sh) | Debian 13 source build or Alpine 3.24 packages. Static and shared mock checks |
| Nginx Proxy Manager LXC | [Container](ct/nginxproxymanager.sh) and [installer](install/nginxproxymanager-install.sh) | Debian 13 source build. Static and shared mock checks |

Read [the pilot report](docs/pilot.md) for the exact limitations, dependency decisions, test commands and next milestone. Privacy checks on the framework do not establish what an installed application sends.

## Review and maintenance

* [Shared framework and application onboarding](docs/framework.md) explains how to register apps, package their files and pin downloads. [The registry](policy/applications.tsv) defines the available pilots.

* [Architecture and original installation traces](docs/architecture.md) and [upstream dependency review](docs/dependencies.md) document the unmodified upstream revisions.
* [Version manifest](upstream/manifest.json), [pristine inventory](upstream/files.json) and [investigation index](docs/source-index.md) identify the source material.
* [Roadmap and acceptance criteria](docs/roadmap.md) define the import, test, approval and rollback process. [Project instructions](AGENTS.md) apply to contributions.

## Credit

Built on the work of tteck and the Community Scripts contributors. See [NOTICE](NOTICE.md), the [ProxmoxVE MIT notice](LICENSE) and the [core MIT notice](vendor/core/LICENSE). This project is independent of the upstream maintainers.
