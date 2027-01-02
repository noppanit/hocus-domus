"""Surfaces, joinery and daylight for conjure.py: scanned plaster and oak, worn paint, panelled doors, a photographed sky,
a sun that comes through trees, and the baking of each light by itself. Runs inside Blender.

The scans are public ones from Poly Haven (CC0). Their colour is divided out, so a colour in the room file stays the average.
"""

import hashlib
import json
import math
import os
import random
import tempfile
import urllib.request
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import crown
import kit

PINS = json.loads((Path(__file__).resolve().parent / "textures.json").read_text())
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "hocus-domus"
ROWS = 9            # boards side by side in the floor scan
OAK = {"oak": "#a88a66", "walnut": "#5b3a24", "pale": "#c9ab84"}
CEILING, TRIM = "#f7f5f0", "#eeece7"      # good white paint sends back about 85 % of the light, never more


# --- scans --------------------------------------------------------------------------------------------------------------

def fetch(name, kind):
    """A pinned file, downloaded once and always checked."""
    url, md5 = PINS[name]["files"][kind]
    path = CACHE / url.rsplit("/", 1)[1]
    if not path.is_file():
        CACHE.mkdir(parents=True, exist_ok=True)
        print("downloading", path.name, flush=True)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "texture-fetch"}), timeout=300) as reply:
                content = reply.read()
        except OSError as e:
            raise SystemExit(f"{path.name} could not be downloaded ({e}). Put it into {CACHE} by hand: {url}")
        if hashlib.md5(content).hexdigest() != md5:
            raise SystemExit(f"{url} is not the file it used to be")
        part = path.with_suffix(f".{os.getpid()}.part")
        part.write_bytes(content)
        part.replace(path)
    elif hashlib.md5(path.read_bytes()).hexdigest() != md5:
        raise SystemExit(f"{path} is damaged. Delete it to download it again")
    return path


def pixels(image):
    data = np.empty(image.size[0] * image.size[1] * 4, np.float32)
    image.pixels.foreach_get(data)
    return data.reshape(image.size[1], image.size[0], 4)


def scan(name, kind):
    image = bpy.data.images.load(str(fetch(name, kind)), check_existing=True)
    if "mean" not in image:
        if kind != "Diffuse":
            image.colorspace_settings.name = "Non-Color"
        few = pixels(image)[::8, ::8, :3]
        if kind == "Diffuse":       # shaders see linear light, pixels here are as stored
            few = np.where(few <= 0.04045, few / 12.92, ((few + 0.055) / 1.055) ** 2.4)
        image["mean"] = [float(v) for v in few.mean((0, 1))]
    return image


