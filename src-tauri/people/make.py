"""Makes people.blend, the body that add_human puts in the scene. Only run again to change it:

    blender -b --factory-startup human_base_meshes_bundle.blend --python make.py

The bundle is Human Base Meshes 1.4.1 by Blender Studio (bodies by Dan Ulrich), CC0:
https://download.blender.org/demo/asset-bundles/human-base-meshes/
"""
import os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIZE = 4096
found = {sex: bpy.data.objects[f"GEO-body_{sex}_realistic"] for sex in ("male", "female")}
eyes = {sex: bpy.data.objects[f"GEO-body_{sex}_realistic.eye.L"] for sex in found}


def shape(sex, level):
    o = found[sex]
    o.modifiers[0].levels = o.modifiers[0].render_levels = level
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    return bpy.data.meshes.new_from_object(o.evaluated_get(graph))


def points(mesh, what="co"):
    flat = np.empty(len(mesh.vertices) * 3, "f")
    mesh.vertices.foreach_get(what, flat)
    return flat.reshape(-1, 3).astype("f8")


at = {sex: np.array(found[sex].matrix_world.inverted() @ eyes[sex].matrix_world.translation) for sex in found}
fine = {sex: shape(sex, 3) for sex in found}
mesh, female = shape("male", 1), points(shape("female", 1))
co, normal = points(mesh), points(mesh, "normal")
edges = np.empty(len(mesh.edges) * 2, "i")
mesh.edges.foreach_get("vertices", edges)
edges = edges.reshape(-1, 2)
eye = eyes["male"].data.copy()
scale = found["male"].matrix_world.inverted() @ eyes["male"].matrix_world
scale.translation = (0, 0, 0)
eye.transform(scale)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
scene = bpy.data.scenes.new("People")
for s in list(bpy.data.scenes):
    if s != scene:
        bpy.data.scenes.remove(s)
bpy.context.window.scene = scene

mesh.name = eye.name = "Human"
body = bpy.data.objects.new("Human", mesh)
eye.name = "Human_Eye"
ball = bpy.data.objects.new("Human_Eye", eye)
for o in (body, ball):
    o.data.materials.clear()
    scene.collection.objects.link(o)
mesh.shade_smooth()
eye.shade_smooth()


def smooth(values, times):
    """Spread over the neighbours, so that nothing on the skin has a border."""
    count = np.bincount(edges.ravel(), minlength=len(values)).astype("f8")
    for _ in range(times):
        total = np.zeros_like(values)
        np.add.at(total, edges[:, 0], values[edges[:, 1]])
        np.add.at(total, edges[:, 1], values[edges[:, 0]])
        values = (values + (total.T / count).T) / 2
    return values


def near(centre, reach):
    """1 at a place, softly 0 at the distance `reach` (one number, or one for each axis). On both sides of the body."""
    d = np.linalg.norm((np.abs(co * (1, 0, 0)) + co * (0, 1, 1) - centre) / np.asarray(reach, "f8"), axis=1)
    return np.clip(1 - d * d, 0, 1) ** 2


def between(value, low, high):
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


x, y, z = co.T
side = np.sign(x) * between(np.abs(x), 0, 0.012)
wrist, forearm = np.array((0.362, -0.038, 0.879)), np.array((0.09, -0.12, -0.2))
along = ((np.stack((np.abs(x), y, z), 1) - wrist) @ (forearm / np.linalg.norm(forearm)))
hand = (along > 0) & (np.abs(x) > 0.31)
arm = ~hand & (np.abs(x) > 0.19 + 0.09 * between(-z, -1.08, -0.97)) & (z > 0.84)
head = z > 1.452 + np.clip(y + 0.09, 0, 1) * 0.35
neck = ~head & (z > 1.395 + np.clip(y, 0, 1) * 0.3) & (np.abs(x) < 0.085)
leg = (z < 0.86 + 0.25 * np.abs(x)) & ~hand & ~arm
foot = leg & (z < 0.085)
regions = {"Head": head, "Neck": neck, "Arms": arm, "Hands": hand, "Legs": leg & ~foot, "Feet": foot}
regions["Torso"] = ~np.logical_or.reduce(list(regions.values()))
for name, inside in regions.items():
    print("REGION", name, int(inside.sum()))
    body.vertex_groups.new(name=name).add(np.nonzero(inside)[0].tolist(), 1, "REPLACE")

# What the skin is made of: red = lips, green = nails, blue = where blood shows, alpha = hair of the head.
lips = np.clip(near((0.0, -0.148, 1.5035), (0.031, 0.05, 0.0125)) * 2.4, 0, 1) * (y < -0.112)
tips = [(0.372, -0.177, 0.812), (0.421, -0.171, 0.745), (0.431, -0.150, 0.724), (0.429, -0.117, 0.717), (0.427, -0.068, 0.724)]
mirrored = np.stack((np.abs(x), y, z), 1)
backs = normal * np.stack((np.sign(x), np.ones_like(x), np.ones_like(x)), 1)
nails = np.zeros(len(co))
for i, tip in enumerate(tips):
    back = np.array((0.75, -0.6, 0.3) if i == 0 else (1, -0.25, 0.35))
    reach = np.linalg.norm(mirrored - tip, axis=1)
    nails = np.maximum(nails, (reach < 0.0125) * (backs @ (back / np.linalg.norm(back)) > 0.55))
