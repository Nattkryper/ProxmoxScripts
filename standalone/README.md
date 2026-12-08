# Standalone Proxmox VE scripts

Each Bash file runs independently on the Proxmox node. Save and review the chosen file, then invoke it with Bash. Bash 5 and jq are required for the main workflows. The scripts report missing dependencies. No checkout or project bootstrap is required.

```sh
bash adguard-home.sh --help
bash nic-offload.sh --list
bash docker-vm.sh --help
bash haos-vm.sh --help
bash docker-update.sh --help
```

To pass reviewed file contents to Bash, put a script label immediately after the contents, followed by its arguments.

```sh
bash -c "$(cat ./haos-vm.sh)" haos-vm.sh --help
```

### AdGuard Home

```sh
bash adguard-home.sh --list
bash adguard-home.sh --id 101 --name adguard --storage ROOTFS_STORAGE --bridge BRIDGE \
  --template TEMPLATE_STORAGE:DEBIAN_TEMPLATE_FILE
```

Use the exact filename of a trusted Proxmox Debian 12 or 13 AMD64 standard template. If absent, pass `--download-template` to include the named `pveam download` in the plan. It checks that the template exists in the node's cached official system appliance catalogue. Proxmox owns template download and verification. The script does not refresh the catalogue or independently attest a previously installed template.

The defaults are 2 cores, 1024 MiB, 8 GiB and DHCP. The smaller 1 core, 512 MiB and 2 GiB preset can be selected with `--cores 1 --memory 512 --disk 2`. Live suitability depends on query load, retained logs and filter lists. Use `--ip`, `--gateway` and `--vlan` as needed. The default timezone is UTC. For `--timezone`, use `UTC`, `host`, or a name listed in the Proxmox node’s `/usr/share/zoneinfo/zone.tab`, such as `Europe/Oslo`. The script treats `Etc/UTC` as `UTC`. IPv6 is set to manual. Review the preview. Apply with `--apply` and type `CREATE ID`.

The script verifies the pinned [AdGuard Home v1.0.0](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.0) archive SHA-256, extracts only the binary, and runs it under a dedicated account with low-port binding capability. After start it checks service state and reports the IPv4 setup URL when assigned. If DHCP is still pending, use the displayed guest command. Setup normally uses port 3000 and DNS TCP/UDP 53. Keep the setup wizard on a trusted management network. After a failure, review the PVE task and guest journal. A partly created guest and a downloaded template may remain. Back up the guest and its `/var/lib/adguardhome` state before any upgrades. Alpine, ARM, AdGuard-managed DHCP and in-app binary updates are outside this installer.

### NIC offload

```sh
bash nic-offload.sh --iface INTERFACE
bash nic-offload.sh --iface INTERFACE --apply
bash nic-offload.sh --iface INTERFACE --restore
bash nic-offload.sh --iface INTERFACE --persist
```

Use a spare NIC and keep a local or out-of-band console available. Runtime apply and restore accept one selected Ethernet interface. Apply checks device identity and full feature states, and records the original before touching the driver. Target features are TSO, GSO, GRO and LRO. Unexpected results trigger a verified restore attempt. Failed reads or an incomplete restore retain the original snapshot in `/run/proxmoxscripts-nic`.

Persistence requires a previously applied and tested profile plus a second confirmation. It accepts PCI Ethernet with a permanent unicast MAC, excluding virtual functions. Enrollment writes its own dedicated systemd unit, profile and readable Bash boot handler from this file's functions. The handler needs only local system tools at boot. At replay it checks the interface name, PCI path, hardware IDs, driver, permanent/current MAC and the full previous feature baseline. It applies once and records the boot-local original and observed states. Late or changed interfaces are skipped. Enrollment starts no service and does not restart networking.

To disable future replay, rename `/etc/proxmoxscripts-nic-profile/profile.json` to `profile.disabled` on the console or mounted root filesystem. If the boot job is running, wait for it to finish and check `journalctl -b -u proxmoxscripts-nic-profile.service`. Use `--restore` while the boot-local original still exists, or reboot with the profile disabled. Retire prior dedicated artifacts before switching between the Phase 1 integration implementation and this version. Both use the same per-interface lock and runtime rollback format. The persistent formats differ and existing installation paths block enrollment.

### VMs and Docker package update

```sh
bash docker-vm.sh --id 102 --name docker --storage IMAGE_STORAGE --bridge BRIDGE \
  --build YYYYMMDD-N --sha512 VERIFIED_SHA512 --key ED25519_PUBLIC_KEY_FILE
bash haos-vm.sh --id 103 --name haos --storage IMAGE_STORAGE --bridge BRIDGE
bash docker-update.sh 102 --backup-storage BACKUP_STORAGE
```

