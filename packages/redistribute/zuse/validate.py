"""Inspect the fixed upstream payload without extracting or running its code."""

from pathlib import PurePosixPath
import subprocess
import sys
import tarfile

package, architecture = sys.argv[1:]
machines = {"amd64": 62, "arm64": 183}
executables = {
    "opt/zuse/libexec/zuse",
    "opt/zuse/libexec/zuse-server",
    "opt/zuse/libexec/zuse-relay",
}
launchers = {f"opt/zuse/bin/{name}" for name in ("zuse", "zuse-server", "zuse-relay")}
links = {f"usr/bin/{name}": f"/opt/zuse/bin/{name}"
         for name in ("zuse", "zuse-server", "zuse-relay")}
required = executables | launchers | set(links) | {
    "opt/zuse/libexec/release.json",
    "opt/zuse/libexec/web/index.html",
    "opt/zuse/share/zuse/legal/LICENSE",
    "opt/zuse/share/zuse/legal/THIRD_PARTY_NOTICES.md",
    "usr/share/applications/sh.zuse.app.desktop",
    "usr/share/icons/hicolor/1024x1024/apps/sh.zuse.app.png",
}
found = set()
process = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", package], stdout=subprocess.PIPE)
try:
    with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"{package}: unsafe payload path {member.name}")
            name = str(path)
            if name not in required:
                continue
            if name in found:
                raise ValueError(f"{package}: duplicate payload path {name}")
            if name in links:
                if not member.issym() or member.linkname != links[name]:
                    raise ValueError(f"{package}: invalid command link {name}")
                found.add(name)
                continue
            if not member.isfile() or member.size == 0:
                raise ValueError(f"{package}: expected one regular file at {name}")
            found.add(name)
            if name in launchers and not member.mode & 0o111:
                raise ValueError(f"{package}: launcher is not executable: {name}")
            if name in executables:
                header = archive.extractfile(member).read(20)
                if (len(header) != 20 or header[:6] != b"\x7fELF\x02\x01"
                        or int.from_bytes(header[18:20], "little") != machines[architecture]
                        or not member.mode & 0o111):
                    raise ValueError(f"{package}: invalid {architecture} executable {name}")
    if found != required:
        raise ValueError(f"{package}: missing upstream paths: {sorted(required - found)}")
finally:
    process.stdout.close()
    status = process.wait()
if status:
    raise SystemExit(f"{package}: cannot read upstream payload")
