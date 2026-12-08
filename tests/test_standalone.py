from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest

STANDALONE = Path(__file__).resolve().parents[1] / "standalone"
TEMPLATE = "debian-13-standard_13.1-1_amd64.tar.zst"
MARKER = "proxmoxscripts-docker-104-12345678-1234-1234-1234-123456789abc"


class StandaloneTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.bin = self.work / "tools"
        self.bin.mkdir()
        self.logs = self.work / "calls"
        self.env = dict(os.environ, PATH=f"{self.bin}:/usr/bin:/bin", TEST_DIR=work.name)
        self.mock("pveversion", "echo pve-manager/9.0")
        self.mock("dpkg", '[[ $1 == --print-architecture ]]; echo amd64')
        self.mock("hostname", "echo mock-node")
        self.mock("id", '[[ $1 == -u ]]; echo 0')
        self.mock("pvesh", r'''
[[ $1 == get ]]
case "$2" in
  /cluster/nextid) [[ ${BUSY:-0} == 0 ]]; echo '"101"' ;;
  /nodes/mock-node/storage)
    echo '[{"storage":"store","active":1,"avail":200000000000},{"storage":"templates","active":1,"avail":200000000000}]' ;;
  /nodes/mock-node/network)
    echo '[{"iface":"br-test","active":1,"type":"bridge"}]' ;;
  /nodes/mock-node/storage/templates/content)
    if [[ ${ABSENT:-0} == 0 || -e "$TEST_DIR/template" ]]; then
      echo '[{"volid":"templates:vztmpl/debian-13-standard_13.1-1_amd64.tar.zst"}]'
    else echo '[]'; fi ;;
  *) exit 99 ;;
esac
''')
        for command in ["curl", "pct", "qm", "xz", "vzdump", "virt-customize", "pveam", "systemctl", "apt-get"]:
            self.mock(command, 'printf "%s\n" "$0 $*" >> "$TEST_DIR/forbidden"; exit 99')

    def mock(self, command, text):
        file = self.bin / command
        file.write_text("#!/bin/bash\nset -euo pipefail\n" + text + "\n")
        file.chmod(0o755)

    def run_file(self, name, *arguments, form="file", answer=""):
        source = STANDALONE / name
        with tempfile.TemporaryDirectory(dir=self.work) as temp:
            directory = Path(temp)
            isolated = directory / name
            shutil.copyfile(source, isolated)
            if form == "command":
                isolated.unlink()
                launcher = ["bash", "-c", source.read_text(), name]
            else:
                launcher = ["bash", str(isolated)]
            return subprocess.run([*launcher, *arguments], input=answer, cwd=directory,
                                  env=self.env, capture_output=True, text=True, timeout=15)

    def vm_args(self):
        return ["--id", "101", "--name", "test-vm", "--storage", "store", "--bridge", "br-test"]

    def adguard_args(self):
        return [*self.vm_args(), "--template", f"templates:{TEMPLATE}"]

    def docker_args(self):
        key = self.work / "public.key"
        key.write_text("ssh-ed25519 AAAA fixture\n")
        self.mock("ssh-keygen", '[[ $1 == -l && $2 == -f && -s $3 ]]')
        return [*self.vm_args(), "--build", "20250901-1", "--sha512", hashlib.sha512(b"fixture").hexdigest(),
                "--key", str(key)]

    def test_each_file_help_in_both_forms(self):
        for path in sorted(STANDALONE.glob("*.sh")):
            for form in ("file", "command"):
                with self.subTest(file=path.name, form=form):
                    result = self.run_file(path.name, "--help", form=form)
                    self.assertEqual(result.returncode, 0, result)
                    self.assertIn("Usage:", result.stdout)
        self.assertFalse((self.work / "forbidden").exists())

    def test_conflicting_modes_fail_closed(self):
        for name, args in [("adguard-home.sh", []), ("haos-vm.sh", []), ("docker-vm.sh", []),
                           ("docker-update.sh", ["104"]), ("nic-offload.sh", [])]:
            with self.subTest(name=name):
                result = self.run_file(name, *args, "--dry-run", "--apply")
                self.assertNotEqual(result.returncode, 0, result)
                self.assertIn("Choose one", result.stderr)
        self.assertFalse((self.work / "forbidden").exists())

    def test_adguard_template_download_preview_and_cancel(self):
        self.env["ABSENT"] = "1"
        self.mock("pveam", f'[[ $* == "available --section system" ]]; echo "system {TEMPLATE}"')
        for form in ("file", "command"):
            args = self.adguard_args()
            result = self.run_file("adguard-home.sh", *args, "--download-template", form=form)
            self.assertEqual(result.returncode, 0, result)
            self.assertIn(f"pveam download templates {TEMPLATE}", result.stdout)
            self.assertIn("--cores 2 --memory 1024 --rootfs store:8", result.stdout)
            result = self.run_file("adguard-home.sh", *args, "--download-template", "--apply",
                                   form=form, answer="wrong\n")
            self.assertEqual(result.returncode, 0, result)
        self.assertFalse((self.work / "template").exists())
        self.assertFalse((self.work / "forbidden").exists())

    def test_adguard_timezone_uses_proxmox_names(self):
        for value, passed in [("Etc/UTC", "UTC"), ("Europe/Oslo", "Europe/Oslo"),
                              ("host", "host"), ("US/Eastern", None)]:
            with self.subTest(zone=value):
                result = self.run_file("adguard-home.sh", *self.adguard_args(), "--timezone", value)
                if passed:
                    self.assertEqual(result.returncode, 0, result)
                    self.assertIn(f"--timezone {passed}", result.stdout)
                else:
                    self.assertNotEqual(result.returncode, 0, result)
                    self.assertIn("Invalid Proxmox timezone", result.stderr)
        self.assertFalse(self.logs.exists())
        self.assertFalse((self.work / "forbidden").exists())

    def test_adguard_apply_and_setup_address(self):
        self.env["ABSENT"] = "1"
        self.mock("pveam", f'''
case "$*" in
  'available --section system') echo "system {TEMPLATE}" ;;
  'download templates {TEMPLATE}') touch "$TEST_DIR/template" ;;
  *) exit 99 ;;
esac
''')
        self.mock("curl", r'''
[[ $1 == --disable && ${!#} == https://github.com/AdguardTeam/AdGuardHome/releases/download/v1.0.0/AdGuardHome_linux_amd64.tar.gz ]]
while [[ $1 != -o ]]; do shift; done
printf fixture >"$2"
''')
        self.mock("sha256sum", r'''[[ $* == "--check --status" ]]; read -r digest path
[[ ${BAD_HASH:-0} == 0 && $digest == 19e023d98eb42eb1cdbfd6e4b6ebc937dade59e969506c62eafb3a3d6d2c1e4f && -s $path ]]
''')
        self.mock("tar", '[[ $1 == -xOzf && -s $2 && $3 == ./AdGuardHome/AdGuardHome ]]; echo binary')
        self.mock("pct", r'''
printf '%s\n' "$*" >>"$TEST_DIR/calls"
case "$1:$*" in
  push:*service*) grep -q '^User=adguardhome$' "$3"; grep -q '^NoNewPrivileges=yes$' "$3" ;;
  exec:*' ip -o -4 '*) echo '2: eth0 inet 192.0.2.8/24 scope global eth0' ;;
esac
''')
        args = self.adguard_args() + ["--download-template", "--apply", "--ip", "192.0.2.8/24",
                                      "--gateway", "192.0.2.1", "--vlan", "20"]
        self.env["BAD_HASH"] = "1"
        failed = self.run_file("adguard-home.sh", *args, answer="CREATE 101\n")
        self.assertNotEqual(failed.returncode, 0, failed)
        self.assertFalse((self.work / "template").exists())
        self.assertFalse(self.logs.exists())
        self.env["BAD_HASH"] = "0"
        result = self.run_file("adguard-home.sh", *args, form="command", answer="CREATE 101\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("http://192.0.2.8:3000", result.stdout)
        self.assertIn("is active", result.stdout)
        self.assertIn("--unprivileged 1", self.logs.read_text())
        self.assertIn("gw=192.0.2.1,tag=20", self.logs.read_text())

    def test_both_vm_previews_cancel_and_collision(self):
        for name, args in [("docker-vm.sh", self.docker_args()), ("haos-vm.sh", self.vm_args())]:
            for form in ("file", "command"):
                with self.subTest(name=name, form=form):
                    result = self.run_file(name, *args, form=form)
                    self.assertEqual(result.returncode, 0, result)
                    self.assertIn("qm create 101", result.stdout)
                    self.assertIn("--boot order=scsi0", result.stdout)
                    self.assertNotIn("--force", result.stdout)
                    for cmd in ("qemu-img", "df"):
                        self.mock(cmd, 'exit 99')
                    result = self.run_file(name, *args, "--apply", form=form, answer="wrong\n")
                    self.assertEqual(result.returncode, 0, result)
                    self.env["BUSY"] = "1"
                    result = self.run_file(name, *args, form=form)
                    self.assertNotEqual(result.returncode, 0, result)
                    self.env["BUSY"] = "0"
        self.assertFalse((self.work / "forbidden").exists())

    def test_vm_mutation_order_and_integrity(self):
        self.mock("mktemp", '[[ $1 == -d && $2 == /var/tmp/proxmoxscripts-vm.* ]]; /usr/bin/mktemp -d "$TEST_DIR/stage.XXXXXXXX"')
        self.mock("df", "printf 'Avail\n200000000000\n'")
        self.mock("curl", r'''
[[ $1 == --disable && $* == *'--proto-redir =https'* ]]
case ${!#} in
  https://github.com/home-assistant/operating-system/releases/download/16.3/haos_ova-16.3.qcow2.xz|https://cloud.debian.org/images/cloud/trixie/20250901-1/debian-13-generic-amd64-20250901-1.qcow2) ;;
  *) touch "$TEST_DIR/forbidden"; exit 99 ;;
esac
while [[ $1 != -o ]]; do shift; done
printf fixture >"$2"
''')
        self.mock("sha256sum", r'''read -r digest path
[[ $* == "--check --status" && $digest == f3f56cae72cdc1732c35b1b2a7547a11397eaaac8c4de2ff63bb10f45721c8ce && -s $path ]]
''')
        self.mock("xz", '[[ $* == "-dc -- "* && -s $3 ]]; cat "$3"')
        self.mock("qemu-img", r'''
case $1 in
  info) printf '{"format":"qcow2","virtual-size":1073741824,"backing-filename":%s}\n' "${BACKING:-null}" ;;
  resize) [[ $* == 'resize -f qcow2 '* && ${!#} == 32G ]] ;;
  *) exit 99 ;;
esac
''')
        self.mock("virt-customize", r'''[[ "$*" == *'--no-network --firstboot-command '* &&
  "$*" == *'--no-allow-unauthenticated install -y docker.io qemu-guest-agent'* &&
  "$*" == *'/etc/proxmoxscripts-docker-id'* ]]
''')
        self.mock("qm", r'''[[ $1 == create && $2 == 101 && "$*" == *',import-from='* && "$*" != *'--force'* ]]
printf '%s\n' "$*" >> "$TEST_DIR/calls"
[[ ${IMPORT_FAIL:-0} == 0 ]]
''')
        for name, args, expected in [("haos-vm.sh", self.vm_args(), "--bios ovmf"),
                                     ("docker-vm.sh", self.docker_args(), "--ide2 store:cloudinit")]:
            with self.subTest(name=name):
                result = self.run_file(name, *args, "--apply", form="command", answer="CREATE 101\n")
                self.assertEqual(result.returncode, 0, result)
                self.assertIn(expected, self.logs.read_text().splitlines()[-1])
        self.logs.unlink()
        self.env["BACKING"] = '"untrusted"'
        result = self.run_file("docker-vm.sh", *self.docker_args(), "--apply", answer="CREATE 101\n")
        self.assertNotEqual(result.returncode, 0, result)
        self.assertFalse(self.logs.exists())
        self.env["BACKING"] = "null"
        args = self.docker_args()
        args[args.index("--sha512") + 1] = "0" * 128
        result = self.run_file("docker-vm.sh", *args, "--apply", answer="CREATE 101\n")
        self.assertIn("checksum mismatch", result.stderr)
        self.assertFalse(self.logs.exists())
        self.env["IMPORT_FAIL"] = "1"
        result = self.run_file("haos-vm.sh", *self.vm_args(), "--apply", answer="CREATE 101\n")
        self.assertIn("Partial resources", result.stderr)
        self.assertEqual(len(self.logs.read_text().splitlines()), 1)
        self.assertFalse(list(self.work.glob("stage.*")))
        self.assertFalse((self.work / "forbidden").exists())

    def docker_agent(self):
        self.env["MARKER"] = MARKER
        self.mock("qm", r'''
case "$1:$2" in
  config:104)
    echo "smbios1: uuid=${MARKER#proxmoxscripts-docker-104-}"
    echo "description: ${DESCRIPTION:-$MARKER}"
    echo 'scsi0: store:disk' ;;
  guest:exec)
    case "${7}" in
      cat)
        case $8 in
          /etc/proxmoxscripts-docker-id) output=$MARKER ;;
          /etc/debian_version) output=13.3 ;;
          *) exit 99 ;;
        esac ;;
      dpkg-query)
        [[ $9 == '-f=${Version}' ]]
        output=28.1
        if [[ -f $TEST_DIR/updated ]]; then output=28.2; fi ;;
      dpkg) [[ ${*:7} == 'dpkg --compare-versions 28.2 gt 28.1' ]]; output='' ;;
      env)
        case ${9} in
          apt-cache) output='  Candidate: 28.2' ;;
          apt-get) output='Inst docker.io'; if [[ ${DEPENDENCY:-0} == 1 ]]; then output='Inst libc6'; fi ;;
          *) exit 99 ;;
        esac ;;
      bash)
        [[ -e $TEST_DIR/backup && ${9} == *'--force-confold'* && ${10} == docker-update &&
           ${11} == 28.2 && ${12} == 28.1 && ${13} == "$MARKER" ]]
        touch "$TEST_DIR/updated"; output=active ;;
      *) exit 99 ;;
    esac
    jq -cn --arg output "$output" '{exited:1,exitcode:0,"out-data":$output}' ;;
  *) exit 99 ;;
esac
''')

    def test_docker_update_preview_and_ownership_for_both_forms(self):
        self.docker_agent()
        for form in ("file", "command"):
            args = ("104", "--backup-storage", "backups")
            result = self.run_file("docker-update.sh", *args, form=form)
            self.assertEqual(result.returncode, 0, result)
            self.assertIn("28.1 -> 28.2", result.stdout)
            self.env["DESCRIPTION"] = "other"
            result = self.run_file("docker-update.sh", *args, form=form)
            self.assertIn("ownership could not be verified", result.stderr)
            del self.env["DESCRIPTION"]
        self.assertFalse((self.work / "forbidden").exists())

    def test_docker_update_requires_backup_and_exact_plan(self):
        self.docker_agent()
        self.mock("vzdump", r'''
[[ $* == '104 --mode stop --storage backups --remove 0' && ${BACKUP_FAIL:-0} == 0 ]]
touch "$TEST_DIR/backup"
''')
        args = ("104", "--backup-storage", "backups", "--apply")
        for env, message in [("BACKUP_FAIL", "Backup failed"), ("DEPENDENCY", "other packages")]:
            self.env[env] = "1"
            result = self.run_file("docker-update.sh", *args, answer="UPDATE 104\n")
            self.assertIn(message, result.stderr)
            self.assertFalse((self.work / "updated").exists())
            del self.env[env]
        result = self.run_file("docker-update.sh", *args, form="command", answer="UPDATE 104\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("package and service verified", result.stdout)

    def nic_fixtures(self):
        self.mock("readlink", r'''
case "${!#}" in
  */eno1/device) echo /sys/devices/mock-pci ;;
  */mock-pci/subsystem) echo /sys/bus/pci ;;
  */mock-pci/driver) echo /sys/bus/pci/drivers/test-driver ;;
  *) exit 99 ;;
esac
''')
        self.mock("cat", r'''
case "${!#}" in
  */eno1/type) echo 1 ;;
  */eno1/ifindex) echo 5 ;;
  */eno1/address) echo 02:00:00:00:00:01 ;;
  */mock-pci/vendor|*/mock-pci/device|*/mock-pci/subsystem_vendor|*/mock-pci/subsystem_device) echo 0x1000 ;;
  *) exec /usr/bin/cat "$@" ;;
esac
''')
        self.mock("ethtool", r'''
case "$*" in
  '-k eno1')
    echo 'Features for eno1:'
    printf 'tcp-segmentation-offload: %s\n' "$(<"$TEST_DIR/feature")"
    printf 'rx-checksumming: %s\n' "$(<"$TEST_DIR/extra")"
    ;;
  '-P eno1') echo "Permanent address: ${PERMANENT:-02:00:00:00:00:01}" ;;
  '-K eno1 '*)
    printf '%s\n' "$*" >>"$TEST_DIR/calls"
    shift 2
    while (( $# )); do
      case $1 in
        tcp-segmentation-offload) echo "$2" >"$TEST_DIR/feature" ;;
        rx-checksumming) echo "$2" >"$TEST_DIR/extra" ;;
        *) exit 99 ;;
      esac
      shift 2
    done
    if [[ ${ADDITIONAL_CHANGE:-0} == 1 && $(wc -l <"$TEST_DIR/calls") == 1 ]]; then
      echo off >"$TEST_DIR/extra"
    fi
    ;;
  *) exit 99 ;;
esac
''')
        for file in ("feature", "extra"):
            (self.work / file).write_text("on\n")

    def test_nic_preview_in_both_forms(self):
        self.nic_fixtures()
        for form in ("file", "command"):
            result = self.run_file("nic-offload.sh", "--iface", "eno1", form=form)
            self.assertEqual(result.returncode, 0, result)
            self.assertIn('Proposed changes: {"tcp-segmentation-offload":"off"}', result.stdout)
            self.assertFalse(self.logs.exists())

    def run_nic_fixture(self, commands, answer=""):
        # Redirect only state paths and the root ownership check after loading the exact
        # functions from the standalone file. No state under /etc or /run is touched.
        text = (STANDALONE / "nic-offload.sh").read_text()
        code, main = text.rsplit('\nmain "$@"', 1)
        self.assertEqual(main, "\n")
        code += r'''
defaults
profile_dir="$TEST_DIR/profile"; store="$TEST_DIR/run"; units="$TEST_DIR/units"
mkdir -m 700 -p "$units/multi-user.target.wants"
iface=eno1
device=$(identity)
umask 077
stat() {
  local mode
  mode=$(/usr/bin/stat -c %a -- "${!#}")
  printf '0:%s\n' "$mode"
}
''' + commands
        return subprocess.run(["bash", "-c", code], cwd=self.work, input=answer, env=self.env,
                              capture_output=True, text=True, timeout=15)

    def test_nic_runtime_apply_restore_and_rollback(self):
        self.nic_fixtures()
        apply = 'runtime_paths; before=$(read_report); apply_runtime "$before" "$(off_plan "$before")"'
        result = self.run_nic_fixture(apply, "wrong\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertFalse((self.work / "run").exists())
        self.assertFalse(self.logs.exists())
        result = self.run_nic_fixture(apply, "APPLY eno1\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Apply verified", result.stdout)
        result = self.run_nic_fixture('lock_runtime 0; restore_runtime "$(read_report)"', "RESTORE eno1\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertEqual((self.work / "feature").read_text(), "on\n")
        self.logs.unlink()
        self.env["ADDITIONAL_CHANGE"] = "1"
        result = self.run_nic_fixture('runtime_paths; before=$(read_report); apply_runtime "$before" "$(off_plan "$before")"',
                                      "APPLY eno1\n")
        self.assertIn("Original state verified", result.stderr)
        self.assertEqual((self.work / "feature").read_text(), "on\n")
        self.assertEqual((self.work / "extra").read_text(), "on\n")

    def test_nic_enrollment_boot_identity_and_rollback(self):
        self.nic_fixtures()
        self.mock("systemctl", '[[ $* == "show -p LoadState --value proxmoxscripts-nic-profile.service" ]]; echo not-found')
        path_vars = r'net=/sys/class/net; store="$TEST_DIR/boot"; profile_dir="$TEST_DIR/profile"'
        apply_then_enroll = r'''
runtime_paths
before=$(read_report)
apply_runtime "$before" "$(off_plan "$before")"
enroll "$(read_report)"
'''
        result = self.run_nic_fixture(apply_then_enroll, "APPLY eno1\nPERSIST eno1\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertTrue((self.work / "units/multi-user.target.wants/proxmoxscripts-nic-profile.service").is_symlink())
        handler = self.work / "profile/replay.sh"
        handler_text = handler.read_text()
        self.assertIn('boot_replay "$@"', handler_text)
        subprocess.run(["bash", "-n", handler], check=True)
        # Exercise the generated worker definitions with fixture state and
        # unchanged ethtool parsing/recovery. Systemd itself is never started.
        code = handler_text.rsplit('\nboot_replay "$@"', 1)[0]
        code += "\ndefaults() { " + path_vars + '''; targets=(tcp-segmentation-offload generic-segmentation-offload generic-receive-offload large-receive-offload); }
stat() { printf '0:%s\\n' "$(/usr/bin/stat -c %a -- "${!#}")"; }
boot_replay eno1
'''
        for conflict in ("missing", "identity", "baseline", "rollback", "success"):
            file = self.work / "profile/profile.json"
            (self.work / "feature").write_text("off\n" if conflict == "baseline" else "on\n")
            (self.work / "extra").write_text("on\n")
            self.logs.unlink(missing_ok=True)
            if conflict == "missing":
                file.rename(file.with_suffix(".disabled"))
            if conflict == "identity":
                self.env["PERMANENT"] = "02:00:00:00:00:02"
            if conflict == "rollback":
                self.env["ADDITIONAL_CHANGE"] = "1"
            result = subprocess.run(["bash", "-c", code], cwd=self.work, env=self.env,
                                    capture_output=True, text=True, timeout=15)
            if conflict == "missing":
                file.with_suffix(".disabled").rename(file)
            self.env.pop("PERMANENT", None)
            self.env.pop("ADDITIONAL_CHANGE", None)
            if conflict == "success":
                self.assertEqual(result.returncode, 0, result)
                self.assertTrue((self.work / "boot/eno1.applied.json").is_file())
            else:
                self.assertNotEqual(result.returncode, 0, result)
                if conflict == "rollback":
                    self.assertIn("restored", result.stderr)
                    self.assertEqual((self.work / "feature").read_text(), "on\n")
                else:
                    self.assertFalse(self.logs.exists())


if __name__ == "__main__":
    unittest.main()
