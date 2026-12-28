import json
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, geometry, noise
from mathutils.bvhtree import BVHTree

# __MATERIALS__

FILE = json.loads(r'''__FILE__''')
WANTED = json.loads(r'''__INPUT__''')
SKIN = [(0.0, "#f3d3c0"), (0.25, "#e2b196"), (0.5, "#bd845f"), (0.75, "#7f4e33"), (1.0, "#3d241a")]
EYES = {"brown": "#4a2a14", "dark": "#22120a", "hazel": "#6d5324", "green": "#59664a", "blue": "#3f6d94", "grey": "#6b7a83"}
HAIR = {"black": "#0c0a09", "dark brown": "#22160f", "brown": "#3f2817", "light brown": "#6e4a2a", "blond": "#b08a52", "red": "#7a3216", "grey": "#83807c", "white": "#d8d4cd"}

SHAPES = (
    "Jaw width", "Chin length", "Chin forward", "Cheekbones", "Cheeks full", "Nose width", "Nose length", "Nose size", "Nose bridge",
    "Lips full", "Mouth width", "Brow heavy", "Eyes open", "Forehead high", "Ears out", "Neck thick", "Shoulders wide", "Weight",
)
KINDS = {  # distance from the skin, how much it is smoothed, folds, usual surface
    "underwear": (0.0016, 3, 0, "fabric"), "sports_top": (0.0016, 6, 0, "fabric"), "tank_top": (0.006, 14, 0.5, "fabric"),
    "tshirt": (0.015, 34, 1.1, "fabric"), "shirt": (0.016, 34, 1.2, "fabric"), "jacket": (0.026, 44, 1.4, "fabric"),
    "trousers": (0.027, 26, 1.6, "fabric"), "shorts": (0.022, 40, 1, "fabric"), "socks": (0.0018, 10, 0, "fabric"),
    "shoes": (0.007, 25, 0, "leather"), "boots": (0.011, 25, 0.4, "leather"), "gloves": (0.0022, 3, 0, "leather"),
}


def number(name, usual, low, high):
    value = WANTED.get(name)
    return usual if value is None else min(max(float(value), low), high)


name = str(WANTED.get("name") or "Human")
female = {"male": 0.0, "female": 1.0}.get(str(WANTED.get("sex") or "male").lower(), 0.0)
height = number("height", 1.65 if female else 1.78, 0.5, 3.0)
tone = number("skin", 0.3, 0, 1)
beard = number("beard", 0.0, 0, 1)
random.seed(name)

# Everything is checked first, so that a wrong word leaves the scene as it was.
for shape in WANTED.get("shape") or {}:
    if shape not in SHAPES:
        raise ValueError(f"There is no shape {shape!r}. There is: {', '.join(SHAPES)}")
style = str(WANTED.get("hair") or "short").lower()
STYLES = {  # length, lift from the skin, how much it falls, width, how many
    "none": None,
    "buzz": None,
    "short": (0.042, 0.28, 0.25, 0.013, 3600),
    "medium": (0.14, 0.30, 0.55, 0.017, 3000),
    "long": (0.40, 0.18, 0.95, 0.022, 3200),
}
if style not in STYLES:
    raise ValueError(f"There is no hair {style!r}. There is: {', '.join(STYLES)}")
comb = {"forward": (0.15, -1, 0.1), "back": (0, 1, 0.15), "left": (1, -0.25, 0.05), "right": (-1, -0.25, 0.05), "part": None}
way = str(WANTED.get("hair_direction") or ("forward" if style in ("short", "buzz", "none") else "part")).lower()
if way not in comb:
    raise ValueError(f"Hair can't go {way!r}. It can go: {', '.join(comb)}")
wardrobe = WANTED.get("clothes")
if wardrobe is None:
    wardrobe = [{"kind": "underwear", "color": "#26282c"}] + ([{"kind": "sports_top", "color": "#26282c"}] if female else [])
wardrobe = [{"kind": p} if isinstance(p, str) else p for p in wardrobe]
for piece in wardrobe:
    kind = str(piece.get("kind", "")).lower().replace(" ", "_").replace("-", "_").replace("t_shirt", "tshirt")
    if kind not in KINDS:
        raise ValueError(f"There are no clothes {kind!r}. There is: {', '.join(KINDS)}. Model others over these or from their faces.")
    piece["kind"] = kind
    if piece.get("surface") and piece["surface"] not in SURFACES:
        raise ValueError(f"There is no surface {piece['surface']!r}. There is: {', '.join(SURFACES)}")
    pick(piece.get("color"), {}, "#808080")
    pick(piece.get("laces_color"), {}, "#808080")
pick(WANTED.get("hair_color"), HAIR, "black")
pick(WANTED.get("eyes"), EYES, "brown")

# The same name again is a better version of the same person. What Claude added to it stays.
earlier = bpy.data.objects.get(name)
kept = []
if earlier and "kinetics_human" in earlier:
    ours = set(json.loads(earlier["kinetics_human"]))
    kept = [(o, o.matrix_world.copy()) for o in earlier.children_recursive if o.name not in ours]
    for o in [bpy.data.objects[n] for n in ours if n in bpy.data.objects]:
        used = [s.material for s in o.material_slots if s.material]
        shape = o.data
        bpy.data.objects.remove(o)
        if shape and shape.users == 0:
            bpy.data.meshes.remove(shape)
        for m in used:
            if m.users == 0:
                bpy.data.materials.remove(m)
    old_home = bpy.data.collections.get(name)
    bpy.data.objects.remove(earlier)
    if old_home and not old_home.objects and not old_home.children:
        bpy.data.collections.remove(old_home)

with bpy.data.libraries.load(FILE) as (there, here):
    here.objects = ["Human", "Human_Eye"]
    here.images = [f"Human_{'female' if female else 'male'}_Normal"]
body, eye = here.objects
relief = here.images[0]
if relief.packed_file is None:
    relief.pack()
body.name = body.data.name = f"{name}_Body"
root = bpy.data.objects.new(name, None)
root.empty_display_size = 0.2
home = bpy.data.collections.new(name)
bpy.context.scene.collection.children.link(home)
for o in (root, body):
    home.objects.link(o)
body.parent = root

keys = body.data.shape_keys.key_blocks
keys["Female"].value = female
shapes = [k.name for k in keys if k.name not in ("Basis", "Female")]
for shape, value in {"Eyes open": -0.4, **(WANTED.get("shape") or {})}.items():
    keys[shape].value = min(max(float(value), -1), 1)

count = len(body.data.vertices)


def mixed():
    base = np.empty(count * 3, "f")
    keys["Basis"].points.foreach_get("co", base)
    total = base.copy()
    for k in keys[1:]:
        if k.value:
            other = np.empty(count * 3, "f")
            k.points.foreach_get("co", other)
            total += (other - base) * k.value
    return total.reshape(-1, 3)


now = mixed()
ref = np.empty(count * 3, "f")
keys["Basis"].points.foreach_get("co", ref)
ref = ref.reshape(-1, 3).copy()
size = height / float(now[:, 2].max() - now[:, 2].min())
body.data.transform(Matrix.Scale(size, 4), shape_keys=True)
now = now * size
where = Vector(body["eye_female"] if female else body["eye_male"]) * size


