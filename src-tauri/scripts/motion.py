"""Poses and movements for the skeleton of the app. They are said in turns of joints that mean the same on every
character, counted from standing with the arms down, so what fits one fits all."""
import json
import math

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

WANTED = json.loads(r'''__INPUT__''')
BODY = json.loads(r'''__SKELETON__''')
BONES = {b["name"]: b for b in BODY["bones"]}
ORDER = [b["name"] for b in BODY["bones"]]
BLINK = (42.0, 8.0)
SPECIAL = ("Blink", "LeftBlink", "RightBlink", "Mouth", "Smile", "Look", "LeftFist", "RightFist")
FINGERS = [f + p for f in ("Index", "Middle", "Ring", "Little") for p in ("Proximal", "Intermediate", "Distal")]

view = bpy.context.view_layer
if bpy.context.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
arms = {}
for o in bpy.context.scene.objects:
    if o.type == "ARMATURE" and "kinetics_skeleton" in o:
        root = o.parent
        while root and not root.get("kinetics_actor"):
            root = root.parent
        arms[root.name if root else o.name] = o
wanted = WANTED.get("character")
arm = arms.get(wanted) or next((a for a in arms.values() if a.name == wanted), None) or (next(iter(arms.values())) if len(arms) == 1 and not wanted else None)
if arm is None:
    raise ValueError(f"Which character? With a skeleton there is: {', '.join(arms) or 'none'}")
actor = next(k for k, v in arms.items() if v is arm)
rest = {n: np.array(b["matrix"]) for n, b in BONES.items()}
heads = {b.name: np.array(b.head_local) for b in arm.data.bones}
gone = [n for n in ORDER if n not in heads]
if gone:
    raise ValueError(f"The skeleton of {actor} lacks {', '.join(gone[:5])}. Make it again with add_skeleton.")
scale = heads["Hips"][2] / BONES["Hips"]["at"][2]
hang = {}
for name, turn in BODY["hang"].items():
    hang[name] = Matrix((rest[name].T @ np.array(turn) @ rest[name]).tolist()).to_quaternion()


# --- What a pose says ------------------------------------------------------------------------------------------------
def three(value):
    if isinstance(value, dict):
        value = [value.get("bend", 0), value.get("side", 0), value.get("twist", 0)]
    if isinstance(value, (int, float)):
        value = [value]
    value = [float(v) for v in value]
    return value + [0.0] * (3 - len(value))


def spread(pose):
    """The short words of a pose as turns of bones. Moves are kept as `name.move`."""
    out = {}

    def put(name, value):
        out[name] = [a + b for a, b in zip(out.get(name, [0, 0, 0]), value)]

    for name, value in pose.items():
        if name in SPECIAL:
            v = three(value)
            if name in ("Blink", "LeftBlink", "RightBlink"):
                for s in ("Left", "Right"):
                    if name in ("Blink", s + "Blink"):
                        put(s + "UpperLid", [BLINK[0] * v[0], 0, 0])
                        put(s + "LowerLid", [BLINK[1] * v[0], 0, 0])
            elif name == "Mouth":
                put("Jaw", [24 * v[0], 0, 0])
            elif name == "Look":
                for s in ("Left", "Right"):
                    put(s + "Eye", v)
                    # Lids go with the eyes, or the white shows above them.
                    put(s + "UpperLid", [0.7 * v[0], 0, 0])
                    put(s + "LowerLid", [-0.35 * v[0], 0, 0])
            elif name == "Smile":
                for s, way in (("Left", 1), ("Right", -1)):
                    put(s + "MouthCorner.move", [0.0045 * way * v[0], -0.003 * abs(v[0]), 0.0055 * v[0]])
            else:
                s = name[: -len("Fist")]
                for f in FINGERS:
                    put(s + f, [(70 if "Proximal" in f else 85 if "Intermediate" in f else 55) * v[0], 0, 0])
                put(s + "ThumbProximal", [30 * v[0], 0, 0])
                put(s + "ThumbDistal", [40 * v[0], 0, 0])
            continue
        if name not in BONES:
            raise ValueError(f"There is no bone {name!r}. There is: {', '.join((*SPECIAL, *ORDER))}")
        if isinstance(value, dict) and value.get("move"):
            left, forward, up = three(value["move"])
            put(name + ".move", [left, -forward, up])
        if not isinstance(value, dict) or any(k in value for k in ("bend", "side", "twist")):
            put(name, three(value))
    return out


