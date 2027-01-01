#!/usr/bin/env python3
"""Keeps homes out of git. Reads what is staged or committed, not what lies on the disk, and fails on anything private.

    guard.py                    check; the commit hook and the tests on GitHub run this
    guard.py --approve a.jpg    allow one picture, after you have looked at it

Scans, videos and phone photos are never allowed. Other pictures are allowed one by one, by their exact contents.
"""

import hashlib
import re
import subprocess
import sys
from pathlib import Path

LIST = "public-pictures.txt"
NEVER = {"scan": "glb gltf usdz usd usdc obj mtl ply las laz e57 splat ksplat spz stl fbx dxf blend blend1",
         "video": "mov mp4 m4v avi mkv webm", "phone photo": "heic heif dng", "archive": "zip 7z tar gz tgz rar"}
PICTURES = set("jpg jpeg png webp gif tif tiff bmp avif exr hdr pdf psd".split())
TEXT = {r"IMG_\d{3,}": "the name of a phone photo", r"Scaniverse[ _]\d{4}": "the name of a scan", r"(?:/Users|/home)/[a-z][\w.-]+/": "a folder on someone's computer",
        r"-?\d{1,3}\.\d{5,},\s*-?\d{1,3}\.\d{5,}": "what looks like map coordinates", r"(?<![\w.+-])(?!git@)[\w.+-]+@(?!users\.noreply\.)[\w-]+\.(?:com|net|org|io|co)\b": "an email address"}
HEADS = (b"\xff\xd8\xff", b"\x89PNG", b"glTF", b"PK\x03\x04", b"ply\n", b"BLENDER")
PLACES = {"captures", "private", "rooms", "out", "scans", "photos", "videos"}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def faults(name, content, approved):
    """What is private about one file."""
    path = Path(name)
    end = path.suffix.lower().lstrip(".")
    for kind, ends in NEVER.items():
        if end in ends.split():
            return [f"{name}: a {kind} may never be committed"]
    found = [f"{name}: the folder {p}/ is for private things" for p in path.parts[:-1] if p.lower() in PLACES]
    if end in PICTURES:
        if b"GPS" in content[:65536] or b"Exif\0\0" in content[:65536]:
            found.append(f"{name}: carries camera details, which can hold a location")
        if approved.get(name) != hashlib.sha256(content).hexdigest():
            found.append(f"{name}: this picture is not approved. Look at it, then run: python3 scripts/guard.py --approve {name}")
        return found
    if content.startswith(HEADS) or b"\0" in content[:8192]:
        return found + [f"{name}: is not text, whatever its name says"]
    text = content.decode("utf-8", "replace")
    return found + [f"{name}: holds {what}" for pattern, what in TEXT.items() if re.search(pattern, text)]


def listed(content):
    return {name: code for code, name in (line.split(maxsplit=1) for line in content.decode().splitlines() if line.strip() and not line.startswith("#"))}


def check():
    names = [n for n in git("ls-files", "-z").decode().split("\0") if n]
    approved = listed(git("show", f":{LIST}")) if LIST in names else {}
    return len(names), [f for n in names for f in faults(n, git("show", f":{n}"), approved)]


def main():
    root = Path(git("rev-parse", "--show-toplevel").decode().strip())
    if sys.argv[1:2] == ["--approve"]:
        file = root / LIST
        known = listed(file.read_bytes()) if file.exists() else {}
        for name in sys.argv[2:]:
            path = Path(name).resolve()
            known[path.relative_to(root.resolve()).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        file.write_text("# Pictures someone has looked at and found safe to publish. Written by scripts/guard.py --approve\n"
                        + "".join(f"{code}  {name}\n" for name, code in sorted(known.items())))
        return
    count, found = check()
    if found:
        print("NOT PUBLIC:", *(f"- {f}" for f in found), sep="\n")
        raise SystemExit(1)
    print(f"{count} files, nothing private found.")


if __name__ == "__main__":
    main()
