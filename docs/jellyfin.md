# Jellyfin on an unprivileged LXC

With a reviewed copy of `lxc/jellyfin.sh` run `bash jellyfin.sh --dry-run`. On a disposable
PVE 9 node with an amd64 Debian 12/13 template use `--apply` and confirm the guest ID.
Defaults are 2 cores, 2 GiB RAM, 16 GiB storage and DHCP. Use an isolated trusted network
for the unauthenticated first-run wizard at http://GUEST:8096 before allowing other clients.
PVE firewall flags alone do not create access rules.

The guest installs Debian's extrepo and enables the upstream Jellyfin APT repository.
APT verifies the signed metadata and package digests. The distro-specific package
revision of Jellyfin 12.4 is selected from the official index. If extrepo metadata or the
signed package is unavailable,
installation stops. The unit is enabled and its active status checked.

Media defaults to guest storage and transcoding uses software. For external media stop the
CT, select an unused mount slot and explicitly add a dedicated host media directory as a
read-only mount at /media/library. Grant the mapped guest UID read and directory traversal
only. Remove that mount entry to roll back. Keep media backups separately from CT backups.
Hardware transcoding needs a compatible GPU and explicit device mapping and is outside this installer.
Back up the stopped CT before upgrades and restore it separately with the original stopped.
Validate playback with a disposable library before using real media.

[Linux installation](https://jellyfin.org/docs/general/installation/linux/)

If provisioning fails after creation, inspect the guest using its console before
retrying. If deciding to discard it, verify the guest ID, back up any data you
want to retain, then stop and remove that guest through Proxmox.