def turn(name, value):
    """Bend first about the joint, then sideways. Twist is about the bone itself."""
    b = BONES[name]
    bend, side, twist = (math.radians(v) for v in value)
    if name == "Root":
        # Lies on the ground: twist is which way the character faces.
        return Euler((-bend, side, twist)).to_quaternion()
    own = Quaternion((0, 0, 1), side * b["side"]) @ Quaternion((1, 0, 0), bend) @ Quaternion((0, 1, 0), twist * b["twist"])
    return hang[name] @ own if name in hang else own


# --- Ready movements -------------------------------------------------------------------------------------------------
def cycle(points):
    """A value that comes back to where it began, through these moments of a turn (0 to 1)."""
    t, v = np.array([p[0] for p in points], float), np.array([p[1] for p in points], float)
    t, v = np.concatenate([t[:-1] - 1, t, t[1:] + 1]), np.concatenate([v[:-1], v, v[1:]])
    return lambda at: curve(t, v, at % 1.0)


def curve(t, v, at):
    """Soft through all points, without going past them."""
    at = min(max(at, t[0]), t[-1])
    i = min(max(int(np.searchsorted(t, at)) - 1, 0), len(t) - 2)
    d = np.diff(v) / np.diff(t)

    def slope(k):
        if k <= 0 or k >= len(t) - 1 or d[k - 1] * d[k] <= 0:
            return 0.0
        return 2 * d[k - 1] * d[k] / (d[k - 1] + d[k])

    h = t[i + 1] - t[i]
    x = (at - t[i]) / h
    return float((2 * x**3 - 3 * x**2 + 1) * v[i] + (x**3 - 2 * x**2 + x) * h * slope(i) + (3 * x**2 - 2 * x**3) * v[i + 1] + (x**3 - x**2) * h * slope(i + 1))


def wave(size, phase=0.0, times=1, base=0.0):
    return lambda at: base + size * math.sin(math.tau * (at * times + phase))


def still(value):
    return lambda at: value


def gait(run):
    if run:
        thigh = cycle([(0, 32), (0.12, 20), (0.28, -12), (0.38, -26), (0.52, -4), (0.72, 48), (0.86, 50), (1, 32)])
        shin = cycle([(0, 18), (0.12, 38), (0.28, 22), (0.38, 18), (0.55, 88), (0.70, 105), (0.86, 48), (1, 18)])
        foot = cycle([(0, 4), (0.14, 16), (0.30, -2), (0.40, -28), (0.58, -10), (0.82, 4), (1, 4)])
        toes = cycle([(0, 0), (0.22, 8), (0.36, 26), (0.46, 0), (1, 0)])
        upper, fore, lean = 38, 88, 9
    else:
        thigh = cycle([(0, 25), (0.12, 19), (0.30, 2), (0.50, -19), (0.60, -11), (0.75, 20), (0.88, 29), (1, 25)])
        shin = cycle([(0, 3), (0.13, 16), (0.30, 6), (0.48, 10), (0.62, 44), (0.74, 58), (0.90, 14), (1, 3)])
        foot = cycle([(0, 8), (0.09, -5), (0.30, 5), (0.46, 9), (0.60, -19), (0.75, 2), (0.90, 7), (1, 8)])
        toes = cycle([(0, 4), (0.10, 0), (0.38, 0), (0.55, 28), (0.64, 6), (0.80, 6), (1, 4)])
        upper, fore, lean = 20, 20, 2
    out = {}
    for s, off in (("Left", 0.0), ("Right", 0.5)):
        at = lambda f, off=off: (lambda t: f(t + off))
        out[s + "UpperLeg"] = (at(thigh), still(1), still(3))
        out[s + "LowerLeg"] = (at(shin), still(0), still(0))
        out[s + "Foot"] = (at(foot), still(0), still(0))
        out[s + "Toes"] = (at(toes), still(0), still(0))
        swing = lambda t, off=off: -upper * math.cos(math.tau * (t + off + 0.02)) + (4 if run else 2)
        out[s + "UpperArm"] = (swing, still(9), still(4 if run else 10))
        out[s + "LowerArm"] = (lambda t, off=off: fore - (18 if run else 11) * math.cos(math.tau * (t + off + 0.05)), still(0), still(0))
        out[s + "Hand"] = (still(4), still(0), still(0))
        for f in FINGERS:
            out[s + f] = (still((52 if run else 16) + (6 if "Middle" in f or "Ring" in f else 0)), still(0), still(0))
        out[s + "Shoulder"] = (still(0), still(0), still(0))
    k = 1.5 if run else 1.0
    turned = lambda size: (lambda t: size * math.cos(math.tau * t))
    out["Hips"] = (still(lean * 0.4), lambda t: 3.0 * k * math.sin(math.tau * t), turned(-5 * k))
    out["Spine"] = (still(lean * 0.3), lambda t: -2.0 * k * math.sin(math.tau * t), turned(3.5 * k))
    out["Chest"] = (still(lean * 0.3), lambda t: -1.0 * k * math.sin(math.tau * t), turned(4 * k))
    out["UpperChest"] = (still(0), still(0), turned(4 * k))
    out["Neck"] = (still(-lean * 0.4), still(0), turned(-3 * k))
    out["Head"] = (lambda t: -lean * 0.5 + 0.8 * math.cos(2 * math.tau * t), still(0), turned(-3.5 * k))
    out["Hips.move"] = (lambda t: 0.012 * math.sin(math.tau * t), still(0), still(0))
    return out


