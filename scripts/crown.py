"""Crown moulding as numbers: profiles, where they run, what is wrong, and what to cut. Plain Python, no Blender."""

import json
import math
import re
from pathlib import Path

INCH = 0.0254
KERF = 0.004        # wood lost to each saw cut


def arc(cx, cy, rx, ry, start, end, steps=10):
    """Points on part of an ellipse, angles in degrees."""
    turn = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in turn]


# Rayne, traced by eye from the end view on the maker's page, in steps of that picture, then stretched to the published
# size: 3 1/2 in down the wall, 2 5/8 in out along the ceiling. The published size is exact, the curves are close.
RAYNE = [(1130, 118), (302, 118), (302, 220), (366, 220)] + arc(460, 255, 94, 92, 180, 90, 8) + [(497, 347), (497, 405), (568, 405), (568, 472)] \
    + arc(750, 512, 40, 40, 270, 360, 6) + [(790, 543), (845, 543), (860, 725)] + arc(858, 792, 50, 67, 260, 100, 12) \
    + arc(850, 892, 28, 32, 300, 375, 5) + [(875, 925), (910, 935)] + arc(962, 968, 50, 50, 180, 90, 6) + [(992, 1018), (997, 1052), (1130, 1052)]
RAYNE = [((1130 - x) / 828 * 2.625 * INCH, (y - 118) / 934 * 3.5 * INCH) for x, y in RAYNE]


def rounded(points, corner=35, fine=4):
    """A maker's model draws a curve as a few straight pieces. This puts `fine` pieces in place of each, on the curve they stand for.
    Turns sharper than `corner` degrees are real corners and stay. The given points stay too."""
    def toward(a, b):
        long = math.dist(a, b)
        return (b[0] - a[0]) / long, (b[1] - a[1]) / long, long

    ways = [toward(a, b) for a, b in zip(points, points[1:])]
    lean = [None]         # which way the curve goes through each point, None in a corner
    for (ax, ay, a), (bx, by, b) in zip(ways, ways[1:]):
        turn = abs(math.atan2(ax * by - ay * bx, ax * bx + ay * by))
        if turn > math.radians(corner):
            lean.append(None)
        elif max(a, b) > 2.5 * min(a, b):          # a flat that runs into a curve
            lean.append((ax, ay) if a > b else (bx, by))
        else:                                       # the circle through all three
            x, y = ax * b + bx * a, ay * b + by * a
            lean.append((x / math.hypot(x, y), y / math.hypot(x, y)))
    lean.append(None)
    made = [points[0]]
    for p, q, (x, y, long), a, b in zip(points, points[1:], ways, lean, lean[1:]):
        if a or b:
            def across(t):           # an arc leaves one end as it reaches the other
                k = 2 * (t[0] * x + t[1] * y)
                return k * x - t[0], k * y - t[1]
            a, b = a or across(b), b or across(a)
            c, d = [(p[i] + a[i] * long / 3) for i in (0, 1)], [(q[i] - b[i] * long / 3) for i in (0, 1)]
            for t in (i / fine for i in range(1, fine)):
                made.append(tuple((1 - t) ** 3 * p[i] + 3 * (1 - t) ** 2 * t * c[i] + 3 * (1 - t) * t * t * d[i] + t ** 3 * q[i] for i in (0, 1)))
        made.append(q)
    return made


