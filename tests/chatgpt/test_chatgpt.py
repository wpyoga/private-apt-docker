"""Offline ChatGPT repack tests using real Debian packages and apt index fixtures."""

import hashlib
import io
import shutil
import subprocess
import tarfile

from tests.lib.publisher_test_support import ROOT, PublisherTestCase, fields

OLD_DEPENDS = (
    "libc6 (>= 2.28), libtss2-esys-3.0.2-0 (>= 2.3.1), "
    "libtss2-mu0 (>= 3.0.1) | libtss2-mu-4.0.1-0t64 (>= 3.0.1), "
    "libtss2-tcti-device0 (>= 3.0.1), xz-utils"
)


class ChatGPTTests(PublisherTestCase):
    def fixture(self, *, missing_path=None, wrong_machine=False,
                installed_size=None, package="chatgpt", version="26.1218.102019",
                depends=OLD_DEPENDS, extra_link=False, bad_index=None):
        adapter = self.base / "adapters/chatgpt"
        if not adapter.exists():
            shutil.copytree(ROOT / "packages/repack/chatgpt", adapter)
        for architecture, machine in (("amd64", 62), ("arm64", 183)):
            stage = self.base / f"stage-{architecture}"
            shutil.rmtree(stage, ignore_errors=True)
            (stage / "DEBIAN").mkdir(parents=True)
            control = (
                f"Package: {package}\nVersion: {version}\nArchitecture: {architecture}\n"
                f"Maintainer: OpenAI\nDepends: {depends}\nRecommends: git\n"
                "Description: ChatGPT fixture\n Continued description\n")
            if installed_size is not None:
                control += f"Installed-Size: {installed_size}\n"
            (stage / "DEBIAN/control").write_text(control)
            (stage / "DEBIAN/conffiles").write_text("/etc/apparmor.d/chatgpt\n")
            for script in ("postinst", "postrm", "prerm"):
                (stage / "DEBIAN" / script).write_text("#!/bin/sh\nadd-apt-repository-fixture\n")
                (stage / "DEBIAN" / script).chmod(0o755)
            names = (
                "usr/lib/chatgpt/ChatGPT", "usr/lib/chatgpt/resources/codex",
                "usr/lib/chatgpt/resources/node", "usr/lib/chatgpt/codex-launcher",
                "usr/lib/chatgpt/resources/app.asar", "usr/lib/chatgpt/resources/webview.asar",
                "usr/share/applications/chatgpt.desktop", "usr/share/doc/chatgpt/copyright",
                "etc/apparmor.d/chatgpt",
            )
            for name in names:
                if name == missing_path:
                    continue
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if name in ("usr/lib/chatgpt/ChatGPT", "usr/lib/chatgpt/resources/codex",
                            "usr/lib/chatgpt/resources/node"):
                    header = bytearray(20)
                    header[:6] = b"\x7fELF\x02\x01"
                    header[18:20] = (0 if wrong_machine else machine).to_bytes(2, "little")
                    path.write_bytes(header + b"x" * 2048)
                    path.chmod(0o777)
                else:
                    path.write_text("fixture\n")
                    path.chmod(0o777 if name.endswith("codex-launcher") else 0o666)
            (stage / "usr/bin").mkdir(parents=True)
            (stage / "usr/bin/chatgpt").symlink_to("../lib/chatgpt/codex-launcher")
            if extra_link:
                (stage / "usr/lib/chatgpt/external").symlink_to("/tmp/outside-chatgpt")
            destination = self.base / f"downloads/chatgpt_{version}_{architecture}.deb"
            subprocess.run(["dpkg-deb", "--build", "--root-owner-group", str(stage), str(destination)],
                           check=True, capture_output=True)
            digest = hashlib.sha256(destination.read_bytes()).hexdigest()
            index = {
                "Package": "chatgpt", "Architecture": architecture, "Version": version,
                "Filename": f"pool/main/c/chatgpt/chatgpt_{version}_{architecture}.deb",
                "SHA256": digest,
            }
            if bad_index:
                index = bad_index(index)
            text = "".join(f"{name}: {value}\n" for name, value in index.items()
                           if value is not None)
            (self.base / f"downloads/Packages-{architecture}").write_text(text)
        return adapter

    def test_t64_dependencies_scripts_metadata_and_index(self):
        self.fixture()
        self.run_update()
        self.assertEqual(len(self.artifacts()), 2)
        for artifact in self.artifacts():
            metadata = fields(artifact)
            self.assertEqual(metadata["version"], "26.1218.102019-1")
            self.assertEqual(metadata["maintainer"], self.env["MAINTAINER"])
            self.assertEqual(metadata["x-publisher-stream"], "openai-chatgpt")
            self.assertEqual(metadata["recommends"], "git")
            depends = metadata["depends"]
            self.assertIn("libtss2-esys-3.0.2-0t64 (>= 2.3.1) | libtss2-esys-3.0.2-0 (>= 2.3.1)",
                          depends)
            self.assertIn("libtss2-tcti-device0t64 (>= 3.0.1) | libtss2-tcti-device0 (>= 3.0.1)",
                          depends)
            self.assertIn("libtss2-mu0 (>= 3.0.1) | libtss2-mu-4.0.1-0t64 (>= 3.0.1)", depends)
            self.assertGreater(int(metadata["installed-size"]), 0)
            self.assertIn(f"Installed-Size: {metadata['installed-size']}\n",
                          self.index(metadata["architecture"]))
            payload = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", str(artifact)])
            with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
                for member in archive:
                    if not member.issym():
                        self.assertEqual(member.mode & 0o6022, 0, member.name)
                self.assertEqual(archive.getmember("./usr/lib/chatgpt/ChatGPT").mode, 0o755)
                self.assertTrue(archive.getmember("./usr/bin/chatgpt").issym())
            control = self.base / f"control-{metadata['architecture']}"
            subprocess.run(["dpkg-deb", "--control", str(artifact), str(control)], check=True)
            # The upstream scripts that add OpenAI's apt repository are replaced.
            self.assertNotIn("add-apt-repository-fixture", (control / "postinst").read_text())
            self.assertNotIn("repo_add_once", (control / "postinst").read_text())
            self.assertIn("apparmor_parser", (control / "postinst").read_text())
            self.assertEqual((control / "conffiles").read_text(), "/etc/apparmor.d/chatgpt\n")
            self.assertIn("add-apt-repository-fixture", (control / "prerm").read_text())

    def test_stale_installed_size_is_recalculated(self):
        self.fixture(installed_size=999999)
        self.run_update()
        for artifact in self.artifacts():
            self.assertLess(int(fields(artifact)["installed-size"]), 999999)
        self.assertNotIn("Installed-Size: 999999", self.index())

    def test_architecture_can_be_added_later_and_repeat_update_settles(self):
        self.fixture()
        self.env["ARCHES"] = "amd64"
        self.run_update()
        self.assertEqual(len(self.artifacts()), 1)
        original = self.artifacts()[0].read_bytes()
        self.env["ARCHES"] = "amd64 arm64"
        self.run_update()
        self.assertEqual(len(self.artifacts()), 2)
        self.assertEqual(self.artifacts()[0].read_bytes(), original)
        self.assertIn("Already stored:", self.run_update().stdout)

    def test_recipe_change_rebuilds_current_release(self):
        adapter = self.fixture()
        self.run_update()
        (adapter / "comment").write_text("Changed recipe\n")
        self.run_update()
        self.assertEqual({fields(path)["version"] for path in self.artifacts()},
                         {"26.1218.102019-1", "26.1218.102019-2"})

    def test_changed_layout_is_rejected(self):
        self.fixture(missing_path="usr/lib/chatgpt/resources/app.asar")
        result = self.run_update(expected=1)
        self.assertIn("missing upstream paths", result.stderr)
        self.assertEqual(self.artifacts(), [])

    def test_wrong_machine_is_rejected(self):
        self.fixture(wrong_machine=True)
        result = self.run_update(expected=1)
        self.assertIn("invalid amd64 executable", result.stderr)
        self.assertEqual(self.artifacts(), [])

    def test_unexpected_link_is_rejected_before_extracting(self):
        self.fixture(extra_link=True)
        result = self.run_update(expected=1)
        self.assertIn("unexpected payload links", result.stderr)
        self.assertEqual(self.artifacts(), [])

    def test_changed_dependencies_are_rejected(self):
        self.fixture(depends="libc6 (>= 2.28), libtss2-esys-3.0.2-0 (>= 2.3.1)")
        result = self.run_update(expected=1)
        self.assertIn("no longer has a plain libtss2-tcti-device0 entry", result.stderr)
        self.assertEqual(self.artifacts(), [])

    def test_wrong_package_identity_and_version_are_rejected(self):
        for change in ({"package": "other"}, {"version": "26.1218.1"}):
            with self.subTest(change=change):
                self.fixture(**change)
                downloads = self.base / "downloads"
                if "version" in change:
                    # The index advertises one version; the .deb holds another.
                    text = (downloads / "Packages-amd64").read_text()
                    (downloads / "Packages-amd64").write_text(
                        text.replace("26.1218.1", "26.1218.102019"))
                self.run_update(expected=1)
                self.assertEqual(self.artifacts(), [])

    def test_corrupt_download_is_rejected(self):
        self.fixture()
        (self.base / "downloads/chatgpt_26.1218.102019_amd64.deb").write_bytes(b"corrupt")
        self.run_update(expected=1)
        self.assertEqual(self.artifacts(), [])

    def test_invalid_index_is_rejected(self):
        changes = {
            "version": lambda index: {**index, "Version": "26.1218"},
            "digest": lambda index: {**index, "SHA256": "abc"},
            "filename": lambda index: {**index, "Filename": "pool/main/c/chatgpt/other.deb"},
            "architecture": lambda index: {**index, "Architecture": "i386"},
            "missing digest": lambda index: {**index, "SHA256": None},
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                self.fixture(bad_index=change)
                self.run_update(expected=1)
                self.assertEqual(self.artifacts(), [])

    def test_only_requested_architecture_is_built(self):
        self.fixture()
        self.env["ARCHES"] = "arm64"
        self.run_update()
        self.assertEqual([fields(path)["architecture"] for path in self.artifacts()], ["arm64"])
