"""Shared by human.py and surfaces.py: how the app builds materials. finish.py turns them into textures."""
import bpy

SURFACES = {  # usual colour, what it is
    "metal": "#8d8f92", "painted_metal": "#4a5a3c", "plastic": "#2b2d30", "rubber": "#1a1a1b", "wood": "#7a5232", "fabric": "#4c5058",
    "leather": "#4a2c1b", "stone": "#7d776d", "concrete": "#8f8c86", "ground": "#4f3d2b", "ceramic": "#d9d5cc", "glass": "#dfe9ea",
}


def linear(code):
    parts = [int(code.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]


def pick(value, names, usual):
    text = str(value or usual).lower()
    code = names.get(text, text)
    if len(code.lstrip("#")) != 6 or any(c not in "0123456789abcdef" for c in code.lstrip("#")):
        raise ValueError(f"{value!r} is no colour. Use #rrggbb or one of: {', '.join(names)}")
    return linear(code)


class Nodes:
    """Short words for building a material."""

    def __init__(self, title):
        self.material = bpy.data.materials.new(title)
        self.material.use_nodes = True
        self.tree = self.material.node_tree
        self.skin = next(n for n in self.tree.nodes if n.type == "BSDF_PRINCIPLED")

    def add(self, kind, **values):
        node = self.tree.nodes.new("ShaderNode" + kind)
        for key, value in values.items():
            setattr(node, key, value)
        return node

    def link(self, start, end):
        self.tree.links.new(start, end)

    def put(self, end, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.link(value, end)
        elif isinstance(value, (list, tuple)):
            end.default_value = (*value, 1) if len(value) == 3 and end.type == "RGBA" else value
        else:
            end.default_value = value

    def mix(self, amount, a, b, how="MIX"):
        node = self.add("Mix", data_type="RGBA", blend_type=how)
        ends = [s for s in node.inputs if s.type == "RGBA"]
        self.put(next(s for s in node.inputs if s.type == "VALUE" and s.enabled), amount)
        self.put(ends[0], a)
        self.put(ends[1], b)
        return next(s for s in node.outputs if s.type == "RGBA")

    def math(self, how, a, b=0.0, clamp=False):
        node = self.add("Math", operation=how, use_clamp=clamp)
        self.put(node.inputs[0], a)
        self.put(node.inputs[1], b)
        return node.outputs[0]

    def ramp(self, value, low, high, start=0.0, end=1.0):
        node = self.add("MapRange", clamp=True, interpolation_type="SMOOTHSTEP")
        for s, v in zip(node.inputs, (value, low, high, start, end)):
            self.put(s, v)
        return node.outputs[0]

    def noise(self, place, scale, detail=3.0, rough=0.55):
        node = self.add("TexNoise")
        self.link(place, node.inputs["Vector"])
        for key, value in (("Scale", scale), ("Detail", detail), ("Roughness", rough)):
            node.inputs[key].default_value = value
        return node.outputs[0]


def surface(title, kind, colour=None, wear=0.35, dirt=0.35, roughness=None, scale=1.0, grain="z"):
    """A real surface in layers: what it is made of, how it is worn at the edges, and the dirt in its corners. In metres."""
    if kind not in SURFACES:
        raise ValueError(f"There is no surface {kind!r}. There is: {', '.join(SURFACES)}")
    base = pick(colour, {}, SURFACES[kind])
    light = lambda v, k: [min(c * k, 1) for c in v]
    n = Nodes(title)
    if kind == "glass":
        for key, value in (("Base Color", (*base, 1)), ("Transmission Weight", 1.0), ("Roughness", roughness or 0.03), ("IOR", 1.45)):
            n.skin.inputs[key].default_value = value
        return n.material
    where = n.add("Mapping")
    n.link(n.add("NewGeometry").outputs["Position"], where.inputs["Vector"])
    where.inputs["Scale"].default_value = (1 / scale,) * 3
    place = where.outputs[0]

    def stretched(x, y, z):
        node = n.add("Mapping")
        n.link(place, node.inputs["Vector"])
        node.inputs["Scale"].default_value = (x, y, z)
        return node.outputs[0]

    def cells(scale, feature="F1"):
        node = n.add("TexVoronoi", feature=feature)
        n.link(place, node.inputs["Vector"])
        node.inputs["Scale"].default_value = scale
        return node.outputs["Distance"]

    def along(far, near):
        return stretched(*(near if axis == grain else far for axis in "xyz"))

    def times(a, b):
        return n.math("MULTIPLY", a, b)

    # Seen from inside, only outer edges are dark; from outside, only corners. The reach fits the part (`edge_size`).
    reach = n.add("Attribute", attribute_name="edge_size").outputs["Fac"]
    inner = n.add("AmbientOcclusion", inside=True, only_local=True, samples=12)
    n.link(reach, inner.inputs["Distance"])
    outer = n.add("AmbientOcclusion", samples=12)
    n.link(times(reach, 3.0), outer.inputs["Distance"])
    broken = n.noise(place, 38, 6, 0.65)
    # Worn first where the edge is sharp and the noise is high.
    worn = n.math("ADD", times(n.math("SUBTRACT", 1.0, inner.outputs["AO"]), n.math("GREATER_THAN", reach, 0.0004)), times(n.math("SUBTRACT", broken, 0.5), 1.1))
    edge = n.ramp(worn, 0.60 - 0.46 * wear, 0.68 - 0.44 * wear) if wear else 0.0
    corner = n.math("SUBTRACT", 1.0, outer.outputs["AO"])
    large, fine = n.noise(place, 3.2, 5, 0.6), n.noise(place, 420, 3, 0.6)
    scratch = n.ramp(n.noise(along(14, 260) if kind != "metal" else along(420, 5), 1.0, 2, 0.5), 0.66, 0.74)
    scratch = times(scratch, n.ramp(n.noise(place, 7, 3), 0.45, 0.65))
    metal, height, deep = 0.0, fine, 0.0002
    c, rough = n.mix(n.ramp(large, 0.3, 0.7), light(base, 0.84), light(base, 1.12)), 0.5

    if kind == "metal":
        metal = 1.0
        brushed = n.noise(along(900, 12), 1.0, 3, 0.6)
        rough = n.math("ADD", n.ramp(large, 0.3, 0.7, 0.24, 0.42), times(n.math("SUBTRACT", brushed, 0.5), 0.22))
        rough = n.math("ADD", rough, times(scratch, 0.18))
        c = n.mix(edge, c, light(base, 1.45))
        spots = times(n.ramp(n.noise(place, 26, 6, 0.7), 0.60, 0.68), min(dirt * 1.1, 1))
        c = n.mix(times(spots, n.ramp(corner, 0.05, 0.4, 0.25, 1)), c, (0.17, 0.075, 0.035))
        height, deep = brushed, 0.00012
    elif kind == "painted_metal":
        chips = n.math("MAXIMUM", edge, times(n.ramp(n.noise(place, 55, 6, 0.7), 0.76 - 0.10 * wear, 0.77 - 0.10 * wear), 1.0 if wear > 0.05 else 0.0))
        around = n.math("SUBTRACT", n.ramp(worn, 0.54 - 0.46 * wear, 0.61 - 0.44 * wear), edge, True) if wear else 0.0
        c = n.mix(times(scratch, 0.35 * wear + 0.08), c, light(base, 1.7))
        c = n.mix(times(around, 0.75), c, light(base, 0.5))
        steel = n.mix(n.ramp(n.noise(place, 90, 5), 0.45, 0.65), (0.42, 0.42, 0.43), (0.19, 0.105, 0.06))
        c = n.mix(chips, c, steel)
        metal = times(chips, n.ramp(n.noise(place, 90, 5), 0.45, 0.65, 1, 0.35))
        rough = n.math("ADD", n.ramp(large, 0.3, 0.7, 0.40, 0.58), times(fine, 0.08))
        rough = n.math("SUBTRACT", rough, times(chips, 0.16))
        height = n.math("SUBTRACT", times(fine, 0.25), n.math("ADD", chips, times(scratch, 0.35)))
        deep = 0.00035
    elif kind in ("plastic", "rubber", "ceramic"):
        rough = n.ramp(large, 0.3, 0.7, *{"plastic": (0.36, 0.52), "rubber": (0.68, 0.86), "ceramic": (0.10, 0.22)}[kind])
        rough = n.math("ADD", rough, times(scratch, 0.2))
        c = n.mix(times(edge, 0.55 if kind != "ceramic" else 0.2), c, light([v + 0.03 for v in base], 1.6))
        c = n.mix(times(scratch, 0.18), c, light([v + 0.02 for v in base], 1.8))
        height, deep = (cells(900) if kind == "plastic" else fine), {"plastic": 0.00012, "rubber": 0.0003, "ceramic": 0.00004}[kind]
    elif kind == "wood":
        bent = n.noise(along(7, 0.9), 1.0, 4, 0.55)
        rings = n.math("PINGPONG", times(bent, 9.0), 1.0)
        pores = n.ramp(n.noise(along(620, 16), 1.0, 2), 0.56, 0.70)
        c = n.mix(n.ramp(rings, 0.15, 0.95), light(base, 1.25), [base[0] * 0.58, base[1] * 0.50, base[2] * 0.44])
        c = n.mix(n.ramp(large, 0.3, 0.7, 0, 0.4), c, light(base, 0.72))
        c = n.mix(times(pores, 0.6), c, light(base, 0.28))
        c = n.mix(times(edge, 0.55), c, [min(base[0] * 1.5 + 0.05, 1), min(base[1] * 1.55 + 0.05, 1), min(base[2] * 1.6 + 0.04, 1)])
        rough = n.math("ADD", n.ramp(large, 0.3, 0.7, 0.50, 0.64), times(pores, 0.18))
        height, deep = n.math("SUBTRACT", times(rings, 0.25), pores), 0.0005
    elif kind == "fabric":
        axes = n.add("SeparateXYZ")
        n.link(place, axes.inputs[0])
        side = n.math("ADD", axes.outputs[0], times(axes.outputs[1], 0.8))
        warp, weft = (n.math("ABSOLUTE", n.math("SINE", times(v, 3000.0))) for v in (side, axes.outputs[2]))
        weave = n.math("MAXIMUM", warp, weft)
        # Threads thinner than the dots of the final image would turn into false waves. `texel` is set when it is made.
        dot = times(n.add("Attribute", attribute_name="texel").outputs["Fac"], 1 / scale)
        weave = times(weave, n.ramp(dot, 0.00016, 0.0003, 1.0, 0.0))
        folds = n.noise(stretched(16, 16, 9), 1.0, 4, 0.55)
        c = n.mix(n.ramp(n.noise(place, 700, 2), 0.3, 0.7), light(base, 0.78), light(base, 1.2))
        c = n.mix(n.ramp(folds, 0.35, 0.7, 0, 0.3), c, light(base, 0.7))
        c = n.mix(times(edge, 0.5), c, light([v + 0.02 for v in base], 1.6))
        rough = n.ramp(large, 0.3, 0.7, 0.80, 0.95)
        height, deep = n.math("ADD", times(weave, 0.05), folds), 0.006
    elif kind == "leather":
        folds = n.noise(place, 30, 5, 0.6)
        skin = n.ramp(cells(780, "DISTANCE_TO_EDGE"), 0.0, 0.22)
        c = n.mix(times(n.math("SUBTRACT", 1.0, skin), 0.3), c, light(base, 0.5))
        c = n.mix(n.ramp(folds, 0.35, 0.7, 0, 0.45), c, light(base, 0.6))
        c = n.mix(times(edge, 0.7), c, [min(base[0] * 2.1 + 0.03, 1), min(base[1] * 1.9 + 0.02, 1), min(base[2] * 1.7 + 0.01, 1)])
        rough = n.math("SUBTRACT", n.ramp(large, 0.3, 0.7, 0.46, 0.66), times(edge, 0.12))
        height, deep = n.math("ADD", times(skin, 0.04), folds), 0.0016
    else:
        ground = kind == "ground"
        grit = n.noise(place, 130, 6, 0.7)
        pits = n.ramp(cells(70 if kind == "concrete" else 26), 0.0, 0.12)
        c = n.mix(n.ramp(grit, 0.35, 0.7), light(base, 0.62), light(base, 1.25))
        c = n.mix(n.ramp(n.noise(place, 1.3, 6, 0.65), 0.45, 0.7, 0, 0.45), c, [base[0] * 0.62, base[1] * 0.60, base[2] * 0.52])
        c = n.mix(times(edge, 0.5), c, light([v + 0.04 for v in base], 1.35))
        rough = n.ramp(grit, 0.3, 0.7, 0.78, 0.96)
        rocks = n.noise(place, 14, 8, 0.62)
        height = n.math("ADD", times(rocks, 0.5 if kind == "concrete" else 1.6), n.math("ADD", times(grit, 0.5), times(pits, 0.4)))
        deep = 0.012 if ground else 0.0015 if kind == "concrete" else 0.007

    if dirt:
        # In the corners first, a little everywhere, in stains.
        stain = n.math("ADD", n.ramp(corner, 0.04, 0.55), n.ramp(n.noise(place, 5.5, 7, 0.68), 0.42, 0.78, 0, 0.45))
        amount = times(n.math("MULTIPLY", stain, n.ramp(broken, 0.25, 0.65, 0.45, 1), True), min(dirt * 1.35, 1))
        c = n.mix(amount, c, (0.075, 0.058, 0.042))
        rough = n.math("ADD", times(rough, n.math("SUBTRACT", 1.0, amount)), times(amount, 0.86))
        metal = metal if metal == 0.0 else times(metal, n.math("SUBTRACT", 1.0, amount))
    if roughness is not None:
        usual = {"metal": 0.33, "painted_metal": 0.5, "plastic": 0.44, "rubber": 0.77, "wood": 0.57, "fabric": 0.88, "leather": 0.56, "ceramic": 0.16}.get(kind, 0.87)
        rough = n.math("ADD", rough, roughness - usual)
    n.put(n.skin.inputs["Base Color"], c)
    n.put(n.skin.inputs["Metallic"], metal)
    n.put(n.skin.inputs["Roughness"], n.math("MINIMUM", n.math("MAXIMUM", rough, 0.04), 1.0))
    bump = n.add("Bump")
    bump.inputs["Strength"].default_value = 0.7
    n.put(bump.inputs["Distance"], deep * scale)
    n.link(height, bump.inputs["Height"])
    n.link(bump.outputs[0], n.skin.inputs["Normal"])
    return n.material


def fit_edges(thing, cloth=False):
    """How far wear reaches from an edge: a little, and never through a thin part."""
    size = sorted(thing.dimensions)
    reach = 0.0003 if cloth else min(max(size[2] * 0.035, 0.002), 0.03, max(size[0] * 0.3, 0.0006))
    mesh = thing.data
    have = mesh.attributes.get("edge_size") or mesh.attributes.new("edge_size", "FLOAT", "POINT")
    have.data.foreach_set("value", [reach] * len(mesh.vertices))