# --- Skin and eyes -------------------------------------------------------------------------------------------------
def skin_material():
    n = Nodes(f"{name}_Skin")
    place = n.add("TexCoord").outputs["Object"]
    zones = n.add("SeparateColor")
    paint = n.add("Attribute", attribute_name="Zones")
    n.link(paint.outputs["Color"], zones.inputs[0])
    lips, nails, blood = zones.outputs[:3]
    fur = n.add("SeparateColor")
    n.link(n.add("Attribute", attribute_name="Fur").outputs["Color"], fur.inputs[0])
    low = max(i for i, (t, _) in enumerate(SKIN[:-1]) if t <= tone)
    (t0, a), (t1, b) = SKIN[low], SKIN[low + 1]
    part = (tone - t0) / (t1 - t0)
    base = [p + (q - p) * part for p, q in zip(linear(a), linear(b))]
    deep = 1 - tone
    red = [min(base[0] * 1.02, 1), base[1] * (0.62 + 0.15 * tone), base[2] * (0.58 + 0.15 * tone)]
    yellow = [base[0] * 0.93, base[1] * 0.9, base[2] * 0.78]
    c = n.mix(n.ramp(n.noise(place, 9, 4), 0.35, 0.7, 0, 0.55), base, yellow)
    c = n.mix(n.math("MULTIPLY", n.ramp(n.noise(place, 34, 5, 0.65), 0.45, 0.75), 0.35), c, red)
    c = n.mix(n.math("MULTIPLY", blood, 0.42), c, red)
    spots = n.math("MULTIPLY", n.ramp(n.noise(place, 420, 2), 0.66, 0.74), 0.28)
    c = n.mix(spots, c, [v * 0.55 for v in base])
    mouth = [base[0] * (0.80 - 0.1 * tone), base[1] * 0.46, base[2] * 0.50]
    c = n.mix(n.math("MULTIPLY", lips, 0.72 + 0.12 * female), c, mouth)
    c = n.mix(n.math("MULTIPLY", nails, 0.55), c, [min(base[0] * 1.06 + 0.04, 1), base[1] * 0.86 + 0.05 * deep, base[2] * 0.86 + 0.05 * deep])
    strands = pick(WANTED.get("hair_color"), HAIR, "dark brown")
    dark = [v * 0.6 + s * 0.4 for v, s in zip(strands, base)]
    c = n.mix(n.math("MULTIPLY", fur.outputs[0], 0.62), c, dark)
    if beard:
        dots = n.ramp(n.noise(place, 900, 1), 0.40, 0.62)
        c = n.mix(n.math("MULTIPLY", n.math("MULTIPLY", fur.outputs[1], n.ramp(dots, 0, 1, 0.45, 1)), min(1.1 * beard + 0.1, 1)), c, dark)
    if WANTED.get("hair", "short") != "none":
        # Below long hair the skin is dark, so that no gap between strands looks bald.
        full = style not in ("buzz", "short")
        c = n.mix(n.math("MULTIPLY", paint.outputs["Alpha"], 1.0 if full else 0.93), c, [v * (0.6 if full else 0.8) for v in strands])
    n.link(c, n.skin.inputs["Base Color"])
    rough = n.ramp(n.noise(place, 60, 3), 0.3, 0.7, 0.44, 0.62)
    rough = n.math("SUBTRACT", rough, n.math("MULTIPLY", n.math("MAXIMUM", lips, nails), 0.14))
    n.link(rough, n.skin.inputs["Roughness"])
    n.skin.inputs["Subsurface Weight"].default_value = 0.12
    n.skin.inputs["Subsurface Radius"].default_value = (0.012, 0.004, 0.002)
    picture = n.add("TexImage", image=relief)
    n.link(n.add("UVMap", uv_map="UVMap").outputs[0], picture.inputs[0])
    turned = n.add("NormalMap", uv_map="UVMap")
    n.link(picture.outputs[0], turned.inputs["Color"])
    pores = n.add("TexVoronoi", feature="F1")
    n.link(place, pores.inputs["Vector"])
    pores.inputs["Scale"].default_value = 950
    grain = n.math("ADD", n.math("MULTIPLY", n.ramp(pores.outputs["Distance"], 0.0, 0.45), 0.6), n.math("MULTIPLY", n.noise(place, 300, 4), 0.8))
    bump = n.add("Bump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.0004
    n.link(n.math("MULTIPLY", grain, n.math("SUBTRACT", 1.0, nails)), bump.inputs["Height"])
    n.link(turned.outputs[0], bump.inputs["Normal"])
    n.link(bump.outputs[0], n.skin.inputs["Normal"])
    return n.material


def eye_material():
    n = Nodes(f"{name}_Eyes")
    place = n.add("TexCoord").outputs["Object"]
    axes = n.add("SeparateXYZ")
    n.link(place, axes.inputs[0])
    out = n.math("SQRT", n.math("ADD", n.math("POWER", axes.outputs[0], 2.0), n.math("POWER", axes.outputs[2], 2.0)))
    front = n.ramp(axes.outputs[1], -0.001, 0.0, 1, 0)
    out = n.math("DIVIDE", out, size)
    iris = pick(WANTED.get("eyes"), EYES, "brown")
    turn = n.math("ARCTAN2", axes.outputs[2], axes.outputs[0])
    spoke = n.add("CombineXYZ")
    n.link(n.math("MULTIPLY", turn, 9.0), spoke.inputs[0])
    n.link(n.math("MULTIPLY", out, 260.0), spoke.inputs[1])
    fibres = n.ramp(n.noise(spoke.outputs[0], 1.6, 4), 0.3, 0.7)
    c = n.mix(fibres, [v * 0.45 for v in iris], [min(v * 1.7 + 0.02, 1) for v in iris])
    c = n.mix(n.ramp(out, 0.0022, 0.0034, 0.55, 0), c, [v * 0.5 + 0.03 for v in iris])
    c = n.mix(n.ramp(out, 0.0046, 0.0057), c, [v * 0.18 for v in iris])
    c = n.mix(n.ramp(out, 0.0019, 0.0022, 1, 0), c, (0.002, 0.002, 0.002))
    veins = n.math("MULTIPLY", n.ramp(n.noise(place, 330, 5, 0.7), 0.56, 0.68), n.ramp(out, 0.006, 0.0105))
    white = n.mix(n.math("MULTIPLY", veins, 0.35), (0.66, 0.62, 0.58), (0.55, 0.16, 0.12))
    white = n.mix(n.ramp(out, 0.0085, 0.0118, 0, 0.55), white, (0.42, 0.22, 0.18))
    c = n.mix(n.math("MULTIPLY", n.ramp(out, 0.0055, 0.0061, 1, 0), front), white, c)
    n.link(c, n.skin.inputs["Base Color"])
    n.skin.inputs["Roughness"].default_value = 0.07
    return n.material


body.data.materials.append(skin_material())
shine = eye_material()
eye.data.transform(Matrix.Scale(size, 4))
eye.data.materials.append(shine)
balls = []
for side, letter in ((1, "L"), (-1, "R")):
    ball = eye if side == 1 else eye.copy()
    ball.name = f"{name}_Eye_{letter}"
    ball.location = (where.x * side, where.y, where.z)
    ball.parent = body
    home.objects.link(ball)
    balls.append(ball)
eye.data.name = f"{name}_Eye"
for o in (body, *balls):
    o["keep_uv"] = True

# --- Hair --------------------------------------------------------------------------------------------------------
corners = [tuple(p.vertices) for p in body.data.polygons]
shell = BVHTree.FromPolygons([Vector(v) for v in now], corners)
links = np.array([e.vertices[:] for e in body.data.edges])


def relax(values, lines, times, still=None):
    """Evens out along the edges `lines`."""
    near = np.maximum(np.bincount(lines.ravel(), minlength=len(values)), 1)[:, None]
    for _ in range(times):
        total = np.zeros_like(values)
        np.add.at(total, lines[:, 0], values[lines[:, 1]])
        np.add.at(total, lines[:, 1], values[lines[:, 0]])
        new = values * 0.4 + total / near * 0.6
        values = new if still is None else np.where(still[:, None], values, new)
    return values


# Hair lies on a head without the folds of the ears.
skull = BVHTree.FromPolygons([Vector(v) for v in relax(now.astype("f8"), links, 60)], corners)
shade = pick(WANTED.get("hair_color"), HAIR, "dark brown")


def strands_picture():
    """Locks of hair on a clear ground: roots above, thin ends below."""
    wide, tall, make = 1024, 1024, np.random.default_rng(7)
    sheet = np.zeros((tall, wide, 4), "f")
    sheet[..., :3] = shade
    v = np.linspace(0, 1, tall)
    across = np.arange(wide)
    for _ in range(330):
        cell = make.integers(4)
        middle, spread = (cell + 0.5) * wide / 4, wide / 8 - 9
        start = make.normal(0, 0.5)
        if abs(start) > 1:
            continue
        line = middle + spread * (start * (1 - 0.25 * v**1.6) + 0.10 * np.sin(v * make.uniform(2, 5) + make.uniform(0, 6)) * v)
        end = make.uniform(0.45, 1.0)
        thick = make.uniform(0.9, 2.0) * np.clip((end - v) / 0.35, 0, 1) ** 0.6
        light = make.uniform(0.45, 1.9)
        cover = np.clip(thick[:, None] - np.abs(across[None] - line[:, None]) + 0.5, 0, 1)
        tint = np.array(shade) * light * (0.6 + 0.4 * np.clip(v * 4, 0, 1))[:, None] + 0.004
        sheet[..., :3] = sheet[..., :3] * (1 - cover[..., None]) + tint[:, None, :] * cover[..., None]
        sheet[..., 3] = np.maximum(sheet[..., 3], cover)
    rgb = np.clip(sheet[..., :3], 0, 1)
    sheet[..., :3] = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 1e-6) ** (1 / 2.4) - 0.055)
    image = bpy.data.images.new(f"{name}_Hair", wide, tall, alpha=True)
    image.alpha_mode = "CHANNEL_PACKED"
    image.pixels.foreach_set(sheet[::-1].ravel())
    image.pack()
    return image


