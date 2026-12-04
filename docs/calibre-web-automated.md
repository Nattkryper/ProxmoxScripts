# Calibre-Web-Automated on the Docker VM

Deploy the pinned v4.0.8 Compose project from `vm/compose/calibre-web-automated`
inside a dedicated VM with Docker Engine and Compose v2 already installed. The
admin site binds to 127.0.0.1 in the VM. Access it through an SSH tunnel to port
8083 or through a TLS proxy configured on that VM.

From the project directory, as the dedicated non-root VM account with Docker
access, create the state directories and inspect the generated configuration.

```bash
install -d -m 0700 state state/config state/ingest state/library
export CWA_UID="$(id -u)" CWA_GID="$(id -g)"
bash preflight.sh
docker compose config
```

After reviewing the digest, loopback port and three bind mounts, explicitly
start this project with `docker compose up -d`. Check `docker compose ps` and
`curl -fL http://127.0.0.1:8083/` inside the VM. Change the initial credentials
during first use. Try importing disposable copies of books first. The ingest
worker can move or modify input files, and needs write access to the library.
The example preserves configuration, library, and ingest input in distinct
directories on local VM storage.

## Backup and rollback

Confirm `docker compose config --images` reports the reviewed CWA image and
`docker compose ps` lists the expected instance before taking action. Record
the current digest and the Compose file. Stop the project before backing up
its entire `state` directory, including file ownership and modes, to separate
protected storage. Verify a restore on a spare VM before changing the digest.
After upgrading, check login, library browsing and test ingestion. Restore the
saved state and previous digest together if a migration fails. Keep the old
instance stopped while trialing a restore.

## Native evaluation

The upstream image runs the Web application, ingest watcher, metadata watcher
and startup jobs under s6. It also provides Calibre 9.1.0 and kepubify 4.0.4,
CWA database initialization and recovery, and fixed paths for its Web app and
writable state. Python 3.13 dependency resolution passed with source packages
allowed. The wheel-only attempt failed on Flask-Principal, and the Cloud
network returned HTTP 403 on the exact upstream Calibre 9.1.0 archive. A full
native ingest and restore smoke test remains unresolved.

[Upstream installation](https://github.com/crocodilestick/Calibre-Web-Automated/tree/v4.0.8#how-to-install-) ·
[Image build](https://github.com/crocodilestick/Calibre-Web-Automated/blob/v4.0.8/Dockerfile)

The Cloud check resolved the published digest for amd64 and arm64 and rendered
the Compose configuration. The image pull downloaded verified layers, but the
Cloud Docker VFS store ran out of disk space during layer extraction, including
after freeing scratch space and retrying. Startup, ingestion, upgrades and
restore need a smoke test on the intended VM.
