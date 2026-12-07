## ProxmoxScripts v0.1.0-beta.3

Full catalogue for Proxmox VE 9. **Untested on a live Proxmox host. Use a disposable test node.**

This update supports launching with `bash -c` and keeps the same twelve tools. Paste this in Proxmox Shell to open the catalogue:

```bash
s=$(curl -qfsS https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/v0.1.0-beta.3/proxmoxscripts.sh) && bash -c "$s"
```

Choose a tool, review its options, and start with a listing or preview. Installers and maintenance tools keep their individual confirmation steps. See the [release README](https://github.com/Nattkryper/ProxmoxScripts/blob/v0.1.0-beta.3/README.md) for each standalone command and the review-first workflow.

- LXC installers include AdGuard Home, Mosquitto, Zigbee2MQTT, Vaultwarden, Jellyfin, and Nginx Proxy Manager.
- VM installers include Docker VM and Home Assistant OS. Calibre-Web-Automated runs inside the Docker VM.
- Maintenance includes Docker package updates, the read-only LXC update planner, and NIC offloading with optional persistence and rollback. Use a spare NIC and have console access for testing.

The published source archives include the complete repository, scripts, catalogue, and [live-test checklist](https://github.com/Nattkryper/ProxmoxScripts/blob/v0.1.0-beta.3/docs/live-tests.html).