def hair_material():
    n = Nodes(f"{name}_Hair")
    picture = n.add("TexImage", image=strands_picture())
    n.link(picture.outputs[0], n.skin.inputs["Base Color"])
    cut = n.math("ROUND", picture.outputs[1])
    n.link(cut, n.skin.inputs["Alpha"])
    n.skin.inputs["Roughness"].default_value = 0.5
    n.skin.inputs["Specular IOR Level"].default_value = 0.15
    n.material.surface_render_method = "DITHERED"
    return n.material


class Cards:
    def __init__(self):
        self.points, self.faces, self.uv, self.out = [], [], [], []

    def add(self, line, across, width, taper=0.45):
        """A strip along `line`. `across` gives its flat side at every point."""
        cell = random.randrange(4) / 4
        first, last = len(self.points), len(line) - 1
        for i, (p, a) in enumerate(zip(line, across)):
            w = width * (1 - taper * i / last) / 2
            self.points += [p - a * w, p + a * w]
            # Lit like the head below it, or every strip would shine on its own.
            self.out += [shell.find_nearest(p)[1]] * 2
        for i in range(last):
            k = first + 2 * i
            self.faces.append((k, k + 1, k + 3, k + 2))
            top, low = 1 - i / last, 1 - (i + 1) / last
            self.uv += [(cell + 0.01, top), (cell + 0.24, top), (cell + 0.24, low), (cell + 0.01, low)]

    def make(self, title, material):
        mesh = bpy.data.meshes.new(title)
        mesh.from_pydata(self.points, [], self.faces)
        mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", [c for uv in self.uv for c in uv])
        mesh.materials.append(material)
        mesh.shade_smooth()
        mesh.normals_split_custom_set_from_vertices(self.out)
        made = bpy.data.objects.new(title, mesh)
        made.parent = body
        home.objects.link(made)
        return made


def above(p, gap, skin=shell):
    """Keeps a point outside of the skin."""
    near, normal, _, _ = skin.find_nearest(p)
    if near is None:
        return p
    high = (p - near).dot(normal)
    # Far from it, "inside" says nothing: that is only the other side of a fold.
    return p + normal * (gap - high) if high < gap and (p - near).length < 0.05 * size else p


def flow(p, normal):
    """Where longer hair goes at a place: combed on top, behind the ears at the sides, and never over the face."""
    side = 1 if p.x > 0.012 * size else -1
    top = min(max(normal.z, 0) * 1.3, 1)
    front = min(max((-p.y / size - 0.045) / 0.045, 0), 1)
    combed = Vector((side, 0.55, 0.1)) if comb[way] is None else Vector(comb[way])
    if way == "forward":
        combed = Vector((side * 0.9, 0.2, 0.1))
    down = Vector((side * 0.15, 0.75 if p.y < 0.02 * size else 0.1, -1))
    free = Vector((side * 0.8, 1.0, 0.15))
    way_now = combed.normalized() * top + (down.normalized() * (1 - front) + free.normalized() * front) * (1 - top)
    return (way_now - normal * way_now.dot(normal)).normalized()


strand = hair_material()
made = [body.name] + [b.name for b in balls]
if STYLES[style]:
    length, lift, fall, width, many = STYLES[style]
    length = number("hair_length", length, 0.005, 0.6) * size
    messy = number("hair_messy", 0.35, 0, 1)
    group = body.vertex_groups["Scalp"].index
    scalp = {v.index for v in body.data.vertices if any(g.group == group for g in v.groups)}
    faces = [c for c in corners if all(i in scalp for i in c)]
    areas = [(Vector(now[c[1]]) - Vector(now[c[0]])).cross(Vector(now[c[-1]]) - Vector(now[c[0]])).length for c in faces]
    crown = shell.find_nearest(Vector((0.012 * size, 0.045 * size, float(now[:, 2].max()))))[0]
    areas = [a * (5 if (Vector(now[c[0]]) - crown).length < (0.03 if style == "short" else 0.055) * size else 1) for a, c in zip(areas, faces)]
    cards = Cards()
    steps = 5 if length < 0.06 * size else 9 if length < 0.2 * size else 16
    for face in random.choices(faces, areas, k=many):
        a, b, c = (Vector(now[i]) for i in face[:3])
        u, v = random.random(), random.random()
        p = a + (b - a) * u + (c - b) * v
        _, normal, _, _ = shell.find_nearest(p)
        top = max(normal.z, 0) ** 0.7
        loose = Vector([random.gauss(0, 1) for _ in range(3)])
        near_head = style != "short"
        if near_head:
            d = (flow(p, normal) + normal * 0.12 + loose * 0.12 * messy).normalized()
        else:
            # Away from the crown, then the way it is combed. The sides and the back always go down.
            away = p - crown
            away = (away - normal * away.dot(normal)).normalized()
            want = Vector(comb[way] or (1 if p.x > 0.012 * size else -1, -0.2, 0)).normalized() * top * 1.2
            want += away * 0.55 + Vector((0, 0, -1)) * (1 - top) * 1.1
            d = (want + normal * lift * (0.6 + 0.8 * top) + loose * 0.32 * messy).normalized()
        here_long = length * random.uniform(0.65, 1.15) * (1 if near_head else 0.55 + 0.45 * top)
        gap = random.uniform(0.001, 0.013 if near_head else 0.007) * size
        q, line, across = p - normal * 0.001 * size, [], []
        if (p - crown).length < 0.03 * size:
            # Starts on the other side of the crown, so that no bald spot is left there.
            place, out, _, _ = (skull if near_head else shell).find_nearest(p - d * min(here_long * 0.4, 0.035 * size))
            q = place + out * gap
        elif near_head and abs(p.x) < 0.035 * size and normal.z > 0.05 and random.random() < 0.6:
            # Along the parting too, where the hair goes to both sides.
            place, out, _, _ = skull.find_nearest(p - d * random.uniform(0.012, 0.035) * size)
            q = place + out * gap
        for i in range(steps):
            place, n2, _, _ = (skull if near_head else shell).find_nearest(q)
            side = d.cross(n2)
            line.append(q)
            across.append(side.normalized() if side.length > 1e-6 else Vector((1, 0, 0)))
            shake = Vector([random.gauss(0, 1) for _ in range(3)]) * 0.08 * messy
            if near_head:
                on_head = q.z > where.z - 0.045 * size and (q - place).length < 0.03 * size
                d = d * 0.35 + flow(q, n2) * 0.65 if on_head else d * 0.45 + Vector((0, 0.05, -1)) * 0.55
                d = (d - n2 * max(d.dot(n2), 0) * on_head + shake * 0.35).normalized()
            else:
                d = (d + Vector((0, 0, -1)) * fall * 1.6 / steps + shake).normalized()
            q = above(q + d * here_long / (steps - 1), gap + 0.003 * size * near_head, skull if near_head else shell)
        cards.add(line, across, width * size * random.uniform(0.75, 1.2))
    made.append(cards.make(f"{name}_Hair", strand).name)

