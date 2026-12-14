#!/usr/bin/python3 -I
"""Local transactional backend for the Intel NIC offload workaround. MIT."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

NET = Path("/sys/class/net")
STATE = Path("/var/lib/pxs-nic-offload")
UNITS = Path("/etc/systemd/system")
PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
# Same groups and order as rcastley's upstream service.
FEATURES = {"gso": "generic-segmentation-offload", "gro": "generic-receive-offload",
            "tso": "tcp-segmentation-offload", "tx": "tx-checksumming",
            "rx": "rx-checksumming", "rxvlan": "rx-vlan-offload",
            "txvlan": "tx-vlan-offload", "sg": "scatter-gather"}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def run(*args):
    p = subprocess.run(args, env={"PATH": PATH, "LC_ALL": "C"}, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=12, text=True)
    if args[:2] == ("systemctl", "show") and p.returncode == 4 and p.stdout.strip() == "not-found":
        return p.stdout
    require(not p.returncode, f"{args[0]} {args[1]} failed ({p.returncode}). Inspect local logs.")
    return p.stdout


def valid(name):
    return bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}", name))


def identify(name):
    require(valid(name), "Invalid interface name")
    device = NET / name / "device"
    driver = (device / "driver").resolve(strict=True).name
    pci = device.resolve(strict=True).name
    mac = (NET / name / "address").read_text().strip()
    require(driver in ("e1000e", "e1000") and (device / "vendor").read_text().strip() == "0x8086"
            and re.fullmatch("[a-f0-9]{4}:[a-f0-9]{2}:[a-f0-9]{2}\\.[0-7]", pci)
            and re.fullmatch("(?:[a-f0-9]{2}:){5}[a-f0-9]{2}", mac), "Expected Intel e1000e/e1000 PCI NIC")
    return dict(name=name, driver=driver, pci=pci, mac=mac)


def parse(text):
    flags = {}
    for line in text.splitlines():
        m = re.fullmatch(r"\s*([a-z0-9_-]+): (on|off)(?: \[(fixed|requested on|requested off)\])?", line)
        if m:
            flags[m[1]] = [m[2], m[3] or ""]
    require(flags and any(f in flags for f in FEATURES.values()), "Unrecognized ethtool -k output")
    return flags


def snapshot(name):
    return parse(run("ethtool", "-k", name))


def plan(flags):
    return [alias for alias, key in FEATURES.items()
            if key in flags and flags[key][0] == "on" and flags[key][1] != "fixed"]


def display(name):
    nic = identify(name)
    flags = snapshot(name)
    try:
        speed = int((NET / name / "speed").read_text())
    except (ValueError, OSError):
        speed = -1
    print(f"{name}  {nic['driver']}  PCI {nic['pci']}  {nic['mac']}  " +
          (f"{speed} Mbps" if speed > 0 else "speed unknown"))
    for alias, key in FEATURES.items():
        print(f"  {alias:<7} {' '.join(flags.get(key, ['unavailable'])).strip()}")
    print("  Would disable:", " ".join(plan(flags)) or "nothing")
    print("  Saved state:", "present" if (STATE / name).exists() else "none")


def unit_name(name):
    require(valid(name), "Unsafe service name")
    return f"pxs-nic-offload-{name}.service"


def unit_data(nic, flags):
    options = " ".join(f"{k} off" for k in plan(flags))
    name = nic["name"]
    return f"""[Unit]
Description=ProxmoxScripts Intel NIC offload workaround for {name}
After=network.target
ConditionPathExists=/sys/bus/pci/drivers/{nic['driver']}/{nic['pci']}/net/{name}

[Service]
Type=oneshot
ExecCondition=/usr/bin/grep -Fxq {nic['mac']} /sys/class/net/{name}/address
ExecStart=/usr/sbin/ethtool -K {name} {options}
RemainAfterExit=yes
NoNewPrivileges=yes
RestrictAddressFamilies=AF_UNIX AF_NETLINK AF_INET AF_INET6
CapabilityBoundingSet=CAP_NET_ADMIN

