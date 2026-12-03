# T3 Code

The `packages/redistribute/t3code` adapter selects the latest stable release
from [pingdotgg/t3code](https://github.com/pingdotgg/t3code/releases).
The [official download page](https://t3.codes/download) supplies Debian packages
for amd64 and arm64.

The adapter selects `T3-Code-VERSION-amd64.deb` and
`T3-Code-VERSION-arm64.deb`. It accepts tags with the form `vMAJOR.MINOR.PATCH`.
It excludes draft and prerelease releases. A missing architecture produces a
warning. The next cycle checks for that architecture again.

## Package contents

The Debian package name is `t3code`. The adapter preserves the upstream files,
version, maintainer, dependencies, and installation scripts. It checks the
GitHub SHA256 digest and the package name, version, and architecture.

The payload check requires these fixed paths:

- `/opt/T3 Code (Beta)/t3code`
- `/opt/T3 Code (Beta)/chrome-sandbox`
- `/opt/T3 Code (Beta)/chrome_crashpad_handler`
- `/opt/T3 Code (Beta)/resources/app.asar`
- `/opt/T3 Code (Beta)/resources/apparmor-profile`
- Electron and Chromium license files under `/opt/T3 Code (Beta)/`
- The desktop file, application metadata, icon, and copyright file

The three executable files must have the correct ELF architecture.
The adapter reads the archive without running upstream code.
Upstream installation scripts create the `t3code` command with
`update-alternatives`. They also configure the sandbox and AppArmor profile.
These scripts run during client installation.

The application updater is unchanged. See the
[upstream installation guide](https://github.com/pingdotgg/t3code/blob/main/docs/user/install.md)
for its password prompt and update behavior.

## Installation

1. Configure the [redistribute repository](../README.md#unchanged-package-redistribution).
2. Update the APT indexes:

   ```bash
   sudo apt update
   ```

3. Install the package:

   ```bash
   sudo apt install t3code
   ```

4. Start T3 Code from the desktop menu or run `t3code`.

## Checks and limits

Version 0.1.13 was checked on both architectures. Both downloaded files matched
their GitHub SHA256 digests. The query and build hooks accepted the saved release
metadata and real packages. Output files matched the original downloads.

The amd64 package declares `libc6 (>= 2.34)`. The arm64 package declares
`libc6 (>= 2.39)`. Other declared dependencies include GTK 3, NSS, ALSA,
AT-SPI, GBM, libnotify, libsecret, libuuid, XSS, Xtst, and xdg-utils.
These upstream dependencies are retained.

The publisher calculates Installed-Size for the signed Packages index.
The original package control archive is unchanged. Import records remain under
`REPO_DIR/.state/imports/t3code/`.

Run the offline checks with:

```bash
bash tests/run.sh t3code
```

Fixtures check both architectures, unchanged bytes, package identity, dependencies,
missing and stale Installed-Size, release selection, missing architectures,
invalid digests and URLs, changed layouts, and repeat imports.

Client installation, desktop operation, agent operation, and application updates
have not been tested. The container image has not been rebuilt.
The package has not been published to a live repository.