small = Cards()
fur = np.empty(count * 4, "f")
body.data.color_attributes["Fur"].data.foreach_get("color", fur)
brow = fur.reshape(-1, 4)[:, 0]
faces = [c for c in corners if min(brow[i] for i in c) > 0.12]
for face in random.choices(faces, [sum(brow[i] for i in c) for c in faces], k=520):
    a, b, c = (Vector(now[i]) for i in face[:3])
    p = a + (b - a) * random.random() + (c - b) * random.random()
    _, normal, _, _ = shell.find_nearest(p)
    side = 1 if p.x > 0 else -1
    far = min(max((abs(p.x) / size - 0.013) / 0.043, 0), 1)
    d = Vector((side * (0.5 + far), 0.25 * far, 0.95 - 1.35 * far)) + Vector([random.gauss(0, 0.12) for _ in range(3)])
    d = (d - normal * d.dot(normal)).normalized() + normal * 0.22
    long = random.uniform(0.006, 0.0095) * size * (1 - 0.3 * far)
    q = [above(p + d * long * t, 0.0002 * size) for t in (0, 0.5, 1)]
    small.add(q, [d.cross(normal).normalized()] * 3, 0.0010 * size)
for side in (1, -1):
    middle = Vector((where.x * side, where.y, where.z))
    for up, many, long in ((1, 60, 0.0085 + 0.0025 * female), (-1, 34, 0.0048)):
        for i in range(many):
            px = middle.x + side * (i / (many - 1) * 0.0265 - 0.0125) * size
            edge = None
            for k in range(60):
                pz = middle.z + up * k * 0.0002 * size
                hit = shell.ray_cast(Vector((px, middle.y - 0.1 * size, pz)), Vector((0, 1, 0)))[0]
                ball_y = middle.y - math.sqrt(max((0.0119 * size) ** 2 - (px - middle.x) ** 2 - (pz - middle.z) ** 2, 0))
                if hit is not None and hit.y < ball_y + 0.0002 * size:
                    edge = hit
                    break
            if edge is None or k == 0:
                continue
            out = (px - middle.x) / (0.013 * size)
            d = Vector((out * 0.55, -1, up * 0.15)).normalized()
            bend = Vector((0, 0.15, up * 0.9))
            l = long * size * random.uniform(0.75, 1.1)
            q = [edge + d * l * t + bend * l * t * t * 0.75 for t in (0, 0.35, 0.7, 1)]
            small.add(q, [Vector((1, 0, 0))] * 4, 0.0011 * size, 0.8)
made.append(small.make(f"{name}_Brows_Lashes", strand).name)

# --- Clothes: made from the skin itself, so that they fit and follow every shoulder and knee ------------------------
shell_mesh = bpy.data.meshes.new("Shell")
shell_mesh.from_pydata(now.tolist(), [], corners)
normals = np.empty(count * 3, "f")
shell_mesh.vertices.foreach_get("normal", normals)
normals = normals.reshape(-1, 3)
bpy.data.meshes.remove(shell_mesh)
member = {g.name: np.zeros(count, bool) for g in body.vertex_groups}
names = [g.name for g in body.vertex_groups]
for v in body.data.vertices:
    for g in v.groups:
        member[names[g.group]][v.index] = True
rx, ry, rz = np.abs(ref[:, 0]), ref[:, 1], ref[:, 2]
shoulder, wrist = np.array((0.19, 0.0, 1.37)), np.array((0.362, -0.038, 0.879))
sleeve = (np.stack((rx, ry, rz), 1) - shoulder) @ (wrist - shoulder) / ((wrist - shoulder) @ (wrist - shoulder))
trunk, arms, hands, legs, feet = (member[k] for k in ("Torso", "Arms", "Hands", "Legs", "Feet"))
# How far up the neck a place is, along a line that is lower in front, as every collar is.
on_neck = rz - 0.45 * (ry + 0.05)
NECKLINE = {"tshirt": 1.413, "shirt": 1.419, "jacket": 1.411}
low_neck = member["Neck"] & (on_neck < 1.452)


def neckline(kind):
    """The plane through this neck where the collar starts, as z = a + b * y."""
    near = (np.abs(on_neck - NECKLINE[kind]) < 0.006) & (trunk | member["Neck"]) & (rx < 0.11)
    return np.linalg.lstsq(np.stack((np.ones(near.sum()), now[near, 1]), 1), now[near, 2], rcond=None)[0]


def covered(kind):
    down = trunk | legs
    upper = (down & (rz > 0.895)) | low_neck
    if kind == "underwear":
        return down & (rz > 0.80 + 0.35 * rx) & (rz < 0.965)
    if kind == "sports_top":
        return trunk & (rz > 1.12) & (rz < 1.41) & (rx < 0.165) & ((rz < 1.30) | ((rx > 0.045) & (rx < 0.105)))
    if kind == "tank_top":
        return down & (rz > 0.895) & (rx < 0.158) & ((rz < 1.33) | (rx > 0.055))
    if kind in ("tshirt", "shirt", "jacket"):
        return upper | (arms & (sleeve < (0.38 if kind == "tshirt" else 0.965)))
    if kind == "trousers":
        return (down | (feet & (rz > 0.074))) & (rz < 1.005) & (rz > (0.195 if booted else 0.074))
    if kind == "shorts":
        return down & (rz < 1.005) & (rz > 0.55)
    if kind == "gloves":
        return hands | (arms & (sleeve > 0.94))
    return (feet | legs) & (rz < {"socks": 0.2, "shoes": 0.082, "boots": 0.235}[kind])


under = np.zeros(count, bool)


def tube(shape, line, radius, slot, closed=False, around=6):
    """A round cord along a line."""
    rows = []
    for k, p in enumerate(line):
        ahead = line[(k + 1) % len(line)] if closed or k < len(line) - 1 else p
        behind = line[k - 1] if closed or k else p
        along = (ahead - behind).normalized()
        side = along.orthogonal() if not rows else (last - along * last.dot(along))
        last = side = side.normalized()
        up = along.cross(side)
        rows.append([shape.verts.new(p + (side * math.cos(a) + up * math.sin(a)) * radius) for a in (math.tau * n / around for n in range(around))])
    faces = [] if closed else [shape.faces.new(rows[0][::-1]), shape.faces.new(rows[-1])]
    if closed:
        # The first ring again, turned to where the last one ended.
        turn = min(range(around), key=lambda n: (rows[0][n].co - rows[-1][0].co).length)
        rows.append(rows[0][turn:] + rows[0][:turn])
    for a, b in zip(rows, rows[1:]):
        faces += [shape.faces.new((a[n - 1], a[n], b[n], b[n - 1])) for n in range(around)]
    for f in faces:
        f.material_index = slot


