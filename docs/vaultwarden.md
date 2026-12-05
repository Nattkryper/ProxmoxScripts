# Vaultwarden on an unprivileged LXC

Experimental native SQLite build on amd64 Debian 12/13, PVE 9. With a reviewed copy of `lxc/vaultwarden.sh`
use `bash vaultwarden.sh --dry-run`, then `--apply`. The default build guest has
4 CPUs, 4 GiB RAM and 32 GiB disk. Builds can take substantial time; keep the console connected.
Debian, Rust, crates.io, GitHub and the upstream signing key service require outbound access.
The build user and its private toolchain/cache remain in /var/lib/vw-build.

The installer pins the backend commit and Rust toolchain, checks the Rust installer digest,
builds with Cargo.lock, checks the web vault release digest and requires its detached signature
under the fingerprint in upstream SECURITY.md. Key retrieval or verification failure stops setup.

The service starts disabled. In the guest use a root editor for /etc/vaultwarden.env,
set DOMAIN to the externally visible HTTPS origin and configure a TLS reverse proxy.
The default listener is 127.0.0.1:8000, suitable for a proxy in the same guest.
Keep registration restricted. To create a first account, limit proxy access to your own
client, enable signups temporarily, create it, then set SIGNUPS_ALLOWED=false and restart
before widening access. Use systemctl enable --now vaultwarden and check /alive via HTTPS.
There is no default admin token. Never pass credentials on the installer command line.

Before any upgrade stop the service and back up /var/lib/vaultwarden, /etc/vaultwarden.env,
the systemd unit, TLS configuration and application binaries together, or take a stopped CT
backup. Restore as a separate isolated guest to verify sign-in and decryption with test data.
Do not run old binaries against migrated data. Keep the old guest intact during rollback.

[Native build](https://github.com/dani-garcia/vaultwarden/wiki/Building-binary) ·
[Backend](https://github.com/dani-garcia/vaultwarden/tree/6ed6921cc2b0e03b4d74189574d2a5e71c512e97) ·
[Web vault](https://github.com/dani-garcia/bw_web_builds/releases/tag/v2026.10.1)
