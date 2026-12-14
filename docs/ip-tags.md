# PVE LXC & VM IP Tags

This experimental host tool is optional. The signed v0.5.0 menu is unchanged. Run on the Proxmox node, never inside a guest. Use an isolated test node and keep a backup of the guest configurations and local tag records.

## Preview

This downloads the checksum-pinned test file and performs a read-only check. No tags, state, services or packages are created. Temporary download files are removed.

```bash
(
  set -e
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/965f2bea04642ac5c2e80fa133215b20621d5f0d/tools/pve/add-iptag.py -o "$f"
  echo "cc15dec371aab8d1ff4065476e53a35d9ef31d387b3f25b4596848df771d6feb  $f" | sha256sum -c -
  /usr/bin/python3 -I "$f" --check
)
```

A plus marks an addition and a minus marks a removal. The command above uses a SHA-256 pin. The test branch has no YubiKey release signature. The initial GitHub download exposes normal request metadata. The worker has no external lookup, telemetry or remote script dependency.

## Optional operation

To test the graphical menu on a disposable node replace `--check` with `--menu` in the block above. Use a terminal at least 80 columns by 24 rows. Preview first. Changes require explicit confirmation and apply to all eligible local guests. IPs become visible to anyone who can read the tags. Avoid running another tag manager alongside this one.

1. Preview the current differences.
2. Sync once. Only running guests with usable live addresses are considered.
3. Install the local worker and systemd timer. First run is about ten seconds after activation. Subsequent runs start about five minutes after each pass finishes. Newly started guests are included. Runs are serialized and the service checks the worker hash before execution.
4. Disable the timer and remove its worker and units. Tags and ownership records stay in place. Use the same pinned version that installed the worker.
5. After disabling, remove only recorded tags from matching local guests, including stopped guests. Locked guests are skipped. Recheck after unlocking. Backups provide recovery from an unintended change.

Inspect `systemctl status pxs-iptag.timer` and `journalctl -u pxs-iptag.service` locally. For per-guest diagnostics run the preview. Verify an actual DHCP change in the lab by comparing a fresh preview and the Proxmox tag list after the next pass. Check unrelated tags, stopped guests, cancellation, reboot, cleanup and agent outages before release.

## How it works

The local root process uses `pvesh` with JSON output. It lists node-local LXCs and VMs separately, reads each running guest's configuration and matches runtime interface MACs to configured NICs. LXC addresses come from the [Proxmox interfaces API](https://github.com/proxmox/pve-container/blob/master/src/PVE/API2/LXC.pm). VMs require an enabled and running [QEMU guest agent](https://github.com/proxmox/qemu-server/blob/master/src/PVE/API2/Qemu/Agent.pm). There is no guest installation, subnet scan, ARP guessing or static configuration fallback. Discovery excludes loopback, link-local, multicast, unspecified and reserved IPv4 addresses. Public addresses may appear. Multiple matching addresses are supported up to 16. Guest-supplied addresses are display hints and should never control access.

Updates use a configuration digest to reject conflicting writes. Tag ownership is recorded after a successful write in `/var/lib/pxs-iptag/<kind>-<vmid>.json`, keyed by guest type, ID and the set of configured MACs. A pre-existing bare IP is left alone. A previously managed IP manually re-added with exactly the same value is indistinguishable from a managed tag. Missing address information preserves last-known tags. The timer is per node. State does not follow cluster migration. A lost record, changed MAC, migration or interrupted state write may leave a stale IP for manual review. Do not reuse a guest ID with the same MACs without reviewing its old record.

## Provenance and testing

The [upstream script](https://github.com/community-scripts/ProxmoxVE/blob/dc9a23b1d2b38b7b5f9f7360df9c72a2faac9f2d/tools/pve/add-iptag.sh) is credited in the wrapper and NOTICE. Exact hashes are in [the manifest](../upstream/manifest.json). Its MIT license matches the repository license byte for byte. The wrapper keeps the original header and banner. The local Python helper adapts full IP mode, guest checks and the five-minute refresh. Upstream remote API loading, shell-sourced settings, removal of arbitrary numeric tags and the long-running shell loop are excluded. A systemd timer invokes only the local worker. No additional upstream framework is fetched.

Run `python tests/ip_tags.py` for offline fixtures. The registration and policy checks run under `tests/check.py`. Real Proxmox API behavior, timer activation, guest changes, reboot and cleanup still need lab verification.