# Two products of Orac Decor, as (out, down) in millimetres, from the ceiling to the wall. Read from the maker's own 3D models on
# oracdecor.com, so size and shape are exact. Only the curves between the points are filled in.
CX129 = [(94, 0), (94, 4.95), (92.47, 5.19), (91.09, 5.89), (90, 6.99), (89.29, 8.37), (89.05, 9.89), (86.56, 9.89), (86.13, 9.99), (85.79, 10.26),
         (82.86, 13.13), (80.73, 14.79), (78.39, 16.23), (75.95, 17.38), (73.35, 18.28), (70.72, 18.87), (66.64, 19.31), (66.48, 22.22), (59.59, 22.87),
         (55.07, 23.71), (50.63, 24.96), (46.34, 26.60), (42.19, 28.63), (38.26, 31.01), (34.55, 33.75), (31.11, 36.80), (27.95, 40.16), (25.11, 43.78),
         (22.60, 47.65), (20.46, 51.72), (18.69, 55.98), (17.32, 60.37), (15.85, 67.13), (11.13, 67.37), (11.13, 80.64), (9.89, 80.64), (9.89, 89.05),
         (8.74, 89.24), (8.03, 89.47), (7.33, 89.83), (6.72, 90.27), (6.16, 90.82), (5.72, 91.43), (5.36, 92.13), (5.13, 92.85), (4.95, 94), (0, 94)]
C338 = [(182, 0), (182, 5.56), (176.78, 5.56), (176.54, 5.62), (176.36, 5.79), (176.28, 6.02), (175.85, 7.77), (174.88, 9.28), (173.49, 10.41), (171.81, 11.05),
        (170.01, 11.12), (168.29, 10.61), (166.82, 9.59), (164.32, 7.18), (164.13, 7.06), (163.92, 7.04), (161.03, 7.69), (158.37, 8.97), (156.07, 10.83),
        (154.24, 13.15), (152.98, 15.83), (151.94, 17.88), (150.35, 19.56), (148.36, 20.72), (146.12, 21.26), (143.81, 21.15), (141.63, 20.39),
        (139.76, 19.04), (139.07, 18.37), (138.85, 18.25), (138.60, 18.24), (138.38, 18.35), (138.24, 18.56), (137.61, 20.24), (119.64, 20.87),
        (102, 24.33), (85.11, 30.52), (69.42, 39.29), (55.30, 50.42), (43.11, 63.65), (33.15, 78.62), (25.68, 94.98), (20.88, 112.31), (18.87, 130.17),
        (15.56, 131.52), (15.36, 131.66), (15.25, 131.88), (15.26, 132.12), (15.38, 132.34), (25.55, 142.87), (27.34, 145.36), (28.34, 148.25),
        (28.47, 151.31), (27.73, 154.28), (26.16, 156.92), (23.91, 158.99), (21.15, 160.34), (18.13, 160.84), (17.88, 160.91), (17.70, 161.10),
        (17.63, 161.35), (17.63, 165.42), (15.70, 165.42), (14.27, 165.64), (12.98, 166.30), (11.95, 167.33), (11.29, 168.62), (11.07, 170.05),
        (11.07, 173.81), (6.07, 173.81), (5.81, 173.88), (5.63, 174.06), (5.56, 174.32), (5.56, 182), (0, 182)]
CX129, C338 = ([(0, 0)] + [(a / 1000, b / 1000) for a, b in rounded(some)] for some in (CX129, C338))

# The teeth of CX129, from the same model, in millimetres: one every `pitch`, a little narrower in front than where they grow from the groove.
TEETH = {"pitch": 16, "root": 10.75, "face": 10.48, "front": 12.86, "top": 67.28, "bottom": 85.09,
         "floor": (11.13, 9.89), "step": 80.64, "lip": (15.85, 67.13)}
TEETH = {k: tuple(x / 1000 for x in v) if isinstance(v, tuple) else v / 1000 for k, v in TEETH.items()}

