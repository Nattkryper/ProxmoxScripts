# ProxmoxScripts

An independent downstream project for Proxmox Community Scripts. The goal is to preserve the upstream terminal experience while keeping the installation code under the repository owner's control.

**Phase 1 only. There is no installable release.** No installer has been imported, approved, automatically tested or tested on Proxmox.

## Review the proposal

1. [Architecture and installation traces](docs/architecture.md) covers the two upstream roots, AdGuard Home LXC, Docker VM and Home Assistant OS VM.
2. [Privacy, dependencies and licensing](docs/dependencies.md) identifies reporting paths, external code, delayed updates and verification gaps.
3. [Roadmap and acceptance criteria](docs/roadmap.md) defines controlled imports, testing, manual release approval and rollback.

The [upstream manifest](upstream/manifest.json) and [157-file source index](docs/source-index.md) record the investigation baseline. [Project instructions](AGENTS.md) apply to future work.

The proposed distribution keeps the upstream application paths and vendors the shared engine in one verified archive. The first implementation milestone requires owner approval. No production command will be offered until its exact release has passed the relevant tests.

## Upstream credit

Built on the work of tteck and the Community Scripts contributors. See the archived [ProxmoxVE](upstream/licenses/ProxmoxVE.LICENSE) and [core](upstream/licenses/core.LICENSE) MIT notices. This independent project is unaffiliated with the upstream maintainers.
