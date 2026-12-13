"""Offline lab controls. No network, real service, or installer invocation."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "updates"))
import vaultwarden as vw


class Lab(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.app = self.root / "app"
        self.work = self.root / "work"
        self.unit = self.root / "unit"
        self.unit.write_text("fixture")
        self.patch("APP", self.app)
        self.patch("UNIT", self.unit)
        for path in (self.app, self.work):
            (path / vw.WEB).mkdir(parents=True)
        (self.app / "bin").mkdir()
        (self.app / "data").mkdir()
        (self.app / vw.BIN).write_text("original")
        (self.app / ".env").write_text("private fixture")
        (self.work / "vaultwarden").write_text("replacement")
        db = sqlite3.connect(self.app / vw.DB)
        db.execute("CREATE TABLE fixture (id INTEGER)")
        db.close()
        self.run = self.patch("run")
        self.service = self.patch("service")
        self.health = self.patch("healthy")
        self.target = ("1.37.6", "2026.10.1")
        self.patch("installed").return_value = self.target

    def patch(self, name, *values):
        p = patch.object(vw, name, *values)
        self.addCleanup(p.stop)
        return p.start()

    def test_check_no_change_and_cancellation(self):
        from argparse import Namespace
        opts = Namespace(approved=None, check=True)
        self.patch("layout")
        stage = self.patch("stage")
        build = self.patch("build")
        activate = self.patch("activate")
        with patch.object(shutil, "which", return_value=None), self.assertRaises(RuntimeError):
            vw.execute(opts, self.root)
        with patch.object(shutil, "which", return_value="fixture"), patch.object(
                sys.stdin, "isatty", return_value=True), patch("builtins.input", return_value="no") as answer:
            stage.return_value = ("1.37.7", self.target[1])
            vw.execute(opts, self.root)
            opts.check = False
            vw.execute(opts, self.root)
            stage.return_value = self.target
            vw.execute(opts, self.root)
            answer.assert_called_once()
        build.assert_not_called()
        activate.assert_not_called()
        self.assertFalse(list(self.root.glob(".pxs-vw-stage-*")))

    def test_pins(self):
        lock = (ROOT / "policy/artifacts.lock").read_text()
        self.assertEqual(len(vw.RUST), 6)
        for name, digest in vw.RUST.items():
            self.assertIn(digest + "  https://static.rust-lang.org/dist/2026-10-15/" + name, lock)
        self.assertEqual(vw.OWNER, (ROOT / "release/v0.2.0/allowed_signers").read_text().strip())
        unit = (ROOT / "install/vaultwarden-install.sh").read_text().split(
            ">/etc/systemd/system/vaultwarden.service\n")[1].split("EOF\n")[0]
        self.assertIn(hashlib.sha256(unit.encode()).hexdigest(), Path(vw.__file__).read_text())

    def test_signature_policy(self):
        valid = f"[GNUPG:] VALIDSIG {vw.TAG_KEY} date time 0 4 0 1 8 00 primary\n"
        for status in ("", valid + valid, valid.replace(vw.TAG_KEY, vw.WEB_KEY),
                       valid + "[GNUPG:] EXPKEYSIG key\n", valid.replace(" 8 ", " 2 ")):
            self.run.return_value = status.encode()
            with self.assertRaises(RuntimeError):
                vw.verify(self.work, vw.TAG_KEY, "sig", "file")
        self.run.return_value = valid.encode()
        vw.verify(self.work, vw.TAG_KEY, "sig", "file")

    def test_unsigned_manifest(self):
        self.run.side_effect = RuntimeError("bad signature")
        with self.assertRaises(RuntimeError):
            vw.approved(self.work, self.unit)

    def test_bad_archive(self):
        archive = self.work / "bad.tar"
        with tarfile.open(archive, "w") as t:
            t.addfile(tarfile.TarInfo("source/../escape"), io.BytesIO())
        with self.assertRaises(RuntimeError):
            vw.unpack(archive, self.work)

    def test_network_failure(self):
        self.patch("download").side_effect = RuntimeError("offline")
        with self.assertRaises(RuntimeError):
            vw.stage(self.work, self.target)
        self.service.assert_not_called()

    def test_vendor(self):
        def dl(url, dest, *args):
            if url == vw.LATEST:
                dest.write_text(json.dumps({"draft": False, "prerelease": False, "tag_name": self.tag}))

        def extract(archive, dest, prefix):
            if prefix == "source":
                (dest / "docker").mkdir(parents=True, exist_ok=True)
                (dest / "docker/DockerSettings.yaml").write_text('vault_version: "v2026.10.1"')
            else:
                (dest / "index.html").touch()
                (dest / "vw-version.json").write_text('{"version":"2026.10.1"}')

        self.patch("download").side_effect = dl
        self.patch("unpack").side_effect = extract
        self.patch("signed_source")
        verify = self.patch("verify")
        for self.tag in ("1.37.4", "1.38.0-rc1", "../main"):
            with self.assertRaises(RuntimeError):
                vw.stage(self.work, self.target)
        self.tag = self.target[0]
        with self.assertRaises(RuntimeError):
            vw.stage(self.work, ("1.37.5", "2026.11.1"))
        self.assertEqual(vw.stage(self.work, self.target), self.target)
        verify.side_effect = RuntimeError("tamper")
        with self.assertRaises(RuntimeError):
            vw.stage(self.work, self.target)
        self.service.assert_not_called()

    def test_relabelled_tag(self):
        self.run.return_value = (b"object " + b"a" * 40 +
                                 b"\ntype commit\ntag 1.0.0\n-----BEGIN PGP SIGNATURE-----\n")
        self.patch("verify")
        with self.assertRaises(RuntimeError):
            vw.signed_source(self.work, "1.0.1")

    def fake_cp(self, cmd, *args, **kwargs):
        if cmd == "cp":
            shutil.copytree(*args[-2:])

    def test_activation(self):
        self.run.side_effect = self.fake_cp
        vw.activate(self.work, self.target)
        original = next(self.root.glob(".pxs-vw-backup-*/original"))
        self.assertEqual((original / vw.BIN).read_text(), "original")
        self.assertEqual((self.app / vw.BIN).read_text(), "replacement")
        for path in (".env", vw.DB):
            self.assertEqual((original / path).read_bytes(), (self.app / path).read_bytes())

    def test_rollback(self):
        self.run.side_effect = self.fake_cp
        self.health.side_effect = [RuntimeError("failed start"), None]
        with self.assertRaises(RuntimeError):
            vw.activate(self.work, self.target)
        self.assertEqual((self.app / vw.BIN).read_text(), "original")
        self.assertTrue(list(self.root.glob(".pxs-vw-backup-*/failed")))
        self.service.assert_called_with("start")

    def test_no_space(self):
        self.run.side_effect = RuntimeError("disk full")
        with self.assertRaises(RuntimeError):
            vw.activate(self.work, self.target)
        self.assertEqual((self.app / vw.BIN).read_text(), "original")
        self.service.assert_called_with("start")


if __name__ == "__main__":
    unittest.main()
