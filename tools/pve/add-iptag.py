#!/usr/bin/python3 -I
"""Local full IPv4 tags for running Proxmox containers and VMs."""
# Adapted from IP-Tag by MickLesk (Canbiz) and Desert_Gamer, MIT.
# Copyright (c) 2021-2026 community-scripts ORG
import argparse
from contextlib import contextmanager
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

STATE = Path("/var/lib/pxs-iptag")
UNITS = Path("/etc/systemd/system")
SERVICE = "pxs-iptag.service"
TIMER = "pxs-iptag.timer"
BRAND = "Dystem's Proxmox Scripts"
TITLE = "PVE LXC & VM IP Tags"
MAC = r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}"
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
       "NEWT_COLORS": "root=white,blue\nroottext=white,blue", "TERM": os.getenv("TERM", "xterm")}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*cmd, timeout=20):
    result = subprocess.run(cmd, env=ENV, stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=timeout, check=True)
    return result.stdout


def get(path):
    return json.loads(run("/usr/bin/pvesh", "get", path, "--output-format", "json"))


def macs(config):
    result = set()
    for key, value in config.items():
        if re.fullmatch(r"net[0-9]+", key):
            match = re.search(r"(?:^|,)[a-z0-9_-]+=(" + MAC + r")(?:,|$)", value.lower())
            if match:
                result.add(match[1])
    return sorted(result)


def addresses(interfaces, allowed):
    found = set()
    for row in interfaces:
        mac = row.get("hardware-address") or row.get("hwaddr") or ""
        if mac.lower() not in allowed:
            continue
        ips = [item["ip-address"] for item in row.get("ip-addresses", [])
               if item.get("ip-address-type") in ("ipv4", "inet")]
        if row.get("inet"):
            ips.append(row["inet"].split("/")[0])
        for value in ips:
            ip = ipaddress.IPv4Address(value)
            if not (ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
                    or ip.is_unspecified or ip.packed[0] == 0):
                found.add(ip)
    require(len(found) <= 16, "too many addresses")
    return [str(ip) for ip in sorted(found)]


def live_ips(path, kind, cfg, allowed):
    if kind == "lxc":
        interfaces = get(path + "/interfaces")
    else:
        if not re.search(r"(?:^|,)(?:enabled=)?1(?:,|$)", str(cfg.get("agent", ""))):
            return []
        interfaces = get(path + "/agent/network-get-interfaces")["result"]
    return addresses(interfaces, allowed)


def atomic(path, data, mode=0o600):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "new"
        staged.write_bytes(data)
        staged.chmod(mode)
        staged.replace(path)


def ownership(record, devices):
    if not os.path.lexists(record):
        return []
    require(stat.S_ISREG(record.lstat().st_mode), "unsafe tag record")
    saved = json.loads(record.read_bytes())
    owned = saved["owned"]
    require(isinstance(owned, list) and all(str(ipaddress.IPv4Address(ip)) == ip for ip in owned),
            "invalid tag record")
    return owned if saved["devices"] == devices else []


def update_tags(path, kind, vmid, action):
    record = STATE / f"{kind}-{vmid}.json"
    cfg = get(path + "/config")
    devices = macs(cfg)
    if cfg.get("lock") or cfg.get("template") or not devices:
        return "skipped (locked, template or no configured MAC)"
    old = ownership(record, devices)
    wanted = [] if action == "clean" else live_ips(path, kind, cfg, devices)
    if action != "clean" and not wanted:
        return "no live IPv4 on configured NICs, keeping tags"
    tags = [t for t in re.split(r"[;,\s]+", cfg.get("tags", "")) if t]
    require(all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+:-]*", t) for t in tags), "unexpected tag format")
    remove = [t for t in tags if t in old and t not in wanted]
    add = [ip for ip in wanted if ip not in tags]
    result = [t for t in tags if t not in remove] + add
    owned = [ip for ip in wanted if ip in old or ip in add]
    if action != "check":
        if add or remove:
            digest = cfg["digest"]
            require(re.fullmatch(r"[0-9a-f]{40}", digest), "missing config digest")
            args = ("--tags", ";".join(result)) if result else ("--delete", "tags")
            run("/usr/bin/pvesh", "set", path + "/config", "--digest", digest, *args)
        # Claim only successfully added tags. A lost record never authorizes deletion.
        if owned and owned != old:
            atomic(record, json.dumps({"devices": devices, "owned": owned}).encode())
        elif not owned and old:
            record.unlink()
    if add or remove:
        return " ".join(["+" + ip for ip in add] + ["-" + ip for ip in remove])
    return "unchanged " + " ".join(wanted)


