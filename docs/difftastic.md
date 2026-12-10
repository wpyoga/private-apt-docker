# Difftastic packaging

The `difftastic` stream follows the latest stable release from
[Wilfred/difftastic](https://github.com/Wilfred/difftastic/releases).
The adapter uses the official GNU/Linux archives for amd64 and arm64.
It checks each download against the SHA256 digest in the GitHub release metadata.
A missing architecture stays pending until upstream supplies its archive.

The Debian package name is `difftastic`. The command is `difft`.
The package installs the executable at `/usr/bin/difft` and the upstream MIT
license at `/usr/share/doc/difftastic/copyright`.
The publisher adds its normal Debian revision and build metadata.
It calculates Installed-Size from the final package tree.

The archive must contain one executable regular file named `difft`.
Links, extra files, duplicate files, and other layouts cause a build failure.
The adapter checks ELF architecture, interpreter, shared library names, and
symbol versions without execution of target code.
It rejects library search paths.

Release 0.72.0 requires libc6 2.34 on amd64 and libc6 2.18 on arm64.
Both architectures also require libgcc-s1.
The adapter checks these limits on each build. A new upstream requirement
needs an adapter change. These requirements are below the Debian Trixie baseline.

## Checks

Run the offline tests from the project root:

```bash
bash tests/run.sh difftastic
```

The tests check release selection, missing architectures, checksum failures,
archive layout, ELF requirements, package contents, Installed-Size in the
package and index, repeat updates, and recipe revisions.
The arm64 fixture has modified ELF metadata. It is used for static checks only.

Both official 0.72.0 archives were downloaded and their SHA256 digests matched
the release metadata. Both packages were built with the adapter.
The amd64 package executable was checked with `--version` and a JavaScript diff.
The arm64 executable was not run.
No host installation, container deployment, or publication was done.

Adapters are copied into the publisher image. Rebuild the image before deployment.
After publication, clients can install the package with `apt install difftastic`.
