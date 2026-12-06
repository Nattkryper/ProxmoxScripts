import os
import re
from secrets import token_hex
from shutil import copyfile
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALID = ["101", "debian-101", "2", "1024", "8", "vmbr0", "dhcp", "", "",
         "Etc/UTC", "local-lvm", "local:vztmpl/debian-13-standard.tar.zst"]


def config(*args, data=None):
    return subprocess.run(["python3", "lib/config.py", *args], cwd=ROOT,
                          text=True, capture_output=True, input=data, timeout=10)


class ConfigurationTests(unittest.TestCase):
    def test_defaults_and_static_network(self):
        self.assertEqual(config("validate", *VALID).returncode, 0)
        values = VALID.copy()
        values[6:9] = ["192.0.2.12/24", "192.0.2.1", "4094"]
        self.assertEqual(config("validate", *values).returncode, 0)

    def test_reject_invalid_fields_without_echoing_input(self):
        for index, value in [(0, "99"), (0, "0101"), (1, "$(touch /tmp/no)"),
                             (2, "129"), (3, "127"), (4, "0"), (5, "vmbr0,tag=5"),
                             (6, "192.0.2.0/24"), (6, "2001:db8::1/64"),
                             (7, "192.0.2.1"), (8, "4095"), (9, "../UTC"),
                             (10, "-storage"), (11, "local:vztmpl/ubuntu-24.tar.zst")]:
            with self.subTest(index=index, value=value):
                values = VALID.copy()
                values[index] = value
                result = config("validate", *values)
                self.assertEqual(result.returncode, 1, result)
                self.assertIn("[ERROR]", result.stderr)
                self.assertNotIn("touch /tmp/no", result.stderr)

    def test_reject_off_subnet_gateway(self):
        values = VALID.copy()
        values[6:8] = ["192.0.2.12/24", "198.51.100.1"]
        self.assertEqual(config("validate", *values).returncode, 1)

    def test_invalid_proxmox_response(self):
        for data in ["{", "[]", "99"]:
            self.assertEqual(config("id", data=data).returncode, 1)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = dict(os.environ, PATH=f"{self.root}:/usr/bin:/bin",
                        TERM="xterm", STATE=str(self.root), PROJECT=str(ROOT), TMPDIR=self.temp.name)
        self.mock("hostname", "echo pve-test")
        self.mock("pveversion", 'echo "${PVE_VERSION:-pve-manager/9.0.0/mock}"')
        self.mock("pvesh", r'''
printf '%s\n' "$*" >> "$STATE/api"
[[ $1 == get ]] || exit 99
[[ $2 != "${FAIL_ENDPOINT:-}" ]] || exit 1
case "$2" in
  /cluster/nextid)
    [[ ${CLAIM_AT_REVIEW:-} != 1 || ! -f $STATE/confirmed ]] || exit 1
    [[ ${3:-} != --vmid || ${4:-} != "${OCCUPIED:-}" ]] || exit 1
    if [[ ${3:-} == --vmid ]]; then echo "$4"; else echo 101; fi ;;
  /nodes/pve-test/storage)
    if [[ ${SPACE_LOST_AT_REVIEW:-} == 1 && -f $STATE/confirmed ]]; then FREE_BYTES=1; fi
    printf '[{"storage":"local-lvm","active":1,"enabled":1,"content":"rootdir","avail":%s},{"storage":"local","active":1,"enabled":1,"content":"iso,vztmpl"},{"storage":"offline","active":0,"enabled":1,"content":"rootdir,vztmpl","avail":99999999999}]\n' "${FREE_BYTES:-100000000000}" ;;
  /nodes/pve-test/storage/local/content)
    echo '[{"volid":"local:vztmpl/debian-13-standard.tar.zst"},{"volid":"local:vztmpl/ubuntu-24.tar.zst"}]' ;;
  /nodes/pve-test/network)
    if [[ ${NO_BRIDGES:-} == 1 ]]; then echo "[]"; exit 0; fi
    echo '[{"iface":"vmbr0","active":1,"type":"bridge"},{"iface":"eth0","active":1,"type":"eth"},{"iface":"vmbr1","active":0,"type":"bridge"}]' ;;
  *) exit 99 ;;
esac
''')
        self.mock("whiptail", r'''
printf '%s\n' "$*" >> "$STATE/dialog"
case "$3" in
  --defaultno) [[ ${CONFIRM:-no} == yes ]] || exit 1; touch "$STATE/confirmed" ;;
  --menu|--inputbox)
    IFS= read -r answer < "$STATE/queue"
    sed -i '1d' "$STATE/queue"
    case "$answer" in
      cancel) exit 1 ;;
      escape) exit 255 ;;
      error) exit 3 ;;
    esac
    printf '%s\n' "$answer" >&2 ;;
esac
''')
        for program in ("pct", "qm", "pvesm", "pveam"):
            self.mock(program, 'touch "$STATE/mutation"; exit 99')

    def mock(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/bash\nset -eu\n" + body + "\n")
        path.chmod(0o755)

    def run_script(self, *args, cwd=ROOT):
        return subprocess.run(args, cwd=cwd, env=self.env, stdin=subprocess.DEVNULL,
                              text=True, capture_output=True, timeout=15)

    def menu(self, *answers):
        (self.root / "queue").write_text("\n".join(answers) + "\n")
        result = self.run_script("script", "-qec", "bash install.sh --dry-run", "/dev/null")
        self.assertFalse((self.root / "mutation").exists())
        return result

    def test_default_dry_run(self):
        result = self.menu("host", "lxc", "default", "local-lvm", VALID[-1], "vmbr0", "exit")
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.root / "dialog").read_text()
        for item in ("pve-manager/9.0.0/mock", "Dry run", "CPU cores: 2", "Container: unprivileged"):
            self.assertIn(item, dialogs)
        for excluded in ("offline", "ubuntu", "eth0", "vmbr1"):
            self.assertNotIn(excluded, dialogs)
        self.assertIn("get /cluster/nextid --vmid 101", (self.root / "api").read_text())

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
        choices = answers or ["default", "local-lvm", VALID[-1], "vmbr0"]
        cwd = self.root / "isolated"
        cwd.mkdir()
        copyfile(ROOT / "lxc/mosquitto.sh", cwd / "mosquitto.sh")
        command = "bash ./mosquitto.sh"
        if invocation == "contents":
            cwd = self.root / "empty"
            cwd.mkdir()
            command = 'bash -c "$(cat ../isolated/mosquitto.sh)" mosquitto.sh'
        elif invocation == "menu":
            cwd = ROOT
            choices = ["mosquitto", *choices, "exit"]
            command = "bash install.sh"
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

    def test_menu_starts_standalone_preview(self):
        result = self.broker(invocation="menu")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Mosquitto LXC (experimental)", (self.root / "dialog").read_text())
        self.assertFalse((self.root / "pct.log").exists())

    def test_broker_static_plan(self):
        result = self.broker(answers=["advanced", "local-lvm", VALID[-1], "vmbr0",
                                     "105", "guest", "1", "512", "2",
                                     "192.0.2.12/24", "192.0.2.1", "45", "Etc/UTC"])
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.root / "dialog").read_text()
        self.assertIn("ip=192.0.2.12/24,firewall=1,gw=192.0.2.1,tag=45", dialogs)
        self.assertFalse((self.root / "pct.log").exists())

    def test_broker_rejects_off_subnet_gateway(self):
        result = self.broker(answers=["advanced", "local-lvm", VALID[-1], "vmbr0",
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

    def test_advanced_static_plan(self):
        result = self.menu("lxc", "advanced", "local-lvm", VALID[-1], "vmbr0", "105", "guest",
                           "4", "2048", "16", "192.0.2.12/24", "192.0.2.1", "45", "Etc/UTC", "exit")
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.root / "dialog").read_text()
        for item in ("Guest ID: 105", "IPv4: 192.0.2.12/24", "Gateway: 192.0.2.1", "VLAN: 45"):
            self.assertIn(item, dialogs)

    def test_cancel_and_escape(self):
        result = self.menu("lxc", "cancel", "escape")
        self.assertEqual(result.returncode, 0, result)
        self.assertFalse((self.root / "api").exists())

    def test_dialog_error(self):
        result = self.menu("error")
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("Whiptail failed", result.stdout)

    def test_no_terminal(self):
        result = self.run_script("bash", "install.sh")
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("interactive terminal", result.stderr)

    def test_unsupported_host(self):
        self.env["PVE_VERSION"] = "pve-manager/8.4.0/mock"
        result = self.menu("exit")
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("Proxmox VE 9 is required", result.stdout)

    def test_occupied_id(self):
        self.env["OCCUPIED"] = "101"
        result = self.menu("lxc", "default", "local-lvm", VALID[-1], "vmbr0")
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("could not be confirmed free", result.stdout)

    def test_insufficient_disk(self):
        self.env["FREE_BYTES"] = "1"
        result = self.menu("lxc", "default", "local-lvm", VALID[-1], "vmbr0")
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("insufficient free space", result.stdout)

    def test_failed_discovery(self):
        self.env["FAIL_ENDPOINT"] = "/nodes/pve-test/storage/local/content"
        result = self.menu("lxc", "default")
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("Could not query /nodes/pve-test/storage/local/content", result.stdout)

    def test_no_available_bridge(self):
        self.env["NO_BRIDGES"] = "1"
        result = self.menu("lxc", "default", "local-lvm", VALID[-1])
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("No eligible choices", result.stdout)

    def test_invalid_advanced_plan_returns_to_menu(self):
        result = self.menu("lxc", "advanced", "local-lvm", VALID[-1], "vmbr0", "101", "guest",
                           "0", "2048", "16", "dhcp", "", "Etc/UTC", "exit")
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.root / "dialog").read_text()
        self.assertIn("Invalid configuration", dialogs)
        self.assertNotIn("Dry run", dialogs)
        self.assertNotIn("--vmid", (self.root / "api").read_text())

    def test_unknown_selection(self):
        result = self.menu("lxc", "default", "missing-storage")
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("unknown selection", result.stdout)

    def test_bootstrap_pin_download_failure_and_cleanup(self):
        self.mock("curl", r'''
[[ $1 == --disable && $* == *"--proto =https"* ]]
while [[ $1 != --output ]]; do shift; done
out=$2
url=$3
base="https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/$REVISION/"
[[ $url == "$base"* ]] || exit 99
file=${url#"$base"}
printf '%s\n' "$file" >> "$STATE/downloads"
if [[ $file == "${FAIL_FILE:-}" ]]; then echo partial > "$out"; exit 22; fi
cp -- "$PROJECT/$file" "$out"
''')
        self.env["REVISION"] = "a" * 40
        invalid = self.run_script("bash", "bootstrap.sh", "main")
        self.assertEqual(invalid.returncode, 2, invalid)
        self.assertFalse((self.root / "downloads").exists())
        args = ("bash", "bootstrap.sh", self.env["REVISION"], "--help")
        result = self.run_script(*args)
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Usage: bash install.sh", result.stdout)
        self.assertEqual(len((self.root / "downloads").read_text().splitlines()), 7)
        self.assertFalse(list(self.root.glob("proxmoxscripts.*")))
        self.env["FAIL_FILE"] = "lib/ui.sh"
        result = self.run_script(*args)
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("Could not download lib/ui.sh", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(list(self.root.glob("proxmoxscripts.*")))


if __name__ == "__main__":
    unittest.main()
