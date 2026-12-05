import hashlib
import shlex
import shutil
import subprocess
import unittest

from test_framework import ROOT, VALID, WorkflowTests

APPS = ("jellyfin", "zigbee2mqtt", "vaultwarden", "nginx-proxy-manager")
TEMPLATE = "local:vztmpl/debian-13-standard_amd64.tar.zst"


class ApplicationTests(unittest.TestCase):
    mock = WorkflowTests.mock
    run_script = WorkflowTests.run_script

    def setUp(self):
        WorkflowTests.setUp(self)
        api = self.root / "pvesh"
        api.write_text(api.read_text().replace(VALID[-1], TEMPLATE))
        self.mock("id", 'echo "${MOCK_UID:-0}"')
        self.mock("dpkg", 'echo "${MOCK_ARCH:-amd64}"')
        self.mock("curl", 'touch "$STATE/helper-download"; exit 99')
        self.mock("git", 'touch "$STATE/helper-download"; exit 99')
        self.addCleanup(lambda: self.assertFalse((self.root / "helper-download").exists()))

    def run_standalone(self, app, *args, from_contents=False, terminal=True, stdin=None):
        category = "vm" if app == "calibre-web-automated" else "lxc"
        file = ROOT / category / f"{app}.sh"
        isolated = self.root / "isolated"
        isolated.mkdir(exist_ok=True)
        for previous in isolated.glob("*.sh"):
            previous.unlink()
        copy = shutil.copyfile(file, isolated / file.name)
        launcher = ["bash", "-c", file.read_text(), "--"] if from_contents else ["bash", str(copy)]
        if from_contents:
            copy.unlink()
        command = [*launcher, *args]
        if terminal:
            command = ["script", "-qec", shlex.join(command), "/dev/null"]
        return subprocess.run(command, cwd=isolated, env=self.env, input=stdin if stdin is not None else "",
                              text=True, capture_output=True, timeout=15)

    def queue(self, *answers, template=TEMPLATE):
        values = ("default", "local-lvm", template, "vmbr0", *answers)
        (self.root / "queue").write_text("\n".join(values) + "\n")

    def test_all_lxc_previews_from_isolated_file_and_contents(self):
        for app in APPS:
            for from_contents in (False, True):
                with self.subTest(app=app, from_contents=from_contents):
                    self.queue()
                    result = self.run_standalone(app, from_contents=from_contents)
                    self.assertEqual(result.returncode, 0, result)
                    self.assertIn(f"Experimental {app} (--dry-run)", (self.root / "dialog").read_text())
                    self.assertFalse((self.root / "mutation").exists())

    def test_compatibility_entry_points_select_the_standalone(self):
        self.mock("curl", r"""
while [[ $1 != --output ]]; do shift; done
out=$2
file=${3#https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/}
[[ $file == lxc/jellyfin.sh ]]
printf '%s\n' "$file" >> "$STATE/downloads"
cp -- "$PROJECT/$file" "$out"
""")
        for args in (
            ("bash", "install.sh", "--app", "jellyfin", "--help"),
            ("bash", "bootstrap.sh", "a" * 40, "--app", "jellyfin", "--help"),
        ):
            result = self.run_script(*args)
            self.assertEqual(result.returncode, 0, result)
            self.assertIn("Usage: bash jellyfin.sh", result.stdout)
        self.assertEqual((self.root / "downloads").read_text(), "lxc/jellyfin.sh\n")

    def test_nginx_proxy_manager_rejects_debian_12_template(self):
        template = TEMPLATE.replace("debian-13", "debian-12")
        api = self.root / "pvesh"
        api.write_text(api.read_text().replace(TEMPLATE, template))
        self.queue(template=template)
        result = self.run_standalone("nginx-proxy-manager")
        self.assertEqual(result.returncode, 2, result)
        self.assertIn("requires Debian 13", result.stdout)
        self.assertFalse((self.root / "mutation").exists())

    def test_advanced_static_ip_and_storage_checks(self):
        values = ("advanced", "local-lvm", TEMPLATE, "vmbr0", "105", "media",
                  "4", "2048", "16", "192.0.2.12/24", "192.0.2.1", "45", "Etc/UTC")
        for free_bytes, status in (("100000000000", 0), ("1", 2)):
            self.env["FREE_BYTES"] = free_bytes
            (self.root / "queue").write_text("\n".join(values) + "\n")
            result = self.run_standalone("jellyfin")
            self.assertEqual(result.returncode, status, result)
        self.assertIn("ip=192.0.2.12/24,gw=192.0.2.1,tag=45,firewall=1",
                      (self.root / "dialog").read_text())
        self.assertFalse((self.root / "mutation").exists())

    def test_lxc_preflight_contract(self):
        self.queue()
        self.env["MOCK_UID"] = "1000"
        result = self.run_standalone("jellyfin", "--apply")
        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("requires root", result.stdout)
        self.env["MOCK_ARCH"] = "arm64"
        result = self.run_standalone("jellyfin")
        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("amd64 PVE host", result.stdout)
        self.assertFalse((self.root / "api").exists())

    def record_pct(self):
        self.mock("pct", '''
echo "$*" >> "$STATE/pct-log"
if [[ $1 == exec ]]; then cat > "$STATE/guest-input"; fi
[[ $1 != "${FAIL_PCT:-}" ]]
''')

    def test_confirmed_lxc_scope_and_readable_guest(self):
        self.record_pct()
        for app in APPS:
            self.queue("101")
            result = self.run_standalone(app, "--apply", from_contents=True)
            self.assertEqual(result.returncode, 0, result)
            log = self.root / "pct-log"
            calls = log.read_text().splitlines()
            self.assertEqual([line.split()[:2] for line in calls], [["create", "101"], ["start", "101"], ["exec", "101"]])
            self.assertIn("--unprivileged 1", calls[0])
            self.assertNotIn("--features", calls[0])
            payload = (self.root / "guest-input").read_text()
            self.assertIn("apt-get", payload)
            self.assertIn("/etc/proxmoxscripts-app", payload)
            self.assertEqual(self.run_script("bash", "-n", str(self.root / "guest-input")).returncode, 0)
            log.unlink()

    def test_cancel_and_collision_do_not_mutate(self):
        self.record_pct()
        for answer, occupied in (("cancel", ""), ("102", ""), ("101", "101")):
            self.env["OCCUPIED"] = occupied
            self.queue(answer)
            self.run_standalone("jellyfin", "--apply")
            self.assertFalse((self.root / "pct-log").exists())

    def test_provision_failure_preserves_guest(self):
        self.record_pct()
        for fail, expected in (("create", 1), ("start", 2), ("exec", 3)):
            self.env["FAIL_PCT"] = fail
            self.queue("101")
            result = self.run_standalone("jellyfin", "--apply")
            self.assertNotEqual(result.returncode, 0, result)
            log = self.root / "pct-log"
            calls = log.read_text().splitlines()
            self.assertEqual(len(calls), expected)
            self.assertFalse(any("destroy" in call for call in calls))
            log.unlink()

    def test_jellyfin_uses_reviewed_upstream_release(self):
        self.record_pct()
        self.queue("101")
        result = self.run_standalone("jellyfin", "--apply")
        self.assertEqual(result.returncode, 0, result)
        for command in ("apt-get", "extrepo", "systemctl", "install"):
            self.mock(command, 'printf "%s %s\n" "${0##*/}" "$*" >> "$STATE/jellyfin-log"')
        self.mock("apt-cache", 'printf "%s\n" "$APT_MADISON"')
        self.env["APT_MADISON"] = (
            " jellyfin | 12.5+deb13 | https://repo.jellyfin.org/debian trixie/main amd64 Packages\n"
            " jellyfin | 12.4+deb13 | https://mirror.invalid/debian trixie/main amd64 Packages"
        )
        script = str(self.root / "guest-input")
        self.assertNotEqual(self.run_script("bash", script).returncode, 0)
        self.assertNotIn("systemctl", (self.root / "jellyfin-log").read_text())
        self.env["APT_MADISON"] += (
            "\n jellyfin | 12.4+deb13 | https://repo.jellyfin.org/debian trixie/main amd64 Packages"
        )
        result = self.run_script("bash", script)
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("apt-get install -y jellyfin=12.4+deb13", (self.root / "jellyfin-log").read_text())

    def configure_cwa(self):
        self.env.update(MOCK_UID="1000", DOCKER_HOST="unix:///var/run/docker.sock")
        self.env.pop("DOCKER_CONTEXT", None)
        self.mock("docker", '''
[[ $1 == --host && $2 == unix:///var/run/docker.sock && $3 == compose ]]
printf '%s\n' "$*" >> "$STATE/docker-log"
case "${*: -2}" in
  'version --short') echo 2.40.3 ;;
  'config -q') cat > "$STATE/preview-yaml" ;;
  'up -d') touch "$STATE/docker-start" ;;
  *) exit 99 ;;
esac
''')

    def test_cwa_previews_in_isolation_without_project_writes(self):
        self.configure_cwa()
        directory = self.root / "deployment"
        for from_contents in (False, True):
            result = self.run_standalone("calibre-web-automated", str(directory), from_contents=from_contents)
            self.assertEqual(result.returncode, 0, result)
            yaml = (self.root / "preview-yaml").read_text()
            self.assertIn("sha256:5e00373854247750cc3e4479b492ae09293ff5e06ed10177f226634d97888679", yaml)
            self.assertIn("127.0.0.1:8083:8083", yaml)
            self.assertEqual(yaml.count("create_host_path: false"), 3)
            self.assertFalse(directory.exists())
            self.assertFalse((self.root / "docker-start").exists())

    def test_cwa_apply_requires_confirmation_and_preserves_data(self):
        self.configure_cwa()
        directory = self.root / "deployment"
        apply = ("calibre-web-automated", "--apply", str(directory))
        result = self.run_standalone(*apply, stdin="wrong\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertFalse(directory.exists())
        self.assertFalse((self.root / "docker-start").exists())
        confirmation = "proxmoxscripts-cwa-" + hashlib.sha256(str(directory).encode()).hexdigest()[:16] + "\n"
        result = self.run_standalone(*apply, from_contents=True, stdin=confirmation)
        self.assertEqual(result.returncode, 0, result)
        self.assertTrue((self.root / "docker-start").exists())
        compose = (directory / "compose.yaml").read_text()
        self.assertEqual(compose, (self.root / "preview-yaml").read_text())
        config = directory / "state/config/fixture"
        config.write_text("private data")
        (self.root / "docker-start").unlink()
        result = self.run_standalone(*apply, stdin=confirmation)
        self.assertEqual(result.returncode, 0, result)
        self.assertTrue((self.root / "docker-start").exists())
        self.assertEqual(config.read_text(), "private data")
        (self.root / "docker-start").unlink()
        self.env["CWA_PORT"] = "18083"
        result = self.run_standalone(*apply, stdin=confirmation)
        self.assertNotEqual(result.returncode, 0, result)
        self.assertFalse((self.root / "docker-start").exists())
        self.assertEqual((directory / "compose.yaml").read_text(), compose)

    def test_cwa_rejects_a_remote_docker_socket(self):
        self.configure_cwa()
        self.env["DOCKER_HOST"] = "tcp://example.invalid:2375"
        result = self.run_standalone("calibre-web-automated", str(self.root / "deploy"))
        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("local Unix Docker socket", result.stdout)
        self.assertFalse((self.root / "docker-log").exists())


if __name__ == "__main__":
    unittest.main(defaultTest="ApplicationTests")
