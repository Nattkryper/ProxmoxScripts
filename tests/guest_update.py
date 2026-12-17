"""Offline updater tests. No package installation, browser, VM or service calls."""
from argparse import Namespace
from contextlib import ExitStack
import hashlib
import io
import tarfile
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "updates"))
import guest as g


class BlueScreen(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.ui = g.Screen()
        stack.enter_context(patch.object(g, "screen", self.ui))
        stack.enter_context(patch.object(sys.stdin, "isatty", return_value=True))
        stack.enter_context(patch.object(sys.stdout, "isatty", return_value=True))
        self.run = stack.enter_context(patch.object(subprocess, "run"))
        self.gauge = stack.enter_context(patch.object(subprocess, "Popen"))
        self.addCleanup(self.ui.close)

    def test_unsigned_warning_buttons(self):
        for code in (1, 255, 0):
            self.run.return_value = subprocess.CompletedProcess([], code, stderr="")
            self.assertEqual(g.unsigned_consent(g.CWA, "4.1.0", "b"*64), code == 0)
            args = self.run.call_args.args[0]
            for token in ("--defaultno", "Continue", "Cancel", "--yesno"):
                self.assertIn(token, args)
            self.assertIn("no verified publisher signature", " ".join(args))
            self.assertIn("b"*64, " ".join(args))
            self.assertIn("https://hub.docker.com/r/crocodilestick/calibre-web-automated/tags?name=v4.1.0", args[-3])

    def test_source_links_and_preview(self):
        for app, tag in ((g.NPM, "v2.17.1"), (g.Z2M, "2.14.4"), (g.CWA, "v4.0.8"),
                         ("adguard", "v1.0.2")):
            links = g.release_links(app, tag.removeprefix("v"))
            self.assertIn(f"https://github.com/{g.PUBLISHERS[app][0]}/releases/tag/{tag}", links)
            self.assertEqual("hub.docker.com" in links, app == g.CWA)
        self.assertRaises(RuntimeError, g.release_links, g.NPM, "2.17.1\\nother")
        self.run.return_value = subprocess.CompletedProcess([], 1, stderr="")
        for columns, lines in ((64, 18), (80, 24), (120, 40)):
            with patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((columns, lines))):
                self.assertFalse(g.unsigned_consent(g.NPM, g.BASELINE[g.NPM], "0"*40, preview=True))
                args = self.run.call_args.args[0]
                self.assertIn("https://github.com/NginxProxyManager/nginx-proxy-manager/releases/tag/v2.17.1", args[-3])
                self.assertIn("--scrolltext", args)
                self.assertLess(int(args[-2]), lines)
                self.assertLess(int(args[-1]), columns)

    def test_brand_and_previous_launcher(self):
        self.assertEqual(g.BRAND, "Dystem's Proxmox Scripts")
        self.assertEqual(self.ui.command("Test")[1:3], ["--backtitle", g.BRAND])
        for name in ("core/core.func", "pve/vm-core.func", "ui/menu.func"):
            source = (ROOT / "vendor/core" / name).read_text(encoding="utf8")
            self.assertNotIn("_CS_FALLBACK_HEADER", source)
            self.assertNotIn('--title "Community-Scripts', source)
        old = "b09bf94c07e501a63d70f4d4f95bef1e74e6c17cc0843f86806d772cab9908f3"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            wrapper = folder / "Update"
            wrapper.write_bytes((f"#!/bin/sh\nset -eu\nexport PATH=/usr/sbin:/usr/bin:/sbin:/bin\n"
                                 f"echo '{old}  /usr/local/bin/.pxs-{old}.py' | sha256sum -c - >/dev/null\n"
                                 f'exec /usr/bin/python3 -I /usr/local/bin/.pxs-{old}.py "$@"\n').encode())
            # Model the existing relative symlink on Windows too.
            with patch.object(Path, "is_symlink", lambda p: p.name == "update"), \
                    patch.object(Path, "readlink", return_value=Path("Update")):
                g.install_menu(folder)
                self.assertNotIn(old, wrapper.read_text())

    def test_menu_and_cancel_all(self):
        for app in g.NAMES:
            self.run.return_value = subprocess.CompletedProcess([], 1, stderr="")
            self.assertEqual(g.menu(app, "Healthy", [("advanced", "Advanced options")]), "exit")
            args = self.run.call_args.args[0]
            self.assertIn(g.BRAND, args)
            self.assertIn("--menu", args)
            self.assertIn(g.NAMES[app], " ".join(args))
            self.assertIn("root=white,blue", self.run.call_args.kwargs["env"]["NEWT_COLORS"])
        self.gauge.assert_not_called()
        self.run.return_value = subprocess.CompletedProcess([], 0, stderr="77")
        self.assertRaises(RuntimeError, g.menu, "mqtt", "Healthy", [("advanced", "Advanced options")])

    def test_gauge_and_result(self):
        self.run.return_value = subprocess.CompletedProcess([], 0, stderr="2")
        self.assertEqual(g.menu("adguard", "Ready", [("app", "Update"), ("advanced", "Advanced")]), "advanced")
        g.step("Checking the service", 5)
        g.step("Checking the signed catalog", 25)
        g.step("Verifying the archive", 45)
        g.done("Verified")
        g.step("Finished", 100)
        self.ui.result()
        self.assertIsNone(self.ui.gauge)
        calls = self.gauge.return_value.stdin.write.call_args_list
        self.assertIn("XXX\n5\n", calls[0].args[0])
        self.assertIn("XXX\n100\n \n" + "Finished".center(56).rstrip() + "\nXXX", calls[-1].args[0])
        self.assertIn("--msgbox", self.run.call_args.args[0])
        self.assertIn("Verified", self.run.call_args.args[0])

    def test_gauge_fits_small_console_and_replaces_old_text(self):
        for app in ("vaultwarden", g.Z2M):
            self.ui.title = g.NAMES[app] + "  |  Checking updates"
            g.step("Checking service health", 5)
            for label in ("Verifying the Vaultwarden 1.37.5 Git tag",
                          "Verifying the signed migration catalog",
                          "Checking the release signature and verifying the downloaded files",
                          "Checking for system updates"):
                g.step(label, 25)
                frame = self.gauge.return_value.stdin.write.call_args.args[0].splitlines()
                self.assertIn(len(frame), (5, 6))
                self.assertEqual(" ".join(line.strip() for line in frame[3:-1]), label)
                for line in frame[3:-1]:
                    self.assertLessEqual(len(line.strip()), 48)
                    self.assertEqual(line, line.strip().center(56).rstrip())
                self.assertNotIn("Elapsed", " ".join(frame))
                self.assertNotIn("Previous", " ".join(frame))
            args = self.gauge.call_args.args[0]
            self.assertLess(int(args[-2]), 64)
            self.assertLess(int(args[-3]), 18)
            self.ui.close()

    def test_exit_resets_terminal_after_closing_gauge(self):
        g.step("Checking service health", 5)
        with patch.object(sys, "stdout") as out:
            out.isatty.return_value = True
            self.ui.finish()
            self.gauge.return_value.wait.assert_called_once()
            out.write.assert_called_once_with("\033[0m\033[2J\033[H")
            out.flush.assert_called_once()
            out.reset_mock()
            out.isatty.return_value = False
            self.ui.finish()
            out.write.assert_not_called()

    def test_no_event_feed_in_either_menu(self):
        self.run.return_value = subprocess.CompletedProcess([], 1, stderr="")
        for app in g.NAMES:
            for preview in (True, False):
                self.assertEqual(g.advanced(app, "", preview), "exit")
                labels = " ".join(self.run.call_args.args[0])
                self.assertNotIn("events", labels.lower())
                self.assertIn("Check service health", labels)

    def test_advanced_actions_match_in_preview_and_full_menu(self):
        self.run.return_value = subprocess.CompletedProcess([], 1, stderr="")
        for alpine in (False, True):
            with patch.object(g, "ALPINE", alpine), patch.object(shutil, "which", return_value=None):
                for app in (set(g.APK) | {"adguard"} if alpine else set(g.NAMES) - {"haos"}):
                    menus = []
                    for preview in (True, False):
                        self.assertEqual(g.advanced(app, "", preview), "exit")
                        args = self.run.call_args.args[0]
                        menus.append(args[args.index("--menu") + 5:])
                    self.assertEqual(*menus)
                    self.assertIn("Restart " + g.NAMES[app], menus[0])
                    self.assertEqual("Set or change admin token" in menus[0], app == "vaultwarden")
                    self.assertEqual("Enable or disable admin panel" in menus[0], app == "vaultwarden")
                    self.assertEqual("Install missing Git" in menus[0], not alpine and app in (g.Z2M, g.NPM))

    def test_preview_explains_actions_without_executing(self):
        with patch.object(shutil, "which", return_value=None), patch.object(g, "ALPINE", False), \
                patch.object(g, "perform") as perform, patch.object(g, "admin_token") as token, \
                patch.object(g, "scan", return_value=(None, None, "Check failed")):
            for app, action in (("vaultwarden", "token"), ("vaultwarden", "panel"), (g.NPM, "git"), ("mqtt", "restart")):
                with patch.object(g, "select", side_effect=["advanced", action, "exit", "exit"]), \
                        patch.object(g, "details") as details:
                    g.dashboard(app, Namespace(preview_menu=True))
                    details.assert_called_once()
                    self.assertEqual(details.call_args.args[0], "Preview only")
                    if action == "token":
                        self.assertIn("/admin", details.call_args.args[1])
            perform.assert_not_called()
            token.assert_not_called()
            self.run.assert_not_called()

    def test_preview_scan_then_back_and_exit(self):
        self.run.side_effect = [subprocess.CompletedProcess([], code, stderr=value)
                                for code, value in [(0, "1"), (0, "1"), (0, ""), (1, ""), (1, "")]]
        opts = Namespace(check=False, approved=None, preview_menu=True)
        with patch.object(g, "health"), patch.object(g, "system_count", return_value=0), \
                patch.object(g, "migration", return_value=("1.0.2", "1.0.2", False)) as check, \
                patch.object(g, "perform") as apply:
            g.dashboard("adguard", opts)
            self.assertTrue(check.call_args.args[1].check)
            self.assertEqual(self.ui.notes, [])
            apply.assert_not_called()
        first = self.run.call_args_list[0].args[0]
        self.assertIn("Advanced options", first)
        self.assertIn("Preview only", " ".join(first))
        self.assertNotIn("Update everything", first)
        self.assertIn("Restart AdGuard Home", self.run.call_args_list[1].args[0])

    def test_package_cancel_before_install(self):
        with patch.object(g, "ALPINE", False):
            self.run.side_effect = [subprocess.CompletedProcess([], 0, stderr=""),
                                    subprocess.CompletedProcess([], 0),
                                    subprocess.CompletedProcess([], 0, stdout=b"plan"),
                                    subprocess.CompletedProcess([], 0, stderr=""),
                                    subprocess.CompletedProcess([], 1, stderr="")]
            g.package_update("adguard", system=True)
            self.assertIn("--defaultno", self.run.call_args.args[0])
            self.assertEqual(self.ui.notes[-1], "Cancelled.")
            self.assertFalse(any("--yes" in call.args[0] for call in self.run.call_args_list))

    def test_package_failure_cannot_report_success(self):
        self.run.return_value = subprocess.CompletedProcess([], 1)
        with self.assertRaises(RuntimeError):
            g.run("apt-get", "update", stream=True)
        self.assertFalse(self.ui.notes)
        self.assertIs(self.run.call_args.kwargs["stdin"], subprocess.DEVNULL)

    def test_token_not_in_arguments_or_results(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(g, "APP", Path(folder)), \
                patch.object(g, "ALPINE", False), patch.object(g, "replace_env") as replace, \
                patch.object(g, "admin_file", side_effect=[b"ADMIN_TOKEN=''\n", None]):
            (Path(folder) / ".env").write_text("ADMIN_TOKEN=''\n")
            self.run.side_effect = [subprocess.CompletedProcess([], 0, stderr="a" * 28),
                                    subprocess.CompletedProcess([], 1, stderr="")]
            with self.assertRaises(RuntimeError):
                g.admin_token()
            replace.assert_not_called()
            self.assertNotIn("a" * 28, str(self.run.call_args_list) + str(self.ui.notes))
            self.assertIn("--passwordbox", self.run.call_args.args[0])

    def test_plain_modes(self):
        opts = Namespace(install=False, provision=False, text=False, check=False)
        with patch.dict(g.os.environ, TERM="xterm"), patch.object(g.os, "access", return_value=True), \
                patch.object(g.os, "get_terminal_size", return_value=g.os.terminal_size((80, 24))):
            self.assertTrue(g.use_screen(opts))
            for mode in ("check", "provision", "install", "text"):
                setattr(opts, mode, True)
                self.assertFalse(g.use_screen(opts))
                setattr(opts, mode, False)


class Nine(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.opts = Namespace(haos=None, approved=None, install=False, check=True)
        self.mock = lambda key: stack.enter_context(patch.object(g, key))
        self.run = self.mock("run")
        self.download = self.mock("download")
        stack.enter_context(patch.object(g, "ALPINE", False))

    def test_zigbee_buttons(self):
        current = ("2.14.4", "2.14.4", False)
        newer = ("2.14.4", "2.14.5", True)
        for candidate, count, expected in ((current, 2, ["system"]), (newer, 0, ["app"]),
                                           (newer, 2, ["all", "app", "system"])):
            _, actions = g.dashboard_options(g.Z2M, candidate, count, "Healthy")
            self.assertEqual(list(dict(actions)), expected + ["advanced"])
            if candidate == newer:
                self.assertEqual(dict(actions)["app"], "Update Zigbee2MQTT")

    def test_startup_status_and_dynamic_actions(self):
        local = ("1.0.0", "1.0.1", True)
        for name in g.NAMES.keys() - {"haos"}:
            summary, actions = g.dashboard_options(name, local, 3, "Healthy")
            self.assertIn("1.0.0", summary)
            self.assertIn("1.0.1", summary)
            self.assertEqual(actions[0][0], "all")
            self.assertEqual("system" in dict(actions), name not in g.APT)
            for candidate, count, health in ((None, 1, "Healthy"), (local, 1, "Check failed"),
                                              (("1", "1", False), 0, "Healthy")):
                _, choices = g.dashboard_options(name, candidate, count, health)
                self.assertEqual(choices, [("advanced", "Advanced options")])
        self.assertEqual(g.dashboard_options("adguard", local, None, "Healthy")[1][0][0], "app")

    def test_preview_blocks_changes(self):
        self.opts.preview_menu = True
        self.opts.check = False
        self.mock("detect").return_value = "adguard"
        scan = self.mock("scan")
        scan.return_value = (("1", "2", True), 1, "Healthy")
        self.mock("menu").side_effect = ["app", "system", "all", "advanced", "exit"]
        self.mock("advanced").return_value = "retry"
        perform = self.mock("perform")
        with patch.object(sys.stdin, "isatty", return_value=True), patch.object(sys.stdout, "isatty", return_value=True):
            g.dispatch(self.opts)
        self.assertEqual(scan.call_count, 2)
        perform.assert_not_called()
        self.run.assert_not_called()

    def test_failed_application_blocks_upgrade(self):
        self.mock("health")
        self.mock("migration").side_effect = RuntimeError("bad catalog")
        packages = self.mock("system_count")
        self.assertEqual(g.scan(g.NPM), (None, None, "Healthy"))
        packages.assert_not_called()

    def test_update_everything_stops_on_cancel_or_failure(self):
        apply = self.mock("application")
        packages = self.mock("package_update")
        apply.side_effect = [None, RuntimeError("failed"), True]
        candidate = ("1", "2", True)
        self.opts.check = False
        g.perform("adguard", "all", self.opts, candidate)
        self.assertRaises(RuntimeError, g.perform, "adguard", "all", self.opts, candidate)
        packages.assert_not_called()
        self.mock("health")
        g.perform("adguard", "all", self.opts, candidate)
        packages.assert_called_once_with("adguard", system=True)

    def test_haos_dynamic_menu_and_cancel(self):
        mac = "02:03:04:05:06:07"
        responses = []
        for latest in ("18.4", "18.5"):
            data = {"exited": 1, "exitcode": 0, "out-data": "version: 18.4\nversion_latest: " + latest}
            responses.extend([f"net0: virtio={mac},bridge=vmbr0".encode(), json.dumps(data)])
        self.run.side_effect = responses
        menu = self.mock("menu")
        menu.return_value = "exit"
        g.haos("123", mac, False)
        self.assertEqual([k for k, _ in menu.call_args.args[-1]], ["core", "backups", "retry"])
        self.assertEqual(self.run.call_count, 4)

    def test_dashboard_apt_preview_no_deploy(self):
        self.mock("apt_source").return_value = "https://example.org"
        self.mock("health")
        self.run.side_effect = [b"", b"install ok installed", b"  Candidate: 1.2", b"1.2",
                                b"install ok installed", b"  Candidate: 1.2", b"1.2",
                                b"2 upgraded, 0 newly installed"]
        self.assertEqual(g.scan("mqtt"), (("1.2", "1.2", False), 2, "Healthy"))
        self.assertEqual(self.run.call_args.args[-1], "--simulate")

    def test_apt_system_guard(self):
        self.mock("confirm").return_value = True
        self.mock("apt_source").return_value = "https://example.org"
        self.run.return_value = b"Inst jellyfin-server [1] (2 repo)\n"
        self.assertRaisesRegex(RuntimeError, "packages changed", g.package_update, "jellyfin", system=True)
        self.assertIn("--simulate", self.run.call_args.args)

    def test_package_count_and_failed_scan(self):
        self.run.return_value = b"12 upgraded, 0 newly installed, 0 to remove"
        self.assertEqual(g.system_count("mqtt", True), 12)
        self.run.return_value = b"unexpected result"
        self.assertRaises(RuntimeError, g.system_count, "mqtt", True)
        self.mock("health")
        self.mock("migration").return_value = ("1", "1", False)
        self.assertEqual(g.scan("adguard"), (("1", "1", False), None, "Healthy"))

    def test_apk_dashboard(self):
        self.run.side_effect = [b"", b"", b"", b"", b"zigbee2mqtt-2.1.0-r0 x86_64 [upgradable]", b"zigbee2mqtt-2.0.0-r0"]
        with patch.object(g, "ALPINE", True):
            self.assertEqual(g.package_update(g.Z2M, check=True, dashboard=True), ("2.0.0-r0", "2.1.0-r0", True))

    def test_system_only_skips_unrelated_restart(self):
        self.mock("confirm").return_value = True
        unit = self.mock("unit")
        health = self.mock("health")
        g.package_update("adguard", system=True)
        unit.assert_not_called()
        health.assert_called_once()

    def test_routing(self):
        names = {line.split()[0] for line in (ROOT / "policy/applications.tsv").read_text().splitlines()
                 if line.split()[1] in ("vm", "ct")}
        self.assertEqual(names, set(g.NAMES))
        detect = self.mock("detect")
        version = self.mock("execute")
        packages = self.mock("package_update")
        signed = self.mock("migration")
        haos = self.mock("haos")
        for name in names - {"haos"}:
            detect.return_value = name
            g.dispatch(self.opts)
            self.assertTrue(self.opts.check)
        self.assertEqual(version.call_count, 1)
        self.assertEqual(packages.call_count, 3)
        self.assertEqual(signed.call_count, 4)
        self.opts.haos = ("123", "02:03:04:05:06:07")
        g.dispatch(self.opts)
        haos.assert_called_once_with(*self.opts.haos, True)
        with patch.object(g, "ALPINE", True):
            for name in g.APK:
                self.opts.haos = None
                self.opts.check = True
                detect.return_value = name
                g.dispatch(self.opts)
                packages.assert_called_with(name, True)

    def test_verified_menu_migration(self):
        self.mock("detect").return_value = "mqtt"
        self.mock("apt_source")
        self.opts.check = False
        self.opts.install = True
        preview = self.mock("latest")
        install = self.mock("install_menu")
        preview.side_effect = RuntimeError("repository mismatch")
        with self.assertRaises(RuntimeError):
            g.dispatch(self.opts)
        preview.assert_called_once_with(["--check"])
        install.assert_not_called()

    def test_linked_profiles(self):
        for profile in g.NAMES.keys() - {"docker", "haos"}:
            marker = "#!/bin/bash -p\nexec /bin/bash -p /opt/proxmoxscripts/" + "a"*64
            marker += "/pilot.sh " + "a"*64 + " update-" + profile + "\n"
            with patch.object(Path, "exists", side_effect=[False, False, True]), \
                    patch.object(Path, "read_text", return_value=marker), \
                    patch.object(g.platform, "freedesktop_os_release", return_value={
                        "ID": "debian", "VERSION_CODENAME": "trixie"}):
                self.assertEqual(g.detect(), profile)
        with patch.object(Path, "exists", return_value=True), self.assertRaises(RuntimeError):
            g.detect()

    def test_key_rotation(self):
        with patch.object(g.platform, "freedesktop_os_release", return_value={
                "ID": "debian", "VERSION_CODENAME": "trixie"}), \
                patch.object(Path, "is_symlink", return_value=False), \
                patch.object(Path, "read_text", return_value="Types: deb\nURIs: https://repo.mosquitto.org/debian\n"
                             "Suites: trixie\nComponents: main\nSigned-By: " + str(Path("/etc/apt/keyrings/mqtt.gpg")) + "\n"), \
                patch.object(Path, "read_bytes", return_value=b"changed"), self.assertRaises(RuntimeError):
            g.apt_source("mqtt")

    def test_apt_preview(self):
        self.mock("apt_source").return_value = "https://example.org"
        def runner(cmd, *args, **kw):
            if cmd == "dpkg-query":
                return b"install ok installed" if "Status" in args[1] else b"1.0"
            if cmd == "apt-cache":
                return b"  Candidate: 2.0\n  Version table:\n     2.0 500\n        500 https://example.org trixie/main amd64 Packages\n"
        self.run.side_effect = runner
        for name in g.APT:
            g.package_update(name, check=True)
            calls = [c.args for c in self.run.call_args_list if "install" in c.args]
            self.assertIn("--simulate", calls[-1])
            self.assertTrue(all(n + "=2.0" in calls[-1] for n in g.APT[name]))
        g.apt_source.return_value = "https://wrong.example.org"
        with self.assertRaises(RuntimeError):
            g.package_update("mqtt", check=True)

    def test_apk_preview(self):
        with patch.object(g, "ALPINE", True):
            g.package_update("vaultwarden", check=True)
        self.assertEqual(self.run.call_args.args, ("apk", "upgrade", *g.APK["vaultwarden"], "--simulate"))

    def test_haos_identity_and_read_only(self):
        mac = "02:03:04:05:06:07"
        self.run.return_value = b"net0: virtio=11:22:33:44:55:66,bridge=vmbr0"
        with self.assertRaises(RuntimeError):
            g.haos("123", mac, True)
        self.run.assert_called_once_with("qm", "config", "123")
        response = json.dumps({"exitcode": 0, "exited": 1, "out-data": "version: 18.4\nversion_latest: 18.5\n"})
        self.run.side_effect = [f"net0: virtio={mac},bridge=vmbr0".encode(), response] * 2
        g.haos("123", mac, True)
        self.assertTrue(all(c.args[-1] == "info" for c in self.run.call_args_list if "exec" in c.args))

    def test_catalog_scope(self):
        signed = self.root / "updates.json"
        row = dict(app=g.Z2M, arch="amd64", os="debian", sha256="a" * 64, **{"from": "2.14.4", "to": "2.14.5"})
        def save():
            signed.write_text(json.dumps(dict(project=g.PROJECT, release="v0.3.0", transitions=[row])))
        save()
        with patch.object(g.platform, "machine", return_value="x86_64"):
            self.assertEqual(g.catalog(self.root, g.Z2M, "2.14.4", signed), row)
            self.assertIsNone(g.catalog(self.root, g.NPM, "2.14.4", signed))
            self.assertIsNone(g.catalog(self.root, g.Z2M, "2.14.5", signed))
            row["to"] = "2.13.0"
            save()
            with self.assertRaises(RuntimeError):
                g.catalog(self.root, g.Z2M, "2.14.4", signed)
            self.run.side_effect = RuntimeError("bad signature")
            with self.assertRaises(RuntimeError):
                g.catalog(self.root, g.Z2M, "2.14.4", signed)
        self.download.assert_not_called()

    def test_real_install_only_signature(self):
        kit = ROOT / "release/v0.2.0"
        def download(url, path, size):
            if url.endswith("latest"):
                path.write_text(json.dumps(dict(tag_name="v0.2.0", draft=False, prerelease=False,
                                               html_url=f"https://github.com/{g.PROJECT}/releases/tag/v0.2.0")))
            else:
                shutil.copyfile(kit / url.split("/")[-1], path)
        def verify(*args, data):
            self.assertEqual(args[:3], ("ssh-keygen", "-Y", "verify"))
            subprocess.run(args, input=data, check=True)
        self.download.side_effect = download
        self.run.side_effect = verify
        self.assertIsNone(g.catalog(self.root, "adguard", "1.0.2", None))
        self.assertEqual(self.download.call_count, 3)

    def fixture(self, app, number):
        repo, prefix = g.PUBLISHERS[app]
        tag = prefix + number
        name = "AdGuardHome_linux_amd64.tar.gz"
        data = dict(tag_name=tag, draft=False, prerelease=False,
                    html_url=f"https://github.com/{repo}/releases/tag/{tag}",
                    assets=[dict(name=name, state="uploaded", digest="sha256:" + "a"*64,
                                 browser_download_url=f"https://github.com/{repo}/releases/download/{tag}/{name}")])
        image = dict(name=tag, digest="sha256:" + "b"*64)
        def fetch(url, path, limit):
            if "docker.com" in url:
                self.assertEqual(url, "https://hub.docker.com/v2/repositories/crocodilestick/calibre-web-automated/tags/" + tag)
                value = image
            elif "/git/ref/" in url:
                self.assertEqual(url, f"https://api.github.com/repos/{repo}/git/ref/tags/{tag}")
                value = dict(ref="refs/tags/" + tag, object=dict(type="commit", sha="c"*40))
            else:
                self.assertEqual(url, f"https://api.github.com/repos/{repo}/releases/latest")
                value = data
            path.write_text(json.dumps(value))
        self.download.side_effect = fetch
        return data

    def test_unsigned_discovery(self):
        with patch.dict(g.ROOTS, {g.CWA: self.root}):
            for app in (g.NPM, g.Z2M, g.CWA):
                self.fixture(app, "4.2.3")
                row = g.publisher(self.root, app, g.BASELINE[app])
                self.assertEqual(row["unsigned"], "4.2.3")
                self.assertEqual(row["to"] if app == g.CWA else row["commit"],
                                 "b"*64 if app == g.CWA else "c"*40)
        self.run.assert_not_called()

    def test_image_version_and_history(self):
        with patch.dict(g.ROOTS, {g.CWA: self.root}):
            self.assertRaises(RuntimeError, g.image_candidate, g.BASELINE[g.CWA], "4.0.8", "a"*64)
            self.assertRaises(RuntimeError, g.image_candidate, "b"*64, "4.2.0", "a"*64)
            (self.root / ".pxs-release").write_text("4.1.0 " + "b"*64)
            self.assertRaises(RuntimeError, g.image_candidate, "b"*64, "4.0.9", "a"*64)
            self.assertEqual(g.image_candidate("b"*64, "4.2.0", "a"*64)["to"], "a"*64)
            (self.root / ".pxs-history").write_text("a"*64)
            self.assertRaises(RuntimeError, g.image_candidate, "b"*64, "4.2.0", "a"*64)

    def test_fresh_source_builds_include_git(self):
        for app in (g.Z2M, g.NPM):
            script = (ROOT / "install" / (app + "-install.sh")).read_text()
            deps = script.replace("\\\n", " ").split("Installed Dependencies")[0]
            self.assertRegex(deps, r"apt(?:-get)? install -y [^\n]*\bgit\b")
        self.assertNotIn("git", (ROOT / "install/zigbee2mqtt-install.sh").read_text().split("setup_alpine()")[1])

    def test_git_preflight_read_only_and_current(self):
        self.mock("health")
        self.mock("catalog").return_value = None
        self.mock("publisher").return_value = None
        self.mock("current_version").return_value = "2.0.0"
        consent = self.mock("confirm")
        consent.return_value = False
        with patch.dict(g.ROOTS, {g.NPM: self.root, g.Z2M: self.root}), \
                patch.object(shutil, "which", return_value=None) as which:
            for app in (g.NPM, g.Z2M):
                self.opts.check = True
                g.migration(app, self.opts)
                consent.assert_not_called()
                self.opts.check = False
                g.migration(app, self.opts)
                consent.assert_called_once()
                consent.reset_mock()
            which.return_value = "/usr/bin/git"
            g.migration(g.NPM, self.opts)
            consent.assert_not_called()
        self.run.assert_not_called()

    def test_git_install_plan_cancel_and_success(self):
        consent = self.mock("confirm")
        consent.side_effect = [True, False, True, True]
        with patch.object(shutil, "which", side_effect=[None, None, "/usr/bin/git"]):
            self.assertFalse(g.ensure_source_git(False))
            self.assertEqual(self.run.call_count, 2)
            self.assertIn("--simulate", self.run.call_args.args)
            self.assertTrue(g.ensure_source_git(False))
        calls = [c.args for c in self.run.call_args_list]
        self.assertEqual(calls[-4], ("apt-get", "--error-on=any", "update"))
        self.assertEqual(calls[-2], ("apt-get", "--no-remove", "--no-install-recommends", "install", "git", "-y"))
        self.assertEqual(calls[-1], ("git", "--version"))

    def test_git_failure_stops_before_source_fetch(self):
        self.mock("health")
        self.mock("current_version").return_value = g.BASELINE[g.Z2M]
        self.mock("catalog").return_value = None
        self.fixture(g.Z2M, "2.14.5")
        self.mock("unsigned_consent").return_value = True
        self.mock("confirm").return_value = True
        fetch = self.mock("official_source")
        deploy = self.mock("deploy")
        self.opts.check = False
        with patch.dict(g.ROOTS, {g.Z2M: self.root}), patch.object(Path, "read_text", return_value=""), \
                patch.object(shutil, "which", return_value=None):
            for failed in range(4):
                self.run.side_effect = [b""] * failed + [RuntimeError("APT failed")]
                with self.assertRaisesRegex(RuntimeError, "APT failed|still missing"):
                    g.migration(g.Z2M, self.opts)
        fetch.assert_not_called()
        deploy.assert_not_called()

    def test_git_tag_changed(self):
        self.run.return_value = b"d"*40
        self.assertRaisesRegex(RuntimeError, "tag changed", g.official_source,
                               self.root, g.NPM, "2.17.2", "c"*40)
        self.assertFalse(any("archive" in call.args for call in self.run.call_args_list))

    def test_unsigned_confirmation_gate(self):
        self.mock("health")
        self.mock("current_version").return_value = g.BASELINE[g.Z2M]
        self.mock("catalog").return_value = None
        self.fixture(g.Z2M, "2.14.5")
        warning = self.mock("unsigned_consent")
        confirm = self.mock("confirm")
        fetch = self.mock("official_source")
        build = self.mock("node_build")
        deploy = self.mock("deploy")
        self.run.return_value = b"1"
        with patch.dict(g.ROOTS, {g.Z2M: self.root}), patch.object(Path, "read_text", return_value=""), \
                patch.object(shutil, "which", return_value="git"):
            g.migration(g.Z2M, self.opts)
            warning.assert_not_called()
            self.opts.check = False
            warning.return_value = False
            g.migration(g.Z2M, self.opts)
            warning.assert_called_once_with(g.Z2M, "2.14.5", "c"*40)
            confirm.assert_not_called()
            warning.return_value = True
            confirm.return_value = False
            g.migration(g.Z2M, self.opts)
            fetch.assert_not_called()
            deploy.assert_not_called()
            confirm.return_value = True
            g.migration(g.Z2M, self.opts)
            fetch.assert_called_once()
            build.assert_called_once()
            deploy.assert_called_once_with(g.Z2M, self.root, build.return_value, "2.14.5")

    def test_text_warning(self):
        for tty, response in ((False, "y"), (True, ""), (True, "y")):
            with patch.object(sys.stdin, "isatty", return_value=tty), patch("builtins.input", return_value=response):
                if tty:
                    self.assertEqual(g.unsigned_consent(g.NPM, "2.17.2", "a"*40), bool(response))
                else:
                    self.assertRaises(RuntimeError, g.unsigned_consent, g.NPM, "2.17.2", "a"*40)

    def test_patch_rules(self):
        self.mock("platform").machine.return_value = "x86_64"
        for target in ("1.0.1", "1.0.2"):
            self.fixture("adguard", target)
            self.assertIsNone(g.publisher(self.root, "adguard", "1.0.2"))
        self.fixture("adguard", "1.1.0")
        self.assertEqual(g.publisher(self.root, "adguard", "1.0.2")["to"], "1.1.0")
        data = self.fixture("adguard", "1.0.3")
        self.assertEqual(g.publisher(self.root, "adguard", "1.0.2")["sha256"], "a"*64)
        for key, value in (("prerelease", True), ("draft", True), ("html_url", "other"),
                           ("assets", []), ("assets", data["assets"] * 2)):
            with patch.dict(data, {key: value}), self.assertRaises(RuntimeError):
                g.publisher(self.root, "adguard", "1.0.2")
        data["assets"][0]["browser_download_url"] = "https://invalid.example"
        self.assertRaises(RuntimeError, g.publisher, self.root, "adguard", "1.0.2")

    def test_verify_before_execution(self):
        archive = self.root / "source.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for file in ("AdGuardHome", "AdGuardHome.sig", "README.md"):
                item = tarfile.TarInfo("./AdGuardHome/" + file)
                item.size = 1
                tar.addfile(item, io.BytesIO(b"a"))
        verify = self.mock("verify")
        check = self.mock("current_version")
        verify.side_effect = RuntimeError("bad signature")
        with self.assertRaises(RuntimeError):
            g.adguard_binary(self.root, archive, "1.0.3")
        check.assert_not_called()
        verify.side_effect = None
        (self.root / "adguard-verified").rename(self.root / "bad-sig")
        check.return_value = "1.0.2"
        with self.assertRaises(RuntimeError):
            g.adguard_binary(self.root, archive, "1.0.3")
        (self.root / "adguard-verified").rename(self.root / "bad-version")
        check.return_value = "1.0.3"
        path = g.adguard_binary(self.root, archive, "1.0.3")
        self.assertFalse((path / "README.md").exists())

    def test_catalog_failure_never_falls_through(self):
        self.mock("health")
        self.mock("current_version").return_value = "2.17.1"
        self.mock("catalog").side_effect = RuntimeError("bad catalog")
        discover = self.mock("publisher")
        with patch.dict(g.ROOTS, {g.NPM: self.root}), self.assertRaisesRegex(RuntimeError, "bad catalog"):
            g.migration(g.NPM, self.opts)
        discover.assert_not_called()

    def test_vendor_patch_preview_cancel_and_install(self):
        self.mock("health")
        self.mock("verify")
        self.mock("current_version").return_value = "1.0.2"
        self.mock("catalog").return_value = None
        self.mock("publisher").return_value = dict(to="1.0.3", arch="amd64", sha256="a"*64)
        self.mock("adguard_binary").return_value = self.root
        deploy = self.mock("deploy")
        confirm = self.mock("confirm")
        self.run.return_value = b"100"
        with patch.dict(g.ROOTS, {"adguard": self.root}), patch.object(shutil, "which", return_value="gpgv"), \
                patch.object(Path, "read_text", return_value=""):
            g.migration("adguard", self.opts)
            confirm.assert_not_called()
            self.opts.check = False
            confirm.return_value = False
            g.migration("adguard", self.opts)
            deploy.assert_not_called()
            confirm.return_value = True
            g.migration("adguard", self.opts)
            deploy.assert_called_once_with("adguard", self.root, self.root, "1.0.3")

    def test_archive_integrity_failure(self):
        with patch.object(g, "ROOTS", {"adguard": self.root / "app"}):
            g.ROOTS["adguard"].mkdir()
            self.mock("health")
            self.mock("current_version").return_value = "1.0.2"
            self.mock("verify")
            self.mock("shutil").which.return_value = "/usr/bin/gpgv"
            self.mock("catalog").return_value = dict(to="1.0.3", sha256="a"*64, arch="amd64")
            self.mock("confirm").return_value = True
            deploy = self.mock("deploy")
            self.opts.check = False
            self.download.side_effect = RuntimeError("bad digest")
            with patch.object(Path, "read_text", return_value=""), self.assertRaisesRegex(RuntimeError, "digest"):
                g.migration("adguard", self.opts)
            deploy.assert_not_called()
            self.assertFalse(list(self.root.glob(".pxs-stage-*")))

    def test_adguard_restore(self):
        app, staged = self.root / "app", self.root / "stage"
        for folder, value in ((app, "old"), (staged, "new")):
            folder.mkdir()
            (folder / "AdGuardHome").write_text(value)
            (folder / "AdGuardHome.sig").write_text(value)
        (app / "config").write_text("original")
        self.run.side_effect = lambda *args, **kwargs: shutil.copytree(*args[-2:])
        self.mock("unit")
        self.mock("health").side_effect = [RuntimeError("bad start"), None]
        with self.assertRaises(RuntimeError):
            g.deploy("adguard", app, staged, "1.0.3")
        self.assertEqual((app / "AdGuardHome").read_text(), "old")
        self.assertEqual((app / "config").read_text(), "original")

    def test_install_paths_and_key_material(self):
        lock = (ROOT / "policy/artifacts.lock").read_text()
        for name, digest in g.KEY_HASH.items():
            self.assertIn(digest, (ROOT / "install/docker-guest.sh").read_text() if name == "docker" else lock)
        self.assertIn(g.BASELINE[g.CWA], lock)
        self.assertIn("updates/guest.py", (ROOT / "vendor/core/lxc/install.func").read_text())
        self.assertEqual((ROOT / "vm/docker-vm.sh").read_text().count("$GUEST_MENU:/root/pxs-menu.py"), 2)
        self.assertIn("--haos", (ROOT / "vm/haos-vm.sh").read_text())
        self.assertEqual(hashlib.sha256((ROOT / "updates/guest.py").read_bytes()).hexdigest(),
                         (ROOT / "policy/execution.tsv").read_text().split("updates/guest.py\tsha256 ")[1][:64])


class Dockhand(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.pin = "a" * 64
        self.cid = "b" * 64
        self.state = {"version": "1.0.61", "history": [self.pin], "owner": "c" * 64,
                      "port": 3000, "connected": False}
        self.release = dict(tag_name="v1.0.61", draft=False, prerelease=False,
                            html_url="https://github.com/Finsys/dockhand/releases/tag/v1.0.61")
        self.image = dict(name="v1.0.61", digest="sha256:" + self.pin)
        self.calls = []
        self.code = b"200"
        self.project = None
        stack.enter_context(patch.object(g, "DH", self.root / "dockhand"))
        stack.enter_context(patch.object(g, "health"))
        stack.enter_context(patch.object(g, "dh_port", return_value=3000))
        self.free = stack.enter_context(patch.object(g, "dh_port_free"))
        stack.enter_context(patch.object(g, "download", self.fetch))
        self.run = stack.enter_context(patch.object(g, "run", side_effect=self.command))
        self.original = g.dh_local
        self.local = stack.enter_context(patch.object(g, "dh_local", return_value=(None, None, False)))
        self.trust = stack.enter_context(patch.object(g, "unsigned_consent", return_value=True))
        self.confirm = stack.enter_context(patch.object(g, "confirm", return_value=True))

    def fetch(self, url, path, size):
        data = {"https://api.github.com/repos/Finsys/dockhand/releases/latest": self.release,
                "https://hub.docker.com/v2/repositories/fnsys/dockhand/tags/" + self.release["tag_name"]: self.image}
        path.write_text(json.dumps(data[url]))

    def command(self, *args, **kw):
        self.calls.append(args)
        if args[:2] == ("docker", "version"):
            return b"28.0.1"
        if args[:2] == ("docker", "image"):
            return json.dumps(["fnsys/dockhand@" + self.image["digest"]]).encode()
        if args[:2] == ("docker", "compose") and "up" in args:
            self.assertIn("--no-build", args)
            self.assertEqual(args[args.index("--pull")+1], "never")
            self.project = json.loads(kw["data"])["services"]["dockhand"]
            config = json.loads((g.DH / "pxs.json").read_bytes())
            self.local.return_value = (config, self.cid, True)
        if args[0] == "curl":
            self.assertIn("--noproxy", args)
            return self.code
        return b""

    def test_setup_then_connect(self):
        g.dockhand("dh-install")
        self.trust.assert_called_once_with("dockhand", "1.0.61", self.pin)
        self.assertEqual(self.project["image"], g.DH_IMAGE + self.pin)
        self.assertEqual(self.project["ports"], ["127.0.0.1:3000:3000"])
        self.assertNotIn("docker.sock", str(self.project))
        self.assertRaisesRegex(RuntimeError, "Enable authentication", g.dockhand, "dh-connect")
        self.assertNotIn("docker.sock", str(self.project))
        self.code = b"401"
        g.dockhand("dh-connect")
        self.assertIn("/var/run/docker.sock:/var/run/docker.sock", self.project["volumes"])

    def test_refuse_changed_auth(self):
        self.local.return_value = self.state, self.cid, True
        with patch.object(g, "dh_probe", side_effect=[True, False]):
            self.assertRaises(RuntimeError, g.dockhand, "dh-connect")
        self.assertIsNone(self.project)

    def test_cancel_both_prompts(self):
        for first in (True, False):
            self.trust.return_value = first
            self.confirm.return_value = False
            g.dockhand("dh-install")
        self.assertFalse(g.DH.exists())
        self.assertFalse(any(c[1] == "pull" for c in self.calls))

    def test_refuse_wrong_image_before_setup(self):
        self.run.side_effect = lambda *a, **kw: b"[]" if a[1] == "image" else self.command(*a, **kw)
        self.assertRaisesRegex(RuntimeError, "digest", g.dockhand, "dh-install")
        self.assertFalse(g.DH.exists())

    def test_release_validation(self):
        self.assertIsNone(g.publisher(self.root, "dockhand", self.state))
        for values in ({"prerelease": True}, {"draft": True}, {"tag_name": "latest"},
                       {"html_url": "https://example.org/"}):
            with patch.dict(self.release, values):
                self.assertRaises(RuntimeError, g.publisher, self.root, "dockhand", None)
        for values in ({"digest": "sha256:" + "a"*63}, {"digest": "sha256:" + "b"*64},
                       {"name": "v1.0.62"}):
            with patch.dict(self.image, values):
                self.assertRaises(RuntimeError, g.publisher, self.root, "dockhand", self.state)
        self.assertRaises(RuntimeError, g.publisher, self.root, "dockhand",
                          dict(self.state, version="1.0.62"))

    def test_update_and_backup(self):
        g.dockhand("dh-install")
        self.image.update(name="v1.0.62", digest="sha256:" + "d"*64)
        self.release.update(tag_name="v1.0.62", html_url=self.release["html_url"][:-1]+"2")
        actions = [("advanced", "Advanced")]
        g.dh_options(actions)
        self.assertEqual(actions[0][0], "dh-update")
        g.dockhand("dh-update")
        self.assertTrue(any(c[0] == "tar" for c in self.calls))
        self.assertEqual(self.project["image"], g.DH_IMAGE + "d"*64)
        self.assertEqual(self.local.return_value[0]["history"], [self.pin, "d"*64])

    def test_remove_retains_data(self):
        g.dockhand("dh-install")
        g.dockhand("dh-remove")
        self.assertEqual(self.calls[-2:], [("docker", "stop", self.cid), ("docker", "rm", self.cid)])
        self.assertTrue((g.DH / "data").is_dir())
        self.assertTrue((g.DH / "pxs.json").is_file())

    def test_network_failure_does_not_block_engine_menu(self):
        self.local.return_value = self.state, self.cid, True
        actions = [("app", "Docker"), ("advanced", "Advanced")]
        with patch.object(g, "download", side_effect=OSError):
            self.assertIn("check failed", g.dh_options(actions))
        self.assertEqual([a[0] for a in actions], ["app", "dh-manage", "advanced"])

    def test_managed_identity_and_unexpected_port(self):
        g.DH.mkdir()
        (g.DH / "data").mkdir()
        g.dh_write(self.state)
        item = {"Config": {"Labels": {"pxs.owner": self.state["owner"], "com.docker.compose.service": "dockhand"},
                           "Image": "fnsys/dockhand@sha256:" + self.pin},
                "HostConfig": {"PortBindings": {"3000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "3000"}]}},
                "Mounts": [{"Source": str(g.DH / "data"), "Destination": str(g.DH / "data")}],
                "State": {"Running": True}}
        def inspect(*args):
            if args[1] == "ps":
                return self.cid.encode()
            if args[1] == "network":
                if args[2] == "ls":
                    return b"pxs-dockhand_default"
                return json.dumps([{"Labels": {"com.docker.compose.project": g.DH_PROJECT},
                                    "Driver": "bridge", "Containers": {self.cid: {}}}]).encode()
            return json.dumps([item]).encode()
        self.run.side_effect = inspect
        original_stat = Path.stat
        def guest_stat(path, **kw):
            info = list(original_stat(path, **kw))
            info[4] = 0
            info[0] &= ~0o077
            return os.stat_result(info)
        with patch.object(Path, "stat", guest_stat):
            self.assertEqual(self.original(), (self.state, self.cid, True))
            item["HostConfig"]["PortBindings"]["3000/tcp"][0]["HostIp"] = "0.0.0.0"
            self.assertRaises(RuntimeError, self.original)

    def test_failed_backup_restarts_original(self):
        g.dockhand("dh-install")
        self.image.update(name="v1.0.62", digest="sha256:" + "d"*64)
        self.release.update(tag_name="v1.0.62", html_url=self.release["html_url"][:-1]+"2")
        def fail(*args, **kw):
            if args[0] == "tar":
                raise RuntimeError("disk full")
            return self.command(*args, **kw)
        self.run.side_effect = fail
        self.assertRaisesRegex(RuntimeError, "disk full", g.dockhand, "dh-update")
        self.assertEqual(self.calls[-1], ("docker", "start", self.cid))
        self.assertEqual(json.loads((g.DH / "pxs.json").read_bytes())["history"], [self.pin])

    def test_no_unmanaged_adoption(self):
        with patch.object(g, "dh_local", self.original):
            self.run.side_effect = lambda *a, **kw: self.cid.encode() if a[1] == "ps" else b""
            self.assertRaises(RuntimeError, g.dh_local)
            self.assertFalse(g.DH.exists())

    def test_occupied_port_and_wrong_guest(self):
        self.free.side_effect = RuntimeError("occupied")
        self.assertRaises(RuntimeError, g.dockhand, "dh-install")
        self.assertRaises(RuntimeError, g.perform, "mqtt", "dh-install", None, None)
        self.trust.assert_not_called()
        self.assertFalse(g.DH.exists())

    def test_menu_preview(self):
        with patch.object(g, "perform") as perform, patch.object(g, "details"), \
                patch.object(g, "scan", return_value=(("1", "1", False), 0, "Healthy")), \
                patch.object(g, "menu", side_effect=["dh-install", "exit"]) as menu, \
                patch.object(sys.stdin, "isatty", return_value=True), patch.object(sys.stdout, "isatty", return_value=True):
            g.dashboard("docker", Namespace(preview_menu=True))
            self.assertIn(("dh-install", "Install Dockhand"), menu.call_args.args[2])
            perform.assert_not_called()


if __name__ == "__main__":
    unittest.main()
