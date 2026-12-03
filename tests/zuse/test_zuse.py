"""Check unchanged Zuse imports and their repository metadata."""

import hashlib
import json
import shutil
import subprocess

from tests.lib.publisher_test_support import ROOT, PublisherTestCase, fields


EXECUTABLES = (
    'opt/zuse/libexec/zuse',
    'opt/zuse/libexec/zuse-server',
    'opt/zuse/libexec/zuse-relay',
)
LAUNCHERS = tuple(f'opt/zuse/bin/{name}' for name in ('zuse', 'zuse-server', 'zuse-relay'))
FILES = EXECUTABLES + LAUNCHERS + (
    'opt/zuse/libexec/release.json',
    'opt/zuse/libexec/web/index.html',
    'opt/zuse/share/zuse/legal/LICENSE',
    'opt/zuse/share/zuse/legal/THIRD_PARTY_NOTICES.md',
    'usr/share/applications/sh.zuse.app.desktop',
    'usr/share/icons/hicolor/1024x1024/apps/sh.zuse.app.png',
)


class ZuseTests(PublisherTestCase):
    def fixture(self, *, installed_size=None, missing_path=None, wrong_machine=False,
                missing_arm64=False, package_name='zuse', version='0.27.15',
                wrong_link=False, launcher_executable=True):
        self.env['REPOSITORY_MODE'] = 'redistribute'
        adapter = self.base / 'adapters/zuse'
        if not adapter.exists():
            shutil.copytree(ROOT / 'packages/redistribute/zuse', adapter)
        assets = []
        for arch, asset_arch, machine in [('amd64', 'x86_64', 62), ('arm64', 'aarch64', 183)]:
            if arch == 'arm64' and missing_arm64:
                continue
            stage = self.base / f'stage-{arch}'
            shutil.rmtree(stage, ignore_errors=True)
            (stage / 'DEBIAN').mkdir(parents=True)
            control = (f'Package: {package_name}\nVersion: {version}\nArchitecture: {arch}\n'
                       'Maintainer: Upstream <test@example.com>\nDepends: libc6 (>= 2.39), libwebkit2gtk-4.1-0, libvulkan1\n'
                       'Description: Zuse fixture\n')
            if installed_size is not None:
                control += f'Installed-Size: {installed_size}\n'
            (stage / 'DEBIAN/control').write_text(control)
            (stage / 'DEBIAN/postinst').write_text('#!/bin/sh\nexit 99\n')
            (stage / 'DEBIAN/postinst').chmod(0o755)
            for name in FILES:
                if name == missing_path:
                    continue
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if name in EXECUTABLES:
                    header = bytearray(20)
                    header[:6] = b'\x7fELF\x02\x01'
                    header[18:20] = (0 if wrong_machine else machine).to_bytes(2, 'little')
                    path.write_bytes(header + b'x' * 2048)
                    path.chmod(0o755)
                else:
                    path.write_text('fixture\n')
                if name in LAUNCHERS and launcher_executable:
                    path.chmod(0o755)
            for name in ('zuse', 'zuse-server', 'zuse-relay'):
                link = stage / 'usr/bin' / name
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to('/missing' if wrong_link else f'/opt/zuse/bin/{name}')
            path = self.base / f'downloads/zuse-0.27.15-linux-{asset_arch}.deb'
            subprocess.run(['dpkg-deb', '--build', '--root-owner-group', str(stage), str(path)],
                           check=True, capture_output=True)
            assets.append({'name': path.name,
                           'browser_download_url': f'https://example.test/{path.name}',
                           'digest': 'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()})
        self.release = self.base / 'downloads/release.json'
        self.release.write_text(json.dumps({'tag_name': 'v0.27.15', 'draft': False,
                                           'prerelease': False, 'assets': assets}))
        return adapter

    def test_original_bytes_and_size_in_index(self):
        self.fixture()
        self.run_update()
        self.assertEqual(len(self.artifacts()), 2)
        for path in self.artifacts():
            metadata = fields(path)
            asset_arch = {'amd64': 'x86_64', 'arm64': 'aarch64'}[metadata['architecture']]
            original = self.base / f'downloads/zuse-0.27.15-linux-{asset_arch}.deb'
            self.assertEqual(path.read_bytes(), original.read_bytes())
            self.assertEqual(metadata['version'], '0.27.15')
            self.assertEqual(metadata['maintainer'], 'Upstream <test@example.com>')
            self.assertNotIn('installed-size', metadata)
            self.assertEqual(metadata['depends'], 'libc6 (>= 2.39), libwebkit2gtk-4.1-0, libvulkan1')
            self.assertIn('Installed-Size: 7\n', self.index(metadata['architecture']))
            self.assertIn('X-Publisher-Stream: zuse\n', self.index(metadata['architecture']))
        before = {p.name: p.read_bytes() for p in self.artifacts()}
        self.run_update()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.artifacts()})

    def test_stale_size_and_recipe_change(self):
        adapter = self.fixture(installed_size=999999)
        self.run_update()
        self.assertNotIn('Installed-Size: 999999', self.index())
        before = {p.name: p.read_bytes() for p in self.artifacts()}
        (adapter / 'comment').write_text('New recipe\n')
        self.run_update()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.artifacts()})

    def test_missing_architecture(self):
        self.fixture(missing_arm64=True)
        self.run_update()
        self.assertEqual(len(self.artifacts()), 1)

    def test_missing_app(self):
        self.fixture(missing_path='opt/zuse/libexec/web/index.html')
        self.assertIn('missing upstream paths', self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])

    def test_wrong_machine(self):
        self.fixture(wrong_machine=True)
        self.assertIn('invalid amd64 executable', self.run_update(expected=1).stderr)

    def test_wrong_package_identity(self):
        self.fixture(package_name='other')
        self.assertIn('unexpected Package', self.run_update(expected=1).stderr)

    def test_wrong_package_version(self):
        self.fixture(version='0.27.14')
        self.assertIn('unexpected Version', self.run_update(expected=1).stderr)

    def test_invalid_digest_and_duplicate_assets(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        release['assets'][0]['digest'] = None
        self.release.write_text(json.dumps(release))
        self.assertIn('Missing or invalid SHA256', self.run_update(expected=1).stderr)
        release['assets'].append(release['assets'][0])
        self.release.write_text(json.dumps(release))
        self.assertIn('Duplicate release asset', self.run_update(expected=1).stderr)

    def test_corrupt_download(self):
        self.fixture()
        (self.base / 'downloads/zuse-0.27.15-linux-x86_64.deb').write_bytes(b'corrupt')
        self.run_update(expected=1)
        self.assertEqual(self.artifacts(), [])

    def test_stable_release_and_exact_asset_selection(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        extra = dict(release['assets'][0])
        extra['name'] = 'zuse-0.27.15-linux-x86_64-nightly.deb'
        release['assets'].append(extra)
        self.release.write_text(json.dumps(release))
        self.run_update()
        self.assertEqual(len(self.artifacts()), 2)

    def test_prerelease_and_unexpected_tag_are_rejected(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        release['prerelease'] = True
        self.release.write_text(json.dumps(release))
        self.assertIn('Expected a stable release', self.run_update(expected=1).stderr)
        release['prerelease'] = False
        release['tag_name'] = 'v0.27.15-nightly'
        self.release.write_text(json.dumps(release))
        self.assertIn('Unexpected stable release tag', self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])

    def test_invalid_url_is_rejected(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        release['assets'][0]['browser_download_url'] = 'http://example.test/package.deb'
        self.release.write_text(json.dumps(release))
        self.assertIn('Invalid asset URL', self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])

    def test_missing_architecture_is_imported_later(self):
        self.fixture()
        release = json.loads(self.release.read_text())
        incomplete = dict(release)
        incomplete['assets'] = release['assets'][:1]
        self.release.write_text(json.dumps(incomplete))
        self.run_update()
        original = self.artifacts()[0].read_bytes()
        self.release.write_text(json.dumps(release))
        self.run_update()
        self.assertEqual(len(self.artifacts()), 2)
        self.assertEqual(self.artifacts()[0].read_bytes(), original)

    def test_wrong_command_link(self):
        self.fixture(wrong_link=True)
        self.assertIn('invalid command link', self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])

    def test_launcher_permissions(self):
        self.fixture(launcher_executable=False)
        self.assertIn('launcher is not executable', self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])

    def test_missing_license(self):
        self.fixture(missing_path='opt/zuse/share/zuse/legal/LICENSE')
        self.assertIn('missing upstream paths', self.run_update(expected=1).stderr)
        self.assertEqual(self.artifacts(), [])
