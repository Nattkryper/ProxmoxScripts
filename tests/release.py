"""Validate the v0.1.0 release kit and negative controls, without invoking an installer."""
from pathlib import Path
import io
import json
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bundle
import verify_release as vr


def reject(func, *args):
    try:
        func(*args)
    except (ValueError, subprocess.CalledProcessError):
        return
    raise RuntimeError("Bad input accepted")


def check(kit, signed):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        output, sha, identity = bundle.build(folder)
        raw = (kit / "manifest.json").read_bytes()
        meta = json.loads(raw)
        assert sha == meta["bundle_sha256"] and identity == meta["candidate_id"]
        for path, digest in meta["sha256"].items():
            assert vr.digest((ROOT / path).read_bytes()) == digest
        data = output.read_bytes()
        assert vr.unpack(data, identity, folder / "contents") == meta["apps"]
        reject(vr.unpack, data, "0" * 64, folder / "bad")
        for name, kind in [("../outside", tarfile.REGTYPE), ("/absolute", tarfile.REGTYPE),
                           ("symlink", tarfile.SYMTYPE), ("hardlink", tarfile.LNKTYPE),
                           ("fifo", tarfile.FIFOTYPE), ("duplicate", tarfile.REGTYPE)]:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as archive:
                entry = tarfile.TarInfo(name)
                entry.type = kind
                archive.addfile(entry)
                if name == "duplicate":
                    archive.addfile(entry)
            reject(vr.unpack, buf.getvalue(), identity, folder / "bad")
        print("PASS archive rebuild, evidence, inventory, links, traversal, duplicates and special files")
        if not signed:
            return
        copy = folder / "download"
        shutil.copytree(kit, copy)
        assert (copy / "bundle.tar").read_bytes() == data
        args = [copy, kit / "allowed_signers", "v0.1.0", vr.digest(raw), folder / "verified"]
        assert vr.verify(*args) == (identity, meta["apps"])
        reject(vr.verify, *args[:2], "v0.1.1", *args[3:])
        (copy / "bundle.tar").write_bytes(data + b"x")
        reject(vr.verify, *args)
        (copy / "bundle.tar").write_bytes(data)
        changed = raw + b" "
        (copy / "manifest.json").write_bytes(changed)
        reject(vr.verify, *args)
        reject(vr.verify, *args[:3], vr.digest(changed), args[4])
        (copy / "manifest.json").write_bytes(raw)
        (copy / "manifest.json.sig").write_bytes(b"bad")
        reject(vr.verify, *args)
        print("PASS signature, version binding, damaged payload, manifest and signature rejection")


if __name__ == "__main__":
    check(ROOT / "release/v0.1.0", sys.argv[1:] != ["--before-signing"])
