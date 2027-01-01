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

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("step")
parser.add_argument("design", type=Path)
parser.add_argument("lava", type=Path)
parser.add_argument("--only")
parser.add_argument("--samples", type=int)
parser.add_argument("--width", type=int)
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
sys.path[:0] = [str(HERE), str(args.lava)]
import crown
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

def solid(name, verts, faces, mat):
    ob = kit.mesh(name, verts, faces, mat)
    b = bmesh.new()
    b.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)      # a bake needs every face to look outwards
    b.to_mesh(ob.data)
    b.free()
    ob.data.set_sharp_from_angle(angle=math.radians(25))      # curves stay smooth, edges and mitres stay crisp
    return ob


def boards(name, x0, y0, x1, y1, room, along):
    """A floor whose boards run along x or y. A colour without a direction is stone or tile."""
    floor = room.get("floor", "oak")
    along = along or (None if floor.startswith("#") else "x")
    mat = studio.planks(floor if floor.startswith("#") else studio.FLOORS.get(floor, studio.FLOORS["oak"])) if along else kit.stone(floor, 0.3)
    size = (x1 - x0, y1 - y0) if along != "y" else (y1 - y0, x1 - x0)
    ob = kit.box(name, (*size, 0.05), (0, 0, -0.05), mat, 0)
    ob.location, ob.rotation_euler = ((x0 + x1) / 2, (y0 + y1) / 2, 0), (0, 0, math.pi / 2 if along == "y" else 0)
    return ob


def beyond(p, room, design):
    """A plain lit space behind an open passage, so that nobody looks out into the void. It is made up."""
    w, d, h = room["size"]
    a, b, deep, high = p["from"] - 0.8, p["to"] + 0.8, 2.6, design["tray"]["walls"] if design.get("tray") else h
    paint, t = kit.paint(room.get("walls", "#ece7de")), 0.05

    def spot(along, out):
        return {"south": (along, -WALL - out), "north": (along, d + WALL + out), "west": (-WALL - out, along), "east": (w + WALL + out, along)}[p["wall"]]

    def block(a0, a1, o0, o1, z0, z1, mat):
        (xa, ya), (xb, yb) = spot(a0, o0), spot(a1, o1)
        return kit.box("beyond", (abs(xb - xa), abs(yb - ya), z1 - z0), ((xa + xb) / 2, (ya + yb) / 2, z0), mat, 0)

    (xa, ya), (xb, yb) = spot(a - t, 0), spot(b + t, deep + t)
    made = [boards("beyond floor", min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb), room, design.get("boards")),
            block(a - t, b + t, 0, deep + t, high, high + t, kit.paint("#f7f5f0")), block(a - t, a, 0, deep + t, 0, high, paint),
            block(b, b + t, 0, deep + t, 0, high, paint), block(a, b, deep, deep + t, 0, high, paint)]
    data = bpy.data.lights.new("Beyond", "AREA")
    data.shape, data.size, data.size_y, data.energy, data.color = "RECTANGLE", 1.6, 1.6, 150, (1, 0.96, 0.91)
    ob = bpy.data.objects.new("Beyond", data)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = (*spot((a + b) / 2, deep * 0.55), high - 0.02)
    return made


def shell(room, design):
    """floor-is-lava's shell, with open passages, the boards the right way round and, if there is one, the lower ceiling."""
    w, d, h = room["size"]
    passages = design.get("passages", [])
    parts = dict(studio.shell({**room, "openings": room.get("openings", []) + [{**p, "kind": "door"} for p in passages]}))
    bpy.context.view_layer.update()
    for p in passages:      # a passage was built as a door, which cuts the hole and the skirting: now take the door out
        made = parts[p["wall"].capitalize() + " wall"]
        for ob in list(made):
            mid = sum((v.co for v in ob.data.vertices), ob.data.vertices[0].co * 0) / len(ob.data.vertices)
            at = (ob.matrix_world @ mid)[0 if p["wall"] in ("south", "north") else 1]
            if p["from"] < at < p["to"] and mid.z < p["head"]:
                made.remove(ob)
                bpy.data.objects.remove(ob)
    for ob in parts["Floor"]:
        bpy.data.objects.remove(ob)
    parts["Floor"] = [boards("floor", -WALL, -WALL, w + WALL, d + WALL, room, design.get("boards"))]
    for i, p in enumerate(passages):
        parts[f"Beyond {i}"] = beyond(p, room, design)
    tray = design.get("tray")
    if tray:
        (x0, y0), (x1, y1) = tray["from"], tray["to"]
        o = WALL / 2       # reaches into the walls and the ceiling above, so no light gets round it
        ring = [(x, y, z) for z in (tray["walls"], h + 0.02) for a, b, c, e in ((-o, -o, w + o, d + o), (x0, y0, x1, y1)) for x, y in ((a, b), (c, b), (c, e), (a, e))]
        faces = []
        for i in range(4):
            j = (i + 1) % 4
            faces += [(i, j, 4 + j, 4 + i), (8 + i, 8 + j, 12 + j, 12 + i), (i, j, 8 + j, 8 + i), (4 + i, 4 + j, 12 + j, 12 + i)]
        ob = solid("Lower ceiling", ring, faces, kit.paint("#f7f5f0"))
        for f in ob.data.polygons:
            f.use_smooth = False
        parts["Lower ceiling"] = [ob]
    return list(parts.items())


