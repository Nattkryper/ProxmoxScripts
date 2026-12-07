# ProxmoxScripts

Standalone scripts for Proxmox VE 9. The published [v0.1.0-beta.2 test release](https://github.com/Nattkryper/ProxmoxScripts/releases/tag/v0.1.0-beta.2). **Not live-validated. Start on a disposable test node.** Calibre-Web-Automated runs inside a Docker VM, not on the Proxmox host.

Each entry below is one readable Bash file. No Git clone, bootstrap or additional project script is required. The commands point to the published beta tag, not the moving default branch. To review first, open the source link and download just that file. Then run it with `bash FILE --help`. The copyable commands start with discovery, help or a non-mutating preview.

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

Paste this command into a Proxmox VE 9 shell on a disposable test node. It opens a menu with every installer and maintenance tool. Choose a tool by ID. The menu shows its options and accepts the same arguments as the standalone script. Press Enter for the default read-only action or enter explicit options to preview and apply. Each tool handles its own confirmation.

```bash
(f=$(mktemp) && trap 'rm -f -- "$f"' EXIT && curl -q -fsS --proto '=https' --tlsv1.2 --connect-timeout 10 --max-time 60 --max-filesize 1048576 -o "$f" 'https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/proxmoxscripts.sh' && test -s "$f" && bash "$f")
```

The launcher uses Bash, curl, sha256sum, and Python 3. Selected tools report their own prerequisites. Calibre-Web-Automated runs inside the Docker VM. For a review-first workflow, inspect the [launcher source](https://github.com/Nattkryper/ProxmoxScripts/blob/v0.1.0-beta.2/proxmoxscripts.sh), download that file, and run `bash proxmoxscripts.sh`. Remote tools are checked against the SHA-256 hashes embedded in the launcher.

## Individual commands

### AdGuard Home

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/standalone/adguard-home.sh") && [ -n "$s" ] && bash -c "$s" -- --list
```

### Mosquitto

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/lxc/mosquitto.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Zigbee2MQTT

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/lxc/zigbee2mqtt.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Vaultwarden

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/lxc/vaultwarden.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Jellyfin

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/lxc/jellyfin.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Nginx Proxy Manager

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/lxc/nginx-proxy-manager.sh") && [ -n "$s" ] && bash -c "$s" -- --dry-run
```

### Docker VM

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/standalone/docker-vm.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### Home Assistant OS

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/standalone/haos-vm.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### Calibre-Web-Automated

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/vm/calibre-web-automated.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### Docker package update

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/standalone/docker-update.sh") && [ -n "$s" ] && bash -c "$s" -- --help
```

### NIC offloading

```bash
s=$(curl -q -fsS --proto "=https" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.2/standalone/nic-offload.sh") && [ -n "$s" ] && bash -c "$s" -- --list
```

## Testing and safety

- [Live-test checklist](docs/live-tests.html). Automated tests with mocked Proxmox commands do not prove that guest installation, restart, DNS or NIC persistence works on your hardware.
- Read each guide before using its apply option. Keep home DNS unchanged during AdGuard testing, and do not test NIC changes on a Proxmox management interface.
- [Release notes](RELEASE-NOTES.md) and [catalogue source](docs/index.html). The catalogue is included in the release, not deployed.
- The optional [LXC update planner](update/lxc-plan.sh) reads guest information and explains backup, upgrade and recovery steps. It does not perform an upgrade.