def board_scan(kind):
    """The floor scan with each board rolled along its length, so that its one end joint lies on the picture's edge."""
    name = "Boards " + kind
    image = bpy.data.images.get(name)
    if image:
        return image
    ends, source = pixels(scan("boards", "Displacement"))[..., 0], scan("boards", kind)
    px = pixels(source).copy()
    n = px.shape[0]
    for i in range(ROWS):
        a, b = round(i * n / ROWS), round((i + 1) * n / ROWS)
        inner = ends[:, a + n // 80:b - n // 80].mean(1)
        wide = np.convolve(np.pad(inner, n // 32, "wrap"), np.ones(n // 16 + 1) / (n // 16 + 1), "valid")[:n]
        px[:, a:b] = np.roll(px[:, a:b], -int(np.argmin(inner - wide)), 0)      # the joint is the lowest narrow line
    image = bpy.data.images.new(name, n, n, alpha=False)
    if kind != "Diffuse":
        image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(px.ravel())
    image["mean"] = list(source["mean"])
    image.pack()
    return image


# --- materials ----------------------------------------------------------------------------------------------------------

class Nodes:
    """Shorthand that keeps the shaders below readable."""

    def __init__(self, mat):
        self.tree = mat.node_tree
        self.bsdf = next(n for n in self.tree.nodes if n.type == "BSDF_PRINCIPLED")

    def new(self, kind, **settings):
        node = self.tree.nodes.new("ShaderNode" + kind)
        for key, value in settings.items():
            setattr(node, key, value)
        return node

    def link(self, a, b):
        self.tree.links.new(a, b)

    def feed(self, node, *values):
        for socket, value in zip(node.inputs, values):
            if isinstance(value, (int, float)):
                socket.default_value = value
            elif isinstance(value, tuple):
                socket.default_value = (*value, 1) if len(socket.default_value) == 4 else value
            else:
                self.link(value, socket)
        return node.outputs[0]

    def math(self, op, a, b=0.0, clamp=False):
        return self.feed(self.new("Math", operation=op, use_clamp=clamp), a, b)

    def blend(self, share, a, b, how="MIX"):
        return self.feed(self.new("MixRGB", blend_type=how), share, a, b)

    def position(self):
        return self.new("NewGeometry").outputs["Position"]      # survives the joining before a bake; object coordinates do not

    def noise(self, scale, detail=3.0):
        node = self.new("TexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value = scale, detail
        self.link(self.position(), node.inputs["Vector"])
        return node.outputs["Fac"]

    def now(self, name):
        """What feeds a shader input, or its plain value."""
        socket = self.bsdf.inputs[name]
        if socket.is_linked:
            return socket.links[0].from_socket
        return socket.default_value if isinstance(socket.default_value, float) else tuple(socket.default_value)[:3]

    def set(self, name, value):
        self.link(value, self.bsdf.inputs[name])


def plain(name, colour, rough):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    n = Nodes(mat)
    n.bsdf.inputs["Base Color"].default_value, n.bsdf.inputs["Roughness"].default_value = kit.rgb(colour), rough
    return mat


def scanned(mat, name, colour, *, relief, rough, contrast=1.0, mottle=0.05, boards=False, tone=1.0):
    """A scan's grain, relief and uneven gloss in the colour that was asked for. `relief` is its height in metres."""
    n, metres = Nodes(mat), PINS[name]["metres"]
    images = {kind: (board_scan(kind) if boards else scan(name, kind)) for kind in ("Diffuse", "Rough", "Displacement")}
    if boards:
        spots = [n.new("UVMap", uv_map="UVMap").outputs[0]]
    else:       # two copies at unrelated places, swapped by soft patches, so the scan never shows as a grid
        spots = []
        for offset in ((0, 0, 0), (0.371, 0.619, 0.173)):
            place = n.new("Mapping")
            place.inputs["Scale"].default_value, place.inputs["Location"].default_value = (1 / metres,) * 3, offset
            n.link(n.position(), place.inputs["Vector"])
            spots.append(place.outputs[0])
        patch = n.math("MULTIPLY", n.math("SUBTRACT", n.noise(3.1 / metres, 2), 0.47), 14, clamp=True)

    def sample(kind):
        found = []
        for spot in spots:
            tex = n.new("TexImage", image=images[kind])
            if not boards:
                tex.projection, tex.projection_blend = "BOX", 0.25
            n.link(spot, tex.inputs["Vector"])
            found.append(tex.outputs["Color"])
        return found[0] if boards else n.blend(patch, *found)

    mean, want = tuple(images["Diffuse"]["mean"]), tuple(v * tone for v in kit.rgb(colour)[:3])
    look = n.blend(1.0, sample("Diffuse"), tuple(1 / max(m, 1e-4) for m in mean), "MULTIPLY")       # 1 on average
    look = n.blend(1.0, n.feed(n.new("Gamma"), look, contrast), want, "MULTIPLY")
    shade = n.new("MapRange")       # slow unevenness from sun and hands, never a visible pattern
    n.feed(shade, n.noise(6, 4), 0.3, 0.7, 1 - mottle, 1 + mottle)
    n.set("Base Color", n.blend(1.0, look, shade.outputs[0], "MULTIPLY"))
    n.set("Roughness", n.math("ADD", sample("Rough"), rough - images["Rough"]["mean"][0], clamp=True))
    bump = n.new("Bump")
    bump.inputs["Distance"].default_value = relief
    n.link(sample("Displacement"), bump.inputs["Height"])
    n.set("Normal", bump.outputs["Normal"])
    return mat


def worn(mat, *, dirt=0.0, smudge=0.0, soften=0.0):
    """Dust in corners, hand marks in the gloss, and edges that are not knife sharp. Kept low: a home, not a ruin."""
    n = Nodes(mat)
    if dirt:
        ao = n.new("AmbientOcclusion", samples=8)
        ao.inputs["Distance"].default_value = 0.05
        corner = n.math("SUBTRACT", 1.0, ao.outputs["AO"], clamp=True)
        amount = n.math("MULTIPLY", n.math("MULTIPLY", corner, n.noise(38, 5)), dirt * 2, clamp=True)
        n.set("Base Color", n.blend(amount, n.now("Base Color"), (0.10, 0.082, 0.062)))
        n.set("Roughness", n.math("ADD", n.now("Roughness"), n.math("MULTIPLY", amount, 0.4), clamp=True))
    if smudge:
        marks = n.math("MULTIPLY", n.math("SUBTRACT", n.noise(9, 7), 0.5), smudge * 2)
        n.set("Roughness", n.math("ADD", n.now("Roughness"), marks, clamp=True))
    if soften:
        edge = n.new("Bevel", samples=6)
        edge.inputs["Radius"].default_value = soften
        n.set("Normal", edge.outputs[0])
    return mat


def made(name, make):
    """One material for everything that shares a look."""
    return bpy.data.materials.get(name) or make(name)


def quick(mat, colour, rough):
    """What a ray meets after its first bounce is plain paint of the same colour. Nobody can see the difference, and it is far faster."""
    n = Nodes(mat)
    end = next(x for x in n.tree.nodes if x.type == "OUTPUT_MATERIAL")
    simple, mix, path = n.new("BsdfDiffuse"), n.new("MixShader"), n.new("LightPath")
    simple.inputs["Color"].default_value, simple.inputs["Roughness"].default_value = colour, rough
    n.feed(mix, n.math("GREATER_THAN", path.outputs["Ray Depth"], 0.5), n.bsdf.outputs[0], simple.outputs[0])
    n.link(mix.outputs[0], end.inputs["Surface"])
    return mat


def plaster(colour):
    """Painted in one even colour: only a third of the scan's stains show, but all of its relief."""
    return made("Plaster " + colour, lambda name: quick(scanned(plain(name, colour, 0.88), "plaster", colour, relief=0.003, rough=0.88, contrast=0.3, mottle=0.015), kit.rgb(colour), 0.9))


def joinery(colour=TRIM, dirt=0.15, smudge=0.12, soften=0.0012):
    return made(f"Joinery {colour} {dirt} {smudge} {soften}", lambda name: quick(worn(plain(name, colour, 0.4), dirt=dirt, smudge=smudge, soften=soften), kit.rgb(colour), 0.5))


def oak(colour, i):
    """Seven shades of one colour, so that neighbouring boards differ."""
    tone = 0.9 + i * 0.033
    return made(f"Oak {colour} {i}", lambda name: quick(worn(scanned(plain(name, colour, 0.27), "boards", colour, relief=0.0012, rough=0.27, contrast=1.7,
                                                               mottle=0.04, boards=True, tone=tone), dirt=0.2, smudge=0.10), (*(v * tone for v in kit.rgb(colour)[:3]), 1), 0.5))


def glass():
    """Clear to light, with a faint reflection. Glass that bends light would stop the sun in Cycles, and a pane barely does."""
    def make(name):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        t = mat.node_tree
        t.nodes.clear()
        new = lambda kind: t.nodes.new("ShaderNode" + kind)
        clear, shine, fresnel, mix, side, front, share, end = map(new, ("BsdfTransparent", "BsdfGlossy", "Fresnel", "MixShader", "NewGeometry", "Math", "Math", "OutputMaterial"))
        shine.inputs["Roughness"].default_value, fresnel.inputs["IOR"].default_value = 0.02, 1.52
        front.operation, front.inputs[0].default_value, share.operation = "SUBTRACT", 1, "MULTIPLY"      # only the room side, or the back would be a mirror
        for a, b in ((side.outputs["Backfacing"], front.inputs[1]), (fresnel.outputs[0], share.inputs[0]), (front.outputs[0], share.inputs[1]), (share.outputs[0], mix.inputs[0]),
                     (clear.outputs[0], mix.inputs[1]), (shine.outputs[0], mix.inputs[2]), (mix.outputs[0], end.inputs[0])):
            t.links.new(a, b)
        return mat
    return made("Window glass", make)


# --- shapes -------------------------------------------------------------------------------------------------------------

def solid(name, verts, faces, mat, sharp=25):
    ob = kit.mesh(name, verts, faces, mat)
    b = bmesh.new()
    b.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)      # a bake needs every face to look outwards
    b.to_mesh(ob.data)
    b.free()
    ob.data.set_sharp_from_angle(angle=math.radians(sharp))      # curves stay smooth, edges and mitres stay crisp
    return ob


def ribbon(name, rings, mat, closed=False):
    """A moulding: the same outline at every corner of its path."""
    n, count = len(rings[0]), len(rings)
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) % count * n + (k + 1) % n, (i + 1) % count * n + k) for i in range(count if closed else count - 1) for k in range(n)]
    if not closed:
        faces += [tuple(range(n)), tuple(range((count - 1) * n, count * n))]
    return solid(name, [p for ring in rings for p in ring], faces, mat)