def check(node, action="check"):
    require(action in ("check", "sync", "clean"), "invalid action")
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]*", node), "invalid node name")
    lines, errors = [], 0
    for kind, label in (("lxc", "LXC"), ("qemu", "VM")):
        path = f"/nodes/{node}/{kind}"
        try:
            guests = get(path)
            require(isinstance(guests, list), "invalid guest list")
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            lines.append(label + " list unavailable")
            errors += 1
            continue
        for guest in guests:
            vmid = str(guest["vmid"])
            if not re.fullmatch(r"[1-9][0-9]{2,8}", vmid) or guest.get("template"):
                continue
            if action != "clean" and guest.get("status") != "running":
                continue
            if action == "clean" and not (STATE / f"{kind}-{vmid}.json").is_file():
                continue
            try:
                message = update_tags(f"{path}/{vmid}", kind, vmid, action)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError,
                    subprocess.SubprocessError) as err:
                message = f"check failed ({type(err).__name__}), retry after checking guest and agent"
                errors += 1
            lines.append(f"{label} {vmid}  {message}")
    return "\n".join(lines) or "No eligible guests.", errors


@contextmanager
def locked():
    import fcntl
    STATE.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(STATE, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        require(private(STATE), "unsafe state directory")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def private(path):
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077


COLOR = "ffd700:000000"
PAIR = r"[0-9a-fA-F]{6}(?::[0-9a-fA-F]{6})?"


def style():
    data = get("/cluster/options")
    require(isinstance(data, dict), "Invalid datacenter options")
    value = data.get("tag-style", {})
    require(isinstance(value, dict), "Unsupported tag-style response")
    result = {}
    for key, item in value.items():
        if isinstance(item, bool):
            item = int(item)
        require(re.fullmatch(r"[a-z-]+", key) and isinstance(item, (int, str))
                and re.fullmatch(r"[a-zA-Z0-9_:.+;-]+", str(item)), "Unsupported tag style")
        result[key] = str(item)
    return result


def color_plan(current, tracked, wanted, used):
    colors = {}
    for pair in current.get("color-map", "").split(";"):
        if not pair:
            continue
        tag, _, value = pair.partition(":")
        require(tag and tag not in colors and re.fullmatch(PAIR, value), "Invalid color map")
        colors[tag] = value
    next_state = dict(tracked)
    for ip, previous in tracked.items():
        require(str(ipaddress.IPv4Address(ip)) == ip and
                (previous is None or re.fullmatch(PAIR, previous)), "Invalid saved color")
        if colors.get(ip) != COLOR:
            # Another administrator changed this entry. Do not undo their edit.
            next_state.pop(ip)
        elif ip not in used:
            if previous is None:
                del colors[ip]
            else:
                colors[ip] = previous
            next_state.pop(ip)
    for ip in sorted(wanted):
        if colors.get(ip) != COLOR:
            next_state[ip] = colors.get(ip)
            colors[ip] = COLOR
    updated = dict(current)
    if colors:
        updated["color-map"] = ";".join(f"{k}:{v}" for k, v in colors.items())
    else:
        updated.pop("color-map", None)
    return updated, next_state


def sync_colors(node):
    records = STATE / "colors.json"
    tracked = {}
    if os.path.lexists(records):
        require(stat.S_ISREG(records.lstat().st_mode), "Unsafe color state")
        tracked = json.loads(records.read_bytes())
        require(isinstance(tracked, dict), "Invalid color state")
    guests = json.loads(run("/usr/bin/pvesh", "get", "/cluster/resources", "--type", "vm",
                            "--output-format", "json"))
    require(isinstance(guests, list), "Invalid guest inventory")
    used, wanted = set(), set()
    for guest in guests:
        tags = set(re.split(r"[;,\s]+", guest.get("tags") or ""))
        used.update(tags)
        kind, vmid = guest["type"], str(guest["vmid"])
        if guest["node"] != node or kind not in ("lxc", "qemu") or not re.fullmatch(r"[1-9][0-9]{2,8}", vmid):
            continue
        file = STATE / f"{kind}-{vmid}.json"
        if file.is_file() and not file.is_symlink():
            for ip in json.loads(file.read_bytes())["owned"]:
                if ip in tags and str(ipaddress.IPv4Address(ip)) == ip:
                    wanted.add(ip)
    if not tracked and not wanted:
        return "No managed IP colors."
    before = style()
    after, saved = color_plan(before, tracked, wanted, used)
    if after != before:
        require(style() == before, "Tag settings changed. Retry on the next pass.")
        setting = ",".join(f"{k}={v}" for k, v in after.items())
        args = ("--tag-style", setting) if after else ("--delete", "tag-style")
        run("/usr/bin/pvesh", "set", "/cluster/options", *args)
        require(style() == after, "Could not confirm saved tag colors")
    if saved != tracked:
        atomic(records, json.dumps(saved).encode())
    return f"Yellow with black text verified for {len(wanted)} managed IPs."


def synchronize(node, action):
    if os.path.lexists(STATE):
        require(private(STATE), "unsafe state directory")
    if action == "check":
        return check(node)
    with locked():
        if action == "clean":
            require(not os.path.lexists(UNITS / TIMER), "Disable automatic sync first.")
        if action == "sync":
            require(not Path("/opt/iptag/iptag").exists(), "Resolve existing upstream IP-Tag installation first.")
        report, errors = check(node, action)
        try:
            report += "\n" + sync_colors(node)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
            report += "\nTag color sync failed. Check Datacenter options and quorum."
            errors += 1
        return report, errors


ORIGINAL = "cc15dec371aab8d1ff4065476e53a35d9ef31d387b3f25b4596848df771d6feb"


def units(payload=None):
    if payload is None:
        payload = Path(__file__).read_bytes()
    pin = hashlib.sha256(payload).hexdigest()
    script = STATE / "worker.py"
    service = f"""[Unit]
Description=ProxmoxScripts IPv4 guest tags
After=pve-cluster.service

[Service]
Type=oneshot
UMask=0077
ExecStartPre=/bin/sh -c 'echo "{pin}  {script}" | /usr/bin/sha256sum --check --status -'
ExecStart=/usr/bin/python3 -I {script} --sync
TimeoutStartSec=30min
"""
    timer = """[Unit]
Description=Refresh ProxmoxScripts IPv4 guest tags

[Timer]
OnActiveSec=10s
OnUnitInactiveSec=5min
AccuracySec=10s

[Install]
WantedBy=timers.target
"""
    return {script: payload, UNITS / SERVICE: service.encode(), UNITS / TIMER: timer.encode()}


def configure(enable):
    with locked():
        files = units()
        before = {}
        for path in files:
            if os.path.lexists(path):
                require(stat.S_ISREG(path.lstat().st_mode), "Unsafe installed path")
                before[path] = path.read_bytes()
        if before and before != files:
            old = before.get(STATE / "worker.py", b"")
            require(hashlib.sha256(old).hexdigest() == ORIGINAL and before == units(old),
                    "Unexpected installed worker or unit files. No changes.")
        if enable:
            require(not Path("/opt/iptag/iptag").exists(), "Resolve existing upstream IP-Tag installation first.")
            created = []
            try:
                for path, data in files.items():
                    if before.get(path) != data:
                        atomic(path, data, 0o600 if path.parent == STATE else 0o644)
                        created.append(path)
                run("systemctl", "daemon-reload")
                run("systemctl", "enable", "--now", TIMER)
            except BaseException:
                if UNITS / TIMER in created:
                    try:
                        run("systemctl", "disable", "--now", TIMER)
                    except (OSError, subprocess.SubprocessError):
                        pass
                for path in created:
                    if path in before:
                        atomic(path, before[path], 0o600 if path.parent == STATE else 0o644)
                    else:
                        path.unlink(missing_ok=True)
                run("systemctl", "daemon-reload")
                raise
        else:
            require((UNITS / TIMER).is_file(), "No managed timer installed.")
            run("systemctl", "disable", "--now", TIMER)
            for path in files:
                path.unlink(missing_ok=True)
            run("systemctl", "daemon-reload")


def dialog(*args):
    result = subprocess.run(["/usr/bin/whiptail", "--backtitle", BRAND, "--title", TITLE,
                             "--clear", *args], text=True, stderr=subprocess.PIPE, env=ENV)
    if result.returncode == 1 or (result.returncode == 255 and not result.stderr):
        return None
    require(result.returncode == 0, "dialog failed")
    return result.stderr


def menu(node):
    require(sys.stdin.isatty() and sys.stdout.isatty(), "Interactive terminal required")
    while True:
        choice = dialog("--cancel-button", "Exit", "--menu",
                        "Full IPv4 tags on local guests. VMs need a working QEMU guest agent.",
                        "16", "66", "5", "1", "Preview changes (read only)", "2", "Sync once",
                        "3", "Enable / upgrade 5-minute sync and IP colors", "4", "Disable automatic sync",
                        "5", "Remove managed tags after disabling")
        if choice is None:
            return
        require(choice in ("1", "2", "3", "4", "5"), "invalid menu choice")
        if choice in ("1", "2", "3"):
            preview, errors = synchronize(node, "check")
            shown = dialog("--scrolltext", "--msgbox", "Preview only. + add, - remove\n\n" + preview, "19", "72")
            if choice == "1" or shown is None:
                continue
        prompt = {"2": "Sync once and set IP tags to yellow with black text datacenter-wide?",
                  "3": "Enable or upgrade 5-minute tagging? Managed IPs will use yellow with black text across the datacenter.",
                  "4": "Remove the timer and worker? Existing tags will remain.",
                  "5": "Remove recorded tags, including stopped guests, and retire unused IP colors?"}[choice]
        if dialog("--defaultno", "--yesno", prompt + "\n\nIPs are visible to users who can see tags.",
                  "12", "64") is None:
            continue
        if choice in ("3", "4"):
            configure(choice == "3")
            message = "Timer removed. Existing IP tags and colors remain."
            if choice == "3":
                message = "Automatic sync enabled."
                try:
                    with locked():
                        message += "\n" + sync_colors(node)
                except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
                    message += "\nColor refresh deferred. Check the next timer pass."
        else:
            message, errors = synchronize(node, "sync" if choice == "2" else "clean")
        dialog("--scrolltext", "--msgbox", "Result\n\n" + message, "19", "72")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="preview only (default)")
    mode.add_argument("--menu", action="store_true", help="interactive setup")
    mode.add_argument("--sync", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    require(os.geteuid() == 0 and Path("/usr/bin/pveversion").is_file(), "Run as root on Proxmox VE")
    os.umask(0o077)
    node = os.uname().nodename.split(".")[0]
    if args.menu:
        return menu(node)
    report, errors = synchronize(node, "sync" if args.sync else "check")
    print(report if not args.sync else f"IP tag pass finished with {errors} errors")
    return int(bool(errors))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError, KeyboardInterrupt) as err:
        sys.exit("IP tags stopped: " + (str(err) if isinstance(err, RuntimeError) else type(err).__name__))