def lamps(room, design):
    tray, h, made = design.get("tray"), room["size"][2], []
    for i, (x, y) in enumerate(design.get("lights", [])):
        raised = not tray or tray["from"][0] < x < tray["to"][0] and tray["from"][1] < y < tray["to"][1]
        z = h if raised else tray["walls"]
        made.append(kit.cylinder(f"Downlight {i}", 0.06, 0.004, (x, y, z - 0.004), kit.glow(strength=14), 0.001))
        data = bpy.data.lights.new(f"Downlight {i}", "SPOT")
        data.energy, data.color, data.shadow_soft_size = design.get("watts", 10) * 9, (1, 0.9, 0.77), 0.05      # LED watts to Blender's
        data.spot_size, data.spot_blend = math.radians(165), 1.0
        ob = bpy.data.objects.new(f"Downlight {i}", data)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = (x, y, z - 0.01)
    return [("Downlights", made)] if made else []


def crowns(option, room, design):
    """One object per crown, each with a light map that follows the moulding: a step 5 mm high still gets its own rows."""
    parts = []
    for run in option.get("runs", []):
        *rectangle, top = crown.loop(run["where"], design, room["size"])
        outline = crown.profile(run)
        verts, faces = crown.sweep(rectangle, outline, top)
        ob = solid(f"Crown {run['where']}", verts, faces, kit.paint(design.get("trim", "#f6f4ef"), 0.35))
        rows(ob, rectangle, outline, top)
        parts.append((f"Crown on the {run['where']}", [ob]))
    return parts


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
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for some in (bpy.data.materials, bpy.data.meshes, bpy.data.lights, bpy.data.worlds):
        for block in list(some):
            some.remove(block)
    parts = shell(data["room"], design)
    for p in data.get("pieces", []):
        made, low, high, _ = studio.build_piece(p, folder, studio.fit.base(p, data["pieces"]))
        wrong = studio.measure(p, low, high)
        if wrong:
            raise SystemExit("; ".join(wrong))
        parts.append((p["id"], made))
    parts += lamps(data["room"], design) + crowns(option, data["room"], design)
    studio.sunshine(data)
    return parts


# --- steps --------------------------------------------------------------------------------------------------------------

def metered(data, out):
    """A little over what the meter says: here the white ceiling is the subject."""
    return data["exposure"] if "exposure" in data else round(studio.expose(data, out) + 1.2, 2)


def pictures(options, data, design, folder, out):
    preview = args.step == "preview"
    shots, width = data.get("cameras", []), args.width or (600 if preview else 1800)
    if not shots:
        raise SystemExit("The room file has no cameras")
    height, samples = width * 3 // 4, args.samples or (48 if preview else 384)
    files = [f for f in (*HERE.glob("*.py"), args.lava / "studio.py", args.lava / "kit.py", *((folder / p["model"]) for p in data.get("pieces", []) if p.get("model")))]
    base = hashlib.sha256(b"".join(f.read_bytes() for f in sorted(files)) + repr((width, samples, data, {k: v for k, v in design.items() if k != "options"})).encode())
    note = out / "stills.json"
    done = json.loads(note.read_text()) if note.exists() else {}
    sheet, exposure, clock, count = np.zeros((len(options) * height, len(shots) * width, 4), np.float32), None, time.monotonic(), 0
    sheet[..., 3] = 1
    for i, option in enumerate(options):
        stamp = base.copy()
        stamp.update(repr((option, options[0])).encode())      # the first option sets the exposure for all
        stamp = stamp.hexdigest()[:16]
        todo = [s for s in shots if preview or done.get(f"{option['name']}-{s['name']}") != stamp or not (out / f"{option['name']}-{s['name']}.png").exists()]
        if not todo:
            continue
        if exposure is None:
            build(options[0], data, design, folder)
            studio.set_up(samples)
            exposure = metered(data, out)
        build(option, data, design, folder)
        studio.set_up(samples)
        studio.look(bpy.context.scene, exposure)
        for shot in todo:
            studio.camera(shot)
            path = out / (f"part-{i}.png" if preview else f"{option['name']}-{shot['name']}.png")
            studio.shoot(path, width, height)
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


