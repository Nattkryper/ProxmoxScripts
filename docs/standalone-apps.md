# Standalone application scripts

Each script runs directly from a reviewed file. The native installers use
Whiptail on Proxmox VE 9 and the installed Python standard library for
Proxmox JSON and IPv4 validation. They discover storage, local templates,
unused guest IDs and bridges. Pick Default or Advanced and review the plan.
Running with `--apply` prompts for the exact guest ID before creation. The
guest setup is readable Bash and service configuration in the same file.
If a confirmed install fails after creation, inspect that new guest and its
journal. Back up any data you need before deciding whether to remove it.

| Application | File | Deployment |
| --- | --- | --- |
| Jellyfin | `lxc/jellyfin.sh` | Native amd64 Debian 12/13, 2 cores, 2 GiB RAM, 16 GiB disk |
| Zigbee2MQTT | `lxc/zigbee2mqtt.sh` | Native amd64 Debian 12/13, 2 cores, 2 GiB RAM, 12 GiB disk |
| Vaultwarden | `lxc/vaultwarden.sh` | Native amd64 Debian 12/13, 4 cores, 4 GiB RAM, 32 GiB disk |
| Nginx Proxy Manager | `lxc/nginx-proxy-manager.sh` | Native amd64 Debian 13, 4 cores, 4 GiB RAM, 24 GiB disk |
| Calibre-Web-Automated | `vm/calibre-web-automated.sh` | Opt-in official image on an existing Docker VM |

From a directory containing only the reviewed installer, use either command
below. Substitute the file name for another application. Calibre-Web-Automated
also takes the desired project directory and runs inside the VM.

```bash
bash jellyfin.sh --dry-run
bash -c "$(<jellyfin.sh)" -- --dry-run
bash calibre-web-automated.sh --dry-run "$HOME/calibre-web-automated"
```

## Community Scripts comparison

The reference is Community Scripts ProxmoxVE commit
`1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf`. Its entry points load shared build
helpers. This comparison reviewed the entry points and guest workflows as
source.

- **Jellyfin.** The reference defaults to Ubuntu 24.04, installs Jellyfin
  FFmpeg explicitly, configures hardware acceleration and log rotation, and
  offers an in-place update. This installer uses Debian's signed repository
  integration, pins Jellyfin 12.4, keeps software transcoding and offers an
  operator-led backup-first update plan. GPU driver automation and the custom
  logrotate policy are capability gaps. [Community entry](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/ct/jellyfin.sh) · [Guest workflow](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/install/jellyfin-install.sh) · [Local guide](jellyfin.md)
- **Zigbee2MQTT.** The reference offers Alpine and Debian, starts the service
  immediately, and takes an archive during its in-place update. It defaults
  to privileged LXC and the Debian service runs as root. This installer
  uses an unprivileged guest and dedicated service account, pins Node, pnpm
  and the source revision, uses frozen dependencies, and stages the external
  broker and coordinator configuration before startup. Alpine and automatic
  in-place updates are outside this variant. [Community entry](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/ct/zigbee2mqtt.sh) · [Guest workflow](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/install/zigbee2mqtt-install.sh) · [Local guide](zigbee2mqtt.md)
- **Vaultwarden.** The reference offers Alpine and Debian, builds SQLite,
  MySQL and PostgreSQL support on Debian, starts with a self-signed TLS
  certificate, and applies in-place updates. This variant uses SQLite, a
  pinned Rust build and a matching digest- and signature-checked web vault.
  It stages a loopback listener for explicit HTTPS configuration. Alpine,
  external databases and automated in-place updates remain outside scope.
  [Community entry](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/ct/vaultwarden.sh) · [Guest workflow](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/install/vaultwarden-install.sh) · [Local guide](vaultwarden.md)
- **Nginx Proxy Manager.** The reference builds OpenResty, provisions a
  Certbot virtual environment with the Cloudflare DNS plugin, starts
  services during installation and includes in-place migrations. The
  experimental local port uses signed Debian Nginx packages, the pinned
  upstream backend and frontend, a loopback admin interface and explicit
  startup. Automatic DNS plugin setup, upstream OpenResty equivalence and
  automatic migration are capability gaps. [Community entry](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/ct/nginxproxymanager.sh) · [Guest workflow](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/install/nginxproxymanager-install.sh) · [Local guide](nginx-proxy-manager.md)
- **Calibre-Web-Automated.** The reference revision has a native installer
  for Janeczku Calibre-Web. No corresponding Calibre-Web-Automated workflow
  was found in that source tree. Calibre-Web-Automated has its own ingest and
  recovery services. It uses the pinned upstream Docker image in the VM
  path, and runtime startup remains unverified. [Community Calibre-Web entry](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/ct/calibre-web.sh) · [Guest workflow](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/install/calibre-web-install.sh) · [Local guide](calibre-web-automated.md)