def relaxed(k=1.0):
    out = {}
    for s in ("Left", "Right"):
        out[s + "UpperArm"] = (still(1), still(9), still(14))
        out[s + "LowerArm"] = (still(13), still(0), still(0))
        out[s + "Hand"] = (still(4), still(0), still(0))
        for f in FINGERS:
            out[s + f] = (still(14 + 4 * ("Ring" in f) + 7 * ("Little" in f)), still(0), still(0))
        out[s + "UpperLeg"] = (still(1), still(1), still(4))
        out[s + "LowerLeg"] = (still(2), still(0), still(0))
        out[s + "Foot"] = (still(1), still(0), still(0))
    return out


def blinks(length):
    """Now and then, never as a clock does."""
    times = [t for t in np.cumsum([1.1, 3.2, 2.4, 4.1, 0.4, 3.3, 2.7, 3.9, 2.2, 3.6] * 12) if t < length - 0.3] or [length * 0.45]

    def value(t):
        near = min((t * length - b for b in times), key=abs)
        return max(0.0, 1 - abs(near) / (0.09 if near < 0 else 0.15))
    return {
        **{s + "UpperLid": (lambda t: BLINK[0] * value(t), still(0), still(0)) for s in ("Left", "Right")},
        **{s + "LowerLid": (lambda t: BLINK[1] * value(t), still(0), still(0)) for s in ("Left", "Right")},
    }


def idle():
    out = relaxed()
    breath = lambda size, late=0.0: (lambda t: size * math.sin(math.tau * (t - late)))
    out["Hips"] = (still(0), wave(1.2, 0, 1), wave(1.0, 0.2))
    out["Hips.move"] = (wave(0.010), still(0), still(0))
    for s, way in (("Left", 1), ("Right", -1)):
        # The feet stay where they are while the weight goes from one to the other.
        out[s + "UpperLeg"] = (still(1), lambda t, way=way: 1 - way * 1.9 * math.sin(math.tau * t), still(4))
        out[s + "Foot"] = (still(1), lambda t, way=way: way * 0.7 * math.sin(math.tau * t), still(0))
        out[s + "Shoulder"] = (breath(1.6, 0.05), still(0), still(0))
        out[s + "UpperArm"] = (wave(1.5, 0.1 * way), still(9), still(14))
        out[s + "LowerArm"] = (wave(2, 0.15, 1, 14), still(0), still(0))
    out["Spine"] = (breath(0.8), wave(-1.0), still(0))
    out["Chest"] = (breath(-1.4), still(0), still(0))
    out["UpperChest"] = (breath(-1.6, 0.03), still(0), wave(0.8, 0.3))
    out["Head"] = (breath(1.4, 0.1), wave(0.8, 0.4), wave(2.5, 0.15))
    return out


