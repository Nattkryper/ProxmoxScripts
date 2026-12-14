"""Offline Intel NIC controls. No host network commands or real services."""
from contextlib import ExitStack, nullcontext
from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("nic", ROOT / "tools/pve/nic-offloading.py")
nic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nic)


class Trial(unittest.TestCase):
    name = "eno1"
    device = dict(name=name, driver="e1000e", pci="0000:00:1f.6", mac="02:00:00:00:00:01")
    identity = tuple(device.values())[1:]

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for label in ("STATE", "UNITS"):
            folder = root / label
            folder.mkdir()
            stack.enter_context(patch.object(nic, label, folder))
        stack.enter_context(patch.object(nic, "private", return_value=True))
        stack.enter_context(patch.object(nic, "lock", return_value=nullcontext()))
        self.identify = stack.enter_context(patch.object(nic, "identify", return_value=self.device))
        self.ask = stack.enter_context(patch.object(nic, "ask"))
        self.run = stack.enter_context(patch.object(nic, "run", side_effect=self.command))
        stack.enter_context(patch.object(nic, "snapshot", side_effect=lambda _: deepcopy(self.flags)))
        self.saved = nic.parse("""Features for eno1:
generic-segmentation-offload: on
generic-receive-offload: off
rx-vlan-offload: on [fixed]
tx-checksumming: on
    tx-checksum-ipv4: off
    tx-checksum-ip-generic: on
""")
        self.flags = deepcopy(self.saved)
        self.unit = nic.UNITS / nic.unit_name(self.name)
        self.fail = None
        self.timer = False

    def command(self, *args):
        if self.fail and args[:len(self.fail)] == self.fail:
            self.fail = None
            raise RuntimeError("mock failure")
        if args[:2] == ("systemctl", "show"):
            return "not-found\n"
        if args[0] == "systemd-run":
            self.timer = True
        if args[:2] == ("ethtool", "-K"):
            self.assertTrue(self.timer)
            self.assertEqual(args[2], self.name)
            for key, value in zip(args[3::2], args[4::2], strict=True):
                if key == "tx":
                    for part in ("tx-checksum-ipv4", "tx-checksum-ip-generic"):
                        self.flags[part][0] = value
                self.flags[nic.FEATURES.get(key, key)][0] = value
        return ""

    def start(self):
        return nic.trial(self.name, self.identity, ["gso", "tx"])

    def test_plan(self):
        self.assertEqual(nic.plan(self.flags), ["gso", "tx"])
        for bad in ("-i", "eth0;id", "eno1\n", "../nic", "bad%name", "a"*16):
            self.assertFalse(nic.valid(bad))
        with self.assertRaises(RuntimeError):
            nic.parse("unexpected response")

    def test_preview_and_decline(self):
        nic.display(self.name)
        self.ask.return_value = False
        nic.interactive(self.name, self.identity)
        self.run.assert_not_called()
        self.assertFalse(list(nic.STATE.iterdir()))

    def test_foreign_service(self):
        for name in ("disable-nic-offload-eno1.service", self.unit.name):
            foreign = nic.UNITS / name
            foreign.write_text("mine")
            with self.assertRaises(RuntimeError):
                self.start()
            self.assertEqual(foreign.read_text(), "mine")
            foreign.unlink()
        self.assertFalse(self.timer)

    def test_timer_failure(self):
        self.fail = ("systemd-run",)
        with self.assertRaises(RuntimeError):
            self.start()
        self.assertFalse(any(c.args[0] == "ethtool" for c in self.run.call_args_list))

    def test_dead_session(self):
        record = self.start()
        self.assertEqual(nic.plan(self.flags), [])
        nic.timeout(self.name, "stale")
        self.assertNotEqual(self.flags, self.saved)
        nic.timeout(self.name, record["token"])
        self.assertEqual(self.flags, self.saved)
        self.assertFalse(self.unit.exists())

    def test_reject_persistence(self):
        self.ask.side_effect = [True, False]
        nic.interactive(self.name, self.identity)
        self.assertEqual(self.flags, self.saved)
        self.assertFalse(self.unit.exists())

    def test_enable_and_restore(self):
        record = self.start()
        nic.keep(record)
        body = self.unit.read_text()
        for text in ("e1000e/0000:00:1f.6/net/eno1", self.device["mac"], "gso off", "tx off"):
            self.assertIn(text, body)
        self.assertNotIn("rxvlan off", body)
        nic.timeout(self.name, record["token"])
        self.assertNotEqual(self.flags, self.saved)
        nic.restore(nic.load(self.name))
        self.assertEqual(self.flags, self.saved)
        self.assertFalse(self.unit.exists())

    def test_change_of_device(self):
        record = self.start()
        self.identify.return_value = dict(self.device, driver="igb")
        with self.assertRaises(RuntimeError):
            nic.keep(record)
        with self.assertRaises(RuntimeError):
            nic.restore(record)
        self.assertTrue((nic.STATE / self.name / "state.json").is_file())

    def test_enable_failure(self):
        self.ask.side_effect = [True, True]
        self.fail = ("systemctl", "enable")
        with self.assertRaises(RuntimeError):
            nic.interactive(self.name, self.identity)
        self.assertFalse(self.unit.exists())
        self.assertEqual(self.saved, self.flags)

    def test_unrelated_changes_survive_restore(self):
        self.flags["unrelated-option"] = ["off", ""]
        record = self.start()
        nic.keep(record)
        self.flags["unrelated-option"][0] = "on"
        nic.restore(record)
        self.assertEqual(self.flags["unrelated-option"][0], "on")

    def test_modified_service(self):
        record = self.start()
        nic.keep(record)
        self.unit.write_text("foreign")
        with self.assertRaises(RuntimeError):
            nic.restore(record)
        self.assertEqual(self.unit.read_text(), "foreign")


if __name__ == "__main__":
    unittest.main()
