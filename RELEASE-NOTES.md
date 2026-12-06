## ProxmoxScripts v0.1.0-beta.1

Public test release for Proxmox VE 9. Start in a disposable Proxmox VM or spare node, not on a production host. No live Proxmox validation was performed for this release.

- LXC: AdGuard Home, Mosquitto, Zigbee2MQTT, Vaultwarden, Jellyfin and Nginx Proxy Manager.
- VMs and apps: Docker VM, Home Assistant OS and Calibre-Web-Automated (run in the Docker VM).
- Maintenance: backup-first Docker update and NIC offloading (preview, guarded apply and restore).

Each installer or tool has its own readable Bash file and does not use the legacy bootstrap or download another project script. See the release README for commands and the test guide for checks. Start with a preview. Never apply NIC settings to a management NIC without local console access and a rollback plan. Test Calibre-Web-Automated startup and restart persistence before relying on it.