def bake(name, ob, site, exposure):
    area = sum(f.area for f in ob.data.polygons)
    wide, tall = (2048, 1024) if name.startswith("Crown") else (1024, 1024) if name.startswith("Beyond") else (2048, 2048) if area > 1 else (256, 256)
    image = bpy.data.images.new(ob.name, wide, tall, float_buffer=True)
    nodes = []
    for mat in {m.name: m for m in ob.data.materials}.values():
        node = mat.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        mat.node_tree.nodes.active = node
        nodes.append((mat, node))
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.scene.render.bake.margin = 2 if name.startswith("Crown") else 8
    cycles = bpy.context.scene.cycles
    usual = cycles.samples
    cycles.samples = usual * 4 if name.startswith("Crown") else usual      # cleaning a noisy picture smears steps this small
    bpy.ops.object.bake(type="COMBINED", use_clear=True)
    cycles.samples = usual
    for mat, node in nodes:
        mat.node_tree.nodes.remove(node)
    studio.denoise(image, site / f"{ob.name}.jpg", exposure)
    bpy.data.images.remove(image)


def walk(options, data, design, folder, out):
    """Every option is baked whole, because a crown also changes the shadow on the wall below it."""
    site, clock, exposure, listed = out / "walk", time.monotonic(), None, []
    if not data.get("cameras"):
        raise SystemExit("The first camera is where the walk starts: add one")
    shutil.rmtree(site, ignore_errors=True)
    site.mkdir()
    for option in options:
        parts = build(option, data, design, folder)
        studio.set_up(args.samples or 128)
        if exposure is None:
            exposure = metered(data, out)
        for mat in bpy.data.materials:       # metal is all reflection, so without glossy light it would bake black
            for node in mat.node_tree.nodes if mat.node_tree else []:
                if node.type == "BSDF_PRINCIPLED":
                    node.inputs["Metallic"].default_value = 0
        b = bpy.context.scene.render.bake
        b.use_pass_glossy = False       # a baked shine would stay put while you walk past it
        home, obs = site / option["name"], []
        home.mkdir()
        for i, (name, some) in enumerate(parts):
            if name.startswith("Crown"):
                ob = some[0]
                ob.name = f"part-{i}"
            else:
                ob = studio.joined(f"part-{i}", [o for o in some if o.type == "MESH"])
            obs.append((name, ob))
        for name, ob in obs:
            bake(name, ob, home, exposure)
            print(f"baked {name}, {time.monotonic() - clock:.0f} s", flush=True)
        bpy.ops.object.select_all(action="DESELECT")
        for name, ob in obs:      # only now: until the last bake every surface still lights the others
            mat = bpy.data.materials.new(ob.name)
            ob.data.materials.clear()
            ob.data.materials.append(mat)
            ob.data.polygons.foreach_set("material_index", [0] * len(ob.data.polygons))
            ob.select_set(True)
        bpy.ops.export_scene.gltf(filepath=str(home / "room.glb"), export_format="GLB", use_selection=True, export_apply=True, export_yup=True)
        runs = [{"where": r["where"], "profile": r["profile"], "size": [round(v / crown.INCH, 3) for v in crown.size(crown.profile(r))],
                 "outline": [[round(a * 1000, 2), round(b * 1000, 2)] for a, b in crown.profile(r)]} for r in option.get("runs", [])]
        listed.append({"name": option["name"], "label": option.get("label", option["name"]), "runs": runs})
        say(f"{option['name']}: {len(obs)} parts baked, {time.monotonic() - clock:.0f} s so far")
    low = {p["id"]: studio.fit.base(p, data["pieces"]) for p in data.get("pieces", [])}
    blocks = [[*p["at"], *p["size"][:2], p.get("turn", 0)] for p in data.get("pieces", []) if p["size"][2] > studio.fit.FLAT and low[p["id"]] < 1.9 and p.get("on") != "wall"]
    start = data["cameras"][0]
    (site / "walk.json").write_text(json.dumps({"size": data["room"]["size"], "blocks": blocks, "from": start["from"], "to": start["to"], "options": listed}))
    shutil.copy(HERE / "viewer" / "index.html", site / "index.html")
    say(f"{sum(f.stat().st_size for f in site.rglob('*') if f.is_file()) / 1e6:.0f} MB. Show it with: hocus.py view {args.design}")


design, data = crown.load(args.design)
options = [o for o in design["options"] if args.only in (None, o["name"])]
where = args.design.parent
folder = (where / design.get("room", "room.json")).resolve().parent
(walk if args.step == "walk" else pictures)(options, data, design, folder, where / "out")
