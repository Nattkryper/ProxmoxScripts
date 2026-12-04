import unittest
from test_framework import WorkflowTests, ROOT, VALID

# Share the fixture without inheriting and rerunning every framework test.
class ApplicationTests(unittest.TestCase):
    setUp = WorkflowTests.setUp
    mock = WorkflowTests.mock
    run_script = WorkflowTests.run_script

    def test_entry_points_preview(self):
        template = VALID[-1] if "_amd64.tar" in VALID[-1] else VALID[-1].replace(".tar", "_amd64.tar")
        api = self.root / "pvesh"
        api.write_text(api.read_text().replace(VALID[-1], template))
        for payload in sorted((ROOT / "lxc").glob("*.guest.sh")):
            application = payload.name.split(".")[0]
            with self.subTest(application=application):
                (self.root / "queue").write_text(f"default\nlocal-lvm\n{template}\nvmbr0\n")
                result = self.run_script("script", "-qec", f"bash install.sh --app {application}", "/dev/null")
                self.assertEqual(result.returncode, 0, result)
                self.assertIn(f"Experimental {application} (--dry-run)", (self.root / "dialog").read_text())
                self.assertFalse((self.root / "mutation").exists())

    def test_nginx_proxy_manager_rejects_debian_12_template(self):
        template = "local:vztmpl/debian-12-standard_amd64.tar.zst"
        api = self.root / "pvesh"
        api.write_text(api.read_text().replace(VALID[-1], template))
        (self.root / "queue").write_text(f"default\nlocal-lvm\n{template}\nvmbr0\n")
        result = self.run_script("script", "-qec", "bash install.sh --app nginx-proxy-manager", "/dev/null")
        self.assertEqual(result.returncode, 2, result)
        self.assertIn("requires Debian 13", result.stdout)
        self.assertFalse((self.root / "mutation").exists())

    def test_jellyfin_uses_reviewed_upstream_release(self):
        for command in ("apt-get", "extrepo", "systemctl", "install"):
            self.mock(command, 'printf "%s %s\n" "${0##*/}" "$*" >> "$STATE/jellyfin-log"')
        self.mock("apt-cache", 'printf "%s\n" "$APT_MADISON"')
        self.env["APT_MADISON"] = (
            " jellyfin | 12.5+deb13 | https://repo.jellyfin.org/debian trixie/main amd64 Packages\n"
            " jellyfin | 12.4+deb13 | https://mirror.invalid/debian trixie/main amd64 Packages"
        )
        missing = self.run_script("bash", "lxc/jellyfin.guest.sh")
        self.assertNotEqual(missing.returncode, 0, missing)
        self.assertNotIn("systemctl", (self.root / "jellyfin-log").read_text())
        self.env["APT_MADISON"] += (
            "\n jellyfin | 12.4+deb13 | https://repo.jellyfin.org/debian trixie/main amd64 Packages"
        )
        success = self.run_script("bash", "lxc/jellyfin.guest.sh")
        self.assertEqual(success.returncode, 0, success)
        self.assertIn("apt-get install -y jellyfin=12.4+deb13", (self.root / "jellyfin-log").read_text())

    def apply_mock(self, confirmation="101", fail="", occupied=""):
        self.env.update(FAIL_PCT=fail, OCCUPIED=occupied)
        self.mock("pct", '''
echo "$*" >> "$STATE/pct-log"
if [[ $1 == exec ]]; then cat > "$STATE/guest-input"; fi
[[ $1 != "$FAIL_PCT" ]]
''')
        (self.root / "queue").write_text(confirmation + "\n")
        # Exercise the post-validation action directly without needing real root.
        return self.run_script("bash", "-c", """
set -euo pipefail
ROOT=$STATE NODE=pve-test app=fixture action=--apply summary=install
mkdir -p "$ROOT/lxc"
ln -sfn "$PROJECT/lib" "$ROOT/lib"
echo fixture > "$ROOT/lxc/fixture.guest.sh"
source lib/common.sh
source lib/ui.sh
source lib/host.sh
source lxc/apps.sh
app_finish 101 jellyfin-101 2 2048 16 local-lvm local:vztmpl/debian-13-standard_amd64.tar.zst vmbr0 dhcp '' '' Etc/UTC
""")

    def test_confirmed_scope(self):
        result = self.apply_mock()
        self.assertEqual(result.returncode, 0, result)
        calls = (self.root / "pct-log").read_text().splitlines()
        self.assertEqual([call.split()[:2] for call in calls], [["create", "101"], ["start", "101"], ["exec", "101"]])
        self.assertIn("--unprivileged 1", calls[0])
        self.assertIn("--rootfs local-lvm:16", calls[0])
        self.assertEqual((self.root / "guest-input").read_text(), "fixture\n")

    def test_cancel_and_collision(self):
        for confirmation, occupied in [("cancel", ""), ("102", ""), ("101", "101")]:
            self.apply_mock(confirmation, occupied=occupied)
            self.assertFalse((self.root / "pct-log").exists())

    def test_provision_failure_preserves_guest(self):
        for fail, expected in [("create", 1), ("start", 2), ("exec", 3)]:
            result = self.apply_mock(fail=fail)
            self.assertNotEqual(result.returncode, 0)
            calls = (self.root / "pct-log").read_text().splitlines()
            self.assertEqual(len(calls), expected)
            self.assertFalse(any("destroy" in call for call in calls))
            (self.root / "pct-log").unlink()

if __name__ == "__main__":
    unittest.main(defaultTest="ApplicationTests")
