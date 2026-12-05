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

### Experimental standalone installers

Copy a reviewed installer from `lxc/` or `vm/` to the intended machine. The
file contains discovery, validation, confirmation and the application setup.
For example, on Proxmox VE 9 with the file in your current directory, run
`bash jellyfin.sh --dry-run`. For inline Bash, run
`bash -c "$(<jellyfin.sh)" -- --dry-run`. Applying requires an interactive
root session and explicit guest ID confirmation. Download and review the full
file from an immutable revision before running it.

The local `bash install.sh --app jellyfin --dry-run` shortcut also works. For
Calibre-Web-Automated, run the standalone script inside a VM with Docker
Compose as described in its guide.

[Installer commands and Community Scripts comparison](docs/standalone-apps.md)

For backup-first update plans, run `bash update/lxc-plan.sh APPLICATION CTID`
on the Proxmox node. The script validates the existing application marker and
service, then prints a recovery and update plan.