[Install]
WantedBy=multi-user.target
"""


def save(record):
    directory = STATE / record["nic"]["name"]
    tmp = directory / "pending"
    tmp.write_text(json.dumps(record))
    tmp.replace(directory / "state.json")


def private(directory):
    return (directory.resolve() == directory and directory.stat().st_uid == 0
            and not directory.stat().st_mode & 0o077)


def load(name):
    directory = STATE / name
    require(private(directory), "Unsafe recovery directory")
    record = json.loads((directory / "state.json").read_bytes())
    require(record["nic"]["name"] == name, "Wrong backup")
    return record


def set_flags(nic, pairs):
    require(identify(nic["name"]) == nic, "Device identity changed. No write attempted.")
    if pairs:
        run("ethtool", "-K", nic["name"], *(item for pair in pairs for item in pair))


def verify_off(name, targets):
    now = snapshot(name)
    require(all(now.get(FEATURES[k], [None])[0] == "off" for k in targets),
            "Not all requested features turned off")


def restore(record):
    nic = record["nic"]
    name = nic["name"]
    original = record["before"]
    require(identify(name) == nic, "Wrong device. Original state retained.")
    unit = UNITS / unit_name(name)
    if unit.exists() or unit.is_symlink():
        require(record["phase"] in ("enabling", "enabled") and not unit.is_symlink()
                and unit.read_text() == unit_data(nic, original), "Refusing to remove a foreign service")
        run("systemctl", "disable", "--now", unit.name)
        unit.unlink()
        run("systemctl", "daemon-reload")
    now = snapshot(name)
    # Only undo observed changes. Do not undo independent tuning made after the trial.
    after = record.get("after", now)
    touched = {key for key, value in original.items() if after.get(key) != value}
    # Restore groups first, then individual features affected by driver dependencies.
    set_flags(nic, [(alias, original[key][0]) for alias, key in FEATURES.items()
                    if key in touched and original[key][1] != "fixed" and now.get(key) != original[key]])
    prior = now
    now = snapshot(name)
    touched.update(key for key in original if now.get(key) != prior.get(key))
    set_flags(nic, [(key, note.split()[-1] if note.startswith("requested ") else value)
                    for key, (value, note) in original.items() if key in touched and note != "fixed"
                    and key not in FEATURES.values() and now.get(key) != original[key]])
    final = snapshot(name)
    require(all(final.get(key) == original[key] for key in touched),
            f"Restore incomplete. Retained {STATE / name}/state.json")
    directory = STATE / name
    for filename in ("rollback.py", "pending", "state.json"):
        (directory / filename).unlink(missing_ok=True)
    directory.rmdir()
    print(f"Restored the saved feature settings on {name}.")


def timeout(name, token):
    if (STATE / name / "state.json").is_file():
        record = load(name)
        if record["token"] == token and record["phase"] in ("trial", "enabling"):
            restore(record)


def rollback_timer(name, token):
    return "pxs-nic-revert-" + name + "-" + token


def trial(name, identity, expected):
    nic = identify(name)
    require(identity == (nic["driver"], nic["pci"], nic["mac"]), "Selection changed. Preview again.")
    for unit in (unit_name(name), f"disable-nic-offload-{name}.service"):
        path = UNITS / unit
        require(not os.path.lexists(path) and run("systemctl", "show", "-p", "LoadState",
                                                  "--value", unit).strip() == "not-found",
                f"Existing service {unit}. Resolve the conflict manually.")
    before = snapshot(name)
    targets = plan(before)
    require(targets and targets == expected, "Feature set changed. Preview again.")
    directory = STATE / name
    require(not os.path.lexists(directory), "Saved state exists. Use Restore before applying again.")
    directory.mkdir(mode=0o700)
    token = secrets.token_hex(8)
    timer = rollback_timer(name, token)
    record = dict(nic=nic, before=before, token=token, phase="trial")
    save(record)
    helper = directory / "rollback.py"
    helper.write_bytes(Path(__file__).read_bytes())
    try:
        run("systemd-run", "--quiet", "--collect", "--unit=" + timer, "--on-active=120s",
            "--timer-property=AccuracySec=1s", "/usr/bin/python3", "-I", str(helper),
            "--timeout", name, token)
        run("systemctl", "is-active", "--quiet", timer + ".timer")
        set_flags(nic, [(key, "off") for key in targets])
        verify_off(name, targets)
        record["after"] = snapshot(name)
        save(record)
    except BaseException:
        restore(record)
        cancel_timer(record)
        raise
    return record


def keep(record):
    nic = record["nic"]
    name = nic["name"]
    require(load(name) == record and identify(name) == nic, "Trial expired or identity changed")
    verify_off(name, plan(record["before"]))
    unit = UNITS / unit_name(name)
    record["phase"] = "enabling"
    save(record)
    with unit.open("x") as f:
        f.write(unit_data(nic, record["before"]))
    run("systemctl", "daemon-reload")
    run("systemctl", "enable", "--now", unit.name)
    run("systemctl", "is-enabled", "--quiet", unit.name)
    run("systemctl", "is-active", "--quiet", unit.name)
    verify_off(name, plan(record["before"]))
    record["phase"] = "enabled"
    save(record)
    print(f"Verified {name}. Enabled {unit.name} for future boots.")


def ask(text, seconds=75):
    require(sys.stdin.isatty() and sys.stdout.isatty(), "Use an interactive local console")
    try:
        result = subprocess.run(["/usr/bin/whiptail", "--title", "Intel NIC offloading", "--defaultno",
                                 "--yesno", text, "17", "76"], timeout=seconds)
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False


def lock():
    import fcntl
    STATE.mkdir(mode=0o700, exist_ok=True)
    require(private(STATE), "Unsafe state directory")
    handle = open(STATE / ".lock", "a")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def interactive(name, identity):
    require(valid(name), "Invalid name")
    info = identify(name)
    require(identity == (info["driver"], info["pci"], info["mac"]), "Selection changed")
    if (STATE / name).exists():
        if ask(f"Restore {name} to its saved settings and remove its ProxmoxScripts service?\n\n"
               "This can interrupt networking. Use a local or out-of-band console."):
            with lock():
                record = load(name)
                require(record["phase"] != "trial" or not timer_active(record),
                        "Trial still running. Wait for the rollback timer.")
                restore(record)
        return
    changes = plan(snapshot(name))
    if not changes:
        print(f"{name}: nothing adjustable to disable.")
        return
    if not ask(f"{name}   {info['driver']}   {info['mac']}   {info['pci']}\n\n"
               f"Test disabling: {' '.join(changes)}\n\n"
               "Host and guest networking may drop. CPU usage may increase.\n"
               "Use local or out-of-band access. Rollback is best effort.\n"
               "Begin a temporary trial?"):
        return
    with lock():
        record = trial(name, identity, changes)
    try:
        accepted = ask(f"Trial active on {name}. Check host and guest connectivity independently.\n\n"
                       "Keep these settings and enable them at boot?\n\n"
                       "No, ESC or 75 seconds without confirmation restores the saved settings.")
        with lock():
            require(load(name) == record, "Trial already ended")
            if accepted:
                require(timer_active(record), "Rollback timer expired")
                keep(record)
            else:
                restore(record)
    except BaseException:
        with lock():
            if (STATE / name / "state.json").is_file() and load(name)["token"] == record["token"]:
                restore(record)
        raise
    finally:
        if not (STATE / name / "state.json").exists() or record["phase"] == "enabled":
            cancel_timer(record)


def timer_active(record):
    try:
        run("systemctl", "is-active", "--quiet", rollback_timer(record["nic"]["name"], record["token"]) + ".timer")
        return True
    except RuntimeError:
        return False


def cancel_timer(record):
    if timer_active(record):
        run("systemctl", "stop", rollback_timer(record["nic"]["name"], record["token"]) + ".timer")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="only display local feature settings")
    mode.add_argument("--interface", help="interactive trial or restore for one Intel NIC")
    mode.add_argument("--list", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--select", nargs=4, help=argparse.SUPPRESS)
    mode.add_argument("--timeout", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    os.umask(0o077)
    require(os.geteuid() == 0 and Path("/usr/bin/pveversion").is_file()
            and Path("/run/systemd/system").is_dir(), "Run as root on the Proxmox VE node")
    require(Path("/usr/sbin/ethtool").is_file(), "Missing ethtool. No packages were installed.")
    if args.timeout:
        name, token = args.timeout
        require(valid(name) and re.fullmatch("[a-f0-9]{16}", token), "Invalid rollback request")
        with lock():
            timeout(name, token)
    elif args.interface:
        info = identify(args.interface)
        display(args.interface)
        interactive(args.interface, (info["driver"], info["pci"], info["mac"]))
    elif args.select:
        interactive(args.select[0], tuple(args.select[1:]))
    else:
        found = False
        for entry in sorted(NET.iterdir()):
            try:
                info = identify(entry.name)
            except (OSError, RuntimeError):
                continue
            found = True
            if args.list:
                print(info["name"], info["driver"], info["pci"], info["mac"])
            else:
                display(entry.name)
        require(found, "No supported Intel e1000e or e1000 PCI interface found. No changes.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, KeyboardInterrupt, subprocess.TimeoutExpired) as err:
        print(f"Stopped: {err}", file=sys.stderr)
        sys.exit(1)
