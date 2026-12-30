"""Puts finished models of the library in the scene, each below an object of its own. The models themselves aren't touched."""
import json
import os
import shutil
import unicodedata

import bpy
from mathutils import Vector

WANTED = json.loads(r'''__INPUT__''')
BODY = json.loads(r'''__SKELETON__''')
FOLDER = WANTED["folder"]
KINDS = ("objects", "meshes", "materials", "images", "actions", "armatures", "collections", "scenes", "node_groups", "worlds", "cameras", "lights", "curves", "texts")

scene = bpy.context.scene
if bpy.context.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
if not scene.get("kinetics_from"):
    # What a new Blender starts with.
    for o in list(scene.objects):
        bpy.data.objects.remove(o)
    scene.render.fps, scene.render.fps_base = 30, 1
    scene.unit_settings.system = "METRIC"
there = list(scene.get("kinetics_from") or [])


def everything():
    return {k: set(getattr(bpy.data, k)) for k in KINDS}


def drop(before, keep=()):
    """What came along and isn't wanted."""
    new = [t for k in KINDS for t in set(getattr(bpy.data, k)) - before[k] if t not in keep]
    if new:
        bpy.data.batch_remove(new)


def plain(name):
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "_".join("".join(c if c.isalnum() else " " for c in name).title().split())[:28] or "Model"


def body_of(file):
    """A person of the app has its joints where the body says. Returns them and the body, or nothing."""
    before = everything()
    with bpy.data.libraries.load(file) as (inside, got):
        got.objects = [n for n in inside.objects if n.endswith("_Body")]
    found = None
    for o in got.objects:
        if o and o.type == "MESH" and len(o.data.vertices) == BODY["vertices"] and not found:
            scene.collection.objects.link(o)
            for m in o.modifiers:
                m.show_viewport = False
            bpy.context.view_layer.update()
            mesh = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            mesh.transform(o.matrix_world)
            mesh.materials.clear()
            points = mesh.vertices
            joints = {b["name"]: [round(v, 6) for v in sum((points[i].co * w for i, w in zip(b["points"], b["share"])), Vector())] for b in BODY["bones"] if "points" in b}
            found = joints, mesh
    drop(before, keep=[found[1]] if found else [])
    return found


def own_images(new, source, place):
    """The images of the model as files next to this one, so that every export finds them."""
    if not os.path.isdir(source):
        return
    os.makedirs(place, exist_ok=True)
    files = {}
    for file in os.listdir(source):
        shutil.copy2(os.path.join(source, file), place)
        files[os.path.splitext(file)[0]] = os.path.join(place, file)
    for material in new["materials"]:
        for node in material.node_tree.nodes if material.node_tree else ():
            name = node.type == "TEX_IMAGE" and node.image and os.path.splitext(node.image.name.split(".")[0])[0]
            if name and name in files:
                data = node.image.colorspace_settings.is_data
                node.image = bpy.data.images.load(files[name], check_existing=True)
                node.image.colorspace_settings.is_data = data
                if name.endswith("_ORM"):
                    material["kinetics_images"] = files[name][: -len("_ORM.jpg")]


WORDS = {  # as others call them
    "pelvis": "Hips", "hip": "Hips", "spine1": "Chest", "spine2": "UpperChest", "spine01": "Spine", "spine02": "Chest", "spine03": "UpperChest", "neck01": "Neck",
    "clavicle": "Shoulder", "collar": "Shoulder", "arm": "UpperArm", "forearm": "LowerArm", "wrist": "Hand", "thigh": "UpperLeg", "upleg": "UpperLeg",
    "leg": "LowerLeg", "calf": "LowerLeg", "shin": "LowerLeg", "knee": "LowerLeg", "ankle": "Foot", "toe": "Toes", "toebase": "Toes", "ball": "Toes",
}