def jump():
    k = lambda *p: (lambda t: curve(np.array([a for a, _ in p], float), np.array([b for _, b in p], float), t))
    out = relaxed()
    for s in ("Left", "Right"):
        out[s + "UpperLeg"] = (k((0, 1), (0.24, 72), (0.36, -6), (0.52, 34), (0.66, 14), (0.78, 58), (1, 1)), still(4), still(5))
        out[s + "LowerLeg"] = (k((0, 2), (0.24, 98), (0.36, 4), (0.52, 62), (0.66, 14), (0.78, 82), (1, 2)), still(0), still(0))
        out[s + "Foot"] = (k((0, 1), (0.24, 26), (0.36, -42), (0.52, -30), (0.66, -8), (0.78, 24), (1, 1)), still(0), still(0))
        out[s + "Toes"] = (k((0, 0), (0.24, 0), (0.33, 28), (0.42, 0), (1, 0)), still(0), still(0))
        out[s + "UpperArm"] = (k((0, 2), (0.22, -52), (0.40, 135), (0.56, 110), (0.76, 20), (1, 2)), k((0, 6), (0.4, 18), (0.76, 24), (1, 6)), still(-6))
        out[s + "LowerArm"] = (k((0, 14), (0.22, 20), (0.40, 22), (0.76, 40), (1, 14)), still(0), still(0))
    out["Spine"] = (k((0, 0), (0.24, 22), (0.38, -5), (0.55, 6), (0.78, 18), (1, 0)), still(0), still(0))
    out["Chest"] = (k((0, 0), (0.24, 14), (0.38, -6), (0.78, 10), (1, 0)), still(0), still(0))
    out["Head"] = (k((0, 0), (0.24, -22), (0.38, -12), (0.55, 2), (0.78, -16), (1, 0)), still(0), still(0))
    out["lift"] = lambda t: 0.42 * max(0.0, 1 - ((t - 0.51) / 0.145) ** 2) if 0.36 < t < 0.66 else 0.0
    return out


def waving():
    side = "Right"
    out = {side + "Shoulder": (still(10), still(0), still(0)), side + "UpperArm": (still(18), still(82), still(62)), side + "LowerArm": (wave(17, 0, 2, 84), still(0), still(0)), side + "Hand": (still(-6), wave(12, -0.08, 2), still(0))}
    for f in FINGERS:
        out[side + f] = (still(5), still(0), still(0))
    out["Chest"] = (still(0), still(2), still(3))
    out["Head"] = (still(-2), wave(2, 0, 1, 4), still(-4))
    for s, way in (("Left", 1), ("Right", -1)):
        out[s + "MouthCorner.move"] = (still(0.0045 * way), still(-0.003), still(0.0055))
    return out


def talk():
    words = cycle([(0, 0.05), (0.05, 0.55), (0.10, 0.2), (0.15, 0.75), (0.21, 0.1), (0.26, 0.5), (0.31, 0.35), (0.36, 0.8), (0.42, 0.0), (0.52, 0.0), (0.57, 0.6), (0.62, 0.15), (0.67, 0.9), (0.74, 0.25), (0.79, 0.55), (0.85, 0.1), (0.90, 0.4), (0.96, 0.05), (1, 0.05)])
    narrow = cycle([(0, 0), (0.08, 0.6), (0.18, -0.7), (0.29, 0.5), (0.40, -0.2), (0.60, -0.8), (0.70, 0.6), (0.82, -0.6), (0.92, 0.4), (1, 0)])
    out = {"Jaw": (lambda t: 15 * words(t), still(0), still(0))}
    for s, way in (("Left", 1), ("Right", -1)):
        out[s + "MouthCorner.move"] = (lambda t, way=way: way * 0.004 * narrow(t), lambda t: 0.002 * narrow(t), lambda t: 0.001 * narrow(t))
        out[s + "UpperArm"] = (wave(5, 0.1 * way, 1, 14), still(9), still(-6))
        out[s + "LowerArm"] = (wave(11, 0.2 * way, 2, 62), still(0), wave(8, 0.1, 1, 10))
        out[s + "Hand"] = (wave(7, 0.2, 2, -4), still(0), still(0))
    out["UpperLip.move"] = (still(0), still(0), lambda t: 0.0012 * words(t))
    out["Head"] = (wave(2.6, 0.1, 3), wave(2, 0.3, 1), wave(4, 0, 1))
    out["UpperChest"] = (wave(1, 0, 2), still(0), wave(2, 0.2))
    return out


