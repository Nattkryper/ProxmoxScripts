# AGENTS.md — ProxmoxScripts

## Mission
Build an independent, transparent collection of Proxmox VE installation and management scripts, with a convenient one-command interface and a GitHub Pages catalogue. The owner must be able to inspect and control all automation code. Do not copy or execute Community Scripts or other third-party helper scripts.

## Current state
The main branch contains a read-only Whiptail menu (install.sh), a preliminary website (docs/index.html), README.md, .gitignore and docs/development.md. No application installer is production-ready. GitHub Pages publication and live Proxmox testing are not confirmed. Inspect the repository before making changes.

## Technical targets
- Proxmox VE 9 initially; Debian 12 and 13 LXC guests where supported by the application.
- Bash with Whiptail for interactive menus. Provide default and advanced modes, cancellation and a final configuration preview.
- Prefer native installations and unprivileged LXCs; use VMs for workloads requiring them (e.g. Home Assistant OS and Docker VM). Document exceptions, including applications whose native installation is not officially supported.
- Discover available storage, templates, bridges and unused guest IDs; validate all inputs. Support DHCP/static IP, optional VLAN tags, CPU, RAM, disk, hostname and timezone. Never hardcode the owner's private network or credentials.
- Keep application-specific logic separate from shared LXC, validation, networking and logging functions.

## Proposed layout
- install.sh: interactive entry point
- lib/: shared Bash functions
- lxc/: individual LXC installers
- vm/: individual VM installers
- tools/: host utilities
- update/: application-specific update scripts
- docs/: GitHub Pages catalogue and documentation
- tests/: automated tests
- .github/workflows/: CI
Treat this layout as a proposed design; document any justified deviations.

## Security and operational safety
- Use official upstream package repositories, source repositories and release artifacts. Pin versions and verify published signatures/checksums when available; document gaps. Never claim verification that was not performed.
- Do not pipe third-party installers into Bash, disable TLS verification, use eval on user input, or expose credentials in logs or command arguments.
- Support the owner's convenient GitHub raw one-line invocation. Remote entry points must work without a local checkout; fetch shared files from the same immutable revision where possible, never mix unrelated revisions. Provide a safer review/download-first alternative and immutable release commands.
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

## Development order
1. Build shared framework, configuration validation, safe remote bootstrap and automated tests.
2. Implement AdGuard Home as the first native LXC installer using official upstream artifacts.
3. Implement NIC offloading utility with interface selection, preview, persistence options and rollback; do not apply blanket changes.
4. Expand the website into a searchable catalogue with copyable commands, source links, resource requirements and honest test status.
5. Add Mosquitto, Zigbee2MQTT, Vaultwarden, Jellyfin, Calibre-Web-Automated and Nginx Proxy Manager as feasible; evaluate native support before promising it.
6. Add Docker VM and Home Assistant OS VM installers, then application update workflows.
7. Prepare stable versioned releases only after documented validation and owner review.

## First Codex task
Inspect the existing repository and implement phase 1 on a feature branch. Keep the current read-only entry point safe until the new framework is tested. Add tests and CI, document the architecture, and open a pull request for review. Do not attempt a live Proxmox installation or publish a stable release.