def standard(name):
    """The name of a bone in the skeleton of the app, from what others call it."""
    word = name.split(":")[-1]
    low = word.lower()
    side = ""
    for mark, which in ((".l", "Left"), ("_l", "Left"), (".r", "Right"), ("_r", "Right")):
        if low.endswith(mark):
            side, word = which, word[:-2]
    for which in ("Left", "Right"):
        if not side and low.startswith(which.lower()):
            side, word = which, word[len(which):]
    key = "".join(c for c in word.lower() if c.isalnum())
    for finger in ("thumb", "index", "middle", "ring", "little", "pinky"):
        if key.startswith((finger, "hand" + finger)):
            rest = key.split(finger, 1)[1]
            step = {"metacarpal": 0, "proximal": 0, "intermediate": 1, "distal": 2, "1": 0, "2": 1, "3": 2, "01": 0, "02": 1, "03": 2}.get(rest)
            if finger == "thumb" and rest == "proximal" and "metacarpal" in name.lower():
                step = 1
            parts = ("Metacarpal", "Proximal", "Distal") if finger == "thumb" else ("Proximal", "Intermediate", "Distal")
            return None if step is None else side + ("Little" if finger == "pinky" else finger.title()) + parts[step]
    names = {b["name"].replace("Left", "").lower(): b["name"].replace("Left", "") for b in BODY["bones"] if not b["name"].startswith("Right")}
    found = names.get(key) or WORDS.get(key)
    full = side + found if found else None
    return full if full in {b["name"] for b in BODY["bones"]} else None


def guess(whole, file):
    """What can be known about somebody whose body was changed: the joints of a skeleton it has, and its lips."""
    joints = {}
    for o in whole:
        if o.type == "ARMATURE" and "kinetics_skeleton" not in o:
            for b in o.data.bones:
                name = standard(b.name)
                if name and name != "Root":
                    joints.setdefault(name, [round(v, 6) for v in o.matrix_world @ b.head_local])
    before = everything()
    if os.path.isfile(file):
        with bpy.data.libraries.load(file) as (inside, got):
            got.scenes = inside.scenes[:1]
        for o in got.scenes[0].objects if got.scenes else ():
            zones = o.type == "MESH" and o.data.attributes.get("Zones")
            if zones and "Mouth" not in joints:
                got.scenes[0].view_layers[0].update()
                lips = [o.matrix_world @ v.co for v, z in zip(o.data.vertices, zones.data) if z.color[0] > 0.4]
                if len(lips) > 40:
                    left, right = max(lips, key=lambda p: p.x), min(lips, key=lambda p: p.x)
                    joints["LeftMouthCorner"], joints["RightMouthCorner"] = list(left), list(right)
                    center = (left.x + right.x) / 2
                    near = [p for p in lips if abs(p.x - center) < 0.1 * (left.x - right.x)]
                    # Between the lips, where both of them reach furthest in.
                    front = min(p.y for p in near)
                    line = [p.z for p in near if p.y > front + 0.25 * (max(q.y for q in near) - front)]
                    joints["Mouth"] = [center, front, sum(line) / len(line)]
        drop(before)
    return joints if len(joints) > 3 else None


