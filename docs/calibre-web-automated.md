# Calibre-Web-Automated on a Docker VM

Copy a reviewed `vm/calibre-web-automated.sh` to a dedicated VM with Docker
Engine and Compose v2 already installed. Run as a dedicated non-root VM account
with access to a local Docker socket. Choose an empty or new project directory
under an existing parent.

```bash
bash calibre-web-automated.sh --dry-run "$HOME/calibre-web-automated"
```

Review the project name, pinned official v4.0.8 image digest, loopback port and
three bind mounts. Use `--apply` in place of `--dry-run`, then type the displayed
project name to create its Compose file, state directories and start the
service. Optional `CWA_PORT` and `CWA_TZ` default to 8083 and Etc/UTC. The
generated configuration uses the dedicated account's UID and GID. Rerunning
with the same settings preserves state. A mismatched Compose file or nonempty
unmanaged directory stops the installer before it starts a service.

Check `docker compose ps` from the project directory and visit
`http://127.0.0.1:8083/` inside the VM. Access it through an SSH tunnel to
the VM's loopback or through a TLS proxy configured on that VM. Change the
initial credentials during first use. Use disposable copies to test intake.
The ingest worker can move or modify input files and needs write access to the
library. Store the configuration, library and ingest input on local VM storage.

## Backup and rollback

Use the generated `compose.yaml` in its project directory for `docker compose
ps`, `docker compose logs cwa` and `docker compose stop cwa`. If startup fails,
inspect the retained project. Review the pinned digest and confirm the service
identity before stopping it. Back up the entire stopped project's `state`
directory, including file ownership and modes, to separate protected storage.
Retain the generated YAML and its image digest. Verify a restore on a spare VM
before changing the digest. After upgrading, check login, browsing and test
ingestion. Restore the saved state and original digest together after a
failed migration.

## Native evaluation and verification

The upstream image runs the Web application, ingest watcher, metadata watcher
and startup jobs under s6. It provides Calibre 9.1.0 and kepubify 4.0.4,
database initialization and recovery, and fixed paths for its writable state.
Python 3.13 dependency resolution passed with source packages allowed. The
wheel-only attempt failed on Flask-Principal, and the Cloud network returned
HTTP 403 on the exact upstream Calibre 9.1.0 archive.

The Cloud checks resolved the published image digest for amd64 and arm64 and
rendered the Compose configuration. Image extraction failed on the Cloud
Docker VFS store with ENOSPC. Startup, HTTP health, restart persistence,
ingestion, upgrades and restore remain unverified.

[Upstream installation](https://github.com/crocodilestick/Calibre-Web-Automated/tree/v4.0.8#how-to-install-) ·
[Image build](https://github.com/crocodilestick/Calibre-Web-Automated/blob/v4.0.8/Dockerfile)
