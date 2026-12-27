"""Offline signed guest launcher tests. Never execute a guest operation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "updates"))
import guest as local
from legacy import load
g = load("guest")

KIT = ROOT / "release/v0.4.0"
RAW = (KIT / "manifest.json").read_bytes()
SIG = (KIT / "manifest.json.sig").read_bytes()
with tarfile.open(KIT / "bundle.tar") as bundle:
    CODE = bundle.extractfile("updates/guest.py").read()


def verify(*args, data=None):
    assert args[0] == "ssh-keygen"
    subprocess.run(args, input=data, check=True, capture_output=True)


class GuestLauncher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.record = self.folder / "highest"
        self.tag = "v0.4.0"
        self.hint = {}
        self.files = {"manifest.json": RAW, "manifest.json.sig": SIG, "guest.py": CODE}
        self.urls = []

    def fetch(self, url, dest, limit):
        self.urls.append(url)
        if url == g.RELEASE_API:
            hint = dict(tag_name=self.tag, draft=False, prerelease=False,
                        html_url=f"https://github.com/{g.PROJECT}/releases/tag/{self.tag}")
            hint.update(self.hint)
            data = json.dumps(hint).encode()
        else:
            suffix = "updates/guest.py" if dest.name == "guest.py" else f"release/{self.tag}/{dest.name}"
            self.assertEqual(url, f"https://raw.githubusercontent.com/{g.PROJECT}/refs/tags/{self.tag}/{suffix}")
            data = self.files[dest.name]
        self.assertLessEqual(len(data), limit)
        dest.write_bytes(data)
        return data

    def prepare(self, method=verify):
        with patch.object(g, "run", method), patch.object(g, "release_file", self.fetch):
            return g.verified_updater(self.folder, self.record, lambda *args: None)

    def test_signed_release(self):
        script, tag = self.prepare()
        self.assertEqual(script.read_bytes(), CODE)
        self.assertEqual(tag, self.tag)
        self.assertEqual(tuple(self.record.read_text().split()), g.UPDATE_FLOOR)
        self.assertEqual(len(self.urls), 4)
        self.prepare()
        self.assertEqual(len(self.urls), 8)

    def test_tampering_and_outage(self):
        for file in self.files:
            with patch.dict(self.files, {file: b"bad"}):
                with self.assertRaises((RuntimeError, subprocess.CalledProcessError)):
                    self.prepare()
                self.assertFalse(self.record.exists())
        with patch.object(g, "release_file", side_effect=OSError), self.assertRaises(OSError):
            g.verified_updater(self.folder, self.record, lambda *args: None)
        self.assertFalse(self.record.exists())

    def test_invalid_channels(self):
        for invalid in ({"draft": True}, {"prerelease": True}, {"html_url": "other"},
                        {"tag_name": "v0.3.0"}, {"tag_name": "v0.4.0/../dev"},
                        {"tag_name": "v0.5.0-rc1"}):
            self.hint = invalid
            with self.assertRaises(RuntimeError):
                self.prepare()
            self.assertFalse(self.record.exists())

    def test_newer_then_rollback_and_replacement(self):
        self.prepare()
        self.tag = "v0.5.0"
        future = json.loads(RAW)
        future["version"] = self.tag
        for key in ("project", "authorization", "channel", "version"):
            self.files["manifest.json"] = json.dumps({**future, key:"wrong"}).encode()
            with self.assertRaises(RuntimeError):
                self.prepare(lambda *a, **k: None)
        self.files["manifest.json"] = json.dumps(future).encode()
        with self.assertRaises(subprocess.CalledProcessError):
            self.prepare()
        with patch.dict(self.files, {"guest.py": b"modified"}), self.assertRaises(RuntimeError):
            self.prepare(lambda *a, **k: None)
        self.assertEqual(tuple(self.record.read_text().split()), g.UPDATE_FLOOR)
        # Only mock future signatures for promotion and rollback policy.
        self.prepare(lambda *a, **k: None)
        self.files["manifest.json"] += b" "
        with self.assertRaises(RuntimeError):
            self.prepare(lambda *a, **k: None)
        self.tag = "v0.4.0"
        with self.assertRaises(RuntimeError):
            self.prepare()
        self.assertEqual(self.record.read_text().split()[0], "v0.5.0")

    def test_corrupt_record(self):
        for data in ("", "v0.4.0 x", "v0.4.0 " + "1"*64, "v0.3.0 " + "0"*64):
            self.record.write_text(data)
            with self.assertRaises(RuntimeError):
                self.prepare()

    def test_signed_old_menu_pinned_catalog_and_arguments(self):
        script, tag = self.prepare()
        original = sys.argv
        original_run = g.runpy.run_path
        calls = []

        def intercept(path, init_globals):
            self.assertEqual(path, str(script))
            self.assertEqual(init_globals["PXS_RELEASE"], tag)
            module = original_run(path, init_globals=init_globals)
            env = module["main"].__globals__
            env["download"] = Mock(side_effect=AssertionError("second lookup"))
            def dispatch(opts):
                self.assertTrue(opts.text and opts.check)
                env["download"](g.RELEASE_API, self.folder / "hint", 1234)
                calls.append(sys.argv[1:])
            env["open"] = Mock()
            env["dispatch"] = dispatch
            return module

        import os
        with patch.object(g.runpy, "run_path", intercept), patch.object(os, "chdir"), \
                patch.object(os, "geteuid", return_value=0, create=True), patch.object(os, "umask"), \
                patch.dict(sys.modules, fcntl=Mock(LOCK_EX=1, LOCK_NB=2)):
            g.start_updater(script, tag, ["--text", "--check"])
        self.assertEqual(json.loads((self.folder / "hint").read_bytes())["tag_name"], tag)
        self.assertEqual(calls, [["--text", "--check"]])
        self.assertIs(sys.argv, original)

    def test_current_catalog_uses_verified_version(self):
        def fetch(url, path, size):
            prefix = f"https://raw.githubusercontent.com/{g.PROJECT}/refs/tags/v0.4.0/release/v0.4.0/"
            self.assertIn(url, [prefix + "updates.json", prefix + "updates.json.sig"])
            path.write_bytes((KIT / url.split("/")[-1]).read_bytes())
        with patch.object(g, "PXS_RELEASE", "v0.4.0", create=True), patch.object(g, "run", verify), \
                patch.object(g, "download", fetch), patch.object(g.platform, "machine", return_value="x86_64"):
            self.assertIsNone(g.catalog(self.folder, "adguard", "1.0.2", None))

    def test_migrate_v04(self):
        sha = hashlib.sha256(CODE).hexdigest()
        wrapper = self.folder / "Update"
        wrapper.write_bytes((f"#!/bin/sh\nset -eu\nexport PATH=/usr/sbin:/usr/bin:/sbin:/bin\n"
                             f"echo '{sha}  /usr/local/bin/.pxs-{sha}.py' | sha256sum -c - >/dev/null\n"
                             f'exec /usr/bin/python3 -I /usr/local/bin/.pxs-{sha}.py "$@"\n').encode())
        with patch.object(Path, "is_symlink", lambda p: p.name == "update"), \
                patch.object(Path, "readlink", return_value=Path("Update")):
            local.install_menu(self.folder)
            local.install_menu(self.folder)
        self.assertNotIn(' --latest "$@"', wrapper.read_text())


if __name__ == "__main__":
    unittest.main()