made = []
for source in WANTED["sources"]:
    if source["id"] in there:
        continue
    before = everything()
    name = plain(source["name"])
    folder = source["folder"]
    rigged = source["kind"] == "rig"
    if rigged:
        with bpy.data.libraries.load(os.path.join(folder, "model.blend")) as (inside, got):
            got.scenes = inside.scenes[:1]
        old = got.scenes[0]
        tops = [o for o in old.objects if not o.parent]
        whole = list(old.objects)
    else:
        bpy.ops.import_scene.gltf(filepath=os.path.join(folder, "model.glb"), bone_heuristic="BLENDER", disable_bone_shape=True)
        whole = [o for o in set(bpy.data.objects) - before["objects"] if o.name in scene.objects]
        tops = [o for o in whole if not o.parent]
    home = bpy.data.collections.new(name)
    scene.collection.children.link(home)
    for o in whole:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        home.objects.link(o)
    root = next((o for o in tops if o.get("kinetics_actor")), None) if rigged else None
    if root is None:
        root = bpy.data.objects.new(name, None)
        root.empty_display_size = 0.2
        home.objects.link(root)
        for o in tops:
            o.parent = root
    root.name = name
    root["kinetics_actor"] = source["id"]
    new = {k: set(getattr(bpy.data, k)) - before[k] for k in KINDS}
    # Movements belong to where they were made. What is animated here starts from rest.
    for o in whole:
        o.animation_data_clear()
        if o.type == "ARMATURE":
            for bone in o.pose.bones:
                bone.matrix_basis.identity()
    bpy.data.batch_remove([a for a in new["actions"]])
    if rigged:
        bpy.data.scenes.remove(old)
        for m in new["materials"]:
            prefix = m.get("kinetics_images")
            if prefix:
                place = os.path.join(FOLDER, "textures", name)
                os.makedirs(place, exist_ok=True)
                for kind in ("BaseColor", "Normal", "ORM", "Roughness", "Metallic"):
                    if os.path.isfile(f"{prefix}_{kind}.jpg"):
                        shutil.copy2(f"{prefix}_{kind}.jpg", place)
                m["kinetics_images"] = os.path.join(place, os.path.basename(prefix))
                for node in m.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image:
                        file = os.path.join(place, os.path.basename(bpy.path.abspath(node.image.filepath)))
                        if os.path.isfile(file):
                            node.image.filepath = file
    else:
        own_images(new, os.path.join(folder, "textures"), os.path.join(FOLDER, "textures", name))
        file = os.path.join(folder, "model.blend")
        person = body_of(file) if os.path.isfile(file) else None
        if person:
            root["kinetics_joints"] = json.dumps(person[0])
            person[1].name = f"{name}_Proxy"
            person[1].use_fake_user = True
            root["kinetics_proxy"] = person[1].name
        else:
            bpy.context.view_layer.update()
            known = guess(whole, file)
            if known:
                root["kinetics_joints"] = json.dumps(known)
    # Next to the ones that are there already.
    bpy.context.view_layer.update()

    def reach(objects):
        corners = [o.matrix_world @ Vector(c) for o in objects if o.type == "MESH" for c in o.bound_box]
        return (min(c.x for c in corners), max(c.x for c in corners), max(c.z for c in corners)) if corners else (0, 0, 0)

    others = [o for o in scene.objects if o not in whole and o.type == "MESH"]
    if others:
        left, right, top = reach(whole)
        root.location.x += reach(others)[1] - left + max(0.25 * (right - left), 0.15)
    there.append(source["id"])
    made.append(root.name)
scene["kinetics_from"] = there
for block in [i for i in bpy.data.images if not i.users]:
    bpy.data.images.remove(block)
bpy.context.view_layer.update()

actors = []
for root in [o for o in scene.objects if o.get("kinetics_actor")]:
    parts = [o for o in root.children_recursive if o.type == "MESH"]
    corners = [o.matrix_world @ Vector(c) for o in parts for c in o.bound_box]
    bones = next((o for o in root.children_recursive if o.type == "ARMATURE" and "kinetics_skeleton" in o), None)
    actors.append({
        "name": root.name, "objects": [o.name for o in parts][:60], "skeleton": bones.name if bones else None,
        "person": "kinetics_proxy" in root, "known_joints": sorted(json.loads(root.get("kinetics_joints") or "{}")) if "kinetics_proxy" not in root else "all",
        "low": [round(min(c[i] for c in corners), 3) for i in range(3)] if corners else None,
        "high": [round(max(c[i] for c in corners), 3) for i in range(3)] if corners else None,
    })
print("KINETICS " + json.dumps({"actors": actors, "new": made}))
