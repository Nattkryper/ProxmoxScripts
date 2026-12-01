# Developing ProxmoxScripts

The framework targets Proxmox VE 9 and plans unprivileged Debian 12 and 13 LXCs. VM and host utility entries are reserved for future modules. Live integration testing and stable releases are pending.

## Framework

- `install.sh` checks terminal and host prerequisites, then dispatches to the selected category.
- `lib/common.sh` provides dependency checks and logging to stderr. Log fixed messages and validated non-secret context. Keep raw API errors, credentials, and user input out of logs.
- `lib/host.sh` wraps read-only `pvesh get` calls and checks the host version. Discovery uses local node storage status, stored template volumes, active Linux or OVS bridges, and the cluster next-ID API.
- `lib/config.py` parses API results and validates configuration data with Python's standard library. The IPv4 planner supports DHCP and static CIDR addresses with an optional same-subnet gateway. VLAN validation checks the tag range. Confirm VLAN reachability separately.
- `lib/ui.sh` wraps Whiptail and checks menu selections against offered choices. Exit code 1 or 255 from Whiptail follows the cancellation path. Whiptail uses 255 for Escape and some dialog failures.
- `lxc/plan.sh` combines discovery, interaction, validation, final guest ID and capacity checks, and the preview. Discovery is a snapshot and does not reserve resources.
- `bootstrap.sh` stages a fixed list of first-party files from the reviewed revision. Update the list and its mocked tests when a new runtime file is introduced.

For future applications, put application-specific logic in `lxc/`, `vm/`, or `tools/` and add explicit menu dispatch. Keep shared discovery and validation in `lib/`. Keep execution separate from planning. An executor will need exact command previews, explicit confirmation, permission checks, and a second resource and collision check immediately before creating anything. It must handle concurrent claims safely and scope any rollback to resources created by that invocation.

Dry runs and cancelled plans make no Proxmox changes. The AdGuard Home module applies only after a command preview and separate confirmation. If discovery fails, check the command availability, node or cluster health, and your access to the local API. If no choices appear, verify active storage, a compatible stored template, and an active bridge using the Proxmox UI.

## Validation

Run from the checkout with Bash, ShellCheck, Python 3, util-linux `script`, and coreutils.

```bash
bash tests/run.sh
```

The runner checks all shell files with Bash syntax and ShellCheck, then runs configuration and workflow tests. The tests use a pseudo-terminal with mocked host commands and Whiptail, and simulate network downloads locally. GitHub Actions runs the same runner. Test real dialogs, API responses, storage, network configuration, and guest creation on a disposable Proxmox VE 9 host before relying on the installer.

## AdGuard Home

`lxc/adguard-home.sh` assembles the previewed commands, stages a checksum-verified release, and repeats the capacity, bridge, and ID checks before calling Proxmox. Creation relies on Proxmox locking and uses no force flag. Proxmox checks the chosen template during creation. The apply flow uses `lxc/adguard-home.service` to run with a dedicated guest account and only the low-port binding capability. The module leaves a partially configured container for inspection on failure.

For the disposable-host test, use an official Debian template and exercise both DHCP and static IPv4. Confirm the guest is unprivileged, the wizard is reachable from the management network, DNS works after setup, and the service survives a restart. Check that declining the confirmation leaves no guest and that a failed install preserves enough information for recovery.