# Each profile is an outline of (out from the wall, down from the ceiling) in metres. It starts in the corner where wall
# meets ceiling, runs out along the ceiling, and comes back down to the wall. "sprung" ones lean between wall and ceiling
# and are cut from angled stock; the others are built up from square boards.
PROFILES = {
    "cove": {"about": "one quiet hollow curve", "sprung": True,
             "outline": [(0, 0), (0.080, 0), (0.080, 0.008)] + arc(0.080, 0.080, 0.072, 0.072, 270, 180) + [(0.008, 0.088), (0, 0.088)]},
    "ogee": {"about": "the classic S-curve", "sprung": True,
             "outline": [(0, 0), (0.092, 0), (0.092, 0.012), (0.086, 0.012)] + arc(0.052, 0.012, 0.034, 0.042, 0, 90)
             + arc(0.052, 0.096, 0.036, 0.042, 270, 180)[1:] + [(0.016, 0.102), (0.010, 0.102), (0.010, 0.114), (0, 0.114)]},
    "cabinet": {"about": "small and crisp, as on top of kitchen cabinets", "sprung": True,
                "outline": [(0, 0), (0.052, 0), (0.052, 0.016), (0.046, 0.017), (0.033, 0.026), (0.021, 0.042), (0.016, 0.054), (0.010, 0.058), (0.010, 0.068), (0, 0.068)]},
    "rayne": {"about": "Ekena Millwork Rayne, MLD04X03X05RA: stepped top, hollow middle, bead below", "sprung": True, "stick": 96 * INCH, "outline": RAYNE,
              "product": ["Ekena Millwork Rayne", "Polyurethane crown moulding, MLD04X03X05RA"]},
    "dentil": {"about": "Orac Decor CX129: a hollow curve over a row of teeth", "sprung": True, "stick": 2.0, "outline": CX129, "teeth": TEETH,
               "product": ["Orac Decor CX129", "Dentil polystyrene crown moulding"]},
    "plain": {"about": "Orac Decor C338: one large hollow curve between two rounded edges", "sprung": True, "stick": 2.0, "outline": C338,
              "product": ["Orac Decor C338", "Plain polyurethane crown moulding"]},
    "deco": {"about": "three plain steps", "sprung": False,
             "outline": [(0, 0), (0.100, 0), (0.100, 0.030), (0.066, 0.030), (0.066, 0.065), (0.033, 0.065), (0.033, 0.105), (0, 0.105)]},
}
for shape in PROFILES.values():      # where a curve meets a flat, both may name the same point
    line = shape["outline"]
    shape["outline"] = [p for i, p in enumerate(line) if not i or math.dist(p, line[i - 1]) > 1e-6]


# The rest of the joinery, as (across, out) in metres. Ordinary sizes, not measured anywhere.
CASING = [(0, 0), (0, 0.009), (0.003, 0.012), (0.018, 0.012), (0.021, 0.010)] + arc(0.021, 0.018, 0.016, 0.008, 270, 350, 5) \
    + [(0.050, 0.018), (0.056, 0.020), (0.064, 0.020), (0.070, 0.016), (0.070, 0)]
SKIRTING = [(0, 0), (0, 0.014), (0.056, 0.014), (0.060, 0.011), (0.066, 0.011), (0.072, 0.008), (0.079, 0.005), (0.083, 0.003), (0.083, 0)]     # across is up
CASING = [(a * 0.057 / 0.070, b * 0.8) for a, b in CASING]        # 2 1/4 in wide, beside a 3 1/4 in skirting
DOOR = {"stile": 0.13, "rails": [0.25, 0.17, 0.155, 0.12], "panels": [0.40, 0.47, 0.13]}      # from the bottom up; panels are shares of what the rails leave

# How strong each light is through the day, as red, green and blue beside how it was built. Chosen by eye, like a camera set for each
# hour. "balance" is how far the camera and the eye get used to the colour of the light: fully by day, not quite by lamplight.
LIGHTS = ("sun", "sky", "ceiling", "rooms")       # "rooms" is what shines in through open passages
TIMES = {
    "morning": {"sun": [1, 1, 1], "sky": [1, 1, 1], "ceiling": [1, 1, 1], "rooms": [1, 1, 1], "balance": 1},
    "afternoon": {"sun": [0, 0, 0], "sky": [1.5, 1.55, 1.6], "ceiling": [0, 0, 0], "rooms": [1.1, 1.1, 1.1], "balance": 1},
    "evening": {"sun": [0, 0, 0], "sky": [0.11, 0.15, 0.20], "ceiling": [0.8, 0.8, 0.8], "rooms": [0.5, 0.45, 0.38], "balance": 0.8},
    "night": {"sun": [0, 0, 0], "sky": [0.0022, 0.0016, 0.0008], "ceiling": [0.45, 0.45, 0.45], "rooms": [0.05, 0.043, 0.034], "balance": 0.7},
}


