"""Offline regression checks. Use a full clone on a non-Proxmox machine."""
import hashlib
import io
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
    r"docker|mosquitto_passwd|pnpm|pxs_apt_repo|pxs_digest|build_node|runuser|pxs_unpack|cargo|yarn|make|apt-get|apt|apk|pveam|pip|npm|dnf|yum|virt-customize|lxc-attach|"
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
        if not name.endswith((".func", ".sh", ".lock", ".tsv", ".py")):
            continue
        if name.endswith(".py"):
            surface.append(f"{name}\tsha256 {hashlib.sha256(data).hexdigest()}")
        for number, line in enumerate(data.decode().replace("\\\n", " ").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if name.startswith(("tools/pve/nic-offloading", "tools/pve/add-iptag")):
                require(not re.search(r"https?://|\b(?:curl|wget|socket|ssh|apt|apt-get|pip|nc|git|eval)\b",
                                      line, re.I), "Unexpected dependency in local host tool")
            original = line
            if name == "updates/guest.py":
                # Only the fixed release lookups and the signed data directory are allowed.
                for allowed in ('https://api.github.com/repos/{repo}/git/ref/tags/{tag}',
                                'https://api.github.com/repos/{repo}/releases/latest',
                                'https://api.github.com/repos/dani-garcia/vaultwarden/releases/latest',
                                'https://api.github.com/repos/{PROJECT}/releases/latest',
                                'https://raw.githubusercontent.com/{PROJECT}/refs/tags/{tag}/release/{tag}/{name}',
                                'https://raw.githubusercontent.com/{PROJECT}/refs/tags/{tag}'):
                    line = line.replace(allowed, "reviewed:" + allowed.split(".com/")[-1])
            require(not DENY.search(line), f"Forbidden construct {name}:{number} {line}")
            line = original
            if (name.endswith(".tsv") or SENSITIVE.search(line) or "python3" in line or
                    (name.endswith(".py") and "run(" in line)):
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
    for extra in (manifest["expansion"], manifest["four_lxcs"]):
        ref = extra["pristine_commit"]
        diff = subprocess.check_output(["git", "diff", "--name-only", ref + "^", ref], cwd=ROOT)
        added = set(diff.decode().splitlines()) - {extra["inventory"]}
        for entry in json.loads(files[extra["inventory"]]):
            name = entry["file"]
            blob = subprocess.check_output(["git", "ls-tree", ref, "--", name], cwd=ROOT)
            require(blob.decode().split() == [entry["mode"], "blob", entry["blob"], name], name)
            added.remove(name)
            paths.add(name)
        require(not added, "untracked imports")
    for src, observed in zip(imports, manifest["observed_sources"], strict=True):
        require(all(src[k] == observed[k] for k in ("repository", "commit", "tree")), "pins")
        license_file = files[src["prefix"] + "LICENSE"]
        require(hashlib.sha256(license_file).hexdigest() == observed["license"]["sha256"], "notice")
    print(f"PASS pristine provenance for {len(paths)} paths and both licenses", flush=True)


def check_registry(files):
    registry = files["policy/applications.tsv"].decode()
    lock = files["policy/artifacts.lock"].decode()
    apps = bundle.applications(registry)
    urls = bundle.locked_urls(apps, lock)
    require({"adguard", "docker", "haos", "nginxproxymanager", "vaultwarden", "mqtt", "zigbee2mqtt", "calibre-web-automated", "jellyfin"} <= apps.keys(), "missing pilot")
    require("nic-offloading-fix" in apps and not urls["nic-offloading-fix"], "Offline NIC tool")
    require("add-iptag" in apps and not urls["add-iptag"], "Offline IP tagging tool")
    example = "sample\tct\tdebian\tsample\t-\t-\t-\t-\t-\n"
    expanded = bundle.applications(registry + example)
    require(expanded["sample"][0] == {"ct/sample.sh", "install/sample-install.sh",
                                      "vendor/core/headers/ct/sample"}, "generic CT paths")
    for bad in (registry + example * 2, example.replace("sample", "../escape"),
                example.replace("debian", "debian;false"), example.replace("sample", "verify")):
        try:
            bundle.applications(bad)
        except ValueError:
            continue
        raise AssertionError("accepted invalid registry")
    for bad in (lock + lock, lock.replace("adguard\t", "docker\t", 1),
                lock.replace("haos\t", "unknown\t", 1)):
        try:
            bundle.locked_urls(apps, bad)
        except ValueError:
            continue
        raise AssertionError("accepted invalid or cross-app lock")
    for path, data in files.items():
        if path.startswith(("vendor/core/", "lib/")) and path.endswith(".func"):
            require(all(app.encode() not in data.lower() for app in ("adguard", "vaultwarden", "nginxproxymanager")), f"app-specific framework {path}")
    return urls


def check_extension(work, base):
    # Exercise a second CT without registering or running any new software.
    root = base / "extension"
    root.mkdir()
    registry = work / "policy/applications.tsv"
    candidates = {
        "policy/applications.tsv": registry.read_bytes() + b"example\tct\tdebian\texample\t-\t-\t-\t-\t-\n",
        "ct/example.sh": b"exit 97\n",
        "install/example-install.sh": b"exit 98\n",
        "lib/local.func": (work / "lib/local.func").read_bytes(),
    }
    inventory = ""
    for name, data in candidates.items():
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_bytes(data)
        inventory += f"{hashlib.sha256(data).hexdigest()}  {name}\n"
    (root / "SHA256SUMS").write_bytes(inventory.encode())
    return root.relative_to(ROOT).as_posix(), hashlib.sha256(inventory.encode()).hexdigest()


def check_artifacts(files, urls):
    docker = files["vm/docker-vm.sh"].decode()
    for app, count in (("vaultwarden", 8), ("nginxproxymanager", 5)):
        script = files[f"install/{app}-install.sh"].decode()
        expected = set()
        for url in re.findall(r'pxs_unpack "(https://[^"]+)"', script):
            for arch, cpu in (("x64", "x86_64"), ("arm64", "aarch64")):
                for part in ("cargo", "rustc", "rust-std"):
                    expected.add(url.replace("$component", part).replace("$arch", arch)
                                 .replace("$triple", cpu + "-unknown-linux-gnu"))
        require(len(expected) == count and expected == urls[app], app + " asset isolation")
        for guard in (("SIGNUPS_ALLOWED=false", "PUSH_ENABLED=false", "--locked", "DISABLE_ICON_DOWNLOAD=true")
                      if app == "vaultwarden" else ("--frozen-lockfile", "--ignore-scripts",
                      "IP_RANGES_FETCH_ENABLED=false", 'app.listen(3000, "127.0.0.1"', "/etc/npm.env")):
            require(guard in script, guard)
    for slug, guards in {
        "mqtt": ("allow_anonymous false", "mosquitto_passwd -U", "openssl rand", "pxs_apt_repo mqtt"),
        "jellyfin": ("jellyfin-ffmpeg8", "pxs_apt_repo jellyfin", "8096/health"),
        "calibre-web-automated": ("@sha256:$digest", "--pull=never", "pxs_digest", "mkdir /srv/cwa"),
        "zigbee2mqtt": ("--frozen-lockfile", "User=zigbee2mqtt", "zigbee2mqtt-openrc", "Z2M_ONBOARD_URL"),
    }.items():
        text = files[f"install/{slug}-install.sh"].decode()
        for guard in guards:
            require(guard in text, f"{slug} missing {guard}")
        direct = re.findall(r'(?:pxs_unpack|pxs_apt_repo \w+|pxs_digest) "(https://[^"]+)"', text)
        resolved = {url.replace("$arch", cpu) for url in direct for cpu in ("x64", "arm64")}
        require(resolved == urls[slug] and len(resolved) == (4 if slug == "zigbee2mqtt" else 1),
                f"{slug} dependency mapping")
    haos = files["vm/haos-vm.sh"].decode()
    stable = re.search(r"^stable=([0-9.]+)$", haos, re.M)[1]
    expected = {re.search(r'^URL="([^"]+)"', haos, re.M)[1].replace("${BRANCH}", stable)}
    require(expected == urls["haos"], "HAOS pin")
    expected = set()
    for arch in ("amd64", "arm64"):
        for url in re.findall(r'echo "(https://cloud.debian.org/[^"]+)"', docker):
            for os_name, number in (("bookworm", "12"), ("trixie", "13")):
                expected.add(url.replace("${OS_CODENAME}", os_name).replace(
                    "${OS_VERSION}", number).replace("${arch}", arch))
        ubuntu = re.search(r'echo "(https://cloud-images.ubuntu.com/[^"]+)"', docker)[1]
        for os_name, date in re.findall(r"(\w+)\) build=(\d+)", docker):
            expected.add(ubuntu.replace("$OS_CODENAME", os_name).replace(
                "$build", date).replace("$arch", arch))
    require(expected == urls["docker"], "Docker pins")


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
    urls = check_registry(files)
    check_artifacts(files, urls)
    print(f"PASS telemetry, remote execution and {sum(map(len, urls.values()))} URL locks", flush=True)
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
        with tarfile.open(work / "test.tar.gz", "w:gz") as fixture:
            entry = tarfile.TarInfo("AdGuardHome/AdGuardHome")
            payload = b"#!/bin/sh\nexit 87\n"
            entry.mode, entry.size = 0o755, len(payload)
            fixture.addfile(entry, io.BytesIO(payload))
        (work / ".mock-fixture").touch()
        extension = check_extension(work, base)
        subprocess.run(shell + ["tests/mock.sh", work.relative_to(ROOT).as_posix(), candidate, *extension],
                       check=True, timeout=120)


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        sys.stdout.write(inspect(bundle.contents()[1]))
    else:
        check()
