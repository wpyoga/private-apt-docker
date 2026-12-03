# Zuse

The `packages/redistribute/zuse` adapter selects the latest stable release from
[opcodehq/zuse](https://github.com/opcodehq/zuse/releases).
The [installation guide](https://docs.zuse.sh/start/install) describes the application.

The adapter accepts release tags with the form `vMAJOR.MINOR.PATCH`.
It selects `zuse-VERSION-linux-x86_64.deb` for amd64.
It selects `zuse-VERSION-linux-aarch64.deb` for arm64.
A missing architecture causes a warning. The next cycle checks again.
Draft releases and prereleases are excluded.

## Package contents

The Debian package name is `zuse`.
The adapter preserves the upstream bytes, version, maintainer, and dependencies.
It checks the GitHub SHA256 digest and the package identity.
It reads the payload without running upstream code.

The file checks require these paths:

- The `zuse`, `zuse-server`, and `zuse-relay` ELF files under `/opt/zuse/libexec/`
- Their executable launchers under `/opt/zuse/bin/`
- Their command links under `/usr/bin/`, with the expected absolute targets
- `/opt/zuse/libexec/release.json`
- `/opt/zuse/libexec/web/index.html`
- `LICENSE` and `THIRD_PARTY_NOTICES.md` under `/opt/zuse/share/zuse/legal/`
- `/usr/share/applications/sh.zuse.app.desktop`
- `/usr/share/icons/hicolor/1024x1024/apps/sh.zuse.app.png`

The ELF files must have the selected architecture.
The publisher calculates Installed-Size for the signed Packages index.
It keeps the original control archive unchanged.
Import records use `REPO_DIR/.state/imports/zuse/`.

## Installation

1. Configure the [redistribute repository](../README.md#unchanged-package-redistribution).
2. Run `sudo apt update`.
3. Run `sudo apt install zuse`.
4. Run `zuse app` to open the application.

The package also supplies `zuse-server` and `zuse-relay`.
A bare `zuse` command shows help.

## Checks and limits

Version 0.27.15 was checked for amd64 and arm64.
Both official downloads matched their GitHub SHA256 digests.
Both packages declare glibc 2.39, OpenSSL 3, ALSA, fontconfig, FreeType,
XCB, xkbcommon, Wayland, Vulkan, WebKitGTK 4.1, and JSON-GLib dependencies.
These dependencies are retained. Debian Trixie supplies these library packages.
The application needs a working graphics driver.

The query and build hooks were checked with the saved release metadata and
both official packages. The output bytes matched the downloads.
The offline tests check release selection, architecture mapping, package identity,
digests, URLs, required files, ELF architecture, command links, and launcher modes.
They also check repeat imports and missing or stale Installed-Size values.
Run them with `bash tests/run.sh zuse`.

Client installation, desktop operation, agent operation, and application updates
have not been tested. The container image has not been rebuilt.
The package has not been published to a live repository.
