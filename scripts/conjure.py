"""The Blender half of hocus.py. Every option is built, lit and exposed alike, so that only the crown differs."""

import argparse
import hashlib
import json
import math
import shutil
import sys
import time
import types
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("step")
parser.add_argument("design", type=Path)
parser.add_argument("lava", type=Path)
parser.add_argument("--only")
parser.add_argument("--samples", type=int)
parser.add_argument("--width", type=int)
parser.add_argument("--camera")
parser.add_argument("--size", type=int)
parser.add_argument("--time")
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
sys.path[:0] = [str(HERE), str(args.lava)]
import crown
import finish
import kit


def borrow(path):
    """floor-is-lava's studio as a module. It is written to be run, so its last line, which starts it, is left off."""
    text = path.read_text()
    body, found, rest = text.rpartition("\nmain()")
    if not found or rest.strip():
        raise SystemExit("This version of floor-is-lava is built differently: hocus-domus needs an update")
    module = types.ModuleType("studio")
    module.__file__ = str(path)
    exec(compile(body, str(path), "exec"), module.__dict__)
    return module


studio = borrow(args.lava / "studio.py")
WALL = studio.WALL


def say(*words):
    print("HOCUS:", *words, flush=True)


# --- building -----------------------------------------------------------------------------------------------------------

def boards(name, x0, y0, x1, y1, room, along):
    """Floorboards, or for a colour without a direction, stone or tile."""
    floor = room.get("floor", "oak")
    if not along and floor.startswith("#"):
        return [kit.box(name, (x1 - x0, y1 - y0, 0.05), ((x0 + x1) / 2, (y0 + y1) / 2, -0.05), kit.stone(floor, 0.3), 0)]
    return finish.floorboards(name, x0, y0, x1, y1, finish.OAK.get(floor, floor if floor.startswith("#") else finish.OAK["oak"]), along or "x")


def beyond(p, room, design):
    """A plain lit space behind an open passage, so that nobody looks out into the void. It is made up."""
    side = finish.Side(p["wall"], room["size"])
    a, b, deep, high, t = p["from"] - 0.8, p["to"] + 0.8, 2.6, design["tray"]["walls"] if design.get("tray") else room["size"][2], 0.05
    paint = finish.plaster(room.get("walls", "#ece7de"))

    def block(a0, a1, o0, o1, z0, z1, mat):
        return side.block("beyond", a0, a1, -WALL - o0, -WALL - o1, z0, z1, mat, 0)

    (xa, ya, _), (xb, yb, _) = side.at(a - t, -WALL, 0), side.at(b + t, -WALL - deep - t, 0)
    made = [*boards("beyond floor", min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb), room, design.get("boards")),
            block(a - t, b + t, 0, deep + t, high, high + t, finish.plaster(design.get("ceiling", finish.CEILING))), block(a - t, a, 0, deep + t, 0, high, paint),
            block(b, b + t, 0, deep + t, 0, high, paint), block(a, b, deep, deep + t, 0, high, paint)]
    data = bpy.data.lights.new("Beyond", "AREA")
    data.shape, data.size, data.size_y, data.energy, data.color = "RECTANGLE", 1.6, 1.6, 150 * p.get("light", 1), (1, 0.96, 0.91)
    finish.link("Beyond", data).location = side.at((a + b) / 2, -WALL - deep * 0.55, high - 0.02)
    return made


