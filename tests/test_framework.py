import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALID = ["101", "debian-101", "2", "1024", "8", "vmbr0", "dhcp", "", "",
         "Etc/UTC", "local-lvm", "local:vztmpl/debian-13-standard_13.1-1_amd64.tar.zst"]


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
        self.mock("id", 'echo "${TEST_UID:-0}"')
        self.mock("dpkg", "echo amd64")
        self.mock("pveversion", 'echo "${PVE_VERSION:-pve-manager/9.0.0/mock}"')
        self.mock("pvesh", r'''
printf '%s\n' "$*" >> "$STATE/api"
[[ $1 == get ]] || exit 99
[[ $2 != "${FAIL_ENDPOINT:-}" ]] || exit 1
case "$2" in
  /cluster/nextid)
    [[ ${3:-} != --vmid || ${4:-} != "${OCCUPIED:-}" ]] || exit 1
    if [[ ${3:-} == --vmid && ${CLAIM_ON_FETCH:-0} == 1 && -f $STATE/fetched ]]; then exit 1; fi
    if [[ ${3:-} == --vmid ]]; then echo "$4"; else echo 101; fi ;;
  /nodes/pve-test/storage)
    printf '[{"storage":"local-lvm","active":1,"enabled":1,"content":"rootdir","avail":%s},{"storage":"local","active":1,"enabled":1,"content":"iso,vztmpl"},{"storage":"offline","active":0,"enabled":1,"content":"rootdir,vztmpl","avail":99999999999}]\n' "${FREE_BYTES:-100000000000}" ;;
  /nodes/pve-test/storage/local/content)
    echo '[{"volid":"local:vztmpl/debian-13-standard_13.1-1_amd64.tar.zst"},{"volid":"local:vztmpl/ubuntu-24.tar.zst"}]' ;;
  /nodes/pve-test/network)
    if [[ ${NO_BRIDGES:-} == 1 ]]; then echo "[]"; exit 0; fi
    echo '[{"iface":"vmbr0","active":1,"type":"bridge"},{"iface":"eth0","active":1,"type":"eth"},{"iface":"vmbr1","active":0,"type":"bridge"}]' ;;
  *) exit 99 ;;
esac
''')
        self.mock("whiptail", r'''
printf '%s\n' "$*" >> "$STATE/dialog"
case "$3" in
  --textbox) cat -- "$4" >> "$STATE/preview" ;;
  --defaultno)
    IFS= read -r answer < "$STATE/queue"
    sed -i '1d' "$STATE/queue"
    [[ $answer == yes ]] || exit 1 ;;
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

    def run_script(self, *args):
        return subprocess.run(args, cwd=ROOT, env=self.env, stdin=subprocess.DEVNULL,
                              text=True, capture_output=True, timeout=15)

    def menu(self, *answers, apply=False, expect_mutation=False):
        (self.root / "queue").write_text("\n".join(answers) + "\n")
        flag = "--apply" if apply else "--dry-run"
        result = self.run_script("script", "-qec", f"bash install.sh {flag}", "/dev/null")
        self.assertEqual((self.root / "mutation").exists(), expect_mutation, result)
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

    def prepare_adguard_apply(self):
        self.mock("curl", r'''
[[ $* == *"--proto =https"* && ${!#} == *"/v1.0.0/AdGuardHome_linux_amd64.tar.gz" ]]
while [[ $1 != --output ]]; do shift; done
echo archive > "$2"
touch "$STATE/fetched"
''')
        self.mock("sha256sum", r'''
read -r digest asset
[[ ${BAD_CHECKSUM:-0} == 0 && $digest == 19e023d98eb42eb1cdbfd6e4b6ebc937dade59e969506c62eafb3a3d6d2c1e4f && -s $asset ]]
''')
        self.mock("tar", r'''
[[ $1 == -xOzf && -s $2 && $3 == ./AdGuardHome/AdGuardHome ]]
echo binary
''')
        self.mock("pct", r'''
touch "$STATE/mutation"
printf '%s\n' "$*" >> "$STATE/pct.log"
if [[ $1 == push ]]; then [[ -s $3 ]]; fi
[[ $1 != "${FAIL_PCT:-}" ]]
''')
        return ("adguard-home", "default", "local-lvm", VALID[-1], "vmbr0")

    def test_adguard_dry_run(self):
        answers = self.prepare_adguard_apply()
        result = self.menu(*answers, "exit")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("AdGuard Home v1.0.0", (self.root / "dialog").read_text())
        self.assertFalse((self.root / "fetched").exists())

    def test_adguard_confirmation_declined(self):
        answers = self.prepare_adguard_apply()
        result = self.menu(*answers, "no", "exit", apply=True)
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("pct create 101", (self.root / "preview").read_text())
        self.assertFalse((self.root / "fetched").exists())
        self.assertFalse(list(self.root.glob("proxmox-adguard.*")))

    def test_adguard_requires_root(self):
        answers = self.prepare_adguard_apply()
        self.env["TEST_UID"] = "1000"
        result = self.menu(*answers, apply=True)
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("as root", result.stdout)

    def test_adguard_failed_checksum_stops_before_creation(self):
        answers = self.prepare_adguard_apply()
        self.env["BAD_CHECKSUM"] = "1"
        result = self.menu(*answers, "yes", apply=True)
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("checksum verification", result.stdout)
        self.assertFalse(list(self.root.glob("proxmox-adguard.*")))

    def test_adguard_apply(self):
        answers = self.prepare_adguard_apply()
        result = self.menu(*answers, "yes", "exit", apply=True, expect_mutation=True)
        self.assertEqual(result.returncode, 0, result)
        steps = (self.root / "pct.log").read_text().splitlines()
        self.assertEqual([step.split()[0] for step in steps], ["create", "start", "exec", "push", "push", "exec"])
        self.assertIn("--unprivileged 1", steps[0])
        self.assertIn("--rootfs local-lvm:8", steps[0])
        self.assertIn("bridge=vmbr0,ip=dhcp,ip6=manual", steps[0])
        self.assertIn("useradd --system", steps[2])
        self.assertIn("systemctl enable --now adguard-home.service", steps[-1])
        self.assertFalse(list(self.root.glob("proxmox-adguard.*")))

    def test_adguard_detects_guest_id_claimed_after_preview(self):
        answers = self.prepare_adguard_apply()
        self.env["CLAIM_ON_FETCH"] = "1"
        result = self.menu(*answers, "yes", apply=True)
        self.assertEqual(result.returncode, 1, result)
        self.assertTrue((self.root / "fetched").exists())
        self.assertIn("guest ID could not be confirmed free", result.stdout)

    def test_adguard_create_failure_does_not_touch_guest(self):
        answers = self.prepare_adguard_apply()
        self.env["FAIL_PCT"] = "create"
        result = self.menu(*answers, "yes", apply=True, expect_mutation=True)
        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(len((self.root / "pct.log").read_text().splitlines()), 1)

    def test_adguard_partial_failure_leaves_guest_for_review(self):
        answers = self.prepare_adguard_apply()
        self.env["FAIL_PCT"] = "push"
        result = self.menu(*answers, "yes", apply=True, expect_mutation=True)
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("left in place", result.stdout)
        self.assertNotIn("destroy", (self.root / "pct.log").read_text())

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
        self.assertEqual(len((self.root / "downloads").read_text().splitlines()), 8)
        self.assertFalse(list(self.root.glob("proxmoxscripts.*")))
        self.env["FAIL_FILE"] = "lib/ui.sh"
        result = self.run_script(*args)
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("Could not download lib/ui.sh", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(list(self.root.glob("proxmoxscripts.*")))


if __name__ == "__main__":
    unittest.main()
