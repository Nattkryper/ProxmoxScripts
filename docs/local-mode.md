# Local installer and updater test

This changes how all nine apps, Dockhand and both host tools are delivered. It does not publish a release or alter any previously installed launcher.

## One-time lab setup

Use an isolated, backed-up Proxmox node or a supported guest. Review the candidate first. Download lab/pxs1.pyz from the exact commit. Compare its full SHA-256 against the value obtained independently from the maintainer before running /usr/bin/python3 -I on the file with --setup-test. Do not trust a checksum fetched alongside an untrusted download. This is a local trust decision without a YubiKey signature.

The setup writes a root-only launcher and a content-addressed payload under /usr/local/bin. It refuses conflicting files. On a node use pxs-test verify, pxs-test list or pxs-test. For HAOS created by the project use pxs-test haos-update VMID on its original node. The launcher reads the stored VM and MAC binding without executing the old wrapper, then checks the running VM identity. On existing LXCs and Docker VMs use update-test --verify, update-test --check or update-test. Dockhand is an optional Docker VM action. See [secure setup](../updates/README.md#dockhand-on-docker-vms-unsigned-v090-test-branch).

These commands leave existing pxs1 and update launchers alone. A new guest created by this candidate uses the local updater as update by default. Confirmed operations make real changes. Restore the lab snapshot to undo changes. Removing only a test wrapper and its matching hidden payload does not undo app changes.

## Trust boundaries

* Every launch checks the local payload against the SHA-256 stored by setup. The installer additionally checks the embedded inventory and individual files before starting the upstream engine. Keep /usr/local/bin protected. Root can replace the wrapper and payload together.
* No project Latest lookup, owner signature, migration catalog or remote helper is required. Framework security fixes, key rotations and compatibility changes require explicit installation of a newly reviewed kit. There is no online withdrawal or automatic framework promotion. Preserve the old signed launchers' version records if reverting.
* Fresh installs retain the exact image and source versions in policy/artifacts.lock, plus configured package repositories. The confirmation warns about files with checksum-only coverage. A checksum binds bytes to a reviewed choice. It cannot establish publisher identity. Run the app update check after installing. New upstream versions do not automatically change install recipes.
* Debian Vaultwarden updates require the signed Git tag and matching signed Web Vault. AdGuard verifies publisher signatures. Mandatory signature failures stop the operation. Docker Engine, Jellyfin and Mosquitto use APT repository checks. Alpine Vaultwarden and Zigbee2MQTT use the configured APK trust store. HAOS delegates to its native CLI. These native routes rely on their own trust mechanisms.
* Nginx Proxy Manager, Debian Zigbee2MQTT, Calibre-Web-Automated and Dockhand use stable official release metadata and a commit or image digest with a single default-cancel warning covering the source and action. These identifiers cannot rule out compromise of an official account. Backup, Git installation, Docker socket access and other independent permissions remain separate decisions.
* Application checks, OS repositories, source builds, package hooks, registries and native services may use the network. Review configured repositories, credentials and extensions. No application traffic audit is implied.

## Evidence

The reviewed v1.0.2 AdGuard amd64 and arm64 archives matched the locked SHA-256 values. Both contained binaries with valid signatures under 28645AC9776EC4C00BCE2AFC0FE641E7235E2EC6. The locked Vaultwarden 1.37.5 archive matched all 574 regular file paths, executable bits and contents of the Git archive for 6ed6921cc2b0e03b4d74189574d2a5e71c512e97, after disabling Git line-ending conversion. The tag signature verified under B9B7A108373276BF3C0406F9FC8A7D14C3CD543A. The locked Web Vault 2026.10.1 archive verified under 13BB3A34C9E380258CE43D595CB150B31F6426BC. These are review-time observations. Fresh installations enforce the archive hashes.

Rebuild with python tools/build_local.py. The archive contains pxs1 as its Python entry point, the existing inventory reader, the candidate ID and the reviewed bundle. Run python tests/local_mode.py alongside the regular checks. The old signed-launcher regression tests use the hash-checked v0.8.1 sources and need that Git commit locally. Real installation, upgrades, live recovery and traffic checks are pending.