def shell(room, design):
    """Walls, floor, ceiling and joinery at the measured size, which is wall to wall: [objects]"""
    w, d, h = room["size"]
    passages, made = design.get("passages", []), []
    paint = finish.plaster(room.get("walls", "#ece7de"))
    for name in studio.fit.WALLS:
        side = finish.Side(name, room["size"])
        holes = sorted((o for o in [*room.get("openings", []), *({**p, "kind": "passage"} for p in passages)] if o["wall"] == name), key=lambda o: o["from"])
        made.append(finish.wall(side, holes, WALL, paint))
        gaps = []
        for o, shares in zip(holes, crown.casing_widths(holes, side.long)):
            wide = [0, 0]
            if o["kind"] == "door":
                made += finish.door(side, o, WALL)
            elif o["kind"] == "window":
                made += finish.window(side, o, WALL, design.get("blinds", False))
                finish.portal(side, o, WALL)
            if o["kind"] != "passage":
                if o["kind"] == "door" or design.get("window_casing", True):       # without one, the plaster runs into the window
                    made.append(finish.casing(side, o, shares))
                wide = [v * max(a for a, _ in crown.CASING) for v in shares]
            if o["kind"] != "window":
                gaps.append((o["from"] - wide[0], o["to"] + wide[1]))
        made += finish.skirting(side, gaps)
    made += boards("floor", 0, 0, w, d, room, design.get("boards"))
    for p in passages:       # the floor runs on through the opening
        side = finish.Side(p["wall"], room["size"])
        (xa, ya, _), (xb, yb, _) = side.at(p["from"], 0, 0), side.at(p["to"], -WALL, 0)
        made += boards("sill floor", min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb), room, design.get("boards")) + beyond(p, room, design)
    white = finish.plaster(design.get("ceiling", finish.CEILING))
    made.append(kit.box("ceiling", (w + 2 * WALL, d + 2 * WALL, 0.05), (w / 2, d / 2, h), white, 0))
    tray = design.get("tray")
    if tray:
        (x0, y0), (x1, y1) = tray["from"], tray["to"]
        o = WALL / 2       # reaches into the walls and the ceiling above, so no light gets round it
        ring = [(x, y, z) for z in (tray["walls"], h + 0.02) for a, b, c, e in ((-o, -o, w + o, d + o), (x0, y0, x1, y1)) for x, y in ((a, b), (c, b), (c, e), (a, e))]
        faces = []
        for i in range(4):
            j = (i + 1) % 4
            faces += [(i, j, 4 + j, 4 + i), (8 + i, 8 + j, 12 + j, 12 + i), (i, j, 8 + j, 8 + i), (4 + i, 4 + j, 12 + j, 12 + i)]
        ob = finish.solid("lower ceiling", ring, faces, white)
        for f in ob.data.polygons:
            f.use_smooth = False
        made.append(ob)
    return made


def lamps(room, design):
    tray, h, rings, discs = design.get("tray"), room["size"][2], [], []
    for i, (x, y) in enumerate(design.get("lights", [])):
        raised = not tray or tray["from"][0] < x < tray["to"][0] and tray["from"][1] < y < tray["to"][1]
        z = h if raised else tray["walls"]
        ring, disc = finish.downlight(f"Downlight {i}", x, y, z)
        rings.append(ring)
        discs.append(disc)
        data = bpy.data.lights.new(f"Downlight {i}", "SPOT")
        data.energy, data.color, data.shadow_soft_size = design.get("watts", 10) * 9, (1, 0.9, 0.77), 0.05      # LED watts to Blender's
        data.spot_size, data.spot_blend = math.radians(176), 0.35      # wide, so a raised ceiling throws its edge onto the walls, as real ones do
        ob = finish.link(f"Downlight {i}", data)
        ob.location, ob.visible_camera = (x, y, z - 0.01), False
    return rings, discs


PICTURE, NEAR = 2048, 3        # pixels each way of a crown's light picture; how many teeth to each side share their light


def crowns(option, room, design):
    """One object per crown, each with a light map that follows the moulding: a step 5 mm high still gets its own rows."""
    parts = {}
    for run in option.get("runs", []):
        *rectangle, top = crown.loop(run["where"], design, room["size"])
        outline = crown.eased(crown.profile(run))
        verts, faces = crown.sweep(rectangle, outline, top)
        ob = finish.solid(f"Crown {run['where']}", verts, faces, finish.joinery(design.get("trim", finish.TRIM), dirt=0, smudge=0, soften=0))
        rows(ob, rectangle, outline, top)
        parts[run["where"]] = ob
        cut = crown.PROFILES[run["profile"]].get("teeth")
        if cut:
            parts[f"{run['where']}-teeth"] = toothed(rectangle, cut, top, ob.data.materials[0])
    return parts


