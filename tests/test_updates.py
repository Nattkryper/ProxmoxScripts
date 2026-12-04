import unittest

from test_framework import WorkflowTests


class UpdatePlanTests(unittest.TestCase):
    setUp = WorkflowTests.setUp
    mock = WorkflowTests.mock
    run_script = WorkflowTests.run_script

    def plan(self, application, variant, ctid="101", unprivileged="1"):
        self.env.update(VARIANT=variant, UNPRIVILEGED=unprivileged)
        self.mock("pct", '''
printf '%s\n' "$*" >> "$STATE/pct-calls"
case "$1" in
  config) printf 'unprivileged: %s\nostype: debian\n' "$UNPRIVILEGED" ;;
  exec)
    [[ $3 == --keep-env && $4 == 0 && $5 == -- ]]
    case "$6" in
      cat) [[ $7 == /etc/proxmoxscripts-app ]]; printf '%s\n' "$VARIANT" ;;
      systemctl) [[ $7 == cat ]] ;;
      *) exit 99 ;;
    esac ;;
  *) exit 99 ;;
esac
''')
        return self.run_script("bash", "update/lxc-plan.sh", application, ctid)

    def test_only_reads_reviewed_variant(self):
        for application, variant in (
            ("jellyfin", "jellyfin-debian-apt"),
            ("zigbee2mqtt", "zigbee2mqtt-native"),
            ("vaultwarden", "vaultwarden-native-sqlite"),
            ("nginx-proxy-manager", "nginx-proxy-manager-native-sqlite"),
        ):
            with self.subTest(application=application):
                result = self.plan(application, variant)
                self.assertEqual(result.returncode, 0, result)
                self.assertIn(f"Read-only update plan for {application} in CT 101", result.stdout)
                self.assertIn("vzdump 101 --mode stop", result.stdout)
        calls = (self.root / "pct-calls").read_text().splitlines()
        self.assertEqual(len(calls), 12)
        self.assertTrue(all(call.split()[0] in {"config", "exec"} for call in calls))

    def test_rejects_unknown_id_or_app_before_proxmox_access(self):
        for application, ctid in (("unlisted", "101"), ("jellyfin", "--help"), ("jellyfin", "099")):
            self.assertEqual(self.plan(application, "", ctid).returncode, 2)
        self.assertFalse((self.root / "pct-calls").exists())

    def test_rejects_wrong_variant_privileged_and_unidentified(self):
        for variant, unprivileged in (("vaultwarden-native-sqlite", "1"), ("", "1"), ("jellyfin-debian-apt", "0")):
            result = self.plan("jellyfin", variant, unprivileged=unprivileged)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("vzdump", result.stdout)


if __name__ == "__main__":
    unittest.main(defaultTest="UpdatePlanTests")
