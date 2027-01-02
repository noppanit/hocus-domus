#!/usr/bin/env python3
"""Hocus Domus: say the word, see the room. Tries crown mouldings in a room before anyone cuts wood.

    hocus.py profiles                    the mouldings to choose from
    hocus.py check   my-room/crown.json  does every option fit?
    hocus.py cuts    my-room/crown.json  what to buy and cut
    hocus.py preview my-room/crown.json  one sheet: a row for each option, a column for each camera
    hocus.py stills  my-room/crown.json  the finished pictures
    hocus.py walk    my-room/crown.json  bakes a page to walk around in, where the crown switches on and off
    hocus.py view    my-room/crown.json  opens that page on this computer

Light, materials and the fit check come from the floor-is-lava skill, which this finds, or is told about in the
FLOOR_IS_LAVA variable.
"""

import argparse
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crown


def lava():
    """The scripts folder of floor-is-lava."""
    told = os.environ.get("FLOOR_IS_LAVA")
    places = [Path(told)] if told else [Path.home() / ".claude/skills/floor-is-lava", HERE.parents[1] / "floor-is-lava"]
    for place in places:
        if (place / "scripts" / "studio.py").exists():
            return place.resolve() / "scripts"
    raise SystemExit("floor-is-lava was not found in " + " or ".join(map(str, places))
                     + ".\nGet it with: git clone https://github.com/noppanit/floor-is-lava ~/.claude/skills/floor-is-lava")


def blender():
    for found in (os.environ.get("BLENDER"), shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender"):
        if found and Path(found).exists():
            return found
    raise SystemExit("Blender was not found. Install it from blender.org, or put its path in the BLENDER variable.")


def check(design, data):
    """Asks floor-is-lava about the room with each finished ceiling hung in it as one piece."""
    sys.path.insert(0, str(lava()))
    import fit
    w, d, h = data["room"]["size"]
    bad = False
    for option in design["options"]:
        made = json.loads(json.dumps(data))
        made["room"].setdefault("openings", []).extend({**p, "kind": "window"} for p in design.get("passages", []))
        low = crown.underside(option, design, data["room"]["size"])
        if low < h:
            made.setdefault("pieces", []).append({"id": "the ceiling", "size": [w, d, h - low], "at": [w / 2, d / 2], "on": "wall", "hang": low, "measured": design["measured"]})
        wrong = fit.shape_errors(made)
        problems = wrong or fit.check(made)[0]
        print(f"{option['name']}:", "; ".join(problems) if problems else "fits")
        bad |= bool(problems)
    if design["measured"] != "exact":
        print("The sizes are estimated: good for pictures, not for cutting.")
    return not bad


def conjure(step, args, out):
    out.mkdir(parents=True, exist_ok=True)
    if not (out / ".gitignore").exists():
        (out / ".gitignore").write_text("*\n")
    log = out / f"{step}.log"
    more = [v for name in ("only", "samples", "width", "size", "time", "camera") if getattr(args, name) is not None for v in (f"--{name}", str(getattr(args, name)))]
    with log.open("w") as f:
        code = subprocess.run([blender(), "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(HERE / "conjure.py"),
                               "--", step, str(args.design.resolve()), str(lava()), *more], stdout=f, stderr=subprocess.STDOUT).returncode
    lines = log.read_text(errors="replace").splitlines()
    print(*(l[7:] for l in lines if l.startswith("HOCUS: ")), sep="\n")
    if code:
        print("FAILED:", *([l for l in lines if re.match(r"(\w+\.)*\w*(Error|Exception|Exit)\b", l)][-2:] or lines[-1:]), f"Full log: {log}", sep="\n")
        raise SystemExit(1)


def view(site, port):
    if not (site / "index.html").exists():
        raise SystemExit("Nothing to show yet: run the walk step first")
    print(f"http://localhost:{port}  (Ctrl+C stops it)", flush=True)
    try:
        http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(http.server.SimpleHTTPRequestHandler, directory=site)).serve_forever()
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("profiles", "check", "cuts", "preview", "stills", "walk", "view"))
    parser.add_argument("design", type=Path, nargs="?")
    parser.add_argument("--only", help="one option")
    parser.add_argument("--camera", help="one camera of the room file, for preview and stills")
    parser.add_argument("--samples", type=int, help="light rays per pixel")
    parser.add_argument("--width", type=int, help="picture width")
    parser.add_argument("--size", type=int, help="width of each light picture in the walk, in pixels")
    parser.add_argument("--time", choices=crown.TIMES, help="time of day for preview and stills; the walk has them all")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.step == "profiles":
        for name, p in crown.PROFILES.items():
            out, down = crown.size(p["outline"])
            print(f"{name:<8} {down * 1000:.0f} mm down, {out * 1000:.0f} mm out: {p['about']}")
        return
    if not args.design:
        parser.error("name the design file, such as my-room/crown.json")
    design, data = crown.load(args.design)
    if args.only and args.only not in {o["name"] for o in design["options"]}:
        raise SystemExit(f"There is no option called {args.only}")
    if args.camera and args.camera not in {c["name"] for c in data.get("cameras", [])}:
        raise SystemExit(f"There is no camera called {args.camera}")
    out = args.design.resolve().parent / "out"
    if args.step == "view":
        return view(out / "walk", args.port)
    if args.only:
        design = {**design, "options": [o for o in design["options"] if o["name"] == args.only]}
    if args.step == "cuts":
        print(crown.cut_list(design, data["room"]["size"]))
    elif not check(design, data):
        raise SystemExit(1)
    elif args.step != "check":
        conjure(args.step, args, out)


if __name__ == "__main__":
    main()