class Side:
    """One wall: `at(along, out, up)` is a point measured along it, out into the room, and up."""

    def __init__(self, wall, size):
        self.wall, (self.w, self.d, self.h) = wall, size
        self.long = self.w if wall in ("south", "north") else self.d

    def at(self, a, o, z):
        return {"south": (a, o, z), "north": (a, self.d - o, z), "west": (o, a, z), "east": (self.w - o, a, z)}[self.wall]

    def block(self, name, a0, a1, o0, o1, z0, z1, mat, bevel=0.002):
        (x0, y0, _), (x1, y1, _) = self.at(a0, o0, 0), self.at(a1, o1, 0)
        return kit.box(name, (abs(x1 - x0), abs(y1 - y0), z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, z0), mat, bevel)


def wall(side, holes, thick, mat):
    """One wall as a single skin with real holes, so that light falls across it without a seam."""
    over = thick if side.wall in ("south", "north") else 0       # two walls cover the corners
    xs = sorted({-over, 0.0, side.long, side.long + over, *(v for o in holes for v in (o["from"], o["to"]))})
    zs = sorted({0.0, side.h, *(v for o in holes for v in (o.get("sill", 0.0), o["head"]))})
    full = lambda i, k: 0 <= i < len(xs) - 1 and 0 <= k < len(zs) - 1 and not any(
        o["from"] < (xs[i] + xs[i + 1]) / 2 < o["to"] and o.get("sill", 0) < (zs[k] + zs[k + 1]) / 2 < o["head"] for o in holes)
    verts, ids, faces = [], {}, []

    def v(i, k, back):
        if (i, k, back) not in ids:
            ids[i, k, back] = len(verts)
            verts.append(side.at(xs[i], -thick * back, zs[k]))
        return ids[i, k, back]

    for i in range(len(xs) - 1):
        for k in range(len(zs) - 1):
            if not full(i, k):
                continue
            faces += [tuple(v(a, b, back) for a, b in ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))) for back in (0, 1)]
            for (di, dk), ((a, b), (c, e)) in (((-1, 0), ((i, k), (i, k + 1))), ((1, 0), ((i + 1, k), (i + 1, k + 1))), ((0, -1), ((i, k), (i + 1, k))), ((0, 1), ((i, k + 1), (i + 1, k + 1)))):
                if not full(i + di, k + dk):
                    faces.append((v(a, b, 0), v(c, e, 0), v(c, e, 1), v(a, b, 1)))
    return solid(side.wall, verts, faces, mat)


