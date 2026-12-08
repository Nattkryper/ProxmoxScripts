# ProxmoxScripts

Standalone scripts for Proxmox VE 9. The published [v0.1.0-beta.3 test release](https://github.com/Nattkryper/ProxmoxScripts/releases/tag/v0.1.0-beta.3). **Not live-validated. Start on a disposable test node.** Calibre-Web-Automated runs inside a Docker VM, not on the Proxmox host.

Each entry below is one readable Bash file. No Git clone, bootstrap or additional project script is required. The commands pin the published beta tag or a reviewed fix commit. To review first, open the source link and download just that file. Then run it with `bash FILE --help`. The copyable commands start with discovery, help or a non-mutating preview.

| Script | Source | Instructions |
|---|---|---|
| AdGuard Home | [Bash file](standalone/adguard-home.sh) | [Setup and recovery](standalone/README.md) |
| Mosquitto | [Bash file](lxc/mosquitto.sh) | [Setup and recovery](docs/mosquitto.md) |
| Zigbee2MQTT | [Bash file](lxc/zigbee2mqtt.sh) | [Setup and recovery](docs/zigbee2mqtt.md) |
| Vaultwarden | [Bash file](lxc/vaultwarden.sh) | [Setup and recovery](docs/vaultwarden.md) |
| Jellyfin | [Bash file](lxc/jellyfin.sh) | [Setup and recovery](docs/jellyfin.md) |
| Nginx Proxy Manager | [Bash file](lxc/nginx-proxy-manager.sh) | [Setup and recovery](docs/nginx-proxy-manager.md) |
| Docker VM | [Bash file](standalone/docker-vm.sh) | [Setup and recovery](standalone/README.md) |
| Home Assistant OS | [Bash file](standalone/haos-vm.sh) | [Setup and recovery](standalone/README.md) |
| Calibre-Web-Automated | [Bash file](vm/calibre-web-automated.sh) | [Setup and recovery](docs/calibre-web-automated.md) |
| Docker package update | [Bash file](standalone/docker-update.sh) | [Setup and recovery](standalone/README.md) |
| NIC offloading | [Bash file](standalone/nic-offload.sh) | [Setup and recovery](standalone/README.md) |

## Open the full catalogue

In this checkout, open the new menu with `bash proxmoxscripts.sh --local`.
Use **Up/Down** to move, **Space** to select, **Enter** to continue and **Esc**
to go back. No tool IDs or command-line options are required for the Docker VM
and Home Assistant OS VM wizards. By default they only show the plan. Each offers
2 cores, 4096 MiB RAM and 32 GiB disk; edit any value before continuing. Select
detected storage and a network bridge, with an optional VLAN tag. Docker also
needs an Ed25519 public key file on the node. The wizard uses a dated Debian
cloud image with a reviewed SHA-512 from Debian's published checksum list.

For **AdGuard Home LXC**, select **Preview AdGuard Home and optionally continue
to install**. Recommended: 2 cores, 1024 MiB RAM and 8 GiB disk. Select rootfs
storage, a bridge, and a Debian template. If you have no local template, the
plan can include its download. Use **Tab** to select **OK** on the plan and
press **Enter**. Choose **Continue to install** to reuse those settings, or
**Return to catalogue** to finish after preview. You can also choose **Review and install
AdGuard Home** from the first menu.

For guided AdGuard, Docker, and Home Assistant creation, enter just the number
in **CT ID to create** or **VM ID to create**. The box starts with the reviewed
ID. If you enter a different available ID, the wizard shows the updated plan
with your other settings intact. Choose **Create** in the final box to proceed.
**Cancel** is the default. Escape also cancels.

A successful AdGuard run reports the guest ID, service status and setup URL
when an address is available. The wizard uses DHCP and leaves the node’s DNS
settings in place. Test the guided flow on a disposable Proxmox VE 9 node.

The standalone commands and the catalogue's **Advanced** option still require
typing `CREATE ID`. Calibre-Web-Automated runs inside the Docker VM.

The existing beta tag remains unchanged. Its older catalogue launcher is:

```bash
s=$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/v0.1.0-beta.3/proxmoxscripts.sh) && bash -c "$s"
```

## Individual commands

### AdGuard Home

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/d454f5f3d392e3e71b5358e92aaf79848f777b71/standalone/adguard-home.sh") && [ -n "$s" ] && bash -c "$s" -- --list
```

### Mosquitto

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/d454f5f3d392e3e71b5358e92aaf79848f777b71/lxc/mosquitto.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Zigbee2MQTT

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/d454f5f3d392e3e71b5358e92aaf79848f777b71/lxc/zigbee2mqtt.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Vaultwarden

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/d454f5f3d392e3e71b5358e92aaf79848f777b71/lxc/vaultwarden.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Jellyfin

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/d454f5f3d392e3e71b5358e92aaf79848f777b71/lxc/jellyfin.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Nginx Proxy Manager

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/d454f5f3d392e3e71b5358e92aaf79848f777b71/lxc/nginx-proxy-manager.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Docker VM

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.3/standalone/docker-vm.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### Home Assistant OS

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.3/standalone/haos-vm.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### Calibre-Web-Automated

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.3/vm/calibre-web-automated.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### Docker package update

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.3/standalone/docker-update.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### NIC offloading

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.3/standalone/nic-offload.sh") && [ -n "$s" ] && bash -c "$s" -- --list
```

## Testing and safety

- [Live-test checklist](docs/live-tests.html). Automated tests with mocked Proxmox commands do not prove that guest installation, restart, DNS or NIC persistence works on your hardware.
- Read each guide before using its apply option. Keep home DNS unchanged during AdGuard testing, and do not test NIC changes on a Proxmox management interface.
- [Release notes](RELEASE-NOTES.md) and [catalogue source](docs/index.html). The catalogue is included in the release, not deployed.
- The optional [LXC update planner](update/lxc-plan.sh) reads guest information and explains backup, upgrade and recovery steps. It does not perform an upgrade.
