"""Part of finish.py. Materials made of nodes only live in Blender, so for the export they become images:
colour, relief, and one with occlusion, roughness and metal. The scene itself stays as it is."""
import time

import numpy as np

PLAIN = {"TEX_IMAGE", "UVMAP", "NORMAL_MAP", "SEPARATE_COLOR", "SEPRGB", "VERTEX_COLOR", "RGB", "VALUE"}
LOOK = ("Base Color", "Metallic", "Roughness", "Normal")


def shader(material):
    tree = material and material.node_tree
    return next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if tree else None


def behind(socket):
    """All nodes that a value comes from."""
    found, todo = set(), [l.from_node for l in socket.links]
    while todo:
        n = todo.pop()
        if n not in found:
            found.add(n)
            todo += [l.from_node for s in n.inputs for l in s.links]
    return found


def needs_images(material):
    skin = shader(material)
    if not skin:
        return False
    if skin.inputs["Alpha"].links or skin.inputs["Transmission Weight"].default_value > 0 or skin.inputs["Transmission Weight"].links:
        return False
    if skin.inputs["Emission Color"].links or (skin.inputs["Emission Strength"].default_value > 0 and max(skin.inputs["Emission Color"].default_value[:3]) > 0):
        return False
    return any(n.type not in PLAIN for key in LOOK for n in behind(skin.inputs[key]))


