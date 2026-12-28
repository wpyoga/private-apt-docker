"""Check ChatGPT's fixed Debian payload before extracting or changing permissions."""

from pathlib import PurePosixPath
import subprocess
import sys
import tarfile


def validate(package, architecture):
    machines = {"amd64": 62, "arm64": 183}
    executables = {
        "usr/lib/chatgpt/ChatGPT",
        "usr/lib/chatgpt/resources/codex",
        "usr/lib/chatgpt/resources/node",
    }
    required = executables | {
        "usr/lib/chatgpt/codex-launcher",
        "usr/lib/chatgpt/resources/app.asar",
        "usr/lib/chatgpt/resources/webview.asar",
        "usr/share/applications/chatgpt.desktop",
        "usr/share/doc/chatgpt/copyright",
        "etc/apparmor.d/chatgpt",
    }
    # The only link in the verified package is the command.
    expected_links = {"usr/bin/chatgpt": "../lib/chatgpt/codex-launcher"}
    found = set()
    links = {}
    process = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", package], stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            for member in archive:
                path = PurePosixPath(member.name)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"{package}: unsafe payload path {member.name}")
                name = str(path)
                if member.issym():
                    links[name] = member.linkname
                    continue
                if not (member.isfile() or member.isdir()):
                    raise ValueError(f"{package}: unexpected payload type: {member.name}")
                if name not in required:
                    continue
                if name in found or not member.isfile() or member.size == 0:
                    raise ValueError(f"{package}: expected one nonempty regular file at {name}")
                found.add(name)
                if name in executables:
                    header = archive.extractfile(member).read(20)
                    if (len(header) != 20 or header[:6] != b"\x7fELF\x02\x01"
                            or int.from_bytes(header[18:20], "little") != machines[architecture]
                            or not member.mode & 0o111):
                        raise ValueError(f"{package}: invalid {architecture} executable {name}")
                elif name == "usr/lib/chatgpt/codex-launcher" and not member.mode & 0o111:
                    raise ValueError(f"{package}: launcher is not executable: {name}")
        if found != required:
            raise ValueError(f"{package}: missing upstream paths: {sorted(required - found)}")
        if links != expected_links:
            raise ValueError(f"{package}: unexpected payload links: {links}")
    finally:
        process.stdout.close()
        status = process.wait()
    if status:
        raise ValueError(f"{package}: cannot read upstream payload")


if __name__ == "__main__":
    validate(*sys.argv[1:])
