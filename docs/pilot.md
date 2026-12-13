# Experimental pilot review

13 December 2026 · Source and offline test evidence only

**Historical pre-release record.** The owner later reported successful Vaultwarden and Nginx Proxy Manager installs and signed [v0.1.0](../release/v0.1.0/manifest.json) for fresh installs only. The stricter test matrix below remains incomplete.

**At candidate creation.** The owner reported a successful AdGuard Home install from the earlier 6e471d7 pilot. The owner subsequently reported success for AdGuard, Docker and HAOS on the previous shared build 356fcdf. Variants and failure tests were unspecified. The five-app build has offline evidence only. See the [lab checklist](lab.md). No release has been published. The repository includes an unmodified historical import that still contains upstream network behavior. Never run that commit on a host.

## What is included

The [manifest](../upstream/manifest.json) identifies [ProxmoxVE 4f806a0](https://github.com/community-scripts/ProxmoxVE/tree/4f806a036f307eab0ce112eb6403895f5dd44d78) and [core 12d3081](https://github.com/community-scripts/core/tree/12d3081e45f10ab2cf0d257d16c3e1c6ec0d3854). Local history separates original documentation, the pristine import `623063f9b510cac1a5a5492df652af78379733a8` and downstream changes. [The inventory](../upstream/files.json) records all 31 originally selected blobs, including two modules removed from the pilot. Compare with `git diff 623063f -- ct install vm vendor lib pilot.sh policy tools`. Use the [maintenance procedure](roadmap.md) for a new pair.

| Path | Imported | Review | Automated evidence | Real PVE | Release |
| --- | --- | --- | --- | --- | --- |
| AdGuard Home LXC, Debian 13 and Alpine 3.24 | Yes | Partial | Static analysis, shared LXC mocks, guest transfer command checks, artifact mapping | None | Blocked |
| Docker VM, Debian 12/13 and Ubuntu 22.04/24.04/26.04 | Yes | Partial | Static analysis, shared VM mocks, image mapping for both architectures | None | Blocked |
| Home Assistant OS VM, x86-64 stable 18.4 | Yes | Partial | Static analysis, shared VM mocks and compressed image mapping | None | Blocked |
| Vaultwarden LXC, Debian 13 and Alpine 3.24 | Yes | Partial | Registry, OS selection, asset mapping, static guards | None | Blocked |
| Nginx Proxy Manager LXC, Debian 13 | Yes | Partial | Registry, OS selection, asset mapping, static guards | None | Blocked |

[Six original files](../upstream/expansion.json) from the same upstream revisions were added in cffdcc98e3de3af4939c629c82f6672333e945d4. Compare with `git diff cffdcc9 -- ct install vendor/core`. Both pristine imports contain remote execution paths. Only use the patched candidate.


The matrix records engineering work. None of the rows has independent security sign-off or end-to-end installation evidence. Other installers and upstream workflows are excluded. No full-catalogue import has occurred.

## Changes from the pinned sources

* [Local loader](../lib/local.func) and [launcher](../pilot.sh) use one root and the SHA-256 of the file inventory as the candidate ID. The launcher checks paths, links and hashes before dispatch and restricts the entry points and environment. The host and guest must have private, trusted directories. An attacker who replaces the launcher before verification can bypass these checks. There is no trusted signing key or concurrent activation protocol yet.
* The two engines still use [build.func](../vendor/core/core/build.func), [build-ui.func](../vendor/core/ui/build-ui.func), [backend.func](../vendor/core/pve/backend.func) and [vm-core.func](../vendor/core/pve/vm-core.func). Menus, sizing, storage, networking, privilege, device selection, Proxmox checks and local headers remain in upstream code. Interactive behavior has yet to be compared in a terminal. This pilot targets PVE. Incus, branch overrides, arbitrary hooks, remote add-ons and external profile loaders are outside its scope. The clean launch environment also limits unattended overrides.
* [api.func](../vendor/core/api/api.func) loads local error capture and exit explanations. The upstream telemetry and reporting-only system inventory modules are absent. Removed reporting calls, consent paths, live installer-status lookups, external badges and general public connectivity probes. Local status checks use the [application registry](../policy/applications.tsv). The framework leaves existing host monitoring services alone. This needs a reviewed offline advisory and revocation process. The [error filter](../vendor/core/api/errorlog.func) and [error handler](../vendor/core/core/error_handler.func) retain local diagnostics. Raw logs can still contain secrets. Restrict access and inspect before sharing.
* In [the PVE backend](../vendor/core/pve/backend.func), `_pve_fetch_install_script` checks the guest entry and module before creation. `_pxs_stage_guest` transfers the manifest and its files via tar and pct. `_pxs_verify_guest` checks the candidate ID and file hashes before installation and retry. The guest loads the staged module directly. [write_update_entrypoint](../vendor/core/core/core.func) points guest `/usr/bin/update` at the same verified tree under `/opt/proxmoxscripts/<id>`. An old guest cannot silently adopt a new framework. Explicit signed migration remains to be implemented.
* [The bundle builder](../tools/bundle.py) excludes unused core `lib/tools.func` and `lib/system.func`. Only the reviewed GitHub wrapper from upstream forge is used with a restricted local deployment implementation. See [adding applications](framework.md). Both original MIT notices, attribution and provenance are included. No images, binaries, package keys, CI or build credentials are shipped.

## Remaining trust and traffic

[Artifact locks](../policy/artifacts.lock) contain the URLs and expected SHA-256 or SHA-512 values. These are candidate pins based on supplier metadata retrieved over HTTPS. Independent signature checks and byte verification of the complete set of remote assets remain open. HTTPS redirects can still change destination hosts. Suppliers see request addresses, paths and timing. The [original investigation](dependencies.md) includes application-specific privacy references.

| Caller and privilege | Purpose and verification | Remaining exposure and work |
| --- | --- | --- |
| Host root, `_pveam_download`, `_template_fetch_https`, `_pct_create` | Native Proxmox template manager. Require the local Proxmox catalog SHA-512 before creation, including cached templates. No linuxcontainers.org fallback. | Depends on host repository and catalog trust, freshness, record format and storage paths. Prove catalog authentication and real template availability. Unlisted or older local images may fail. ARM LXC support is unconfirmed. |
| Host and guest root, preflight and package managers | Template DNS/availability, gateway and configured network checks, operator-selected proxy or cache, host APT for tools such as libguestfs, guest APT or APK for packages. Alpine uses its distribution CDN. Removed automatic APT/APK mirror surveys. | Verify trust stores, proxy and CA propagation, native signatures, HTTP mirrors, package hooks, updates, host package changes and failure recovery. Interactive host maintenance prompts warrant testing. Package versions and transitive closures are not frozen. |
| Guest root, [pxs_install_prebuild](../vendor/core/lib/forge.func) | [AdGuard Home v1.0.2](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.2) Linux amd64 and arm64 tarballs. Require the pinned digest before extraction. Alpine uses the same pin and refuses downgrades. Debian directs the operator to the native UI. | Both vendor tarballs were hashed in memory and their member names and modes checked on 13 December 2026. Vendor signatures remain unverified. Test upgrade, rollback, query retention, filter downloads, upstream DNS and optional protection services. Native updates have their own trust path. |
| Host root, [Docker VM](../vm/docker-vm.sh) | Debian [bookworm](https://cloud.debian.org/images/cloud/bookworm/20261209-2687/SHA512SUMS) and [trixie](https://cloud.debian.org/images/cloud/trixie/20261209-2687/SHA512SUMS) generic and nocloud images. Ubuntu [jammy](https://cloud-images.ubuntu.com/jammy/20261109/SHA256SUMS), [noble](https://cloud-images.ubuntu.com/noble/20261017/SHA256SUMS) and [resolute](https://cloud-images.ubuntu.com/resolute/20261129/SHA256SUMS) cloud images. Both amd64 and arm64. | Verify distribution signing keys, signed checksum lists, retention of dated assets, boot and cloud-init. The upstream paths enable root console autologin without cloud-init or request root/password SSH with cloud-init. Review these access choices before lab use. |
| Guest root, [Docker setup](../install/docker-guest.sh) | The same file runs via virt-customize or a first-boot systemd service. [Debian](https://download.docker.com/linux/debian/gpg) and [Ubuntu](https://download.docker.com/linux/ubuntu/gpg) Docker key files are pinned to SHA-256 `1500c1f56fa9e26b9b8f42452a553675796ade0807cdce11975eb98170b3a570`. APT scopes the key to the Docker repository and installs Engine, CLI, containerd, Buildx and Compose. | Confirm the key independently. Packages track signed stable repository contents. Exercise failed customization, first-boot retry and service readiness. No CLI telemetry exporter is configured here. Review daemon, plugins, registries and workloads separately. |
| Host root, [HAOS VM](../vm/haos-vm.sh) | [HAOS 18.4](https://github.com/home-assistant/operating-system/releases/tag/18.4) OVA qcow2.xz. Require a pinned digest and XZ check. No live version lookup, beta, development branch or alternate download. | Review boot, onboarding, Supervisor pulls, updates, registry and integration traffic. Leave optional analytics off. |
| Guest root, [Vaultwarden](../install/vaultwarden-install.sh) | Debian downloads Vaultwarden 1.37.5, web vault 2026.10.1 and Rust 1.99.1 from the source project and Rust distribution. [pxs_unpack](../vendor/core/lib/forge.func) requires an app-specific SHA-256 before extraction. Cargo runs as vw-build with Cargo.lock and crates.io checksums. Alpine uses signed distribution packages including OpenRC and Web Vault. | Build scripts and macros execute. Verify provenance independently and inspect dependency closure. Local HTTPS uses a localhost placeholder. Signups, push and icon downloads default off. Saved admin settings can override them. Check admin diagnostics and version requests separately. |
| Guest root, [Nginx Proxy Manager](../install/nginxproxymanager-install.sh) | SHA-256 pins cover 2.17.1 source, OpenResty 1.31.9.1, Node 22.24.0 and Yarn 1.22.22. OpenResty compiles as root. npm-build uses frozen Yarn locks and registry integrity metadata with install scripts disabled. Frontend builds and SQLite modules execute code explicitly. Certbot and Cloudflare plugin come from Debian. | Node backend runs as guest root on loopback. Admin interface uses HTTP. No periodic IP range fetch. Local avatar replaces Gravatar. The application can still check GitHub versions. Certificate requests contact CAs and DNS providers. DNS plugin actions may execute pip as root per backend/lib/certbot.js. Keep them disabled in the lab pending review. |

The [lock](../policy/artifacts.lock) includes direct archive digests from downloaded content or vendor checksum metadata. These provide change detection. Independent signature verification and runtime egress review remain open. The [Vaultwarden updater](../ct/vaultwarden.sh) stores an Argon2id token hash for invitations. Both new Debian updaters refresh OS packages and restart services. They leave compiled apps and tools pinned pending a reviewed migration. Alpine tracks its package repositories. Test backups, migrations and rollback before relying on either updater.


No installed third-party application is certified telemetry-free. The framework changes do not control future native application updates. New shared code, keys or assets invalidate the relevant evidence.

## Reproduce the offline checks

Use a disposable, unprivileged non-PVE environment, a full Git clone, Python 3.12+, Bash 5, standard GNU utilities and ShellCheck 0.12.0. Do not run privileged entry points. From the project root run

```sh
python3 tests/check.py
python3 tests/lint.py
python3 tools/bundle.py
```

[check.py](../tests/check.py) verifies original blobs and notices, expands the 30 artifact URL mappings, checks forbidden constructs with positive controls, compares [the network and execution inventory](../policy/execution.tsv), builds twice, checks the extracted inventory, runs Bash syntax checks and starts [mock.sh](../tests/mock.sh) on the disposable copy. Inspect `python3 tests/check.py --report` against the tracked inventory for changes. The inventory includes display text, comments within commands and dormant shared functions. It flags changes for review. It cannot prove reachability or detect all obfuscation.

The mock suite checks launcher verification, loaders, local log filtering, selected validation rules, ID collisions, guest transfer arguments, template catalog parsing, menu choices and cancellation, storage, VM cleanup scope, network failure, missing verification tools, corrupted cache and modified files. It interposes curl, wget and git on exercised paths. It does not run an installer, apply guest commands, exercise real dialogs or capture all sockets. [lint.py](../tests/lint.py) fails on errors or additional warnings measured by path, diagnostic number, message and count against the matching pristine files.

The local Windows run used Git's Bash and the bundled Python runtime. Python supplied missing SHA-256 and file size operations. The mock checks the chmod request when the command is unavailable. Linux permissions, real tar transfer and guest isolation still need Linux validation.

### Recorded local result

* Both builds produced candidate ID `350520381be192f5099cd5df602fe185fa4198ed0d6858836fcd34654856c2bb` and archive SHA-256 `4e7ddf894b2947941a63e36eab090e616b2128978a953d0602faa6e18b984bf8`. The ID hashes SHA256SUMS. The separate archive checksum covers the complete tar file. Both values identify an unsigned local build. Neither authenticates the source.
* All 33 Bash syntax checks passed, including the mock harness. Offline provenance, static policy, URL mapping, reproducibility, verification and mock checks passed.
* ShellCheck 0.12.0 reported zero errors and 175 warnings. All matched existing diagnostics by the comparison above. The warnings still need review before release.

## Next gates

Reproduce on Linux with a restricted network and syscall observation. Complete trust and login review, test real terminal flows, review a signing and verification procedure and collect the owner's isolated PVE results. Follow the [full matrix](roadmap.md) including failure, retry, update, reboot and rollback. Expand beyond the pilots only after the initial paths work. A signed candidate, successful real tests and explicit release approval must precede production commands.
