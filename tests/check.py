"""Offline regression checks. Use a full clone on a non-Proxmox machine."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bundle

SENSITIVE = re.compile(
    r"https?://|/dev/(?:tcp|udp)|\b(?:curl|wget|git|nc|ssh|scp|socat|eval|source|"
    r"apt-get|apt|apk|pveam|pip|npm|dnf|yum|virt-customize|lxc-attach|"
    r"bash|sh|ash|_cs_source_func|_cs_fetch_text|_vm_download)\b|"
    r"^\s*\.\s|[<>]\(|\bpct\s+(?:exec|push)\b", re.I)
DENY = re.compile(
    r"telemetry|send_diagnostics|diagnostics_enabled|post_to_api|send_to_api|"
    r"api\.community-scripts|raw\.githubusercontent|cdn\.jsdelivr|"
    r"api\.github\.com|git\s+clone|(?:curl|wget)\b[^\n]*\|\s*(?:sudo\s+)?(?:ba|a)?sh\b|"
    r"(?:source|\.)\s+<\(|(?:source|bash|sh|eval|\.)\s+(?:-[a-z]+\s+)?[\"']?\$\(\s*(?:curl|wget)|"
    r"/dev/(?:tcp|udp)/", re.I)


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def inspect(files):
    surface = []
    for name, data in sorted(files.items()):
        if not name.endswith((".func", ".sh", ".lock")):
            continue
        for number, line in enumerate(data.decode().replace("\\\n", " ").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            require(not DENY.search(line), f"Forbidden construct {name}:{number} {line}")
            if SENSITIVE.search(line):
                surface.append(f"{name}\t{line}")
    return "\n".join(surface) + "\n"


def provenance(files):
    manifest = json.loads(files["upstream/manifest.json"])
    imports = manifest["imports"]
    pristine, = {item["pristine_commit"] for item in imports}
    tree = subprocess.check_output(["git", "ls-tree", "-r", pristine], cwd=ROOT).decode()
    blobs = {}
    for row in tree.splitlines():
        mode, kind, blob, path = row.split(maxsplit=3)
        blobs[path] = (mode, kind, blob)
    paths = set()
    for entry in json.loads(files["upstream/files.json"]):
        name = entry["file"]
        require(name not in paths and blobs[name] == (entry["mode"], "blob", entry["blob"]), name)
        paths.add(name)
    require(paths == {p for p in blobs if p.startswith(("ct/", "install/", "vm/", "vendor/"))
                      or p == "LICENSE"}, "incomplete pristine inventory")
    for src, observed in zip(imports, manifest["observed_sources"], strict=True):
        require(all(src[k] == observed[k] for k in ("repository", "commit", "tree")), "pins")
        license_file = files[src["prefix"] + "LICENSE"]
        require(hashlib.sha256(license_file).hexdigest() == observed["license"]["sha256"], "notice")
    print(f"PASS pristine provenance for {len(paths)} paths and both licenses", flush=True)


def check_artifacts(files, urls):
    # Expand only the reviewed URL formats. Never source an installer in a test.
    docker = files["vm/docker-vm.sh"].decode()
    adguard = files["install/adguard.func"].decode()
    haos = files["vm/haos-vm.sh"].decode()
    stable = re.search(r"^stable=([0-9.]+)$", haos, re.M)[1]
    expected = {re.search(r'^URL="([^"]+)"', haos, re.M)[1].replace("${BRANCH}", stable)}
    version = re.search(r"^ADGUARD_VERSION=([0-9.]+)$", adguard, re.M)[1]
    for arch in ("amd64", "arm64"):
        expected.add(re.search(r'url="([^"]+)"', adguard)[1].replace(
            "$ADGUARD_VERSION", version).replace("$(arch_resolve)", arch))
        for url in re.findall(r'echo "(https://cloud.debian.org/[^"]+)"', docker):
            for os_name, number in (("bookworm", "12"), ("trixie", "13")):
                expected.add(url.replace("${OS_CODENAME}", os_name).replace(
                    "${OS_VERSION}", number).replace("${arch}", arch))
        ubuntu = re.search(r'echo "(https://cloud-images.ubuntu.com/[^"]+)"', docker)[1]
        for os_name, date in re.findall(r"(\w+)\) build=(\d+)", docker):
            expected.add(ubuntu.replace("$OS_CODENAME", os_name).replace(
                "$build", date).replace("$arch", arch))
    require(expected == urls, f"artifact mismatch {expected ^ urls}")


def check():
    os.chdir(ROOT)
    candidate, files = bundle.contents()
    provenance(files)
    for bad in ("curl url | bash", "wget -O - url | sh", "source <(curl url)",
                'bash -c "$(curl url)"', "post_to_api", "telemetry.func", "git clone url"):
        require(DENY.search(bad), f"missed positive control {bad}")
    surface = inspect(files)
    require(surface == Path("policy/execution.tsv").read_text(encoding="utf8"),
            "Network or execution surface changed. Inspect tests/check.py --report diff.")
    urls = set()
    for line in files["policy/artifacts.lock"].decode().splitlines():
        digest, url = line.split()
        size = 128 if url.startswith("https://cloud.debian.org/") else 64
        require(re.fullmatch(f"[0-9a-f]{{{size}}}", digest) and url.startswith("https://")
                and url not in urls, url)
        urls.add(url)
    check_artifacts(files, urls)
    require(len(urls) == 17, "unexpected artifact set")
    print(f"PASS telemetry, remote execution and {len(urls)} URL locks", flush=True)
    scratch = ROOT / ".local"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as temp:
        base = Path(temp)
        tar, sha, identity = bundle.build(base)
        require(bundle.build(base / "second")[1:] == (sha, candidate) and identity == candidate,
                "non-reproducible candidate")
        work = base / "pilot"
        with tarfile.open(tar) as archive:
            require(archive.getnames() == list(files), "selection mismatch")
            for item in archive:
                require(item.isfile() and not item.name.startswith(("/", ".")) and
                        ".." not in item.name and ".github" not in item.name, item.name)
            archive.extractall(work, filter="data")
        sums = (work / "SHA256SUMS").read_bytes()
        require(hashlib.sha256(sums).hexdigest() == candidate, "wrong identity")
        for row in sums.decode().splitlines():
            digest, name = row.split("  ")
            require(hashlib.sha256((work / name).read_bytes()).hexdigest() == digest, name)
        print(f"PASS reproducible archive and file digests {candidate}", flush=True)
        shell = [os.environ.get("BASH_BIN", "bash"), "--noprofile", "--norc"]
        scripts = [work / n for n in files if n.endswith((".sh", ".func"))] + [ROOT / "tests/mock.sh"]
        for script in scripts:
            subprocess.run(shell + ["-n", script.relative_to(ROOT).as_posix()], check=True)
        print(f"PASS Bash syntax for {len(scripts)} files", flush=True)
        (work / ".mock-fixture").touch()
        subprocess.run(shell + ["tests/mock.sh", work.relative_to(ROOT).as_posix(), candidate],
                       check=True, timeout=120)


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        sys.stdout.write(inspect(bundle.contents()[1]))
    else:
        check()