def bake(parts, most, folder, problems):
    """Gives the parts meshes with images for the export. Returns the parts to export and how to undo it."""
    undo, meshes, begun = [], [], time.time()
    wanted = {s.material for o in parts for s in o.material_slots if needs_images(s.material)}
    if not most or not wanted:
        return parts, undo
    window = bpy.context.window or bpy.context.window_manager.windows[0]
    before = window.scene
    graph = bpy.context.evaluated_depsgraph_get()

    # Copies with every modifier in the mesh. Only what bends with bones stays a modifier.
    still = [(m, m.show_viewport) for o in parts for m in o.modifiers if m.type == "ARMATURE"]
    for m, _ in still:
        m.show_viewport = False
    graph.update()
    copies = {}
    for o in parts:
        mesh = bpy.data.meshes.new_from_object(o.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        # Clearing the list also forgets which face has which.
        which = np.empty(len(mesh.polygons), "i")
        mesh.polygons.foreach_get("material_index", which)
        mesh.materials.clear()
        for s in o.material_slots:
            mesh.materials.append(s.material)
        mesh.polygons.foreach_set("material_index", which)
        copies[o] = mesh
        meshes.append(mesh)
    for m, shown in still:
        m.show_viewport = shown

    scene = bpy.data.scenes.new("Kinetics bake")
    doubles, materials, images, names = {}, [], [], []
    try:
        for o, mesh in copies.items():
            double = bpy.data.objects.new("bake", mesh)
            double.matrix_world = o.matrix_world
            double.pass_index = o.pass_index
            for key, value in o.items():
                if isinstance(value, (int, float)):
                    double[key] = value
            scene.collection.objects.link(double)
            doubles[o] = double
        window.scene = scene
        layer = scene.view_layers[0]
        layer.update()

        def choose(things):
            for d in layer.objects:
                d.select_set(d in things)
            layer.objects.active = things[0]

        # What gets images, in groups that share them. Eyes and the like, on the same mesh, need them only once.
        todo = [o for o in parts if any(m in wanted for m in copies[o].materials) and len(copies[o].polygons)]
        for o in todo:
            if "edge_size" not in copies[o].attributes:
                size = sorted(o.dimensions)
                reach = min(max(size[2] * 0.035, 0.002), 0.03, max(size[0] * 0.3, 0.0006))
                copies[o].attributes.new("edge_size", "FLOAT", "POINT").data.foreach_set("value", [reach] * len(copies[o].vertices))
        area = {o: sum(p.area for p in copies[o].polygons) * o.matrix_world.to_scale().length_squared / 3 for o in todo}
        own, alike = {}, {}
        for o in todo:
            if o.get("keep_uv") and copies[o].uv_layers:
                own.setdefault((o.data.name, o.type), []).append(o)
        groups = [(list(same), True) for same in own.values()]
        loose = [o for o in todo if not any(o in g for g, _ in groups)]
        if loose:
            total = sum(area[o] for o in loose)
            number = min(max(round(total * 900**2 / (most**2 * 0.6)), 1), 3 if most > 2048 else 2, len(loose))
            sheets = [[] for _ in range(number)]
            for o in sorted(loose, key=lambda o: -area[o]):
                min(sheets, key=lambda s: sum(area[p] for p in s)).append(o)
            groups += [(s, False) for s in sheets]

        scene.render.engine = "CYCLES"
        scene.cycles.samples = 1
        scene.cycles.use_denoising = False
        # The computer stays usable meanwhile.
        scene.render.threads_mode = "FIXED"
        scene.render.threads = max((os.cpu_count() or 4) * 3 // 4, 1)
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = False
        scene.render.bake.margin = 12

        for index, (group, keep) in enumerate(groups):
            things = [doubles[o] for o in group[:1] if keep] or [doubles[o] for o in group]
            # Sharper than 4000 dots a metre is more than anybody sees.
            dots = (sum(area[o] for o in (group[:1] if keep else group)) * 4000**2 / 0.6) ** 0.5
            size = next((s for s in (512, 1024, 2048) if s >= dots and s < most), most)
            if time.time() - begun > 200:
                size = min(size, 2048)
            # Every pass costs seconds, however small the part, so there are only so many. The largest parts come first.
            passes = 5 if size > 2048 else 8
            for d in things:
                uv = d.data.uv_layers
                if keep:
                    uv.active = uv[0]
                else:
                    while len(uv) > 7:
                        uv.remove(uv[-1])
                    if len(uv) == 0:
                        # Nodes that ask for a UV map read this one until now.
                        uv.new(name="UVMap")
                    uv.active = uv.new(name="Kinetics")
            if not keep:
                choose(things)
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.reveal(select=False)
                bpy.ops.mesh.select_all(action="SELECT")
                bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0, scale_to_bounds=False)
                bpy.ops.uv.select_all(action="SELECT")
                bpy.ops.uv.average_islands_scale()
                bpy.ops.uv.pack_islands(rotate=True, margin_method="FRACTION", margin=6 / size, shape_method="AABB")
                bpy.ops.object.mode_set(mode="OBJECT")
            for o, d in ((o, doubles[o]) for o in group if doubles[o] in things):
                # How many metres one dot of the image covers, for patterns that would be too fine for it.
                mesh, layer_uv = d.data, d.data.uv_layers.active
                flat, corners = np.empty(len(mesh.loops) * 2, "f"), np.empty(len(mesh.loop_triangles) * 3, "i")
                layer_uv.uv.foreach_get("vector", flat)
                mesh.loop_triangles.foreach_get("loops", corners)
                t = flat.reshape(-1, 2)[corners].reshape(-1, 3, 2)
                a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
                covered = float(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()) / 2
                dot = (area[o] / covered) ** 0.5 / size if covered > 0 else 0.0
                spot = mesh.attributes.get("texel") or mesh.attributes.new("texel", "FLOAT", "POINT")
                spot.data.foreach_set("value", np.full(len(spot.data), dot, "f"))
            made = {}
            for kind, plain in (("BaseColor", (0.5, 0.5, 0.5, 1)), ("ORM", (1, 0.5, 0, 1)), ("Normal", (0.5, 0.5, 1, 1))):
                image = bpy.data.images.new("bake", size, size, is_data=kind != "BaseColor")
                image.generated_color = plain
                made[kind] = image
                images.append(image)

            # Each material once more, with a lamp in place of its surface that shows one value at a time.
            lamps, twins = [], {}
            for m in {m for d in things for m in d.data.materials if m}:
                skin = shader(m)
                if not skin or (m not in wanted and (skin.inputs["Transmission Weight"].default_value > 0 or skin.inputs["Alpha"].links or skin.inputs["Alpha"].default_value < 1 or skin.inputs["Emission Strength"].default_value > 0)):
                    continue
                twin = m.copy()
                materials.append(twin)
                twins[m] = twin
                tree, skin = twin.node_tree, shader(twin)
                out = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) or tree.nodes.new("ShaderNodeOutputMaterial")
                lamp, colour, values = (tree.nodes.new("ShaderNode" + k) for k in ("Emission", "MixRGB", "CombineColor"))
                colour.inputs[0].default_value = 0
                target = tree.nodes.new("ShaderNodeTexImage")
                tree.nodes.active = target
                dark = tree.nodes.new("ShaderNodeAmbientOcclusion")
                dark.samples = 10
                dark.inputs["Distance"].default_value = 0.12 * max(max(o.dimensions) for o in group)
                tree.links.new(dark.outputs["AO"], values.inputs[0])
                for key, end in (("Base Color", colour.inputs[1]), ("Roughness", values.inputs[1]), ("Metallic", values.inputs[2])):
                    if skin.inputs[key].links:
                        tree.links.new(skin.inputs[key].links[0].from_socket, end)
                    else:
                        end.default_value = skin.inputs[key].default_value
                lamps.append((tree, out, skin, lamp, colour, values, target))
            for d in things:
                d["kinetics_slots"] = [int(m in twins) for m in d.data.materials]
                for i, m in enumerate(d.data.materials):
                    if m in twins:
                        d.data.materials[i] = twins[m]
            # Parts whose material goes by their own axes can't be joined, the others bake faster as one.
            apart = {"TEX_COORD", "OBJECT_INFO"}
            single = [d for d in things if any(m and m.node_tree and any(n.type in apart for n in m.node_tree.nodes) for m in d.data.materials) or not all(d["kinetics_slots"])]
            whole_ones = [d for d in single if all(d["kinetics_slots"])]
            single = [d for d in single if d not in whole_ones[passes:]]
            rest = [d for d in things if d not in single]
            # Wear looks at one part at a time, so only parts that don't touch are joined.
            batches, ends = [], {d: [d.matrix_world @ Vector(c) for c in d.bound_box] for d in rest}
            ends = {d: [(min(c[i] for c in e) - 0.001, max(c[i] for c in e) + 0.001) for i in range(3)] for d, e in ends.items()}
            for d in rest:
                free = (b for b in batches if not any(all(p[0] <= q[1] and q[0] <= p[1] for p, q in zip(ends[d], ends[o])) for o in b))
                batch = next(free, None)
                if batch is None and len(batches) >= passes:
                    batch = batches[-1]
                if batch is None:
                    batches.append([d])
                else:
                    batch.append(d)
            rest_now, stands = [], []
            for batch in batches:
                if len(batch) == 1:
                    rest_now += batch
                    continue
                whole = []
                for d in batch:
                    twin = d.copy()
                    twin.data = d.data.copy()
                    meshes.append(twin.data)
                    twin.data.uv_layers[0].name = "UVMap"
                    scene.collection.objects.link(twin)
                    whole.append(twin)
                choose(whole)
                bpy.ops.object.join()
                stand_in = layer.objects.active
                stand_in.data.uv_layers.active = stand_in.data.uv_layers["Kinetics"]
                stand_in.hide_render = True
                rest_now.append(stand_in)
                stands.append((stand_in, batch))
            for kind, image in made.items():
                for tree, out, skin, lamp, colour, values, target in lamps:
                    target.image = image
                    if kind == "Normal":
                        tree.links.new(skin.outputs[0], out.inputs["Surface"])
                    else:
                        tree.links.new((colour if kind == "BaseColor" else values).outputs[0], lamp.inputs[0])
                        tree.links.new(lamp.outputs[0], out.inputs["Surface"])
                for d in single + rest_now:
                    for stand_in, batch in stands:
                        # Either the joined copy or its parts are there, never both.
                        for t in (stand_in, *batch):
                            t.hide_render = (t is stand_in) != (d is stand_in)
                    if len(d.data.materials) and all(m in twins.values() for m in d.data.materials):
                        choose([d])
                        bpy.ops.object.bake(type="NORMAL" if kind == "Normal" else "EMIT")
                    elif len(d.data.materials):
                        # A slot without an image to bake to stops everything, so it gets one that is thrown away.
                        spare = bpy.data.images.new("bake", 16, 16)
                        images.append(spare)
                        for i, m in enumerate(d.data.materials):
                            if m not in twins.values():
                                blank = m.copy() if m else bpy.data.materials.new("bake")
                                materials.append(blank)
                                blank.use_nodes = True
                                node = blank.node_tree.nodes.new("ShaderNodeTexImage")
                                node.image, blank.node_tree.nodes.active = spare, node
                                d.data.materials[i] = blank
                                twins[f"{d.name}{i}"] = blank
                                d[f"kinetics_{i}"] = m.name if m else ""
                        choose([d])
                        bpy.ops.object.bake(type="NORMAL" if kind == "Normal" else "EMIT")
            for stand_in, batch in stands:
                scene.collection.objects.unlink(stand_in)
                for t in batch:
                    t.hide_render = False

            # Images on disk, next to the model.
            os.makedirs(os.path.join(folder, "textures"), exist_ok=True)
            label = "".join(c if c.isalnum() else "_" for c in group[0].name) if keep else "Model" if len(groups) == 1 or index == 0 else f"Model_{index + 1}"
            while label in names:
                label += "_2"
            names.append(label)
            saved = {}
            pixels = np.empty(size * size * 4, "f")
            made["ORM"].pixels.foreach_get(pixels)
            for channel, kind in ((1, "Roughness"), (2, "Metallic")):
                single_value = np.repeat(pixels.reshape(-1, 4)[:, channel], 4)
                single_value[3::4] = 1
                made[kind] = bpy.data.images.new("bake", size, size, is_data=True)
                images.append(made[kind])
                made[kind].pixels.foreach_set(single_value)
            for kind, image in made.items():
                file = os.path.join(folder, "textures", f"{label}_{kind}.jpg")
                image.filepath_raw, image.file_format = file, "JPEG"
                image.save(quality=95 if kind == "Normal" else 90)
                ready = bpy.data.images.load(file)
                ready.name = f"{label}_{kind}"
                ready.colorspace_settings.is_data = kind != "BaseColor"
                images.append(ready)
                saved[kind] = ready

            result = bpy.data.materials.new(label)
            materials.append(result)
            result.use_nodes = True
            tree, skin = result.node_tree, shader(result)
            nodes = {k: tree.nodes.new("ShaderNodeTexImage") for k in saved}
            for k, n in nodes.items():
                n.image = saved[k]
            turned, parted = tree.nodes.new("ShaderNodeNormalMap"), tree.nodes.new("ShaderNodeSeparateColor")
            tree.links.new(nodes["BaseColor"].outputs[0], skin.inputs["Base Color"])
            tree.links.new(nodes["Normal"].outputs[0], turned.inputs["Color"])
            tree.links.new(turned.outputs[0], skin.inputs["Normal"])
            tree.links.new(nodes["ORM"].outputs[0], parted.inputs[0])
            shade = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
            if not shade.interface.items_tree:
                shade.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
            box = tree.nodes.new("ShaderNodeGroup")
            box.node_tree = shade
            tree.links.new(parted.outputs[0], box.inputs[0])

            def for_glb(tree=tree, skin=skin, parted=parted):
                tree.links.new(parted.outputs[1], skin.inputs["Roughness"])
                tree.links.new(parted.outputs[2], skin.inputs["Metallic"])

            def for_fbx(tree=tree, skin=skin, nodes=nodes):
                tree.links.new(nodes["Roughness"].outputs[0], skin.inputs["Roughness"])
                tree.links.new(nodes["Metallic"].outputs[0], skin.inputs["Metallic"])

            for_glb()
            swaps.append(for_fbx)
            for d in things:
                slots = list(d["kinetics_slots"])
                kept = [i for i, baked in enumerate(slots) if not baked]
                where = np.empty(len(d.data.polygons), "i")
                d.data.polygons.foreach_get("material_index", where)
                where = np.clip(where, 0, max(len(slots) - 1, 0))
                others = [bpy.data.materials.get(d.get(f"kinetics_{i}", "")) for i in kept]
                d.data.materials.clear()
                for m in [result, *others]:
                    d.data.materials.append(m)
                table = np.array([kept.index(i) + 1 if i in kept else 0 for i in range(max(len(slots), 1))], "i")
                d.data.polygons.foreach_set("material_index", table[where])
                uv = d.data.uv_layers
                if not keep:
                    if others:
                        # Images of the slots that stay use the first map.
                        turn = [tree.nodes.new("ShaderNodeUVMap")]
                        turn[0].uv_map = "Kinetics"
                        for n in nodes.values():
                            tree.links.new(turn[0].outputs[0], n.inputs[0])
                        turned.uv_map = "Kinetics"
                    else:
                        for old in [u.name for u in uv if u.name != "Kinetics"]:
                            uv.remove(uv[old])
                        uv[0].name = "UVMap"
                extra = d.data.attributes.get("edge_size")
                if extra:
                    d.data.attributes.remove(extra)
            if keep:
                for o in group[1:]:
                    copies[o] = copies[group[0]]
    finally:
        window.scene = before
        for d in list(scene.objects):
            bpy.data.objects.remove(d)
        bpy.data.scenes.remove(scene)

        def tidy():
            for where, things in ((bpy.data.meshes, meshes), (bpy.data.materials, materials), (bpy.data.images, images)):
                for thing in things:
                    try:
                        where.remove(thing)
                    except ReferenceError:
                        pass
        undo.append(tidy)

    # The parts themselves carry the new meshes until the files are written.
    export = []
    for o in parts:
        if o not in todo:
            export.append(o)
        elif o.type == "MESH":
            old, off = o.data, [(m, m.show_viewport, m.show_render) for m in o.modifiers if m.type != "ARMATURE"]
            o.data = copies[o]
            for m, _, _ in off:
                m.show_viewport = m.show_render = False

            def back(o=o, old=old, off=off):
                o.data = old
                for m, seen, rendered in off:
                    m.show_viewport, m.show_render = seen, rendered
            undo.insert(0, back)
            export.append(o)
        else:
            name = o.name
            other = bpy.data.objects.new("bake", copies[o])
            o.name, other.name = name + ".curve", name
            other.parent, other.matrix_parent_inverse = o.parent, o.matrix_parent_inverse
            for c in o.users_collection:
                c.objects.link(other)
            other.matrix_world = o.matrix_world
            hidden = o.hide_viewport
            o.hide_viewport = True

            def back(o=o, other=other, name=name, hidden=hidden):
                bpy.data.objects.remove(other)
                o.name, o.hide_viewport = name, hidden
            undo.insert(0, back)
            export.append(other)
    bpy.context.view_layer.update()
    report["textures"] = len(groups)
    report["seconds"] = round(time.time() - begun, 1)
    return export, undo


swaps = []