def door(side, o, thick):
    """A closed six-panel door, set back into the wall, with a lever."""
    mat, lining, a0, a1, top = joinery(), 0.02, o["from"] + 0.023, o["to"] - 0.023, o["head"] - 0.023
    back, low, face = -0.062, -0.030, -0.020
    parts = [side.block("threshold", o["from"], o["to"], -thick, -0.004, 0, 0.012, mat, 0.003), side.block("door", a0, a1, back, low, 0.008, top, mat, 0)]
    stile, z, wide = crown.DOOR["stile"], 0.014, a1 - a0
    panels = crown.door_panels(wide, top - z)
    for x in (a0, a0 + (wide - stile) / 2, a1 - stile):
        parts.append(side.block("stile", x, x + stile, low - 0.002, face, z, top, mat, 0.003))
    marks = [z] + [z + v for p in panels[::2] for v in (p[1], p[3])] + [top]
    for z0, z1 in zip(marks[::2], marks[1::2]):
        for x0, x1 in ((a0 + stile, a0 + (wide - stile) / 2), (a0 + (wide + stile) / 2, a1 - stile)):
            parts.append(side.block("rail", x0, x1, low - 0.002, face, z0, z1, mat, 0.003))
    for x0, z0, x1, z1 in panels:       # raised in the middle
        ring = lambda inset, out: [side.at(a0 + x, out, z + up) for x, up in ((x0 + inset, z0 + inset), (x1 - inset, z0 + inset), (x1 - inset, z1 - inset), (x0 + inset, z1 - inset))]
        parts.append(ribbon("panel", [ring(0.014, low - 0.002), ring(0.014, low + 0.001), ring(0.044, face - 0.002)], mat))
    metal, turn = made("Satin nickel", satin), [t * math.tau / 32 for t in range(32)]
    rose = [(0.032, 0), (0.032, 0.005), (0.028, 0.009), (0.011, 0.011), (0.010, 0.044), (0.001, 0.045)]
    parts.append(ribbon("handle", [[side.at(a1 - 0.07 + r * math.cos(t), face + out, 0.97 + r * math.sin(t)) for t in turn] for r, out in rose], metal))
    bar = [(0.012, 0.004), (0.010, 0.009), (-0.05, 0.009), (-0.10, 0.007), (-0.115, 0.002)]       # towards the hinges
    parts.append(ribbon("handle", [[side.at(a1 - 0.07 + x, face + 0.044 + 0.7 * r * math.cos(t), 0.97 + r * math.sin(t)) for t in turn] for x, r in bar], metal))
    return parts + frame(side, o, thick, mat, lining)


def satin(name):
    mat = plain(name, "#b9b4aa", 0.28)
    Nodes(mat).bsdf.inputs["Metallic"].default_value = 1.0
    return mat


def frame(side, o, thick, mat, t):
    """The lining of an opening."""
    low = o.get("sill", 0)
    return [side.block("lining", o["from"], o["from"] + t, -thick, 0.0005, low, o["head"], mat), side.block("lining", o["to"] - t, o["to"], -thick, 0.0005, low, o["head"], mat),
            side.block("lining", o["from"] + t, o["to"] - t, -thick, 0.0005, o["head"] - t, o["head"], mat)]


def window(side, o, thick, blinds):
    """Two sashes, the upper one behind, a stool to stand things on, and if asked for, open slats."""
    mat, a0, a1, low, top, t = joinery(), o["from"] + 0.02, o["to"] - 0.02, o["sill"], o["head"] - 0.02, 0.042
    parts, mid = frame(side, o, thick, mat, 0.02), (low + top) / 2
    for z0, z1, out in ((low + 0.02, mid + t / 2, -0.07), (mid - t / 2, top, -0.10)):
        for box in ((a0, a0 + t, z0, z1), (a1 - t, a1, z0, z1), (a0 + t, a1 - t, z0, z0 + t), (a0 + t, a1 - t, z1 - t, z1)):
            parts.append(side.block("sash", *box[:2], out, out + 0.03, *box[2:], mat, 0.003))
        parts.append(side.block("pane", a0 + t - 0.005, a1 - t + 0.005, out + 0.012, out + 0.016, z0 + t - 0.005, z1 - t + 0.005, glass(), 0))
    left, right = (min(0.09, v - 0.002) for v in (o["from"], side.long - o["to"]))
    parts += [side.block("stool", o["from"] - left, o["to"] + right, -thick, 0.045, low - 0.012, low + 0.012, mat, 0.005),
              side.block("apron", o["from"] - left * 0.75, o["to"] + right * 0.75, 0, 0.014, low - 0.082, low - 0.012, mat, 0.003)]
    if blinds:
        slat, step = 0.025, 0.022
        parts.append(side.block("blind rail", a0 + 0.003, a1 - 0.003, -0.037, -0.006, top - 0.03, top - 0.001, mat, 0.002))
        tilt = math.radians(-24)       # the room side low, so the sun comes between them
        for i in range(int((top - 0.05 - low - 0.03) / step)):
            z, mid_out = top - 0.05 - i * step, -0.021
            ring = lambda a: [side.at(a, mid_out + x * math.cos(tilt) - y * math.sin(tilt), z + x * math.sin(tilt) + y * math.cos(tilt)) for x, y in
                              ((-slat / 2, 0), (0, 0.0016), (slat / 2, 0), (slat / 2, 0.0007), (0, 0.0023), (-slat / 2, 0.0007))]
            parts.append(ribbon("slat", [ring(a0 + 0.005), ring(a1 - 0.005)], mat))
    return parts


def casing(side, o, shares):
    """The moulding around a door or window, mitred at the top. Where there is little wall beside it, it is narrower."""
    low, (left, right) = o.get("sill", 0) + (0.012 if o["kind"] == "window" else 0), shares
    path = ((-left, 0, o["from"]), (-left, 1, o["from"]), (right, 1, o["to"]), (right, 0, o["to"]))
    return ribbon("casing", [[side.at(a + k * across, out, o["head"] + across if up else low) for across, out in crown.CASING] for k, up, a in path], joinery())


