from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LauncherTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.stage = Path(directory.name)
        self.launcher = self.stage / "proxmoxscripts.sh"
        shutil.copyfile(ROOT / self.launcher.name, self.launcher)
        self.env = dict(os.environ, PATH=f"{self.stage}:{os.environ['PATH']}",
                        TMPDIR=str(self.stage), FIXTURES=str(ROOT),
                        LAUNCHER_URL="https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/"
                                     "feat/keyboard-vm-wizard/proxmoxscripts.sh")
        curl = self.stage / "curl"
        curl.write_text("""#!/bin/bash
set -eu
if [[ $1 == -qfsS && ${!#} == "$LAUNCHER_URL" ]]; then
  cat -- "$FIXTURES/proxmoxscripts.sh"
  exit
fi
[[ $1 == --disable ]]
if [[ ${!#} == https://github.com/AdguardTeam/AdGuardHome/releases/download/v1.0.0/AdGuardHome_linux_amd64.tar.gz ]]; then
  [[ ${MOCK_ADGUARD_ASSET:-} == 1 ]]
  while [[ $1 != -o ]]; do shift; done
  echo fixture >"$2"
  exit
fi
case "${!#}" in
  https://github.com/home-assistant/operating-system/releases/download/16.3/haos_ova-16.3.qcow2.xz|https://cloud.debian.org/images/cloud/trixie/20261130-2678/debian-13-generic-amd64-20261130-2678.qcow2)
    [[ ${MOCK_VM_ASSET:-0} == 1 ]]
    while [[ $1 != -o ]]; do shift; done
    echo fixture >"$2"
    exit ;;
esac
while [[ $1 != --output ]]; do shift; done
base=https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts
case "$3" in
  "$base/d454f5f3d392e3e71b5358e92aaf79848f777b71/"*)
    path=${3#"$base/d454f5f3d392e3e71b5358e92aaf79848f777b71/"}
    [[ $path == standalone/adguard-home.sh || $path == lxc/* ]] ;;
  "$base/refs/tags/v0.1.0-beta.3/"*)
    path=${3#"$base/refs/tags/v0.1.0-beta.3/"}
    [[ $path != standalone/adguard-home.sh && $path != lxc/* ]] ;;
  *) exit 99 ;;
esac
if [[ ${BAD_DOWNLOAD:-} == partial ]]; then echo partial >"$2"; exit 22; fi
if [[ ${BAD_DOWNLOAD:-} == corrupt ]]; then echo 'echo unexpected-script' >"$2"; exit 0; fi
cp -- "$FIXTURES/$path" "$2"
""")
        curl.chmod(0o755)

    def run_launcher(self, *args):
        result = subprocess.run(["bash", str(self.launcher), *args], cwd=self.stage,
                                env=self.env, capture_output=True, text=True, timeout=10)
        self.assertFalse(list(path for path in self.stage.glob("proxmoxscripts.*") if path.is_dir()))
        return result

    def test_menu_covers_every_script_and_pins_its_checksum(self):
        result = self.run_launcher("--list")
        self.assertEqual(result.returncode, 0, result)
        entries = [row.strip().strip("'").split("|") for row in self.launcher.read_text().splitlines()
                   if row.startswith("  '") and row.count("|") == 4]
        expected = {str(path.relative_to(ROOT)) for folder in ("standalone", "lxc", "vm", "update")
                    for path in (ROOT / folder).glob("*.sh")}
        self.assertEqual({entry[2] for entry in entries}, expected)
        self.assertEqual(len(entries), len(expected))
        self.assertEqual([line.split()[0] for line in result.stdout.splitlines()],
                         [entry[0] for entry in entries])
        for key, _, path, _, digest in entries:
            with self.subTest(tool=key):
                self.assertEqual(sha256((ROOT / path).read_bytes()).hexdigest(), digest)
                help_result = self.run_launcher("--tool", key)
                self.assertEqual(help_result.returncode, 0, help_result)
                self.assertIn("Usage:", help_result.stdout)

    def test_rejects_tool_ids_outside_the_catalogue(self):
        result = self.run_launcher("--tool", "../etc/passwd")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Unknown tool", result.stderr)

    def test_partial_or_corrupt_download_cannot_run(self):
        for error in ("partial", "corrupt"):
            self.env["BAD_DOWNLOAD"] = error
            result = self.run_launcher("--tool", "docker-vm")
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            self.assertIn("Could not download and verify", result.stderr)

    def test_remote_mode_ignores_files_next_to_launcher(self):
        sibling = self.stage / "standalone/docker-vm.sh"
        sibling.parent.mkdir()
        sibling.write_text("echo unexpected-script\n")
        remote_result = self.run_launcher("--tool", "docker-vm")
        self.assertEqual(remote_result.returncode, 0, remote_result)
        self.assertIn("Usage:", remote_result.stdout)
        self.assertNotIn("unexpected-script", remote_result.stdout)
        local_result = self.run_launcher("--local", "--tool", "docker-vm")
        self.assertEqual(local_result.returncode, 0, local_result)
        self.assertEqual(local_result.stdout, "unexpected-script\n")

    def mock_program(self, name, source):
        path = self.stage / name
        path.write_text("#!/bin/bash\nset -eu\n" + source)
        path.chmod(0o755)

    def interactive(self, choices, input_text="\n", use_checkout=False):
        (self.stage / "choices").write_text("\n".join(choices) + "\n")
        self.mock_program("whiptail", r'''
for arg; do printf '<%s>' "$arg"; done >>"$TMPDIR/dialog-log"
echo >>"$TMPDIR/dialog-log"
is_confirm=0
last=${!#}
while (( $# )); do
  case "$1" in
    --msgbox) exit 0 ;;
    --textbox) cat -- "$2"; exit ;;
    --yesno) is_confirm=1 ;;
  esac
  shift
done
IFS= read -r answer <"$TMPDIR/choices" || exit 1
sed -i '1d' "$TMPDIR/choices"
[[ $answer != ESC ]] || exit 1
if (( is_confirm )); then [[ $answer == YES ]]; exit; fi
if [[ $answer == DEFAULT ]]; then answer="$last"; fi
printf '%s' "$answer" >&2
''')
        launch = 'bash proxmoxscripts.sh --local' if use_checkout else (
            """s=$(curl -qfsS "$LAUNCHER_URL") && bash -c "$s" """
        )
        result = subprocess.run(["script", "-qec", launch, "/dev/null"], cwd=self.stage,
                                input=input_text, env=self.env, capture_output=True,
                                text=True, timeout=12)
        self.assertFalse(list(path for path in self.stage.glob("proxmoxscripts.*") if path.is_dir()))
        return result

    def fake_vm_host(self):
        self.mock_program("pveversion", "echo pve-manager/9.0.0/mock\n")
        self.mock_program("dpkg", "echo amd64\n")
        self.mock_program("hostname", "echo test-node\n")
        self.mock_program("pvesh", r'''
[[ $1 == get ]] || exit 99
case $2 in
  /cluster/nextid)
    if [[ ${3:-} == --vmid ]]; then
      [[ $4 != "${BUSY_GUEST_ID:-}" ]] || exit 1
      echo "$4"
    else echo 801; fi ;;
  /nodes/test-node/storage)
    echo '[{"storage":"local-lvm","active":1,"avail":100000000000},{"storage":"offline","active":0,"avail":100000000000},{"storage":"Tiny","active":1,"avail":1000000000}]' ;;
  /nodes/test-node/network)
    echo '[{"iface":"vmbr0","type":"bridge","active":1},{"iface":"vmbr20","type":"bridge","active":1},{"iface":"vmbr1","type":"bridge","active":0}]' ;;
  *) exit 99 ;;
esac
''')
        for command in ("qm", "pct", "virt-customize", "qemu-img"):
            self.mock_program(command, 'touch "$TMPDIR/mutation"; exit 99\n')

    def fake_adguard_host(self, template=True, catalogue=True):
        self.fake_vm_host()
        pvesh = self.stage / "pvesh"
        original = pvesh.read_text()
        original = original.replace('/nodes/test-node/storage)\n', r'''/nodes/test-node/storage)
    if [[ ${4:-} == vztmpl ]]; then
      echo '[{"storage":"local","active":1,"enabled":1}]'; exit 0
    fi
''')
        original = original.replace('/nodes/test-node/network)', r'''/nodes/test-node/storage/local/content)
    if [[ ${TEMPLATE_INSTALLED:-} == 1 || -f $TMPDIR/template-downloaded ]]; then
      echo '[{"volid":"local:vztmpl/debian-13-standard_13.1-1_amd64.tar.zst"},{"volid":"local:vztmpl/ubuntu-24-standard_24.01_amd64.tar.zst"}]'
    else echo '[]'; fi ;;
  /nodes/test-node/network)''')
        pvesh.write_text(original)
        if template:
            self.env["TEMPLATE_INSTALLED"] = "1"
        self.mock_program("id", "echo 0\n")
        self.mock_program("pveam", (
            '[[ $* == "available --section system" ]] || { touch "$TMPDIR/mutation"; exit 99; }\n'
            + ('echo "system debian-13-standard_13.1-1_amd64.tar.zst"\n' if catalogue else 'echo empty\n')
        ))

    def test_adguard_preview_selects_installed_template(self):
        self.fake_adguard_host()
        valid = "local:debian-13-standard_13.1-1_amd64.tar.zst"
        result = self.interactive(["adguard-home", "preview", "DEFAULT", "DEFAULT",
                                   "DEFAULT", "DEFAULT", "DEFAULT", "local-lvm",
                                   "vmbr0", "DEFAULT", valid, "NO", "ESC"], input_text="")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Preview complete. No template downloaded or container created.", result.stdout)
        self.assertNotIn("Type CREATE 801", result.stdout)
        self.assertIn("pct create 801 local:vztmpl/debian-13-standard_13.1-1_amd64.tar.zst", result.stdout)
        self.assertIn("--cores 2 --memory 1024 --rootfs local-lvm:8", result.stdout)
        self.assertNotIn("pveam download", result.stdout)
        self.assertNotIn("ubuntu", (self.stage / "dialog-log").read_text())
        self.assertFalse((self.stage / "mutation").exists())

    def test_adguard_template_download_and_create_require_confirmation(self):
        self.fake_adguard_host(template=False)
        result = self.interactive(["adguard-home", "apply", "825", "test-adguard",
                                   "3", "2048", "12", "local-lvm", "vmbr20", "20",
                                   "local", "debian-13-standard_13.1-1_amd64.tar.zst",
                                   "100", "NO", "ESC"])
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("pveam download local debian-13-standard_13.1-1_amd64.tar.zst", result.stdout)
        self.assertIn("--cores 3 --memory 2048 --rootfs local-lvm:12", result.stdout)
        self.assertIn("pct create 100", result.stdout)
        self.assertNotIn("Type CREATE", result.stdout)
        self.assertIn("Installation cancelled. No guest was created.", result.stdout)
        self.assertIn("<Confirm CT 100><--defaultno>", (self.stage / "dialog-log").read_text())
        self.assertFalse((self.stage / "mutation").exists())

    def allow_adguard_install(self):
        self.env["MOCK_ADGUARD_ASSET"] = "1"
        self.mock_program("pveam", r'''
case "$*" in
  "available --section system") echo "system debian-13-standard_13.1-1_amd64.tar.zst" ;;
  "download local debian-13-standard_13.1-1_amd64.tar.zst")
    touch "$TMPDIR/template-downloaded" ;;
  *) exit 99 ;;
esac
''')
        self.mock_program("sha256sum", r'''
IFS= read -r specification
if [[ $specification == *'/AdGuardHome_linux_amd64.tar.gz' ]]; then
  read -r hash archive <<<"$specification"
  [[ $hash == 19e023d98eb42eb1cdbfd6e4b6ebc937dade59e969506c62eafb3a3d6d2c1e4f && -s $archive ]]
else
  /usr/bin/sha256sum "$@" <<<"$specification"
fi
''')
        self.mock_program("tar", '[[ $1 == -xOzf && -s $2 && $3 == ./AdGuardHome/AdGuardHome ]]; echo binary\n')
        self.mock_program("pct", r'''
printf '%s\n' "$*" >>"$TMPDIR/pct-calls"
if [[ $1 == create ]]; then
  [[ -e $TMPDIR/template-downloaded ]]
  if [[ ${*: -2} != "--timezone UTC" ]]; then
    printf '400 Parameter verification failed. timezone: invalid format - invalid time zone %s\n' "${!#}" >&2
    exit 1
  fi
fi
if [[ $1 == exec && ${*:3} == '-- ip -o -4 address show dev eth0 scope global' ]]; then
  echo "2: eth0 inet 192.0.2.8/24 scope global eth0"
fi
''')

    def test_adguard_preview_continues_into_confirmed_install_without_reentering_settings(self):
        self.fake_adguard_host(template=False)
        self.allow_adguard_install()
        self.env["BUSY_GUEST_ID"] = "101"
        result = self.interactive(["adguard-home", "preview", "825", "test-adguard",
                                   "3", "2048", "12", "local-lvm", "vmbr20", "20",
                                   "local", "debian-13-standard_13.1-1_amd64.tar.zst", "YES",
                                   "0", "101", "100", "YES", "ESC"])
        self.assertEqual(result.returncode, 0, result)
        for message in ("Preview complete.", "pct create 825", "pct create 100",
                        "Installation complete. Guest 100 is running", "http://192.0.2.8:3000"):
            self.assertIn(message, result.stdout)
        commands = (self.stage / "pct-calls").read_text().splitlines()
        self.assertEqual([line.split()[0] for line in commands],
                         ["create", "start", "exec", "push", "push", "exec", "exec", "exec"])
        self.assertTrue(commands[0].startswith("create 100 "))
        self.assertIn("--hostname test-adguard --cores 3 --memory 2048 --rootfs local-lvm:12", commands[0])
        self.assertIn("bridge=vmbr20,ip=dhcp,ip6=manual,tag=20", commands[0])
        self.assertTrue(commands[0].endswith("--timezone UTC"))
        dialogs = (self.stage / "dialog-log").read_text()
        self.assertEqual(dialogs.count("<CT ID>"), 1)
        self.assertIn("Enter a whole number from 100 to 999999999", dialogs)
        self.assertIn("ID 101 could not be confirmed available", dialogs)
        self.assertLess(dialogs.index("Updated plan for CT 100"), dialogs.index("Confirm CT 100"))
        self.assertNotIn("Type CREATE", result.stdout)
        self.assertTrue((self.stage / "template-downloaded").exists())

    def test_adguard_no_template_gives_a_specific_next_step(self):
        self.fake_adguard_host(template=False, catalogue=False)
        result = self.interactive(["adguard-home", "preview", "DEFAULT", "DEFAULT",
                                   "DEFAULT", "DEFAULT", "DEFAULT", "local-lvm",
                                   "vmbr0", "DEFAULT", "ESC"])
        self.assertIn("local > CT Templates > Templates", result.stdout)
        self.assertNotIn("pct create", result.stdout)
        self.assertFalse((self.stage / "mutation").exists())

    def test_bash_c_opens_keyboard_menu_and_previews_recommended_vm(self):
        self.fake_vm_host()
        result = self.interactive(["haos-vm", "preview", "DEFAULT", "DEFAULT",
                                   "DEFAULT", "DEFAULT", "DEFAULT", "local-lvm", "vmbr0",
                                   "DEFAULT", "ESC"])
        self.assertEqual(result.returncode, 0, result)
        dialogs = (self.stage / "dialog-log").read_text()
        for item in ("--radiolist", "Space Select", "CPU cores", "Recommended: 2.",
                     "Recommended: 4096.", "Recommended: 32.", "Network bridge"):
            self.assertIn(item, dialogs)
        for excluded in ("<offline>", "<Tiny>", "<vmbr1>"):
            self.assertNotIn(excluded, dialogs)
        self.assertIn("qm create 801 --name home-assistant --memory 4096 --cores 2", result.stdout)
        self.assertFalse((self.stage / "mutation").exists())

    def test_custom_vm_values_retry_validation_and_keep_create_confirmation(self):
        self.fake_vm_host()
        self.mock_program("id", "echo 0\n")
        result = self.interactive(["haos-vm", "apply", "823", "custom-ha", "0", "6",
                                   "8192", "48", "local-lvm", "vmbr20", "20",
                                   "DEFAULT", "NO", "ESC"])
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Enter a whole number from 2 to 64", (self.stage / "dialog-log").read_text())
        self.assertIn("qm create 823 --name custom-ha --memory 8192 --cores 6", result.stdout)
        self.assertIn("virtual disk to 48 GiB", result.stdout)
        self.assertIn("bridge=vmbr20", result.stdout)
        self.assertIn("tag=20", result.stdout)
        self.assertIn("Confirm VM 823", (self.stage / "dialog-log").read_text())
        self.assertIn("Installation cancelled.", result.stdout)
        self.assertNotIn("Type CREATE", result.stdout)
        self.assertFalse((self.stage / "mutation").exists())

    def test_cancel_vm_wizard_does_not_prepare_or_execute_tool(self):
        self.fake_vm_host()
        self.env["BAD_DOWNLOAD"] = "corrupt"
        result = self.interactive(["haos-vm", "apply", "ESC", "ESC"], input_text="")
        self.assertEqual(result.returncode, 0, result)
        self.assertNotIn("download and verify", result.stderr)
        self.assertFalse((self.stage / "mutation").exists())

    def test_docker_wizard_pins_image_and_passes_public_key_path(self):
        self.fake_vm_host()
        key = self.stage / "my public key.pub"
        key.write_text("ssh-ed25519 mock-key\n")
        vm = self.stage / "standalone/docker-vm.sh"
        vm.parent.mkdir()
        vm.write_text('printf "argument <%s>\\n" "$@"\n')
        r = self.interactive(["docker-vm", "preview", "DEFAULT", "DEFAULT", "DEFAULT",
                              "DEFAULT", "DEFAULT", "local-lvm", "vmbr0", "DEFAULT",
                              str(key), "ESC"], use_checkout=True)
        self.assertEqual(r.returncode, 0, r)
        for arg in ("--dry-run", "docker", "20261130-2678", str(key)):
            self.assertIn(f"argument <{arg}>", r.stdout)
        self.assertIn("argument <34df5beb", r.stdout)
        self.assertFalse((self.stage / "mutation").exists())

    def test_docker_and_haos_guided_apply_creates_only_confirmed_id(self):
        self.fake_vm_host()
        self.env["MOCK_VM_ASSET"] = "1"
        self.mock_program("id", "echo 0\n")
        self.mock_program("mktemp", r'''
if [[ $2 == /var/tmp/proxmoxscripts-vm.* ]]; then
  exec /usr/bin/mktemp -d "$TMPDIR/vm-fixture.XXXXXXXX"
fi
exec /usr/bin/mktemp "$@"
''')
        self.mock_program("df", "printf 'Avail\n200000000000\n'")
        self.mock_program("sha256sum", r'''
IFS= read -r specification
if [[ $specification == *'/download.xz' ]]; then
  read -r digest archive <<<"$specification"
  [[ $digest == f3f56cae72cdc1732c35b1b2a7547a11397eaaac8c4de2ff63bb10f45721c8ce && -s $archive ]]
else
  /usr/bin/sha256sum "$@" <<<"$specification"
fi
''')
        self.mock_program("sha512sum", r'''
read -r digest archive
[[ $digest == 34df5beb4e112480ee30c205083cc0890ca2b9f27471b15dcf183799c3c5a547ce0b5fa75fcf1447a353ba077a9da1fee2820ef147027a977c57ffc3f8fe7af0 && -s $archive ]]
''')
        self.mock_program("xz", '[[ $1 == -dc && $2 == -- ]]; cat "$3"\n')
        self.mock_program("qemu-img", r'''
case $1 in
  info) echo '{"format":"qcow2","virtual-size":1073741824}' ;;
  resize) [[ ${!#} == 48G ]] ;;
  *) exit 99 ;;
esac
''')
        self.mock_program("virt-customize", '[[ $* == *"--no-network --firstboot-command"* ]]\n')
        self.mock_program("ssh-keygen", '[[ $1 == -l && $2 == -f && -s $3 ]]\n')
        self.mock_program("qm", r'''
[[ $1 == create ]]
printf '%s\n' "$*" >>"$TMPDIR/qm-calls"
''')
        key = self.stage / "ed25519.pub"
        key.write_text("ssh-ed25519 AAAA fixture\n")
        for tool, extra, guest_id in [("docker-vm", [str(key)], "100"), ("haos-vm", [], "104")]:
            with self.subTest(tool=tool):
                (self.stage / "dialog-log").unlink(missing_ok=True)
                result = self.interactive([tool, "apply", "823", "test-guest", "6", "8192",
                                           "48", "local-lvm", "vmbr20", "20", *extra,
                                           guest_id, "YES", "ESC"])
                self.assertEqual(result.returncode, 0, result)
                self.assertIn(f"Created stopped VM {guest_id}.", result.stdout)
                self.assertNotIn("Type CREATE", result.stdout)
                record = (self.stage / "qm-calls").read_text().splitlines()
                self.assertEqual(len(record), 1)
                self.assertTrue(record[0].startswith(
                    f"create {guest_id} --name test-guest --memory 8192 --cores 6"))
                self.assertIn("virtio,bridge=vmbr20,tag=20", record[0])
                dialogs = (self.stage / "dialog-log").read_text()
                self.assertLess(dialogs.index(f"Updated plan for VM {guest_id}"),
                                dialogs.index(f"Confirm VM {guest_id}"))
                (self.stage / "qm-calls").unlink()

    def test_bash_c_rejects_local_mode(self):
        result = subprocess.run(
            ["bash", "-c", self.launcher.read_text(), str(self.launcher),
             "--local", "--tool", "docker-vm"],
            cwd=self.stage, env=self.env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2, result)
        self.assertIn("from a checkout", result.stderr)

    def test_interactive_arguments_remain_literal(self):
        local = self.stage / "standalone/adguard-home.sh"
        local.parent.mkdir()
        local.write_text('printf "argument <%s>\\n" "$@"\n')
        result = self.interactive(
            ["adguard-home", "manual", '--test "two words" "$(printf expanded)"', "ESC"],
            use_checkout=True,
        )
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("argument <two words>", result.stdout)
        self.assertIn("argument <$(printf expanded)>", result.stdout)
        self.assertFalse(list(path for path in self.stage.glob("proxmoxscripts.*") if path.is_dir()))


if __name__ == "__main__":
    unittest.main()
