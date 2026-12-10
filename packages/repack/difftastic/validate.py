"""Check the fixed archive and ELF requirements without target execution."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile


def validate(archive_path, destination, architecture):
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        if (len(members) != 1 or members[0].name != "difft"
                or not members[0].isfile() or members[0].size == 0
                or not members[0].mode & 0o111):
            raise ValueError(f"{archive_path}: expected one executable regular file: difft")
        with archive.extractfile(members[0]) as source, open(destination, "wb") as output:
            shutil.copyfileobj(source, output)

    path = Path(destination)
    machine, libc_limit, interpreter = {
        "amd64": (62, (2, 34), "/lib64/ld-linux-x86-64.so.2"),
        "arm64": (183, (2, 18), "/lib/ld-linux-aarch64.so.1"),
    }[architecture]
    with path.open("rb") as source:
        header = source.read(20)
    if (len(header) != 20 or header[:6] != b"\x7fELF\x02\x01"
            or int.from_bytes(header[18:20], "little") != machine
            or int.from_bytes(header[16:18], "little") not in (2, 3)):
        raise ValueError(f"{path}: invalid {architecture} ELF executable")

    def readelf(option):
        return subprocess.check_output(
            ["readelf", "--wide", option, str(path)], text=True,
            env={**os.environ, "LC_ALL": "C"},
        )

    program = readelf("--program-headers")
    if f"Requesting program interpreter: {interpreter}]" not in program:
        raise ValueError(f"{path}: unexpected ELF interpreter")
    dynamic = readelf("--dynamic")
    allowed = {
        "libc.so.6", "libm.so.6", "libpthread.so.0", "libdl.so.2",
        "libgcc_s.so.1",
    }
    if architecture == "arm64":
        allowed.add("ld-linux-aarch64.so.1")
    needed = set(re.findall(r"\(NEEDED\).*\[(.*?)\]", dynamic))
    if needed - allowed:
        raise ValueError(f"{path}: unknown shared libraries: {sorted(needed - allowed)}")
    if re.search(r"\((RPATH|RUNPATH)\)", dynamic):
        raise ValueError(f"{path}: unexpected library search path")
    limits = {"GLIBC": libc_limit, "GCC": (4, 2, 0)}
    for family, version in re.findall(r"Name: (\w+)_([0-9.]+)", readelf("--version-info")):
        if family not in limits or tuple(map(int, version.split("."))) > limits[family]:
            raise ValueError(f"{path}: unsupported symbol version: {family}_{version}")


if __name__ == "__main__":
    validate(*sys.argv[1:])
