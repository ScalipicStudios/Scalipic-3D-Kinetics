"""Makes scripts/skeleton.json: the bones that every character of the app has, always with the same names, the same
way they turn and the same resting pose. Run it again after make.py:

    blender --background --factory-startup --python skeleton.py

The names are those of SkeletonProfileHumanoid in Godot, which Unity's Humanoid also knows, and bones for the face."""
import json
import os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
with bpy.data.libraries.load(os.path.join(HERE, "people.blend")) as (there, here):
    here.objects = ["Human"]
body = here.objects[0]
count = len(body.data.vertices)


def shape(name):
    flat = np.empty(count * 3, "f")
    body.data.shape_keys.key_blocks[name].points.foreach_get("co", flat)
    return flat.reshape(-1, 3).astype(float)


base, female = shape("Basis"), shape("Female")
eye, eye_female = np.array(body["eye_male"]), np.array(body["eye_female"])

# name: parent, where it turns, the next point along it, what bending it does (the tip goes there)
UP, DOWN, FRONT, BACK = (0, 0, 1), (0, 0, -1), (0, -1, 0), (0, 1, 0)
middle = {
    "Hips": ("Root", (0, -0.004, 0.925), (0, 0.012, 1.02), FRONT),
    "Spine": ("Hips", (0, 0.012, 1.02), (0, 0.022, 1.13), FRONT),
    "Chest": ("Spine", (0, 0.022, 1.13), (0, 0.028, 1.245), FRONT),
    "UpperChest": ("Chest", (0, 0.028, 1.245), (0, 0.016, 1.405), FRONT),
    "Neck": ("UpperChest", (0, 0.016, 1.405), (0, -0.018, 1.50), FRONT),
    "Head": ("Neck", (0, -0.018, 1.50), (0, -0.018, 1.684), FRONT),
    "Jaw": ("Head", (0, -0.038, 1.535), (0, -0.140, 1.472), DOWN),
    "UpperLip": ("Head", (0, -0.150, 1.507), (0, -0.165, 1.507), UP),
    "LowerLip": ("Jaw", (0, -0.150, 1.497), (0, -0.165, 1.497), DOWN),
}
fingers = {  # metacarpal joint, two joints of the finger, tip
    "Index": ((0.408, -0.125, 0.815), (0.420, -0.1505, 0.778), (0.419, -0.161, 0.758), (0.419, -0.169, 0.741)),
    "Middle": ((0.415, -0.107, 0.803), (0.431, -0.1265, 0.759), (0.432, -0.137, 0.736), (0.435, -0.145, 0.718)),
    "Ring": ((0.414, -0.090, 0.796), (0.4295, -0.1005, 0.752), (0.427, -0.107, 0.730), (0.429, -0.114, 0.713)),
    "Little": ((0.409, -0.070, 0.795), (0.422, -0.0635, 0.754), (0.424, -0.063, 0.736), (0.427, -0.065, 0.721)),
}
wrist, thumb = (0.386, -0.047, 0.897), ((0.374, -0.083, 0.873), (0.369, -0.136, 0.836), (0.370, -0.158, 0.818), (0.369, -0.179, 0.806))
palm = np.cross(np.subtract(fingers["Middle"][0], wrist), np.subtract(fingers["Little"][0], fingers["Index"][0]))
palm *= -np.sign(palm[0])
side = {
    "Eye": ("Head", tuple(eye), tuple(eye + (0, -0.03, 0)), DOWN),
    "UpperLid": ("Head", tuple(eye), tuple(eye + (0, -0.02, 0)), DOWN),
    "LowerLid": ("Head", tuple(eye), tuple(eye + (0, -0.02, 0)), UP),
    "MouthCorner": ("Head", (0.0233, -0.1444, 1.5041), (0.0233, -0.1594, 1.5041), UP),
    "Shoulder": ("UpperChest", (0.022, -0.004, 1.372), (0.160, 0.014, 1.325), UP),
    "UpperArm": ("Shoulder", (0.160, 0.014, 1.325), (0.293, 0.005, 1.086), None),
    "LowerArm": ("UpperArm", (0.293, 0.005, 1.086), wrist, None),
    "Hand": ("LowerArm", wrist, fingers["Middle"][0], tuple(palm)),
    "UpperLeg": ("Hips", (0.085, -0.008, 0.885), (0.133, 0.010, 0.475), FRONT),
    "LowerLeg": ("UpperLeg", (0.133, 0.010, 0.475), (0.176, 0.050, 0.080), BACK),
    "Foot": ("LowerLeg", (0.176, 0.050, 0.080), (0.226, -0.060, 0.018), UP),
    "Toes": ("Foot", (0.226, -0.060, 0.018), (0.238, -0.130, 0.012), UP),
}
inward = np.subtract(fingers["Little"][0], thumb[1])
for finger, points, parts, way in [("Thumb", thumb, ("Metacarpal", "Proximal", "Distal"), inward)] + [(f, p, ("Proximal", "Intermediate", "Distal"), palm) for f, p in fingers.items()]:
    for i, part in enumerate(parts):
        side[finger + part] = ("Hand" if i == 0 else finger + parts[i - 1], points[i], points[i + 1], tuple(way))