blood = np.maximum.reduce([
    0.8 * near((0.045, -0.125, 1.537), 0.032), 0.9 * near((0, -0.16, 1.54), 0.018), 0.8 * near((0.085, -0.03, 1.555), 0.04),
    0.55 * near((0.033, -0.13, 1.572), 0.016), 0.35 * hand, 0.7 * np.maximum.reduce([near(t, 0.022) for t in tips]), 0.5 * foot,
])
blood = smooth(blood, 3)
line = 1.635 - 0.07 * between(y, -0.108, -0.055) - 0.075 * between(y, -0.02, 0.03)
hair = between(z, line - 0.006, line + 0.006) * (1 - np.clip(near((0.082, -0.03, 1.555), (0.03, 0.045, 0.05)) * 3, 0, 1))
zones = mesh.color_attributes.new("Zones", "FLOAT_COLOR", "POINT")
zones.data.foreach_set("color", np.stack((lips, smooth(nails, 0), blood, hair), 1).astype("f").ravel())
# Red = eyebrows, green = beard.
t = np.clip((np.abs(x) - 0.013) / 0.043, 0, 1)
middle = 1.5885 + 0.0075 * np.sin(np.pi * t**0.75 * 0.85) - 0.003 * t**4
brows = head * (y < -0.07) * (np.abs(x) > 0.011) * (np.abs(x) < 0.057) * np.clip(1.3 - np.abs(z - middle) / (0.0055 - 0.003 * t), 0, 1)
beard = head * (y < -0.02) * between(-z, -1.545 + 0.03 * between(y, -0.13, -0.09), -1.53 + 0.03 * between(y, -0.13, -0.09)) * (1 - lips)
fur = mesh.color_attributes.new("Fur", "FLOAT_COLOR", "POINT")
fur.data.foreach_set("color", np.stack((brows, smooth(beard, 6), brows * 0, brows * 0 + 1), 1).astype("f").ravel())
body.vertex_groups.new(name="Scalp").add(np.nonzero(hair > 0.5)[0].tolist(), 1, "REPLACE")

# Shapes to choose from, each from -1 to 1. They move softly around the parts of the face, so they can't break it.
flat = smooth(normal, 30)
flat /= np.linalg.norm(flat, axis=1)[:, None]
one = np.ones(len(co))
face = head * between(-y, 0.0, 0.05)


def move(weight, dx=0.0, dy=0.0, dz=0.0):
    """dx is away from the middle."""
    return weight[:, None] * np.stack((side * dx, one * dy, one * dz), 1)


eyelids = 1 - np.clip(near((0.033, -0.125, 1.574), (0.024, 0.04, 0.016)) * 3, 0, 1)
soft = {
    "Jaw width": move(near((0.058, -0.06, 1.495), (0.05, 0.075, 0.05)), dx=0.009),
    "Chin length": move(near((0, -0.13, 1.462), (0.06, 0.07, 0.035)), dz=-0.009),
    "Chin forward": move(near((0, -0.135, 1.468), (0.045, 0.06, 0.028)), dy=-0.009),
    "Cheekbones": move(near((0.058, -0.095, 1.553), (0.03, 0.05, 0.024)) * eyelids, dx=0.006, dy=-0.003),
    "Cheeks full": move(near((0.05, -0.095, 1.517), (0.034, 0.06, 0.036)), dx=0.009, dy=-0.003),
    "Nose width": move(near((0.017, -0.143, 1.535), (0.018, 0.03, 0.02)), dx=0.0045),
    "Nose length": move(near((0, -0.155, 1.537), (0.022, 0.034, 0.024)), dz=-0.006),
    "Nose size": move(near((0, -0.158, 1.545), (0.018, 0.03, 0.028)), dy=-0.007),
    "Nose bridge": move(near((0, -0.147, 1.565), (0.013, 0.03, 0.02)) * eyelids, dy=-0.005),
    "Lips full": move(near((0, -0.148, 1.512), (0.03, 0.04, 0.0095)), dy=-0.003, dz=0.0022) + move(near((0, -0.148, 1.494), (0.028, 0.04, 0.0095)), dy=-0.003, dz=-0.0022),
    "Mouth width": move(near((0.027, -0.13, 1.502), (0.02, 0.04, 0.02)), dx=0.005),
    "Brow heavy": move(near((0.028, -0.135, 1.592), (0.04, 0.05, 0.015)) * eyelids, dy=-0.005, dz=-0.0015),
    "Eyes open": move(near((0.033, -0.13, 1.5805), (0.018, 0.022, 0.0068)), dy=0.0004, dz=0.0034),
    "Forehead high": move(between(z, 1.60, 1.68) * head, dz=0.011),
    "Ears out": move(near((0.088, -0.02, 1.557), (0.022, 0.05, 0.045)), dx=0.010),
    "Neck thick": (near((0, -0.02, 1.425), (0.16, 0.16, 0.06)) * (np.abs(x) < 0.1))[:, None] * flat * 0.009,
    "Shoulders wide": move(between(np.abs(x), 0.05, 0.19) * between(z, 0.55, 1.38) * ~head * ~leg, dx=0.022),
}
trunk = regions["Torso"] * near((0, 0, 1.08), (0.4, 0.5, 0.36))
fat = 0.030 * trunk + 0.013 * leg * between(z, 0.12, 0.6) + 0.009 * arm + 0.007 * regions["Torso"] + 0.005 * neck
fat = fat + 0.007 * near((0.05, -0.08, 1.51), (0.05, 0.08, 0.05)) + 0.004 * near((0, -0.09, 1.455), (0.06, 0.06, 0.03))
soft["Weight"] = (smooth(fat * ~hand * ~foot, 25)[:, None]) * flat
body.shape_key_add(name="Basis")
for name, change in {"Female": female - co, **soft}.items():
    key = body.shape_key_add(name=name)
    key.slider_min = 0 if name == "Female" else -1
    key.value = 0
    key.data.foreach_set("co", (co + (change if name == "Female" else smooth(change, 2))).astype("f").ravel())
    print("SHAPE", name, round(float(np.linalg.norm(change, axis=1).max()) * 1000, 1), "mm")