def strengths(time, white=(1, 1, 1)):
    """{light: [red, green, blue]} at one time of day. `white` is how a white card looks in that light, before the camera gets used to it."""
    t = TIMES[time]
    balance = [(white[1] / max(v, 1e-6)) ** t["balance"] for v in white]
    return {light: [round(a * b, 5) for a, b in zip(t[light], balance)] for light in LIGHTS}


def door_panels(width, height):
    """[(left, bottom, right, top)] of the six panels in a door leaf, from its lower left corner."""
    stile, rails = DOOR["stile"], DOOR["rails"]
    free, wide, z, made = height - sum(rails), (width - 3 * stile) / 2, 0, []
    for rail, share in zip(rails, DOOR["panels"]):
        z += rail
        made += [(x, z, x + wide, z + free * share) for x in (stile, 2 * stile + wide)]
        z += free * share
    return made


def casing_widths(openings, along):
    """How much of a full casing fits beside each opening: [(left share, right share)], openings sorted along the wall."""
    full, made = max(a for a, _ in CASING), []
    for i, o in enumerate(openings):
        left = o["from"] if not i else (o["from"] - openings[i - 1]["to"]) / 2
        right = along - o["to"] if i + 1 == len(openings) else (openings[i + 1]["from"] - o["to"]) / 2
        made.append(tuple(max(0.05, min(1, room / full)) for room in (left, right)))
    return made


def profile(run):
    """The outline of a run, scaled evenly if it names its own drop."""
    shape = PROFILES[run["profile"]]["outline"]
    k = run.get("drop", size(shape)[1]) / size(shape)[1]
    return [(a * k, b * k) for a, b in shape]


EASED = 0.0005       # moulded edges and their paint are never knife-sharp; half a millimetre is a guess


def eased(outline, by=EASED):
    """The outline with its sharp corners cut a little, so that each step catches a thin line of light. It keeps its size."""
    out = [outline[0]]
    for a, p, b in zip(outline, outline[1:], outline[2:]):
        before, after = math.dist(a, p), math.dist(p, b)
        turn = abs(math.remainder(math.atan2(b[1] - p[1], b[0] - p[0]) - math.atan2(p[1] - a[1], p[0] - a[0]), math.tau))
        if turn < math.radians(40):       # part of a curve
            out.append(p)
            continue
        out += [tuple(v + (w - v) * min(by / long, 0.3) for v, w in zip(p, other)) for other, long in ((a, before), (b, after))]
    return out + [outline[-1]]


def size(outline):
    """(how far it comes out, how far it comes down)"""
    return max(a for a, _ in outline), max(b for _, b in outline)


# --- the design file ----------------------------------------------------------------------------------------------------

def good(value, count=None):
    values = value if count else [value]
    return (not count or isinstance(value, list) and len(value) == count) and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values)


def read(path):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        raise SystemExit(f"There is no file at {path}")
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path} is not valid JSON: {e}")


def load(path):
    """(design, room file) with every mistake reported at once."""
    path = Path(path)
    design = read(path)
    if not isinstance(design, dict):
        raise SystemExit(f"{path} must hold one object")
    data = read(path.parent / design.get("room", "room.json"))
    wrong = mistakes(design, data)
    if wrong:
        raise SystemExit("\n".join([f"{path} needs fixing:"] + [f"- {w}" for w in wrong]))
    return design, data


