# PVE LXC & VM IP Tags

Run this optional tool as root on the Proxmox node. Back up guest configurations, datacenter.cfg and local tag records before making changes.

## Preview

Choose entry 11 in the signed v0.6.0 menu or run

```bash
pxs1 add-iptag
```

Choose option 1 for a read-only preview. Older launchers may display the entry as `add-iptag`. The existing yellow-tag timer needs no reinstall. A plus marks an addition and a minus marks a removal. The launcher checks the signed release through GitHub. The worker has no external lookup, telemetry or remote script dependency.

## Yellow IP tags

Choose option 3 in the menu to upgrade the original test timer in place. Existing ownership records are retained. Confirm the datacenter-wide change and reload the Proxmox page. This also checks existing managed tags immediately. If another pass holds the lock, retry after it finishes. Newly assigned IPs normally receive colors during the same pass or the next one if the cluster inventory has not refreshed.

Managed IPs use yellow (#FFD700) with black text (#000000). Proxmox stores color overrides per exact tag across the datacenter. The same IP string on other guests shares its color. Manual IP tags without a managed counterpart remain unchanged. The worker reads guest tags from /cluster/resources and uses /cluster/options to merge color overrides. It leaves tag shape, ordering and unrelated colors alone. Avoid concurrent manual style edits. The worker checks again before writing and verifies afterward, but the options endpoint has no atomic compare-and-set.

The previous override for each managed IP is saved in /var/lib/pxs-iptag/colors.json. When an address is no longer used anywhere in the cluster, the worker restores its prior color or removes the override it created. An administrator edit to an unused IP is retained. Disabling the timer leaves tags and colors in place. Option 5 performs cleanup after disabling. Keep the state directory and back up datacenter.cfg before testing.

## Optional operation

Use a terminal at least 80 columns by 24 rows. Preview first. Changes require explicit confirmation and apply to all eligible local guests. IPs become visible to anyone who can read the tags. Avoid running another tag manager alongside this one.

1. Preview the current differences.
2. Sync once. Only running guests with usable live addresses are considered.
3. Install or upgrade the local worker and systemd timer. First run is about ten seconds after activation. Subsequent runs start about five minutes after each pass finishes. Newly started guests are included. Runs are serialized and the service checks the worker hash before execution.
4. Disable the timer and remove its worker and units. Tags and ownership records stay in place. Use the same pinned version that installed the worker.
5. After disabling, remove only recorded tags from matching local guests, including stopped guests. Locked guests are skipped. Recheck after unlocking. Backups provide recovery from an unintended change.

Inspect `systemctl status pxs-iptag.timer` and `journalctl -u pxs-iptag.service` locally. For per-guest diagnostics run the preview. Verify an actual DHCP change in the lab by comparing a fresh preview and the Proxmox tag list after the next pass. Check unrelated tags, stopped guests, cancellation, reboot, cleanup and agent outages in an isolated lab.

## How it works

The local root process uses `pvesh` with JSON output. It lists node-local LXCs and VMs separately, reads each running guest's configuration and matches runtime interface MACs to configured NICs. LXC addresses come from the [Proxmox interfaces API](https://github.com/proxmox/pve-container/blob/master/src/PVE/API2/LXC.pm). VMs require an enabled and running [QEMU guest agent](https://github.com/proxmox/qemu-server/blob/master/src/PVE/API2/Qemu/Agent.pm). There is no guest installation, subnet scan, ARP guessing or static configuration fallback. Discovery excludes loopback, link-local, multicast, unspecified and reserved IPv4 addresses. Public addresses may appear. Multiple matching addresses are supported up to 16. Guest-supplied addresses are display hints and should never control access.

Updates use a configuration digest to reject conflicting writes. Tag ownership is recorded after a successful write in `/var/lib/pxs-iptag/<kind>-<vmid>.json`, keyed by guest type, ID and the set of configured MACs. A pre-existing bare IP is left alone. A previously managed IP manually re-added with exactly the same value is indistinguishable from a managed tag. Missing address information preserves last-known tags. The timer is per node. State does not follow cluster migration. A lost record, changed MAC, migration or interrupted state write may leave a stale IP for manual review. Do not reuse a guest ID with the same MACs without reviewing its old record.

## Provenance and testing

The [upstream script](https://github.com/community-scripts/ProxmoxVE/blob/dc9a23b1d2b38b7b5f9f7360df9c72a2faac9f2d/tools/pve/add-iptag.sh) is credited in the wrapper and NOTICE. Exact hashes are in [the manifest](../upstream/manifest.json). Its MIT license matches the repository license byte for byte. The wrapper keeps the original header and banner. The local Python helper adapts full IP mode, guest checks and the five-minute refresh. Upstream remote API loading, shell-sourced settings, removal of arbitrary numeric tags and the long-running shell loop are excluded. A systemd timer invokes only the local worker. No additional upstream framework is fetched.

Run `python tests/ip_tags.py` for offline fixtures. The registration and policy checks run under `tests/check.py`. The owner confirmed tagging and colors with the standalone builds. The signed integration, DHCP transitions, cluster migration, reboot and cleanup still need lab verification.
