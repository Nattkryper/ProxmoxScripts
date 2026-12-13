"""ShellCheck the candidate, then distinguish diagnostics already in pristine files."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from check import ROOT, bundle


def warnings(base, scripts):
    command = [os.environ.get("SHELLCHECK", "shellcheck"), "-s", "bash", "-S", "warning",
               "-f", "json", *sorted(scripts)]
    process = subprocess.run(command, cwd=base, stdout=subprocess.PIPE)
    if process.returncode not in (0, 1):
        raise SystemExit(process.returncode)
    return json.loads(process.stdout)


def identity(row):
    return row["file"], row["code"], row["message"]


def lint():
    _, files = bundle.contents()
    scripts = {n for n in files if n.endswith((".func", ".sh"))}
    pristine = json.loads(files["upstream/manifest.json"])["imports"][0]["pristine_commit"]
    selected = {entry["file"] for entry in json.loads(files["upstream/files.json"])}
    refs = {name: pristine for name in selected}
    for key in ("expansion", "four_lxcs"):
        extra = json.loads(files["upstream/manifest.json"])[key]
        for entry in json.loads(files[extra["inventory"]]):
            refs[entry["file"]] = extra["pristine_commit"]
    selected = set(refs)
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name in selected & scripts:
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            (base / name).write_bytes(subprocess.check_output(
                ["git", "show", f"{refs[name]}:{name}"], cwd=ROOT))
        old = Counter(map(identity, warnings(base, selected & scripts)))
    current = warnings(ROOT, scripts | {"tests/mock.sh"})
    new = []
    for item in current:
        key = identity(item)
        if old[key] > 0:
            old[key] -= 1
        else:
            new.append(item)
            print(f"{item['file']}:{item['line']} SC{item['code']} {item['message']}")
    errors = sum(item["level"] == "error" for item in current)
    print(f"ShellCheck found {errors} errors and {len(current)-errors} warnings. "
          f"{len(new)} diagnostics differ from the pristine selection.")
    if errors or new:
        raise SystemExit(1)


if __name__ == "__main__":
    lint()