def skirting(side, gaps):
    """Along the floor between doors, mitred where two walls meet."""
    parts, at = [], 0.0
    for a, b in [*sorted(gaps), (side.long, None)]:
        if a - at > 0.03:
            ring = lambda x, way: [side.at(x + way * out, out, up) for up, out in crown.SKIRTING]
            parts.append(ribbon("skirting", [ring(at, 1 if at == 0 else 0), ring(a, -1 if b is None else 0)], joinery()))
        at = b
    return parts


def floorboards(name, x0, y0, x1, y1, colour, along):
    """Board by board: each has its own piece of the scan, its own shade and a fine gap around it."""
    rng, metres = random.Random(7), PINS["boards"]["metres"]
    width, turned, parts = metres / ROWS, along == "y", []
    a0, a1, b0, b1 = (y0, y1, x0, x1) if turned else (x0, x1, y0, y1)
    parts.append(kit.box(name + " below", (x1 - x0, y1 - y0, 0.04), ((x0 + x1) / 2, (y0 + y1) / 2, -0.055), made("Under the floor", lambda n: plain(n, "#1c1611", 0.9)), 0))
    b = b0
    while b < b1 - 0.004:
        a, wide = a0 - rng.uniform(0, 1.0), min(width, b1 - b)
        while a < a1:
            long = rng.uniform(0.95, 1.25)
            s, e = max(a, a0), min(a + long, a1)
            if e - s > 0.02:
                cut = (e - s - 0.0005, wide - 0.0005)
                ob = kit.box(name, (*(cut[::-1] if turned else cut), 0.014), (*((b + wide / 2, (s + e) / 2) if turned else ((s + e) / 2, b + wide / 2)), -0.014), oak(colour, rng.randrange(7)), 0.0007)
                lay(ob, e - s, width, rng, turned, (s, b))
                parts.append(ob)
            a += long
        b += width
    return parts


def lay(ob, long, wide, rng, turned, low):
    """Put one whole scanned board on a floorboard, at true size and clear of the scan's own joints."""
    metres, edge, keep = PINS["boards"]["metres"], 0.012, 0.006
    share = long / metres
    start, column, fu, fv = rng.uniform(edge, 1 - edge - share), rng.randrange(ROWS), rng.random() < 0.5, rng.random() < 0.5
    uv = ob.data.uv_layers.new(name="UVMap").data
    for loop in ob.data.loops:
        p = ob.matrix_basis @ ob.data.vertices[loop.vertex_index].co
        a, b = ((p.y, p.x) if turned else (p.x, p.y))
        u, v = (a - low[0]) / long, (b - low[1]) / wide
        across = min(max((column + (1 - v if fv else v)) / ROWS, column / ROWS + keep), (column + 1) / ROWS - keep)
        uv[loop.index].uv = (across, start + share * (1 - u if fu else u))


def downlight(name, x, y, z):
    """A white ring with a lit, slightly sunken disc. Returns (ring, disc)."""
    outline = [(0.052, 0.002), (0.058, -0.004), (0.072, -0.004), (0.076, 0), (0.076, 0.004), (0.052, 0.004)]
    rings = [[(x + r * math.cos(t * math.tau / 48), y + r * math.sin(t * math.tau / 48), z + up) for r, up in outline] for t in range(48)]
    return ribbon(name + " ring", rings, joinery(), closed=True), kit.cylinder(name, 0.055, 0.002, (x, y, z - 0.001), kit.glow(strength=14), 0.0005)


# --- daylight -----------------------------------------------------------------------------------------------------------

