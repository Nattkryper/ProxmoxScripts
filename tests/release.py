"""Validate all signed release kits and negative controls, without invoking an installer."""
from pathlib import Path
import io
import json
import shutil
import subprocess
import sys
from unittest.mock import patch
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
        # Reproduce the historical release from its own source, independently of
        # the current lab registry. Never execute files from the extracted tree.
        ref = {"v0.1.0": "0e13c45cd3ba7786d5ebb8473b50978a8dcda3a3",
               "v0.2.0": "335d3b63c725c4e3e1ee8f32d44546049624540d",
               "v0.3.0": "7eacd28844bfac77813c3a0676c95e09b54ac56e",
               "v0.4.0": "03a58798d9cc7afe526c58ace9582e1f7419a3f3",
               "v0.5.0": "89f9a6b5de2bf3e11e98bf18500a4a5c219da0d6",
               "v0.6.0": "bb57fd711775718dd2c30b013e8cee1eb65e17f2",
               "v0.7.0": "90d6901f4fe01711aba663243ce95158ea59236b",
               "v0.7.1": "86530983827d3582544bb1e38917dfd856d18aa7",
               "v0.8.0": "b7deb6838fbe9ad05007dffa3cb64409eb989b16",
               "v0.8.1": "9402aa032257f55926627e4ce47e14636c82cd2e"}[kit.name]
        added = bundle.ADDED.copy()
        if kit.name in ("v0.1.0", "v0.2.0"):
            added -= {"updates/guest.py"}
        if kit.name == "v0.1.0":
            added -= {"upstream/four-lxcs.json"}
        source = folder / "source"
        source.mkdir()
        tree = subprocess.check_output(["git", "archive", ref], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(tree)) as archive:
            archive.extractall(source, filter="data")
        with patch.object(bundle, "ROOT", source), patch.object(
                bundle, "ADDED", added):
            output, sha, identity = bundle.build(folder)
        raw = (kit / "manifest.json").read_bytes()
        meta = json.loads(raw)
        assert meta["source_commit"] == ref and meta["version"] == kit.name
        assert (kit / "allowed_signers").read_bytes() == (ROOT / "release/v0.1.0/allowed_signers").read_bytes()
        assert (kit / "bundle.tar").read_bytes() == output.read_bytes()
        assert sha == meta["bundle_sha256"] and identity == meta["candidate_id"]
        for path, digest in meta["sha256"].items():
            assert vr.digest(((ROOT if path == "tools/verify_release.py" else source) / path).read_bytes()) == digest
        data = output.read_bytes()
        assert vr.unpack(data, identity, folder / "contents") == meta["apps"]
        if kit.name in ("v0.7.1", "v0.8.0", "v0.8.1"):
            for app in ("zigbee2mqtt", "nginxproxymanager"):
                path = f"install/{app}-install.sh"
                assert vr.digest((folder / "contents" / path).read_bytes()) == meta["sha256"][path]
        if kit.name in ("v0.6.0", "v0.7.0", "v0.7.1", "v0.8.0", "v0.8.1"):
            assert len(meta["apps"]) == 11 and meta["apps"][-1] == "add-iptag"
            for path in ("tools/pve/add-iptag.sh", "tools/pve/add-iptag.py"):
                assert vr.digest((folder / "contents" / path).read_bytes()) == meta["sha256"][path]
        if kit.name in ("v0.5.0", "v0.6.0", "v0.7.0", "v0.7.1", "v0.8.0", "v0.8.1"):
            payload = folder / "contents"
            assert vr.digest((payload / "updates/guest.py").read_bytes()) == meta["sha256"]["updates/guest.py"]
            assert '--latest "$@"' in (payload / "updates/guest.py").read_text(encoding="utf8")
            assert '"$guest_menu" --provision' in (payload / "vendor/core/lxc/install.func").read_text(encoding="utf8")
            assert (payload / "vm/docker-vm.sh").read_text(encoding="utf8").count("$GUEST_MENU:/root/pxs-menu.py") == 2
            assert "/root/pxs-menu.py --provision" in (payload / "install/docker-guest.sh").read_text(encoding="utf8")
            assert '--latest --haos "$VMID" "$MAC"' in (payload / "vm/haos-vm.sh").read_text(encoding="utf8")
            print("PASS signed inventory pins and default updater routes for LXC, Docker and HAOS")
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
        args = [copy, kit / "allowed_signers", kit.name, vr.digest(raw), folder / "verified"]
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


def check_catalog(kit):
    raw = (kit / "updates.json").read_bytes()
    assert json.loads(raw) == {"project": vr.PROJECT, "release": kit.name, "transitions": []}
    cmd = ["ssh-keygen", "-Y", "verify", "-f", str(kit / "allowed_signers"),
           "-I", vr.PROJECT, "-n", "proxmoxscripts-updates-v1", "-s", str(kit / "updates.json.sig")]
    def verify(data):
        subprocess.run(cmd, input=data, check=True, capture_output=True)
    verify(raw)
    reject(verify, raw + b" ")
    cmd[-3] = vr.NAMESPACE
    reject(verify, raw)
    print("PASS empty update catalog, modified catalog and cross-namespace rejection")


if __name__ == "__main__":
    check(ROOT / "release/v0.1.0", True)
    check(ROOT / "release/v0.2.0", True)
    check(ROOT / "release/v0.3.0", True)
    check_catalog(ROOT / "release/v0.3.0")
    check(ROOT / "release/v0.4.0", True)
    check_catalog(ROOT / "release/v0.4.0")
    check(ROOT / "release/v0.5.0", True)
    check_catalog(ROOT / "release/v0.5.0")
    check(ROOT / "release/v0.6.0", True)
    check_catalog(ROOT / "release/v0.6.0")
    check(ROOT / "release/v0.7.0", True)
    check_catalog(ROOT / "release/v0.7.0")
    check(ROOT / "release/v0.7.1", True)
    check_catalog(ROOT / "release/v0.7.1")
    check(ROOT / "release/v0.8.0", True)
    check_catalog(ROOT / "release/v0.8.0")
    check(ROOT / "release/v0.8.1", sys.argv[1:] != ["--before-signing"])
    if sys.argv[1:] != ["--before-signing"]:
        check_catalog(ROOT / "release/v0.8.1")
