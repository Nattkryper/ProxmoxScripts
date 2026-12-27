"""Exercise the immutable v0.8.1 launchers separately from local-mode tests."""
import hashlib
from pathlib import Path
import subprocess
import tarfile
import types

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    if name == "guest":
        with tarfile.open(ROOT / "release/v0.8.1/bundle.tar") as bundle:
            code = bundle.extractfile("updates/guest.py").read()
        expected = "9153721419e54bca46a8ada9da7e080a2c32d6ce41ea2fbfcc1cc0ac2658a2e8"
    else:
        code = subprocess.check_output(["git", "show", "2c34fd430c6be8d42e76d6fe472cdf406efe7e87:pxs1"], cwd=ROOT)
        expected = "98a6b89b5715c93ac4333b84ee834db6c4bff00ac783ef9bbfd3dbd15f8ac3c9"
    if hashlib.sha256(code).hexdigest() != expected:
        raise ValueError("Legacy fixture changed")
    module = types.ModuleType(name)
    exec(compile(code, name, "exec"), module.__dict__)
    return module
