#!/usr/bin/python3 -I
"""ProxmoxScripts experimental guest update menu. Run inside the guest except for --haos."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import runpy
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import textwrap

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
    if screen and stream:
        # Keep child output out of the terminal. Stage labels never include raw command output.
        preview = "--simulate" in args
        p = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, env=ENV, timeout=limit,
                           stdout=subprocess.PIPE if preview else subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        require(p.returncode == 0, f"{args[0]} failed (exit {p.returncode}). Review locally with --text.")
        if preview and p.stdout:
            plan = "".join(ch for ch in p.stdout.decode(errors="replace") if ch.isprintable() or ch == "\n")
            require(len(plan) <= 20000, "Long package plan. Review with --text.")
            if screen.dialog("Package preview", "--scrolltext", "--msgbox", plan, "16", "60") is None:
                raise RuntimeError("Package preview cancelled")
        return p.stdout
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
        step("Checking for Vaultwarden updates", 18)
        download(LATEST, work / "latest", 2**20)
        info = json.loads((work / "latest").read_bytes())
        require(info["draft"] is False and info["prerelease"] is False, "Expected stable release")
        tag = info["tag_name"]
    require(version(tag) >= version(local[0]), "Refusing server downgrade")
    step(f"Checking the Vaultwarden {tag} manifest" if manifest else
         f"Verifying the Vaultwarden {tag} Git tag", 25)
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
    step(f"Verifying Web Vault {web}", 38)
    download(url, archive, 128 << 20, doc["web_sha256"] if manifest else None)
    if not manifest:
        download(url + ".asc", work / "web.asc", 32768)
        verify(work, WEB_KEY, work / "web.asc", archive)
    unpack(archive, work / WEB, WEB)
    require(web_version(work) == web, "Web Vault archive version mismatch")
    note(f"Server source\nhttps://github.com/dani-garcia/vaultwarden/releases/tag/{tag}\n"
         f"Web Vault source\nhttps://github.com/dani-garcia/bw_web_builds/releases/tag/v{web}")
    done(f"Verified     Vaultwarden {tag}  ·  Web Vault {web}")
    return tag, web


def web_version(root):
    require((root / WEB / "index.html").is_file(), "Missing web client")
    return json.loads((root / WEB / "vw-version.json").read_bytes())["version"]


def build(work, tag):
    import tomllib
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
        step("Compiling Vaultwarden with locked dependencies", 62)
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
    if ALPINE:
        return unit("vaultwarden", "status" if action == "is-active" else action)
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
                or (line.startswith(PAUSED_TOKEN.decode()) and TOKEN_HASH.fullmatch(line.encode()[len(PAUSED_TOKEN):]))
                or line in ("DATA_FOLDER=/opt/vaultwarden/data", "WEB_VAULT_FOLDER=/opt/vaultwarden/web-vault")
                for line in config) and (APP / DB).is_file(), "Expected stock SQLite layout")
    saved = APP / "data/config.json"
    if saved.exists():
        require(saved.resolve() == saved and saved.is_file(), "Custom config link")
        settings = json.loads(admin_file(saved))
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
    import sqlite3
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
    note(f"Keep this private recovery directory: {save}")
    shutil.copy2(UNIT, save / UNIT.name)
    try:
        service("stop")
        step("Backing up and checking the database", 80)
        run("cp", "-a", "--reflink=auto", APP, new, limit=1800)
        check_copy(new)
        shutil.copyfile(work / "vaultwarden", new / BIN)
        (new / BIN).chmod(0o755)
        shutil.rmtree(new / WEB)
        shutil.copytree(work / WEB, new / WEB)
        run("chmod", "-R", "a+rX", new / WEB)
        step("Switching versions and checking service health", 90)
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
        note("Original installation restarted. Check the recovery directory before retrying.")
        raise
    note(f"Local health check passed. Original retained at {old}")


def paint(code, label):
    if sys.stdout.isatty() and os.getenv("TERM") != "dumb" and "NO_COLOR" not in os.environ:
        return f"\033[{code}m{label}\033[0m"
    return label


BRAND = "Dystem's Proxmox Scripts"
WHIPTAIL = "/usr/bin/whiptail"
screen = None


def use_screen(opts):
    if (opts.install or opts.provision or opts.text or opts.check or not sys.stdin.isatty()
            or not sys.stdout.isatty() or os.environ.get("TERM", "dumb") in ("", "dumb")
            or not os.access(WHIPTAIL, os.X_OK)):
        return False
    size = os.get_terminal_size()
    return size.columns >= 64 and size.lines >= 18


class Screen:
    """One terminal owner at a time. Only fixed labels and local summaries go to the gauge."""
    def __init__(self):
        self.gauge = None
        self.title = "Update"
        self.percent = 0
        self.notes = []
        self.env = dict(os.environ, NEWT_COLORS="root=white,blue\nroottext=white,blue")

    def command(self, title):
        return [WHIPTAIL, "--backtitle", BRAND, "--title", title, "--clear"]

    def close(self):
        if self.gauge is not None:
            proc, self.gauge = self.gauge, None
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
            proc.wait()

    def dialog(self, title, *args):
        self.close()
        p = subprocess.run(self.command(title) + list(args), env=self.env,
                           stderr=subprocess.PIPE, text=True)
        if p.returncode == 1 or (p.returncode == 255 and not p.stderr):
            return None
        require(p.returncode == 0, "Unable to display dialog. Retry with --text.")
        return p.stderr.rstrip("\r\n")

    def finish(self):
        self.close()
        # Reset the blue background before erasing only the visible terminal.
        if sys.stdout.isatty():
            sys.stdout.write("\033[0m\033[2J\033[H")
            sys.stdout.flush()

    def progress(self, percent, label):
        self.percent = max(self.percent, percent)
        # Whiptail reserves two columns for the border and two for the text margins.
        width = 60
        lines = textwrap.wrap(" ".join(label.split()), width=48, max_lines=2, placeholder="...")
        message = "\n".join(line.center(width - 4).rstrip() for line in lines)
        if self.gauge is None:
            self.gauge = subprocess.Popen(self.command(self.title) +
                                          ["--gauge", f" \n{message}\n ", "9", str(width), str(self.percent)],
                                          env=self.env, stdin=subprocess.PIPE, text=True)
        try:
            self.gauge.stdin.write(f"XXX\n{self.percent}\n \n{message}\nXXX\n")
            self.gauge.stdin.flush()
        except BrokenPipeError:
            # A closed display must not abort a restore or leave a service stopped.
            self.close()

    @staticmethod
    def link_size(height):
        size = shutil.get_terminal_size(fallback=(64, 18))
        return str(min(height, max(16, size.lines - 1))), str(min(106, max(62, size.columns - 2)))

    def confirm(self, label):
        detail = "\n".join(self.notes[-3:])
        prompt = (detail + "\n\n" if detail else "") + label + "\n\nUse a tested backup. Services may restart."
        return self.dialog(self.title, "--defaultno", "--yes-button", "Continue", "--no-button",
                           "Cancel", "--scrolltext", "--yesno", prompt, *self.link_size(21)) is not None

    def result(self, error=None):
        self.close()
        if not self.notes and not error:
            return
        text = "\n\n".join(self.notes)
        if error:
            text = error + "\n\n" + text
        self.dialog("Update stopped" if error else self.title, "--scrolltext", "--msgbox",
                    text, *self.link_size(22))


def note(message):
    if screen:
        screen.notes.append(str(message))
    else:
        print(message, flush=True)


def step(label, percent=10):
    if screen:
        screen.progress(percent, label)
    else:
        print("  " + paint("1;36", "➜") + "  " + label, flush=True)


def done(label):
    if screen:
        screen.notes.append(label)
    else:
        print("  " + paint("1;32", "✔") + "  " + label, flush=True)


def select(title, summary, actions, back="Exit"):
    require(sys.stdin.isatty() and sys.stdout.isatty(), "Use an interactive console or --check")
    choices = {str(i): key for i, (key, _) in enumerate(actions, 1)}
    if screen:
        entries = [v for i, (_, label) in enumerate(actions, 1) for v in (str(i), label)]
        answer = screen.dialog(title, "--ok-button", "Select", "--cancel-button", back,
                               "--menu", summary, *screen.link_size(21), str(min(len(actions), 5)), *entries)
        if answer is None:
            return "exit"
        require(answer in choices, "Invalid menu response")
        return choices[answer]
    print(paint("1;36", "\n" + BRAND + "  |  " + title))
    print(summary)
    for i, (_, label) in enumerate(actions, 1):
        print(f"  {i}  {label}")
    while True:
        reply = input(f"  0  {back}\n  Select > ").strip().lower()
        if reply in ("", "0", "q"):
            return "exit"
        if reply in choices:
            return choices[reply]
        print("Choose a listed number.")


def details(title, message):
    if screen:
        screen.dialog(title, "--scrolltext", "--msgbox", message, *screen.link_size(22))
    else:
        print(title + "\n" + message)


def short(value, width=20):
    value = "".join(c for c in str(value) if c.isprintable())
    return value if len(value) <= width else value[:width-3] + "..."


def service_status(app):
    try:
        health(app)
        return "Healthy"
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return "Check failed"


def status_color(status):
    if "failed" in status or "Unknown" in status:
        return "red"
    if "available" in status or "missing" in status:
        return "yellow"
    return "green"


def menu(app, summary, actions):
    if screen:
        screen.title = NAMES[app] + "  |  Update Manager"
        # Whiptail applies one palette to the whole menu. Keep the blue desktop.
        screen.env["NEWT_COLORS"] = ("root=white,blue\nroottext=white,blue\ntitle=" +
                                     status_color(summary) + ",blue")
    else:
        summary = paint({"red": "1;31", "yellow": "1;33", "green": "1;32"}[status_color(summary)], summary)
    try:
        return select(NAMES[app] + "  |  Update Manager", summary, actions)
    finally:
        if screen:
            screen.env["NEWT_COLORS"] = "root=white,blue\nroottext=white,blue"


def application(app, opts):
    if app in APT or (ALPINE and app in APK):
        if getattr(opts, "dashboard", False):
            return package_update(app, check=True, dashboard=True)
        return package_update(app, opts.check)
    if app == "vaultwarden":
        return execute(opts, Path("/opt"))
    return migration(app, opts)


def system_count(app, refreshed):
    if not refreshed:
        if ALPINE:
            run("apk", "update", limit=900)
        else:
            if app in APT:
                apt_source(app)
            run("apt-get", "--error-on=any", "update", limit=900)
    if ALPINE:
        return len(run("apk", "list", "--upgradable").splitlines())
    plan = run("apt-get", "--no-remove", "upgrade", "--simulate")
    count = re.search(rb"(?m)^(\d+) upgraded,", plan)
    require(count, "Cannot read APT simulation")
    return int(count[1])


def scan(app):
    check = argparse.Namespace(check=True, approved=None, dashboard=True)
    packaged = app in APT or (ALPINE and app in APK)
    step("Checking service health", 5)
    state = service_status(app)
    candidate = count = None
    try:
        step("Checking application versions", 12)
        candidate = application(app, check)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, IndexError,
            subprocess.TimeoutExpired, tarfile.TarError) as exc:
        note("Application check failed. " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__))
    # Never bypass a failed application or repository check with a system upgrade.
    if candidate is not None:
        try:
            step("Checking for system updates", 82)
            count = system_count(app, packaged)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            note("System check failed. " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__))
    return candidate, count, state


def dashboard_options(app, candidate, count, state):
    actions = []
    packaged = app in APT or (ALPINE and app in APK)
    if candidate is None:
        versions, status = "Unknown", "Check failed"
    else:
        current, target, available = candidate
        versions = short(current) + "  ->  " + short(target) if available else short(current, 38)
        status = "Update available" if available else "Up to date"
        if state == "Healthy":
            if available and count:
                actions.append(("all", "Update everything"))
            if available:
                actions.append(("app", "Update " + NAMES[app]))
            if count and not (packaged and available):
                actions.append(("system", "Update system packages"))
    missing = app in (NPM, Z2M) and not ALPINE and not shutil.which("git", path=ENV["PATH"])
    if missing:
        status += " / Git missing"
    packages = "Unknown" if count is None else (f"{count} available" if count else "Up to date")
    if packaged and count:
        packages += " (may include app)"
    summary = (f"Version       {versions}\nApplication   {status}\n"
               f"System        {packages}\nService       {state}")
    return summary, actions + [("advanced", "Advanced options")]


DH = Path("/opt/dockhand")
DH_IMAGE = "docker.io/fnsys/dockhand@sha256:"
DH_PROJECT = "pxs-dockhand"


def dh_local():
    """Only manage our own Compose project. Never adopt a container by name."""
    require(DH.resolve() == DH, "Unexpected Dockhand directory link")
    record = DH / "pxs.json"
    config = None
    if DH.exists():
        info = DH.stat()
        require(DH.is_dir() and info.st_uid == 0 and not info.st_mode & 0o077
                and not record.is_symlink() and record.is_file() and record.stat().st_uid == 0
                and (DH / "data").is_dir() and not (DH / "data").is_symlink(),
                "Existing /opt/dockhand is unmanaged or incomplete. Review locally.")
        config = json.loads(record.read_bytes())
        version(config["version"])
        require(type(config["port"]) is int and 1024 <= config["port"] <= 65535
                and type(config["connected"]) is bool and digest(config["owner"])
                and isinstance(config["history"], list) and config["history"]
                and all(digest(d) for d in config["history"]), "Invalid Dockhand record")
    ids = run("docker", "ps", "-aq", "--no-trunc", "--filter", "name=^/dockhand$").split()
    project = run("docker", "ps", "-aq", "--no-trunc", "--filter",
                  "label=com.docker.compose.project=" + DH_PROJECT).split()
    require(ids == project and len(ids) <= 1 and (not ids or config),
            "Unmanaged Dockhand container or Compose project. No changes made.")
    networks = run("docker", "network", "ls", "--filter", "name=^pxs-dockhand_default$",
                   "--format", "{{.Name}}").split()
    if networks:
        net = json.loads(run("docker", "network", "inspect", "pxs-dockhand_default"))[0]
        require(config and (net["Labels"] or {}).get("com.docker.compose.project") == DH_PROJECT
                and net["Driver"] == "bridge" and set(net["Containers"]) <= {i.decode() for i in ids},
                "Unexpected Dockhand network or other attached containers")
    if not ids:
        return config, None, False
    cid = ids[0].decode()
    require(digest(cid), "Invalid container ID")
    item = json.loads(run("docker", "inspect", "--type", "container", cid))[0]
    label = item["Config"]["Labels"]
    require(label.get("pxs.owner") == config["owner"] and label.get("com.docker.compose.service") == "dockhand"
            and item["Config"]["Image"].removeprefix("docker.io/") ==
            "fnsys/dockhand@sha256:" + config["history"][-1]
            and item["HostConfig"]["PortBindings"] == {"3000/tcp": [
                {"HostIp": "127.0.0.1", "HostPort": str(config["port"])}]}
            and {m["Destination"]: m["Source"] for m in item["Mounts"]} == dh_mounts(config),
            "Unexpected Dockhand image, mounts or port. Review locally.")
    return config, cid, item["State"]["Running"]


def dh_mounts(config):
    data = str(DH / "data")
    mounts = {data: data}
    if config["connected"]:
        mounts["/var/run/docker.sock"] = "/var/run/docker.sock"
    return mounts


def dh_options(actions):
    try:
        config, cid, running = dh_local()
    except (RuntimeError, OSError, ValueError, KeyError, IndexError, TypeError, subprocess.TimeoutExpired):
        note("Dockhand unavailable. Check Docker and any existing Dockhand deployment.")
        return "Unavailable"
    if not cid:
        actions.insert(-1, ("dh-install", "Reinstall Dockhand" if config else "Install Dockhand"))
        return "Data retained" if config else "Optional"
    actions.insert(-1, ("dh-manage", "Manage Dockhand"))
    status = config["version"] + (" running" if running else " stopped")
    if not config["connected"]:
        status += " (setup)"
    if running:
        try:
            with tempfile.TemporaryDirectory() as folder:
                target = publisher(Path(folder), "dockhand", config)
            if target:
                actions.insert(-2, ("dh-update", "Update Dockhand to " + target[0]))
                status += " / update available"
        except (RuntimeError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            status += " / check failed"
    return status


def dh_menu():
    config, cid, running = dh_local()
    require(cid, "Dockhand was removed. Check again.")
    actions = [("dh-stop", "Stop Dockhand") if running else ("dh-start", "Start Dockhand")]
    if running:
        if not config["connected"]:
            actions.insert(0, ("dh-connect", "Connect Docker after admin setup"))
        actions.extend([("dh-restart", "Restart Dockhand"), ("dh-port", "Change local web port")])
    actions.append(("dh-remove", "Uninstall and keep data"))
    return select("Dockhand  |  Advanced", dh_access(config), actions, "Back")


def dh_access(config):
    port = config["port"]
    setup = ("Docker connected." if config["connected"] else
             "Enable authentication and create an admin in Settings.\nThen choose Manage Dockhand > Connect Docker.")
    return (f"On your PC use SSH to the VM:\nssh -N -L {port}:127.0.0.1:{port} user@VM_IP\n"
            f"Open http://127.0.0.1:{port}\n{setup}")


def dh_probe(config):
    url = "http://127.0.0.1:" + str(config["port"]) + "/api/auth/settings"
    code = run("curl", "-qsS", "--noproxy", "*", "--max-time", "4", "-o", "/dev/null",
               "-w", "%{http_code}", url)
    require(code == b"401" or (not config["connected"] and code == b"200"),
            "Unexpected Dockhand authentication response")
    return code == b"401"


def dh_write(config):
    with tempfile.NamedTemporaryFile(dir=DH, delete=False) as f:
        f.write(json.dumps(config).encode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, DH / "pxs.json")


def dh_up(config):
    # No remote Compose files, user-supplied interpolation or implicit pulls.
    service = {"image": DH_IMAGE + config["history"][-1], "container_name": "dockhand",
               "restart": "unless-stopped", "labels": {"pxs.owner": config["owner"]},
               "environment": {"DATA_DIR": str(DH / "data")},
               "volumes": [src + ":" + dest for dest, src in dh_mounts(config).items()],
               "ports": [f"127.0.0.1:{config['port']}:3000"]}
    run("docker", "compose", "--env-file", "/dev/null", "-p", DH_PROJECT, "-f", "-",
        "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "120",
        data=json.dumps({"services": {"dockhand": service}}).encode(), limit=180)


def dh_port(default):
    prompt = "Local TCP port (1024-65535). SSH tunnel required."
    if screen:
        value = screen.dialog("Dockhand", "--inputbox", prompt, "10", "60", str(default))
    else:
        value = input(f"{prompt} [{default}] ").strip() or str(default)
    if value is None:
        return None
    require(re.fullmatch("[1-9][0-9]{3,4}", value) and 1024 <= int(value) <= 65535, "Invalid local port")
    return int(value)


def dh_port_free(port):
    import socket
    with socket.socket() as check:
        try:
            check.bind(("127.0.0.1", port))
        except OSError:
            raise RuntimeError("Local port unavailable. Choose another port.") from None


def dockhand(choice):
    health("docker")
    engine = run("docker", "version", "--format", "{{.Server.Version}}").decode().strip()
    require(int(engine.split(".")[0]) >= 28, "Update Docker to 28 or later for loopback isolation.")
    run("docker", "compose", "version")
    before = dh_local()
    old, cid, running = before
    config = dict(old) if old else {"port": 3000, "history": [], "owner": secrets.token_hex(32)}
    install = choice == "dh-install"
    require(install == (cid is None), "Dockhand installation changed. Check again.")
    if install:
        config["connected"] = False
    if install or choice == "dh-port":
        port = dh_port(config["port"])
        if port is None or (not install and port == config["port"]):
            return
        dh_port_free(port)
        config["port"] = port
    if install or choice == "dh-update":
        with tempfile.TemporaryDirectory() as folder:
            result = publisher(Path(folder), "dockhand", old, reinstall=install)
        require(result, "No newer Dockhand version.")
        target, pin = result
        if not unsigned_consent("dockhand", target, pin):
            return
        config["version"] = target
        if pin not in config["history"]:
            config["history"] = config["history"] + [pin]
    if choice == "dh-connect":
        require(running and not config["connected"] and dh_probe(config),
                "Enable authentication in Dockhand first. Docker remains disconnected.")
        config["connected"] = True
    actions = {"dh-install": "Install in setup mode without the Docker socket",
               "dh-update": "Back up Dockhand data and upgrade", "dh-port": "Change local port and restart",
               "dh-connect": "Grant control of Docker and restart", "dh-remove": "Remove container, keeping data",
               "dh-start": "Start Dockhand", "dh-stop": "Stop Dockhand", "dh-restart": "Restart Dockhand"}
    require(choice in actions and (install or running or choice in ("dh-start", "dh-remove")),
            "Start Dockhand first.")
    note(f"Dockhand {config['version']} | 127.0.0.1:{config['port']} | {DH}/data")
    note("Docker socket access gives Dockhand root-equivalent control of this VM."
         if config["connected"] else "Local access only. Keep untrusted users off this VM.")
    if not confirm(actions[choice] + "?"):
        return
    if install or choice == "dh-update":
        step("Pulling the approved Dockhand digest", 40)
        ref = DH_IMAGE + pin
        run("docker", "pull", ref, stream=True, limit=1800)
        refs = json.loads(run("docker", "image", "inspect", "--format", "{{json .RepoDigests}}", ref))
        require(any(s.removeprefix("docker.io/") == ref.removeprefix("docker.io/") for s in refs),
                "Unexpected local Docker image digest")
    require(before == dh_local(), "Dockhand changed during review. Retry.")
    if choice in ("dh-stop", "dh-remove"):
        if running:
            run("docker", "stop", cid)
        if choice == "dh-remove":
            run("docker", "rm", cid)
        done("Dockhand container removed. Data retained." if choice == "dh-remove" else "Dockhand stopped.")
        return
    if install or choice == "dh-port":
        dh_port_free(config["port"])
    if choice == "dh-connect":
        require(dh_probe(old), "Authentication required")
    if not old:
        DH.mkdir(mode=0o700)
        (DH / "data").mkdir(mode=0o700)
    if choice == "dh-update" or (install and old):
        step("Preparing a local Dockhand backup", 56)
        if cid:
            run("docker", "stop", cid)
        try:
            with tempfile.NamedTemporaryFile(dir=DH, prefix="backup-", suffix=".tar", delete=False) as f:
                run("tar", "--one-file-system", "-cf", f.name, "-C", DH, "data", "pxs.json", limit=1800)
            note("Backup: " + f.name)
        except BaseException:
            if cid:
                run("docker", "start", cid)
            raise
    step("Starting Dockhand and checking local access", 75)
    if choice == "dh-restart":
        run("docker", "restart", cid)
    try:
        dh_write(config)
        dh_up(config)
        current, new_id, active = dh_local()
        require(current == config and active, "Dockhand did not start")
        dh_probe(config)
    except BaseException:
        # Never launch an old image on a potentially migrated database.
        note("Check Dockhand locally. Data retained. Restore a matching backup before downgrading.")
        failed = run("docker", "ps", "-aq", "--no-trunc", "--filter", "name=^/dockhand$",
                     "--filter", "label=pxs.owner=" + config["owner"]).decode().strip()
        if failed and digest(failed):
            run("docker", "stop", failed)
            if failed == cid and old:
                dh_write(old)
        raise
    done("Dockhand is running.\n" + dh_access(config))


def advanced(app, report, preview, managed=False):
    actions = [("details", "Versions and check details"), ("retry", "Check again"),
               ("health", "Check service health")]
    if app in (NPM, Z2M) and not ALPINE and not shutil.which("git", path=ENV["PATH"]):
        actions.append(("git", "Install missing Git"))
    if app == "docker" and managed:
        actions.append(("dh-manage", "Manage Dockhand"))
    if app == "vaultwarden":
        actions.append(("token", "Set or change admin token"))
        actions.append(("panel", "Enable or disable admin panel"))
    actions.append(("restart", "Restart " + NAMES[app]))
    heading = "Preview only  |  Changes disabled" if preview else "Maintenance and diagnostics"
    while True:
        choice = select(NAMES[app] + "  |  Advanced", heading, actions, "Back")
        if choice == "details":
            details("Check details", report)
        elif choice == "health":
            details(NAMES[app], service_status(app))
        elif preview and choice in ("git", "token", "panel", "restart"):
            explanation = {
                "token": "The admin token allows access to Vaultwarden's /admin page for invitations and settings. "
                         "The full menu asks for a new token twice and restarts Vaultwarden after saving. "
                         "No token is requested or changed in preview.",
                "panel": "The full menu checks /admin, then asks before disabling or enabling it. No change in preview.",
                "git": "The full menu offers to review the package plan before installing Git. No packages installed.",
                "restart": "The full menu asks before restarting the service. No restart performed.",
            }
            details("Preview only", explanation[choice])
        else:
            return choice


def dashboard(app, opts):
    require(sys.stdin.isatty() and sys.stdout.isatty(), "Use an interactive console or --check")
    preview = getattr(opts, "preview_menu", False)
    while True:
        if screen:
            screen.title = NAMES[app] + "  |  Checking updates"
            screen.notes.clear()
            screen.percent = 0
        candidate, count, state = scan(app)
        summary, actions = dashboard_options(app, candidate, count, state)
        if app == "docker" and state == "Healthy":
            summary += "\nDockhand      " + dh_options(actions)
        report = summary
        if screen:
            report += "\n\n" + "\n".join(screen.notes)
            screen.notes.clear()
        if preview:
            summary += "\nPreview only  |  Changes disabled"
        while True:
            choice = menu(app, summary, actions)
            if choice == "advanced":
                choice = advanced(app, report, preview, any(k == "dh-manage" for k, _ in actions))
                if choice == "exit":
                    continue
            if choice == "dh-manage":
                choice = dh_menu()
                if choice == "exit":
                    continue
            if choice == "exit":
                return
            if choice == "retry":
                break
            if preview:
                details("Preview only", "No changes made. Use the full menu to apply updates.")
                continue
            return perform(app, choice, opts, candidate)


def perform(app, choice, opts, candidate):
    started = time.monotonic()
    if screen:
        screen.percent = 0
    if choice in ("system", "all") and app == "vaultwarden" and not ALPINE:
        layout()
        healthy()
    if choice.startswith("dh-"):
        require(app == "docker", "Docker VM only")
        return dockhand(choice)
    if choice == "git":
        return ensure_source_git(False)
    if choice in ("token", "panel"):
        require(app == "vaultwarden", "Vaultwarden only")
        if not ALPINE:
            layout()
        healthy()
        return admin_token(toggle=True) if choice == "panel" else admin_token()
    if choice == "restart":
        if not confirm("Restart " + NAMES[app] + "?"):
            return
        if app == CWA:
            run("docker", "restart", CWA)
        else:
            unit(app, "restart")
        health(app)
        done("Restarted. Local health check passed.")
        return
    require(candidate is not None and choice in ("app", "all", "system"), "Invalid update action")
    if choice in ("app", "all"):
        step("Rechecking the application and source", 5)
        if not application(app, opts):
            if choice == "all":
                note("System upgrade skipped because the application step did not complete.")
            return
        done("Application update completed. Service health checked.")
    if choice in ("system", "all"):
        if screen:
            screen.percent = 0
        if not package_update(app, system=True):
            if choice == "all":
                note("Application updated. System upgrade cancelled.")
            return
    elapsed = int(time.monotonic() - started)
    state = service_status(app)
    note(f"Service   {state}    Elapsed {elapsed//60:02d}:{elapsed%60:02d}")
    if Path("/run/reboot-required").exists():
        note("The operating system recommends a reboot.")
    elif not ALPINE:
        note("No reboot requested by the operating system.")
    require(state == "Healthy", "Post-update health check failed")


PAUSED_TOKEN = b"# PXS_PAUSED_ADMIN_TOKEN="
TOKEN_HASH = re.compile(rb"\$argon2id\$v=19\$m=[0-9]+,t=[0-9]+,p=[0-9]+\$[A-Za-z0-9+/]+\$[A-Za-z0-9+/]+")


def admin_paths():
    if ALPINE:
        return Path("/etc/conf.d/vaultwarden"), Path("/var/lib/vaultwarden/config.json")
    return APP / ".env", APP / "data/config.json"


def admin_file(path, environment=False):
    require(path.resolve() == path, "Unsafe Vaultwarden settings path")
    if not environment and not path.exists():
        return None
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 4 << 20
            and (not environment or (info.st_uid == 0 and not info.st_mode & 0o022)),
            "Unsafe Vaultwarden settings file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        require(os.path.samestat(info, os.fstat(source.fileno())), "Settings file changed. Retry.")
        raw = source.read((4 << 20) + 1)
        require(len(raw) <= 4 << 20, "Vaultwarden settings file too large")
        return raw


def admin_settings(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "Duplicate keys in saved settings")
        return obj
    settings = json.loads(raw, object_pairs_hook=unique) if raw is not None else {}
    require(isinstance(settings, dict) and settings.get("disable_admin_token") in (None, False),
            "Unsupported admin authentication override. Review Vaultwarden configuration.")
    value = settings.get("admin_token")
    require(value is None or isinstance(value, str), "Unexpected saved admin token format")
    return settings


def replace_env(path, data):
    info = path.lstat()
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fchown(fd, info.st_uid, info.st_gid)
            os.fchmod(fd, stat.S_IMODE(info.st_mode))
            os.fsync(fd)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def hash_token(token):
    digest = run("argon2", secrets.token_hex(16), "-id", "-t", "2", "-m", "16", "-p", "1",
                 "-e", data=token).strip()
    require(TOKEN_HASH.fullmatch(digest), "Invalid token hash")
    return digest


def new_token():
    import getpass
    import warnings
    prompt = "Enter a new token twice. Leave blank to cancel."
    if not screen:
        print(prompt)

    def password(label):
        if screen:
            return screen.dialog("Vaultwarden", "--passwordbox", prompt + "\n\n" + label, "12", "60")
        return getpass.getpass(label)

    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        token = password("  New admin token (at least 24 characters) > ")
        if not token:
            return None
        require(len(token) >= 24 and token == token.strip(), "Use at least 24 characters without outer spaces")
        require(token == password("  Repeat admin token > "), "Tokens did not match")
    return hash_token(token.encode())


def panel_enabled():
    # A disabled Vaultwarden still serves a public explanatory page at /admin.
    page = run("curl", "-qksS", "--noproxy", "*", "--max-time", "5", "--max-filesize", "1048576",
               "https://127.0.0.1:8000/admin")
    if page.strip().startswith(b"The admin panel is disabled,"):
        return False
    require(b'name="token"' in page and b'type="password"' in page,
            "Cannot verify the local /admin login page. Check the domain path and authentication settings.")
    return True


def save_admin(paths, before, after, enabled):
    def snapshot():
        return admin_file(paths[0], True), admin_file(paths[1])

    require(snapshot() == before, "Settings changed. Retry.")
    step("Stopping Vaultwarden to save settings", 55)
    service("stop")
    written = []
    try:
        require(snapshot() == before, "Settings changed. Retry.")
        for index, path in enumerate(paths):
            if before[index] != after[index]:
                replace_env(path, after[index])
                written.append(index)
        step("Checking Vaultwarden and the admin panel", 85)
        service("start")
        healthy(45)
        require(panel_enabled() == enabled, "Unexpected admin panel state")
    except BaseException:
        if written:
            service("stop")
            current = snapshot()
            require(all(current[i] == after[i] for i in written),
                    "Concurrent settings change. Service stopped. Review both files before restarting.")
            for i in reversed(written):
                replace_env(paths[i], before[i])
        service("start")
        healthy(45)
        note("Original settings retained. Check /admin before continuing.")
        raise


def admin_token(toggle=False):
    paths = admin_paths()
    env, raw = admin_file(paths[0], True), admin_file(paths[1])
    settings = admin_settings(raw)
    prefix = b"export " if ALPINE else b""
    if ALPINE:
        folders = re.findall(rb"(?m)^\s*(?:export\s+)?DATA_FOLDER\s*=(.*)$", env)
        require(not folders or folders == [b"/var/lib/vaultwarden"], "Custom Vaultwarden data directory")
    lines = env.splitlines(keepends=True)
    entries = [line for line in lines if re.match(rb"^\s*(?:export\s+)?ADMIN_TOKEN\s*=", line)
               or line.startswith(PAUSED_TOKEN)]
    require(len(entries) <= 1 and not re.search(
        rb"(?m)^\s*(?:export\s+)?(?:DISABLE_ADMIN_TOKEN|ADMIN_TOKEN_FILE|CONFIG_FILE)\s*=", env),
        "Unsupported or duplicate Vaultwarden token settings")
    entry = entries[0].rstrip(b"\r\n") if entries else b""
    parked = entry.startswith(PAUSED_TOKEN)
    require(not entry or parked or entry.startswith(prefix + b"ADMIN_TOKEN="),
            "Unrecognized admin token entry")
    value = entry.partition(b"=")[2].strip()
    if value.startswith((b"'", b'"')):
        require(len(value) >= 2 and value.endswith(value[:1]), "Unsupported token quoting")
        value = value[1:-1]
    override = settings.pop("admin_token", None)
    active = override.encode().strip() if override is not None else (b"" if parked else value.strip())
    enabled = True
    if toggle:
        require(panel_enabled() == bool(active), "Running panel differs from saved settings. Review configuration.")
        enabled = not active
    if not enabled:
        require(not active.startswith(b"$argon2") or TOKEN_HASH.fullmatch(active),
                "Unsupported hash format. Set a new admin token before disabling.")
        digest = active if TOKEN_HASH.fullmatch(active) else hash_token(active)
        action = "Disable /admin and keep a protected token hash for reactivation?"
    elif toggle and parked and TOKEN_HASH.fullmatch(value):
        digest = value
        action = "Enable /admin with the previous token?"
    else:
        digest = new_token()
        if not digest:
            note("Cancelled.")
            return
        action = "Save the new token and enable /admin?"
    if override is not None:
        note("The saved admin token override will be removed. Other saved settings will be kept.")
    note("Vaultwarden will restart. Existing admin sessions can remain valid until they expire.")
    if not confirm(action):
        return
    line = (prefix + b"ADMIN_TOKEN='" + digest + b"'" if enabled else PAUSED_TOKEN + digest)
    if entries:
        lines[lines.index(entries[0])] = line + b"\n"
        changed = b"".join(lines)
    else:
        changed = env.rstrip(b"\n") + b"\n" + line + b"\n"
    updated = raw if override is None else (json.dumps(settings, indent=2, allow_nan=False) + "\n").encode()
    save_admin(paths, (env, raw), (changed, updated), enabled)
    done("Vaultwarden is healthy. Admin login enabled." if enabled else
         "Vaultwarden is healthy. Admin panel disabled.")


def install_menu(folder):
    upper, lower = folder / "Update", folder / "update"
    content = Path(__file__).read_bytes()
    sha = hashlib.sha256(content).hexdigest()
    # Content-addressed payload keeps an existing menu working until the final rename.
    payload = folder / (".pxs-" + sha + ".py")
    runner = (f"#!/bin/sh\nset -eu\nexport PATH=/usr/sbin:/usr/bin:/sbin:/bin\n"
              f"echo '{sha}  /usr/local/bin/{payload.name}' | sha256sum -c - >/dev/null\n"
              f'exec /usr/bin/python3 -I /usr/local/bin/{payload.name} --latest "$@"\n').encode()
    previous = {"2c68ec5a4b550aecbbdbd3b5a1ef003a84b854ea84c83cd8023e8604e3b3fbf4",
                "ccc62d832c02f0bbc39ade34e2e5516db541f2073c4f559615f1a96de64e27db",
                "b1f642eca04cc1921be7ba18bcdedafba73d75f4864f2fb1e520c83ff28b9d40",
                "214e364f1e3273b23cfc13c5da947a85adc2eb2c9be73868295bf02b559bf42f",
                "1de2636e129b8155450edccbc14a50b71049959e4abcd3645a90f24f4d62e672"}
    require(not upper.is_symlink() and (not upper.exists() or (upper.is_file() and
            (upper.read_bytes() == runner or hashlib.sha256(upper.read_bytes()).hexdigest() in previous))),
            "An unrelated local Update already exists. Leaving both commands unchanged.")
    linked = lower.is_symlink() and lower.readlink() == Path("Update")
    require(linked or not os.path.lexists(lower),
            "An unrelated local update already exists. Leaving both commands unchanged.")
    require(not payload.is_symlink() and (not payload.exists() or payload.read_bytes() == content),
            "Existing updater payload failed integrity check")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp) / "payload"
        staged.write_bytes(content)
        staged.chmod(0o600)
        staged.replace(payload)
        new = Path(tmp) / "menu"
        new.write_bytes(runner)
        new.chmod(0o700)
        if not linked:
            lower.symlink_to("Update")
        try:
            new.replace(upper)
        except BaseException:
            if not linked:
                lower.unlink()
            raise
    require(upper.read_bytes() == runner and lower.resolve() == upper and payload.read_bytes() == content,
            "Menu installation incomplete")
    done("Installed the signed-release launcher. Open a fresh shell and run update.")


NAMES = {
    "adguard": "AdGuard Home", "calibre-web-automated": "Calibre-Web-Automated",
    "docker": "Docker Engine", "haos": "Home Assistant OS", "jellyfin": "Jellyfin",
    "mqtt": "Mosquitto MQTT", "nginxproxymanager": "Nginx Proxy Manager",
    "vaultwarden": "Vaultwarden", "zigbee2mqtt": "Zigbee2MQTT",
}
APT = {
    "docker": ("docker-ce", "docker-ce-cli", "containerd.io", "docker-buildx-plugin", "docker-compose-plugin"),
    "mqtt": ("mosquitto", "mosquitto-clients"),
    "jellyfin": ("jellyfin", "jellyfin-server", "jellyfin-web", "jellyfin-ffmpeg8"),
}
APK = {"zigbee2mqtt": ("zigbee2mqtt", "zigbee2mqtt-openrc"),
       "vaultwarden": ("vaultwarden", "vaultwarden-openrc", "vaultwarden-web-vault")}
KEY_HASH = {
    "docker": "1500c1f56fa9e26b9b8f42452a553675796ade0807cdce11975eb98170b3a570",
    "jellyfin": "a0cde241ae297fa6f0265c0bf15ce9eb9ee97c008904a59ab367a67d59532839",
    "mqtt": "dc76d16438b81587e43578245fa657d621d5e1cdf17a8f449992ab8da9ced8cc",
}
SERVICES = {"mqtt": "mosquitto", "nginxproxymanager": "npm", "adguard": "AdGuardHome"}
ALPINE = Path("/etc/alpine-release").is_file()
CWA = "calibre-web-automated"
NPM = "nginxproxymanager"
Z2M = "zigbee2mqtt"
PROJECT = "Nattkryper/ProxmoxScripts"


def detect():
    require(not Path("/usr/bin/pveversion").exists() and not Path("/usr/sbin/qm").exists(),
            "Use the guest console. Never install a guest updater on Proxmox.")
    marker = Path("/usr/bin/update")
    if marker.exists():
        match = re.fullmatch(r"#!/bin/bash -p\nexec /bin/bash -p /opt/proxmoxscripts/([0-9a-f]{64})"
                             r"/pilot\.sh \1 update-([a-z0-9-]+)\n", marker.read_text())
        require(match and match[2] in NAMES and match[2] not in ("docker", "haos"),
                "Unrecognized guest entrypoint")
        app = match[2]
    else:
        require(Path("/etc/apt/sources.list.d/docker.sources").is_file()
                and Path("/etc/docker/daemon.json").is_file(), "No supported guest detected")
        app = "docker"
    osinfo = platform.freedesktop_os_release()
    if ALPINE:
        require(app in (*APK, "adguard") and osinfo["ID"] == "alpine", "Unsupported Alpine app")
    else:
        allowed = {"debian:trixie"}
        if app in ("docker", "jellyfin"):
            allowed.add("ubuntu:noble")
        if app == "docker":
            allowed.update(("debian:bookworm", "ubuntu:jammy", "ubuntu:resolute"))
        require(osinfo["ID"] + ":" + osinfo["VERSION_CODENAME"] in allowed, "Unsupported OS")
    return app


def unit(app, action):
    if ALPINE:
        run("rc-service", app if app != "adguard" else "adguardhome", action)
    else:
        run("systemctl", "is-active" if action == "status" else action, SERVICES.get(app, app))


def health(app):
    for retry in range(20):
        try:
            if app != CWA:
                unit(app, "status")
            if app == NPM:
                unit("openresty", "status")
            if app == "docker":
                run("docker", "info", limit=10)
            elif app in ("jellyfin", CWA, NPM):
                addr = {"jellyfin": "8096/health", CWA: "8083/", NPM: "81/"}[app]
                run("curl", "-qfsS", "--noproxy", "*", "--max-time", "3", "-o", "/dev/null",
                    "http://127.0.0.1:" + addr)
            elif app == "vaultwarden":
                healthy()
            else:
                time.sleep(2)
                unit(app, "status")
            return
        except RuntimeError:
            if retry == 19:
                raise
            time.sleep(2)


def confirm(label):
    require(sys.stdin.isatty(), "Interactive confirmation required")
    if screen:
        if screen.confirm(label):
            return True
        note("Cancelled.")
        return False
    print("  Use an isolated clone with a tested backup. Services may restart.")
    if input("  " + label + " [y/N] ").strip().lower() == "y":
        return True
    print("  Cancelled.")
    return False


def apt_source(app):
    osinfo = platform.freedesktop_os_release()
    family, suite = osinfo["ID"], osinfo["VERSION_CODENAME"]
    uri = {"docker": "https://download.docker.com/linux/" + family,
           "mqtt": "https://repo.mosquitto.org/debian",
           "jellyfin": "https://repo.jellyfin.org/" + family}[app]
    key = Path("/etc/apt/keyrings") / (app + (".gpg" if app == "mqtt" else ".asc"))
    source = Path("/etc/apt/sources.list.d") / (app + ".sources")
    extra = "main\n"
    if app == "docker":
        arch = run("dpkg", "--print-architecture").decode().strip()
        extra = f"stable\nArchitectures: {arch}\n"
    expected = f"Types: deb\nURIs: {uri}\nSuites: {suite}\nComponents: {extra}Signed-By: {key}\n"
    require(not key.is_symlink() and not source.is_symlink() and source.read_text() == expected
            and hashlib.sha256(key.read_bytes()).hexdigest() == KEY_HASH[app],
            "Repository or signing key changed. Review the vendor source before continuing.")
    done("Vendor repository and signing key match the installer")
    return uri


def package_update(app, check=False, system=False, dashboard=False):
    require(not dashboard or (check and not system), "Invalid package preview")
    versions = []
    if system and not confirm("Upgrade system packages, including packaged applications?"):
        return
    step("Refreshing signed package indexes", 15)
    if ALPINE:
        run("apk", "update", stream=not dashboard)
        names = () if system else APK[app]
        for name in names:
            run("apk", "info", "-e", name)
        command = ["apk", "upgrade", *names]
        step("Checking the package plan", 40)
        run(*command, "--simulate", stream=not dashboard)
        if dashboard:
            pending = run("apk", "list", "--upgradable").decode().splitlines()
            first = names[0]
            installed_rows = run("apk", "list", "--installed", first).decode().splitlines()
            local, = [line.split()[0][len(first)+1:] for line in installed_rows
                      if re.match(re.escape(first) + r"-[0-9]", line)]
            changes = [line for line in pending if any(re.match(re.escape(n) + r"-[0-9]", line) for n in names)]
            for line in changes:
                note(short(line, 150))
            target = next((line.split()[0][len(first)+1:] for line in changes
                           if re.match(re.escape(first) + r"-[0-9]", line)), "companion package")
            return local, target, bool(changes)
    else:
        uri = apt_source(app) if app in APT else None
        run("apt-get", "--error-on=any", "update", stream=not dashboard, limit=900)
        command = ["apt-get", "--no-remove", "upgrade"]
        if uri and not system:
            command = ["apt-get", "--no-remove", "install", "--only-upgrade"]
            for name in APT[app]:
                actual = run("dpkg-query", "-W", "-f=${Status}", name)
                require(actual.endswith(b" installed"), "Package missing: " + name)
                policy = run("apt-cache", "policy", name).decode()
                candidate = re.search(r"(?m)^\s*Candidate:\s+(\S+)", policy)
                require(candidate and re.fullmatch(r"[a-zA-Z0-9.+:~-]+", candidate[1]),
                        "Missing package candidate: " + name)
                target = candidate[1]
                current = run("dpkg-query", "-W", "-f=${Version}", name).decode()
                versions.append((current, target))
                note(f"  {name}   {current} → {target}")
                if current != target:
                    run("dpkg", "--compare-versions", target, "gt", current)
                    block = re.search(r"(?m)^ *(?:\*\*\* )?" + re.escape(target)
                                      + r" +\d+\n((?: +\d+ .+\n?)+)", policy)
                    require(block and all(line.split()[1].rstrip("/") == uri
                                          for line in block[1].splitlines()),
                            "Unexpected candidate origin for " + name)
                    command.append(name + "=" + target)
            if len(command) == 4:
                done("All application packages are current in the configured repository.")
                return (*versions[0], False) if dashboard else None
        step("Checking the package plan", 40)
        plan = run(*command, "--simulate", stream=not dashboard)
        if dashboard:
            return (*next(pair for pair in versions if pair[0] != pair[1]), True)
        if system and uri:
            # A refreshed system plan must never bypass the scoped vendor checks.
            if plan is None:
                plan = run(*command, "--simulate")
            require(not any(re.search(rb"(?m)^Inst " + re.escape(name.encode()) + rb"[: ]", plan)
                            for name in APT[app]), "Application packages changed. Check the menu again.")
    if check or ((screen or not system) and not confirm("Install these package updates without automatic rollback?")):
        return
    step("Installing the reviewed package updates", 58)
    if screen and not ALPINE:
        command.append("--yes")
    run(*command, stream=True, limit=3600)
    step("Checking the updated service", 90)
    if not system:
        if app in APT:
            for name, (before, expected) in zip(APT[app], versions, strict=True):
                actual = run("dpkg-query", "-W", "-f=${Version}", name).decode()
                require(actual == expected, "Unexpected package version after update")
                if before != actual:
                    done(f"{name}   {before} -> {actual}")
        elif app in APK:
            for name in APK[app]:
                done(short(run("apk", "list", "--installed", name).decode().strip(), 110))
        unit(app, "restart")
    health(app)
    done("Package operation completed. Local health check passed.")
    return True


def haos(vmid, mac, check):
    require(re.fullmatch("[1-9][0-9]{2,8}", vmid)
            and re.fullmatch(r"(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}", mac), "Invalid VM identity")

    def ha(*args):
        config = run("qm", "config", vmid).decode()
        require(re.search(r"^net0: .*?(?:virtio|macaddr)=" + re.escape(mac) + r"(?:,|$)",
                          config, re.I | re.M), "VM network identity changed")
        response = json.loads(run("qm", "guest", "exec", vmid, "--timeout", "600",
                                  "--", "/usr/bin/ha", *args, limit=620))
        require(response.get("exited") and response.get("exitcode") == 0,
                "Guest agent or HA CLI unavailable. Check Settings → System → Updates before retrying.")
        return response.get("out-data", "")

    while True:
        lines, actions = [], []
        for section in ("os", "core"):
            step(f"Checking Home Assistant {section} on VM {vmid}", 15 if section == "os" else 35)
            info = ha(section, "info")
            versions = dict(re.findall(r'(?m)^(version|version_latest): "?([0-9.]+)"?\s*$', info))
            require("version" in versions, "Cannot verify Home Assistant version via guest agent")
            local, target = versions["version"], versions.get("version_latest")
            label = "OS" if section == "os" else "Core"
            lines.append(f"{label:<6} {short(local)}  ->  {short(target or 'Unknown')}")
            if target and tuple(map(int, target.split("."))) > tuple(map(int, local.split("."))):
                actions.append((section, "Update " + label))
        summary = f"VM {vmid}   Guest agent responding\n" + "\n".join(lines)
        if check:
            note(summary)
            return
        part = menu("haos", summary, actions + [("backups", "Create backup"), ("retry", "Check again")])
        if part != "retry":
            break
    if part != "exit" and confirm(f"Run native Home Assistant {part} operation on VM {vmid}?"):
        step(f"Waiting for Home Assistant {part}", 60)
        ha(part, "new" if part == "backups" else "update")
        done("Native command returned successfully. Verify completion in Home Assistant after restart.")


ROOTS = {"adguard": Path("/opt/AdGuardHome"), Z2M: Path("/opt/zigbee2mqtt"),
         NPM: Path("/app"), CWA: Path("/srv/cwa")}
IMAGE = "docker.io/crocodilestick/calibre-web-automated@sha256:"
BASELINE = {"adguard": "1.0.2", NPM: "2.17.1", Z2M: "2.14.4",
            CWA: "5e00373854247750cc3e4479b492ae09293ff5e06ed10177f226634d97888679"}


def digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


RELEASE_API = f"https://api.github.com/repos/{PROJECT}/releases/latest"
UPDATE_STATE = Path("/var/lib/pxs-update")
UPDATE_FLOOR = ("v0.4.0", "157f7de2a70db7f555822963ef6e5856231096cfa8cf8f88c5c3127cbf8d5be8")


def stable(tag):
    require(isinstance(tag, str) and re.fullmatch(r"v(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", tag),
            "Invalid stable release version")
    return tuple(map(int, tag[1:].split(".")))


def release_file(url, dest, limit):
    run("curl", "-qfsS", "--proto", "=https", "--connect-timeout", "15", "--max-time", "90",
        "--retry", "2", "--max-filesize", str(limit), "-o", dest, url)
    require(0 < dest.stat().st_size <= limit, "Invalid release download size")
    return dest.read_bytes()


def verified_updater(work, record, progress):
    previous = UPDATE_FLOOR
    if os.path.lexists(record):
        info = record.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_size <= 128, "Unsafe update record")
        previous = record.read_text(encoding="ascii").split()
        require(len(previous) == 2 and digest(previous[1]) and stable(previous[0]) >= stable(UPDATE_FLOOR[0]),
                "Invalid update record")
    progress(10, "Looking up the latest stable release...")
    hint = json.loads(release_file(RELEASE_API, work / "latest", 1 << 20))
    tag = hint["tag_name"]
    require(stable(tag) >= stable(previous[0]), "Refusing updater rollback")
    require(hint["draft"] is False and hint["prerelease"] is False
            and hint["html_url"] == f"https://github.com/{PROJECT}/releases/tag/{tag}",
            "Unexpected release channel or project")
    base = f"https://raw.githubusercontent.com/{PROJECT}/refs/tags/{tag}"
    kit = f"{base}/release/{tag}"
    progress(30, f"Checking {tag} release signature...")
    raw = release_file(kit + "/manifest.json", work / "manifest.json", 1 << 20)
    pin = hashlib.sha256(raw).hexdigest()
    for known, value in (UPDATE_FLOOR, previous):
        require(tag != known or pin == value, "Refusing changed release manifest")
    sig = work / "manifest.json.sig"
    release_file(kit + "/manifest.json.sig", sig, 16384)
    signers = work / "allowed_signers"
    signers.write_text(OWNER + "\n", encoding="ascii")
    run("ssh-keygen", "-Y", "verify", "-f", signers, "-I", PROJECT,
        "-n", "proxmoxscripts-release", "-s", sig, data=raw)
    meta = json.loads(raw)
    require(meta["project"] == PROJECT and meta["version"] == tag
            and meta["authorization"] == "requires detached owner signature"
            and meta["channel"] == "install-tested", "Wrong signed release scope")
    expected = meta["sha256"]["updates/guest.py"]
    require(digest(expected), "Missing signed guest updater digest")
    progress(70, f"Verifying {tag} guest updater...")
    script = work / "guest.py"
    content = release_file(base + "/updates/guest.py", script, 2 << 20)
    require(hashlib.sha256(content).hexdigest() == expected, "Guest updater SHA-256 mismatch")
    if not record.exists() or tuple(previous) != (tag, pin):
        with tempfile.TemporaryDirectory(dir=record.parent) as stage:
            temp = Path(stage) / "highest"
            with temp.open("xb") as f:
                f.write(f"{tag} {pin}\n".encode("ascii"))
                f.flush()
                os.fsync(f.fileno())
            temp.replace(record)
    progress(100, f"Verified signed updater {tag}")
    return script, tag


def start_updater(script, tag, args):
    # Only the verified module enters the guest maintenance path.
    entry = runpy.run_path(str(script), init_globals={"PXS_RELEASE": tag})["main"]
    if tag == UPDATE_FLOOR[0]:
        # v0.4.0 predates PXS_RELEASE. Replay the authenticated selection for
        # its catalog lookup so a new Latest cannot switch versions mid-run.
        env = entry.__globals__
        original = env["download"]
        def pinned(url, dest, size, *rest, **kw):
            if url == RELEASE_API:
                dest.write_text(json.dumps(dict(tag_name=tag, draft=False, prerelease=False,
                                html_url=f"https://github.com/{PROJECT}/releases/tag/{tag}")))
                return
            return original(url, dest, size, *rest, **kw)
        env["download"] = pinned
    saved = sys.argv
    try:
        sys.argv = [str(script), *args]
        return entry()
    finally:
        sys.argv = saved


def latest(args):
    import fcntl
    require(os.geteuid() == 0, "Run as root")
    os.environ["PATH"] = ENV["PATH"]
    parser = argparse.ArgumentParser(prog="update", allow_abbrev=False)
    parser.add_argument("--verify", action="store_true", help="verify the signed updater and exit")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--text", action="store_true")
    parser.add_argument("--approved", type=Path)
    parser.add_argument("--haos", nargs=2, help=argparse.SUPPRESS)
    options = parser.parse_args(args)
    if options.haos:
        require(Path("/usr/bin/pveversion").is_file(), "HAOS maintenance requires a Proxmox node")
    else:
        detect()
    require(not options.verify or args == ["--verify"] or
            (options.haos and len(args) == 4), "Run --verify by itself")
    for tool in ("curl", "ssh-keygen"):
        require(shutil.which(tool), "Missing dependency: " + tool)
    UPDATE_STATE.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(UPDATE_STATE, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        require(st.st_uid == 0 and not st.st_mode & 0o077, "Expected private root-owned update state")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.TemporaryDirectory(dir=UPDATE_STATE) as folder:
            ui = Screen() if not (options.verify or options.check or options.text) and use_screen(argparse.Namespace(
                install=False, provision=False, text=False, check=False)) else None
            if ui:
                ui.title = "Updater verification"
            try:
                script, tag = verified_updater(Path(folder), UPDATE_STATE / "highest",
                    ui.progress if ui else lambda percent, message: print(message, flush=True))
                os.fsync(fd)
            finally:
                if ui:
                    ui.finish()
            if not options.verify:
                return start_updater(script, tag, args)
    finally:
        os.close(fd)


def catalog(work, app, current, path):
    # A fresh-install signature is never authority for a migration.
    if path:
        raw = path.read_bytes()
        sig = Path(str(path) + ".sig")
        tag = None
    else:
        tag = globals().get("PXS_RELEASE")
        if tag is None:
            download(RELEASE_API, work / "release", 2**20)
            hint = json.loads((work / "release").read_bytes())
            tag = hint["tag_name"]
            require(hint["draft"] is False and hint["prerelease"] is False
                    and hint["html_url"] == f"https://github.com/{PROJECT}/releases/tag/{tag}",
                    "Invalid updater release hint")
        stable(tag)
        baseline = tag == "v0.2.0"
        name = "manifest.json" if baseline else "updates.json"
        base = f"https://raw.githubusercontent.com/{PROJECT}/refs/tags/{tag}/release/{tag}/{name}"
        sig = work / "signature"
        download(base, work / "metadata", 2**20)
        download(base + ".sig", sig, 16384)
        raw = (work / "metadata").read_bytes()
    signers = work / "allowed_signers"
    signers.write_text(OWNER + "\n")
    install_only = tag == "v0.2.0"
    namespace = "proxmoxscripts-release" if install_only else "proxmoxscripts-updates-v1"
    run("ssh-keygen", "-Y", "verify", "-f", signers, "-I", PROJECT,
        "-n", namespace, "-s", sig, data=raw)
    if install_only:
        require(hashlib.sha256(raw).hexdigest() ==
                "4856aef992ad29341f54fe36ab3faac47669a699f5e2929ff2995f976cba983e",
                "Unexpected installation manifest")
        (work / "install-only").touch()
        done("Verified the v0.2.0 installation record. No migration was authorized.")
        note(f"Installation baseline: {BASELINE[app]}. Upstream freshness unknown.")
        return None
    doc = json.loads(raw)
    require(isinstance(doc, dict) and isinstance(doc.get("transitions"), list)
            and set(doc) == {"project", "release", "transitions"} and doc["project"] == PROJECT
            and re.fullmatch(r"v[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", doc["release"])
            and (tag is None or doc["release"] == tag), "Wrong update scope")
    require(tuple(map(int, doc["release"][1:].split("."))) >= (0, 3, 0), "Old catalog version")
    arch = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    matches = [x for x in doc["transitions"] if x["app"] == app and x["arch"] == arch
               and x["from"] == current and x["os"] == ("alpine" if ALPINE else "debian")]
    if not matches:
        done("Signed catalog verified. No approved transition from this installation.")
        return None
    row, = matches
    require(set(row) == {"app", "arch", "os", "from", "to", "sha256"} and digest(row["sha256"]),
            "Invalid upgrade record")
    if app == CWA:
        require(digest(current) and current != row["sha256"] and row["to"] == row["sha256"],
                "Invalid image transition")
    else:
        require(version(row["to"]) > version(current), "Refusing downgrade or reinstall")
    if app == CWA:
        # Store the signed source digest with the application. Never reactivate a previous image.
        history = ROOTS[app] / ".pxs-history"
        require(not history.is_symlink() and (not history.exists()
                or target_unused(history, row["sha256"])), "Refusing an earlier CWA image")
    done(f"Owner-approved transition to {row['to']}")
    return row


def target_unused(history, target):
    previous = history.read_text().splitlines()
    return all(digest(item) for item in previous) and target not in previous


def current_version(app, root):
    if app == CWA:
        info = json.loads(run("docker", "inspect", CWA))[0]
        host = info["HostConfig"]
        require(host["RestartPolicy"]["Name"] == "unless-stopped"
                and host["NetworkMode"] in ("bridge", "default")
                and host["PortBindings"] == {"8083/tcp": [{"HostIp": "", "HostPort": "8083"}]}
                and {"PUID=1000", "PGID=1000", "TZ=Etc/UTC"} <= set(info["Config"]["Env"]),
                "Customized container. Review its settings before migrating.")
        ref = info["Config"]["Image"]
        require(info["State"]["Running"] and ref.startswith(IMAGE) and digest(ref[len(IMAGE):])
                and info["Image"] == run("docker", "image", "inspect", "--format", "{{.Id}}", ref).decode().strip()
                and not info["HostConfig"]["Privileged"]
                and sorted((m["Source"], m["Destination"], m["RW"]) for m in info["Mounts"]) ==
                sorted((str(root / name), path, True) for name, path in
                       (("config", "/config"), ("ingest", "/cwa-book-ingest"), ("library", "/calibre-library"))),
                "Expected original running CWA container and mounts")
        return ref[len(IMAGE):]
    if app == "adguard":
        result = run(root / "AdGuardHome", "--version", cwd=root)
        match = re.search(rb"\bv([0-9]+\.[0-9]+\.[0-9]+)(?:\s|$)", result)
        require(match, "Unrecognized AdGuard Home version")
        value = match[1].decode()
    else:
        value = json.loads((root / "package.json").read_bytes())["version"]
    version(value)
    return value


def node_build(work, app, src, tag):
    # Preserve the reviewed toolchain and frozen dependency policies of the two installers.
    account = "pxsbuild" + secrets.token_hex(5)
    home = work / "home"
    home.mkdir()
    work.chmod(0o711)
    run("useradd", "--system", "-M", "-U", "-s", "/usr/sbin/nologin", account)
    def node(cwd, *args):
        run("systemd-run", "--quiet", "--wait", "--pipe", "--collect", "--service-type=exec",
            "-p", "User=" + account, "-p", "NoNewPrivileges=yes", "-p", "ProtectSystem=strict",
            "-p", "ProtectHome=yes", "-p", "PrivateTmp=yes", "-p", "RuntimeMaxSec=3600",
            "-p", f"ReadWritePaths={src} {home}", "-p", f"InaccessiblePaths={ROOTS[app]} -/data -/etc/letsencrypt",
            "--working-directory=" + str(cwd), "/usr/bin/env", "-i", f"HOME={home}",
            "PATH=/opt/node/bin:/opt/pnpm/bin:/usr/bin:/bin", "CI=true", "NO_UPDATE_NOTIFIER=1",
            "YARN_DISABLE_SELF_UPDATE_CHECK=true", "NODE_OPTIONS=--max_old_space_size=2048",
            "npm_config_nodedir=/opt/node", "npm_config_package_import_method=copy", "node", *args, limit=3700, stream=True)
    try:
        if app == NPM:
            for part in ("backend", "frontend"):
                package = src / part / "package.json"
                meta = json.loads(package.read_bytes())
                meta["version"] = tag
                package.write_text(json.dumps(meta))
        run("chown", "-R", account, home, src)
        if app == Z2M:
            pnpm = "/opt/pnpm/bin/pnpm.mjs"
            node(src, pnpm, "install", "--frozen-lockfile")
            node(src, pnpm, "run", "build")
            require((src / "dist/.hash").is_file() and (src / "dist/controller.js").is_file(), "Incomplete build")
        else:
            front, back = src / "frontend", src / "backend"
            yarn = "/opt/yarn/bin/yarn.js"
            for part in (front, back):
                node(part, yarn, "install", "--frozen-lockfile", "--ignore-scripts", "--non-interactive")
            node(front, yarn, "locale-compile")
            node(front, yarn, "build")
            for module in ("better-sqlite3", "sqlite3"):
                node(back / "node_modules" / module,
                     "/opt/node/lib/node_modules/npm/node_modules/node-gyp/bin/node-gyp.js",
                     "rebuild", "--nodedir=/opt/node")
            node(back, "-e", 'require("better-sqlite3")(":memory:").close(); require("sqlite3"); require("bcrypt")')
    finally:
        work.chmod(0o700)
        run("userdel", account)
    run("chown", "-Rh", "root:root", src)
    run("chmod", "-R", "a+rX", src)
    # Do not follow build-produced links while preparing the root-owned deployment.
    for file in src.rglob("*"):
        if file.is_symlink():
            require(file.resolve().is_relative_to(src) and not os.path.isabs(os.readlink(file)),
                    "Build link outside staged tree")
        else:
            require(file.is_dir() or (file.is_file() and file.stat().st_nlink == 1), "Unsafe build file")
    if app == Z2M:
        require(json.loads((src / "package.json").read_bytes())["version"] == tag, "Wrong Zigbee2MQTT version")
        require(not (src / "data").is_symlink(), "Unexpected data link")
        if (src / "data").exists():
            shutil.rmtree(src / "data")
        return src
    require(not any(p.is_symlink() for p in src.rglob("*") if "node_modules" not in p.parts),
            "Unexpected proxy build link")
    shutil.copytree(front / "dist", back / "frontend", symlinks=True)
    shutil.copytree(front / "public/images", back / "frontend/images", dirs_exist_ok=True, symlinks=True)
    (back / "config/default.json").unlink(missing_ok=True)
    shutil.copy2(ROOTS[app] / "config/production.json", back / "config/production.json")
    for file, before, after in (
        ("index.js", "app.listen(3000, ()", 'app.listen(3000, "127.0.0.1", ()'),
        ("internal/user.js", 'import gravatar from "gravatar";',
         'const gravatar = { url: () => "/images/default-avatar.jpg" };')):
        path = back / file
        text = path.read_text()
        require(text.count(before) == 1, "Privacy patch requires review")
        path.write_text(text.replace(before, after))
    return back


def deploy(app, root, candidate, target, image_version=None):
    save = Path(tempfile.mkdtemp(prefix=".pxs-save-", dir=root.parent))
    old = save / "original"
    held = CWA + "-" + save.name.lstrip(".")
    note(f"Retain private recovery directory: {save}")
    try:
        step("Stopping the service and saving a backup", 75)
        if app == CWA:
            run("docker", "stop", CWA)
        else:
            unit(app, "stop")
        if app == NPM:
            run("cp", "-a", "--reflink=auto", "/data", save / "data", limit=1800)
        if app in ("adguard", CWA):
            run("cp", "-a", "--reflink=auto", root, save / "next", limit=1800)
            if app == "adguard":
                (save / "next/AdGuardHome.sig").unlink(missing_ok=True)
                shutil.copyfile(candidate / "AdGuardHome.sig", save / "next/AdGuardHome.sig")
                (save / "next/AdGuardHome").unlink()
                shutil.copyfile(candidate / "AdGuardHome", save / "next/AdGuardHome")
                (save / "next/AdGuardHome").chmod(0o755)
            else:
                if image_version:
                    record = save / "next/.pxs-release"
                    record.unlink(missing_ok=True)
                    with record.open("x") as out:
                        out.write(f"{image_version} {target}\n")
                history = save / "next/.pxs-history"
                require(not history.is_symlink(), "Invalid CWA history")
                with history.open("a") as record:
                    record.write(candidate + "\n")
                run("docker", "rename", CWA, held)
                (save / "held").write_text(held)
            candidate = save / "next"
        if app == Z2M:
            run("cp", "-a", "--reflink=auto", root / "data", candidate / "data", limit=1800)
        step("Activating the staged files", 85)
        root.rename(old)
        candidate.rename(root)
        if app == CWA:
            run("docker", "run", "-d", "--name", CWA, "--restart", "unless-stopped", "--pull=never",
                "-e", "PUID=1000", "-e", "PGID=1000", "-e", "TZ=Etc/UTC",
                "-v", "/srv/cwa/config:/config", "-v", "/srv/cwa/ingest:/cwa-book-ingest",
                "-v", "/srv/cwa/library:/calibre-library", "-p", "8083:8083", IMAGE + target)
        else:
            unit(app, "start")
        step("Checking service health and the installed version", 95)
        health(app)
        require(current_version(app, root) == target, "Unexpected version after restart")
    except BaseException:
        if old.exists():
            if app == CWA:
                if run("docker", "ps", "-aq", "--filter", "name=^/calibre-web-automated$").strip():
                    run("docker", "rename", CWA, held + "-failed")
                    run("docker", "update", "--restart=no", held + "-failed")
                    run("docker", "stop", held + "-failed")
            else:
                unit(app, "stop")
            if root.exists():
                root.rename(save / "failed")
            old.rename(root)
            if app == NPM:
                Path("/data").rename(save / "failed-data")
                (save / "data").rename("/data")
        if app == CWA:
            if (save / "held").exists():
                run("docker", "rename", held, CWA)
            run("docker", "start", CWA)
        else:
            unit(app, "start")
        health(app)
        done("Original installation restarted. Inspect the recovery directory.")
        raise
    done("Verified the new version and local service. Keep the backup private.")


AG_KEY = "28645AC9776EC4C00BCE2AFC0FE641E7235E2EC6"
PUBLISHERS = {
    "dockhand": ("Finsys/dockhand", "v"),
    "adguard": ("AdguardTeam/AdGuardHome", "v"),
    NPM: ("NginxProxyManager/nginx-proxy-manager", "v"),
    Z2M: ("Koenkk/zigbee2mqtt", ""),
    CWA: ("crocodilestick/Calibre-Web-Automated", "v"),
}


def release_links(app, target):
    # Display only locally constructed links. Never render a remote URL in the dialog.
    version(target)
    repo, prefix = PUBLISHERS[app]
    tag = prefix + target
    links = f"GitHub release\nhttps://github.com/{repo}/releases/tag/{tag}"
    if app == "dockhand":
        links += f"\nDocker Hub image\nhttps://hub.docker.com/r/fnsys/dockhand/tags?name={tag}"
    if app == CWA:
        links += f"\nDocker Hub image\nhttps://hub.docker.com/r/crocodilestick/calibre-web-automated/tags?name={tag}"
    return links


def unsigned_consent(app, target, pin, preview=False):
    require(sys.stdin.isatty(), "Interactive confirmation required")
    source = release_links(app, target)
    title = ("Preview | " if preview else "") + "Warning - no verified publisher signature"
    name = "Dockhand" if app == "dockhand" else NAMES[app]
    prompt = (f"{name} {target}\n{source}\n"
              f"{'Image SHA-256' if app in (CWA, 'dockhand') else 'Commit'}\n{pin}\n\n"
              "A compromised source could supply malicious code with access to your data. "
              "The identifier pins this download but cannot prove who published it.\n\n"
              + ("Demo only. Neither button installs anything." if preview else
                 "Do you trust this source for this update?"))
    if screen:
        accepted = screen.dialog(title, "--defaultno", "--yes-button", "Continue",
                                 "--no-button", "Cancel", "--scrolltext", "--yesno",
                                 prompt, *screen.link_size(22)) is not None
    else:
        print(title, prompt, sep="\n")
        accepted = input("Continue? [y/N] ").strip().lower() == "y"
    if not accepted:
        note("Cancelled.")
    return accepted


def official_source(work, app, target, commit):
    require(app in (NPM, Z2M) and re.fullmatch("[0-9a-f]{40}", commit), "Invalid source pin")
    repo, prefix = PUBLISHERS[app]
    git = work / "repo"
    run("git", "init", "--bare", "--template=", git)
    run("git", "-c", "fetch.fsckObjects=true", "-c", "http.followRedirects=false",
        "fetch", "--no-tags", "--depth=1", f"https://github.com/{repo}.git",
        "refs/tags/" + prefix + target, cwd=git)
    require(run("git", "rev-parse", "FETCH_HEAD", cwd=git).strip() == commit.encode()
            and run("git", "cat-file", "-t", commit, cwd=git).strip() == b"commit",
            "Release tag changed or unsupported. Check again.")
    archive = work / "source.tar"
    run("git", "archive", "--prefix=source/", "-o", archive, commit, cwd=git)
    src = work / "source"
    unpack(archive, src, "source")
    if app == Z2M:
        require((src / "pnpm-lock.yaml").is_file()
                and json.loads((src / "package.json").read_bytes())["version"] == target,
                "Missing lockfile or wrong Zigbee2MQTT version")
    else:
        require(all((src / part / "yarn.lock").is_file() for part in ("frontend", "backend")),
                "Missing proxy lockfile")


def image_label(current):
    if current == BASELINE[CWA]:
        return "4.0.8"
    record = ROOTS[CWA] / ".pxs-release"
    if record.is_file() and not record.is_symlink():
        fields = record.read_text().split()
        if len(fields) == 2 and fields[1] == current:
            version(fields[0])
            return fields[0]
    return "sha256 " + current[:12]


def image_candidate(current, target, pin):
    root = ROOTS[CWA]
    history = root / ".pxs-history"
    record = root / ".pxs-release"
    require(digest(current) and digest(pin) and current != pin and not history.is_symlink()
            and (not history.exists() or target_unused(history, pin)), "Invalid or previous image")
    if current == BASELINE[CWA]:
        installed = "4.0.8"
    else:
        require(record.is_file() and not record.is_symlink(), "Unknown installed image version")
        installed, previous = record.read_text().split()
        require(previous == current, "Installed image differs from version record")
    require(version(target) > version(installed), "Refusing older or retagged image")
    return {"to": pin, "unsigned": target}


def publisher(work, app, current, reinstall=False):
    # Release metadata is a discovery hint, never permission to run code.
    repo, prefix = PUBLISHERS[app]
    step("Checking for the latest release", 30)
    path = work / "publisher.json"
    download(f"https://api.github.com/repos/{repo}/releases/latest", path, 2**20)
    info = json.loads(path.read_bytes())
    tag = info["tag_name"]
    require(isinstance(tag, str) and tag.startswith(prefix) and info["draft"] is False
            and info["prerelease"] is False and info["html_url"] == f"https://github.com/{repo}/releases/tag/{tag}",
            "Unexpected publisher or release channel")
    target = tag[len(prefix):]
    parsed = version(target)
    require(target == ".".join(map(str, parsed)), "Noncanonical release")
    note(f"Publisher lists stable version {target}.")
    note(release_links(app, target))
    if app == "dockhand":
        path = work / "image.json"
        download(f"https://hub.docker.com/v2/repositories/fnsys/dockhand/tags/{tag}", path, 2**20)
        image = json.loads(path.read_bytes())
        require(image["name"] == tag and re.fullmatch(r"sha256:[0-9a-f]{64}", image["digest"]),
                "Unexpected Dockhand image metadata")
        pin = image["digest"][7:]
        require(parsed >= (1, 0, 61), "Dockhand release predates the reviewed setup flow")
        if current:
            installed = version(current["version"])
            if parsed == installed:
                require(pin == current["history"][-1], "Refusing changed Dockhand tag")
                return (target, pin) if reinstall else None
            require(parsed > installed and pin not in current["history"], "Refusing Dockhand rollback")
        return target, pin
    if app == CWA:
        path = work / "image.json"
        download(f"https://hub.docker.com/v2/repositories/crocodilestick/calibre-web-automated/tags/{tag}",
                 path, 2**20)
        image = json.loads(path.read_bytes())
        require(image["name"] == tag and re.fullmatch(r"sha256:[0-9a-f]{64}", image["digest"]),
                "Unexpected Docker Hub tag or digest")
        if image["digest"] == "sha256:" + current:
            done("Installed digest matches the stable Docker Hub tag.")
        else:
            return image_candidate(current, target, image["digest"][7:])
        return
    if parsed <= version(current):
        done("No newer stable version advertised.")
        return
    if app != "adguard":
        require(app in (NPM, Z2M), "Unsupported source")
        download(f"https://api.github.com/repos/{repo}/git/ref/tags/{tag}", path, 2**20)
        ref = json.loads(path.read_bytes())
        obj = ref["object"]
        require(ref["ref"] == "refs/tags/" + tag and obj["type"] == "commit"
                and re.fullmatch("[0-9a-f]{40}", obj["sha"]), "Unsupported or invalid release tag")
        return {"to": target, "unsigned": target, "commit": obj["sha"]}
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    require(arch, "Unsupported CPU")
    name = f"AdGuardHome_linux_{arch}.tar.gz"
    matches = [asset for asset in info["assets"] if asset["name"] == name]
    require(len(matches) == 1, "Missing or ambiguous Linux archive")
    asset = matches[0]
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
    require(asset["browser_download_url"] == url and asset["state"] == "uploaded"
            and re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest") or ""), "Invalid Linux asset")
    return {"to": target, "arch": arch, "sha256": asset["digest"][7:]}


def adguard_binary(work, archive, target):
    # Never extract unsigned files or use archive-supplied modes and paths.
    folder = work / "adguard-verified"
    folder.mkdir(mode=0o700)
    expected = {"AdGuardHome": 192 << 20, "AdGuardHome.sig": 16384}
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            if name not in ("AdGuardHome/AdGuardHome", "AdGuardHome/AdGuardHome.sig"):
                continue
            file = name.split("/")[1]
            require(file in expected and member.isfile() and not member.issparse()
                    and 0 < member.size <= expected.pop(file), "Unsafe or duplicate AdGuard file")
            with (folder / file).open("xb") as out:
                shutil.copyfileobj(tar.extractfile(member), out)
    require(not expected, "Missing AdGuard executable or signature")
    binary = folder / "AdGuardHome"
    verify(work, AG_KEY, folder / "AdGuardHome.sig", binary)
    binary.chmod(0o700)
    require(current_version("adguard", folder) == target, "Signed binary version differs from release")
    done(f"AdGuard signature and binary version {target} verified.")
    return folder


def ensure_source_git(check):
    if shutil.which("git", path=ENV["PATH"]):
        return True
    note("Git is missing. Official source updates need Git.")
    if check:
        note("Choose Update to install Git from configured Debian repositories.")
        return False
    if not confirm("Check the Debian package plan for Git and its dependencies?"):
        return False
    step("Refreshing signed package indexes for Git", 36)
    run("apt-get", "--error-on=any", "update", stream=True, limit=900)
    command = ("apt-get", "--no-remove", "--no-install-recommends", "install", "git")
    run(*command, "--simulate", stream=True)
    if not confirm("Install Git and its dependencies from configured Debian repositories?"):
        return False
    step("Installing Git", 40)
    run(*command, "-y", stream=True, limit=1800)
    require(shutil.which("git", path=ENV["PATH"]), "Git is still missing after installation")
    run("git", "--version")
    done("Git is ready for source updates.")
    return True


def migration(app, opts):
    root = ROOTS[app]
    require(root.resolve() == root and root.is_dir() and not root.is_mount(), "Expected stock guest layout")
    health(app)
    if app == "adguard":
        require(shutil.which("gpgv", path=ENV["PATH"]), "Install gpgv from the OS repository to verify AdGuard.")
        with tempfile.TemporaryDirectory() as tmp:
            verify(Path(tmp), AG_KEY, root / "AdGuardHome.sig", root / "AdGuardHome")
        done("Installed AdGuard signature verified.")
    current = current_version(app, root)
    done(f"Installed    {NAMES[app]}  ·  {current}")
    step("Verifying the signed migration catalog", 25)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".pxs-stage-") as tmp:
        work = Path(tmp)
        row = catalog(work, app, current, opts.approved)
        if not row and not opts.approved and not (work / "install-only").exists():
            row = publisher(work, app, current)
            if app in (NPM, Z2M) and not ALPINE and (opts.check or not row):
                ensure_source_git(opts.check)
        if not row:
            if opts.check:
                label = current
                if app == CWA:
                    label = image_label(current)
                return label, label, False
            return
        target = row["to"]
        if app == "adguard":
            step("Verifying the AdGuard release signature", 40)
            url = f"https://github.com/AdguardTeam/AdGuardHome/releases/download/v{target}/AdGuardHome_linux_{row['arch']}.tar.gz"
            download(url, work / "vendor.tar.gz", 256 << 20, row["sha256"])
            verified = adguard_binary(work, work / "vendor.tar.gz", target)
        unsigned = row.get("unsigned")
        if unsigned:
            pin = target if app == CWA else row["commit"]
            note(f"WARNING: No verified publisher signature for {unsigned}. Pin: {pin}")
            if not opts.check and not unsigned_consent(app, unsigned, pin):
                return
        if opts.check:
            return (image_label(current) if app == CWA else current), unsigned or target, True
        if not confirm("Stage this update and restart?"):
            return
        paths = [root] + ([Path("/data")] if app == NPM else [])
        mounts = [l.split()[4] for l in Path("/proc/self/mountinfo").read_text().splitlines()]
        for p in paths:
            require(p.resolve() == p and p.stat().st_dev == work.stat().st_dev
                    and not any(m == str(p) or m.startswith(str(p) + "/") for m in mounts),
                    "Custom mount requires manual migration")
        if app == Z2M:
            require((root / "data").resolve() == root / "data", "Custom data link")
        if app == NPM:
            config = json.loads((root / "config/production.json").read_bytes())
            require(config["database"]["knex"]["connection"]["filename"] == "/data/database.sqlite"
                    and Path("/data/database.sqlite").is_file() and not Path("/data/database.sqlite").is_symlink(),
                    "Expected local SQLite")
        if unsigned and app in (NPM, Z2M) and not ensure_source_git(False):
            return
        step("Preparing the application", 45)
        candidate = work / "source"
        if app == "adguard":
            candidate = verified
        elif app == CWA:
            run("docker", "pull", IMAGE + target, stream=True, limit=1800)
        elif unsigned:
            official_source(work, app, target, pin)
        else:
            url = {
                Z2M: f"https://codeload.github.com/Koenkk/zigbee2mqtt/tar.gz/refs/tags/{target}",
                NPM: f"https://codeload.github.com/NginxProxyManager/nginx-proxy-manager/tar.gz/refs/tags/v{target}",
            }[app]
            download(url, work / "source.tar.gz", 256 << 20, row["sha256"])
            unpack(work / "source.tar.gz", candidate)
        if app in (NPM, Z2M):
            step("Building with the locked dependencies", 55)
            candidate = node_build(work, app, candidate, target)
        require(current_version(app, root) == current, "Installation changed during staging")
        size = sum(int(run("du", "-sb", p).split()[0]) for p in paths)
        require(shutil.disk_usage(root).free > size + (128 << 20), "Insufficient backup space")
        if app == CWA and unsigned:
            deploy(app, root, current, target, unsigned)
        else:
            deploy(app, root, current if app == CWA else candidate, target)
        done(f"Updated {NAMES[app]} from {short(current)} to {short(unsigned or target)}")
        return True


def dispatch(opts):
    if opts.haos:
        require(not opts.approved and not opts.install and not getattr(opts, "provision", False), "Host mode is for Home Assistant only")
        return haos(*opts.haos, opts.check)
    app = detect()
    if opts.install or getattr(opts, "provision", False):
        require(not opts.approved and not opts.check, "Run setup by itself")
        if app in APT:
            apt_source(app)
        if app == "vaultwarden" and not ALPINE:
            layout()
        if opts.install:
            # Migrating an existing guest requires a complete preview before changing its menu.
            latest(["--check"])
        folder = Path("/usr/local/bin")
        folder.mkdir(mode=0o755, parents=True, exist_ok=True)
        require(folder.resolve() == folder and not folder.stat().st_mode & 0o022 and folder.stat().st_uid == 0,
                "Unsafe /usr/local/bin permissions")
        install_menu(folder)
        return
    if screen:
        screen.title = NAMES[app] + "  |  Update"
    if opts.approved:
        require(not ALPINE or app == "adguard", "APK does not accept manifests")
        require(app not in APT, "APT does not accept manifests")
    elif not opts.check:
        return dashboard(app, opts)
    return application(app, opts)


def main():
    if sys.argv[1:2] == ["--latest"]:
        return latest(sys.argv[2:])
    args = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    args.add_argument("--preview-menu", action="store_true", help="inspect the guest menu without applying changes")
    args.add_argument("--preview-warning", action="store_true", help="show a harmless example warning and exit")
    args.add_argument("--check", action="store_true", help="check without installing an update")
    args.add_argument("--approved", type=Path, help="local owner-signed migration manifest")
    setup = args.add_mutually_exclusive_group()
    setup.add_argument("--install", action="store_true", help="check an existing guest and install the menu")
    setup.add_argument("--provision", action="store_true", help=argparse.SUPPRESS)
    args.add_argument("--haos", nargs=2, metavar=("VMID", "MAC"), help="dedicated Proxmox HAOS guest")
    args.add_argument("--text", action="store_true", help="use text menus and native command output")
    opts = args.parse_args()
    global screen
    if opts.preview_menu:
        require(sys.argv[1:] == ["--preview-menu"], "Run the menu preview by itself")
    if opts.preview_warning:
        require(sys.argv[1:] == ["--preview-warning"], "Run preview by itself")
        if use_screen(opts):
            screen = Screen()
        try:
            unsigned_consent(NPM, BASELINE[NPM], "0" * 40, preview=True)
        finally:
            if screen:
                screen.finish()
                screen = None
        return
    import fcntl
    require(os.geteuid() == 0, "Run as root")
    os.umask(0o022)
    if opts.approved:
        opts.approved = opts.approved.resolve()
    os.chdir("/")
    if opts.install:
        return dispatch(opts)
    lock = open("/run/pxs-vaultwarden.lock", "a")  # Also exclude the previous standalone lab.
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if not use_screen(opts):
        return dispatch(opts)
    screen = Screen()
    try:
        dispatch(opts)
        if screen.notes and screen.notes[-1] != "Cancelled.":
            screen.progress(100, "Finished. Review the results.")
        screen.result()
    except (Exception, KeyboardInterrupt) as error:
        message = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        screen.result(message)
        raise
    finally:
        screen.finish()
        screen = None


def execute(opts, staging):
    for cmd in ("curl", "runuser", "systemctl", *(("ssh-keygen",) if opts.approved else ("git", "gpgv"))):
        require(shutil.which(cmd, path=ENV["PATH"]), "Missing dependency: " + cmd)
    require(shutil.disk_usage(staging).free > 1 << 30, "Need 1 GiB free for staging")
    step("Checking Vaultwarden configuration", 10)
    layout()
    healthy()
    local = installed()
    done(f"Installed    Vaultwarden {local[0]}  ·  Web Vault {local[1]}")
    with tempfile.TemporaryDirectory(dir=staging, prefix=".pxs-vw-stage-") as folder:
        work = Path(folder)
        target = stage(work, local, opts.approved)
        if target == local:
            done("Already at the verified versions. No changes.")
            return (local[0], target[0], False) if opts.check else None
        if opts.check:
            done("Upgrade available. Check only. No changes.")
            return (" / ".join(local), " / ".join(target), True)
        require(sys.stdin.isatty(), "Interactive confirmation required")
        warning = "Lab update with downtime. Use an isolated clone with a tested backup and no clients."
        if screen:
            reply = screen.dialog("Confirm Vaultwarden update", "--inputbox",
                                  f"{warning}\n\n{local[0]} → {target[0]}   Web Vault {target[1]}\n"
                                  "Type the target server version to proceed.", "14", "60")
        else:
            print(warning)
            reply = input("Type the target server version to proceed: ")
        if reply != target[0]:
            note("Cancelled.")
            return
        space()
        if local[0] != target[0]:
            require(shutil.disk_usage(APP).free > 6 << 30, "Need 6 GiB free for build")
            step("Verifying Rust and building Vaultwarden", 50)
            build(work, target[0])
        else:
            shutil.copyfile(APP / BIN, work / "vaultwarden")
        layout()
        healthy()
        require(installed() == local, "Installation changed during staging")
        space()
        step("Stopping Vaultwarden for the local backup", 74)
        activate(work, target)
        done(f"Vaultwarden {local[0]} -> {target[0]}   Web Vault {local[1]} -> {target[1]}")
        return True


KEYS = {
    AG_KEY: (
        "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"
        "cL6fWUKSsQ+SN/U0tWpzrXE="
    ),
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
