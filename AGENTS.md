# ProxmoxScripts project instructions

## Scope and approvals

Maintain an independent, privacy-focused downstream of Community Scripts. Modify as little as possible. Control as much as possible. Preserve the real upstream engine and operator experience.

* The owner approved the documentation and experimental three-application pilot for GitHub. Keep changes within the requested scope. Obtain explicit authorization before publishing releases, enabling automation or modifying a server. Approval of this pilot does not extend to future pushes.
* Read [the pilot report](docs/pilot.md) for current scope, offline tests and open issues. Treat the Phase 1 source traces as historical evidence.
* Keep all production releases subject to explicit owner approval of the exact candidate and test evidence. Never auto-merge upstream or execute imported CI. Real tests require an authorized, isolated, disposable Proxmox environment.
* Read [architecture](docs/architecture.md), [dependency review](docs/dependencies.md), [roadmap](docs/roadmap.md) and [manifest](upstream/manifest.json) before changes. Distinguish observed pins from imported code and releasable artifacts.

## Change discipline

* Keep original `ct/`, `install/`, `vm/`, `tools/` and `turnkey/` paths wherever practical. Vendor the paired engine once under `vendor/core/`. Prefer shared upstream functions and small, reviewable patches. Avoid redesigns, wholesale formatting, unrelated fixes and copied frameworks.
* Preserve menu appearance and navigation, defaults, advanced and saved settings, validation, storage, networking, privilege options, hardware support, checks, error handling, local logs and troubleshooting. Record any necessary change and test its impact.
* Record both exact upstream commits, trees, selected paths, exclusions and file integrity evidence. Preserve original headers, attribution and license files in source and release payloads. Resolve exceptions before redistributing. Keep pristine import history separate from downstream patches.
* Review upstream updates on an isolated candidate branch. Compare both upstream ranges and the downstream changes. Re-evaluate every changed dependency and affected test. Never use blind URL replacement or assume a clean merge preserves safety.

## Privacy and execution boundaries

* Remove reporting code at implementation level across host, guest, VM, tools, updates, retries, signals and generated files. No analytics, reporting-only hardware collection, remote diagnostics, installation counts, status callbacks, third-party beacons or unnecessary probes. No setting may reactivate them. Preserve useful local diagnostics with secret redaction.
* Review application telemetry separately. Document supported opt-outs, observed traffic and limitations. Do not promise third-party privacy without evidence.
* Use one authenticated immutable release per installation across all phases. Require owned or explicitly reviewed installer logic. Reject missing, modified or mixed files. Do not fall back to upstream, a mutable branch, arbitrary overrides or an unverified cache.
* Trace every network and execution path including process substitutions, dynamic sources, Git, API clients, package hooks, build tools, images, guest provisioning, first boot, helpers and future update commands. Document purpose, signer or digest, privilege, transitive behavior, failure mode and residual risk. Prefer signed official packages and verified immutable artifacts. Treat remote inputs as data until verified.

## Evidence required

* Run the eight test levels in the roadmap for implementation changes. Include success, cancellation, invalid inputs, missing dependencies, network and storage failures, retries, cleanup and rollback. Keep upstream code out of privileged environments until reviewed.
* Track imported, reviewed, automated, isolated-PVE-tested and release-approved status separately per version and variant. Invalidate affected evidence on change. Never equate mocks with real installation or list untested software as stable.
* Prioritize AdGuard Home LXC, Docker VM and Home Assistant OS VM. Expand only after establishing those paths. State what was actually tested, what remains uncertain and what requires owner review.