def mistakes(design, data):
    room = data.get("room") if isinstance(data, dict) else None
    if not isinstance(room, dict) or not good(room.get("size"), 3) or min(room["size"]) <= 0:
        return ["the room file needs room.size as [width, depth, height] in metres"]
    w, d, h = room["size"]
    wrong, tray = [], design.get("tray")
    if tray is not None:
        if not isinstance(tray, dict) or not good(tray.get("from"), 2) or not good(tray.get("to"), 2) or not good(tray.get("walls")):
            return ['tray needs "from": [x, y], "to": [x, y] and "walls": the height of the lower ceiling']
        (x0, y0), (x1, y1) = tray["from"], tray["to"]
        if not (0 < x0 < x1 < w and 0 < y0 < y1 < d):
            wrong.append("the tray must lie inside the room, clear of every wall")
        if not 0 < tray["walls"] < h:
            wrong.append("tray.walls must be lower than the room's height, which is the top of the tray")
    if design.get("measured") not in ("exact", "estimated"):
        wrong.append('say whether the sizes are "exact" (taped) or "estimated" in "measured"')
    for name in ("ceiling", "trim"):
        if name in design and not (isinstance(design[name], str) and re.fullmatch("#[0-9a-fA-F]{6}", design[name])):
            wrong.append(f'{name} is a colour such as "#f7f5f0"')
    if "stock" in design and not (good(design["stock"]) and design["stock"] > 0.5):
        wrong.append("stock is the length of one bought stick in metres, more than 0.5")
    for i, p in enumerate(design.get("passages", [])):
        along = {"south": w, "north": w, "east": d, "west": d}.get(p.get("wall"))
        if along is None or not good([p.get("from"), p.get("to"), p.get("head")], 3) or not (0 <= p["from"] < p["to"] <= along and 0 < p["head"] < h):
            wrong.append(f"passage {i + 1}: needs a wall, and from, to and head that fit in it")
        if not (good(p.get("light", 1)) and 0 <= p.get("light", 1) <= 5):
            wrong.append(f"passage {i + 1}: light is how bright it is beyond, 1 being usual and 0 dark")
    for lamp in design.get("lights", []):
        if not good(lamp, 2) or not (0 < lamp[0] < w and 0 < lamp[1] < d):
            wrong.append(f"light {lamp} must be [x, y] inside the room")
    options = design.get("options")
    if not isinstance(options, list) or not options:
        return wrong + ["options must list at least one look to try"]
    seen = set()
    for i, o in enumerate(options):
        name = o.get("name") if isinstance(o, dict) else None
        if not isinstance(name, str) or not name.replace("-", "").replace("_", "").isalnum() or name in seen:
            wrong.append(f"option {i + 1}: needs its own name, in letters, digits and dashes")
            continue
        seen.add(name)
        places = [r.get("where") for r in o.get("runs", [])]
        if len(set(places)) < len(places):
            wrong.append(f"{name}: only one crown fits in each place")
        for r in o.get("runs", []):
            if r.get("profile") not in PROFILES:
                wrong.append(f"{name}: there is no profile {r.get('profile')!r}; choose {', '.join(PROFILES)}")
            elif r.get("where") not in ("walls", "tray") or r["where"] == "tray" and tray is None:
                wrong.append(f"{name}: where must be walls" + (" or tray" if tray else ", since this ceiling has no tray"))
            elif "drop" in r and "stick" in PROFILES[r["profile"]]:
                wrong.append(f"{name}: {r['profile']} is a real product with one size, so it cannot be given a drop")
            elif "drop" in r and not (good(r["drop"]) and 0.02 <= r["drop"] <= 0.4):
                wrong.append(f"{name}: drop must be 0.02 to 0.4 metres")
            elif not wrong:
                wrong += [f"{name}: {m}" for m in fits(r, design, room["size"])]
    return wrong


