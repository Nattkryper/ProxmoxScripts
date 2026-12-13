"""Verify a downloaded release kit before invoking the bundled Proxmox entry."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

PROJECT = "Nattkryper/ProxmoxScripts"
NAMESPACE = "proxmoxscripts-release"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unpack(data, candidate, root):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for member in archive:
            name = member.name
            require(member.isfile() and not member.linkname and name not in files
                    and re.fullmatch(r"[A-Za-z0-9_./-]+", name)
                    and not set(name.split("/")) & {"", ".", ".."}, "Unsafe archive entry")
            files[name] = archive.extractfile(member).read()
    sums = files.pop("SHA256SUMS")
    require(digest(sums) == candidate, "Wrong file inventory")
    expected = "".join(f"{digest(files[name])}  {name}\n" for name in sorted(files))
    require(expected.encode() == sums, "Unexpected or modified files")
    files["SHA256SUMS"] = sums
    for name, content in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(content)
    return [row.split("\t")[0] for row in files["policy/applications.tsv"].decode().splitlines()]


def verify(kit, trusted, version, manifest_sha, work):
    raw = (kit / "manifest.json").read_bytes()
    require(digest(raw) == manifest_sha, "Wrong manifest")
    subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(trusted),
                    "-I", PROJECT, "-n", NAMESPACE, "-s", str(kit / "manifest.json.sig")],
                   input=raw, check=True)
    meta = json.loads(raw)
    require(meta["project"] == PROJECT and meta["version"] == version, "Wrong project or version")
    require(meta["channel"] == "install-tested" and meta["authorization"] == "requires detached owner signature",
            "Expected an install-tested release")
    archive = (kit / "bundle.tar").read_bytes()
    require(digest(archive) == meta["bundle_sha256"], "Wrong archive")
    apps = unpack(archive, meta["candidate_id"], work)
    require(apps == meta["apps"], "Wrong application selection")
    return meta["candidate_id"], apps


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("signers", type=Path)
    parser.add_argument("version")
    parser.add_argument("manifest_sha256")
    parser.add_argument("mode", nargs="?", default="verify")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir="/tmp") as temp:
        work = Path(temp)
        identity, apps = verify(args.directory, args.signers, args.version, args.manifest_sha256, work)
        command = ["/bin/bash", "-p", "pilot.sh", identity]
        subprocess.run(command + ["verify"], check=True, cwd=work)
        mode = args.mode
        if mode == "verify":
            return
        if mode == "list":
            print(*apps, sep="\n")
            return
        require(os.geteuid() == 0 and sys.stdin.isatty(), "Interactive root terminal required")
        if mode == "menu":
            for i, app in enumerate(apps, 1):
                print(f"{i}. {app}")
            entry = input("Choose an application or press Enter to cancel: ").strip()
            if not entry:
                return
            require(entry in {str(i) for i in range(1, len(apps) + 1)}, "Invalid choice")
            mode = apps[int(entry) - 1]
        require(mode in apps, "Unknown application")
        if input(f"Start {mode} on this Proxmox node? [y/N] ").lower() == "y":
            os.umask(0o022)
            subprocess.run(command + [mode], check=True, cwd=work)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, tarfile.TarError) as error:
        sys.exit(f"Stopped: {error}")
