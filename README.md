# ProxmoxScripts

Independent installation and management scripts for Proxmox VE. Phase 1 provides a read-only planning menu for Debian 12 and 13 containers.

## Run from a checkout

On Proxmox VE 9, use an interactive terminal with Bash, Whiptail, Python 3 with the system timezone database, and permission to query the local Proxmox API with `pvesh`. The LXC planner needs an active network bridge, storage for the container root filesystem, and a Debian template already present on the node.

```bash
bash install.sh --dry-run
```

Select `lxc` and choose Default or Advanced. Both modes let you choose storage, a template, and a bridge. Default uses a suggested guest ID, 2 CPU cores, 1024 MiB RAM, 8 GiB disk, DHCP, no VLAN tag, and `Etc/UTC`. Advanced lets you edit those settings and use a static IPv4 address. The final screen previews the validated configuration. Close it to return to the menu or cancel at any prompt.

## Run from a reviewed commit

Use the full 40-character SHA of a commit that contains the framework. For a local review, check out that commit, inspect the source, then use the checkout command above.

To run without a checkout, replace `REVIEWED_COMMIT_SHA` with the SHA you reviewed. Curl downloads the launcher before Bash runs it. The launcher fetches all framework files from the same commit over HTTPS and cleans up its private temporary directory on exit.

```bash
(rev=REVIEWED_COMMIT_SHA; [[ $rev =~ ^[0-9a-f]{40}$ ]] && tmp=$(mktemp) && { trap 'rm -f -- "$tmp"' EXIT; curl --disable -fsS --proto '=https' --tlsv1.2 --connect-timeout 10 --max-time 60 --max-filesize 1048576 -o "$tmp" "https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/$rev/bootstrap.sh" && bash "$tmp" "$rev" --dry-run; })
```

The SHA pins the GitHub revision. HTTPS verifies the connection to GitHub. The launcher relies on GitHub to serve the requested revision and performs no independent signature or file digest verification.

See [development and testing](docs/development.md).

### Experimental application guests

From a reviewed checkout, run `bash install.sh --app jellyfin --dry-run`.
Replace jellyfin with zigbee2mqtt, vaultwarden or nginx-proxy-manager. Applying requires an interactive
root session and an explicit guest ID confirmation. While these commits are private,
use the local checkout. Once a reviewed revision is publicly accessible, its bootstrap
accepts `bash bootstrap.sh FULL_COMMIT --app APPLICATION --dry-run`.
See [Jellyfin](docs/jellyfin.md), [Zigbee2MQTT](docs/zigbee2mqtt.md),
[Vaultwarden](docs/vaultwarden.md), [Calibre-Web-Automated](docs/calibre-web-automated.md)
and [Nginx Proxy Manager](docs/nginx-proxy-manager.md) for setup and limitations.

For backup-first update plans, run `bash update/lxc-plan.sh APPLICATION CTID` on the
Proxmox node. This requires a running guest identified by the installer and prints
the operations for the selected native application. For Calibre-Web-Automated,
review the [opt-in Docker VM project](docs/calibre-web-automated.md).