def unit(v):
    v = np.array(v, float)
    return v / np.linalg.norm(v)


def turned(axis, angle):
    x, y, z = unit(axis)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


# An arm that hangs down is where poses count from. The elbow then closes to the front.
arm = unit(np.subtract(side["UpperArm"][2], side["UpperArm"][1]))
hang = turned(np.cross(arm, DOWN), np.arccos(arm @ np.array(DOWN)))


def along(place, others=()):
    """The place as a mix of points of the body near it, so that it follows every shape of the body."""
    place = np.array(place, float)
    from_it = np.linalg.norm(base - place, axis=1)
    fine = np.abs(base[:, 0]) < 0.25 if abs(place[0]) < 1e-6 else base[:, 0] * place[0] > 0
    reach = from_it[fine].min() * 1.4 + 0.006
    while True:
        near = np.nonzero(fine & (from_it < reach))[0]
        near = near[np.linspace(0, len(near) - 1, min(len(near), 40)).astype(int)]
        rows, goal = [np.ones(len(near)), *(base[near] - place).T], [1, 0, 0, 0]
        for body_shape, where in others:
            rows += list((body_shape[near] - where).T)
            goal += [0, 0, 0]
        share = np.linalg.lstsq(np.array(rows), np.array(goal, float), rcond=None)[0]
        # From all around, so that no point counts for much.
        if np.linalg.norm(share @ base[near] - place) < 1e-4 and np.abs(share).max() < 0.2:
            break
        reach *= 1.15
        assert reach < 0.5, place
    return near.tolist(), [round(float(s), 5) for s in share]


bones = [{"name": "Root", "parent": None, "matrix": np.eye(3).tolist(), "at": [0, 0, 0], "to": [0, 0.2, 0], "side": 1, "twist": 1}]


def add(name, parent, at, to, way, mirror):
    own = unit(np.subtract(to, at))
    if way is None:
        axis = hang.T @ np.array((-1.0, 0, 0))
    else:
        axis = np.cross(own, unit(way))
    axis = unit(axis - own * (axis @ own))
    flip = np.array((-1.0, 1, 1)) if mirror else np.ones(3)
    rest = np.array([axis * flip * (-1 if mirror else 1), own * flip]).T
    rest = np.column_stack([rest, np.cross(rest[:, 0], rest[:, 1])])
    # Sideways is outwards, and for the trunk to the left of the character. The same for turning.
    stand = (np.diag(flip) @ hang @ np.diag(flip) @ rest) if name.endswith("UpperArm") else rest
    left = np.array((-1.0 if mirror and not name.endswith("Eye") else 1.0, 0, 0))
    lean = np.cross(stand[:, 2], stand[:, 1]) @ left
    place = np.array(at) * flip
    others = [(female, eye_female * flip)] if name.endswith(("Eye", "Lid")) else []
    near, share = along(place, others)
    bones.append({
        "name": name, "parent": parent, "matrix": rest.round(6).tolist(), "at": place.round(5).tolist(), "to": (np.array(to) * flip).round(5).tolist(),
        "side": -1 if lean < 0 else 1, "twist": -1 if stand[2, 1] * left[0] < 0 else 1, "points": near, "share": share,
    })


for name, (parent, at, to, way) in middle.items():
    add(name, parent, at, to, way, False)
for word, mirror in (("Left", False), ("Right", True)):
    for name, (parent, at, to, way) in side.items():
        add(word + name, word + parent if parent in side else parent, at, to, way, mirror)
order = {b["name"]: i for i, b in enumerate(bones)}
assert all(b["parent"] is None or b["parent"] in order for b in bones)
flip = np.diag((-1.0, 1, 1))
result = {"vertices": count, "height": round(float(np.ptp(base[:, 2])), 5), "hang": {"LeftUpperArm": hang.round(6).tolist(), "RightUpperArm": (flip @ hang @ flip).round(6).tolist()}, "bones": bones}
with open(os.path.join(HERE, "..", "scripts", "skeleton.json"), "w", newline="\n") as file:
    json.dump(result, file, separators=(",", ":"))
print("bones", len(bones), "largest share", max(max(map(abs, b.get("share", [0]))) for b in bones))