def fits(run, design, room_size):
    """What is wrong with one crown in the place it was given."""
    out, down = size(profile(run))
    x0, y0, x1, y1, top = loop(run["where"], design, room_size)
    wrong, tray = [], design.get("tray")
    if 2 * out >= min(x1 - x0, y1 - y0):
        wrong.append("the crown meets itself in the middle")
    if run["where"] == "tray" and down > room_size[2] - tray["walls"] + 1e-6:
        wrong.append(f"the crown is {down * 1000:.0f} mm tall, but the tray is only {(room_size[2] - tray['walls']) * 1000:.0f} mm deep")
    if run["where"] == "walls" and tray:
        edge = min(tray["from"][0], tray["from"][1], room_size[0] - tray["to"][0], room_size[1] - tray["to"][1])
        if out > edge:
            wrong.append(f"the crown comes out {out * 1000:.0f} mm, past the lower ceiling, which is {edge * 1000:.0f} mm wide")
    if run["where"] == "walls" and down >= top:
        wrong.append("the crown is taller than the wall")
    return wrong


def loop(where, design, room_size):
    """The rectangle a crown runs round, and the height of the ceiling it touches."""
    w, d, h = room_size
    tray = design.get("tray")
    if where == "tray":
        return (*tray["from"], *tray["to"], h)
    return 0, 0, w, d, tray["walls"] if tray else h


def notes(option, design, room_size):
    """What the walk-through is told of each crown: where it is, what it is called, its size in inches and its shape in millimetres."""
    def mm(points):
        return [[round(a * 1000, 2), round(b * 1000, 2)] for a, b in points]
    told = []
    for run in option.get("runs", []):
        shape, sold = profile(run), PROFILES[run["profile"]]
        note = {"where": run["where"], "loop": loop(run["where"], design, room_size), "profile": run["profile"], "product": sold.get("product"),
                "size": [round(v / INCH, 3) for v in size(shape)], "outline": mm(shape)}
        if "teeth" in sold:
            low, front, top, bottom = sold["teeth"]["floor"][1], *(sold["teeth"][k] for k in ("front", "top", "bottom"))
            note["tooth"] = mm([(low, top), (front, top), (front, bottom), (low, bottom)])
        told.append(note)
    return told


def section(design, data, edge=0.15):
    """Where a cut across the room shows a crown from its side: clear of every door, window and passage in that wall.
    {"side", "at": metres into the room, "solid": wall and ceiling as [out from the wall, up] points}, or None."""
    w, d, h = data["room"]["size"]
    holes = [*data["room"].get("openings", []), *design.get("passages", [])]
    tray, thick = design.get("tray"), 4.0
    for side in ("west", "east"):
        cuts = [o for o in holes if o["wall"] == side]
        # Near the middle, so that enough of the crown is seen to run on behind the cut.
        spots = sorted((d * i / 100 for i in range(20, 71)), key=lambda y: abs(y - d * 0.45))
        at = next((y for y in spots if all(y < o["from"] - edge or y > o["to"] + edge for o in cuts)), None)
        if at is None:
            continue
        solid, low = [[0, 0], [-thick, 0], [-thick, h + thick], [w / 2, h + thick]], tray["walls"] if tray else h
        if tray and tray["from"][1] < at < tray["to"][1]:
            lip = tray["from"][0] if side == "west" else w - tray["to"][0]
            solid += [[w / 2, h], [lip, h], [lip, low], [0, low]]
        else:
            solid += [[w / 2, low], [0, low]]
        return {"side": side, "at": round(at, 3), "solid": [[round(a, 4), round(b, 4)] for a, b in solid]}
    return None


def underside(option, design, room_size):
    """Height of the lowest point of the finished ceiling: crowns, or the lower ceiling itself."""
    lows = [loop(r["where"], design, room_size)[4] - size(profile(r))[1] for r in option.get("runs", [])]
    return min(lows + ([design["tray"]["walls"]] if design.get("tray") else [room_size[2]]))


def sweep(rectangle, outline, top):
    """A closed, mitred ring: (corners, faces). The crown grows inwards from the rectangle."""
    x0, y0, x1, y1 = rectangle
    verts = [(x + sx * out, y + sy * out, top - down)
             for x, y, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x1, y1, -1, -1), (x0, y1, 1, -1)) for out, down in outline]
    n = len(outline)
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) % 4 * n + (k + 1) % n, (i + 1) % 4 * n + k) for i in range(4) for k in range(n)]
    return verts, faces


