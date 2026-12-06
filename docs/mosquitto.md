# Experimental Mosquitto LXC

Copy the reviewed [lxc/mosquitto.sh](../lxc/mosquitto.sh) to the Proxmox node. The file includes discovery, validation and the guest setup. It needs Bash, Whiptail, jq, the system timezone database and the standard PVE 9 tools on the host. There are no runtime helper downloads. The repository menu also offers **mosquitto**.

```bash
bash ./mosquitto.sh                 # Dry run in an interactive terminal
bash ./mosquitto.sh --apply         # As root, review and explicitly choose Yes
bash -c "$(cat ./mosquitto.sh)" mosquitto.sh --dry-run
```

Select a trusted Debian 12 or 13 standard systemd template, active root storage, an isolated LAN bridge and an unused cluster guest ID. Defaults are 2 cores, 1024 MiB, 8 GiB, DHCP and UTC. Advanced mode supports static IPv4, gateway, VLAN and timezone. For DHCP reserve a stable address for clients. Verify static address availability yourself. Allow guest DNS and access to its official signed Debian package sources. The guest installs the repository candidates for mosquitto, mosquitto-clients, openssl and ca-certificates, without pinning a version. Inspect installed versions with `dpkg-query -W mosquitto mosquitto-clients openssl ca-certificates` inside the guest.

## Network and client setup

On install the guest checks that the service is active, that anonymous MQTT is refused and that an authenticated QoS 1 loopback publish is acknowledged. Check the guest address in the PVE console or with `pct exec ID -- ip -4 -brief address show dev eth0`. The separate client test below checks the LAN path.

The broker listens on **all guest IPv4 interfaces on TCP 1883**. Choose a trusted, isolated segment before confirming. Restrict inbound access to approved client addresses using the existing firewall. The vNIC requests firewall filtering. Effective rules depend on your PVE configuration. The installer creates no firewall rules. Avoid WAN forwarding. MQTT usernames, passwords and messages travel in cleartext on 1883. Use TLS with a server certificate validated by clients before connecting across shared, routed untrusted or public networks. Close the plaintext listener when enabling TLS.

Inside the new guest, the installer generates a random password for `mqtt-client`. The broker reads its hash from `/etc/mosquitto/passwd`. The plaintext client configuration is accessible to root at `/root/mqtt-client.conf`. Use a protected file transfer to provision a dedicated test client. On a Unix client with Debian mosquitto-clients, make a private directory and install the transferred file into its two client profiles. The source below is the privately transferred copy. Choose a fresh profile directory.

```bash
umask 077
export XDG_CONFIG_HOME="$(mktemp -d)"
install -m 600 /secure/path/mqtt-client.conf "$XDG_CONFIG_HOME/mosquitto_pub"
install -m 600 /secure/path/mqtt-client.conf "$XDG_CONFIG_HOME/mosquitto_sub"
# Set BROKER to the new guest address on your trusted test LAN.
mosquitto_sub -h "$BROKER" -t lab/check -q 1 -C 1 -W 15 &
subscriber=$!
mosquitto_pub -h "$BROKER" -t lab/check -q 1 -m hello -r
wait "$subscriber"
mosquitto_pub -h "$BROKER" -t lab/check -q 1 -n -r
```

Keep plaintext profiles out of shell arguments, terminal output, transcripts, source control and shared backups. Remove temporary copies after use. This initial account has full topic access. Before adding other devices, provision separate accounts and topic ACLs. Existing clients require no changes for this test.

## Partial failure and recovery

The executor rechecks the ID, disk space, storage, template and bridge after confirmation. A failed create stops execution immediately. Check the PVE task log and identify any partial allocation. After a successful create, a later failure leaves the guest for inspection. No automatic cleanup or in-place retry runs. Verify the node, guest ID and creation task before acting.

Use `pct status ID` and `pct config ID` on the node. Within this guest, inspect `systemctl status mosquitto`, `journalctl -u mosquitto` and `/var/log/mosquitto/mosquitto.log`; check DNS, signed APT sources, permissions and free disk. The package service is masked during installation. Only unmask and start it after verifying the listener configuration and password file. Rotate the initial credential interactively with `mosquitto_passwd /etc/mosquitto/passwd mqtt-client` inside the guest, reload the broker and replace protected client profiles if the plaintext copy was lost. For a clean retry, retain the partial CT and select a new ID and address. Back up data and verify ownership before manually removing a failed guest.

## Comparison with Community Scripts

The corresponding Community Scripts **MQTT** installer defaults to Debian 13, an unprivileged guest, 1 core, 512 MiB and 2 GiB. Its host entry loads the Community Scripts engine. The guest installs broker and client packages from the upstream Mosquitto APT repository, configures persistence and a TCP 1883 listener, and points to a password file without creating the account in that guest script. Neither application source configures TLS or runs an MQTT publish/subscribe smoke test. [Pinned host source](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/ct/mqtt.sh) · [Pinned guest source](https://github.com/community-scripts/ProxmoxVE/blob/1a48053921a5b4763bbeef7bae2fe0db9f2bd5cf/install/mqtt-install.sh)

Community Scripts' engine checks guest connectivity before setup and the MQTT host script prints the discovered address. This installer relies on APT to check access to the intended package sources and leaves the LAN path for the operator's test. Automatic guest address reporting and a dedicated update command are absent. Update packages within the guest through Debian APT. The default allocations remain the project's original settings and can be lowered in Advanced mode. Debian's packaged persistence settings remain in effect, and the explicit IPv4 listener and generated credential make first login independent of manual broker configuration. TLS and access restrictions remain operator-managed. [Pinned engine source](https://github.com/community-scripts/core/blob/a33980b27c717cfdb3d25ad75568ed603e3f31b9/pve/backend.func)

## Validation

The standalone entry points and guest setup are covered by mocked tests. An earlier Debian 13 Mosquitto 2.0.21 loopback test verified real broker authentication and publish/subscribe using the same listener and password-file settings. A live PVE install, Debian 12 guest startup, bridge filtering and LAN reachability still need validation.