def toothed(rectangle, cut, top, mat):
    """Every tooth of a dentil moulding as one object, each with its own square in the light picture."""
    x0, y0, x1, y1 = rectangle
    starts = [((x0, y0), (1, 0), (0, 1)), ((x1, y0), (0, 1), (-1, 0)), ((x1, y1), (-1, 0), (0, -1)), ((x0, y1), (0, -1), (1, 0))]
    places, tile = crown.teeth(rectangle, cut), crown.tooth(cut)
    slots = [i + side * 3 * NEAR for i, (side, _) in enumerate(places)]         # empty squares keep the light of two walls apart
    cell = PICTURE // math.ceil(math.sqrt(slots[-1] + 1))
    verts, faces, uvs = [], [], []
    for slot, (side, far) in zip(slots, places):
        (x, y), (ax, ay), (ox, oy) = starts[side]
        row, column = divmod(slot, PICTURE // cell)
        for points, spots, (a, o, d) in tile:
            made = [Vector((x + ax * (far + p) + ox * out, y + ay * (far + p) + oy * out, top - down)) for p, out, down in points]
            uv = [((column + u / crown.TILE) * cell / PICTURE, (row + v / crown.TILE) * cell / PICTURE) for u, v in spots]
            if (made[1] - made[0]).cross(made[2] - made[1]).dot(Vector((ax * a + ox * o, ay * a + oy * o, -d))) < 0:
                made, uv = made[::-1], uv[::-1]
            faces.append(tuple(range(len(verts), len(verts) + len(made))))
            verts += made
            uvs += uv
    ob = finish.kit.mesh("Crown teeth", verts, faces, mat)
    ob.data.shade_flat()
    ob.data.uv_layers.new(name="Bake").uv.foreach_set("vector", [v for uv in uvs for v in uv])
    ob["cell"] = cell
    return ob


def rows(ob, rectangle, outline, top):
    x0, y0, x1, y1 = rectangle
    sizes = [math.dist(a, b) for a, b in zip(outline, outline[1:])]
    # Flat bands keep a little space from each other; neighbours on one curve share their edge.
    at, places = 0.0, []
    for i, s in enumerate(sizes):
        if i:
            (ax, ay), (bx, by) = ((q[0] - p[0], q[1] - p[1]) for p, q in zip(outline[i - 1:i + 1], outline[i:i + 2]))
            if abs(math.atan2(ax * by - ay * bx, ax * bx + ay * by)) > math.radians(25):
                at += 0.0012
        places.append((at, at + s))
        at += s
    tall, long = at, max(x1 - x0, y1 - y0)
    uv = ob.data.uv_layers.new(name="Bake").data
    n = len(outline)
    for f in ob.data.polygons:
        ids = [ob.data.loops[l].vertex_index for l in f.loop_indices]
        bands, sides = {v % n for v in ids}, {v // n for v in ids}
        k = min(bands) if max(bands) - min(bands) == 1 else None
        side = 3 if sides == {0, 3} else min(sides)
        for l, v in zip(f.loop_indices, ids):
            if k is None or k == 0:      # the faces against the wall and ceiling are never seen
                uv[l].uv = (0, 0)
                continue
            x, y, _ = ob.data.vertices[v].co
            along = (x - x0 if side in (0, 2) else y - y0) / long
            uv[l].uv = (0.002 + 0.996 * along, (side + 0.04 + 0.92 * places[k][v % n - k] / tall) / 4)


def build(option, data, design, folder):
    """{"room": [objects], "crowns": {place: object}, "glow", "glass", "metal": [objects], "switches": {light: [functions]}, "sky": colour}"""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for some in (bpy.data.materials, bpy.data.meshes, bpy.data.lights, bpy.data.worlds):
        for block in list(some):
            some.remove(block)
    made = shell(data["room"], design)
    for p in data.get("pieces", []):
        some, low, high, _ = studio.build_piece(p, folder, studio.fit.base(p, data["pieces"]))
        wrong = studio.measure(p, low, high)
        if wrong:
            raise SystemExit("; ".join(wrong))
        made += some
    rings, discs = lamps(data["room"], design)
    made += rings
    sun, (shine_sky, colour) = data.get("sun", {}), finish.sky()
    switches = {"sun": [], "sky": [shine_sky], "ceiling": [], "rooms": []}
    if sun.get("height", 35) > 0:
        finish.leafy_sun(sun.get("azimuth", 135), sun.get("height", 35))
    for ob in bpy.context.scene.objects:
        if ob.type == "LIGHT" and not ob.data.cycles.is_portal:
            switches["sun" if ob.name == "Sun" else "rooms" if ob.name.startswith("Beyond") else "ceiling"].append(finish.lamp(ob.data))
    for mat in bpy.data.materials:
        if any(n.type == "BSDF_PRINCIPLED" and n.inputs["Emission Strength"].default_value > 0 and max(n.inputs["Emission Color"].default_value[:3]) > 0
               for n in (mat.node_tree.nodes if mat.node_tree else [])):
            switches["ceiling"].append(finish.lit(mat))
    bpy.context.view_layer.update()
    named = lambda name: [o for o in made if o.name.split(".")[0] == name]
    panes, knobs = named("pane"), named("handle")
    return {"room": [o for o in made if o.type == "MESH" and o not in panes and o not in knobs], "crowns": crowns(option, data["room"], design),
            "glow": discs, "glass": panes, "metal": knobs, "switches": switches, "sky": colour}


def shine(switches, strengths):
    """Set every light. One that is not named goes out."""
    for name, turns in switches.items():
        for turn in turns:
            turn(strengths.get(name, (0, 0, 0)))


# --- steps --------------------------------------------------------------------------------------------------------------

def film(exposure=0.0):
    """The Khronos PBR Neutral curve instead of floor-is-lava's AgX, which turns beige paint pink. Here paint has to look like the paint."""
    view = bpy.context.scene.view_settings
    view.view_transform, view.look, view.exposure = "Khronos PBR Neutral", "None", exposure
    kind = bpy.context.scene.render.image_settings
    kind.file_format = "PNG"
    kind.color_depth = "8"       # metering leaves it at 16 bits, which Blender reads back as linear light and darkens the sheet


def metered(switches, data, out):
    """(exposure, {time of day: {light: strength}}), set once as a camera would be, in the first option and by morning light.
    The exposure is a little over what the meter says: here a light ceiling is the subject."""
    white = finish.white_card(data["room"]["size"], switches, studio, out)
    times = {t: crown.strengths(t, white[t]) for t in crown.TIMES}
    shine(switches, times["morning"])
    return data["exposure"] if "exposure" in data else round(studio.expose(data, out) + 0.2, 2), times


def pictures(options, data, design, folder, out):
    preview = args.step == "preview"
    shots, width = data.get("cameras", []), args.width or (600 if preview else 1800)
    if not shots:
        raise SystemExit("The room file has no cameras")
    height, samples = width * 3 // 4, args.samples or (48 if preview else 384)
    files = [f for f in (*HERE.glob("*.py"), HERE / "textures.json", args.lava / "studio.py", args.lava / "kit.py", *((folder / p["model"]) for p in data.get("pieces", []) if p.get("model")))]
    base = hashlib.sha256(b"".join(f.read_bytes() for f in sorted(files)) + repr((width, samples, args.time, data, {k: v for k, v in design.items() if k != "options"})).encode())
    note = out / "stills.json"
    done = json.loads(note.read_text()) if note.exists() else {}
    sheet, exposure, clock, count = np.zeros((len(options) * height, len(shots) * width, 4), np.float32), None, time.monotonic(), 0
    sheet[..., 3] = 1
    shots = [s for s in shots if args.camera in (None, s["name"])]      # the meter still looks through all of them
    sheet = sheet[:, :len(shots) * width]
    for i, option in enumerate(options):
        stamp = base.copy()
        stamp.update(repr((option, options[0])).encode())      # the first option sets the exposure for all
        stamp = stamp.hexdigest()[:16]
        todo = [s for s in shots if preview or done.get(f"{option['name']}-{s['name']}") != stamp or not (out / f"{option['name']}-{s['name']}.png").exists()]
        if not todo:
            continue
        if exposure is None:
            first = build(options[0], data, design, folder)
            studio.set_up(samples)
            exposure, times = metered(first["switches"], data, out)
        switches = build(option, data, design, folder)["switches"]
        studio.set_up(samples)
        for shot in todo:
            # A camera may have its own hour, exposure and white balance, as long as every option gets the same.
            white = shot.get("white", [1, 1, 1])
            shine(switches, {light: [v * w for v, w in zip(rgb, white)] for light, rgb in times[args.time or shot.get("time", "morning")].items()})
            film(exposure + shot.get("expose", 0))
            if shot.get("fine"):
                bpy.context.scene.cycles.adaptive_threshold, bpy.context.scene.cycles.filter_width = 0.006, 1.0
            eye = studio.camera(shot)
            if "blur" in shot and not preview:       # an f-number: what the camera looks at is sharp, the rest softens
                eye.data.dof.use_dof, eye.data.dof.focus_distance, eye.data.dof.aperture_fstop = True, math.dist(shot["from"], shot["to"]), shot["blur"]
            path = out / (f"part-{i}.png" if preview else f"{option['name']}-{shot['name']}.png")
            studio.shoot(path, width, height)
            if shot.get("fine") and not preview:
                finish.crisp(path)
            count += 1
            if preview:
                image, j = bpy.data.images.load(str(path)), shots.index(shot)
                y = (len(options) - 1 - i) * height
                sheet[y:y + height, j * width:(j + 1) * width] = studio.pixels(image)
                bpy.data.images.remove(image)
                path.unlink()
            else:
                done[f"{option['name']}-{shot['name']}"] = stamp
                note.write_text(json.dumps(done, indent=1))
    if preview:
        image = bpy.data.images.new("sheet", len(shots) * width, len(options) * height)
        image.pixels.foreach_set(sheet.ravel())
        image.filepath_raw, image.file_format = str(out / "preview.png"), "PNG"
        image.save()
    say(f"{count} pictures in {time.monotonic() - clock:.0f} s, exposure {exposure}: {out / 'preview.png' if preview else out}" if count else f"Every picture is up to date in {out}")


def share(ob):
    """How much of its true size a surface gets in the pictures: less where nobody can come close."""
    return 0.02 if "below" in ob.name else 0.35 if ob.name.startswith("beyond") else 0.5 if ob.name.startswith("slat") else 1


def one_mesh(name, obs):
    """Joined, with the scans' own UVs kept. Faces remember their share of the picture, and that the sides of a floorboard are never seen."""
    bpy.ops.object.select_all(action="DESELECT")
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.convert(target="MESH")
    for ob in obs:
        uvs = ob.data.uv_layers
        if not uvs:
            uvs.new(name="UVMap")
        first = next((u for u in uvs if u.active_render), uvs[0])
        first.name = "UVMap"
        part, board = share(ob), "floor" in ob.name and "below" not in ob.name
        mark = ob.data.attributes.new("share", "FLOAT", "FACE")
        mark.data.foreach_set("value", [0 if board and f.normal.z < 0.5 else part for f in ob.data.polygons])
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return ob


def unwrap(ob, size):
    """Lay every face that can be seen from the room into one picture. """
    data = ob.data
    shares = np.empty(len(data.polygons), np.float32)
    data.attributes["share"].data.foreach_get("value", shares)
    seen = ~finish.turned_away(ob, size) & (shares > 0)
    data.uv_layers["UVMap"].active_render = True
    data.uv_layers.active = data.uv_layers.new(name="Bake")
    data.polygons.foreach_set("select", seen)
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.001)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    uv, loops = np.empty(len(data.loops) * 2, np.float32), np.empty(len(data.polygons), int)
    data.uv_layers["Bake"].uv.foreach_get("vector", uv)
    data.polygons.foreach_get("loop_total", loops)
    uv = uv.reshape(-1, 2) * np.repeat(shares, loops)[:, None]
    uv[np.repeat(~seen, loops)] = -9       # out of the picture, so nothing is baked for them
    data.uv_layers["Bake"].uv.foreach_set("vector", uv.ravel())
    data.polygons.foreach_set("select", seen)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=0.0015, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    return seen


def light_maps(ob, wide, tall, samples, switches, home, name, reach=0, plaster=None, cell=0):
    """One picture for each light, as [range for red, green and blue]. Every other light is off meanwhile. With a `reach` it is a
    moulding, smoothed along its length only. `plaster` marks the pixels that are plain wall. With a `cell` it is a row of teeth, `reach` is counted in teeth."""
    taken = []
    for light in crown.LIGHTS:
        shine(switches, {light: (1, 1, 1)})
        taken.append(finish.bake(ob, wide, tall, "DIFFUSE", samples * (2 if light == "sky" else 1), {"DIRECT", "INDIRECT"}))
        print(f"baked {home.name} {name} {light}", flush=True)
    shine(switches, {light: (1, 1, 1) for light in crown.LIGHTS})
    filled = taken[0][1]
    buried = filled & (sum(light.max(axis=2) for light, _ in taken) < 2e-3)      # under a moulding: nothing sees out from here
    good = filled & ~finish.grown(buried)
    if not good.any():
        raise SystemExit(f"No light reaches {name}")
    scales = []
    for light, (raw, _) in zip(crown.LIGHTS, taken):
        smooth, lit = finish.between(raw, good, reach, cell) if cell else finish.along(raw, good, reach) if reach else (raw, good)
        clean = finish.spread(smooth, lit) if reach else finish.cleaned(finish.spread(smooth, lit))
        if reach:
            clean = finish.settled(clean, np.ones(clean.shape[:2], bool), 2, 0, 0.02, (0,))       # across the steps, but never over an edge
        elif plaster is not None:
            clean = finish.settled(clean, plaster)
        scales.append(finish.store(clean, home / f"{name}-{light}.webp"))
    return scales


def surface(ob, size, home, name):
    """Its own colour and how rough it is, without any light."""
    wide, tall = size
    for kind, parts, file in (("DIFFUSE", {"COLOR"}, "colour"), ("ROUGHNESS", set(), "rough")):
        raw, good = finish.bake(ob, wide, tall, kind, 12, parts)
        raw = finish.spread(raw, good)
        if file == "colour":
            raw = np.where(raw <= 0.0031308, raw * 12.92, 1.055 * np.maximum(raw, 1e-9) ** (1 / 2.4) - 0.055)
        finish.save(raw, home / f"{name}-{file}.webp", 90)
    return raw[..., 0]


def export(path, named):
    """{name: object} as one file, without materials: the page paints them from the pictures."""
    bpy.ops.object.select_all(action="DESELECT")
    for name, (ob, seen) in named.items():
        ob.name, mat = name, bpy.data.materials.new(name)
        ob.data.materials.clear()
        ob.data.materials.append(mat)
        ob.data.polygons.foreach_set("material_index", [0] * len(ob.data.polygons))
        for uv in [u.name for u in ob.data.uv_layers if u.name != "Bake"]:
            ob.data.uv_layers.remove(ob.data.uv_layers[uv])
        if seen is not None and not seen.all():
            b = bmesh.new()
            b.from_mesh(ob.data)
            b.faces.ensure_lookup_table()
            bmesh.ops.delete(b, geom=[b.faces[i] for i in np.flatnonzero(~seen)], context="FACES")
            b.to_mesh(ob.data)
            b.free()
        ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_apply=True, export_yup=True)


