# ChatGPT desktop app

`packages/repack/chatgpt/` packages OpenAI's official ChatGPT desktop app for
Linux (preview) as `chatgpt`. The stream identity is `openai-chatgpt`. Upstream
`26.1218.102019` becomes `26.1218.102019-1`. This is unofficial Debian
packaging of the official OpenAI binaries.

## Source

OpenAI documents one "latest" download URL for each architecture in the
[Linux app guide](https://learn.chatgpt.com/docs/linux/linux-app). The URL has no
version. The query therefore reads the Packages index of OpenAI's own apt
repository (`.../codex-app-prod/linux/deb/dists/stable/main/binary-ARCH/Packages`).
It takes the version, the pool file name and the SHA256 digest from that index.
The build downloads the exact pool file and verifies the digest. The query
requires exactly one `chatgpt` entry, a three-part numeric version and the
expected pool file name for each architecture.

## Packaging decisions

- **Dependencies.** Upstream built the package for pre-t64 library names. Debian 13
  renamed `libtss2-esys-3.0.2-0` and `libtss2-tcti-device0` with a `t64` suffix,
  and the new packages do not provide the old names. A plain install therefore
  fails on Debian 13. The build changes both entries to
  `NEWt64 (>= X) | OLD (>= X)`. The `libtss2-mu` entry already has the t64
  alternative. The build fails if either plain entry is missing. Other t64
  libraries (for example `libasound2t64`) provide the old names, so upstream's
  entries stay.
- **Maintainer scripts.** Upstream's `postinst` adds OpenAI's apt repository and
  signing key, and `postrm` removes them. This package replaces both scripts with
  versions that keep only the desktop database and AppArmor handling. Updates
  come from this repository. `prerm` and `conffiles` are unchanged.
- **Permissions.** Group/other write and special permission bits are removed.
  The verified upstream payload already uses root-owned `0644`/`0755` modes.
- **Metadata.** Version, Maintainer and Installed-Size are replaced. Installed-Size
  is calculated from the final tree, excluding `DEBIAN/`. Upstream's copyright
  file, desktop entry, AppArmor profile and `/usr/bin/chatgpt` link are retained.

## Validation

Validation reads the archive without running target code. It checks the package
name, version and architecture. It requires the main executable, the bundled
`codex` and `node` programs (ELF class and machine), the launcher, both ASAR
archives, the desktop entry, the copyright file and the AppArmor profile. The only
link allowed is `/usr/bin/chatgpt -> ../lib/chatgpt/codex-launcher`. Other links,
special files and unsafe paths fail the build.

## Installation and limits

Install with `sudo apt install chatgpt` after the repack publisher has published
the package. The package is large (about 540 MB compressed, 1.6 GB installed).
Offline tests do not show that the GUI runs on a desktop. The package has no
inactivity check, because the index has no release date. Native Wayland is
experimental upstream.