VM installers target AMD64 PVE 9 with 2 cores, 4096 MiB, a 32 GiB disk and DHCP by default. Review the preview, add `--apply` and type `CREATE ID` to create a stopped VM. Allow the planned disk size plus 2 GiB staging space in `/var/tmp`. The scripts repeat ID, storage and bridge checks before a single `qm create` with disk import. Inspect PVE task output and any partial resources after a failure. Automatic cleanup is restricted to the private staging directory.

Docker uses the official [Debian 13 generic AMD64 cloud image](https://cloud.debian.org/images/cloud/trixie/). Review the dated build's SHA512SUMS on Debian's official HTTPS distribution site before supplying the build and exact digest. The installer verifies the downloaded image against that value. A detached signature was unavailable in the example [Debian build directory](https://cloudfront.debian.net/cdimage/cloud/trixie/20261130-2678/). [Published SHA512SUMS](https://cloudfront.debian.net/cdimage/cloud/trixie/20261130-2678/SHA512SUMS). It requires `virt-customize` and a working libguestfs appliance. Debian installs `docker.io` and the QEMU guest agent from its configured apt sources on first boot. Supply a trusted Ed25519 public key and inspect first-boot logs from the guest console if setup fails. HAOS uses the pinned [16.3 AMD64 KVM appliance](https://github.com/home-assistant/operating-system/releases/tag/16.3), its published asset SHA-256 and UEFI with Secure Boot disabled. Review the historical pin before deploying. Start each VM separately after reviewing its configuration.

The updater works on installer-owned Debian 13 Docker VMs with operational guest agents and trusted Debian apt sources. It previews the cached `docker.io` candidate and refuses dependency changes and downgrades. A maintenance window is required for the stop-mode backup and possible Docker restart. Specify backup storage with adequate space, back up external volumes separately, add `--apply` and type `UPDATE ID`. The updater retains existing backups and modified package conffiles. If it fails or times out, inspect the backup task, package state and Docker service before retrying. Restore a completed backup to a new free VM ID, disconnect its network before starting, validate data and workloads, then plan a controlled cutover. The updater covers the Docker package only.

## Community Scripts comparison

References were read from Community Scripts commit `1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf`. The standalone scripts use this repository's own implementation. Live interoperability and performance remain to be tested.

| Workflow | Capabilities and intentional differences |
|---|---|
| AdGuard Home | The Community Debian defaults are 1 core, 512 MiB and 2 GiB. It also offers Alpine, selects the latest upstream binary via helper code and directs Debian users to the app UI for updates. This installer retains its larger adjustable defaults, adds a reviewed optional Proxmox template download and reports service/address status. It uses a pinned release, unprivileged Debian LXC and dedicated service account. [Community launcher](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/ct/adguard.sh), [Community guest setup](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/install/adguard-install.sh) |
| NIC | Community's fixer targets Intel e1000/e1000e, offers multiple interfaces, can install ethtool and immediately starts enabled services that change checksum, segmentation and VLAN offloads. Published PR #3 offered runtime apply/restore only. This repository's local integration and standalone versions add opt-in boot replay with baseline and identity checks. They restrict the target flags and select one interface at a time, retaining a verified original for restoration. [Community NIC fixer](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/tools/pve/nic-offloading-fix.sh) |
| Docker VM and updater | Community offers additional Debian and Ubuntu choices, VM tuning and access modes, a smaller 10 GiB default, default VM startup and Docker's convenience installer during customization or first boot. Its access configurations include root/password login or console autologin. The standalone uses reviewed Debian 13 images, SSH-key access, Debian packages, no default start, and a separate backup-first package update. Ubuntu, Docker CE, password access, static addressing at creation and advanced hardware tuning remain outside its scope. [Community Docker VM](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/vm/docker-vm.sh) |
| Home Assistant OS VM | Community offers release channels, an alternate upstream mirror, CPU model selection and checks for AVX2-dependent add-ons, automatic startup and more device tuning. This installer keeps the same 2-core, 4096 MiB and 32 GiB baseline, an exact KVM asset with SHA-256, and a stopped VM for review. Alternative releases and AVX2-dependent add-on support remain unverified. [Community HAOS VM](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/vm/haos-vm.sh) |

The separate integration candidate contains the existing framework workflows. These five Bash files are the independently runnable versions. The automated checks use mock Proxmox commands and fixture downloads. No live guest or host changes were tested.
