"""Inspect the fixed upstream payload without extracting or running its code."""

from pathlib import PurePosixPath
import subprocess
import sys
import tarfile

package, architecture = sys.argv[1:]
machines = {"amd64": 62, "arm64": 183}
executables = {
    "opt/T3 Code (Beta)/t3code",
    "opt/T3 Code (Beta)/chrome-sandbox",
    "opt/T3 Code (Beta)/chrome_crashpad_handler",
}
required = executables | {
    "opt/T3 Code (Beta)/resources/app.asar",
    "opt/T3 Code (Beta)/resources/apparmor-profile",
    "opt/T3 Code (Beta)/LICENSE.electron.txt",
    "opt/T3 Code (Beta)/LICENSES.chromium.html",
    "usr/share/applications/t3code.desktop",
    "usr/share/metainfo/com.t3tools.t3code.metainfo.xml",
    "usr/share/icons/hicolor/256x256/apps/t3code.png",
    "usr/share/doc/t3code/copyright",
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
            if name in found or not member.isfile() or member.size == 0:
                raise ValueError(f"{package}: expected one regular file at {name}")
            found.add(name)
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