def teeth(rectangle, cut):
    """Where each tooth stands: [(side, metres from the start of that side)]. Sides run south, east, north, west, as in `sweep`.
    Each row is centred, so both ends of a wall look the same, and stops before it would meet the next row in the corner."""
    x0, y0, x1, y1 = rectangle
    made = []
    for side, long in enumerate((x1 - x0, y1 - y0) * 2):
        count = max(0, math.floor((long - 2 * cut["lip"][0]) / cut["pitch"]))
        made += [(side, long / 2 + (i - (count - 1) / 2) * cut["pitch"]) for i in range(count)]
    return made


TILE = 28.0        # millimetres of light picture, each way, for one tooth and the groove beside it


def tooth(cut, ease=0.0004):
    """One tooth and half a gap to each side: [(points, places in its light picture, which way it looks)]. Points are (along, out, down) in
    metres, places are in millimetres on a tile of TILE. The groove lies a hair in front of the moulding's own, which is smooth light only."""
    pitch, front, top, bottom, step, (floor, low), (lip, lip_down) = (cut[k] for k in ("pitch", "front", "top", "bottom", "step", "floor", "lip"))
    half, hair, faces, gap = pitch / 2, 0.0001, [], 0.6

    def wide(out):
        return (cut["root"] + (cut["face"] - cut["root"]) * (out - floor) / (front - floor)) / 2

    def quad(points, u, v, look):       # its first edge runs up the picture, its second one across
        w, h = math.dist(points[1], points[2]) * 1000, math.dist(points[0], points[1]) * 1000
        faces.append((points, [(u, v), (u, v + h), (u + w, v + h), (u + w, v)], look))
        return u + w + gap

    shoulder, face, side = front - ease, wide(front) - ease, wide(front - ease)
    u = quad([(-face, front, bottom - ease), (-face, front, top), (face, front, top), (face, front, bottom - ease)], gap, gap, (0, 1, 0))
    for s in (-1, 1):
        u = quad([(s * side, shoulder, bottom), (s * side, shoulder, top), (s * face, front, top), (s * face, front, bottom - ease)], u, gap, (s, 1, 0))
        shape = [(shoulder, bottom), (shoulder, top), (floor, top), (floor, step), (low, step), (low, bottom)]
        faces.append(([(s * wide(o), o, d) for o, d in shape], [(u + (shoulder - o) * 1000, gap + (bottom - d) * 1000) for o, d in shape], (s, 0, 0)))
        u += (shoulder - low) * 1000 + gap
    for s in (-1, 1):
        a, b, v = wide(floor), wide(low), gap
        quad([(s * b, low + hair, bottom), (s * b, low + hair, step), (s * half, low + hair, step), (s * half, low + hair, bottom)], u, v, (0, 1, 0))
        v += (bottom - step) * 1000 + gap
        quad([(s * b, low, step + hair), (s * a, floor + hair, step + hair), (s * half, floor + hair, step + hair), (s * half, low, step + hair)], u, v, (0, 0, 1))
        v += (floor - low + hair) * 1000 + gap
        u = quad([(s * a, floor + hair, step + hair), (s * a, floor + hair, top), (s * half, floor + hair, top), (s * half, floor + hair, step + hair)], u, v, (0, 1, 0))
    v, edge = 21.5, lip - 0.0006
    u = quad([(-wide(low), low, bottom), (-side, shoulder, bottom), (side, shoulder, bottom), (wide(low), low, bottom)], gap, v, (0, 0, 1))
    quad([(-half, front, top + hair), (-half, edge, lip_down + hair), (half, edge, lip_down + hair), (half, front, top + hair)], u - gap / 2, v, (0, 0, 1))
    v += 3.9
    u = quad([(-side, shoulder, bottom), (-face, front, bottom - ease), (face, front, bottom - ease), (side, shoulder, bottom)], gap, v, (0, 1, 1))
    for s in (-1, 1):
        u = quad([(s * wide(floor), floor, top + hair), (s * wide(front), front, top + hair), (s * half, front, top + hair), (s * half, floor, top + hair)], u, v, (0, 0, 1))
    return faces


