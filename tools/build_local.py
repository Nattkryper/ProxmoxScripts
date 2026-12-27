"""Build the offline pxs1 archive from the reviewed inventory, without fetching anything."""
import hashlib
from pathlib import Path
import tempfile
import zipfile

import bundle


def build(out):
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(out, "w") as kit:
        archive, _, identity = bundle.build(Path(folder))
        for name, data in [
                ("__main__.py", (bundle.ROOT / "pxs1").read_bytes()),
                ("verify_release.py", (bundle.ROOT / "tools/verify_release.py").read_bytes()),
                ("identity", identity.encode("ascii")), ("bundle.tar", archive.read_bytes())]:
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o600 << 16
            kit.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return hashlib.sha256(out.read_bytes()).hexdigest()


if __name__ == "__main__":
    out = bundle.ROOT / "lab/pxs1.pyz"
    out.parent.mkdir(exist_ok=True)
    print(build(out), out)
