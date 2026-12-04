import json
import os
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
    [[ ${3:-} != --vmid || ${4:-} != "${OCCUPIED:-}" ]] || exit 1
    if [[ ${3:-} == --vmid ]]; then echo "$4"; else echo 101; fi ;;
  /nodes/pve-test/storage)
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

    def nic_fixture(self):
        net = self.root / "net"
        self.env["NIC_SYS_CLASS_NET"] = str(net)
        for name in ("eno1/device", "eno2/device", "vmbr0", "lo"):
            (net / name).mkdir(parents=True)
        self.mock("ethtool", r'''
printf '%s\n' "$*" >> "$STATE/queries"
[[ $# == 2 && $1 == -k && $2 == eno2 ]] || { touch "$STATE/mutation"; exit 99; }
cat "$STATE/features"
''')
        return self.root / "features"

    def test_pinned_launcher_nic_preview(self):
        self.mock_bootstrap()
        self.nic_fixture().write_text(
            "Features for eno2:\ntcp-segmentation-offload: on\n"
            "generic-segmentation-offload: off\ngeneric-receive-offload: on [fixed]\n")
        (self.root / "queue").write_text("tools\neno2\nexit\n")
        result = self.run_script("script", "-qec", 'bash bootstrap.sh "$REVISION" --dry-run', "/dev/null")
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.root / "dialog").read_text()
        self.assertIn("eno1  eno2", dialogs)
        self.assertNotIn("vmbr0", dialogs)
        self.assertIn("generic-receive-offload: on [fixed]", dialogs)
        self.assertIn("large-receive-offload: unsupported / unreported", dialogs)
        self.assertIn("Proposed changes on eno2 (preview only)\ntcp-segmentation-offload: on -> off 20 76", dialogs)
        self.assertEqual((self.root / "queries").read_text(), "-k eno2\n")
        self.assertFalse((self.root / "mutation").exists())

    def test_pinned_launcher_runtime_entry(self):
        self.mock_bootstrap()
        self.nic_fixture()
        # Replace only the operating-system boundary of the pinned Python helper.
        # Keep selection, downloaded source, runtime plan and confirmation intact.
        self.mock("python3", r'''
[[ $1 == -I && -s $2 && $2 == "$TMPDIR"/proxmoxscripts.*/tools/nic_runtime.py ]]
exec /usr/bin/python3 -I "$STATE/runtime_fixture.py" "$2" "$3" "$4"
''')
        (self.root / "runtime_fixture.py").write_text("""
import importlib.util
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("runtime", sys.argv[1])
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)
root = Path(os.environ["STATE"])
class Driver:
    def __init__(self, iface):
        assert iface == "eno2"
        self.iface = iface
        self.device = ["pci/test", "2", "mock"]
    def read(self):
        return json.loads((root / "driver").read_text())
    def write(self, changes):
        (root / "driver").write_text(json.dumps({**self.read(), **changes}))
        return 0

def answer(prompt):
    print(prompt)
    return os.environ["ANSWER"]

with patch("builtins.input", answer):
    runtime.workflow(Driver(sys.argv[3]), sys.argv[2], root / "snapshot")
""")
        feature = "generic-receive-offload"
        (self.root / "driver").write_text('{"generic-receive-offload":"on"}')
        for action, answer, expected in [("apply", "wrong", "on"), ("apply", "apply eno2", "off"),
                                         ("restore", "restore eno2", "on")]:
            self.env["ANSWER"] = answer
            (self.root / "queue").write_text("eno2\n")
            result = self.run_script("script", "-qec",
                                     f'bash bootstrap.sh "$REVISION" --nic-{action}', "/dev/null")
            self.assertEqual(result.returncode, 0, result)
            self.assertIn(f"Type '{action} eno2'", result.stdout)
            self.assertEqual(json.loads((self.root / "driver").read_text())[feature], expected)

    def test_nic_no_change(self):
        self.nic_fixture().write_text("Features for eno2:\ntcp-segmentation-offload: off\n"
                                      "large-receive-offload: off [fixed]\n")
        result = self.menu("tools", "eno2", "exit")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("(preview only)\nNone", (self.root / "dialog").read_text())

    def test_nic_cancel_and_empty_inventory(self):
        self.nic_fixture()
        self.assertEqual(self.menu("tools", "cancel", "tools", "escape", "exit").returncode, 0)
        for name in ("eno1", "eno2"):
            (self.root / "net" / name / "device").rmdir()
        self.assertEqual(self.menu("tools", "exit").returncode, 0)
        self.assertIn("No eligible physical interfaces", (self.root / "dialog").read_text())
        self.assertFalse((self.root / "queries").exists())

    def test_nic_read_failure(self):
        features = self.nic_fixture()
        for output, diagnostic in [(None, "Could not read offloads"), ("", "Unexpected ethtool report")]:
            with self.subTest(output=output):
                if output is not None:
                    features.write_text(output)
                result = self.menu("tools", "eno2")
                self.assertEqual(result.returncode, 1, result)
                self.assertIn(diagnostic, result.stdout)
                self.assertNotIn("Proposed changes", (self.root / "dialog").read_text())

    def mock_bootstrap(self):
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

    def test_bootstrap_pin_download_failure_and_cleanup(self):
        self.mock_bootstrap()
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
