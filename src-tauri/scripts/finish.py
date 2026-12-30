import json
import math
import os

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

FOLDER = json.loads(r'''__FOLDER__''')
EXTRAS = json.loads(r'''__EXTRAS__''')


def path(name):
    return os.path.join(FOLDER, name)


if bpy.context.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
KIND = EXTRAS.get("kind", "model")
now = bpy.context.scene.frame_current
if KIND == "animation":
    # The picture shows something happening.
    bpy.context.scene.frame_set((2 * bpy.context.scene.frame_start + bpy.context.scene.frame_end) // 3)
skeletons = [o for o in bpy.context.scene.objects if o.type == "ARMATURE" and "kinetics_skeleton" in o]
poses = [(o.data, o.data.pose_position) for o in skeletons]
if KIND == "rig":
    for o in skeletons:
        o.data.pose_position = "REST"
bpy.context.view_layer.update()
solid = {"MESH", "CURVE", "SURFACE", "META", "FONT"}
parts = [o for o in bpy.context.scene.objects if o.type in solid and o.visible_get() and not o.hide_render]
corners = [o.matrix_world @ Vector(c) for o in parts for c in o.bound_box]
report = {"parts": len(parts), "triangles": 0, "size": [0, 0, 0], "problems": [], "bones": sum(len(o.data.bones) for o in skeletons), "clips": []}

if parts:
    low = Vector([min(c[i] for c in corners) for i in range(3)])
    high = Vector([max(c[i] for c in corners) for i in range(3)])
    report["size"] = [round(v, 4) for v in high - low]
    graph = bpy.context.evaluated_depsgraph_get()
    for o in parts:
        shape = o.evaluated_get(graph)
        mesh = shape.to_mesh()
        if mesh:
            mesh.calc_loop_triangles()
            report["triangles"] += len(mesh.loop_triangles)
            shape.to_mesh_clear()



def printable():
    """Whether the mesh is closed, holds together and stands."""
    whole = bmesh.new()
    for o in parts:
        shape = o.evaluated_get(graph)
        mesh = shape.to_mesh()
        if mesh:
            first = len(whole.verts)
            whole.from_mesh(mesh)
            whole.verts.ensure_lookup_table()
            bmesh.ops.transform(whole, matrix=o.matrix_world, verts=whole.verts[first:])
            shape.to_mesh_clear()
    bmesh.ops.remove_doubles(whole, verts=whole.verts, dist=1e-7)
    whole.faces.ensure_lookup_table()
    pieces, seen = [], set()
    for face in whole.faces:
        if face in seen:
            continue
        piece, todo = [], [face]
        seen.add(face)
        while todo:
            f = todo.pop()
            piece.append(f)
            for near in (n for e in f.edges for n in e.link_faces if n not in seen):
                seen.add(near)
                todo.append(near)
        pieces.append(piece)
    # Pieces that run into each other print as one.
    trees = []
    for piece in pieces:
        points = [v.co.copy() for f in piece for v in f.verts]
        faces, at = [], 0
        for f in piece:
            faces.append(range(at, at + len(f.verts)))
            at += len(f.verts)
        ends = [(min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)]
        trees.append((BVHTree.FromPolygons(points, [tuple(f) for f in faces], epsilon=1e-5), ends))
    group = list(range(len(pieces)))

    def top(i):
        while group[i] != i:
            i = group[i]
        return i

    for i, (tree, ends) in enumerate(trees):
        for j in range(i):
            other, theirs = trees[j]
            near = all(a[0] <= b[1] + 1e-5 and b[0] <= a[1] + 1e-5 for a, b in zip(ends, theirs))
            if near and top(i) != top(j) and tree.overlap(other):
                group[top(i)] = top(j)
    base = sum(f.calc_area() for f in whole.faces if f.normal.z < -0.99 and all(v.co.z < low.z + 0.0002 for v in f.verts))
    result = {
        "open": sum(len(e.link_faces) != 2 for e in whole.edges),
        "groups": len({top(i) for i in range(len(pieces))}),
        "base": base > 0.02 * (high.x - low.x) * (high.y - low.y),
    }
    whole.free()
    return result


def draw_flat(material):
    """Two tones of the colour instead of smooth light, for the picture. Returns how to undo it."""
    tree = material.node_tree
    out = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    skin = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not out or not skin or not out.inputs["Surface"].links:
        return lambda: None
    before = out.inputs["Surface"].links[0].from_socket
    new = [tree.nodes.new(t) for t in ("ShaderNodeBsdfDiffuse", "ShaderNodeShaderToRGB", "ShaderNodeValToRGB", "ShaderNodeMix", "ShaderNodeEmission")]
    diffuse, light, steps, mix, glow = new
    steps.color_ramp.interpolation = "CONSTANT"
    steps.color_ramp.elements[0].color = (0.45, 0.42, 0.55, 1)
    steps.color_ramp.elements[1].position = 0.35
    steps.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    colours = [s for s in mix.inputs if s.type == "RGBA"]
    next(s for s in mix.inputs if s.type == "VALUE" and s.enabled).default_value = 1
    tree.links.new(diffuse.outputs[0], light.inputs[0])
    tree.links.new(light.outputs[0], steps.inputs[0])
    tree.links.new(steps.outputs[0], colours[1])
    base = skin.inputs["Base Color"]
    if base.links:
        tree.links.new(base.links[0].from_socket, colours[0])
    else:
        colours[0].default_value = base.default_value
    tree.links.new(next(s for s in mix.outputs if s.type == "RGBA"), glow.inputs[0])
    tree.links.new(glow.outputs[0], out.inputs["Surface"])

    def undo():
        tree.links.new(before, out.inputs["Surface"])
        for n in new:
            tree.nodes.remove(n)
    return undo


# __BAKE__


# __CLIPS__


def fbx_images():
    """FBX has no image for several things at once, so roughness and metal come from their own files."""
    for material in {s.material for o in parts for s in o.material_slots if s.material and s.material.get("kinetics_images")}:
        tree, skin = material.node_tree, shader(material)
        for key in ("Roughness", "Metallic"):
            file = f"{material['kinetics_images']}_{key}.jpg"
            if not skin or not os.path.isfile(file) or not skin.inputs[key].links:
                continue
            before = skin.inputs[key].links[0].from_socket
            node = tree.nodes.new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(file, check_existing=True)
            node.image.colorspace_settings.is_data = True
            tree.links.new(node.outputs[0], skin.inputs[key])

            def back(tree=tree, node=node, before=before, end=skin.inputs[key]):
                tree.links.new(before, end)
                tree.nodes.remove(node)
            restore.append(back)


for data, position in poses:
    data.pose_position = position
bpy.ops.wm.save_as_mainfile(filepath=path("model.blend"))

if KIND == "rig":
    for data, _ in poses:
        data.pose_position = "REST"
restore = []
if parts:
    try:
        parts, restore = bake(parts, EXTRAS["textures"], FOLDER, report["problems"])
    except Exception as e:
        report["problems"].append(f"Textures: {e}")
    try:
        bpy.ops.export_scene.gltf(
            filepath=path("model.glb"), export_format="GLB", export_apply=True,
            use_visible=True, use_renderable=True, export_cameras=False, export_lights=False,
            **({"model": {}, "rig": {"export_animations": False}}.get(KIND, {
                "export_animations": True, "export_animation_mode": "SCENE", "export_anim_scene_split_object": False, "export_anim_slide_to_zero": True})),
        )
    except Exception as e:
        report["problems"].append(f"GLB: {e}")

    if EXTRAS["print"]:
        try:
            report["print"] = printable()
            chosen, active = bpy.context.selected_objects, bpy.context.view_layer.objects.active
            for o in bpy.context.scene.objects:
                o.select_set(o in parts)
            # Slicers count in millimetres.
            bpy.ops.wm.stl_export(filepath=path("model.stl"), export_selected_objects=True, apply_modifiers=True, global_scale=1000)
            for o in bpy.context.scene.objects:
                o.select_set(o in chosen)
            bpy.context.view_layer.objects.active = active
        except Exception as e:
            report["problems"].append(f"STL: {e}")

    for change in swaps:
        change()
    fbx_images()
    # For Unity and Unreal: Z up and front as in Blender, textures inside.
    try:
        bpy.ops.export_scene.fbx(
            filepath=path("model.fbx"), use_visible=True, object_types={"EMPTY", "ARMATURE", "MESH", "OTHER"},
            use_mesh_modifiers=True, mesh_smooth_type="FACE", global_scale=1.0, apply_unit_scale=True,
            apply_scale_options="FBX_SCALE_ALL", axis_forward="Y", axis_up="Z", bake_space_transform=False,
            bake_anim=KIND == "animation" or KIND == "model" and any(o.animation_data and o.animation_data.action for o in bpy.context.scene.objects),
            bake_anim_use_all_actions=KIND == "model", bake_anim_use_nla_strips=KIND == "model", add_leaf_bones=KIND == "model", path_mode="COPY", embed_textures=True,
        )
    except Exception as e:
        report["problems"].append(f"FBX: {e}")
    if KIND == "animation":
        report["clips"] = separate(FOLDER, report["problems"])

    # The picture is taken in a scene of its own, so the user's stays as it is.
    scene = bpy.data.scenes.new("Kinetics picture")
    made, undo = [], []
    try:
        if EXTRAS["toon"]:
            skins = {s.material for o in parts for s in o.material_slots if s.material and s.material.node_tree}
            undo = [draw_flat(m) for m in skins]
        scene.frame_current = bpy.context.scene.frame_current
        for o in parts + skeletons:
            scene.collection.objects.link(o)
        middle, reach = (low + high) / 2, max((high - low).length / 2, 0.001)
        world = bpy.data.worlds.new("Kinetics picture")
        made.append((bpy.data.worlds, world))
        world.color = (0.8, 0.82, 0.85)
        scene.world = world

        def look_from(thing, direction, distance):
            thing.location = middle + Vector(direction).normalized() * distance
            thing.rotation_euler = (middle - thing.location).to_track_quat("-Z", "Y").to_euler()
            scene.collection.objects.link(thing)

        lens = bpy.data.cameras.new("Kinetics picture")
        made.append((bpy.data.cameras, lens))
        lens.lens = 70
        camera = bpy.data.objects.new("Kinetics picture", lens)
        made.insert(0, (bpy.data.objects, camera))
        far = reach / math.sin(lens.angle / 2) * 1.04
        lens.clip_start, lens.clip_end = far / 1000, far * 10
        look_from(camera, (0.75, -1.25, 0.6), far)
        scene.camera = camera
        for direction, power, angle in (((-0.6, -1, 1.4), 3.2, 0.3), ((1.2, 0.8, 0.7), 1.6, 0.6)):
            sun = bpy.data.lights.new("Kinetics picture", "SUN")
            sun.energy, sun.angle = power, angle
            made.append((bpy.data.lights, sun))
            lamp = bpy.data.objects.new("Kinetics picture", sun)
            made.insert(0, (bpy.data.objects, lamp))
            look_from(lamp, direction, far)
        scene.view_settings.view_transform = "Standard"
        r = scene.render
        r.resolution_x = r.resolution_y = 720
        r.resolution_percentage = 100
        r.film_transparent = True
        r.image_settings.file_format = "PNG"
        r.image_settings.color_mode = "RGBA"
        r.filepath = path("preview.png")
        bpy.ops.render.render(write_still=True, scene=scene.name)
    except Exception as e:
        report["problems"].append(f"Picture: {e}")
    finally:
        for back in undo:
            back()
        bpy.data.scenes.remove(scene)
        for where, thing in made:
            where.remove(thing)

for back in restore:
    back()
for data, position in poses:
    data.pose_position = position
if KIND == "animation":
    scene = bpy.context.scene
    report["length"] = round((scene.frame_end - scene.frame_start) * scene.render.fps_base / scene.render.fps, 2)
    scene.frame_set(now)
print("KINETICS " + json.dumps(report))