def walk(options, data, design, folder, out):
    """Every option is baked whole, because a crown also changes the shadow on the wall below it, and every light by itself,
    so that the page can switch them. The room's own shape and colours are the same in all options and are kept once."""
    site, clock, exposure, listed, layout = out / "walk", time.monotonic(), None, [], None
    if not data.get("cameras"):
        raise SystemExit("The first camera is where the walk starts: add one")
    if len(options) * len(crown.LIGHTS) > 32:
        raise SystemExit("At most 8 options fit in one page")
    side, samples = args.size or (3072 if len(options) < 3 else 2048), args.samples or 64
    new = out / "walk-new"       # the page that is there now stays until this one is finished
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    for option in options:
        parts = build(option, data, design, folder)
        studio.set_up(samples)
        if exposure is None:
            exposure, times = metered(parts["switches"], data, out)
        bpy.context.scene.cycles.use_adaptive_sampling = False
        home = new / option["name"]
        home.mkdir()
        solids = {m for o in parts["room"] for m in o.data.materials}
        for mat in solids:       # metal is all reflection, so as a matt colour it would bake black
            for node in mat.node_tree.nodes if mat.node_tree else []:
                if node.type == "BSDF_PRINCIPLED":
                    node.inputs["Metallic"].default_value = 0
        for ob in parts["glass"]:       # the page reflects the room in it; a bake would only see dark lines
            ob.hide_render = True
        for mat in solids:       # the relief of plaster is finer than a pixel here: it would bake as speckle
            if mat.name.startswith("Plaster"):
                for node in [n for n in mat.node_tree.nodes if n.type == "BUMP"]:
                    node.inputs["Strength"].default_value = 0
        whole = one_mesh("room", parts["room"])
        shape = np.array([v.co for v in whole.data.vertices])
        if layout is None:
            seen = unwrap(whole, data["room"]["size"])
            uv = np.empty(len(whole.data.loops) * 2, np.float32)
            whole.data.uv_layers["Bake"].uv.foreach_get("vector", uv)
            layout = (shape, uv, seen)
            rough = surface(whole, (4096, 4096), new, "room")
            near = (np.arange(side) + 0.5) * 4096 // side
            plaster = rough[np.ix_(near.astype(int), near.astype(int))] > 0.6       # joinery, boards and metal are all smoother
        else:
            if shape.shape != layout[0].shape or not np.allclose(shape, layout[0], atol=1e-5):
                raise SystemExit("The room came out differently the second time, so its pictures cannot be shared")
            whole.data.uv_layers["UVMap"].active_render = True
            whole.data.uv_layers.active = whole.data.uv_layers.new(name="Bake")
            whole.data.uv_layers["Bake"].uv.foreach_set("vector", layout[1])
        note = {"name": option["name"], "label": option.get("label", option["name"]), "lights": light_maps(whole, side, side, samples, parts["switches"], home, "room", plaster=plaster), "crowns": {}}
        for where, ob in parts["crowns"].items():
            cell = ob.get("cell", 0)
            surface(ob, (PICTURE, PICTURE), home, where)       # across the moulding a pixel is about a sixth of a millimetre
            note["crowns"][where] = light_maps(ob, PICTURE, PICTURE, samples * 4, parts["switches"], home, where, reach=NEAR if cell else 14, cell=cell)
        if parts["crowns"]:
            export(home / "crown.glb", {where: (ob, None) for where, ob in parts["crowns"].items()})
        if option is options[0]:
            loose = {name: (one_mesh(name, parts[name]), None) for name in ("glow", "glass", "metal") if parts[name]}
            export(new / "room.glb", {"room": (whole, layout[2]), **loose})
        note["runs"] = crown.notes(option, design, data["room"]["size"])
        listed.append(note)
        say(f"{option['name']}: baked, {time.monotonic() - clock:.0f} s so far")
    low = {p["id"]: studio.fit.base(p, data["pieces"]) for p in data.get("pieces", [])}
    blocks = [[*p["at"], *p["size"][:2], p.get("turn", 0)] for p in data.get("pieces", []) if p["size"][2] > studio.fit.FLAT and low[p["id"]] < 1.9 and p.get("on") != "wall"]
    start, close = data["cameras"][0], next((s for s in data["cameras"] if s["name"] == "close"), None)
    (new / "walk.json").write_text(json.dumps({"size": data["room"]["size"], "section": crown.section(design, data), "blocks": blocks, "from": start["from"], "to": start["to"], "exposure": exposure, "sky": parts["sky"],
                                               "lights": crown.LIGHTS, "times": times, "lamps": bool(design.get("lights")), "close": close, "options": listed}))
    shutil.copy(HERE / "viewer" / "index.html", new / "index.html")
    shutil.rmtree(site, ignore_errors=True)
    new.rename(site)
    say(f"{sum(f.stat().st_size for f in site.rglob('*') if f.is_file()) / 1e6:.0f} MB. Show it with: hocus.py view {args.design}")


design, data = crown.load(args.design)
options = [o for o in design["options"] if args.only in (None, o["name"])]
where = args.design.parent
folder = (where / design.get("room", "room.json")).resolve().parent
(walk if args.step == "walk" else pictures)(options, data, design, folder, where / "out")
