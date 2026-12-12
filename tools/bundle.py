"""Produce a deterministic *unsigned lab artifact* from an explicit path selection."""
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {"vendor/core/lib/system.func", "vendor/core/lib/tools.func"}
ADDED = {"lib/local.func", "pilot.sh", "install/docker-guest.sh", "install/adguard.func",
         "policy/artifacts.lock", "upstream/manifest.json", "upstream/files.json",
         "NOTICE.md"}


def selection():
    inputs = json.loads((ROOT / "upstream/files.json").read_text(encoding="utf8"))
    paths = ({entry["file"] for entry in inputs} - EXCLUDED) | ADDED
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
