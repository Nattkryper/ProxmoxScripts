"""Interactive runtime changes for the NIC selected by nic-offload.sh."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

TARGETS = ("tcp-segmentation-offload", "generic-segmentation-offload",
           "generic-receive-offload", "large-receive-offload")
NAME = r"[a-z0-9][a-z0-9_-]*"
VALUE = r"(?:on|off)(?: \[(?:fixed|requested (?:on|off))\])?"
STORE = Path("/run/proxmoxscripts-nic")
NET = Path("/sys/class/net")


class Failure(Exception):
    pass


def parse_report(report, iface):
    lines = report.splitlines()
    if not lines or lines[0] != f"Features for {iface}:":
        raise Failure("Unexpected ethtool header.")
    states = {}
    for line in lines[1:]:
        match = re.fullmatch(rf"\s*({NAME}): ({VALUE})", line)
        if not match or match[1] in states:
            raise Failure("Unsupported or ambiguous ethtool report.")
        states[match[1]] = match[2]
    if not states:
        raise Failure("Empty feature report.")
    return states


def identity(iface):
    device = NET / iface
    return [str((device / "device").resolve(strict=True)),
            (device / "ifindex").read_text().strip(),
            (device / "address").read_text().strip()]


class Driver:
    def __init__(self, iface):
        self.iface = iface
        self.device = identity(iface)
        self.tool = shutil.which("ethtool", path="/usr/sbin:/usr/bin:/sbin:/bin")
        if not self.tool:
            raise Failure("Install ethtool before using runtime mode.")

    def run(self, *args):
        if identity(self.iface) != self.device:
            raise Failure("Selected interface identity changed.")
        return subprocess.run([self.tool, *args], env={"LC_ALL": "C"}, text=True,
                              stdout=subprocess.PIPE, timeout=15)

    def read(self):
        result = self.run("-k", self.iface)
        if result.returncode:
            raise Failure("Could not verify driver state.")
        return parse_report(result.stdout, self.iface)

    def write(self, changes):
        args = [item for pair in changes.items() for item in pair]
        return self.run("-K", self.iface, *args).returncode


def differences(before, after):
    return [f"{key}: {before.get(key, 'absent')} -> {after.get(key, 'absent')}"
            for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]


def restore_plan(current, original):
    if current.keys() != original.keys():
        raise Failure("Driver feature inventory changed. Inspect the saved snapshot.")
    changes = {}
    for key, value in original.items():
        if current[key] != value and "[fixed]" not in current[key]:
            changes[key] = (value.split()[-1].rstrip("]") if "[requested " in value
                            else value.split()[0])
    return changes


def attempt(driver, changes):
    try:
        status = driver.write(changes)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Write failed: {error}", file=sys.stderr)
        status = 1
    return status, driver.read()


def recover(driver, current, original):
    changes = restore_plan(current, original)
    if changes:
        _, current = attempt(driver, changes)
    mismatch = differences(original, current)
    if mismatch:
        raise Failure("Restore incomplete. Snapshot retained. Observed differences:\n" +
                      "\n".join(mismatch))
    print("Restoration verified against the full original report.")


def confirm(action, iface, changes):
    print(f"Runtime {action} on {iface}. Requested feature settings:")
    for key, value in changes.items():
        print(f"  {key} {value}")
    print("Management access may drop. Use a local or out-of-band console. "
          "Driver dependencies can change other flags. A failed apply attempts restoration.")
    return input(f"Type '{action} {iface}' to proceed: ") == f"{action} {iface}"


def workflow(driver, action, snapshot, ask=confirm):
    current = driver.read()
    iface = driver.iface
    if action == "restore":
        saved = json.loads(snapshot.read_text())
        if not isinstance(saved, dict) or saved.get("device") != driver.device:
            raise Failure("Snapshot identity differs from the selected device.")
        original = saved.get("original")
        if not isinstance(original, dict) or not original or not all(
                re.fullmatch(NAME, k) and isinstance(v, str) and re.fullmatch(VALUE, v)
                for k, v in original.items()):
            raise Failure("Invalid snapshot.")
        changes = restore_plan(current, original)
        print("Differences from snapshot (original -> current):")
        print("\n".join(differences(original, current)) or "None")
        if not ask(action, iface, changes):
            return
        if driver.read() != current:
            raise Failure("Features changed during confirmation. Retry restore.")
        recover(driver, current, original)
        snapshot.unlink()
        return

    if snapshot.exists():
        raise Failure("Existing snapshot. Inspect and restore before another apply.")
    changes = {key: "off" for key in TARGETS if current.get(key) == "on"}
    if not changes:
        print("No active changeable target features.")
        return
    if not ask(action, iface, changes):
        return
    if driver.read() != current:
        raise Failure("Features changed during confirmation. Retry apply.")
    # Publish a complete snapshot before sending the first write.
    temporary = snapshot.with_suffix(".tmp")
    with temporary.open("w") as stream:
        json.dump({"device": driver.device, "original": current}, stream, indent=2)
    temporary.replace(snapshot)
    status, observed = attempt(driver, changes)
    print("Observed changes:\n" + ("\n".join(differences(current, observed)) or "None"))
    expected = {**current, **changes}
    if "tcp-segmentation-offload" in changes:
        for key in ("tx-tcp-segmentation", "tx-tcp-ecn-segmentation",
                    "tx-tcp-mangleid-segmentation", "tx-tcp6-segmentation"):
            if current.get(key) == "on" and observed.get(key) in ("off", "off [requested on]"):
                expected[key] = observed[key]
    if status or observed != expected:
        print("Driver refused the request or changed additional state. Attempting restore.")
        recover(driver, observed, current)
        snapshot.unlink()
        raise Failure("Apply failed. Original state verified.")
    print(f"Apply verified. Restore snapshot: {snapshot}")


def main(args):
    if len(args) != 2 or args[0] not in ("apply", "restore") or not re.fullmatch(
            r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}", args[1]):
        raise Failure("Invalid action or interface.")
    if os.geteuid() != 0 or not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise Failure("Runtime changes require root and an interactive terminal.")
    driver = Driver(args[1])
    os.umask(0o077)
    STORE.mkdir(mode=0o700, exist_ok=True)
    info = STORE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o077:
        raise Failure("Unsafe snapshot directory.")
    with (STORE / (driver.iface + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        workflow(driver, args[0], STORE / (driver.iface + ".json"))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (Failure, OSError, ValueError, EOFError, KeyboardInterrupt, subprocess.TimeoutExpired) as exc:
        sys.exit(f"NIC runtime operation stopped: {exc}. Inspect {STORE} before retrying.")
