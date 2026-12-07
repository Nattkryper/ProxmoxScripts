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
                        TMPDIR=str(self.stage), FIXTURES=str(ROOT))
        curl = self.stage / "curl"
        curl.write_text("""#!/bin/bash
set -eu
[[ $1 == --disable ]]
while [[ $1 != --output ]]; do shift; done
base=https://raw.githubusercontent.com/Nattkryper/ProxmoxScripts/refs/tags/v0.1.0-beta.3/
[[ $3 == "$base"* ]]
if [[ ${BAD_DOWNLOAD:-} == partial ]]; then echo partial >"$2"; exit 22; fi
if [[ ${BAD_DOWNLOAD:-} == corrupt ]]; then echo 'echo unexpected-script' >"$2"; exit 0; fi
cp -- "$FIXTURES/${3#"$base"}" "$2"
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

    def test_bash_c_opens_interactive_menu_and_downloads_tool(self):
        result = subprocess.run(
            ["script", "-qec", 'bash -c "$(cat proxmoxscripts.sh)"', "/dev/null"],
            cwd=self.stage, input="docker-vm\n\n\n",
            env=self.env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Tool ID (Enter to quit)", result.stdout)
        self.assertIn("Usage: bash docker-vm.sh", result.stdout)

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
        result = subprocess.run(
            ["script", "-qec", "bash proxmoxscripts.sh --local", "/dev/null"], cwd=self.stage,
            input='adguard-home\n--test "two words" "$(printf expanded)"\n\n',
            env=self.env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("argument <two words>", result.stdout)
        self.assertIn("argument <$(printf expanded)>", result.stdout)
        self.assertFalse(list(path for path in self.stage.glob("proxmoxscripts.*") if path.is_dir()))


if __name__ == "__main__":
    unittest.main()
