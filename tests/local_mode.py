"""Exercise the embedded installer and guest deployment without touching a real host."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_local
from verify_release import unpack

ENTRY = runpy.run_path(str(ROOT / "pxs1"))
KIT = ROOT / "lab/pxs1.pyz"


class Local(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def test_reproduce_and_inventory(self):
        copy = self.root / "kit.pyz"
        build_local.build(copy)
        self.assertEqual(copy.read_bytes(), KIT.read_bytes())
        with zipfile.ZipFile(copy) as kit:
            self.assertIsNone(kit.testzip())
            identity = kit.read("identity").decode()
            raw = kit.read("bundle.tar")
            apps = unpack(raw, identity, self.root)
            self.assertEqual(set(apps), set(ENTRY["LABELS"]))
            self.assertEqual(len(apps), 11)
            self.assertEqual((self.root/"updates/guest.py").read_bytes(), (ROOT/"updates/guest.py").read_bytes())
            self.assertRaises(ValueError, unpack, raw, "0"*64, self.root)
            bad = raw.replace(b"ProxmoxScripts experimental guest", b"ProxmoxScripts Experimental guest")
            self.assertNotEqual(raw, bad)
            self.assertRaises(ValueError, unpack, bad, identity, self.root)

    def test_no_network_launch(self):
        temp = tempfile.TemporaryDirectory
        saved = os.umask(0o077)
        self.addCleanup(os.umask, saved)
        with patch.dict(os.environ), patch.object(os, "geteuid", return_value=0, create=True), \
                patch.object(tempfile, "TemporaryDirectory", side_effect=lambda **kw: temp(dir=self.root)), \
                patch.object(subprocess, "run") as run, patch.object(sys, "argv", [str(KIT), "list"]):
            ENTRY["main"]()
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][:3], ["/bin/bash", "-p", "pilot.sh"])
            self.assertEqual(run.call_args.args[0][-1], "verify")

    def test_no_owner_lookup(self):
        for path in ("pxs1", "updates/guest.py", "vm/haos-vm.sh"):
            code = (ROOT/path).read_text(encoding="utf8")
            for term in ("Nattkryper/", "--latest", "raw.githubusercontent.com", "PXS_RELEASE", "ssh-keygen"):
                self.assertNotIn(term, code)
        self.assertIn('--haos "$VMID" "$MAC"', (ROOT/"vm/haos-vm.sh").read_text())

    def test_private_wrappers_and_tampering(self):
        real = Path.stat
        def root_stat(path, **kw):
            info = list(real(path, **kw))
            info[4] = 0
            info[0] &= ~0o022
            return os.stat_result(info)
        for host, command in ((True, "pxs-test"), (False, "update-test")):
            data = KIT.read_bytes() if host else (ROOT/"updates/guest.py").read_bytes()
            pin = hashlib.sha256(data).hexdigest()
            with patch.object(Path, "stat", root_stat):
                ENTRY["install_test"](self.root, host, data)
                ENTRY["install_test"](self.root, host, data)
                wrapper = (self.root/command).read_text()
                self.assertIn(pin, wrapper)
                self.assertLess(wrapper.index("sha256sum -c"), wrapper.index("exec /usr/bin/python3"))
                next(self.root.glob(".pxs-local-"+pin+"*")).write_bytes(b"bad")
                self.assertRaises(ValueError, ENTRY["install_test"], self.root, host, data)
        self.assertFalse((self.root/"pxs1").exists())
        self.assertFalse((self.root/"update").exists())

    def test_haos_existing_id(self):
        wrapper = 'exec /usr/bin/python3 -I "/path" --latest --haos "123" "aa:bb:cc:dd:ee:ff" "$@"\n'
        with patch.object(Path, "resolve", lambda p:p), patch.object(Path, "stat") as info, \
                patch.object(Path, "read_text", return_value=wrapper):
            info.return_value.st_uid = 0
            info.return_value.st_mode = 0o700
            self.assertEqual(ENTRY["haos_identity"]("123"), "aa:bb:cc:dd:ee:ff")
            self.assertRaises(ValueError, ENTRY["haos_identity"], "124")
            self.assertRaises(ValueError, ENTRY["haos_identity"], "../123")

    def test_warning_and_cancel(self):
        for name, (_, kind) in ENTRY["LABELS"].items():
            msg = ENTRY["confirmation"](name, "local")
            self.assertEqual("publisher signature" in msg, kind != "Host tool")
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, stderr=b"")) as run:
                self.assertFalse(ENTRY["confirm"](name, "local", True))
                self.assertIn("--defaultno", run.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