def panel(shape, rows, thick, slot):
    """A sheet with thickness from rows of (point, normal)."""
    over = [[shape.verts.new(p + n * thick) for p, n in row] for row in rows]
    below = [[shape.verts.new(p - n * thick * 0.6) for p, n in row] for row in rows]
    last, end = len(rows) - 1, len(rows[0]) - 1
    faces = []
    for a in range(last):
        for b in range(end):
            faces.append(shape.faces.new((over[a][b], over[a][b + 1], over[a + 1][b + 1], over[a + 1][b])))
    edge = [(0, b) for b in range(end)] + [(a, end) for a in range(last)] + [(last, b) for b in range(end, 0, -1)] + [(a, 0) for a in range(last, 0, -1)]
    for (a, b), (c, d) in zip(edge, edge[1:] + edge[:1]):
        faces.append(shape.faces.new((over[c][d], over[a][b], below[a][b], below[c][d])))
    for f in faces:
        f.material_index = slot


def footwear(kind, away, laced):
    """A shoe on a last: a round toe with height, an even wall, a sole with heel and welt, and laces on the instep."""
    boots = kind == "boots"
    top = (0.235 if boots else 0.092) * size
    shape, soles, spines = bmesh.new(), [], []

    def hull(points):
        first = bmesh.new()
        for p in points:
            first.verts.new(p)
        bmesh.ops.convex_hull(first, input=first.verts)
        bmesh.ops.delete(first, geom=[v for v in first.verts if not v.link_faces], context="VERTS")
        first.verts.index_update()
        new = [shape.verts.new(v.co) for v in first.verts]
        for f in first.faces:
            shape.faces.new([new[v.index] for v in f.verts])
        first.free()

    for side in (1, -1):
        mine = (now[:, 0] * side > 0) & (feet | legs)
        foot = now[mine & (rz < 0.10)]
        ground = foot[foot[:, 2] < 0.045 * size][:, :2]
        centre = ground.mean(0)
        ahead = np.linalg.svd(ground - centre)[2][0]
        ahead = ahead if ahead[1] < 0 else -ahead
        across = np.array((-ahead[1], ahead[0]))
        along, wide = (foot[:, :2] - centre) @ ahead, (foot[:, :2] - centre) @ across
        back, front = along.min() - away * 0.7, along.max() + away * 0.5 + 0.007 * size
        length = front - back

        def place(s, t, z, centre=centre, ahead=ahead, across=across):
            return Vector((*(centre + ahead * s + across * t), z))

        # Width, middle and height of the foot at even steps, then the shape a shoe gives them.
        steps = np.linspace(0, 1, 25)
        data = []
        for u in steps:
            near = np.abs(along - (back + u * length)) < 0.012 * size
            low = near & (foot[:, 2] < 0.06 * size)
            data.append((wide[low].min(), wide[low].max(), foot[near, 2].max()) if low.sum() > 3 else data[-1] if data else None)
        first = next(d for d in data if d)
        data = np.array([d or first for d in data])
        half, mid, tall = (data[:, 1] - data[:, 0]) / 2, (data[:, 1] + data[:, 0]) / 2, data[:, 2]
        for _ in range(2):
            half[1:-1], mid[1:-1], tall[1:-1] = ((v[:-2] + v[1:-1] * 2 + v[2:]) / 4 for v in (half, mid, tall))
        ball = half[(steps > 0.6) & (steps < 0.8)].max()
        ball_mid = float(np.interp(0.70, steps, mid))
        toe_mid = ball_mid * 0.55 + float(np.interp(0.93, steps, mid)) * 0.45

        def last_at(u):
            h, m = float(np.interp(u, steps, half)), float(np.interp(u, steps, mid))
            if u > 0.70:
                k = (u - 0.70) / 0.30
                h, m = ball * max(1 - k ** 2.7, 0) ** (1 / 1.9), ball_mid + (toe_mid - ball_mid) * k
            if u < 0.13:
                h = float(np.interp(0.13, steps, half)) * max(1 - (1 - u / 0.13) ** 2.2, 0) ** 0.5
            box = (0.046 if boots else 0.041) * size
            t = max(float(np.interp(u, steps, tall)) + away * 0.8, box) if u > 0.35 else float(np.interp(u, steps, tall))
            if u > 0.86:
                t *= max(1 - ((u - 0.86) / 0.14) ** 2.6 * 0.55, 0)
            return max(h, 0) + (away * 0.75 if 0 < u < 1 else 0) * min(1, 12 * u, 12 * (1 - u)), m, t

        # Close steps at both ends, where it is round.
        cut = [0.5 - 0.5 * math.cos(math.pi * k / 40) for k in range(41)]
        sections = []
        for u in cut[1:-1]:
            h, m, t = last_at(u)
            s = back + u * length
            points = [place(s, m + h * x, z) for x in (-1, 1) for z in (-0.012 * size, 0.0, t * 0.30)]
            for k in range(1, 12):
                a = math.pi * k / 12
                x, z = math.cos(a), math.sin(a)
                points.append(place(s, m + h * math.copysign(abs(x) ** 0.8, x), t * (0.30 + 0.70 * abs(z) ** 0.8)))
            sections.append((u, points))
        shaft_front = float(((now[mine & (np.abs(rz - 0.125) < 0.012)][:, :2] - centre) @ ahead).max())
        for (u, a), (v, b) in zip(sections, sections[1:]):
            hull(a + b)
        # The shaft, from the ankle up: rings of the leg, less narrow than the leg is.
        lift, rings = 0.045 * size, []
        while lift < top + 0.02 * size:
            level = now[mine & (np.abs(now[:, 2] - lift) < 0.012 * size)][:, :2] - centre
            level = level[level @ ahead <= shaft_front + 0.004 * size]
            s, t = level @ ahead, level @ across
            rings.append((lift, (s.min() + s.max()) / 2, (t.min() + t.max()) / 2, (s.max() - s.min()) / 2 + away, (t.max() - t.min()) / 2 + away))
            lift += 0.016 * size
        if boots:
            wide_ring = max(r[4] for r in rings)
            rings = [(z, s, t, max(a, wide_ring * 0.98), max(b, wide_ring * 0.84)) for z, s, t, a, b in rings]
        # Down at the heel it has the width of the shoe itself, or there would be a step.
        heel_half, heel_mid, _ = last_at(0.16)
        joined_now = []
        for z, s, t, a, b in [(-0.012 * size, *rings[0][1:]), (0.015 * size, *rings[0][1:]), *rings]:
            k = min(max((z / size - 0.03) / 0.10, 0), 1)
            k = k * k * (3 - 2 * k)
            rear, fore = (back + 0.003 * size) * (1 - k) + (s - a) * k, s + a
            joined_now.append((z, (rear + fore) / 2, heel_mid * (1 - k) + t * k, (fore - rear) / 2, heel_half * 0.97 * (1 - k) + b * k))
        rings = joined_now
        rings = [[place(s + a * math.copysign(abs(math.cos(q)) ** 0.9, math.cos(q)), t + b * math.copysign(abs(math.sin(q)) ** 0.9, math.sin(q)), z) for q in (math.tau * k / 24 for k in range(24))] for z, s, t, a, b in rings]
        for a, b in zip(rings, rings[1:]):
            hull(a + b)
        ankle = float(((now[mine & (np.abs(rz - 0.10) < 0.012)][:, :2] - centre) @ ahead).mean())
        spines.append((place, ankle, float(np.interp((ankle - back) / length, steps, mid)), back, length, ball_mid))
        soles.append([(back + u * length, u, *last_at(u)[:2]) for u in cut])

    solid = bpy.data.meshes.new("Shell")
    shape.to_mesh(solid)
    shape.free()
    helper = bpy.data.objects.new("Shell", solid)
    home.objects.link(helper)
    even = helper.modifiers.new("Even", "REMESH")
    even.mode, even.voxel_size = "VOXEL", 0.0042 * size
    soft = helper.modifiers.new("Soft", "SMOOTH")
    soft.factor, soft.iterations = 0.5, 12
    graph = bpy.context.evaluated_depsgraph_get()
    made = bpy.data.meshes.new_from_object(helper.evaluated_get(graph))
    bpy.data.objects.remove(helper)
    bpy.data.meshes.remove(solid)
    shape = bmesh.new()
    shape.from_mesh(made)
    everything = lambda: shape.verts[:] + shape.edges[:] + shape.faces[:]
    bmesh.ops.bisect_plane(shape, geom=everything(), plane_co=(0, 0, top), plane_no=(0, 0, 1), clear_outer=True)
    hem = [e for e in shape.edges if e.is_boundary]
    # The part inside the sole is never seen.
    bmesh.ops.bisect_plane(shape, geom=everything(), plane_co=(0, 0, 0.0005 * size), plane_no=(0, 0, -1), clear_outer=True)
    hem = [e for e in hem if e.is_valid]
    skin_now = BVHTree.FromBMesh(shape)
    # A rolled rim that turns in.
    for out, up in ((0.0025, 0.002), (0.0, 0.0045), (-0.004, 0.003), (-0.005, -0.012)):
        grown = bmesh.ops.extrude_edge_only(shape, edges=hem)["geom"]
        hem = [g for g in grown if isinstance(g, bmesh.types.BMEdge)]
        for side in (1, -1):
            ring_now = [g for g in grown if isinstance(g, bmesh.types.BMVert) and g.co.x * side > 0]
            middle = sum((v.co for v in ring_now), Vector()) / max(len(ring_now), 1)
            for v in ring_now:
                away_now = Vector((v.co.x - middle.x, v.co.y - middle.y, 0)).normalized()
                v.co += away_now * out * size + Vector((0, 0, up * size - (v.co.z - top if up == 0.002 else 0)))

    for sole, (place, *_) in zip(soles, spines):
        # Deep under the heel and the ball, hollow between them, and up a little at the toe.
        def bottom(u):
            hollow = min(max((u - 0.30) / 0.012, 0), 1) * min(max((0.60 - u) / 0.14, 0), 1)
            return -raised + hollow * raised * 0.38 + max((u - 0.80) / 0.20, 0) ** 2 * raised * 0.35

        marks = sorted({0.0, *(u for _, u, _, _ in sole), 0.3, 0.306, 0.312, 1.0})
        start, long = sole[0][0], sole[-1][0] - sole[0][0]
        half_at = lambda u: float(np.interp(u, [q[1] for q in sole], [q[2] for q in sole]))
        mid_at = lambda u: float(np.interp(u, [q[1] for q in sole], [q[3] for q in sole]))
        walls = []
        # Height from the bottom (0) to the welt (1), and how far out.
        for high, out in ((0, -0.0015), (0.08, 0.0008), (0.70, 0.0004), (0.72, -0.0010), (0.78, -0.0010), (0.80, 0.0030), (0.98, 0.0032), (1.0, 0.0022), (1.0, -0.006)):
            row = []
            for hand in (-1, 1):
                for u in marks if hand < 0 else marks[::-1]:
                    low, high_z = bottom(u), 0.0045 * size
                    end = (max(1 - u / 0.04, 0) * -1 + max(1 - (1 - u) / 0.04, 0)) * (out + 0.002) * size
                    row.append(place(start + u * long + end, mid_at(u) + hand * max(half_at(u) + out * size, 0.0004), low + (high_z - low) * high))
            walls.append([shape.verts.new(p) for p in row])
        count_now, faces = len(walls[0]), []
        for a, b in zip(walls, walls[1:]):
            faces += [shape.faces.new((a[k - 1], a[k], b[k], b[k - 1])) for k in range(count_now)]
        for ends in (walls[0], walls[-1]):
            faces += [shape.faces.new((ends[k], ends[k + 1], ends[count_now - 2 - k], ends[count_now - 1 - k])) for k in range(count_now // 2 - 1)]
        for f in faces:
            f.material_index = 1

    if laced:
        for place, ankle, middle, back, length, ball_mid in spines:
            def spot(turn, off):
                """A place on the instep: how steep it looks up from the ankle, and how far beside the middle."""
                bend = max(math.cos(turn), 0) ** 2
                a = place(ankle, middle + off + (ball_mid - middle) * bend * 0.35, 0.05 * size)
                towards = place(ankle + math.cos(turn), middle + off + (ball_mid - middle) * bend * 0.35, 0.05 * size + math.sin(turn)) - a
                hit, normal, _, _ = skin_now.ray_cast(a, towards.normalized())
                return (hit, normal if normal.dot(towards) > 0 else -normal) if hit else None

            # Even steps over the instep, from behind the toes to just below the rim.
            path = [(q, spot(q, 0)) for q in np.linspace(0.05, 1.52, 90)]
            path = [(q, p[0]) for q, p in path if p and (p[0] - place(back, 0, 0)).dot(place(1, 0, 0) - place(0, 0, 0)) < length * (0.70 if boots else 0.76) and p[0].z < top - (0.012 if boots else 0.005) * size]
            far = [0.0]
            for (_, p), (_, q) in zip(path, path[1:]):
                far.append(far[-1] + (q - p).length)
            turn_at = lambda d: float(np.interp(d, far, [q for q, _ in path]))
            total = far[-1]
            gap, edge = 0.010 * size, 0.027 * size
            for hand in (-1, 1):
                rows = []
                for d in np.linspace(0, total, 30):
                    # Rounded at the lower end.
                    outer = gap + (edge - gap) * min(1, 0.45 + d / (0.02 * size) * 0.55)
                    row = [spot(turn_at(d), hand * (gap + (outer - gap) * k / 5)) for k in range(6)]
                    if all(row):
                        rows.append(row)
                panel(shape, rows, 0.0018 * size, 0)
            number_of = max(round((total - 0.014 * size) / (0.017 * size)), 3)
            holes = [[spot(turn_at(0.007 * size + (total - (0.014 if boots else 0.016) * size) * k / (number_of - 1)), hand * 0.0165 * size) for hand in (-1, 1)] for k in range(number_of)]
            holes = [h for h in holes if all(h)]
            for pair in holes:
                for p, n in pair:
                    a = n.orthogonal().normalized()
                    b = n.cross(a)
                    tube(shape, [p + n * 0.0021 * size + (a * math.cos(q) + b * math.sin(q)) * 0.0030 * size for q in (math.tau * k / 10 for k in range(10))], 0.0010 * size, 3, True, 5)
            thick = 0.0015 * size

            def cord(p, q, lift):
                line = []
                for k in range(9):
                    e = k / 8
                    at = p[0].lerp(q[0], e)
                    line.append(above(at, (0.0022 + lift * math.sin(math.pi * e)) * size + thick * 0.6, skin_now) if 0 < k < 8 else at + (p if k == 0 else q)[1] * 0.0014 * size)
                return line

            tube(shape, cord(holes[0][0], holes[0][1], 0.001), thick, 2)
            for a, b in zip(holes, holes[1:]):
                tube(shape, cord(a[0], b[1], 0.0008), thick, 2)
                tube(shape, cord(a[1], b[0], 0.0034), thick, 2)
            # The bow, lying on the last pair.
            (p, n), (q, m) = holes[-1]
            n = (n + m).normalized()
            knot = above((p + q) / 2, 0.0050 * size, skin_now)
            aside = (q - p).normalized()
            down = aside.cross(n).normalized()
            down = down if down.z < 0 else -down
            tube(shape, cord(holes[-1][0], holes[-1][1], 0.002), thick, 2)
            bow = 1.0 if boots else 0.72
            for hand in (-1, 1):
                loop = [knot + (aside * hand * 0.021 * math.sin(e / 2) ** 2 + down * (0.008 * math.sin(e / 2) ** 2 + 0.0055 * math.sin(e))) * bow * size for e in (math.pi * 2 * k / 16 for k in range(17))]
                tube(shape, [above(p, 0.0045 * size, skin_now) for p in loop], thick, 2)
                tail = [knot + (aside * hand * 0.016 * e + down * 0.032 * e ** 1.2) * bow * size for e in (k / 9 for k in range(10))]
                tube(shape, [above(p, 0.0048 * size, skin_now) for p in tail], thick, 2)
            tube(shape, [knot + aside * e * size + n * 0.0008 * size for e in (-0.003, -0.0015, 0, 0.0015, 0.003)], 0.0027 * size, 2, around=8)
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    shape.to_mesh(made)
    shape.free()
    made.set_sharp_from_angle(angle=math.radians(50))
    return made


def collar(cloth, kind, line, piece):
    """Cuts the neck of a top cleanly and gives it the collar such a top has."""
    a, b = line
    shape = bmesh.new()
    shape.from_mesh(cloth)
    level = Vector((0, -b, 1)).normalized()
    bmesh.ops.bisect_plane(shape, geom=shape.verts[:] + shape.edges[:] + shape.faces[:], plane_co=(0, 0, a), plane_no=level, clear_outer=True)
    rim = [v.co.copy() for v in shape.verts if any(e.is_boundary for e in v.link_edges) and abs((v.co - Vector((0, 0, a))).dot(level)) < 1e-4]
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    surface_now = BVHTree.FromBMesh(shape)
    middle = sum(rim, Vector()) / len(rim)
    # Around the neck by angle, 0 in front.
    turns = sorted((math.atan2(p.x - middle.x, -(p.y - middle.y)), (p - middle).length) for p in rim)
    angles, lengths = [t for t, _ in turns], [r for _, r in turns]
    angles, lengths = [angles[-1] - math.tau, *angles, angles[0] + math.tau], [lengths[-1], *lengths, lengths[0]]
    lengths = np.convolve(np.pad(np.interp(np.linspace(-math.pi, math.pi, 181)[:-1], angles, lengths), 6, "wrap"), np.ones(13) / 13, "valid")

    def base(turn):
        out = Vector((math.sin(turn), -math.cos(turn), 0))
        out.z = b * out.y
        reach = float(np.interp((turn + math.pi) % math.tau, np.linspace(0, math.tau, 181), np.append(lengths, lengths[0])))
        return middle + out.normalized() * reach, Vector((out.x, out.y, 0)).normalized()

    def sheet(rows, thick, closed):
        grid = [[shape.verts.new(p) for p in row] for row in rows]
        faces = []
        for low, high in zip(grid, grid[1:]):
            for k in range(0 if closed else 1, len(low)):
                faces.append(shape.faces.new((low[k - 1], low[k], high[k], high[k - 1])))
        bmesh.ops.recalc_face_normals(shape, faces=faces)
        bmesh.ops.solidify(shape, geom=faces, thickness=thick)

    skin_gap = 0.0035 * size
    if kind == "tshirt":
        # A knitted band, thick and rounded, that lies on the seam.
        rows = []
        for out, up in ((-0.002, -0.005), (0.0016, -0.0045), (0.0030, -0.001), (0.0032, 0.006), (0.0024, 0.0115), (0.0004, 0.0135), (-0.0016, 0.0115), (-0.002, 0.004)):
            row = []
            for k in range(120):
                p, r = base(math.tau * k / 120 - math.pi)
                row.append(shape.verts.new(above(p + (r * (out - 0.25 * max(up, 0)) + level * up) * size, max(0.0012 + out * 0.6, 0.0004) * size)))
            rows.append(row)
        for low, high in zip(rows, rows[1:]):
            for k in range(120):
                shape.faces.new((low[k - 1], low[k], high[k], high[k - 1]))
    else:
        steps = 100
        shirt = kind == "shirt"
        stand, open_at = (0.030, 0.05) if shirt else (0.046, 0.07)
        rows = []
        profile = [(e, 0.0) for e in np.linspace(-0.12, 1, 7)] + ([(1.0, f) for f in np.linspace(0.08, 1, 10)] if shirt else [])
        for e, f in profile:
            row = []
            for k in range(steps + 1):
                way_now = k / steps * 2 - 1
                opening = open_at + (0.30 * f if shirt else 0)
                turn = way_now * (math.pi - opening) + math.pi
                turn = (turn + math.pi) % math.tau - math.pi
                p, r = base(turn)
                # Lower in front, so that the chin is free.
                tall = stand * (1 - (0.22 if shirt else 0.30) * math.exp(-(turn / 0.8) ** 2))
                at = p + (r * (0.002 - 0.20 * tall * max(e, 0)) + level * tall * e) * size
                at = above(at, skin_gap + (0.0 if shirt else 0.004 * size))
                if f:
                    # Folded over: out, and down to where it lies on the cloth. Longer at the points.
                    fall = (0.040 + 0.026 * math.exp(-((abs(turn) - open_at) / 0.45) ** 2)) * size
                    bow = min(f / 0.14, 1)
                    at = at + r * (0.0055 * bow + 0.012 * f) * size + level * 0.0022 * math.sin(math.pi * min(f / 0.2, 1)) * size - Vector((0, 0, 1)) * fall * max(f - 0.06, 0)
                    at = above(at, 0.0045 * size, surface_now)
                row.append(at)
            rows.append(row)
        sheet(rows, (0.0018 if shirt else 0.0042) * size, False)
        # The strip where it closes, over the front down to the hem.
        half = (0.016 if shirt else 0.013) * size
        front_top = base(0)[0].z - 0.002 * size
        low_end = min(v.co.z for v in shape.verts if abs(v.co.x) < half) + 0.004 * size
        heights = np.linspace(front_top, low_end, 60)
        strip = []
        for z in heights:
            row = []
            for x in np.linspace(-half, half, 5):
                hit, normal, _, _ = surface_now.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)))
                row.append(hit if hit else None)
            strip.append(row)
        strip = [r for r in strip if all(r)]
        depth = np.array([[p.y for p in r] for r in strip])
        for _ in range(4):
            depth[1:-1] = np.minimum(depth[1:-1], (depth[:-2] + depth[1:-1] * 2 + depth[2:]) / 4)
        rows = []
        for r, ys in zip(strip, depth):
            rows.append([(Vector((p.x, y, p.z)), Vector((0, -1, 0))) for p, y in zip(r, ys)])
        panel(shape, rows, 0.0022 * size, 0)
        if shirt:
            spacing = max(round(0.085 * size / (heights[0] - heights[1])), 1)
            for r in rows[3::spacing]:
                p, n = r[2]
                for radius, deep, high in ((0.0056, 0.0022, 0.0044), (0.0038, 0.0044, 0.0038)):
                    ring_a, ring_b = ([shape.verts.new(p + (Vector((math.cos(q), 0, math.sin(q))) * radius * (1 if h == deep else 0.93) + n * h) * size) for q in (math.tau * k / 16 for k in range(16))] for h in (deep, high))
                    new = [shape.faces.new((ring_a[k - 1], ring_a[k], ring_b[k], ring_b[k - 1])) for k in range(16)] + [shape.faces.new(ring_b)]
                    for f in new:
                        f.material_index = 1
        else:
            # The teeth of the zip, as one dark line.
            tube(shape, [r[2][0] + Vector((0, -0.0024 * size, 0)) for r in rows[1:]], 0.0022 * size, 1)
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    shape.to_mesh(cloth)
    shape.free()
    cloth.shade_smooth()
    cloth.set_sharp_from_angle(angle=math.radians(55))