def stick(run, design):
    """Length of one bought piece: the product's own, or the one in the design."""
    return PROFILES[run["profile"]].get("stick", design.get("stock", 2.44))


# --- cutting ------------------------------------------------------------------------------------------------------------

def saw(run):
    """(mitre, bevel) in degrees for a square corner with the moulding lying flat on the saw, or None for square boards."""
    if not PROFILES[run["profile"]]["sprung"]:
        return None
    out, down = size(profile(run))
    spring = math.atan2(out, down)          # between the wall and the back of the crown
    return math.degrees(math.atan(math.sin(spring))), math.degrees(math.asin(math.cos(spring) * math.sqrt(0.5)))


def lengths(run, design, room_size):
    """[(side, length along the wall, [pieces])]: a side longer than one stick is joined from several."""
    x0, y0, x1, y1, _ = loop(run["where"], design, room_size)
    stock, lap = stick(run, design), 0.03 + size(profile(run))[0]
    made = []
    for side, long in (("south", x1 - x0), ("east", y1 - y0), ("north", x1 - x0), ("west", y1 - y0)):
        count = 1 if long <= stock else math.ceil((long - lap) / (stock - lap))
        made.append((side, long, [(long + lap * (count - 1)) / count] * count))       # equal parts, overlapping at each slanted joint
    return made


def sticks(pieces, stock):
    """How many sticks to buy, longest pieces first into the first stick with room."""
    left = []
    for p in sorted(pieces, reverse=True):
        need = p + KERF
        at = next((i for i, free in enumerate(left) if free + 1e-9 >= min(need, stock)), None)
        if at is None:
            left.append(stock)
            at = len(left) - 1
        left[at] = max(0, left[at] - need)
    return len(left)


def inches(metres):
    sixteenths = round(metres / INCH * 16)
    whole, part = divmod(sixteenths, 16)
    if not part:
        return f'{whole}"'
    k = math.gcd(part, 16)
    return f'{whole} {part // k}/{16 // k}"' if whole else f'{part // k}/{16 // k}"'


def cut_list(design, room_size):
    """The shopping and cutting list, as text."""
    text = []
    for option in design["options"]:
        text.append(f"{option['name']}:" if option.get("runs") else f"{option['name']}: nothing to cut")
        for run in option.get("runs", []):
            out, down = size(profile(run))
            sides, stock = lengths(run, design, room_size), stick(run, design)
            text.append(f"  {run['profile']} on the {run['where']}, {down * 1000:.0f} mm down and {out * 1000:.0f} mm out")
            for side, long, pieces in sides:
                joined = f", joined from {len(pieces)} pieces of {pieces[0]:.3f} m ({inches(pieces[0])})" if len(pieces) > 1 else ""
                text.append(f"    {side:<5} {long:.3f} m ({inches(long)}){joined}")
            n = sticks([p for _, _, pieces in sides for p in pieces], stock)
            text.append(f"    buy {n} sticks of {stock:.2f} m, plus one spare for mistakes")
            angles = saw(run)
            text.append(f"    saw, moulding flat: mitre {angles[0]:.1f}, bevel {angles[1]:.1f} degrees" if angles
                        else "    saw: 45 degree mitres on square boards, one board per step")
    text.append("Lengths are along the wall, tip to tip. Angles assume square corners: real ones rarely are, so test on scrap.")
    if design["measured"] != "exact":
        text.append("DO NOT CUT FROM THIS YET: the sizes are estimated. Tape every side, then set \"measured\" to \"exact\".")
    return "\n".join(text)