def link(name, data):
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def sky(strength=4.0):
    """An overcast sky, photographed. Through a window the camera sees its tree line and clouds raised, or it would look at the photo's soil."""
    world = bpy.context.scene.world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    t = world.node_tree
    back, end = (next(n for n in t.nodes if n.type == kind) for kind in ("BACKGROUND", "OUTPUT_WORLD"))
    image = bpy.data.images.load(str(fetch("sky", "Sky")), check_existing=True)
    new = lambda kind, **settings: [n := t.nodes.new("ShaderNode" + kind), [setattr(n, k, v) for k, v in settings.items()]][0]
    where, raised, path, mix, seen = new("TexCoord"), new("VectorMath", operation="MULTIPLY_ADD"), new("LightPath"), new("MixShader"), new("Background")
    raised.inputs[1].default_value, raised.inputs[2].default_value = (1, 1, 0.6), (0, 0, 0.2)
    at = where.outputs["Generated"]
    t.links.new(at, raised.inputs[0])
    tints = []
    for spot, ground in ((at, back), (raised.outputs[0], seen)):
        photo, tint = new("TexEnvironment", image=image), new("MixRGB", blend_type="MULTIPLY")
        tint.inputs[0].default_value = 1
        t.links.new(spot, photo.inputs["Vector"])
        t.links.new(photo.outputs[0], tint.inputs[1])
        t.links.new(tint.outputs[0], ground.inputs["Color"])
        tints.append((tint.inputs[2], ground.inputs["Strength"]))
    for a, b in ((path.outputs["Is Camera Ray"], mix.inputs[0]), (back.outputs[0], mix.inputs[1]), (seen.outputs[0], mix.inputs[2]), (mix.outputs[0], end.inputs["Surface"])):
        t.links.new(a, b)

    def shine(rgb):
        for colour, power in tints:
            colour.default_value, power.default_value = (*rgb, 1), strength if any(rgb) else 0
    shine((1, 1, 1))
    light = np.minimum(pixels(image)[image.size[1] // 2:, :, :3], 4).reshape(-1, 3).mean(0)
    return shine, [round(float(v) * strength, 4) for v in light]


def leafy_sun(azimuth, height, irradiance=4.0, kelvin=5200, blur=0.08):
    """The sun as a far spot light whose beam carries the shadow of leaves, so that nothing has to stand outside the window."""
    far, e, a = 60.0, math.radians(height), math.radians(azimuth)
    towards = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))       # azimuth runs clockwise from +y
    data = bpy.data.lights.new("Sun", "SPOT")
    data.energy, data.spot_size, data.spot_blend = irradiance * 4 * math.pi * far ** 2, math.radians(30), 0
    data.shadow_soft_size, data.use_temperature, data.temperature, data.use_nodes = blur / 2, True, kelvin, True
    t = data.node_tree
    glow = next(n for n in t.nodes if n.type == "EMISSION")
    new = lambda kind: t.nodes.new("ShaderNode" + kind)
    ray, plane, clusters, leaves, lit = new("NewGeometry"), new("CombineXYZ"), new("TexNoise"), new("TexVoronoi"), new("MapRange")
    right = towards.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(towards).normalized()

    def axis(v):
        n = new("VectorMath")
        n.operation, n.inputs[1].default_value = "DOT_PRODUCT", v
        t.links.new(ray.outputs["Incoming"], n.inputs[0])
        return n.outputs["Value"]

    def op(kind, *values):
        n = new("Math")
        n.operation = kind
        for socket, v in zip(n.inputs, values):
            if isinstance(v, (int, float)):
                socket.default_value = v
            else:
                t.links.new(v, socket)
        return n.outputs[0]

    depth = op("MULTIPLY", op("ABSOLUTE", axis(towards)), 1 / far)       # direction to metres across the beam, at the room
    t.links.new(op("DIVIDE", axis(right), depth), plane.inputs["X"])
    t.links.new(op("DIVIDE", axis(up), depth), plane.inputs["Y"])
    for node, name, value in ((clusters, "Scale", 0.45), (clusters, "Detail", 4), (clusters, "Roughness", 0.55), (leaves, "Scale", 5.5), (leaves, "Randomness", 1)):
        node.inputs[name].default_value = value
    for node in (clusters, leaves):
        t.links.new(plane.outputs[0], node.inputs["Vector"])
    lit.interpolation_type = "SMOOTHSTEP"
    for name, value in (("From Min", 0.66), ("From Max", 0.74), ("To Min", 0.06), ("To Max", 1)):
        lit.inputs[name].default_value = value
    t.links.new(op("ADD", clusters.outputs["Fac"], op("MULTIPLY", leaves.outputs["Distance"], 0.45)), lit.inputs["Value"])
    t.links.new(lit.outputs["Result"], glow.inputs["Strength"])
    ob = link("Sun", data)
    ob.location, ob.rotation_euler, ob.visible_camera = towards * far, (-towards).to_track_quat("-Z", "Y").to_euler(), False
    return ob


def portal(side, o, thick):
    """Gives no light: it tells Cycles where the sky comes in, or most rays would miss a small window."""
    data = bpy.data.lights.new("Portal", "AREA")
    data.shape, data.size, data.size_y = "RECTANGLE", o["to"] - o["from"], o["head"] - o["sill"]
    data.cycles.is_portal = True
    ob = link("Portal", data)
    ob.location = side.at((o["from"] + o["to"]) / 2, -thick - 0.02, (o["sill"] + o["head"]) / 2)
    inward = Vector(side.at(0, 1, 0)) - Vector(side.at(0, 0, 0))
    ob.rotation_euler = inward.to_track_quat("-Z", "Y").to_euler()


def white_card(size, switches, studio, out):
    """{time of day: how white looks in it}: a white ball held up in the middle of the room, photographed from four sides.
    The room keeps its colours, because walls tint what they light."""
    scene, middle, found = bpy.context.scene, (size[0] / 2, size[1] / 2, 1.5), {}
    turn = [i * math.pi / 24 for i in range(25)]
    ball = kit.lathe("White card", [(max(0.0005, 0.06 * math.sin(a)), -0.06 * math.cos(a)) for a in turn], middle, plain("White card", "#e0e0e0", 1.0))
    samples, scene.cycles.samples = scene.cycles.samples, 128
    for time in crown.TIMES:
        for name, turns in switches.items():
            for turn in turns:
                turn(crown.strengths(time)[name])
        seen = []
        for x, y in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            studio.camera({"name": "White card", "from": [middle[0] + 0.4 * x, middle[1] + 0.4 * y, middle[2]], "to": middle, "lens": 200})
            path = out / "white.exr"
            studio.shoot(path, 24, 18, "OPEN_EXR")
            image = bpy.data.images.load(str(path))
            seen.append(pixels(image)[..., :3].mean((0, 1)))
            bpy.data.images.remove(image)
            path.unlink()
        found[time] = [round(float(v), 5) for v in np.mean(seen, axis=0)]
    scene.cycles.samples = samples
    bpy.data.objects.remove(ball)
    return found


def lamp(data):
    """A switch for a lamp: give it a strength as red, green and blue, 1 being as built."""
    energy, colour = data.energy, tuple(data.color)

    def shine(rgb):
        most = max(rgb)
        data.energy = energy * most
        data.color = tuple(c * v / most for c, v in zip(colour, rgb)) if most else colour
    return shine


def lit(mat):
    """The same for a glowing material."""
    shader = Nodes(mat).bsdf
    power, colour = shader.inputs["Emission Strength"].default_value, tuple(shader.inputs["Emission Color"].default_value)

    def shine(rgb):
        most = max(rgb)
        shader.inputs["Emission Strength"].default_value = power * most
        shader.inputs["Emission Color"].default_value = (*(c * v / most for c, v in zip(colour, rgb)), 1) if most else colour
    return shine


