"""Offline release discovery, authentication and rollback tests. No guest execution."""
import hashlib
import shutil
import json
import os
import sys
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


class Menu(unittest.TestCase):
    def setUp(self):
        self.kit = ROOT / "release/v0.2.0"
        self.raw = (self.kit / "manifest.json").read_bytes()
        self.command = ["verifier", "v0.2.0", hashlib.sha256(self.raw).hexdigest()]
        self.size = os.terminal_size((80, 24))

    def pick(self, code, value, directory=None, command=None):
        response = subprocess.CompletedProcess([], code, stderr=value)
        with patch.object(subprocess, "run", return_value=response) as run:
            selected = module["choose"](directory or self.kit, command or self.command, self.size)
            return selected, run.call_args

    def test_signed_order_and_brand(self):
        for index, slug in enumerate(json.loads(self.raw)["apps"], 1):
            selected, call = self.pick(0, str(index))
            self.assertEqual(slug, selected)
        args = call.args[0]
        self.assertIn("Dystem's Proxmox Scripts", args)
        self.assertIn("root=white,blue", call.kwargs["env"]["NEWT_COLORS"])
        self.assertIn("--menu", args)
        self.assertIn("Main menu  |  v0.2.0 + Lab", args)
        self.assertEqual(self.pick(0, "10")[0], "nic-offloading-fix")
        self.assertTrue(any("Intel e1000e" in item and "Host lab" in item for item in args))
        self.assertTrue(any("Docker" in item and "VM" in item for item in args))
        self.assertTrue(any("Jellyfin" in item and "LXC" in item for item in args))

    def test_cancel_escape_and_invalid(self):
        for rc in (1, 255):
            self.assertIsNone(self.pick(rc, "")[0])
        for rc, reply in [(255, "failure"), (0, "0"), (0, "11"), (0, "1;exit"), (0, "")]:
            with self.assertRaises(ValueError):
                self.pick(rc, reply)

    def test_tamper_and_future_entries(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            raw = json.dumps({"apps": ["nic-offloading-fix", "future-app"]}).encode()
            (work / "manifest.json").write_bytes(raw)
            with self.assertRaises(ValueError):
                self.pick(0, "1", work)
            simulated = ["verifier", "v0.3.0", hashlib.sha256(raw).hexdigest()]
            result, call = self.pick(0, "2", work, simulated)
            self.assertEqual("future-app", result)
            self.assertTrue(any("Host tool" in item for item in call.args[0]))

    def test_separate_nic_signature(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            def fetch(url, dest, limit):
                self.assertRegex(url, r"/[0-9a-f]{40}/tools/pve/nic-offloading\.py(\.sig)?$")
                self.assertTrue(url.endswith("/" + dest.name))
                shutil.copyfile(ROOT / "tools/pve" / dest.name, dest)
            with patch.dict(module, fetch=fetch):
                self.assertEqual(module["verify_nic"](path)[-1], str(path / "nic-offloading.py"))
            for bad, error in [(".py", ValueError), (".sig", subprocess.CalledProcessError)]:
                def damaged(url, dest, limit):
                    fetch(url, dest, limit)
                    if dest.suffix == bad:
                        dest.write_bytes(b"invalid")
                with patch.dict(module, fetch=damaged), self.assertRaises(error):
                    module["verify_nic"](path)

    def test_nic_preview_and_selection(self):
        row = "nic0 e1000e 0000:00:1f.6 00:11:22:33:44:55"
        responses = subprocess.CompletedProcess
        with patch.object(os, "get_terminal_size", return_value=self.size), \
                patch.dict(module, verify_nic=lambda path: ["helper"]), \
                patch.object(subprocess, "Popen") as popen, patch.object(subprocess, "run") as run:
            popen.return_value.__enter__.return_value.wait.return_value = 0
            for rc, answer in [(1, "nic0"), (255, ""), (0, ""), (0, "nic0\n"), (0, "nic0\nbad")]:
                run.reset_mock()
                run.side_effect = [responses([], 0, "preview", ""), responses([], 0),
                                   responses([], 0, row), responses([], rc, stderr=answer), responses([], 0)]
                if "bad" in answer:
                    self.assertRaises(ValueError, module["nic_menu"], None)
                else:
                    module["nic_menu"](None)
                calls = [call.args[0] for call in run.call_args_list]
                self.assertEqual(calls[0], ["helper", "--check"])
                self.assertEqual(calls[3][-1], "OFF")
                expected = [["helper", "--select", *row.split()]] if answer == "nic0\n" else []
                self.assertEqual(calls[4:], expected)

    def test_blue_confirmation(self):
        with patch.object(subprocess, "run") as run:
            for rc in (1, 255, 0):
                run.return_value = subprocess.CompletedProcess([], rc, stderr=b"")
                self.assertEqual(module["confirm"]("adguard", "v0.2.0"), rc == 0)
                args = run.call_args.args[0]
                self.assertIn("--defaultno", args)
                self.assertIn("--yesno", args)
                self.assertIn("AdGuard Home", " ".join(args))
                self.assertNotIn("input", run.call_args.kwargs)

    def test_dispatch_and_back(self):
        with patch.object(os, "get_terminal_size", return_value=self.size), \
                patch.object(os, "geteuid", create=True, return_value=0), \
                patch.object(sys.stdin, "isatty", return_value=True), \
                patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 1, stderr="")
            module["launch"](self.kit, "menu", True, self.command)
            run.assert_called_once()
            with tempfile.TemporaryDirectory() as folder, patch.dict(module, start_verified=unreachable), \
                    patch.dict(module, nic_menu=unittest.mock.Mock()):
                work = Path(folder)
                (work / "manifest.json").write_bytes(self.raw)
                run.side_effect = [subprocess.CompletedProcess([], 0, stderr="10"),
                                   subprocess.CompletedProcess([], 1, stderr="")]
                module["launch"](work, "menu", True, self.command)
                module["nic_menu"].assert_called_once()
                self.assertRaises(ValueError, module["launch"], work, module["NIC"], True, self.command)
            with patch.dict(module, start_verified=unreachable):
                run.side_effect = [subprocess.CompletedProcess([], 0, stderr="1"),
                                   subprocess.CompletedProcess([], 1, stderr=b""),
                                   subprocess.CompletedProcess([], 1, stderr="")]
                module["launch"](self.kit, "menu", True, self.command)
            run.side_effect = None
            for mode in ("list", "menu", "docker"):
                module["launch"](self.kit, mode, False, self.command)
                run.assert_called_with(self.command + [mode], check=True)
            run.reset_mock()
            module["launch"](self.kit, "verify", False, self.command)
            run.assert_not_called()

    def test_confirmed_kit_and_tampering(self):
        _temporary = tempfile.TemporaryDirectory
        with tempfile.TemporaryDirectory() as folder, patch.object(subprocess, "run") as run, \
                patch.object(subprocess, "Popen") as popen, patch.object(tempfile, "TemporaryDirectory",
                side_effect=lambda **kw: _temporary(dir=folder)):
            popen.return_value.__enter__.return_value.wait.return_value = 0
            work = Path(folder)
            for name in ("manifest.json", "bundle.tar"):
                shutil.copyfile(self.kit / name, work / name)
            verifier = work / "verify_release.py"
            shutil.copyfile(ROOT / "tools/verify_release.py", verifier)
            start = module["start_verified"]
            start(work, self.command, "adguard")
            self.assertEqual([c.args[0][-1] for c in run.call_args_list], ["verify", "verify", "adguard"])
            self.assertRaises(ValueError, start, work, self.command, "nic-offloading-fix")
            (work / "bundle.tar").write_bytes(b"damaged")
            self.assertRaises(ValueError, start, work, self.command, "docker")
            verifier.write_text("raise AssertionError")
            self.assertRaises(ValueError, start, work, self.command, "docker")
            self.assertFalse(any(c.args[0][-1] == "docker" for c in run.call_args_list))

    def test_terminal_fallback(self):
        with patch.object(sys.stdin, "isatty", return_value=True), \
                patch.object(sys.stdout, "isatty", return_value=True), \
                patch.object(os, "access", return_value=True) as access, \
                patch.dict(os.environ, TERM="xterm"), \
                patch.object(os, "get_terminal_size", return_value=self.size) as size:
            self.assertTrue(module["graphical"]("menu"))
            self.assertFalse(module["graphical"]("verify"))
            size.return_value = os.terminal_size((40, 10))
            self.assertFalse(module["graphical"]("menu"))
            size.return_value = self.size
            access.return_value = False
            self.assertFalse(module["graphical"]("menu"))

    def test_progress_cleanup(self):
        with patch.object(subprocess, "Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.wait.return_value = 0
            with module["loading"](True) as progress:
                progress(20, "Checking")
            process.stdin.write.assert_called_once_with("XXX\n20\nChecking\nXXX\n")
            process.stdin.close.assert_called_once()
            process.wait.return_value = 1
            with self.assertRaises(ValueError), module["loading"](True):
                pass
            with self.assertRaisesRegex(ValueError, "untrusted"), module["loading"](True):
                raise ValueError("untrusted")
            self.assertEqual(process.stdin.close.call_count, 3)


def unreachable(*args):
    raise OSError("offline")


if __name__ == "__main__":
    unittest.main()
