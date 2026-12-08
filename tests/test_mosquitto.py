import re
from secrets import token_hex
from shutil import copyfile
import unittest

from mock_proxmox import DEBIAN_TEMPLATE, ROOT, MockProxmox


class MosquittoTests(MockProxmox, unittest.TestCase):
    def broker(self, apply=False, confirm=False, invocation="file", answers=None, **env):
        self.env.update(env, CONFIRM="yes" if confirm else "no")
        self.mock("id", 'echo 0')
        self.mock("pct", r'''
printf '%s\n' "$*" >> "$STATE/pct.log"
[[ $1 != "${FAIL_STAGE:-}" ]] || exit 1
if [[ $1 == exec ]]; then cat > "$STATE/guest-script"; fi
''')
        for downloader in ("curl", "wget"):
            self.mock(downloader, 'touch "$STATE/helper-download"; exit 99')
        choices = answers or ["default", "local-lvm", DEBIAN_TEMPLATE, "vmbr0"]
        cwd = self.root / "isolated"
        cwd.mkdir()
        copyfile(ROOT / "lxc/mosquitto.sh", cwd / "mosquitto.sh")
        command = "bash ./mosquitto.sh"
        if invocation == "contents":
            cwd = self.root / "empty"
            cwd.mkdir()
            command = 'bash -c "$(cat ../isolated/mosquitto.sh)" mosquitto.sh'
        (self.root / "queue").write_text("\n".join(choices) + "\n")
        if apply:
            command += " --apply"
        result = self.run_script("script", "-qec", command, "/dev/null", cwd=cwd)
        self.assertFalse((self.root / "helper-download").exists())
        self.assertFalse((self.root / "mutation").exists())
        return result

    def test_contents_defaults_to_dry_run(self):
        result = self.broker(invocation="contents")
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.root / "dialog").read_text()
        self.assertIn("Dry run. No changes.", dialogs)
        self.assertNotIn("--yesno", dialogs)
        self.assertFalse((self.root / "pct.log").exists())

    def test_broker_static_plan(self):
        result = self.broker(answers=["advanced", "local-lvm", DEBIAN_TEMPLATE, "vmbr0",
                                     "105", "guest", "1", "512", "2",
                                     "192.0.2.12/24", "192.0.2.1", "45", "Etc/UTC"])
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.root / "dialog").read_text()
        self.assertIn("ip=192.0.2.12/24,firewall=1,gw=192.0.2.1,tag=45", dialogs)
        self.assertIn("Timezone: UTC", dialogs)
        self.assertFalse((self.root / "pct.log").exists())

    def test_broker_rejects_off_subnet_gateway(self):
        result = self.broker(answers=["advanced", "local-lvm", DEBIAN_TEMPLATE, "vmbr0",
                                     "105", "guest", "1", "512", "2",
                                     "192.0.2.12/24", "198.51.100.1", "", "Etc/UTC"])
        self.assertEqual(result.returncode, 2, result)
        self.assertIn("same-subnet gateway", result.stdout)
        self.assertFalse((self.root / "pct.log").exists())

    def test_broker_default_preview(self):
        self.assertEqual(self.broker().returncode, 0)
        self.assertIn("Password required", (self.root / "dialog").read_text())
        self.assertFalse((self.root / "pct.log").exists())

    def test_broker_cancel_apply(self):
        self.assertEqual(self.broker(apply=True).returncode, 0)
        self.assertIn("--defaultno --yesno", (self.root / "dialog").read_text())
        self.assertFalse((self.root / "pct.log").exists())

    def test_guest_secret_handling(self):
        # Redirect absolute guest paths into a disposable tree. Record external
        # arguments, including password-tool arguments, independently of stdout.
        secret = token_hex(32)
        self.env["TEST_PASSWORD"] = secret
        for directory in ("root", "run", "etc"):
            (self.root / directory).mkdir()
        self.mock("openssl", 'echo "$TEST_PASSWORD"')
        self.mock("apt-get", 'mkdir -p "$STATE/etc/mosquitto/conf.d"')
        self.mock("systemctl", 'echo "$*" >> "$STATE/args"')
        self.mock("mosquitto_passwd", r'''
echo "$*" >> "$STATE/args"
[[ $1 == -U && $(cat "$2") == "mqtt-client:$TEST_PASSWORD" ]]
echo mqtt-client:hashed > "$2"
''')
        self.assertEqual(self.broker(True, True).returncode, 0)
        self.mock("mosquitto_pub", r'''
echo "$*" >> "$STATE/args"
if [[ ! -f $XDG_CONFIG_HOME/mosquitto_pub ]]; then exit 5; fi
[[ $(< "$XDG_CONFIG_HOME/mosquitto_pub") == $'-u mqtt-client\n-P '"$TEST_PASSWORD" ]]
''')
        self.mock("install", r'''
echo "$*" >> "$STATE/args"
if [[ $1 == -o ]]; then shift 4; fi
/usr/bin/install "$@"
''')
        source = (self.root / "guest-script").read_text()
        source = re.sub(r"/(root|etc|run)/", lambda m: str(self.root) + m[0], source)
        path = self.root / "guest.sh"
        path.write_text(source)
        result = self.run_script("bash", str(path))
        self.assertEqual(result.returncode, 0, result.stderr.replace(secret, "[redacted]"))
        self.assertIn("MQTT loopback checks passed", result.stdout)
        self.assertFalse(secret in result.stdout + result.stderr + (self.root / "args").read_text())
        client = self.root / "root/mqtt-client.conf"
        self.assertTrue(secret in client.read_text())
        self.assertEqual(client.stat().st_mode & 0o777, 0o600)
        self.assertFalse(secret in (self.root / "etc/mosquitto/passwd").read_text())
        self.assertEqual(list((self.root / "run").iterdir()), [])

    def test_broker_apply(self):
        result = self.broker(True, True, invocation="contents")
        self.assertEqual(result.returncode, 0, result)
        log = (self.root / "pct.log").read_text()
        self.assertIn("--unprivileged 1", log)
        self.assertTrue(log.splitlines()[0].endswith("--timezone UTC"))
        self.assertIn("firewall=1", log)
        self.assertEqual(log.splitlines()[-2:], ["start 101", "exec 101 --keep-env 0 -- bash -s"])
        guest = (self.root / "guest-script").read_text()
        self.assertIn("allow_anonymous false", guest)
        self.assertIn("password_file /etc/mosquitto/passwd", guest)
        self.assertGreaterEqual((self.root / "api").read_text().count("--vmid 101"), 2)

    def test_guest_id_claimed_during_review(self):
        result = self.broker(True, True, CLAIM_AT_REVIEW="1")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / "pct.log").exists())

    def test_space_lost_during_review(self):
        result = self.broker(True, True, SPACE_LOST_AT_REVIEW="1")
        self.assertEqual(result.returncode, 2, result)
        self.assertIn("Storage capacity", result.stdout)
        self.assertFalse((self.root / "pct.log").exists())

    def test_broker_failed_create_stops(self):
        result = self.broker(True, True, FAIL_STAGE="create")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len((self.root / "pct.log").read_text().splitlines()), 1)

    def test_broker_failed_setup_retains_guest(self):
        result = self.broker(True, True, FAIL_STAGE="exec")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Setup incomplete in CT 101", result.stdout)
        self.assertNotIn("destroy", (self.root / "pct.log").read_text())


if __name__ == "__main__":
    unittest.main()
