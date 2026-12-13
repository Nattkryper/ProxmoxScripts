# Four LXC installations in v0.2.0

The owner reported successful fresh installations of all four additions with the candidate below. Use the permanent `pxs1` launcher for the signed release. Do not run pristine import 1cb9d74b4b719b960057976f737ff5c322746ff0. The [nine imported paths](../upstream/four-lxcs.json) come from [ProxmoxVE](https://github.com/community-scripts/ProxmoxVE/tree/4f806a036f307eab0ce112eb6403895f5dd44d78) and [core](https://github.com/community-scripts/core/tree/12d3081e45f10ab2cf0d257d16c3e1c6ec0d3854). The paired tree only offers ordinary Calibre-Web. The Automated entry is downstream work.

Candidate ID `ead998b8fee7fa9cbb65aa3a8d810f1447a21487bf1542348b9b7affa3bf513f`. Archive SHA-256 `e1cfd9ac68613c3d9c019a460dbaba45fa353d5caa3e552c9b175c2f00bdaa3a`. The [v0.2.0 manifest](../release/v0.2.0/manifest.json) binds these same bytes. All four installers have static and shared mock coverage. Each OS, architecture, hardware and update path still needs real testing. The selection checks cover 46 original files and both license notices. There were 41 Bash syntax passes, 37 locked URLs, no ShellCheck errors and 175 existing warnings. No software was installed on PVE during preparation.

Use separate guests, a private network and synthetic data. Record PVE build, architecture, chosen settings and any failures. Check health, reboot, maintenance, recovery and cancellation. Inspect DNS and outbound connections at install, idle and update. Never share passwords, network keys or raw logs. Remove only test guests after confirming IDs.

## Mosquitto first

Use Debian 13 defaults. Inside the guest run `cat /root/mqtt-password` as root. Username `mqtt`, TCP port 1883, no TLS. Use only an isolated network. Keep the password private. Test authenticated publish and subscribe and verify anonymous access fails. Test retained messages after restart. Update the stored credential separately after any manual password rotation.

[Guest setup](../install/mqtt-install.sh) locks the [upstream repository key](https://repo.mosquitto.org/debian/mosquitto-repo.gpg) to a digest. APT verifies the trixie distribution and installs the broker and clients. The guest generates its own random password, uses [mosquitto_passwd](https://mosquitto.org/man/mosquitto_passwd-1.html) to hash it, and restarts with anonymous access disabled. The guest retains a root-only plaintext copy for setup. Assess broker logs, retained messages and client permissions before adding other tenants.

## Zigbee2MQTT

Use Debian 13 first. Visit port 8080 on the guest promptly. Supply the MQTT guest address as `mqtt://BROKER-IP:1883`, its credentials and a test coordinator. Use a network coordinator or map your specific serial device in Proxmox and check guest dialout permissions. Unprivileged is now the default because privileged mode in the shared engine enables broad USB passthrough. Do not attach an active production coordinator. Test pairing, discovery and bidirectional messages. Check Alpine 3.24 separately.

[Guest setup](../install/zigbee2mqtt-install.sh) pins [2.14.4](https://github.com/Koenkk/zigbee2mqtt/tree/2.14.4), Node 24.24.0 and pnpm 11.26.0. Checksums came from source bytes, Node SHASUMS and npm integrity metadata. A build account installs with the frozen lock and runs TypeScript compilation. Native builds, npm registry traffic and build scripts retain supply-chain risk. The service runs as zigbee2mqtt. The packaged Alpine version follows signed APK updates with OpenRC. Debian package updates keep the app and tools pinned. Inspect OTA, external converter and MQTT traffic. No general telemetry switch was established.

## Calibre-Web-Automated

Use an unprivileged Debian 13 LXC with nesting enabled. Open port 8083 privately and immediately replace the [documented first login](https://github.com/crocodilestick/Calibre-Web-Automated/blob/v4.0.8/README.md) of `admin` / `admin123`. Place a disposable **copy** in `/srv/cwa/ingest`. Imported files are deleted from this directory. Check persistence in `/srv/cwa/library` and `/srv/cwa/config`. Keep original books outside the guest.

[Guest setup](../install/calibre-web-automated-install.sh) uses Debian docker.io and docker-cli, then pulls the publisher's [v4.0.8 image](https://github.com/crocodilestick/Calibre-Web-Automated/blob/v4.0.8/docker-compose.yml) by Docker Hub multi-platform index digest. The lock identifies the reviewed tag lookup, Docker uses only the digest at runtime. The image supplies the application and its own initialization logic. No Docker socket or host library is mounted. Nested Docker compatibility depends on the kernel, AppArmor and storage. Do not relax isolation to fix a failed start. The application is GPLv3, downloaded separately. The image's startup script checks GitHub for the latest version. Review metadata, hardcover, sync and plugin requests separately. The guest updater leaves the image pinned.

## Jellyfin

Use Ubuntu 24.04 defaults first. Open port 8096, claim the first user privately, play a test video and try software transcoding. Test Debian 13, GPU device access and hardware transcoding separately. No automatic NVIDIA driver downloads. Confirm host driver compatibility before enabling acceleration.

[Guest setup](../install/jellyfin-install.sh) uses [Jellyfin's APT repository](https://jellyfin.org/docs/general/installation/advanced/manual/) and FFmpeg 8, with a digest-pinned signing key. Host GPU selection remains available. Guest render and video groups replace the unreviewed driver bootstrap. Review metadata and artwork providers, plugin catalogs and discovery. The health probe uses guest loopback.

## Shared trust boundaries

See [execution inventory](../policy/execution.tsv), [artifact pins](../policy/artifacts.lock) and [pilot risks](pilot.md). Keys downloaded by pxs_apt_repo are scoped via Signed-By. Repository keys still need independent confirmation. APT and APK packages and hooks run as guest root and versions can move. Container images and dependency sources have not received a complete transitive audit. Application traffic is distinct from framework reporting. The signed release preserves the lab payload.
