#!/usr/bin/python3 -I
"""Experimental in-guest updater for the ProxmoxScripts Debian 13 Vaultwarden layout."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib

APP = Path("/opt/vaultwarden")
UNIT = Path("/etc/systemd/system/vaultwarden.service")
BIN = "bin/vaultwarden"
WEB = "web-vault"
DB = "data/db.sqlite3"
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
       "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "HOME": "/nonexistent"}
REPO = "https://github.com/dani-garcia/vaultwarden.git"
LATEST = "https://api.github.com/repos/dani-garcia/vaultwarden/releases/latest"
WEB_URL = "https://github.com/dani-garcia/bw_web_builds/releases/download/v{0}/bw_web_v{0}.tar.gz"
TAG_KEY = "B9B7A108373276BF3C0406F9FC8A7D14C3CD543A"
WEB_KEY = "13BB3A34C9E380258CE43D595CB150B31F6426BC"
OWNER = "Nattkryper/ProxmoxScripts sk-ssh-ed25519@openssh.com AAAAGnNrLXNzaC1lZDI1NTE5QG9wZW5zc2guY29tAAAAIMOdYQS1tI34he4IMCgiN7gmQHf39Ew5OqSlyexP3iMzAAAABHNzaDo= ProxmoxScripts-release"
RUST = {
    "cargo-1.99.1-x86_64-unknown-linux-gnu.tar.xz":
        "53f3521949404d595efb06a55c12c5658d4ed1c75566f33d3d514eaebe70bd8a",
    "cargo-1.99.1-aarch64-unknown-linux-gnu.tar.xz":
        "5156832e0c1254e9b49a79edabdc6d4c35f32f8fc1cf3ca700f268ff96087ab0",
    "rustc-1.99.1-x86_64-unknown-linux-gnu.tar.xz":
        "2ff05ff9c08a90861e7f6e4065b40a8b87463b4576186fd613871c3e37f2091f",
    "rustc-1.99.1-aarch64-unknown-linux-gnu.tar.xz":
        "acdcdfe09ae1f103aa9a2b7f88903a9588bc2e99288af10e6fbf5514e2e49f25",
    "rust-std-1.99.1-x86_64-unknown-linux-gnu.tar.xz":
        "109b074225bf5b9ea3820890876bfdf4ed161adbfaf94b2b4b5984c85ee5d958",
    "rust-std-1.99.1-aarch64-unknown-linux-gnu.tar.xz":
        "e25668477083d6a9ddb87b9beb9c00742225f38233ccb4bfba3afa7a07427f52",
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args, cwd="/", data=None, limit=300, stream=False):
    p = subprocess.run(args, cwd=cwd, input=data, env=ENV, timeout=limit,
                       stdout=None if stream else subprocess.PIPE, stderr=None if stream else subprocess.PIPE)
    require(p.returncode == 0, f"{args[0]} failed (exit {p.returncode})")
    return p.stdout


def version(s):
    require(isinstance(s, str) and re.fullmatch(r"[1-9]\d{0,4}\.\d{1,4}\.\d{1,4}", s, re.ASCII),
            "Expected a stable numeric release")
    return tuple(map(int, s.split(".")))


def download(url, dest, size, digest=None):
    run("curl", "-qfsSL", "--proto", "=https", "--proto-redir", "=https",
        "--connect-timeout", "15", "--max-time", "290", "--max-filesize", str(size),
        "-o", dest, url)
    if digest:
        with dest.open("rb") as f:
            require(hashlib.file_digest(f, "sha256").hexdigest() == digest, "SHA-256 mismatch")


def verify(work, key, sig, payload):
    ring = work / (key + ".gpg")
    ring.write_bytes(base64.b64decode(KEYS[key]))
    status = run("gpgv", "--keyring", ring, "--status-fd", "1", sig, payload).decode()
    lines = [line.split() for line in status.splitlines() if line.startswith("[GNUPG:] ")]
    valid = [l for l in lines if l[1] == "VALIDSIG"]
    require(len(valid) == 1 and valid[0][2] == key and valid[0][9] in ("8", "9", "10")
            and not any(l[1] in ("EXPKEYSIG", "EXPSIG", "REVKEYSIG", "KEYEXPIRED",
                                 "BADSIG", "ERRSIG", "NO_PUBKEY") for l in lines),
            "Untrusted or expired upstream signature")


def signed_source(work, tag):
    version(tag)
    repo = work / "repo"
    run("git", "init", "--bare", "--template=", repo)
    ref = "refs/tags/" + tag
    run("git", "-c", "fetch.fsckObjects=true", "-c", "http.followRedirects=false",
        "fetch", "--no-tags", "--depth=1", REPO, ref + ":" + ref, cwd=repo)
    raw = run("git", "cat-file", "tag", ref, cwd=repo)
    marker = b"-----BEGIN PGP SIGNATURE-----"
    require(raw.count(marker) == 1, "Expected one signed Git tag")
    body, sig = raw.split(marker)
    (work / "tag").write_bytes(body)
    (work / "tag.asc").write_bytes(marker + sig)
    verify(work, TAG_KEY, work / "tag.asc", work / "tag")
    m = re.match(rb"object ([0-9a-f]{40})\ntype commit\ntag ([^\n]+)\n", body)
    require(m and m[2].decode() == tag, "Signed tag name mismatch")
    commit = m[1].decode()
    done(f"Server signature verified  ·  {commit[:12]}")
    run("git", "archive", "--prefix=source/", "-o", work / "server.tar", commit, cwd=repo)


def approved(work, path):
    # Separate opt-in trust path. Never try this automatically on a vendor failure.
    data = path.read_bytes()
    signers = work / "allowed_signers"
    signers.write_text(OWNER + "\n")
    run("ssh-keygen", "-Y", "verify", "-f", signers, "-I", "Nattkryper/ProxmoxScripts",
        "-n", "proxmoxscripts-vaultwarden", "-s", str(path) + ".sig", data=data)
    doc = json.loads(data)
    require(set(doc) == {"server", "web", "server_sha256", "web_sha256"}
            and all(re.fullmatch("[0-9a-f]{64}", doc[k]) for k in ("server_sha256", "web_sha256")),
            "Invalid signed app manifest")
    version(doc["server"])
    version(doc["web"])
    return doc


def unpack(src, dest, prefix=None):
    with tarfile.open(src) as t:
        total = 0
        for member in t:
            parts = Path(member.name).parts
            require(parts and not member.name.startswith("/") and ".." not in parts,
                    "Unexpected archive path")
            if prefix is None:
                prefix = parts[0]
            require(parts[0] == prefix, "Unexpected archive root")
            if member.issym() and parts[1:] == ("Dockerfile",) and dest.name == "source":
                continue
            total += member.size
            require((member.isfile() or member.isdir()) and total <= 2**31, "Unsafe archive entry")
            if len(parts) > 1:
                member.name = "/".join(parts[1:])
                t.extract(member, dest, filter="data")


def stage(work, local, manifest=None):
    if manifest:
        doc = approved(work, manifest.resolve())
        tag = doc["server"]
    else:
        step("Looking up the latest stable Vaultwarden release")
        download(LATEST, work / "latest", 2**20)
        info = json.loads((work / "latest").read_bytes())
        require(info["draft"] is False and info["prerelease"] is False, "Expected stable release")
        tag = info["tag_name"]
    require(version(tag) >= version(local[0]), "Refusing server downgrade")
    step(f"Checking Vaultwarden {tag} against the signed manifest" if manifest else
         f"Fetching Vaultwarden {tag} and checking its Git tag signature")
    if manifest:
        download("https://codeload.github.com/dani-garcia/vaultwarden/tar.gz/refs/tags/" + tag,
                 work / "server.tar", 64 << 20, doc["server_sha256"])
    else:
        signed_source(work, tag)
    src = work / "source"
    unpack(work / "server.tar", src, "vaultwarden-" + tag if manifest else "source")
    settings = (src / "docker/DockerSettings.yaml").read_text()
    matches = re.findall(r'^vault_version: "v([^"]+)"$', settings, re.MULTILINE)
    require(len(matches) == 1, "Cannot establish Web Vault pairing")
    web = matches[0]
    require(version(web) >= version(local[1]), "Refusing Web Vault downgrade")
    require(not manifest or doc["web"] == web, "Manifest pairing mismatch")
    url = WEB_URL.format(web)
    archive = work / "web.tar.gz"
    step(f"Downloading and verifying the matching Web Vault {web}")
    download(url, archive, 128 << 20, doc["web_sha256"] if manifest else None)
    if not manifest:
        download(url + ".asc", work / "web.asc", 32768)
        verify(work, WEB_KEY, work / "web.asc", archive)
    unpack(archive, work / WEB, WEB)
    require(web_version(work) == web, "Web Vault archive version mismatch")
    done(f"Verified     Vaultwarden {tag}  ·  Web Vault {web}")
    return tag, web


def web_version(root):
    require((root / WEB / "index.html").is_file(), "Missing web client")
    return json.loads((root / WEB / "vw-version.json").read_bytes())["version"]


def build(work, tag):
    src = work / "source"
    minimum = tomllib.loads((src / "Cargo.toml").read_text())["workspace"]["package"]["rust-version"]
    require(version(minimum) <= version("1.99.1"), "A reviewed Rust refresh is required")
    packages = tomllib.loads((src / "Cargo.lock").read_text())["package"]
    for p in packages:
        if "source" in p:
            require(p["source"] == "registry+https://github.com/rust-lang/crates.io-index"
                    and re.fullmatch("[a-f0-9]{64}", p.get("checksum", "")), "Unapproved Cargo dependency")
    triple = platform.machine() + "-unknown-linux-gnu"
    tool = work / "rust"
    tool.mkdir()
    for name in ("rustc", "cargo", "rust-std"):
        base = name + "-1.99.1-" + triple
        archive = work / (base + ".tar.xz")
        download("https://static.rust-lang.org/dist/2026-10-15/" + archive.name,
                 archive, 512 << 20, RUST[archive.name])
        with tarfile.open(archive) as t:
            t.extractall(work / name, filter="data")
        folder = name if name != "rust-std" else name + "-" + triple
        shutil.copytree(work / name / base / folder, tool, dirs_exist_ok=True, symlinks=True)
    # Build scripts run only under a fresh non-login account. Keep source and tools read-only.
    home = work / "home"
    home.mkdir(mode=0o700)
    run("chmod", "-R", "a+rX", tool, src)
    work.chmod(0o711)
    user = "pxsvw" + secrets.token_hex(6)
    run("useradd", "--system", "-M", "-U", "-s", "/usr/sbin/nologin", user)
    try:
        run("chown", user, home)
        run("systemd-run", "--quiet", "--wait", "--pipe", "--collect", "--service-type=exec",
            "-p", "User=" + user, "-p", "NoNewPrivileges=yes", "-p", "ProtectSystem=strict",
            "-p", "ProtectHome=yes", "-p", "PrivateTmp=yes", "-p", "RuntimeMaxSec=7200",
            "-p", f"ReadWritePaths={home}", "-p", f"InaccessiblePaths={APP}",
            "--working-directory=" + str(src), "/usr/bin/env", "-i", f"HOME={home}",
            f"PATH={tool}/bin:/usr/bin:/bin", f"VW_VERSION={tag}", "CARGO_BUILD_JOBS=2",
            "CARGO_PROFILE_RELEASE_LTO=false", "CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16",
            "cargo", "build", "--locked", "--features", "sqlite,mysql,postgresql",
            "--release", "--target-dir", home / "target", limit=7300, stream=True)
    finally:
        work.chmod(0o700)
        run("userdel", user)
    output = home / "target/release/vaultwarden"
    require(output.resolve() == output and stat.S_ISREG(output.lstat().st_mode)
            and output.stat().st_nlink == 1, "Unexpected build output")
    shutil.copyfile(output, work / "vaultwarden")
    (work / "vaultwarden").chmod(0o755)


def service(action):
    run("systemctl", action, "vaultwarden.service", limit=150)


def healthy(retries=1):
    for i in range(retries):
        if i:
            time.sleep(1)
        try:
            service("is-active")
            code = run("curl", "-qksS", "--max-time", "3", "--noproxy", "*", "-o", "/dev/null",
                       "-w", "%{http_code}", "https://127.0.0.1:8000/alive")
            if code == b"200":
                return
        except RuntimeError:
            pass
    raise RuntimeError("Local Vaultwarden health check failed")


def installed():
    result = run("runuser", "-u", "vaultwarden", "--", APP / BIN, "--version", cwd=APP).decode()
    m = re.search(r"^Vaultwarden ([0-9.]+)$", result, re.MULTILINE)
    require(m, "Cannot detect Vaultwarden version")
    pair = m[1], web_version(APP)
    for v in pair:
        version(v)
    return pair


def layout():
    require(APP.resolve() == APP and not APP.is_mount(), "Expected a local /opt/vaultwarden")
    for p in (APP, APP / "bin", APP / BIN, APP / WEB, APP / ".env", UNIT):
        require(p.resolve() == p and p.stat().st_uid == 0 and not p.stat().st_mode & 0o022,
                "Unsupported permissions or link in service layout")
    require((APP / DB).resolve() == APP / DB, "Custom data link")
    require(re.fullmatch(r"#!/bin/bash -p\nexec /bin/bash -p /opt/proxmoxscripts/([0-9a-f]{64})"
                         r"/pilot.sh \1 update-vaultwarden\n", Path("/usr/bin/update").read_text()),
            "Expected original ProxmoxScripts updater")
    require(hashlib.sha256(UNIT.read_bytes()).hexdigest() == "f836f077072ec5997b148eff14a1a9c4a53c83e87752e9cd21b2f61162a8cebf"
            and not run("systemctl", "show", "vaultwarden", "-p", "DropInPaths", "--value").strip()
            and run("systemctl", "show", "vaultwarden", "-p", "FragmentPath", "--value").strip()
            == bytes(UNIT), "Custom systemd service requires review")
    config = (APP / ".env").read_text().splitlines()
    require(all(re.fullmatch(r"(ADMIN_TOKEN|SIGNUPS_ALLOWED|DISABLE_ICON_DOWNLOAD|PUSH_ENABLED|"
                             r"ROCKET_ADDRESS|ROCKET_TLS|DATABASE_MAX_CONNS|WEB_VAULT_ENABLED)=.*", line)
                or line in ("DATA_FOLDER=/opt/vaultwarden/data", "WEB_VAULT_FOLDER=/opt/vaultwarden/web-vault")
                for line in config) and (APP / DB).is_file(), "Expected stock SQLite layout")
    saved = APP / "data/config.json"
    if saved.exists():
        require(saved.resolve() == saved and saved.is_file(), "Custom config link")
        settings = json.loads(saved.read_bytes())
        require(not any(settings.get(k) for k in ("database_url", "data_folder", "attachments_folder",
                                                    "sends_folder", "rsa_key_filename", "web_vault_folder")),
                "Custom storage settings require review")


def space():
    require(not any(line.split()[4].startswith(str(APP) + "/")
                    for line in Path("/proc/self/mountinfo").read_text().splitlines()),
            "Nested mount detected")
    size = int(run("du", "-sb", APP).split()[0])
    require(shutil.disk_usage(APP).free > 2 * size + (512 << 20), "Insufficient backup space")


def check_copy(root):
    for p in root.rglob("*"):
        mode = p.lstat().st_mode
        require(stat.S_ISREG(mode) or stat.S_ISDIR(mode), "Unsupported file or link in backup")
    # Opening a WAL database as root can leave root-owned sidecars. Check a scratch copy.
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        for suffix in ("", "-wal", "-journal"):
            src = root / (DB + suffix)
            if src.exists():
                shutil.copyfile(src, Path(tmp) / src.name)
        db = sqlite3.connect((Path(tmp) / "db.sqlite3").as_uri() + "?mode=rw", uri=True)
        try:
            require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "Database check failed")
        finally:
            db.close()


def activate(work, target):
    save = Path(tempfile.mkdtemp(dir=APP.parent, prefix=".pxs-vw-backup-"))
    old, new = save / "original", save / "next"
    print("Keep this private recovery directory:", save, flush=True)
    shutil.copy2(UNIT, save / UNIT.name)
    try:
        service("stop")
        step("Copying the installation and checking SQLite integrity")
        run("cp", "-a", "--reflink=auto", APP, new, limit=1800)
        check_copy(new)
        shutil.copyfile(work / "vaultwarden", new / BIN)
        (new / BIN).chmod(0o755)
        shutil.rmtree(new / WEB)
        shutil.copytree(work / WEB, new / WEB)
        run("chmod", "-R", "a+rX", new / WEB)
        step("Switching versions and checking service health")
        APP.rename(old)
        new.rename(APP)
        service("start")
        healthy(45)
        require(installed() == target, "Activated versions did not match")
    except BaseException:
        if old.exists():
            service("stop")
            if APP.exists():
                APP.rename(save / "failed")
            old.rename(APP)
        service("start")
        healthy(45)
        print("Original installation restarted. Check the recovery directory before retrying.")
        raise
    print("Local health check passed. Original retained at", old)


def paint(code, label):
    if sys.stdout.isatty() and os.getenv("TERM") != "dumb" and "NO_COLOR" not in os.environ:
        return f"\033[{code}m{label}\033[0m"
    return label


def step(label):
    print("  " + paint("1;36", "➜") + "  " + label, flush=True)


def done(label):
    print("  " + paint("1;32", "✔") + "  " + label, flush=True)


def menu():
    require(sys.stdin.isatty() and sys.stdout.isatty(), "Open an interactive console or use --check")
    print(paint("1;36", """
  ╭──────────────────────────────────────────────────╮
  │  Vaultwarden     ·     ProxmoxScripts  v0.3 lab  │
  ╰──────────────────────────────────────────────────╯"""))
    print(paint("1;34", "\n  📋  Vaultwarden Update Options\n"))
    for number, label in enumerate((
            "Update Vaultwarden and Web Vault",
            "Check versions and verify signatures only",
            "Update Debian packages and restart Vaultwarden",
            "Set admin token for invitations"), 1):
        print("    " + paint("1;36", f"{number})") + " " + label)
    print("    " + paint("1;36", "0)") + " Exit\n")
    while True:
        choice = input("  Select [1] or q to quit > ").strip().lower() or "1"
        if choice in ("0", "q"):
            return "0"
        if choice in ("1", "2", "3", "4"):
            return choice
        print("  Choose 1–4 or 0 to exit.")


def packages():
    if input("  Upgrade Debian packages and restart Vaultwarden? [y/N] ").strip().lower() != "y":
        print("  Cancelled.")
        return
    step("Refreshing Debian package indexes")
    run("apt-get", "--error-on=any", "update", stream=True, limit=900)
    step("Upgrading Debian packages")
    run("apt-get", "upgrade", "-y", stream=True, limit=3600)
    step("Restarting Vaultwarden")
    service("restart")
    healthy(45)
    done("Debian packages updated. Vaultwarden is healthy.")


def replace_env(path, data):
    info = path.stat()
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        new = Path(tmp) / ".env"
        new.write_bytes(data)
        os.chown(new, info.st_uid, info.st_gid)
        new.chmod(stat.S_IMODE(info.st_mode))
        new.replace(path)


def admin_token():
    import getpass
    import warnings
    require(not (APP / "data/config.json").exists(),
            "Saved settings take precedence. Change your token in the admin panel.")
    path = APP / ".env"
    original = path.read_bytes()
    require(len(re.findall(rb"(?m)^ADMIN_TOKEN=", original)) == 1, "Expected one ADMIN_TOKEN entry")
    print("  Saving a token restarts Vaultwarden. Leave blank to cancel.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        token = getpass.getpass("  New admin token (at least 24 characters) > ")
        if not token:
            print("  Cancelled.")
            return
        require(len(token) >= 24, "Token too short")
        require(token == getpass.getpass("  Repeat admin token > "), "Tokens did not match")
    digest = run("argon2", secrets.token_hex(16), "-id", "-t", "2", "-m", "16", "-p", "1",
                 "-e", data=token.encode()).strip()
    del token
    require(digest.startswith(b"$argon2id$") and b"\n" not in digest, "Invalid token hash")
    changed = re.sub(rb"(?m)^ADMIN_TOKEN=.*$", lambda _: b"ADMIN_TOKEN='" + digest + b"'", original)
    require(path.read_bytes() == original, "Settings changed. Retry.")
    step("Saving the token hash and restarting Vaultwarden")
    replace_env(path, changed)
    try:
        service("restart")
        healthy(45)
    except BaseException:
        replace_env(path, original)
        service("restart")
        healthy(45)
        raise
    done("Admin token saved. Vaultwarden is healthy.")


def install_menu(folder):
    upper, lower = folder / "Update", folder / "update"
    content = Path(__file__).read_bytes()
    previous = "1de2636e129b8155450edccbc14a50b71049959e4abcd3645a90f24f4d62e672"
    require(not upper.is_symlink() and (not upper.exists() or (upper.is_file() and
            (upper.read_bytes() == content or hashlib.sha256(upper.read_bytes()).hexdigest() == previous))),
            "An unrelated local Update already exists. Leaving both commands unchanged.")
    linked = lower.is_symlink() and lower.readlink() == Path("Update")
    require(linked or not os.path.lexists(lower),
            "An unrelated local update already exists. Leaving both commands unchanged.")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        new = Path(tmp) / "menu"
        new.write_bytes(content)
        new.chmod(0o700)
        if not linked:
            lower.symlink_to("Update")
        try:
            new.replace(upper)
        except BaseException:
            if not linked:
                lower.unlink()
            raise
    done("Installed the shared update menu in /usr/local/bin")


def dispatch(opts):
    if opts.install:
        require(not opts.approved and not opts.check, "Run --install by itself")
        opts.check = True
        execute(opts, Path("/opt"))
        install_menu(Path("/usr/local/bin"))
        return
    if not opts.check and not opts.approved:
        choice = menu()
        if choice == "0":
            return
        if choice in ("3", "4"):
            layout()
            healthy()
            if choice == "3":
                packages()
            else:
                admin_token()
            return
        opts.check = choice == "2"
    execute(opts, Path("/opt"))


def main():
    import fcntl
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check", action="store_true", help="verify both releases without applying")
    args.add_argument("--approved", type=Path, help="explicit local owner-signed app manifest")
    args.add_argument("--install", action="store_true", help="verify first, then install one local menu")
    opts = args.parse_args()
    require(os.geteuid() == 0 and platform.freedesktop_os_release().get("ID") == "debian"
            and platform.freedesktop_os_release().get("VERSION_ID") == "13", "Use inside Debian 13 as root")
    os.umask(0o022)
    if opts.approved:
        opts.approved = opts.approved.resolve()
    os.chdir("/")
    lock = open("/run/pxs-vaultwarden.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    dispatch(opts)


def execute(opts, staging):
    for cmd in ("curl", "runuser", "systemctl", *(("ssh-keygen",) if opts.approved else ("git", "gpgv"))):
        require(shutil.which(cmd, path=ENV["PATH"]), "Missing dependency: " + cmd)
    require(shutil.disk_usage(staging).free > 1 << 30, "Need 1 GiB free for staging")
    step("Checking service configuration and local health")
    layout()
    healthy()
    local = installed()
    done(f"Installed    Vaultwarden {local[0]}  ·  Web Vault {local[1]}")
    with tempfile.TemporaryDirectory(dir=staging, prefix=".pxs-vw-stage-") as folder:
        work = Path(folder)
        target = stage(work, local, opts.approved)
        if target == local:
            done("Already at the verified versions. No changes.")
            return
        if opts.check:
            done("Upgrade available. Check only. No changes.")
            return
        require(sys.stdin.isatty(), "Interactive confirmation required")
        print("Lab update with downtime. Use an isolated clone with a tested backup and no clients.")
        if input("Type the target server version to proceed: ") != target[0]:
            print("Cancelled.")
            return
        space()
        if local[0] != target[0]:
            require(shutil.disk_usage(APP).free > 6 << 30, "Need 6 GiB free for build")
            step("Verifying the Rust toolchain and compiling Vaultwarden")
            build(work, target[0])
        else:
            shutil.copyfile(APP / BIN, work / "vaultwarden")
        layout()
        healthy()
        require(installed() == local, "Installation changed during staging")
        space()
        step("Stopping Vaultwarden for the local backup")
        activate(work, target)


KEYS = {
    TAG_KEY: """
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
""",
    WEB_KEY: """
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
R7LjgUKsgqNdWvGBFxc=
""",
}


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        # Never dump configuration, command output, local data paths or passwords.
        print("Stopped:", str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__,
              file=sys.stderr)
        sys.exit(1)
