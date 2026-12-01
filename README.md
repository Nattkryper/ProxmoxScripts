# ProxmoxScripts

Independent installation and management scripts for Proxmox VE. The menu plans Debian 12 and 13 containers and includes an experimental AdGuard Home installer.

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

## Experimental AdGuard Home LXC

Run `bash install.sh --dry-run` and choose `adguard-home` to preview an unprivileged Debian LXC. The defaults are 2 cores, 1024 MiB RAM, 8 GiB storage, and DHCP. For a DNS server, use a DHCP reservation or choose a static IPv4 address in Advanced mode.

To create the guest, run `bash install.sh --apply` as root on Proxmox VE 9. Choose `adguard-home`, select an official Debian 12 or 13 AMD64 template that is already on the host, review the commands, and confirm. The host requires `pct`, `curl`, `tar`, and `sha256sum`, with HTTPS access to GitHub and its release-asset host. The initial setup wizard is available at `http://GUEST_IP:3000` on the guest. Use a trusted management network and complete the wizard before pointing clients at the new DNS server. DNS usually uses TCP and UDP port 53. This module leaves Proxmox firewall and client DNS configuration to the operator.

The installer pins [AdGuard Home v1.0.0](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.0) and checks the archive against the [published SHA-256 checksum](https://github.com/AdguardTeam/AdGuardHome/releases/download/v1.0.0/checksums.txt). The embedded binary signature is not independently verified. The service runs as a dedicated account with permission to bind low ports. AdGuard Home DHCP and in-app binary updates are outside this module's scope.

If a step fails after creation, inspect the Proxmox task log and guest before retrying. For service failures inspect `pct exec <id> -- journalctl -u adguard-home.service`. The installer leaves partial guests in place. After verifying the guest ID and taking any needed backup, remove a failed experimental guest through Proxmox before retrying with that same ID. Back up `/var/lib/adguardhome` along with the guest before future upgrades. Live installation testing is pending.
