# Zigbee2MQTT on an unprivileged LXC

Experimental, for an amd64 Debian 12 or 13 template on PVE 9. With a reviewed copy of `lxc/zigbee2mqtt.sh` run
`bash zigbee2mqtt.sh --dry-run`, then use `--apply` and confirm the guest ID.
Defaults are 2 cores, 2 GiB RAM and 12 GiB disk. Installation needs outbound HTTPS
for Debian, Node, pnpm, GitHub and locked dependencies. The service stays stopped.

In the guest console edit `/var/lib/zigbee2mqtt/configuration.yaml` in place.
Set `mqtt.server` to your external broker URL, for example `mqtts://broker.example:8883`.
Set broker credentials in the mode-0600 file using an editor. Keep certificate validation on.
Set `serial.adapter` to the model's supported driver and `serial.port` to the coordinator's
TCP endpoint or a passed-through serial device. Disable the frontend or restrict access to
trusted clients before startup. Then run `systemctl enable --now zigbee2mqtt` and confirm
that it connects to your broker and coordinator. No broker is installed by this module.

For USB, stop the guest and identify exactly one coordinator by its host by-id link.
Use the PVE device passthrough UI to add only its character device, mode 0660,
group ID matching the guest dialout group. In the guest add zigbee2mqtt to dialout and
use the device path actually visible there. After restart check access as that user.
Rollback by disabling the service, stopping the guest and removing that device mapping.
A TCP coordinator needs no host device mapping.

Back up the guest and its private data directory, including coordinator backup and
configuration, before upgrades. Restore the backup with the old instance stopped.
The source commit, Node SHA-256 and npm registry integrity value are pinned.
The installer checks these values and uses the upstream frozen dependency lockfile. The
Node digest was checked against upstream’s signed checksum manifest during development.
Hardware, broker authentication and the build need disposable guest validation.

[Upstream Linux setup](https://www.zigbee2mqtt.io/guide/installation/01_linux.html) ·
[Source](https://github.com/Koenkk/zigbee2mqtt/tree/11eb3b11ecf942e1668ffefa250dc039734e30c6) ·
[Node checksums](https://nodejs.org/dist/v24.23.0/SHASUMS256.txt)
