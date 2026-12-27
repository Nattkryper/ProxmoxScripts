"""Offline first-install selection, approval and verification checks."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "updates"), str(ROOT / "tools")]
import guest as g
from verify_release import unpack

HOST = runpy.run_path(str(ROOT / "pxs1"))


class Fresh(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        with zipfile.ZipFile(ROOT / "lab/pxs1.pyz") as kit:
            self.identity = kit.read("identity").decode()
            unpack(kit.read("bundle.tar"), self.identity, self.root)
        self.hash = "d" * 64
        self.repo = "home-assistant/operating-system"
        self.ha = "19.1"
        self.url = f"https://github.com/{self.repo}/releases/download/19.1/haos_ova-19.1.qcow2.xz"
        self.asset = dict(state="uploaded", name="haos_ova-19.1.qcow2.xz", digest="sha256:" + self.hash,
                          browser_download_url=self.url)
        self.info = dict(tag_name=self.ha, html_url=f"https://github.com/{self.repo}/releases/tag/{self.ha}",
                         draft=False, prerelease=False, assets=[self.asset])

    def fetch(self, url, path, size):
        data = {"https://version.home-assistant.io/stable.json": {"hassos": {"ova": self.ha}},
                f"https://api.github.com/repos/{self.repo}/releases/tags/19.1": self.info}
        path.write_text(json.dumps(data[url]))

    def test_haos_vm_specific(self):
        with patch.object(g, "download", self.fetch):
            plan = g.fresh_plan(self.root, "haos")
        self.assertEqual(plan[:2], ("19.1", self.hash))
        identity = HOST["bind_selection"](self.root, self.identity, "haos", plan)
        self.assertIn(self.url, (self.root / "policy/artifacts.lock").read_text())
        self.check_inventory(identity)

    def check_inventory(self, identity):
        sums = (self.root / "SHA256SUMS").read_bytes()
        self.assertNotEqual(identity, self.identity)
        self.assertEqual(hashlib.sha256(sums).hexdigest(), identity)
        for line in sums.decode().splitlines():
            digest, name = line.split("  ")
            self.assertEqual(hashlib.sha256((self.root / name).read_bytes()).hexdigest(), digest)

    def test_haos_reject_wrong_asset(self):
        with patch.object(g, "download", self.fetch):
            for field, value in (("digest", None), ("name", "pi.xz"), ("state", "new"),
                                 ("browser_download_url", "https://example.org/haos.xz")):
                with patch.dict(self.asset, {field: value}):
                    self.assertRaises(RuntimeError, g.fresh_plan, self.root, "haos")
            with patch.dict(self.info, {"prerelease": True}):
                self.assertRaises(RuntimeError, g.fresh_plan, self.root, "haos")
            self.ha = "18.3"
            self.assertRaises(RuntimeError, g.fresh_plan, self.root, "haos")

    def test_moved_haos_baseline_and_modified_inventory(self):
        old = self.url.replace("19.1", "18.4")
        plan = ("18.4", self.hash, "", old)
        self.assertRaises(ValueError, HOST["bind_selection"], self.root, self.identity, "haos", plan)
        (self.root / "SHA256SUMS").write_bytes(b"tampered")
        self.assertRaises(ValueError, HOST["bind_selection"], self.root, self.identity, g.CWA,
                          ("4.0.9", self.hash, "", None))

    def test_hosted_source_is_bound_to_confirmation(self):
        for app in (g.Z2M, g.NPM, g.CWA):
            target = "5.0.1"
            prefix = g.PUBLISHERS[app][1]
            repo = g.PUBLISHERS[app][0]
            tag = prefix + target
            def fetch(url, path, size):
                if url.endswith("/latest"):
                    data = dict(draft=False, prerelease=False, tag_name=tag,
                                html_url=f"https://github.com/{repo}/releases/tag/{tag}")
                elif "hub.docker.com" in url:
                    data = dict(name=tag, digest="sha256:" + self.hash)
                else:
                    data = dict(ref="refs/tags/" + tag, object=dict(type="commit", sha="a"*40))
                path.write_text(json.dumps(data))
            with patch.object(g, "download", fetch):
                plan = g.fresh_plan(self.root, app)
            msg = HOST["confirmation"](app, "lab", plan)
            self.assertIn(plan[1], msg)
            self.assertIn(target, msg)
            self.assertIn(repo, msg)
        identity = HOST["bind_selection"](self.root, self.identity, g.CWA, plan)
        self.assertEqual((self.root/"policy/fresh.tsv").read_text(), f"{g.CWA}\t5.0.1\t{self.hash}\n")
        self.check_inventory(identity)

    def test_moved_source_baselines(self):
        for app, tag in ((g.NPM, "v2.17.1"), (g.Z2M, "2.14.4"), (g.CWA, "v4.0.8")):
            def fetch(url, path, size):
                if url.endswith("/latest"):
                    data = dict(draft=False, prerelease=False, tag_name=tag,
                                html_url=g.release_links(app, tag.removeprefix("v")).splitlines()[1])
                elif app == g.CWA:
                    data = dict(name=tag, digest="sha256:" + self.hash)
                else:
                    data = dict(ref="refs/tags/" + tag, object=dict(type="commit", sha="a"*40))
                path.write_text(json.dumps(data))
            with patch.object(g, "download", fetch):
                self.assertRaises(RuntimeError, g.fresh_plan, self.root, app)

    def test_signature_failure_no_files(self):
        dest = self.root / "target"
        with patch.object(g, "stage", side_effect=RuntimeError("bad signature")):
            self.assertRaises(RuntimeError, g.fresh_files, "vaultwarden", dest, "-", "-")
        with patch.object(g, "publisher", return_value={"to": "1.0.4", "arch": "amd64", "sha256": self.hash}), \
                patch.object(g, "download"), patch.object(g, "adguard_binary", side_effect=RuntimeError("bad signature")):
            self.assertRaises(RuntimeError, g.fresh_files, "adguard", dest, "-", "-")
        self.assertFalse(dest.exists())

    def test_newer_source_staged_before_build(self):
        def fetch(work, app, target, pin):
            self.assertEqual(pin, "a"*40)
            (work / "source").mkdir()
            (work / "source/version").write_text(target)
        with patch.object(g, "official_source", fetch):
            for app in (g.NPM, g.Z2M):
                g.fresh_files(app, self.root/app, "3.0.0", "a"*40)
                self.assertEqual((self.root/app/"version").read_text(), "3.0.0")

    def test_offline_stops_before_pinning(self):
        with patch.object(g, "download", side_effect=RuntimeError("offline")):
            for app in (g.CWA, g.NPM, g.Z2M, "haos"):
                self.assertRaises(RuntimeError, g.fresh_plan, self.root, app)
        self.assertFalse((self.root/"policy/fresh.tsv").exists())

    def test_exact_cargo_revisions_only(self):
        (self.root/"Cargo.toml").write_text('[workspace.package]\nrust-version="1.98.1"')
        for name, (repo, rev) in g.VW_GIT.items():
            source = f"git+https://github.com/{repo}?rev={rev}#{rev}"
            def save(value):
                (self.root/"Cargo.lock").write_text(f'[[package]]\nname="{name}"\nsource="{value}"\n')
            save(source)
            g.validate_cargo(self.root)
            for wrong in (source.replace(rev, "0"*40), source.replace(repo, "other/name")):
                save(wrong)
                self.assertRaises(RuntimeError, g.validate_cargo, self.root)

    def test_previous_test_wrapper_only(self):
        real = Path.stat
        def root_stat(path, **kw):
            info = list(real(path, **kw))
            info[4] = 0
            info[0] &= ~0o022
            return os.stat_result(info)
        with patch.object(Path, "stat", root_stat):
            HOST["install_test"](self.root, True, b"old")
            wrapper = self.root/"pxs-test"
            with self.assertRaises(ValueError):
                HOST["install_test"](self.root, True, b"new")
            wrapper.write_bytes(wrapper.read_bytes().replace(hashlib.sha256(b"old").hexdigest().encode(),
                b"463ffe001a1822278f2ddf233b8a65a84ad192e07dffda2770a207d84a6fd8d6"))
            HOST["install_test"](self.root, True, b"new")
            self.assertIn(hashlib.sha256(b"new").hexdigest(), wrapper.read_text())


if __name__ == "__main__":
    unittest.main()
