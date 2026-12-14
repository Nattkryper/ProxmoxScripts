"""Offline tests of host tag ownership, discovery, dialog and timer behavior."""
from contextlib import ExitStack, nullcontext
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, call

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("iptag", ROOT / "tools/pve/add-iptag.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
MAC = "bc:24:11:22:33:44"
IP = "192.168.1.42"
NEXT = "10.0.0.7"


class Host(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.mock = lambda key, *a: stack.enter_context(patch.object(g, key, *a))
        self.mock("STATE", folder / "state")
        self.mock("UNITS", folder / "units")
        g.UNITS.mkdir()
        self.mock("private").return_value = True
        def lock():
            g.STATE.mkdir(exist_ok=True)
            return nullcontext()
        self.mock("locked", lock)
        self.mock("sync_colors").return_value = "Colors checked"
        self.run = self.mock("run")
        self.get = self.mock("get")
        self.get.side_effect = self.fetch
        self.cfg = {"digest": "a"*40, "net0": "name=eth0,bridge=vmbr0,hwaddr=" + MAC.upper(),
                    "tags": "prod;123;1.2;10.33.44.55"}
        self.guests = [{"vmid": 101, "status": "running"}]
        self.ifs = [{"hwaddr": MAC, "inet": IP + "/24"}]
        self.record = g.STATE / "lxc-101.json"

    def fetch(self, path):
        return {"/nodes/pve/lxc": self.guests, "/nodes/pve/qemu": [],
                "/nodes/pve/lxc/101/config": self.cfg,
                "/nodes/pve/lxc/101/interfaces": self.ifs}[path]

    def sync(self, action="sync"):
        return g.synchronize("pve", action)

    def test_read_only(self):
        self.assertIn("+" + IP, self.sync("check")[0])
        self.run.assert_not_called()
        self.assertFalse(g.STATE.exists())

    def test_dhcp_and_idempotence(self):
        tags = self.cfg["tags"]
        self.sync()
        self.run.assert_called_once_with("/usr/bin/pvesh", "set", "/nodes/pve/lxc/101/config",
                                        "--digest", "a"*40, "--tags", tags + ";" + IP)
        self.cfg["tags"] += ";" + IP
        self.run.reset_mock()
        self.sync()
        self.run.assert_not_called()
        self.ifs[0]["inet"] = NEXT + "/24"
        self.sync()
        self.assertEqual(self.run.call_args.args[-1], tags + ";" + NEXT)
        self.assertEqual(json.loads(self.record.read_bytes())["owned"], [NEXT])

    def test_existing_ip_never_claimed(self):
        self.cfg["tags"] += ";" + IP
        self.sync()
        self.assertFalse(self.record.exists())
        self.ifs[0]["inet"] = NEXT
        self.sync()
        self.assertEqual(self.run.call_args.args[-1], self.cfg["tags"] + ";" + NEXT)

    def test_missing_or_invalid_address(self):
        self.sync()
        data = self.record.read_bytes()
        self.run.reset_mock()
        for value in ("127.0.0.1", "0.0.0.0", "169.254.1.1", "224.0.0.1", "bad", "10.0.0.2;admin"):
            self.ifs[0]["inet"] = value
            self.sync()
        self.ifs.clear()
        self.sync()
        self.assertEqual(self.record.read_bytes(), data)
        self.run.assert_not_called()

    def test_locked_stopped_and_templates(self):
        self.cfg["lock"] = "migrate"
        self.sync()
        self.guests[0]["status"] = "stopped"
        self.cfg.pop("lock")
        self.sync()
        self.guests[0].update(status="running", template=1)
        self.sync()
        self.run.assert_not_called()

    def test_guest_agent(self):
        self.cfg.update(net0="virtio=" + MAC + ",bridge=vmbr0", agent="enabled=1,fstrim_cloned_disks=1")
        self.ifs = [{"hardware-address": MAC, "ip-addresses": [
            {"ip-address-type": "ipv4", "ip-address": IP}, {"ip-address-type": "ipv6", "ip-address": "::1"}]},
            {"hardware-address": "01:02:03:04:05:06", "inet": "172.17.0.1/16"}]
        self.get.side_effect = lambda p: {"/nodes/pve/lxc": [], "/nodes/pve/qemu": self.guests,
            "/nodes/pve/qemu/101/config": self.cfg,
            "/nodes/pve/qemu/101/agent/network-get-interfaces": {"result": self.ifs}}[p]
        self.sync()
        self.assertEqual(self.run.call_args.args[-1], self.cfg["tags"] + ";" + IP)
        self.cfg["agent"] = "enabled=0"
        self.get.reset_mock()
        self.run.reset_mock()
        self.sync()
        self.assertEqual(self.get.call_count, 3)
        self.run.assert_not_called()

    def test_legacy_and_modern_lxc(self):
        self.ifs[0]["ip-addresses"] = [{"ip-address-type": "inet", "ip-address": NEXT}]
        self.assertEqual(g.addresses(self.ifs, [MAC]), [NEXT, IP])

    def test_guest_replacement(self):
        self.sync()
        self.cfg["tags"] += ";" + IP
        self.cfg["net0"] = "hwaddr=11:22:33:44:55:66"
        self.ifs = [{"hwaddr": "11:22:33:44:55:66", "inet": NEXT}]
        self.sync()
        self.assertEqual(self.run.call_args.args[-1], self.cfg["tags"] + ";" + NEXT)

    def test_concurrent_edit_and_missing_digest(self):
        self.run.side_effect = subprocess.CalledProcessError(1, ["pvesh"])
        self.assertEqual(self.sync()[1], 1)
        self.assertFalse(self.record.exists())
        self.cfg.pop("digest")
        self.assertEqual(self.sync()[1], 1)
        self.assertEqual(self.run.call_count, 1)

    def test_timeout_keeps_first_guest_and_continues(self):
        self.guests.insert(0, {"vmid": 100, "status": "running"})
        def timeout(path):
            if path.endswith("100/config"):
                raise subprocess.TimeoutExpired("pvesh", 20)
            return self.fetch(path)
        self.get.side_effect = timeout
        self.assertEqual(self.sync()[1], 1)
        self.assertTrue(self.record.exists())

    def test_cleanup_last_tag(self):
        self.cfg["tags"] = ""
        self.sync()
        self.cfg["tags"] = IP
        self.guests[0]["status"] = "stopped"
        self.sync("clean")
        self.assertEqual(self.run.call_args.args[-2:], ("--delete", "tags"))
        self.assertFalse(self.record.exists())

    def test_timer_and_disable(self):
        g.configure(True)
        self.assertIn(call("systemctl", "enable", "--now", g.TIMER), self.run.call_args_list)
        self.assertIn("OnUnitInactiveSec=5min", (g.UNITS / g.TIMER).read_text())
        self.assertIn(hashlib.sha256((g.STATE / "worker.py").read_bytes()).hexdigest(),
                      (g.UNITS / g.SERVICE).read_text())
        self.assertRaises(RuntimeError, self.sync, "clean")
        g.configure(False)
        self.assertFalse((g.UNITS / g.TIMER).exists())
        self.assertFalse((g.STATE / "worker.py").exists())

    def test_failed_enable_cleanup_and_unrelated_service(self):
        self.run.side_effect = [b"", subprocess.CalledProcessError(1, "enable"), b"", b""]
        self.assertRaises(subprocess.CalledProcessError, g.configure, True)
        self.assertFalse(list(g.UNITS.iterdir()))
        path = g.UNITS / g.SERVICE
        path.write_text("unrelated")
        self.assertRaises(RuntimeError, g.configure, True)
        self.assertEqual(path.read_text(), "unrelated")

    def test_legacy_worker_upgrade_and_rollback(self):
        payload = subprocess.check_output(["git", "show", "965f2bea04642ac5c2e80fa133215b20621d5f0d:tools/pve/add-iptag.py"], cwd=ROOT)
        g.STATE.mkdir()
        files = g.units(payload)
        for path, data in files.items():
            path.write_bytes(data)
        self.record.write_text("preserved")
        self.run.side_effect = [b"", subprocess.CalledProcessError(1, "enable"), b""]
        self.assertRaises(subprocess.CalledProcessError, g.configure, True)
        for path, data in files.items():
            self.assertEqual(path.read_bytes(), data)
        self.run.side_effect = None
        g.configure(True)
        for path, data in g.units().items():
            self.assertEqual(path.read_bytes(), data)
        self.assertEqual(self.record.read_text(), "preserved")

    def test_menu_cancel(self):
        dialog = self.mock("dialog")
        with patch.object(g.sys.stdin, "isatty", return_value=True), patch.object(g.sys.stdout, "isatty", return_value=True):
            dialog.side_effect = ["3", "", None, None]
            g.menu("pve")
            self.assertIn("--defaultno", dialog.call_args_list[2].args)
        self.run.assert_not_called()
        self.assertFalse(g.STATE.exists())


class ColorTests(unittest.TestCase):
    def test_maps_and_restore(self):
        self.assertEqual(g.COLOR, "ffd700:000000")
        style = {"shape": "full", "case-sensitive": "0", "ordering": "config",
                 "color-map": "prod:112233;123:000000:eeeeee;" + IP + ":884433"}
        result, tracked = g.color_plan(style, {}, {IP}, {IP})
        self.assertEqual(tracked, {IP: "884433"})
        self.assertEqual(result["color-map"], style["color-map"].replace("884433", g.COLOR))
        self.assertEqual(g.color_plan(result, tracked, set(), set()), (style, {}))

    def test_dhcp_and_shared_guest(self):
        style, tracked = g.color_plan({}, {}, {IP}, {IP})
        self.assertEqual(g.color_plan(style, tracked, {IP}, {IP}), (style, tracked))
        second, state = g.color_plan(style, tracked, {NEXT}, {NEXT, IP})
        self.assertEqual(state, {IP: None, NEXT: None})
        third, state = g.color_plan(second, state, {NEXT}, {NEXT})
        self.assertEqual(third, {"color-map": NEXT + ":" + g.COLOR})
        self.assertEqual(g.color_plan(third, state, set(), set()), ({}, {}))

    def test_manual_changes_and_invalid_settings(self):
        manual = {"color-map": IP + ":123456"}
        self.assertEqual(g.color_plan(manual, {IP: None}, set(), set()), (manual, {}))
        self.assertRaises(RuntimeError, g.color_plan, {"color-map": "bad:green"}, {}, {IP}, {IP})
        with patch.object(g, "get", return_value={"tag-style": "unknown"}):
            self.assertRaises(RuntimeError, g.style)

    def test_batch_and_concurrent_edit(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(g, "STATE", Path(tmp)), \
                patch.object(g, "run") as run, patch.object(g, "get") as get:
            (g.STATE / "lxc-101.json").write_text(json.dumps({"owned": [IP, NEXT]}))
            listing = json.dumps([dict(node="pve", vmid=101, type="lxc", tags="prod;" + IP + ";" + NEXT)])
            run.return_value = listing
            get.side_effect = [{}, {"tag-style": {"shape": "full"}}]
            self.assertRaises(RuntimeError, g.sync_colors, "pve")
            self.assertEqual(run.call_count, 1)
            initial = {"tag-style": {"shape": "full"}}
            expected = ";".join(ip + ":" + g.COLOR for ip in sorted([IP, NEXT]))
            saved = {"tag-style": {"shape": "full", "color-map": expected}}
            get.side_effect = [initial, initial, saved, saved]
            g.sync_colors("pve")
            run.assert_called_with("/usr/bin/pvesh", "set", "/cluster/options", "--tag-style",
                                   "shape=full,color-map=" + expected)
            run.reset_mock()
            g.sync_colors("pve")
            self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
