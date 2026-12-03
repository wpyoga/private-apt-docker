"""Check the fixed CLI archive and its native files without running them."""

from pathlib import Path, PurePosixPath
import os
import re
import subprocess
import sys
import tarfile


def validate_archive(archive_path, root_name, architecture):
    target = {"amd64": "x64", "arm64": "arm64"}[architecture]
    required = {
        "t3", "client/index.html", "lib/libatomic.so.1",
        "lib/libatomic.so.1.LICENSE",
        f"resource-monitor/linux-{target}/t3-resource-monitor",
        f"node_modules/node-pty/prebuilds/linux-{target}/pty.node",
        "node_modules/node-pty/LICENSE",
    }
    found = set()
    seen = set()
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if (path.is_absolute() or ".." in path.parts
                    or not path.parts or path.parts[0] != root_name):
                raise ValueError(f"{archive_path}: unexpected archive path: {member.name}")
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"{archive_path}: unexpected file type: {member.name}")
            if path in seen:
                raise ValueError(f"{archive_path}: duplicate archive path: {member.name}")
            seen.add(path)
            relative = str(path.relative_to(root_name))
            if relative in required:
                if not member.isfile() or member.size == 0:
                    raise ValueError(f"{archive_path}: expected nonempty file: {relative}")
                found.add(relative)
    if found != required:
        raise ValueError(f"{archive_path}: missing upstream paths: {sorted(required - found)}")


def readelf(path, option):
    return subprocess.check_output(
        ["readelf", "--wide", option, str(path)], text=True,
        env={**os.environ, "LC_ALL": "C"},
    )


def validate_tree(root, architecture):
    target, machine, libc_limit = {
        "amd64": ("x64", 62, (2, 34)),
        "arm64": ("arm64", 183, (2, 39)),
    }[architecture]
    executables = {"t3", f"resource-monitor/linux-{target}/t3-resource-monitor"}
    allowed = {
        "libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0",
        "librt.so.1", "libutil.so.1", "libgcc_s.so.1", "libstdc++.so.6",
        "libvulkan.so.1", "libatomic.so.1", "libggml.so", "libggml-base.so",
    }
    # Upstream includes musl alternatives beside the selected GNU modules.
    allowed.add({
        "amd64": "ld-linux-x86-64.so.2",
        "arm64": "ld-linux-aarch64.so.1",
    }[architecture])
    allowed.add("libc.musl-x86_64.so.1" if architecture == "amd64"
                else "libc.musl-aarch64.so.1")
    allowed.add("libc.so")
    limits = {"GLIBC": libc_limit, "GLIBCXX": (3, 4, 22), "CXXABI": (1, 3, 11)}
    root = Path(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        with path.open("rb") as source:
            header = source.read(20)
        if relative in executables and not path.stat().st_mode & 0o111:
            raise ValueError(f"{path}: executable permission is missing")
        if header[:4] != b"\x7fELF":
            if relative in executables or relative == "lib/libatomic.so.1" or relative.endswith("pty.node"):
                raise ValueError(f"{path}: expected ELF file")
            continue
        if (len(header) != 20 or header[:6] != b"\x7fELF\x02\x01"
                or int.from_bytes(header[18:20], "little") != machine):
            raise ValueError(f"{path}: invalid {architecture} ELF file")
        dynamic = readelf(path, "--dynamic")
        needed = set(re.findall(r"\(NEEDED\).*\[(.*?)\]", dynamic))
        if needed - allowed:
            raise ValueError(f"{path}: unknown shared libraries: {sorted(needed - allowed)}")
        versions = readelf(path, "--version-info")
        for family, version in re.findall(r"Name: (GLIBC|GLIBCXX|CXXABI)_([0-9.]+)", versions):
            if tuple(map(int, version.split("."))) > limits[family]:
                raise ValueError(f"{path}: unsupported symbol version: {family}_{version}")


if __name__ == "__main__":
    mode, location, root_name, architecture = sys.argv[1:]
    if mode == "archive":
        validate_archive(location, root_name, architecture)
    elif mode == "tree":
        validate_tree(location, architecture)
    else:
        raise ValueError(f"Unknown validation mode: {mode}")