raised = 0.0
booted = any(p.get("kind") == "boots" for p in wardrobe)
for piece in wardrobe:
    kind = piece["kind"]
    away, times_smooth, folds, usual = KINDS[kind]
    away = away * min(max(float(piece.get("loose", 1)), 0.5), 3) * size
    chosen = covered(kind)
    if kind in ("shoes", "boots"):
        raised = max(raised, (0.017 if kind == "shoes" else 0.024) * size)
        cloth = footwear(kind, away, piece.get("laces") is not False)
        cloth.name = f"{name}_{kind.title()}"
    else:
        faces = [c for c in corners if all(chosen[i] for i in c)]
        used = np.array(sorted({i for c in faces for i in c}))
        new = np.full(count, -1)
        new[used] = range(len(used))
        faces = [[int(new[i]) for i in c] for c in faces]
        own = links[(new[links] >= 0).all(1)]
        own = new[own]
        sides = {}
        for c in faces:
            for a, b in zip(c, c[1:] + c[:1]):
                sides[(a, b)] = sides.get((a, b), 0) + 1
        rim = [(a, b) for a, b in sides if (b, a) not in sides]
        fixed = np.zeros(len(used), bool)
        fixed[[i for e in rim for i in e]] = True

        # The rim gets even first, along itself.
        points = now[used].astype("f8")
        joined = {}
        for a, b in rim:
            joined.setdefault(a, []).append(b)
            joined.setdefault(b, []).append(a)
        for _ in range(25):
            for i, mean in [(i, points[n].mean(0)) for i, n in joined.items()]:
                points[i] = points[i] * 0.5 + mean * 0.5
        out = normals[used].astype("f8")
        out = relax(out, own, 12, fixed)
        out /= np.linalg.norm(out, axis=1)[:, None]
        gap = np.full(len(used), away)
        if kind in ("trousers", "shorts"):
            # Close at the belt, below a shirt, and where it goes into boots.
            gap *= 0.3 + 0.7 * np.clip((0.90 - rz[used]) / 0.10, 0, 1)
            if booted:
                gap *= 0.15 + 0.85 * np.clip((rz[used] - 0.24) / 0.09, 0, 1)
        line = neckline(kind) if kind in NECKLINE else None
        if line is not None:
            # Close to the neck, and from there out over the shoulders.
            below = np.clip((line[0] + line[1] * now[used, 1] - now[used, 2]) / (0.055 * size), 0, 1)
            near_neck = (1 - below * below * (3 - 2 * below)) * (rx[used] < 0.15)
            gap = gap * (1 - near_neck) + 0.0045 * size * near_neck
        points = relax(points + out * gap[:, None], own, times_smooth, fixed)
        if line is not None:
            skin_near = relax(now[used] + normals[used] * gap[:, None], own, 6)
            points = points * (1 - near_neck[:, None]) + skin_near * near_neck[:, None]
        shaped = []
        for p, o, edge, away in zip(points, out, fixed, gap):
            p, o = Vector(p), Vector(o)
            crease = 0
            if folds and not edge:
                at = Vector((p.x * 11, p.y * 11, p.z * 24)) / size
                crease = (1 - abs(noise.noise(at)) * 2.4) * 0.5 + (1 - abs(noise.noise(at * 2.1)) * 2.4) * 0.22
            p = p + o * crease * folds * min(away * 0.30, 0.008 * size)
            for _ in range(2):
                p = above(p, away * 0.72)
            shaped.append(p)
        # The hem turns in, so that the cloth has a thickness.
        turned = {}
        for i in joined:
            turned[i] = len(shaped)
            shaped.append(shaped[i] - Vector(out[i]) * gap[i] * 0.75)
        faces += [[b, a, turned[a], turned[b]] for a, b in rim]
        cloth = bpy.data.meshes.new(f"{name}_{kind.title()}")
        cloth.from_pydata(shaped, [], faces)
        cloth.shade_smooth()
        if line is not None:
            collar(cloth, kind, line, piece)
            # Above the collar the neck is seen.
            chosen = chosen & (now[:, 2] < line[0] + line[1] * now[:, 1] + 0.004 * size)
    garment = bpy.data.objects.new(cloth.name, cloth)
    garment.parent = body
    home.objects.link(garment)
    label = f"{name}_{kind.title()}"
    cloth.materials.append(surface(label, str(piece.get("surface") or usual), piece.get("color"), float(piece.get("wear", 0.15)), float(piece.get("dirt", 0.1))))
    if kind in ("shoes", "boots"):
        cloth.materials.append(surface(f"{label}_Sole", "rubber", "#1b1a19", 0.3, 0.3))
        if piece.get("laces") is not False:
            cloth.materials.append(surface(f"{label}_Laces", "fabric", piece.get("laces_color") or "#2a2622", 0, 0.1))
            cloth.materials.append(surface(f"{label}_Eyelets", "metal", "#6f6a60", 0.2, 0.1))
    elif kind == "shirt":
        cloth.materials.append(surface(f"{label}_Buttons", "plastic", "#2b2a27", 0.1, 0))
    elif kind == "jacket":
        cloth.materials.append(surface(f"{label}_Zip", "metal", "#55534e", 0.2, 0.1))
    bpy.context.view_layer.update()
    fit_edges(garment, cloth=True)
    made.append(garment.name)
    # The skin below goes, except next to the hem, or it would show through.
    inside = chosen.copy()
    for _ in range(4):
        hit = inside[links]
        inside[links[~hit.all(1)].ravel()] = False
    under |= inside