# --- baking -------------------------------------------------------------------------------------------------------------

def turned_away(ob, size):
    """For each face: can nobody inside the room ever see its front? True when the whole room lies behind it."""
    corners = np.array([(x, y, z) for x in (0, size[0]) for y in (0, size[1]) for z in (0, size[2])], float)
    spots, normals = (np.empty(len(ob.data.polygons) * 3) for _ in range(2))
    ob.data.polygons.foreach_get("center", spots)
    ob.data.polygons.foreach_get("normal", normals)
    turn = np.array(ob.matrix_world)
    spots, normals = spots.reshape(-1, 3) @ turn[:3, :3].T + turn[:3, 3], normals.reshape(-1, 3) @ np.linalg.inv(turn[:3, :3])
    return ((corners[None] - spots[:, None]) * normals[:, None]).sum(2).max(1) <= 1e-4


def fill(light, good):
    """Spread light into texels that have none of their own: the space between patches, and what lies under a moulding."""
    height, width = good.shape
    if min(height, width) < 2 or height % 2 or width % 2 or good.all():
        return np.where(good[..., None], light, light[good].mean(axis=0) if good.any() else 0)
    half = lambda a: a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]
    count = half(good.astype(np.float32))
    small = fill(half(light * good[..., None]) / np.maximum(count, 1)[..., None], count > 0)
    return np.where(good[..., None], light, small.repeat(2, axis=0).repeat(2, axis=1))


def spread(light, good, rounds=12):
    """Fill from the nearest lit texels first, which belong to the same surface, and only then from further away."""
    light, good = np.where(good[..., None], light, 0).astype(np.float32), good.copy()

    def around(a):
        a = np.pad(a, [(1, 1), (1, 1)] + [(0, 0)] * (a.ndim - 2))
        a = a[:-2] + a[1:-1] + a[2:]
        return a[:, :-2] + a[:, 1:-1] + a[:, 2:]

    for _ in range(rounds):
        count = around(good.astype(np.float32))
        new = ~good & (count > 0)
        light[new] = around(light)[new] / count[new][:, None]
        good |= new
    return fill(light, good)


def crisp(path, amount=0.6):
    """The light sharpening that every camera gives its pictures, in place."""
    image = bpy.data.images.load(str(path), check_existing=False)
    data = pixels(image).copy()
    soft = np.pad(data[..., :3], ((2, 2), (2, 2), (0, 0)), mode="edge")
    for axis in (0, 1):
        soft = sum(w * np.roll(soft, k, axis) for k, w in ((-2, 0.06), (-1, 0.24), (0, 0.4), (1, 0.24), (2, 0.06)))
    data[..., :3] = np.clip(data[..., :3] + amount * (data[..., :3] - soft[2:-2, 2:-2]), 0, 1)
    put(image, data[..., :3])
    image.filepath_raw, image.file_format = str(path), "PNG"
    image.save()
    bpy.data.images.remove(image)


def along(light, good, reach):
    """Smooth rows by themselves, `reach` pixels to each side. For a moulding whose length runs across the picture: light changes slowly
    along it and within a millimetre across it, so this removes the noise that a denoiser can only trade for blurred steps."""
    far = 3 * reach
    weights = np.exp(-0.5 * (np.arange(-far, far + 1) / reach) ** 2).astype(np.float32)
    total, seen = np.zeros_like(light), np.zeros(good.shape, np.float32)
    source, mask = np.pad(np.where(good[..., None], light, 0), ((0, 0), (far, far), (0, 0))), np.pad(good.astype(np.float32), ((0, 0), (far, far)))
    for i, w in enumerate(weights):
        total += w * source[:, i:i + light.shape[1]]
        seen += w * mask[:, i:i + light.shape[1]]
    lit = seen > 1e-3
    return np.where(lit[..., None], total / np.maximum(seen, 1e-3)[..., None], 0), lit


def between(light, good, reach, cell):
    """The same for a row of teeth, where each has its own square of `cell` pixels: a spot is averaged with the same spot on the `reach`
    teeth to each side, which stand in almost the same light. So noise goes and the shadow between two teeth stays."""
    count = light.shape[0] // cell
    side, n = count * cell, count * count

    def apart(a):
        return np.moveaxis(a[:side, :side].reshape(count, cell, count, cell, -1), (1, 3), (0, 1)).reshape(cell * cell, n, -1)

    smooth, lit = along(apart(light), apart(good)[..., 0], reach)
    made, seen = np.zeros_like(light), np.zeros_like(good)
    for whole, a in ((made, smooth), (seen, lit)):
        whole[:side, :side] = np.moveaxis(a.reshape(cell, cell, count, count, -1), (0, 1), (1, 3)).reshape(side, side, *whole.shape[2:])
    return made, seen & good


