"""Check the CLI package with offline archives and real Debian and ELF tools."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import unittest

from tests.lib.publisher_test_support import ROOT, PublisherTestCase, fields


@unittest.skipUnless(shutil.which("readelf") and shutil.which("patchelf"),
                     "difftastic tests require binutils and patchelf")
class DifftasticTests(PublisherTestCase):
    def fixture(self, *, missing_file=False, mutation=None,
                extra_member=None):
        adapter = self.base / "adapters/difftastic"
        if not adapter.exists():
            shutil.copytree(ROOT / "packages/repack/difftastic", adapter)
        assets = []
        for architecture, target, machine in (("amd64", "x64", 62), ("arm64", "arm64", 183)):
            target = {"amd64": "x86_64", "arm64": "aarch64"}[architecture]
            stem = f"difft-1.2.3-{target}-unknown-linux-gnu"
            root = self.base / stem
            root.mkdir(exist_ok=True)
            binary = bytearray(Path("/bin/true").read_bytes())
            binary[18:20] = machine.to_bytes(2, "little")
            binary = binary.replace(
                b"/lib64/ld-linux-x86-64.so.2",
                b"/lib/ld-linux-aarch64.so.1".ljust(len(b"/lib64/ld-linux-x86-64.so.2"), b"\0") if architecture == "arm64"
                else b"/lib64/ld-linux-x86-64.so.2",
            )
            if architecture == "arm64":
                binary = binary.replace(b"GLIBC_2.34", b"GLIBC_2.17")
            path = root / "difft"
            path.write_bytes(binary)
            path.chmod(0o755)
            if mutation and architecture == "amd64":
                mutation(root)
            archive_path = self.base / "downloads" / f"{stem}.tar.gz"
            with tarfile.open(archive_path, "w:gz") as archive:
                if not missing_file:
                    archive.add(path, arcname="difft")
                if extra_member:
                    member = tarfile.TarInfo(extra_member)
                    member.type = tarfile.SYMTYPE
                    member.linkname = "/etc/passwd"
                    archive.addfile(member)
            assets.append({
                "name": archive_path.name,
                "browser_download_url": f"https://example.test/{archive_path.name}",
                "digest": "sha256:" + hashlib.sha256(archive_path.read_bytes()).hexdigest(),
            })
        self.release = self.base / "downloads/release.json"
        self.release.write_text(json.dumps({
            "tag_name": "1.2.3", "draft": False, "prerelease": False,
            "published_at": "2026-12-01T00:00:00Z", "assets": assets,
        }))
        return adapter

    def test_contents_dependencies_size_and_repeat_update(self):
        self.fixture()
        self.run_update()
        self.assertEqual(len(self.artifacts()), 2)
        for package in self.artifacts():
            metadata = fields(package)
            arch = metadata["architecture"]
            self.assertEqual(metadata["package"], "difftastic")
            self.assertEqual(metadata["version"], "1.2.3-1")
            self.assertEqual(metadata["x-publisher-stream"], "difftastic")
            self.assertEqual(len(metadata["x-build-inputs-sha256"]), 64)
            self.assertIn("libc6 (>= " + ("2.34" if arch == "amd64" else "2.18") + ")",
                          metadata["depends"])
            self.assertIn("libgcc-s1", metadata["depends"])
            self.assertIn(f"Installed-Size: {metadata['installed-size']}\n", self.index(arch))
            stage = self.base / f"installed-{arch}"
            subprocess.run(["dpkg-deb", "--extract", str(package), str(stage)],
                           check=True, capture_output=True)
            self.assertTrue((stage / "usr/bin/difft").stat().st_mode & 0o111)
            self.assertIn("MIT License", (stage / "usr/share/doc/difftastic/copyright").read_text())
            size = subprocess.check_output(
                ["du", "--summarize", "--block-size=1024", str(stage)], text=True).split()[0]
            self.assertEqual(metadata["installed-size"], size)
        before = {p.name: p.read_bytes() for p in self.artifacts()}
        self.run_update()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.artifacts()})

    def test_recipe_change_allocates_revision(self):
        adapter = self.fixture()
        self.run_update()
        (adapter / "comment").write_text("New packaging input\n")
        self.run_update()
        self.assertEqual({fields(p)["version"] for p in self.artifacts()}, {"1.2.3-1", "1.2.3-2"})

    def test_missing_architecture_is_added_later(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        incomplete = dict(release)
        incomplete["assets"] = release["assets"][:1]
        self.release.write_text(json.dumps(incomplete))
        self.run_update()
        self.assertEqual(len(self.artifacts()), 1)
        self.release.write_text(json.dumps(release))
        self.run_update()
        self.assertEqual(len(self.artifacts()), 2)
        self.assertEqual({fields(p)["version"] for p in self.artifacts()}, {"1.2.3-1"})

    def test_missing_executable_fails(self):
        self.fixture(missing_file=True)
        self.assertIn("expected one executable regular file", self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])

    def test_wrong_machine_fails(self):
        def change(root):
            path = root / "difft"
            data = bytearray(path.read_bytes())
            data[18:20] = b"\x00\x00"
            path.write_bytes(data)
        self.fixture(mutation=change)
        self.assertIn("invalid amd64 ELF", self.run_update(expected=1).stderr)

    def test_unknown_dependency_fails(self):
        def change(root):
            subprocess.run(["patchelf", "--add-needed", "libunexpected.so.1", str(root / "difft")],
                           check=True, capture_output=True)
        self.fixture(mutation=change)
        self.assertIn("unknown shared libraries", self.run_update(expected=1).stderr)

    def test_new_libc_requirement_fails(self):
        def change(root):
            path = root / "difft"
            data = path.read_bytes()
            self.assertIn(b"GLIBC_2.34", data)
            path.write_bytes(data.replace(b"GLIBC_2.34", b"GLIBC_2.99"))
        self.fixture(mutation=change)
        self.assertIn("unsupported symbol version", self.run_update(expected=1).stderr)

    def test_archive_link_fails_before_extraction(self):
        self.fixture(extra_member="escape")
        self.assertIn("expected one executable regular file", self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])

    def test_path_escape_fails(self):
        self.fixture(extra_member="../escape")
        self.assertIn("expected one executable regular file", self.run_update(expected=1).stderr)
        self.assertFalse((self.base / "escape").exists())

    def test_corrupt_download_fails(self):
        self.fixture()
        (self.base / "downloads/difft-1.2.3-x86_64-unknown-linux-gnu.tar.gz").write_bytes(b"corrupt")
        self.run_update(expected=1)
        self.assertEqual(self.artifacts(), [])

    def test_invalid_release_digest_fails(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        release["assets"][0]["digest"] = None
        self.release.write_text(json.dumps(release))
        self.assertIn("Missing or invalid SHA256", self.run_update(expected=1).stderr)

    def test_prerelease_fails(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        release["prerelease"] = True
        self.release.write_text(json.dumps(release))
        self.assertIn("Expected a stable release", self.run_update(expected=1).stderr)

    def test_invalid_tag_fails(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        release["tag_name"] = "next"
        self.release.write_text(json.dumps(release))
        self.assertIn("Unexpected release tag", self.run_update(expected=1).stderr)

    def test_duplicate_asset_fails(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        release["assets"].append(release["assets"][0])
        self.release.write_text(json.dumps(release))
        self.assertIn("Duplicate release asset", self.run_update(expected=1).stderr)

    def test_nonexecutable_file_fails(self):
        def change(root):
            (root / "difft").chmod(0o644)
        self.fixture(mutation=change)
        self.assertIn("expected one executable regular file", self.run_update(expected=1).stderr)

    def test_unexpected_interpreter_fails(self):
        def change(root):
            path = root / "difft"
            path.write_bytes(path.read_bytes().replace(b"ld-linux", b"ld-other"))
        self.fixture(mutation=change)
        self.assertIn("unexpected ELF interpreter", self.run_update(expected=1).stderr)
