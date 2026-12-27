# Local installer and updater test

This changes how all nine apps, Dockhand and both host tools are delivered. It does not publish a release or alter any previously installed launcher.

## One-time lab setup

Use an isolated, backed-up Proxmox node or a supported guest. Review the candidate first. Download lab/pxs1.pyz from the exact commit. Compare its full SHA-256 against the value obtained independently from the maintainer before running /usr/bin/python3 -I on the file with --setup-test. Do not trust a checksum fetched alongside an untrusted download. This is a local trust decision without a YubiKey signature.

The setup writes a root-only launcher and a content-addressed payload under /usr/local/bin. It can atomically replace the exact test wrapper from 68ebb9a and refuses unrelated files. The prior content-addressed payload stays available. On a node use pxs-test verify, pxs-test list or pxs-test. For HAOS created by the project use pxs-test haos-update VMID on its original node. The launcher reads the stored VM and MAC binding without executing the old wrapper, then checks the running VM identity. On existing LXCs and Docker VMs use update-test --verify, update-test --check or update-test. Dockhand is an optional Docker VM action. See [secure setup](../updates/README.md#dockhand-on-docker-vms-unsigned-v090-test-branch).

These commands leave existing pxs1 and update launchers alone. A new guest created by this candidate uses the local updater as update by default. Confirmed operations make real changes. Restore the lab snapshot to undo changes. Removing only a test wrapper and its matching hidden payload does not undo app changes.

## Trust boundaries

* Every launch checks the local payload against the SHA-256 stored by setup. The installer additionally checks the embedded inventory and individual files before starting the upstream engine. Keep /usr/local/bin protected. Root can replace the wrapper and payload together.
* No project Latest lookup, owner signature, migration catalog or remote helper is required. Framework security fixes, key rotations and compatibility changes require explicit installation of a newly reviewed kit. There is no online withdrawal or automatic framework promotion. Preserve the old signed launchers' version records if reverting.
* Fresh installs select the current stable application for the chosen distribution or VM type. Installers stop on verification or compatibility errors. No automatic fallback to an old app build. Templates, base cloud images, build tools and supporting runtimes retain their reviewed pins. A newer application may require an explicit framework refresh.
* Debian Vaultwarden updates require the signed Git tag and matching signed Web Vault. AdGuard verifies publisher signatures. Mandatory signature failures stop the operation. Docker Engine, Jellyfin and Mosquitto use APT repository checks. Alpine Vaultwarden and Zigbee2MQTT use the configured APK trust store. HAOS delegates to its native CLI. These native routes rely on their own trust mechanisms.
* Nginx Proxy Manager, Debian Zigbee2MQTT, Calibre-Web-Automated and Dockhand use stable official release metadata and a commit or image digest with a single default-cancel warning covering the source and action. These identifiers cannot rule out compromise of an official account. Backup, Git installation, Docker socket access and other independent permissions remain separate decisions.
* Application checks, OS repositories, source builds, package hooks, registries and native services may use the network. Review configured repositories, credentials and extensions. No application traffic audit is implied.

## Fresh install selection

| Application | Selection and checks |
|---|---|
| AdGuard Home | The LXC requests the official stable release for its CPU. Require the GitHub asset digest, embedded-key signature on the extracted binary and a matching version before moving it into place. Minimum 1.0.3 with known amd64 and arm64 digests. |
| Vaultwarden on Debian | The guest verifies the latest stable Git tag and uses the Web Vault version specified in that signed source. Verify the Web Vault signature before extraction. Minimum server 1.38.0 and Web Vault 2026.11.5. Keep the existing non-root build and locked Rust toolchain. |
| Nginx Proxy Manager and Debian Zigbee2MQTT | Confirm the stable tag and exact commit on the node. At the original reviewed versions keep the matching locked archive. For newer versions verify the fetched tag against the approved commit, require the lockfiles and retain the existing frozen builds and privacy checks. |
| Calibre-Web-Automated | Confirm the official stable version and Docker Hub digest. Pull by digest and record the installed version and digest for future upgrade and rollback checks. |
| Home Assistant OS | Read hassos.ova from the [official stable channel](https://version.home-assistant.io/stable.json). Require a matching stable GitHub release and exact OVA QCOW2 asset with SHA-256. The original 18.4 checksum is still enforced for that version. Home Assistant manages Core and add-ons separately. |
| Docker Engine, Jellyfin, Mosquitto | Fresh signed APT indexes and the configured vendor repository select the application packages. |
| Alpine Vaultwarden and Zigbee2MQTT | Install the current packages for the supported Alpine branch. A repository may lag GitHub. The Zigbee2MQTT node prompt runs before distribution selection, so it also needs the Debian release metadata even if Alpine is subsequently selected. |
| Optional Dockhand | Already resolves the stable GitHub release and matching image digest before installation. |

For unsigned selections the node displays the version, official source and commit or digest before approval. The selected data becomes policy/fresh.tsv in a private per-install inventory. For a newer HAOS image the launcher adds its exact URL and digest to the temporary artifact lock. It preserves all code hashes, computes the installation ID from the resulting checksums and uses the existing verified staging process. No remote template or installer is accepted. The immutable local kit stays unchanged. Release discovery over HTTPS can be stale. Unsigned source data cannot authenticate the software author.

## Vaultwarden build dependencies

The signed 1.38.0 source introduces two Git repositories in Cargo.lock. Both install and update paths accept only the named packages and exact revisions in updates/guest.py. The reviewed trees contained no submodules. Microsoft mimalloc and mimalloc-sys use 1c842769cd1ef35f044f659804806505b58f0b48 and include native build scripts. Ramosbugs openidconnect uses 9edc936b331641cf3e4841bd192c9268ad70e004. Cargo fetches these dependencies as the build account. Other registry dependencies require lockfile checksums. An unreviewed Git revision stops the build. The signed application lockfile binds dependency versions but cannot guarantee safe build scripts or dependency code.

## Evidence

Offline checks cover distribution routing, assembly and tampering, changed tags, unexpected assets, package signatures, cancellation and dependency validation. Read-only checks against the official services selected Vaultwarden 1.38.0, Web Vault 2026.11.5, AdGuard Home 1.0.3, Nginx Proxy Manager 2.17.1, Zigbee2MQTT 2.14.4, Calibre-Web-Automated 4.0.8 and HAOS OVA 18.4. These observations do not guarantee future availability. The signed Vaultwarden tag and paired web archive verified. No guest installation, build, service startup, hardware test or rollback was performed.

Rebuild with python tools/build_local.py. The archive contains pxs1 as its Python entry point, the existing inventory reader, the candidate ID and the reviewed bundle. Run python tests/fresh.py and python tests/local_mode.py alongside the regular checks. The old signed-launcher regression tests use the hash-checked v0.8.1 sources and need that Git commit locally. Real installation, upgrades, live recovery and traffic checks are pending.