def sit():
    out = relaxed()
    for s in ("Left", "Right"):
        out[s + "UpperLeg"] = (still(88), still(6), still(2))
        out[s + "LowerLeg"] = (still(88), still(0), still(0))
        out[s + "Foot"] = (still(0), still(0), still(0))
        out[s + "UpperArm"] = (still(26), still(6), still(-10))
        out[s + "LowerArm"] = (still(56), still(0), still(0))
    out["Spine"] = (wave(0.8, 0, 1, 3), still(0), still(0))
    out["Chest"] = (wave(-1.2, 0, 1, 3), still(0), still(0))
    out["Head"] = (still(-4), still(0), wave(4))
    return out


def simple_parts(**parts):
    return lambda: parts


MOTIONS = {  # seconds of one turn, how it goes
    "idle": (4.0, idle), "walk": (1.0667, lambda: gait(False)), "run": (0.7333, lambda: gait(True)), "jump": (1.6, jump), "sit": (4.0, sit),
    "wave": (1.4, waving), "talk": (3.2, talk), "blink": (0, None),
    "nod": (1.6, simple_parts(Head=(lambda t: 9 * math.sin(math.tau * t * 2) * math.sin(math.pi * t) + 3 * math.sin(math.pi * t), still(0), still(0)), Neck=(lambda t: 4 * math.sin(math.tau * t * 2) * math.sin(math.pi * t), still(0), still(0)))),
    "shake_head": (1.6, simple_parts(Head=(still(0), still(0), lambda t: 20 * math.sin(math.tau * t * 2) * math.sin(math.pi * t)), Neck=(still(0), still(0), lambda t: 9 * math.sin(math.tau * t * 2) * math.sin(math.pi * t)))),
    "look_around": (5.0, simple_parts(
        Head=(still(0), still(0), cycle([(0, 0), (0.18, 34), (0.38, 34), (0.58, -34), (0.80, -34), (1, 0)])), Neck=(still(0), still(0), cycle([(0, 0), (0.2, 14), (0.4, 14), (0.6, -14), (0.82, -14), (1, 0)])),
        UpperChest=(still(0), still(0), cycle([(0, 0), (0.22, 8), (0.42, 8), (0.62, -8), (0.84, -8), (1, 0)])),
        LeftEye=(still(0), cycle([(0, 0), (0.12, 16), (0.38, 6), (0.52, -16), (0.80, -6), (1, 0)]), still(0)), RightEye=(still(0), cycle([(0, 0), (0.12, 16), (0.38, 6), (0.52, -16), (0.80, -6), (1, 0)]), still(0)),
    )),
}

# --- Where everything is, without asking Blender for every frame -----------------------------------------------------
soles = {}
for s in ("Left", "Right"):
    ankle, ball = heads[s + "Foot"], heads[s + "Toes"]
    toe = ball + (np.array(BONES[s + "Toes"]["to"]) - BONES[s + "Toes"]["at"]) * scale
    soles[s] = [(s + "Foot", np.array([ankle[0], ankle[1] + 0.045 * scale, 0])), (s + "Foot", np.array([ball[0], ball[1], 0])), (s + "Toes", np.array([toe[0], toe[1], 0]))]


def matrices(turns, moves, names):
    """Rest to pose for these bones, as places in the skeleton."""
    done = {}
    for name in ORDER:
        if name not in names:
            continue
        m = np.eye(4)
        r = rest[name] @ np.array(turns.get(name, Quaternion()).to_matrix()) @ rest[name].T
        m[:3, :3] = r
        m[:3, 3] = heads[name] - r @ heads[name] + np.array(moves.get(name, (0, 0, 0)))
        parent = BONES[name]["parent"]
        done[name] = done[parent] @ m if parent else m
    return done


FEET = {"Root", "Hips", *(s + b for s in ("Left", "Right") for b in ("UpperLeg", "LowerLeg", "Foot", "Toes"))}


def lowest(turns, moves):
    """Where heel, ball and toes of both soles are."""
    m = matrices(turns, moves, FEET)
    return np.array([(m[b] @ np.append(p, 1))[:3] for s in soles for b, p in soles[s]])


