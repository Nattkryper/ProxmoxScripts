import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEBIAN_TEMPLATE = "local:vztmpl/debian-13-standard.tar.zst"


class MockProxmox:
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
