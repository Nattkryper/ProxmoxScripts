# Developing ProxmoxScripts

Phase 1 targets Proxmox VE 9 and previews unprivileged Debian 12 and 13 LXCs. VM and host utility entries are reserved for future modules. Live integration testing and stable releases are pending.

## Framework

- `install.sh` checks terminal and host prerequisites, then dispatches to the selected category.
- `lib/common.sh` provides dependency checks and logging to stderr. Log fixed messages and validated non-secret context. Keep raw API errors, credentials, and user input out of logs.
- `lib/host.sh` wraps read-only `pvesh get` calls and checks the host version. Discovery uses local node storage status, stored template volumes, active Linux or OVS bridges, and the cluster next-ID API.
- `lib/config.py` parses API results and validates configuration data with Python's standard library. The IPv4 planner supports DHCP and static CIDR addresses with an optional same-subnet gateway. VLAN validation checks the tag range. Confirm VLAN reachability separately.
- `lib/ui.sh` wraps Whiptail and checks menu selections against offered choices. Exit code 1 or 255 from Whiptail follows the cancellation path. Whiptail uses 255 for Escape and some dialog failures.
- `lxc/plan.sh` combines discovery, interaction, validation, final guest ID and capacity checks, and the preview. Discovery is a snapshot and does not reserve resources.
- `bootstrap.sh` stages a fixed list of first-party files from the reviewed revision. Update the list and its mocked tests when a new runtime file is introduced.

For future applications, put application-specific logic in `lxc/`, `vm/`, or `tools/` and add explicit menu dispatch. Keep shared discovery and validation in `lib/`. Keep execution separate from planning. An executor will need exact command previews, explicit confirmation, permission checks, and a second resource and collision check immediately before creating anything. It must handle concurrent claims safely and scope any rollback to resources created by that invocation.

The planner makes no Proxmox changes, so running or cancelling a plan requires no recovery. If discovery fails, check the command availability, node or cluster health, and your access to the local API. If no choices appear, verify active storage, a compatible stored template, and an active bridge using the Proxmox UI.

## Validation

Run from the checkout with Bash, ShellCheck, Python 3, util-linux `script`, and coreutils.

```bash
bash tests/run.sh
```

The runner checks all shell files with Bash syntax and ShellCheck, then runs configuration and workflow tests. The tests use a pseudo-terminal with mocked host commands and Whiptail, and simulate network downloads locally. GitHub Actions runs the same runner. Test real dialogs, API responses, storage, and network configurations on a disposable Proxmox VE 9 host before implementing guest creation.

The first application module planned is AdGuard Home, using an unprivileged LXC and verified official upstream artifacts.

### NIC preview validation

The mocked suite exercises the checkout menu and the commit-pinned launcher in a
pseudo-terminal, with fixture sysfs devices, Whiptail selections and ethtool
responses. It checks interface filtering, cancellation, read errors and the
exact proposed changes. On a disposable Proxmox VE 9 host, verify the actual
Whiptail screens and compare interface discovery and each displayed state with
sysfs and `ethtool -k` on representative NIC drivers, including bridge ports.

Runtime tests use a stateful driver double for apply, dependency changes,
cancellation, privilege rejection, invalid snapshots, partial failure, verified
rollback and failed verification. Before production use, test the pinned
launcher and the actual Whiptail/console flow on a disposable PVE 9 node.
Compare full ethtool reports before apply and after restore, exercise driver
refusal and recovery, verify management connectivity from an independent
console, and check reboot behavior. Repeat for each intended driver/firmware.