def pose_at(values):
    turns = {n: turn(n, v) for n, v in values.items() if not n.endswith(".move")}
    for n in hang:
        turns.setdefault(n, turn(n, (0, 9, 0)))
    moves = {n[:-5]: np.array(v) * scale for n, v in values.items() if n.endswith(".move")}
    return turns, moves


def local(name, move):
    return Vector((rest[name].T @ move).tolist())


scene = bpy.context.scene
if WANTED.get("reset"):
    arm.animation_data_clear()
    for b in arm.pose.bones:
        b.matrix_basis.identity()
    view.update()
    print("KINETICS " + json.dumps({"character": actor, "pose": "resting"}))
elif "pose" in WANTED:
    values = spread(WANTED["pose"])
    turns, moves = pose_at(values)
    if WANTED.get("ground", True):
        up = lowest(turns, moves)[:, 2].min()
        moves["Hips"] = moves.get("Hips", np.zeros(3)) - (0, 0, up)
    if arm.animation_data:
        arm.animation_data.action = None
    for b in arm.pose.bones:
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = turns.get(b.name, Quaternion())
        b.location = local(b.name, moves[b.name]) if b.name in moves else (0, 0, 0)
        b.scale = (1, 1, 1)
    view.update()
    print("KINETICS " + json.dumps({"character": actor, "pose": sorted(values)}))
