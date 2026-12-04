# Experimental native Nginx Proxy Manager

This port builds Nginx Proxy Manager 2.17.1 on an unprivileged amd64 Debian 13
guest. The default plan uses 4 cores, 4 GiB RAM and 24 GiB disk. From the reviewed
checkout preview it with `bash install.sh --app nginx-proxy-manager --dry-run`.
Use `--apply` and confirm the guest ID to create and build it. Debian package
mirrors, GitHub, Node and the npm registry require outbound access. The build can
take several minutes and requires temporary space for both dependency trees.

The installer uses Debian's signed Nginx, stream module and Certbot packages.
It verifies the Node and Yarn archive digests and the upstream Git commit. The
build uses upstream's frozen lockfiles and changes the tarball transport origin
from the Yarn CDN to the npm registry. It uses the official frontend translation
generation before compiling. The backend and proxy share a dedicated service
account so the backend can reload Nginx. Only Nginx receives the capability to
bind low ports.

## First use

The installer leaves both services stopped. In the guest run
`systemctl enable --now npm-native.service` to start the backend and its
required Nginx service. Check `curl -fsS http://127.0.0.1:81/api/` from the CT.
Set up the first admin through port 81 over a tunnel, using the built-in wizard.
Use an SSH tunnel to the CT's loopback or an equivalent trusted private console
tunnel. The raw API at port 3000 also binds to loopback. The proxy itself listens
on ports 80 and 443 when running. Keep those ports isolated until a proxy and
its access rules have been validated. Avoid provisioning an initial admin via
environment settings.

This is a Debian-native adaptation of the upstream image configuration. Use
manual certificates or validate HTTP-01 on a disposable instance before relying
on automated certificate management. Automatic DNS plugin installation requires
the upstream container's Certbot virtual environment and is outside this port.
Imported certificates, ACME issuance and renewal, stream forwarding, real
Proxmox service startup and reload through the UI still need validation.

## Backup and recovery

Run `bash update/lxc-plan.sh nginx-proxy-manager CTID` on the Proxmox node for
the read-only backup and staged replacement plan. Take a stopped CT backup
including /data, /etc/letsencrypt, the gateway configuration and the private
peer secret. Keep the backup private and validate restoration in an isolated
guest before switching traffic. If provisioning fails, leave the original guest
intact and inspect the failed CT for diagnostics before discarding it.

The native runtime smoke test ran the pinned upstream backend and Web UI with
Debian 13's Nginx 1.26.3 under a dedicated account in a disposable Debian container.
The installer’s runtime configuration passed the Nginx syntax check. The backend
initialized SQLite, the frontend and API responded through loopback, and the
dedicated account reloaded Nginx successfully. The build probe used Yarn for the backend and a pnpm
import of the frontend lockfile after Yarn exhausted the Cloud build cache.
The complete installer and systemd units still need Proxmox validation.
The separate script `lxc/nginx-proxy-manager-preflight.sh` checks a clean upstream
source checkout and build prerequisites without installing them.

[Owner's experiment](https://github.com/Nattkryper/npm-native-installer/tree/fb135fcd17eed68f571f36a3e01ee2b0a76d087e) ·
[Upstream FAQ](https://nginxproxymanager.com/faq/) ·
[Upstream build](https://github.com/NginxProxyManager/nginx-proxy-manager/blob/89c43f564422a78bd0732046b636cbcd5e566b03/docker/Dockerfile)
