from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nic_runtime as nic


class Driver:
    iface = "eno1"
    device = ["pci/01", "2", "mock"]

    def __init__(self):
        self.states = {nic.TARGETS[0]: "on", nic.TARGETS[1]: "off",
                       "tx-tcp-segmentation": "on", "rx-checksumming": "on"}
        self.writes = []
        self.effects = []

    def read(self):
        return self.states.copy()

    def write(self, changes):
        self.writes.append(changes.copy())
        if self.effects:
            status, observed = self.effects.pop(0)
            self.states.update(observed)
            return status
        self.states.update(changes)
        return 0


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.snapshot = Path(directory.name) / "eno1.json"
        self.driver = Driver()
        self.original = self.driver.read()

    def run_action(self, action, consent=True):
        nic.workflow(self.driver, action, self.snapshot, lambda *_: consent)

    def test_apply_dependency_and_restore(self):
        self.driver.effects = [(0, {nic.TARGETS[0]: "off", "tx-tcp-segmentation": "off"})]
        self.run_action("apply")
        self.assertEqual(json.loads(self.snapshot.read_text())["original"], self.original)
        self.run_action("restore", False)
        self.assertTrue(self.snapshot.exists())
        self.assertEqual(len(self.driver.writes), 1)
        self.run_action("restore")
        self.assertEqual(self.driver.read(), self.original)
        self.assertFalse(self.snapshot.exists())

    def test_cancel_and_privileges(self):
        self.run_action("apply", False)
        self.assertFalse(self.snapshot.exists())
        self.assertEqual(self.driver.writes, [])
        with patch.object(nic.os, "geteuid", return_value=1000), self.assertRaises(nic.Failure):
            nic.main(["apply", "eno1"])

    def test_invalid_state_and_existing_snapshot(self):
        for data in ("{}", '{"device":["pci/01","2","mock"],"original":{"foo":"oops"}}'):
            self.snapshot.write_text(data)
            with self.assertRaises(nic.Failure):
                self.run_action("restore")
            with self.assertRaises(nic.Failure):
                self.run_action("apply")
        self.assertEqual(self.driver.writes, [])

    def test_driver_refusal(self):
        self.driver.effects = [(0, {})]
        with self.assertRaisesRegex(nic.Failure, "Original state verified"):
            self.run_action("apply")
        self.assertFalse(self.snapshot.exists())

    def test_partial_failure_verified_rollback(self):
        self.driver.effects = [(1, {"rx-checksumming": "off"})]
        with self.assertRaisesRegex(nic.Failure, "Original state verified"):
            self.run_action("apply")
        self.assertEqual(self.driver.read(), self.original)

    def test_incomplete_rollback_retains_snapshot(self):
        self.driver.effects = [(1, {"rx-checksumming": "off"}), (0, {})]
        with self.assertRaisesRegex(nic.Failure, "Restore incomplete"):
            self.run_action("apply")
        self.assertTrue(self.snapshot.exists())
        self.run_action("restore")
        self.assertEqual(self.driver.read(), self.original)

    def test_unverified_read_retains_snapshot(self):
        with patch.object(self.driver, "read", side_effect=[
                self.original, self.original, nic.Failure("Could not verify")]):
            with self.assertRaisesRegex(nic.Failure, "Could not verify"):
                self.run_action("apply")
        self.assertTrue(self.snapshot.exists())

    def test_parser_preserves_requested_and_fixed(self):
        report = "Features for eno1:\n  sub: off [requested on]\nfixed: on [fixed]\n"
        original = nic.parse_report(report, "eno1")
        self.assertEqual(nic.restore_plan({"sub": "off", "fixed": "off [fixed]"}, original),
                         {"sub": "on"})
        with self.assertRaises(nic.Failure):
            nic.parse_report(report + "sub: on\n", "eno1")


if __name__ == "__main__":
    unittest.main()