else:
    fps = scene.render.fps / scene.render.fps_base
    chosen = WANTED.get("motions") or []
    chosen = [{"name": m} if isinstance(m, str) else m for m in chosen]
    # What moves the whole body comes first, and the rest goes over it.
    whole = ("idle", "walk", "run", "jump", "sit")
    chosen.sort(key=lambda m: m.get("name") not in whole)
    if WANTED.get("blink", True) and all(m.get("name") != "blink" for m in chosen) and not any(k.endswith("Blink") for w in WANTED.get("keys") or [] for k in w.get("pose") or {}):
        chosen.append({"name": "blink"})
    for m in chosen:
        if m.get("name") not in MOTIONS:
            raise ValueError(f"There is no movement {m.get('name')!r}. There is: {', '.join(MOTIONS)}. Others are made with `keys`.")
    keys = sorted(WANTED.get("keys") or [], key=lambda k: float(k["at"]))
    lengths = [MOTIONS[m["name"]][0] / float(m.get("speed") or 1) for m in chosen if MOTIONS[m["name"]][0]]
    seconds = float(WANTED.get("seconds") or max([*(lengths[:1]), *(float(k["at"]) for k in keys)] or [4.0]))
    first = int(WANTED.get("start") or 1)
    frames = max(round(seconds * fps), 2)
    layers, lift, main = [(relaxed(), 1, 1.0, 0.0, None)], None, None
    for m in chosen:
        turn_of = MOTIONS[m["name"]][0] / float(m.get("speed") or 1)
        parts = blinks(seconds) if m["name"] == "blink" else MOTIONS[m["name"]][1]()
        # A whole number of turns, so that the end meets the beginning.
        times = max(round(seconds / turn_of), 1) if turn_of else 1
        begin, stop = float(m.get("from") or 0), float(m["to"]) if m.get("to") else None
        lift = (parts.pop("lift"), times) if "lift" in parts else lift
        layers.append((parts, times, float(m.get("amount") or 1), begin, stop))
        main = main or (m["name"] if m["name"] != "blink" else None)

    # What the user of this tool wrote itself: each bone goes through the moments that name it.
    tracks = {}
    for k in keys:
        for name, value in spread(k.get("pose") or {}).items():
            tracks.setdefault(name, []).append((float(k["at"]), value))
    loop = bool(WANTED.get("loop"))
    for name, all_points in tracks.items():
        if loop and all_points[-1][0] < seconds:
            all_points.append((seconds, all_points[0][1]))

    def sample(second):
        t = second / seconds
        values = {}
        for parts, times, amount, begin, stop in layers:
            inside = 1.0
            if begin or stop is not None:
                end = seconds if stop is None else stop
                inside = min(max((second - begin) / 0.25 + (begin == 0), 0), 1) * min(max((end - second) / 0.25 + (end >= seconds), 0), 1)
            for name, channels in parts.items():
                new = [c((t * times) % 1.0 if times * t < times else 1.0) for c in channels]
                old = values.get(name, [0, 0, 0])
                values[name] = [o + (n * amount - o) * inside for o, n in zip(old, new)]
        for name, all_points in tracks.items():
            at = np.array([p[0] for p in all_points])
            if len(at) == 1:
                values[name] = all_points[0][1]
            else:
                values[name] = [curve(at, np.array([p[1][i] for p in all_points]), second) for i in range(3)]
        return values

    ground = WANTED.get("ground", True)
    step = 1 if frames <= 24 else 2
    at_frames = sorted({*range(0, frames, step), frames})
    rows, forward, before = [], 0.0, None
    for f in range(frames + 1):
        second = f / frames * seconds
        turns, moves = pose_at(sample(second))
        feet = lowest(turns, moves)
        if ground:
            up = feet[:, 2].min()
            high = lift[0]((second / seconds * lift[1]) % 1.0) * scale if lift else 0.0
            if main == "run":
                # Both feet leave the ground twice in every turn.
                times = layers[1][1]
                high += 0.035 * scale * max(0.0, math.cos(2 * math.tau * (second / seconds * times - 0.43)))
            moves["Hips"] = moves.get("Hips", np.zeros(3)) + (0, 0, high - up)
        if WANTED.get("travel") and before is not None:
            # The foot on the ground stays where it is, and so the body goes on.
            stands = int(np.argmin(feet[:, 2] + before[:, 2]))
            forward += max(float(feet[stands, 1] - before[stands, 1]), 0.0)
        before = feet
        if WANTED.get("travel"):
            moves["Root"] = moves.get("Root", np.zeros(3)) + (0, -forward, 0)
        if f in at_frames:
            rows.append((first + f, turns, moves))

    clip = "".join(c if c.isalnum() else "_" for c in str(WANTED.get("clip") or main or "Animation"))[:24]
    label = f"{actor}@{clip}"
    old = bpy.data.actions.get(label)
    if old:
        bpy.data.actions.remove(old)
    action = bpy.data.actions.new(label)
    action.use_fake_user = True
    action.use_frame_range, action.use_cyclic = True, loop or (not keys and main in ("idle", "walk", "run", "sit", "talk"))
    action.frame_start, action.frame_end = first, first + frames
    slot = action.slots.new(id_type="OBJECT", name=arm.name)
    bag = action.layers.new("Layer").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    if not arm.animation_data:
        arm.animation_data_create()
    used = sorted({n for _, t, m in rows for n in (*t, *m)}, key=ORDER.index)
    xs = [r[0] for r in rows]

    def write(path, index, values, group):
        c = bag.fcurves.new(path, index=index, group_name=group)
        c.keyframe_points.add(len(xs))
        c.keyframe_points.foreach_set("co", [v for pair in zip(xs, values) for v in pair])
        for p in c.keyframe_points:
            p.interpolation = "BEZIER"
            p.handle_left_type = p.handle_right_type = "AUTO_CLAMPED"
        c.update()

    for name in used:
        spins = []
        for _, turns, _ in rows:
            q = turns.get(name, Quaternion()).copy()
            if spins and q.dot(spins[-1]) < 0:
                q.negate()
            spins.append(q)
        path = f'pose.bones["{name}"]'
        for i in range(4):
            write(f"{path}.rotation_quaternion", i, [q[i] for q in spins], name)
        if any(name in m for _, _, m in rows):
            places = [local(name, m.get(name, np.zeros(3))) for _, _, m in rows]
            for i in range(3):
                write(f"{path}.location", i, [p[i] for p in places], name)
    for b in arm.pose.bones:
        b.rotation_mode = "QUATERNION"
        b.matrix_basis.identity()
    arm.animation_data.action = action
    arm.animation_data.action_slot = slot
    others = [a for o in scene.objects if o is not arm and o.animation_data and (a := o.animation_data.action)]
    scene.frame_start = min([first, *(int(a.frame_range[0]) for a in others)])
    scene.frame_end = max([first + frames, *(int(a.frame_range[1]) for a in others)])
    scene.frame_set(first)
    print("KINETICS " + json.dumps({
        "character": actor, "clip": label, "frames": [first, first + frames], "seconds": round(frames / fps, 2), "fps": fps, "loops": action.use_cyclic,
        "travelled": round(forward, 3), "scene_frames": [scene.frame_start, scene.frame_end],
    }))
