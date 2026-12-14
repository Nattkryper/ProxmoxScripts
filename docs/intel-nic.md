# Intel e1000e NIC Offloading Fix · experimental

This is a Proxmox **host** workaround. Leave working NICs alone. Changing offloads can interrupt management, cluster, storage and guest traffic and increase CPU use. A saved flag state cannot guarantee recovery from a device hang. Test only on an isolated spare node with independent console access and a known recovery plan. No hardware test or production approval has been recorded.

## Graphical test branch

Upgrade the node launcher using the [graphical setup](../README.md#graphical-pxs1-and-update--test-branch). Open `pxs1` and scroll to **10 · Intel e1000e NIC Offloading Fix**. The lab shortcut is available alongside signed v0.2.0 only. Later releases use their own signed inventories. The text menu and `pxs1 list` show release entries only.

Selection fetches only the Python tool and detached signature from this repository at `37c55b1aee80056038923d6cedd66276466069d3`. The launcher checks SHA-256 `6ac62d2935479cd66b0e35c3d08bd2e41c905bc1158317e376bf2622ba63ba0f` and the pinned owner key under SSH namespace `proxmoxscripts-nic-lab` before executing the preview. Failure stops execution. No upstream fallback. This signature covers the lab backend only. Setup and the launcher use checksum pins.

Read the preview, then choose Back to leave the checklist without changes. Trial and restore require at least 78 columns. All interfaces start unchecked. Each selected interface is checked against its original driver, PCI address and MAC before confirmation. Offline tests cover menu routing, cancellation, invalid selections and digest and signature rejection. Live graphical and rollback tests remain pending.

## Preview

On the Proxmox node run the verified tools/pve/nic-offloading.py with /usr/bin/python3 -I and --check. The default is also check-only. It reads local PCI identity, interface address, speed, saved-state presence and ethtool -k. No service creation, package installation, driver reload, network restart or packet probes. The MAC stays local. Redact it before sharing output. A GitHub download of the test file separately discloses normal request metadata to GitHub.

The interactive tool requires Python 3, ethtool, whiptail, systemd and standard Debian utilities already installed. No dependency is installed on demand. The registry entry nic-offloading-fix is a host action. The signed production pxs1 launcher remains unchanged until a separately approved release.

## Trial and recovery

1. In the verified lab bundle choose nic-offloading-fix. The upstream whiptail checklist starts with every device unchecked. Select one test interface with Space. Multiple selections run as independent trials. Alternatively pass --interface followed by the exact name to the verified Python file.
2. Confirm the driver, PCI address and MAC. Review the offered features. Only supported, enabled and adjustable groups are requested. The upstream groups are GSO, GRO, TSO, TX and RX checksums, RX and TX VLAN acceleration and scatter-gather. The driver may also change dependent features.
3. On confirmation the backend saves the previous ethtool settings under /var/lib/pxs-nic-offload/INTERFACE, arms a 120-second transient systemd rollback timer, then applies and checks the change. A failed timer prevents the trial. The prompt defaults to No. ESC, No or 75 seconds without confirmation attempts restoration. The separate timer is a fallback for a lost session. A crash or power loss can require manual recovery.
4. Check host and guest connectivity independently before accepting persistence. The tool tests feature flags, never external connectivity. Only explicit acceptance enables pxs-nic-offload-INTERFACE.service. Its boot checks require the same PCI driver path and MAC. No network interface configuration files are edited. Interface, driver, MAC or hardware changes require manual review.
5. To undo, select the same interface again and confirm Restore. The tool disables and removes only its own matching unit and verifies saved feature values. It refuses an unrelated or edited unit. Inspect the protected state.json, local systemd journal and ethtool -k if recovery fails. Check competing local network hooks and old Community Scripts units before retrying. Never delete the saved state while a trial is active.

## Provenance and tests

Adapted from [rcastley's MIT-licensed script](https://github.com/community-scripts/ProxmoxVE/blob/4f806a036f307eab0ce112eb6403895f5dd44d78/tools/pve/nic-offloading-fix.sh) under the [upstream MIT notice](../LICENSE). The exact tree, Git blob and original SHA-256 are in [the manifest](../upstream/manifest.json). The original header and whiptail flow are retained. The remote API loader and reporting initialization at lines 36–38, package installations and unconditional service creation are removed. The owned backend adds a guarded trial and restoration. No request to Community Scripts is needed at runtime.

Offline checks include tests/nic_offload.py, tests/check.py, tests/mock.sh and tests/lint.py. On a disposable node verify no external traffic, unsupported/fixed flags, cancellation, loss of console, independent timer recovery, competing units, persistence across reboot, restoration, bridge and VLAN traffic and CPU load. Repeat on each supported driver before approval.
