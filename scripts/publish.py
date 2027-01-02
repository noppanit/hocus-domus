#!/usr/bin/env python3
"""Puts the newest page in front of a room that is already online, so that the room itself never has to be in git.

    publish.py fetch https://my-room.example site/    download the room and add the page from scripts/viewer
    publish.py check https://my-room.example site/    compare what is online with the folder

The list of files comes from the room's walk.json. A new room, or a new bake, still has to be published from the computer that made it.
"""

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

PAGE = Path(__file__).resolve().parent / "viewer" / "index.html"
NAME = re.compile(r"[\w-]+")


def files(walk):
    """Every file the page asks for, besides itself."""
    lights, options = walk["lights"], walk["options"]
    names = [*lights, *(o["name"] for o in options), *(where for o in options for where in o["crowns"])]
    for name in names:
        if not NAME.fullmatch(name):
            raise SystemExit(f"walk.json holds a name that is not safe in a path: {name!r}")
    found = ["walk.json", "room.glb", "room-colour.webp", "room-rough.webp"]
    for o in options:
        found += [f"{o['name']}/room-{light}.webp" for light in lights]
        if o["crowns"]:
            found.append(f"{o['name']}/crown.glb")
        for where in o["crowns"]:
            found += [f"{o['name']}/{where}-{part}.webp" for part in ("colour", "rough", *lights)]
    return found


def whole(name, content):
    """A host may answer a missing file with its front page and no error, or stop half way."""
    if name.endswith(".glb"):
        return content[:4] == b"glTF" and int.from_bytes(content[8:12], "little") == len(content)
    if name.endswith(".webp"):
        return content[:4] == b"RIFF" and content[8:12] == b"WEBP" and int.from_bytes(content[4:8], "little") + 8 == len(content)
    return bool(content)


def get(site, name, tries=4):
    request = urllib.request.Request(f"{site.rstrip('/')}/{name}", headers={"User-Agent": "hocus-domus", "Cache-Control": "no-cache"})
    for left in reversed(range(tries)):
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                content = answer.read()
            if whole(name, content):
                return content
            problem = "is not the file it should be"
        except OSError as e:
            problem = str(e)
        if left:
            time.sleep(3)
    raise SystemExit(f"{name or 'the page'}: {problem}")


def fetch(site, folder):
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty")
    try:
        walk = json.loads(get(site, "walk.json"))
    except ValueError:
        raise SystemExit("There is no room online yet: publish it once from the computer that made it")
    names = files(walk)
    for name in names:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(get(site, name))
    (folder / "index.html").write_bytes(PAGE.read_bytes())
    print(f"{len(names) + 1} files")


def check(site, folder):
    names = [p.relative_to(folder).as_posix() for p in sorted(folder.rglob("*")) if p.is_file()]
    for left in reversed(range(6)):       # a new version takes a moment to reach every server
        wrong = [n for n in names if get(site, "" if n == "index.html" else n) != (folder / n).read_bytes()]
        if not wrong:
            return print(f"{len(names)} files are online as built")
        if left:
            time.sleep(10)
    raise SystemExit("Online but different: " + ", ".join(wrong))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("fetch", "check"):
        raise SystemExit(__doc__)
    {"fetch": fetch, "check": check}[sys.argv[1]](sys.argv[2], Path(sys.argv[3]))
