"""Gives a character the skeleton that all characters of the app have: the same names, the same axes, the same resting
pose. That is what makes one animation fit all of them. Eyes, lids, jaw and lips belong to it."""
import json
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

WANTED = json.loads(r'''__INPUT__''')
BODY = json.loads(r'''__SKELETON__''')
BONES = {b["name"]: b for b in BODY["bones"]}
ORDER = [b["name"] for b in BODY["bones"]]
FACE = [n for n in ORDER if n.endswith(("Eye", "Lid", "Lip", "MouthCorner", "Jaw"))]
LIMBS = {f"{s}{a}": f"{s}{b}" for s in ("Left", "Right") for a, b in (("UpperArm", "LowerArm"), ("LowerArm", "Hand"), ("UpperLeg", "LowerLeg"), ("LowerLeg", "Foot"))}
BLINK = (42.0, 8.0)
NEEDED = ("Hips", "Neck", "Head", "LeftUpperArm", "LeftLowerArm", "LeftHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "LeftToes", "LeftEye", "Mouth", "LeftMouthCorner")

if bpy.context.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.update()
actors = [o for o in bpy.context.scene.objects if o.get("kinetics_actor")]
actor = next((o for o in actors if o.name == WANTED.get("character")), actors[0] if len(actors) == 1 and not WANTED.get("character") else None)
if actor is None:
    raise ValueError(f"Which character? There is: {', '.join(o.name for o in actors)}")
to_actor = actor.matrix_world.inverted()
parts = [o for o in actor.children_recursive if o.type == "MESH" and not o.get("kinetics_mouth") and len(o.data.vertices)]
if not parts:
    raise ValueError("This character has no meshes.")
where_is = {o: to_actor @ o.matrix_world for o in parts}
rigid = {str(k): str(v) for k, v in (WANTED.get("rigid") or {}).items()}
for thing, bone in rigid.items():
    if thing not in {o.name for o in parts}:
        raise ValueError(f"There is no object {thing!r}. There is: {', '.join(o.name for o in parts)}")
    if bone not in BONES:
        raise ValueError(f"There is no bone {bone!r}. There is: {', '.join(ORDER)}")
notes = []


# --- Where the joints are --------------------------------------------------------------------------------------------
joints = {k: np.array(v) for k, v in json.loads(actor.get("kinetics_joints") or "{}").items()}
person = "kinetics_proxy" in actor
given = {}
for name, place in (WANTED.get("joints") or {}).items():
    if name not in BONES and name not in ("Mouth", "HeadTop"):
        raise ValueError(f"There is no joint {name!r}. There is: Mouth, HeadTop, {', '.join(ORDER)}")
    given[name] = np.array(to_actor @ Vector([float(v) for v in place]))
if not person:
    missing = [n for n in NEEDED if n not in given and n not in joints]
    if missing:
        raise ValueError(f"This isn't a person of the app, so measure these joints on the mesh and pass them in `joints`, in world metres: {', '.join(missing)}. The right side is mirrored from the left unless you pass it.")
for name, place in list(given.items()):
    if name.startswith("Left") and "Right" + name[4:] not in given:
        other = place * (-1, 1, 1) + (2 * given.get("Hips", np.zeros(3))[0], 0, 0)
        given["Right" + name[4:]] = other
for name in [n for n in joints if n.startswith("Left") and "Right" + n[4:] not in joints]:
    joints["Right" + name[4:]] = joints[name] * (-1, 1, 1)
if "HeadTop" in joints:
    given.setdefault("HeadTop", joints.pop("HeadTop"))
all_points = np.array([to_actor @ o.matrix_world @ Vector(c) for o in parts for c in o.bound_box])
top = given.get("HeadTop", (0, 0, all_points[:, 2].max()))[2]
if "Mouth" in joints:
    given.setdefault("Mouth", joints.pop("Mouth"))
joints.update({k: v for k, v in given.items() if k in BONES})
base = {n: np.array(b["at"], float) for n, b in BONES.items()}
seam = given.get("Mouth", (joints["UpperLip"] + joints["LowerLip"]) / 2 if "UpperLip" in joints else None)
joints["Root"] = np.array([joints["Hips"][0], 0.0, 0.0])
head = (top - joints["Head"][2]) / (BODY["height"] - base["Head"][2])
face = np.linalg.norm(joints["LeftEye"] - joints["RightEye"]) / np.linalg.norm(base["LeftEye"] - base["RightEye"]) if person else head
if not person:
    joints.setdefault("UpperLip", seam + (0, 0, 0.004 * head))
    joints.setdefault("LowerLip", seam - (0, 0, 0.004 * head))
    joints.setdefault("Jaw", joints["Head"] * (0.35, 0.35, 0.35) + (seam - (0, 0, 0)) * (0.65, 0, 0) + np.array((0, 0.65 * (joints["Head"][1] - 0.02 * head), 0.65 * (seam[2] + 0.03 * head))))
    for s in ("Left", "Right"):
        joints.setdefault(s + "UpperLid", joints[s + "Eye"])
        joints.setdefault(s + "LowerLid", joints[s + "Eye"])


def between(name, a, b):
    """On the way from one joint to another, as far as on the usual body."""
    way = base[b] - base[a]
    share = (base[name] - base[a]) @ way / (way @ way)
    joints.setdefault(name, joints[a] + (joints[b] - joints[a]) * share)


for name in ("Spine", "Chest", "UpperChest"):
    between(name, "Hips", "Neck")
for s in ("Left", "Right"):
    between(s + "Shoulder", "UpperChest", s + "UpperArm")
for name in ORDER:
    if name not in joints:
        # As on the usual body, seen from the bone before, in the size of this hand.
        parent = BONES[name]["parent"]
        side = name[:4] if name.startswith("Left") else name[:5]
        size = np.linalg.norm(joints[side + "Hand"] - joints[side + "LowerArm"]) / np.linalg.norm(base[side + "Hand"] - base[side + "LowerArm"])
        joints[name] = joints[parent] + (base[name] - base[parent]) * size
rest = {n: np.array(b["matrix"]) for n, b in BONES.items()}
length = {n: float(np.linalg.norm(np.subtract(b["to"], b["at"]))) for n, b in BONES.items()}
children = {n: [c for c in ORDER if BONES[c]["parent"] == n] for n in ORDER}


# --- The surface that decides which bone moves what ------------------------------------------------------------------
def geometry(mesh, matrix):
    co = np.empty(len(mesh.vertices) * 3, "f")
    mesh.vertices.foreach_get("co", co)
    no = np.empty(len(mesh.vertices) * 3, "f")
    mesh.vertices.foreach_get("normal", no)
    m = np.array(matrix)
    co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    no = no.reshape(-1, 3) @ np.linalg.inv(m[:3, :3])
    return co.astype(float), no / np.maximum(np.linalg.norm(no, axis=1, keepdims=True), 1e-9)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a + 1e-12), 0, 1)
    return t * t * (3 - 2 * t)


