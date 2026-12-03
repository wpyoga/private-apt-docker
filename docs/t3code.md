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

## Separate CLI package

The `packages/repack/t3` adapter supplies the `t3` Debian package.
It selects the latest stable release from the same upstream repository.
It maps amd64 to `t3-VERSION-linux-x64.tar.gz` and arm64 to
`t3-VERSION-linux-arm64.tar.gz`. Missing archives produce a warning.
The adapter verifies the GitHub release digest before packaging.

The package installs the complete CLI archive under `/usr/lib/t3`.
The `/usr/bin/t3` symbolic link points to `/usr/lib/t3/t3`.
The archive includes its Node runtime, web client, resource monitor,
native modules, and private libatomic library. A separate Node.js installation
is not required. The package retains bundled dependency licenses and adds the
upstream MIT license under `/usr/share/doc/t3/copyright`.

Archive checks reject changed roots, missing required files, duplicate paths,
links, and special files before extraction. Static ELF checks cover all native
files. They reject wrong architectures, unknown shared libraries, and symbol
versions above the declared dependency limits. The upstream musl alternatives
remain beside the GNU modules. Debian uses the GNU modules.

Version 0.1.13 requires libc6 2.34 on amd64 and libc6 2.39 on arm64.
The package also requires libstdc++6 7 or later, libgcc-s1, libvulkan1,
CA certificates, and Git. Its native modules require CXXABI_1.3.11, which
[GCC first supplied in version 7.1](https://gcc.gnu.org/onlinedocs/libstdc++/manual/abi.html).
The package recommends xdg-utils for browser launch.
The publisher adds its normal Debian revision and package metadata.
Installed-Size is calculated from the final package tree and published in
the Packages index.

1. Configure the [repack repository](../README.md#debian-client).
2. Update the APT indexes:

   ```bash
   sudo apt update
   ```

3. Install the CLI:

   ```bash
   sudo apt install t3
   ```

4. Start the server without a browser:

   ```bash
   t3 serve
   ```

Use APT to update or remove this package. The upstream `t3 update` and
`t3 uninstall` commands are unchanged. They are not Debian package operations.
An earlier `t3` installation under `~/.local/bin` can take precedence over
`/usr/bin/t3`. Use `command -v t3` to check the selected command.
The desktop package `t3code` remains separate.

Run the CLI adapter tests with:

```bash
bash tests/run.sh t3
```

The offline tests use real Debian and ELF tools. They check package contents,
dependency limits, Installed-Size in the package and index, revision changes,
repeat updates, missing architectures, archive validation, and invalid downloads.
Agent sessions and background services have not been tested.

Both real 0.1.13 CLI archives matched their GitHub SHA256 digests.
Local Debian packages were built for amd64 and arm64 without running arm64 code.
The amd64 command passed `--version` and `--help` checks through its packaged
symbolic link. These checks do not establish that an agent session works.
