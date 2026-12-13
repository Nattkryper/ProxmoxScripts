"""Offline release discovery, authentication and rollback tests. No guest execution."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "release/v0.1.0"
launcher = runpy.run_path(str(ROOT / "pxs1"))["prepare"]
module = launcher.__globals__
REAL = subprocess.run


class Launch(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.state = Path(scratch.name)
        self.record = self.state / "highest"
        self.tag = "v0.1.0"
        self.data = {}
        self.fields = {}
        self.calls = []
        self.mock_signature = False
        self.fail_verify = False
        self.verifications = 0

    def fetch(self, url, dest, limit):
        self.calls.append(url)
        if url == module["API"]:
            obj = dict(tag_name=self.tag, draft=False, prerelease=False,
                       html_url=f"https://github.com/Nattkryper/ProxmoxScripts/releases/tag/{self.tag}")
            obj.update(self.fields)
            dest.write_bytes(json.dumps(obj).encode())
            return
        path = "tools/verify_release.py" if dest.suffix == ".py" else f"release/{self.tag}/{dest.name}"
        self.assertEqual(url, f"https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/{self.tag}/{path}")
        if dest.name in self.data:
            dest.write_bytes(self.data[dest.name])
        else:
            source = ROOT / path if dest.suffix == ".py" else KIT / dest.name
            dest.write_bytes(source.read_bytes())

    def execute(self, cmd, **kwargs):
        if cmd[0] == "ssh-keygen":
            if self.mock_signature:
                return
            return REAL(cmd, **kwargs)
        self.assertEqual(cmd[-1], "verify")
        self.verifications += 1
        if self.fail_verify:
            raise subprocess.CalledProcessError(1, cmd)

    def run_check(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(module, fetch=self.fetch), \
                patch.object(subprocess, "run", self.execute):
            return launcher(Path(tmp), self.state)

    def test_current(self):
        cmd = self.run_check()
        self.assertEqual(cmd[-2:], list(module["FLOOR"]))
        self.assertEqual(self.record.read_text().split(), cmd[-2:])
        self.run_check()
        self.assertEqual(self.verifications, 2)

    def test_bad_discovery(self):
        for tag in ["main", "v1.0", "v00.1.0", "v0.1.0-rc.1", "../v1.2.3", "v0.0.9"]:
            self.tag = tag
            self.assertRaises(ValueError, self.run_check)
        self.tag = "v0.1.0"
        for field in [dict(draft=True), dict(prerelease=True), dict(html_url="https://example.org")]:
            self.fields = field
            self.assertRaises(ValueError, self.run_check)
        self.assertFalse(self.record.exists())

    def test_corruption(self):
        for name in ("manifest.json", "manifest.json.sig", "verify_release.py", "bundle.tar"):
            self.data = {name: b"damaged"}
            with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                self.run_check()
        self.data = {}
        with patch.dict(module, SIGNER="no trusted signer"):
            self.assertRaises(subprocess.CalledProcessError, self.run_check)
        self.assertFalse(self.record.exists())
        self.assertEqual(self.verifications, 0)

    def test_wrong_version_and_project(self):
        self.tag = "v0.1.1"
        self.assertRaises(ValueError, self.run_check)  # actual v0.1.0 signature, wrong tag
        self.mock_signature = True
        for change in [dict(project="other"), dict(channel="dev"), dict(sha256={"tools/verify_release.py": "bad"})]:
            m = json.loads((KIT / "manifest.json").read_bytes())
            m.update(change, version=self.tag)
            self.data["manifest.json"] = json.dumps(m).encode()
            self.assertRaises(ValueError, self.run_check)
        self.assertFalse(self.record.exists())

    def test_upgrade_rollback_and_failure(self):
        self.run_check()
        original = self.record.read_bytes()
        # Simulate the next owner's approval. The real key stays offline.
        self.mock_signature = True
        self.tag = "v0.10.0"
        m = json.loads((KIT / "manifest.json").read_bytes())
        m.update(version=self.tag, apps=m["apps"] + ["sample"])
        raw = json.dumps(m).encode()
        self.data["manifest.json"] = raw
        self.fail_verify = True
        self.assertRaises(subprocess.CalledProcessError, self.run_check)
        self.assertEqual(self.record.read_bytes(), original)
        self.fail_verify = False
        self.run_check()
        latest = self.record.read_bytes()
        self.assertEqual(latest.decode().split(), [self.tag, hashlib.sha256(raw).hexdigest()])
        self.data["manifest.json"] += b"\n"
        self.assertRaises(ValueError, self.run_check)
        self.tag = "v0.9.0"
        self.assertRaises(ValueError, self.run_check)
        self.assertEqual(self.record.read_bytes(), latest)

    def test_network_and_state_failure(self):
        with patch.dict(module, fetch=unreachable):
            self.assertRaises(OSError, launcher, self.state, self.state)
        self.assertFalse(self.record.exists())
        self.record.write_text("damaged")
        self.assertRaises((TypeError, ValueError), self.run_check)
        self.assertFalse(self.calls)


def unreachable(*args):
    raise OSError("offline")


if __name__ == "__main__":
    unittest.main()
