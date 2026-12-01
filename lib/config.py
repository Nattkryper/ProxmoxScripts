"""Parse read-only Proxmox API results and validate an LXC plan."""
import ipaddress
import json
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
TEMPLATE = rf"{NAME}:vztmpl/debian-(?:12|13)-[A-Za-z0-9_.+-]+\.tar\.(?:zst|gz|xz)"
HOST_LABEL = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"


def integer(value, low, high, label):
    if not re.fullmatch(r"[1-9][0-9]{0,8}", str(value)) or not low <= int(value) <= high:
        raise ValueError(f"{label} must be an integer from {low} to {high}.")
    return int(value)


def validate(args):
    vmid, hostname, cores, memory, disk, bridge, ip, gateway, vlan, zone, storage, template = args
    integer(vmid, 100, 999999999, "Guest ID")
    integer(cores, 1, 128, "CPU cores")
    integer(memory, 128, 1048576, "Memory in MiB")
    integer(disk, 1, 65536, "Disk in GiB")
    if len(hostname) > 253 or any(not re.fullmatch(HOST_LABEL, label) for label in hostname.split(".")):
        raise ValueError("Enter a valid DNS hostname.")
    if not re.fullmatch(NAME, bridge) or not re.fullmatch(NAME, storage):
        raise ValueError("Enter a valid bridge and storage identifier.")
    if not re.fullmatch(TEMPLATE, template):
        raise ValueError("Choose a Debian 12 or 13 LXC template.")
    if vlan:
        integer(vlan, 1, 4094, "VLAN")
    if ip == "dhcp":
        if gateway:
            raise ValueError("Leave the gateway empty for DHCP.")
    else:
        try:
            if not re.fullmatch(r"[0-9.]+/[0-9]{1,2}", ip):
                raise ValueError
            interface = ipaddress.IPv4Interface(ip)
            router = ipaddress.IPv4Address(gateway) if gateway else None
        except ValueError:
            raise ValueError("Enter an IPv4 address in CIDR notation and an optional IPv4 gateway.") from None
        network = interface.network
        if (interface.ip.is_unspecified or interface.ip.is_multicast or interface.ip.is_loopback
                or (network.prefixlen < 31 and interface.ip in (network.network_address, network.broadcast_address))):
            raise ValueError("Enter a usable guest IPv4 address.")
        if router is not None and (router not in network or router == interface.ip
                                   or router.is_unspecified or router.is_multicast or router.is_loopback
                                   or (network.prefixlen < 31 and router in (network.network_address, network.broadcast_address))):
            raise ValueError("The gateway must be a different usable address on the guest subnet.")
    try:
        if not re.fullmatch(r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*", zone):
            raise ValueError
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Enter an installed IANA timezone, such as Etc/UTC.") from None


def discover(kind, data):
    if kind == "id":
        print(integer(data, 100, 999999999, "Guest ID"))
        return
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise ValueError("Expected a list of Proxmox API records.")
    values = set()
    for row in data:
        if kind in ("rootdir", "vztmpl"):
            name = row.get("storage", "")
            if row.get("active") == 1 and row.get("enabled") == 1 and kind in row.get("content", "").split(","):
                if re.fullmatch(NAME, name):
                    if kind == "vztmpl":
                        values.add(name)
                    else:
                        free = row["avail"]
                        if not re.fullmatch(r"0|[1-9][0-9]{0,18}", str(free)) or int(free) >= 2**63:
                            raise ValueError("Invalid available storage capacity.")
                        values.add(f"{name} {int(free)}")
        elif kind == "bridge":
            name = row.get("iface", "")
            if row.get("active") == 1 and row.get("type") in ("bridge", "OVSBridge") and re.fullmatch(NAME, name):
                values.add(name)
        elif kind == "template":
            name = row.get("volid", "")
            if re.fullmatch(TEMPLATE, name):
                values.add(name)
    for value in sorted(values):
        print(value)


def main():
    kind, *args = sys.argv[1:]
    try:
        if kind == "validate":
            validate(args)
        else:
            discover(kind, json.load(sys.stdin))
    except (TypeError, ValueError, KeyError):
        if kind != "validate":
            print(f"[ERROR] Invalid response while discovering {kind}.", file=sys.stderr)
            return 1
        raise
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        sys.exit(1)