for sex in at:
    body[f"eye_{sex}"] = at[sex].tolist()

# One sheet instead of many tiles, with more of it for the face and the hands.
bpy.context.view_layer.objects.active = body
body.select_set(True)
mesh.uv_layers[0].name = "UVMap"
uv = np.empty(len(mesh.loops) * 2, "f")
mesh.uv_layers[0].uv.foreach_get("vector", uv)
uv = uv.reshape(-1, 2)
corner = np.empty(len(mesh.loops), "i")
mesh.loops.foreach_get("vertex_index", corner)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.average_islands_scale()
bpy.ops.object.mode_set(mode="OBJECT")
tile = np.floor(uv).astype("i")
even = np.empty(len(mesh.loops) * 2, "f")
mesh.uv_layers[0].uv.foreach_get("vector", even)
even = even.reshape(-1, 2)
for t in np.unique(tile, axis=0):
    here = (tile == t).all(1)
    share = {n: round(float(r[corner[here]].mean()), 2) for n, r in regions.items() if r[corner[here]].mean() > 0.02}
    more = 2.0 if share.get("Head", 0) > 0.5 else 1.5 if share.get("Hands", 0) > 0.5 else 1
    print("TILE", t.tolist(), share, more)
    even[here] = (even[here] - even[here].mean(0)) * more + t * 20
mesh.uv_layers[0].uv.foreach_set("vector", even.ravel())
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, margin=0.004, shape_method="CONCAVE")
bpy.ops.object.mode_set(mode="OBJECT")

# The finest forms (nails, creases, tendons) go into a normal map.
scene.render.engine = "CYCLES"
scene.cycles.samples = 1
material = bpy.data.materials.new("Bake")
material.use_nodes = True
target = material.node_tree.nodes.new("ShaderNodeTexImage")
material.node_tree.nodes.active = target
for sex, detail in fine.items():
    low = body.copy()
    low.data = mesh.copy()
    if low.data.shape_keys:
        low.data.shape_keys.key_blocks["Female"].value = sex == "female"
    low.data.materials.append(material)
    high = bpy.data.objects.new("High", detail)
    detail.materials.clear()
    detail.shade_smooth()
    for o in (low, high):
        scene.collection.objects.link(o)
    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    image = bpy.data.images.new(f"Human_{sex}_Normal", SIZE, SIZE, is_data=True)
    target.image = image
    bpy.ops.object.bake(type="NORMAL", use_selected_to_active=True, cage_extrusion=0.003, max_ray_distance=0.006, margin=16)
    path = os.path.join(bpy.app.tempdir, image.name + ".jpg")
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 93
    image.filepath_raw, image.file_format = path, "JPEG"
    image.save(quality=93)
    bpy.data.images.remove(image)
    image = bpy.data.images.load(path)
    image.name = f"Human_{sex}_Normal"
    image.colorspace_settings.is_data = True
    image.pack()
    # No folder of this computer goes along.
    image.filepath_raw = f"//{image.name}.jpg"
    for packed in image.packed_files:
        packed.filepath = f"//{image.name}.jpg"
    image.use_fake_user = True
    print("NORMAL", sex, os.path.getsize(path))
    target.image = None
    for o in (low, high):
        bpy.data.objects.remove(o)

keep = {body, ball} | {i for i in bpy.data.images if i.name.startswith("Human_")}
bpy.data.libraries.write(os.path.join(HERE, "people.blend"), keep, compress=True)
print("SAVED", os.path.getsize(os.path.join(HERE, "people.blend")))