inner = [n for n in ORDER if n not in FACE and n != "Root"]
starts = np.array([joints[n] for n in inner])
ends = np.array([
    np.mean([joints[c] for c in children[n] if c not in FACE], axis=0) if [c for c in children[n] if c not in FACE] else np.array((joints[n][0], joints[n][1], top)) if n == "Head"
    else joints[n] + rest[n][:, 1] * length[n] * (top / BODY["height"]) for n in inner])
ARMS = [np.array([n.startswith(s) and not n.endswith(("Leg", "Foot", "Toes", "Eye", "Lid", "Corner")) for n in ORDER]) for s in ("Left", "Right")]
# How far from a bone the body itself can reach, as a part of the height.
girth = np.array([0.135 if n in ("Hips", "Spine", "Chest", "UpperChest") else 0.10 if n in ("Head", "Neck") or n.endswith("Shoulder") else 0.085 if n.endswith("UpperLeg") else 0.062 if n.endswith(("Leg", "Foot", "Toes", "UpperArm")) else 0.045 for n in inner]) * top


def to_bones(p):
    """How far points are from every bone, in girths of the body there."""
    way = ends - starts
    out = []
    for some in np.array_split(p, max(len(p) // 20000, 1)):
        t = np.clip(((some[:, None] - starts) * way).sum(2) / np.maximum((way * way).sum(1), 1e-9), 0, 1)
        out.append(np.linalg.norm(some[:, None] - (starts + way * t[..., None]), axis=2) / girth)
    return np.concatenate(out)


def pieces_of(o, co):
    """The parts of a mesh that hang together."""
    _, one = np.unique(np.round(co / (1e-5 * top)).astype(np.int64), axis=0, return_inverse=True)
    one = one.ravel()
    ed = np.empty(len(o.data.edges) * 2, "i")
    o.data.edges.foreach_get("vertices", ed)
    group = list(range(one.max() + 1))

    def first(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for a, b in one[ed].reshape(-1, 2).tolist():
        a, b = first(a), first(b)
        if a != b:
            group[a] = b
    label = np.array([first(i) for i in range(len(group))])[one]
    order = np.argsort(label, kind="stable")
    return np.split(order, np.nonzero(np.diff(label[order]))[0] + 1)


pieces, carried, cloth = {}, {}, set(WANTED.get("cloth") or [])
for o in parts:
    co, _ = geometry(o.data, where_is[o])
    pieces[o] = pieces_of(o, co)
    # What is mostly further away than any body reaches is carried, and doesn't bend.
    carried[o] = [o.name not in cloth and float(np.median(to_bones(co[p[:: max(len(p) // 400, 1)]]).min(1))) > 1.0 for p in pieces[o]]

view = bpy.context.view_layer
chosen, active = list(bpy.context.selected_objects), view.objects.active
temporary = []
proxy = bpy.data.meshes.get(actor.get("kinetics_proxy") or "")
if proxy:
    proxy = proxy.copy()
    proxy.transform(to_actor @ actor.matrix_world)
else:
    whole = bmesh.new()
    for o in parts:
        if o.name in rigid:
            continue
        copy = o.data.copy()
        copy.transform(where_is[o])
        first = len(whole.verts)
        whole.from_mesh(copy)
        whole.verts.ensure_lookup_table()
        # A backpack would only confuse which bone reaches where.
        gone = [whole.verts[first + int(i)] for p, taken in zip(pieces[o], carried[o]) if taken for i in p]
        bmesh.ops.delete(whole, geom=gone, context="VERTS")
        bpy.data.meshes.remove(copy)
    proxy = bpy.data.meshes.new("Kinetics proxy")
    whole.to_mesh(proxy)
    whole.free()
    skin = bpy.data.objects.new("Kinetics proxy", proxy)
    bpy.context.scene.collection.objects.link(skin)
    melt = skin.modifiers.new("Remesh", "REMESH")
    melt.mode, melt.voxel_size = "VOXEL", max(top, 0.05) / 220
    view.update()
    solid = bpy.data.meshes.new_from_object(skin.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(skin)
    bpy.data.meshes.remove(proxy)
    proxy = solid
    if not len(proxy.vertices):
        raise ValueError("The meshes of this character have no volume to find weights for.")
skin = bpy.data.objects.new("Kinetics proxy", proxy)
bpy.context.scene.collection.objects.link(skin)
temporary.append(skin)


def build(name, places, deform):
    """The skeleton itself. Every bone has the same axes on every character."""
    data = bpy.data.armatures.new(name)
    thing = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(thing)
    for o in view.objects:
        o.select_set(False)
    view.objects.active = thing
    thing.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in ORDER:
        if deform is not None and bone not in deform:
            continue
        e = data.edit_bones.new(bone)
        kids = [c for c in children[bone] if c not in FACE]
        size = length[bone]
        if len(kids) == 1:
            size = max(float((places[kids[0]] - places[bone]) @ rest[bone][:, 1]), 0.3 * float(np.linalg.norm(places[kids[0]] - places[bone])))
        elif bone in FACE or bone == "Head":
            size *= head
        elif bone.endswith(("Hand", "Toes", "Distal")):
            size *= float(np.linalg.norm(places[bone] - places[BONES[bone]["parent"]]) / np.linalg.norm(base[bone] - base[BONES[bone]["parent"]]))
        frame = Matrix(rest[bone].tolist()).to_4x4()
        frame.translation = Vector(places[bone])
        e.length = 0.1
        e.head, e.tail = (0, 0, 0), (0, max(size, 1e-4), 0)
        e.matrix = frame
        parent = BONES[bone]["parent"]
        while parent and parent not in data.edit_bones:
            parent = BONES[parent]["parent"]
        e.parent = data.edit_bones[parent] if parent else None
        e.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    return thing


# Blender finds how far each bone reaches. Here the bones lie as this character stands, whatever its pose.
usual = dict(rest)
for bone, end in LIMBS.items():
    way = joints[end] - joints[bone]
    turn = Vector(rest[bone][:, 1]).rotation_difference(Vector(way)).to_matrix()
    rest[bone] = np.array(turn) @ rest[bone]
finder = build("Kinetics finder", joints, [n for n in ORDER if n not in FACE and n != "Root"])
rest = usual
temporary.append(finder)
for o in view.objects:
    o.select_set(o in (skin, finder))
view.objects.active = finder
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
count = len(proxy.vertices)
weights = np.zeros((count, len(ORDER)))
groups = {g.index: ORDER.index(g.name) for g in skin.vertex_groups if g.name in ORDER}
for v in proxy.vertices:
    for g in v.groups:
        if g.group in groups:
            weights[v.index, groups[g.group]] = g.weight
spots, normals = geometry(proxy, Matrix())
total = weights.sum(1)
lost = total < 1e-4
if lost.mean() > 0.5:
    notes.append("Blender found no weights by heat, so distance to the bones was used. Look closely at armpits, crotch and fingers.")
if lost.any():
    far = to_bones(spots[lost]) * girth
    near = 1 / np.maximum(far, 0.002 * top) ** 4
    near[near < near.max(1, keepdims=True) * 0.05] = 0
    weights[np.ix_(np.nonzero(lost)[0], [ORDER.index(n) for n in inner])] = near
if not person:
    # Where an arm touches the side the melted copy has grown together. A bone far away has no say there.
    far = to_bones(spots)
    beyond = far / np.maximum(far.min(1, keepdims=True), 0.35)
    weights[:, [ORDER.index(n) for n in inner]] *= 1 - smooth(1.5, 2.3, beyond) * 0.999
weights /= np.maximum(weights.sum(1, keepdims=True), 1e-9)
I = {n: i for i, n in enumerate(ORDER)}
faces = [tuple(p.vertices) for p in proxy.polygons]
if not person:
    # The melted copy has no lips or lids. The mesh with the mouth takes its place, as fine as it is.
    beside = [(o, *geometry(o.data, where_is[o])) for o in parts if o.name not in rigid]
    owner, co, no = min(beside, key=lambda b: np.sort(np.linalg.norm(b[1] - seam, axis=1))[: 12].mean())
    old = BVHTree.FromPolygons([Vector(p) for p in spots], faces)
    w = np.empty((len(co), len(ORDER)))
    for i, p in enumerate(co):
        hit, _, f, _ = old.find_nearest(p)
        ring = list(faces[f])
        part = 1 / np.maximum(np.linalg.norm(spots[ring] - np.array(hit), axis=1), 1e-6 * top)
        w[i] = part @ weights[ring] / part.sum()
    new = [tuple(p.vertices) for p in owner.data.polygons]
    fine = BVHTree.FromPolygons([Vector(p) for p in co], new)
    apart = np.array([fine.find_nearest(p)[3] > 0.012 * top for p in spots])
    faces = [tuple(len(co) + i for i in f) for f in faces if all(apart[i] for i in f)]
    faces = new + faces
    spots, normals, weights = np.concatenate([co, spots]), np.concatenate([no, normals]), np.concatenate([w, weights])
    used = np.zeros(len(spots), bool)
    used[[i for f in faces for i in f]] = True
    # Points without a face are of no use, and far away they are never the nearest.
    spots[~used] = (0, 0, -100 * top)
    count = len(spots)

# --- The face --------------------------------------------------------------------------------------------------------
# Above the neck nothing else pulls: ears and hair don't follow a shoulder.
pivot, corner = joints["Jaw"], joints["LeftMouthCorner"]
middle = seam[0]
wide = max(abs(corner[0] - middle), 1e-4)
rel = spots - pivot
down = np.degrees(np.arctan2(-rel[:, 2], -rel[:, 1]))
line = lambda p: math.degrees(math.atan2(-(p[2] - pivot[2]), -(p[1] - pivot[1])))
aside = np.abs(spots[:, 0] - middle)
below = down - (line(seam) + (line(corner) - line(seam)) * np.clip(aside / wide, 0, 1) ** 2)
soft = 5 + 11 * smooth(wide, wide + 0.03 * face, aside)
cheek = smooth(-soft, soft, below)
# Lips that touch are told apart by the way they face.
sharp = np.where(np.abs(below) < 2.5, normals[:, 2] > 0, below > 0) * 1.0
front = -rel[:, 1] > 0.004 * face
inside_mouth = 1 - smooth(0.68, 1.0, aside / wide)
jaw = np.where(front, sharp * inside_mouth + cheek * (1 - inside_mouth), 0)
jaw *= 1 - smooth(41, 66, down)
jaw *= smooth(0.0, 0.03 * face, -rel[:, 1])
of_head = weights[:, I["Head"]] + weights[:, I["Neck"]]
jaw *= of_head

# Whether the lips are apart there: surfaces that face each other at the seam.
near_seam = np.linalg.norm((spots - seam) * (0.6, 1, 1), axis=1) < 0.009 * face
opening = bool(near_seam.any() and (normals[near_seam, 2] > 0.5).sum() > 3 and (normals[near_seam, 2] < -0.5).sum() > 3)
if not opening:
    jaw *= 0.0
    notes.append("The mouth has no opening in this mesh, so the lips can't part. Cut one and call this again, or pin a separate jaw or mouth object to Jaw with `rigid`.")


def spot(name, wide_by):
    return np.exp(-(((spots - joints[name]) / (np.array(wide_by) * face)) ** 2).sum(1))


lips = {}
if opening:
    upper = (1 - jaw / np.maximum(of_head, 1e-9)) * of_head
    lips["UpperLip"] = 0.75 * spot("UpperLip", (0.014, 0.014, 0.009)) * upper * (jaw < 0.3 * of_head)
    lips["LowerLip"] = 0.75 * spot("LowerLip", (0.014, 0.014, 0.009)) * jaw * (jaw > 0.7 * of_head)
for s in ("Left", "Right"):
    lips[s + "MouthCorner"] = 0.6 * spot(s + "MouthCorner", (0.0085, 0.016, 0.0095)) * of_head

lids = {}
for s in ("Left", "Right"):
    eye = joints[s + "Eye"]
    r = (spots - eye) / face
    far = np.linalg.norm(r, axis=1)
    close = (far < 0.027) & (r[:, 1] < 0.004)
    up = np.degrees(np.arctan2(r[:, 2], np.maximum(-r[:, 1], 1e-6)))
    turn = np.degrees(np.arctan2(r[:, 0], np.maximum(-r[:, 1], 1e-6)))
    edges = {}
    for a in range(-60, 61, 5):
        ring = np.sort(up[close & (far < 0.0145) & (np.abs(turn - a) < 5) & (np.abs(up) < 70)])
        if len(ring) > 6:
            gaps = np.diff(ring)
            k = int(np.argmax(gaps))
            if gaps[k] > 5:
                edges[a] = (ring[k], ring[k + 1])
    if len(edges) < 4:
        notes.append(f"No opening found at the {s.lower()} eye, so its lids don't move. Lids that are objects of their own can be pinned with `rigid` to {s}UpperLid and {s}LowerLid.")
        continue
    at = sorted(edges)
    low = np.interp(turn, at, [edges[a][0] for a in at])
    high = np.interp(turn, at, [edges[a][1] for a in at])
    # At the corners the lids meet.
    end = smooth(at[0] - 12, at[0] + 4, turn) * (1 - smooth(at[-1] - 4, at[-1] + 12, turn))
    gap = np.clip(high - low, 0, None) * end
    fade = 1 - smooth(0.0158, 0.0225, far)
    split = (high + low) / 2
    lids[s + "UpperLid"] = close * (up > split) * np.clip(gap * 0.86 / BLINK[0], 0, 1) * (1 - smooth(high + 5, high + 36, up)) * fade * of_head
    lids[s + "LowerLid"] = close * (up <= split) * np.clip(gap * 0.16 / BLINK[1], 0, 1) * (1 - smooth(-low + 5, -low + 30, -up)) * fade * of_head

for name, value in lips.items():
    weights[:, I[name]] = value
extra = sum(lips.values())
weights[:, I["Jaw"]] = np.maximum(jaw - extra * jaw / np.maximum(of_head, 1e-9), 0)
for name, value in lids.items():
    weights[:, I[name]] = value
taken = weights[:, [I[n] for n in FACE]].sum(1)
share = np.where(of_head > 1e-6, np.clip((of_head - taken) / np.maximum(of_head, 1e-9), 0, 1), 1)
weights[:, I["Head"]] *= share
weights[:, I["Neck"]] *= share
weights /= np.maximum(weights.sum(1, keepdims=True), 1e-9)


# --- Onto the meshes of the character --------------------------------------------------------------------------------
points = KDTree(count)
for i, p in enumerate(spots):
    points.insert(p, i)
points.balance()
surface = BVHTree.FromPolygons([Vector(p) for p in spots], faces)
arm = bpy.data.objects.get(actor.get("kinetics_bones") or "")
if arm:
    # Again, in place of the one before.
    old = arm.data
    for o in parts:
        for m in [m for m in o.modifiers if m.type == "ARMATURE"]:
            o.modifiers.remove(m)
        o.vertex_groups.clear()
    for o in [o for o in actor.children_recursive if o.get("kinetics_mouth")]:
        bpy.data.objects.remove(o)
    keep = [(o, o.matrix_world.copy()) for o in arm.children]
    for o, where in keep:
        o.parent, o.matrix_world = actor, where
    bpy.data.objects.remove(arm)
    bpy.data.armatures.remove(old)
    view.update()


def touching(things):
    """Which of these have anything to do with each other, as numbers of groups."""
    if not things:
        return np.zeros(0, int)
    lows, highs = np.array([p[2] for p in things]), np.array([p[3] for p in things])
    label = np.arange(len(things))
    for i in range(len(things)):
        near = np.nonzero((lows <= highs[i]).all(1) & (highs >= lows[i]).all(1))[0]
        for other in np.unique(label[near]):
            label[label == other] = label[i]
    return label


eyeballs = []


def settle(loose):
    """What hangs on a belt next to a hand belongs to the belt, and a button doesn't bend. Pieces that touch each
    other decide together which part of the body they go with."""
    small, loads = [], []
    for o, co, w in loose:
        for piece, taken in zip(pieces[o], carried[o]):
            low, high = co[piece].min(0), co[piece].max(0)
            ball = next((s for s in ("Left", "Right") if np.linalg.norm((low + high) / 2 - joints[s + "Eye"]) < 0.011 * face and 0.012 * face < (high - low).max() < 0.05 * face), None)
            if ball:
                w[piece] = 0
                w[piece, I[ball + "Eye"]] = 1
                eyeballs.append(o.name)
                continue
            if taken:
                loads.append((w, piece, low - 0.004 * top, high + 0.004 * top, co[piece]))
            elif (high - low).max() < 0.22 * top:
                small.append((w, piece, low - 0.002 * top, high + 0.002 * top, (high - low).max() / top))
    # A load goes with the one bone it is held by: the back, or a hand that is really at it.
    of_hand = np.array([ARMS[0][I[n]] or ARMS[1][I[n]] for n in inner])
    label = touching(loads)
    for cluster in np.unique(label):
        members = [loads[i] for i in np.nonzero(label == cluster)[0]]
        far = to_bones(np.concatenate([co[:: max(len(co) // 1500, 1)] for *_, co in members]))
        near = far.min(0)
        held = near[of_hand].min() < 0.8 and near[~of_hand].min() > 1.1
        allowed = of_hand if held else ~of_hand
        score = np.where(allowed, np.sort(far, axis=0)[: max(len(far) // 20, 1)].mean(0), 99)
        bone = inner[int(np.argmin(score))]
        if held:
            bone = ("Left" if bone.startswith("Left") else "Right") + "Hand"
        elif bone.endswith("Shoulder"):
            bone = "UpperChest"
        for w, p, *_ in members:
            w[p] = 0
            w[p, I[bone]] = 1
    if not small:
        return
    label = touching(small)
    zones = np.array([*ARMS, ~(ARMS[0] | ARMS[1])])
    for cluster in np.unique(label):
        members = [small[i] for i in np.nonzero(label == cluster)[0]]
        votes = sum((w[p] @ zones.T).sum(0) for w, p, *_ in members)
        main = zones[int(np.argmax(votes))]
        mean = sum((w[p] * main).sum(0) for w, p, *_ in members)
        mean /= mean.sum()
        for w, p, _, _, reach in members:
            own = w[p] * main
            sums = own.sum(1, keepdims=True)
            own = np.where(sums > 0.02, own / np.maximum(sums, 1e-9), mean)
            w[p] = own.mean(0) if reach < 0.05 else own


def weights_for(o, co, no):
    if o.name in rigid:
        w = np.zeros((len(co), len(ORDER)))
        w[:, I[rigid[o.name]]] = 1
        return w
    for s in ("Left", "Right"):
        # A ball in its socket turns as a whole.
        box = (co.min(0) + co.max(0)) / 2
        if np.linalg.norm(box - joints[s + "Eye"]) < 0.011 * face and np.ptp(co, axis=0).max() < 0.05 * face:
            w = np.zeros((len(co), len(ORDER)))
            w[:, I[s + "Eye"]] = 1
            eyeballs.append(o.name)
            return w
    w = np.empty((len(co), len(ORDER)))
    exact = 0
    for i, p in enumerate(co):
        place, k, far = points.find(p)
        if far < 2e-4 * top:
            # Lips that touch are in the same place and only face other ways.
            same = [n for _, n, _ in points.find_n(p, 6) if np.linalg.norm(spots[n] - p) < far + 1.5e-4 * top]
            k = max(same, key=lambda n: normals[n] @ no[i])
            w[i] = weights[k]
            exact += 1
            continue
        hit, _, f, _ = surface.find_nearest(p)
        ring = faces[f]
        part = 1 / np.maximum(np.linalg.norm(spots[list(ring)] - np.array(hit), axis=1), 1e-6 * top)
        w[i] = part @ weights[list(ring)] / part.sum()
    if exact < 0.5 * len(co):
        soft_ones.append((o, co, w))
    return w


def soften(o, co, w):
    # Clothes bend softer than the body below them. Points in the same place stay together.
    _, one = np.unique(np.round(co / (1e-5 * top)).astype(np.int64), axis=0, return_inverse=True)
    one = one.ravel()
    many = one.max() + 1
    sums, n = np.zeros((many, len(ORDER))), np.bincount(one, minlength=many)[:, None]
    np.add.at(sums, one, w)
    w1 = sums / n
    ed = np.empty(len(o.data.edges) * 2, "i")
    o.data.edges.foreach_get("vertices", ed)
    ed = np.unique(np.sort(one[ed].reshape(-1, 2), axis=1), axis=0)
    ed = ed[ed[:, 0] != ed[:, 1]]
    links = np.bincount(ed.ravel(), minlength=many)[:, None]
    for _ in range(4):
        around = np.zeros_like(w1)
        np.add.at(around, ed[:, 0], w1[ed[:, 1]])
        np.add.at(around, ed[:, 1], w1[ed[:, 0]])
        w1 = np.where(links > 0, 0.5 * w1 + 0.5 * around / np.maximum(links, 1), w1)
    w = w1[one]
    return w


soft_ones, all_weights = [], {}
for o in parts:
    if o.data.users > 1:
        o.data = o.data.copy()
    co, no = geometry(o.data, where_is[o])
    all_weights[o] = weights_for(o, co, no)
settle(soft_ones)
for o, co, w in soft_ones:
    if not all(carried[o]):
        all_weights[o] = soften(o, co, w)

# Every character rests in the same pose. One made with the arms out is brought into it.
moves = {n: np.eye(4) for n in ORDER}
most = 0.0
for name in ORDER:
    parent = BONES[name]["parent"]
    own = np.eye(4)
    if name in LIMBS:
        way = moves[parent][:3, :3] @ (joints[LIMBS[name]] - joints[name])
        turn = Vector(way).rotation_difference(Vector(rest[name][:, 1]))
        own[:3, :3] = np.array(turn.to_matrix())
        most = max(most, math.degrees(turn.angle))
    elif name.endswith("Foot"):
        # The sole stays flat.
        own[:3, :3] = moves[parent][:3, :3].T
    if parent:
        at = moves[parent] @ np.append(joints[name], 1)
        own[:3, 3] = at[:3] - own[:3, :3] @ at[:3]
    moves[name] = own @ moves[parent] if parent else own
turned = most > 0.5
sink = np.mean([(moves[s + "Foot"] @ np.append(joints[s + "Foot"], 1))[2] - joints[s + "Foot"][2] for s in ("Left", "Right")])
for name in ORDER[1:]:
    moves[name][2, 3] -= sink
if most > 12:
    notes.append("The arms or legs were brought into the resting pose that all characters share.")
settled = {n: (moves[BONES[n]["parent"]] @ np.append(p, 1))[:3] if BONES[n]["parent"] else p for n, p in joints.items() if n in BONES}
stack = np.array([moves[n] for n in ORDER])
# The next time this is called, the body and its joints are where they are now.
kept = {n: p.tolist() for n, p in settled.items() if n != "Root"}
if not person:
    kept["Mouth"] = (moves["Head"] @ np.append(seam, 1))[:3].tolist()
    kept["HeadTop"] = (moves["Head"] @ (0, joints["Head"][1], top, 1))[:3].tolist()
elif turned:
    body = bpy.data.meshes[actor["kinetics_proxy"]]
    mixed = np.einsum("vb,bij->vij", weights / np.maximum(weights.sum(1, keepdims=True), 1e-9), stack)
    body.vertices.foreach_set("co", np.einsum("vij,vj->vi", mixed, np.column_stack([spots, np.ones(len(spots))]))[:, :3].astype("f").ravel())
    body.update()
actor["kinetics_joints"] = json.dumps(kept)

for o in actor.children_recursive:
    if o.name == "Skeleton":
        o.name = "Skeleton before"
arm = build("Skeleton", settled, None)
arm["kinetics_skeleton"] = 1
arm["kinetics_height"] = float(settled["Hips"][2])
arm.show_in_front = True
arm.data.display_type = "STICK"
arm.data.bones["Root"].use_deform = False
actor["kinetics_bones"] = arm.name
home = next((c for c in actor.users_collection), bpy.context.scene.collection)
home.objects.link(arm)
bpy.context.scene.collection.objects.unlink(arm) if arm.name in bpy.context.scene.collection.objects and home != bpy.context.scene.collection else None
arm.parent = actor
arm.matrix_parent_inverse.identity()


def bind(o, w):
    """At most four bones to a point, which is what engines take."""
    order = np.argsort(-w, axis=1)[:, :4]
    best = np.take_along_axis(w, order, 1)
    best[best < 0.01] = 0
    best /= np.maximum(best.sum(1, keepdims=True), 1e-9)
    o.vertex_groups.clear()
    table = {}
    for k in range(4):
        for b in np.unique(order[:, k]):
            on = np.nonzero((order[:, k] == b) & (best[:, k] > 0))[0]
            if len(on):
                group = table.get(b) or table.setdefault(b, o.vertex_groups.new(name=ORDER[b]))
                values = np.round(best[on, k], 3)
                for value in np.unique(values):
                    group.add(on[values == value].tolist(), float(value), "REPLACE")
    for m in [m for m in o.modifiers if m.type == "ARMATURE"]:
        o.modifiers.remove(m)
    o.modifiers.new("Skeleton", "ARMATURE").object = arm
    o.parent, o.parent_type, o.parent_bone = arm, "OBJECT", ""
    o.constraints.clear()
    o.matrix_parent_inverse.identity()
    o.matrix_basis.identity()


for o in parts:
    co, _ = geometry(o.data, where_is[o])
    w = all_weights[o]
    if turned:
        mix = np.einsum("vb,bij->vij", w, stack)
        co = np.einsum("vij,vj->vi", mix, np.column_stack([co, np.ones(len(co))]))[:, :3]
    if where_is[o].determinant() < 0:
        o.data.flip_normals()
    o.data.transform(where_is[o])
    if turned:
        o.data.vertices.foreach_set("co", co.astype("f").ravel())
        o.data.update()
    bind(o, w)


# --- Teeth and tongue ------------------------------------------------------------------------------------------------
def simple(name, color, rough):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    n = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    n.inputs["Base Color"].default_value, n.inputs["Roughness"].default_value = (*color, 1), rough
    return m


def mouth_part(name, bm, materials, bone):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in materials:
        mesh.materials.append(m)
    mesh.shade_smooth()
    o = bpy.data.objects.new(name, mesh)
    o["kinetics_mouth"] = 1
    home.objects.link(o)
    w = np.zeros((len(mesh.vertices), len(ORDER)))
    w[:, I[bone]] = 1
    bind(o, w)


if opening and WANTED.get("mouth", True):
    enamel, gum, flesh = simple("Teeth", (0.88, 0.83, 0.74), 0.2), simple("Gums", (0.42, 0.10, 0.09), 0.4), simple("Tongue", (0.45, 0.11, 0.10), 0.45)
    where = settled["UpperLip"] * 0.5 + settled["LowerLip"] * 0.5
    size = face
    widths = (4.2, 3.4, 3.9, 3.5, 3.5, 4.8, 4.8)  # half of the front tooth to the molars, in millimetres
    for upper in (True, False):
        bm = bmesh.new()
        k = 1.0 if upper else 0.9
        arch = lambda s: Vector((23.5 * k * math.sin(s), 31 * k * (1 - math.cos(s) ** 0.8) if s < math.pi / 2 else 31 * k, 0))
        steps = [arch(i / 200 * math.pi / 2) for i in range(201)]
        run = [0.0]
        for a, b in zip(steps, steps[1:]):
            run.append(run[-1] + (b - a).length)
        at = 0.0
        for number, half in enumerate(widths):
            wide_tooth = half * 2 * k * 0.98 if number else 8.2 * k
            wide_tooth = min(wide_tooth, 9)
            i = min(range(201), key=lambda j: abs(run[j] - (at + wide_tooth / 2)))
            at += wide_tooth
            if at > run[-1] + 1:
                break
            ahead = (steps[min(i + 1, 200)] - steps[max(i - 1, 0)]).normalized()
            tall = 9.0 if number < 3 else 7.0
            deep = 3.2 if number < 3 else 7.5
            for mirror in (1, -1):
                one = bmesh.new()
                bmesh.ops.create_cube(one, size=1)
                bmesh.ops.bevel(one, geom=list(one.edges), offset=0.22, segments=2, affect="EDGES", profile=0.6)
                for v in one.verts:
                    p = v.co.copy()
                    p.x *= wide_tooth * (1 if (p.z > 0) != upper else 0.86)
                    p.y *= deep * (0.45 if number < 3 and (p.z > 0) != upper else 1)
                    p.z = p.z * tall + (tall / 2 - 3.0 if upper else -tall / 2 + (0.6 if number < 3 else -0.6))
                    q = steps[i] + ahead * p.x + Vector((-ahead.y, ahead.x, 0)) * p.y + Vector((0, 0, p.z))
                    v.co = Vector((q.x * mirror, q.y, q.z))
                tooth = bpy.data.meshes.new("Tooth")
                one.to_mesh(tooth)
                one.free()
                bm.from_mesh(tooth)
                bpy.data.meshes.remove(tooth)
        # The gum runs along the roots.
        rows = []
        for side_of in [-1, 1]:
            for j in (range(200, 0, -10) if side_of < 0 else range(0, 201, 10)):
                ahead = (steps[min(j + 1, 200)] - steps[max(j - 1, 0)]).normalized()
                out = Vector((-ahead.y, ahead.x, 0))
                row = []
                for a in range(8):
                    turn = a / 8 * math.tau
                    q = steps[j] + out * (math.cos(turn) * 3.4 + 0.6) + Vector((0, 0, (6.6 if upper else -8.0) + math.sin(turn) * 3.0))
                    v = bm.verts.new((q.x * side_of, q.y, q.z))
                    row.append(v)
                rows.append(row if side_of > 0 else row)
        for a, b in zip(rows, rows[1:]):
            for i in range(8):
                f = bm.faces.new((a[i], a[(i + 1) % 8], b[(i + 1) % 8], b[i]))
                f.material_index = 1
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        place = Vector(where) + Vector((0, (0.0112 if upper else 0.0132) * size, 0))
        for v in bm.verts:
            v.co = place + v.co * 0.001 * size
        mouth_part("Teeth_Upper" if upper else "Teeth_Lower", bm, [enamel, gum], "Head" if upper else "Jaw")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1)
    for v in bm.verts:
        x, y, z = v.co
        crease = 1.6 * math.exp(-((x / 0.18) ** 2)) * max(z, 0)
        v.co = Vector(where) + Vector((x * 15.5 * (1 - 0.18 * max(-y, 0)), 36 + y * 20, -9.5 + z * 4.6 - crease - 3.2 * max(-y, 0) ** 3)) * 0.001 * size
    mouth_part("Tongue", bm, [flesh], "Jaw")

for o in [o for o in actor.children_recursive if o.type == "ARMATURE" and o is not arm]:
    # A skeleton from before, with names of its own.
    for c in o.children:
        where = c.matrix_world.copy()
        c.parent = actor
        c.matrix_world = where
    data, foreign = o.data, "kinetics_skeleton" not in o
    bpy.data.objects.remove(o)
    bpy.data.armatures.remove(data)
    if foreign:
        notes.append("The skeleton it had was replaced by the one all characters share.")
for o in temporary:
    data = o.data
    bpy.data.objects.remove(o)
    (bpy.data.armatures if isinstance(data, bpy.types.Armature) else bpy.data.meshes).remove(data)
view.update()
for o in view.objects:
    o.select_set(o in [c for c in chosen if c])
view.objects.active = arm
world = actor.matrix_world
print("KINETICS " + json.dumps({
    "skeleton": arm.name, "character": actor.name, "bones": len(arm.data.bones), "mouth_opens": opening, "lids": sorted(lids), "eyes": sorted(set(eyeballs)),
    "joints": {n: [round(v, 3) for v in world @ Vector(settled[n])] for n in ORDER if not n.endswith(("Intermediate", "Distal", "Lid", "Lip"))},
    "notes": notes,
}))