if under.any():
    body.vertex_groups.new(name="Under clothes").add(np.nonzero(under)[0].tolist(), 1, "REPLACE")
    mask = body.modifiers.new("Under clothes", "MASK")
    mask.vertex_group, mask.invert_vertex_group = "Under clothes", True
root.location.z = raised
root["kinetics_human"] = json.dumps(made)
bpy.context.view_layer.update()
for o, place in kept:
    o.parent = root
    o.matrix_world = place

# Long hair lies on the clothes, not in them.
hair = bpy.data.objects.get(f"{name}_Hair")
if hair and hair.name in made and style in ("medium", "long"):
    spots, sides = [], []
    for o in (bpy.data.objects[m] for m in made if m.endswith(("_Tshirt", "_Shirt", "_Jacket"))):
        start = len(spots)
        spots += [v.co.copy() for v in o.data.vertices]
        sides += [[i + start for i in p.vertices] for p in o.data.polygons]
    tops = BVHTree.FromPolygons(spots, sides) if sides else None
    if tops:
        for v in hair.data.vertices:
            if v.co.z < where.z - 0.09 * size:
                v.co = above(v.co, random.uniform(0.004, 0.009) * size, tops)

# --- What Claude needs to dress it ---------------------------------------------------------------------------------
bpy.context.view_layer.update()


def ring(z, limit):
    """Width and depth of the trunk, or of one leg, at a height."""
    band = now[(np.abs(now[:, 2] - z) < 0.012 * size) & (np.abs(now[:, 0]) < limit)]
    return {"z": round(z, 3), "x": round(float(np.abs(band[:, 0]).max()), 3), "front_y": round(float(band[:, 1].min()), 3), "back_y": round(float(band[:, 1].max()), 3)} if len(band) else None


scale = height / 1.69
groups = {g.name: g.index for g in body.vertex_groups}
marks = {k: ring(h * scale, limit * scale) for k, h, limit in (("neck", 1.42, 0.09), ("shoulders", 1.36, 0.3), ("chest", 1.24, 0.2), ("waist", 1.03, 0.2), ("hips", 0.90, 0.22), ("knee", 0.47, 0.25), ("ankle", 0.09, 0.25))}
print("KINETICS " + json.dumps({
    "root": root.name, "objects": made, "height": height, "faces": "-Y", "pose": "A-pose",
    "eyes": [round(v, 3) for v in where], "at_heights": marks,
    "vertex_groups": sorted(groups), "shape_keys": shapes,
    "triangles": sum(len(p.vertices) - 2 for n in made for p in bpy.data.objects[n].data.polygons),
}))
