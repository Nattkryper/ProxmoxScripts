# AGENTS.md — ProxmoxScripts

## Mission
Build an independent, transparent collection of Proxmox VE installation and management scripts, with a convenient one-command interface and a GitHub Pages catalogue. The owner must be able to inspect and control all automation code. Do not copy or execute Community Scripts or other third-party helper scripts.

## Current state
The public beta contains individually runnable Bash scripts and a static catalogue. No application installer is production-ready. GitHub Pages deployment and live Proxmox testing are not confirmed. Inspect the repository before making changes.

## Technical targets
- Proxmox VE 9 initially; Debian 12 and 13 LXC guests where supported by the application.
- Bash with Whiptail for interactive menus. Provide default and advanced modes, cancellation and a final configuration preview.
- Prefer native installations and unprivileged LXCs; use VMs for workloads requiring them (e.g. Home Assistant OS and Docker VM). Document exceptions, including applications whose native installation is not officially supported.
- Discover available storage, templates, bridges and unused guest IDs; validate all inputs. Support DHCP/static IP, optional VLAN tags, CPU, RAM, disk, hostname and timezone. Never hardcode the owner's private network or credentials.
- Keep functions readable within each installer; a published installer must not require another project script.

## Proposed layout
- standalone/: individually runnable core installers and tools
- lxc/ and vm/: individually runnable application installers
- update/: optional maintenance tools, not installer dependencies
- docs/: GitHub Pages catalogue and documentation
- tests/: automated tests
- .github/workflows/: CI
Treat this layout as a proposed design; document any justified deviations.

## Security and operational safety
- Use official upstream package repositories, source repositories and release artifacts. Pin versions and verify published signatures/checksums when available; document gaps. Never claim verification that was not performed.
- Do not pipe third-party installers into Bash, disable TLS verification, use eval on user input, or expose credentials in logs or command arguments.
- Support the owner's convenient GitHub raw one-line invocation. Remote entry points must work without a local checkout; target the reviewed release, never a moving development branch. Provide a safer review/download-first alternative and immutable release commands.
- Use least privilege; no privileged LXC, nesting, keyctl, device passthrough or host mounts unless required, documented and explicitly selected.
- Check host version, permissions, required commands, free storage, ID collisions and network settings before mutation. Never silently overwrite or delete existing guests, storage, network configuration or data.
- Show exact planned changes and require confirmation before mutation. Dry-run and cancellation must not modify the host. Do not install missing host dependencies silently.
- On failure, report actionable diagnostics. Cleanup must be scoped to resources created by this invocation, and destructive cleanup requires explicit confirmation. Never destroy pre-existing resources.
- Updates must preserve user configuration and data; document backup and rollback steps.
- No hidden telemetry, private configuration, secrets or personal identifiers in committed code. Do not weaken host security for convenience.

## Bash quality
- Use clear, small functions, quoted expansions, arrays for command arguments and explicit error handling. Use set -euo pipefail where appropriate and account for its edge cases.
- Validate values before passing them to pct, qm, pvesm, pveam or other host commands.
- Use secure temporary files and cleanup traps. Handle Whiptail cancellation, missing TTY and failed downloads explicitly.
- Avoid duplicated logic, unexplained magic values and unnecessary dependencies.
- Keep logs useful and redact secrets.

## Testing and release workflow
- Inspect existing code and plan changes before editing. Use a feature branch and pull request for substantive changes; do not merge or publish a release without owner approval.
- Run bash -n and ShellCheck on all shell scripts; add automated tests for validation, cancellation, dry-run, failures and mocked Proxmox commands. Add CI when feasible.
- Never execute host-mutating commands against the owner's live Proxmox server from development tasks. Use mocks and a disposable Proxmox environment for integration testing.
- Clearly distinguish syntax checks, mocked tests and real Proxmox installation tests. Mark untested installers experimental; do not claim production readiness.
- Update README, catalogue and usage documentation when behavior changes. Provide exact commands, prerequisites, resource defaults, upstream sources, limitations and recovery instructions.
- Report changed files, tests and results, blockers, security tradeoffs and assumptions at the end of each task.

## Next steps
Keep the catalogue and usage guides aligned with the standalone files. Record disposable-host test results by release and script. Prepare a stable release only after documented validation and owner review.