def settled(light, mask, reach=5, spots=7, step=0.035, axes=(0, 1)):
    """Plaster without the blotches a denoiser leaves. First spots smaller than `spots` pixels go, then each pixel is averaged with
    those near it that are almost as bright, so the edges of sun and shadow stay. `step` is that difference, on the fourth root."""
    peak = max(float(np.percentile(light, 99.9)), 1e-9)
    v = np.clip(light / peak, 0, None).astype(np.float32) ** 0.25

    def moved(a, by, axis):
        return np.roll(a, by, axis)

    if spots:
        for axis in axes:
            near = np.stack([moved(v, k, axis) for k in range(-(spots // 2), spots // 2 + 1)])
            v = np.where(mask[..., None], np.partition(near, spots // 2, axis=0)[spots // 2], v)
    for _ in range(2):
        for axis in axes:
            total, weight = np.zeros_like(v), np.zeros(v.shape[:2], np.float32)
            for k in range(-2 * reach, 2 * reach + 1):
                other = moved(v, k, axis)
                w = np.exp(-0.5 * (k / reach) ** 2 - 0.5 * (np.abs(other - v).max(axis=2) / step) ** 2) * moved(mask, k, axis)
                total += w[..., None] * other
                weight += w
            v = np.where(mask[..., None], total / np.maximum(weight, 1e-6)[..., None], v)
    if spots:       # bounced light changes colour slowly; quick changes are noise, and show as pink and green once a dim wall is exposed
        grey = v.mean(axis=2)
        for axis in axes:
            total, weight = np.zeros_like(v), np.zeros(v.shape[:2], np.float32)
            for k in range(-36, 37, 3):
                near = moved(grey, k, axis)
                w = np.exp(-0.5 * (k / 18) ** 2 - 0.5 * ((near - grey) / 0.1) ** 2) * moved(mask, k, axis)
                total += w[..., None] * (moved(v, k, axis) / np.maximum(near, 1e-3)[..., None])
                weight += w
            tint = total / np.maximum(weight, 1e-6)[..., None]
            v = np.where(mask[..., None], tint * grey[..., None], v)
    return v ** 4 * peak


def grown(mask):
    out = mask.copy()
    for axis in (0, 1):
        was = out.copy()
        out |= np.roll(was, 1, axis) | np.roll(was, -1, axis)
    return out


def cleaned(light):
    """Without the speckle of too few rays, by Blender's own denoiser."""
    was, post = bpy.context.window.scene, bpy.data.scenes.new("Clean")
    eye, t = bpy.data.objects.new("Clean", bpy.data.cameras.new("Clean")), bpy.data.node_groups.new("Clean", "CompositorNodeTree")
    image = new_image("Noisy", light.shape[1], light.shape[0])
    put(image, light)
    with tempfile.TemporaryDirectory() as folder:
        try:
            post.collection.objects.link(eye)
            r = post.render
            post.camera, r.engine, post.cycles.samples, post.cycles.device = eye, "CYCLES", 1, "CPU"
            r.resolution_x, r.resolution_y, r.resolution_percentage = *image.size, 100
            r.image_settings.file_format, r.image_settings.color_depth, r.compositor_device = "OPEN_EXR", "32", "CPU"
            t.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            source, clean, end = (t.nodes.new(k) for k in ("CompositorNodeImage", "CompositorNodeDenoise", "NodeGroupOutput"))
            source.image = image
            t.links.new(source.outputs["Image"], clean.inputs["Image"])
            t.links.new(clean.outputs["Image"], end.inputs["Image"])
            post.compositing_node_group, r.filepath = t, str(Path(folder) / "clean.exr")
            bpy.context.window.scene = post
            bpy.ops.render.render(write_still=True)
            result = bpy.data.images.load(r.filepath, check_existing=False)
            out = pixels(result)[..., :3].copy()
            bpy.data.images.remove(result)
            return out
        finally:
            bpy.context.window.scene = was
            bpy.data.scenes.remove(post)
            bpy.data.objects.remove(eye)
            bpy.data.node_groups.remove(t)
            bpy.data.images.remove(image)


def new_image(name, wide, tall):
    image = bpy.data.images.new(name, wide, tall, alpha=True, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    return image


def put(image, rgb):
    data = np.ones((*rgb.shape[:2], 4), np.float32)
    data[..., :3] = rgb
    image.pixels.foreach_set(data.ravel())
    image.update()


def save(rgb, path, quality=92):
    image = bpy.data.images.new(path.stem, rgb.shape[1], rgb.shape[0], alpha=False)
    image.colorspace_settings.name = "Non-Color"
    put(image, np.clip(rgb, 0, 1))
    image.file_format = "WEBP"
    image.save(filepath=str(path), quality=quality)
    bpy.data.images.remove(image)


def store(light, path):
    """Save light as the fourth root of itself over its own full range, which keeps dim light smooth. Returns that range."""
    light = np.nan_to_num(np.maximum(light, 0), posinf=0)
    most = light.max(axis=2)
    peak = float(np.percentile(most[most > 0], 99.9)) if (most > 0).any() else 1.0
    light = light * np.minimum(1, peak / np.maximum(most, 1e-9))[..., None]
    scale = np.maximum(light.reshape(-1, 3).max(axis=0), 1e-6)
    save((light / scale) ** 0.25, path, 100)      # 100 is lossless: anything less leaves pink and green patches once lights add up
    return [round(float(v), 6) for v in scale]


def bake(ob, wide, tall, kind, samples, parts=frozenset()):
    """(pixels, which of them belong to a surface)"""
    image = new_image("Bake", wide, tall)
    nodes = []
    for mat in {m.name: m for m in ob.data.materials}.values():
        node = mat.node_tree.nodes.new("ShaderNodeTexImage")
        node.image, mat.node_tree.nodes.active = image, node
        nodes.append((mat, node))
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.scene.cycles.samples = samples
    bpy.ops.object.bake(type=kind, pass_filter=set(parts), margin=0, use_clear=True)
    for mat, node in nodes:
        mat.node_tree.nodes.remove(node)
    data = pixels(image)
    bpy.data.images.remove(image)
    return data[..., :3].copy(), data[..., 3] > 0.5
