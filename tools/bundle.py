"""Produce a deterministic *unsigned lab artifact* from an explicit path selection."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import re

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {"vendor/core/lib/system.func", "vendor/core/lib/tools.func"}
ADDED = {"updates/guest.py", "lib/local.func", "pilot.sh", "vendor/core/lib/forge.func",
         "policy/artifacts.lock", "policy/applications.tsv", "upstream/manifest.json",
         "upstream/files.json", "upstream/expansion.json", "upstream/four-lxcs.json", "NOTICE.md"}


def applications(registry):
    """Only explicitly registered applications enter an experimental bundle."""
    apps = {}
    for row in registry.splitlines():
        slug, kind, systems, header, extra, repo, tag, asset, binary = row.split("\t")
        if (not re.fullmatch("[a-z][a-z0-9-]*", slug) or slug in apps or
                slug.startswith("update-") or slug in ("list", "verify") or
                not re.fullmatch("[a-z0-9-]+", header)):
            raise ValueError(f"Invalid application {slug}")
        paths = {f"vendor/core/headers/{kind}/{header}"}
        if kind == "ct" and re.fullmatch("[a-z0-9]+(,[a-z0-9]+)*", systems) and extra == "-":
            paths.update((f"ct/{slug}.sh", f"install/{slug}-install.sh"))
        elif kind == "pve" and slug == header and slug in ("nic-offloading-fix", "add-iptag") and systems == extra == "-":
            helper = "nic-offloading" if slug == "nic-offloading-fix" else slug
            paths = {f"tools/pve/{slug}.sh", f"tools/pve/{helper}.py"}
        elif kind == "vm" and systems == "-" and extra in ("guest", "-"):
            paths.add(f"vm/{slug}-vm.sh")
            if extra == "guest":
                paths.add(f"install/{slug}-guest.sh")
        else:
            raise ValueError(f"Invalid application type or OS policy for {slug}")
        urls = set()
        if (repo, tag, asset, binary) != ("-",)*4:
            if (kind != "ct" or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII) or
                    not re.fullmatch(r"v?\d+(\.\d+)+", tag, re.ASCII) or
                    not re.fullmatch(r"[\w.-]*\{arch\}[\w.-]*\.tar\.gz", asset, re.ASCII) or
                    not re.fullmatch(r"[A-Za-z0-9][\w.-]*", binary, re.ASCII) or
                    any(".." in item for item in (repo, asset, binary))):
                raise ValueError(f"Invalid release for {slug}")
            urls = {f"https://github.com/{repo}/releases/download/{tag}/{asset.format(arch=a)}"
                    for a in ("amd64", "arm64")}
        apps[slug] = (paths, urls)
    if not apps:
        raise ValueError("Empty application registry")
    return apps


def locked_urls(apps, lock):
    locked = {slug: set() for slug in apps}
    for row in lock.splitlines():
        slug, digest, url = row.split()
        if (slug not in apps or url in locked[slug] or not url.startswith("https://") or
                not re.fullmatch(r"[0-9a-f]{64}([0-9a-f]{64})?", digest)):
            raise ValueError(f"Invalid lock for {slug}")
        locked[slug].add(url)
    for slug, (_, required) in apps.items():
        if not required <= locked[slug]:
            raise ValueError(f"Missing release pins for {slug}")
    return locked


def selection():
    inputs = json.loads((ROOT / "upstream/files.json").read_text(encoding="utf8"))
    framework = {entry["file"] for entry in inputs
                 if not entry["file"].startswith(("ct/", "vm/", "install/", "vendor/core/headers/"))}
    policy = ROOT / "policy"
    apps = applications((policy / "applications.tsv").read_text(encoding="utf8"))
    locked_urls(apps, (policy / "artifacts.lock").read_text(encoding="utf8"))
    paths = (framework - EXCLUDED) | ADDED
    for selected, _ in apps.values():
        paths.update(selected)
    for path in sorted(paths):
        source = ROOT / path
        if (not source.is_file() or source.resolve() != source or
                not source.is_relative_to(ROOT) or path.startswith((".", "/")) or
                "\\" in path or ".." in path or any(c.isspace() for c in path)):
            raise ValueError(f"Unsafe or missing candidate path {path}")
        yield path, source.read_bytes()


def contents():
    files = dict(selection())
    sums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                   for name, data in files.items()).encode()
    files["SHA256SUMS"] = sums
    return hashlib.sha256(sums).hexdigest(), files


def build(directory):
    candidate, files = contents()
    directory.mkdir(exist_ok=True, parents=True)
    output = directory / f"experimental-{candidate}.tar"
    with tarfile.open(output, "w", format=tarfile.USTAR_FORMAT) as archive:
        for path, data in files.items():
            entry = tarfile.TarInfo(path)
            entry.mode = 0o755 if path == "pilot.sh" else 0o644
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    return output, hashlib.sha256(output.read_bytes()).hexdigest(), candidate


if __name__ == "__main__":
    target, sha, identity = build(ROOT / "dist")
    print(f"{sha}  {target.name}\nCandidate ID {identity}\nUnsigned. No production approval.")
