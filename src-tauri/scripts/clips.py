"""Part of finish.py. What each object does, in files of its own: `animations/<Object>@<Clip>.fbx` for the engines
(only the skeleton and its movement, if it has one) and `animations/<Object>.glb` with the whole object and all its clips."""


def file_name(text):
    return "".join(c if c.isalnum() or c in "_- " else "_" for c in text).strip().replace(" ", "_") or "Clip"


def actions_of(root, bones):
    """The clips of a character: what plays now, what is on its tracks, and what carries its name."""
    found, data = [], bones.animation_data
    if data:
        found += [data.action] if data.action else []
        found += [s.action for t in data.nla_tracks for s in t.strips if s.action]
    found += [a for a in bpy.data.actions if a.name.startswith(root.name + "@")]
    return [a for a in dict.fromkeys(found) if any(c.data_path.startswith("pose.bones") for c in curves_of(a))]


def curves_of(action):
    return [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]


def play(thing, action):
    data = thing.animation_data or thing.animation_data_create()
    data.action = action
    if data.action_slot is None and action.slots:
        data.action_slot = action.slots[0]


def separate(folder, problems):
    """Writes the files and returns what there is: [{"object", "clip", "seconds", "file"}]."""
    main, window = bpy.context.scene, bpy.context.window or bpy.context.window_manager.windows[0]
    fps, now = main.render.fps / main.render.fps_base, main.frame_current
    first, last = main.frame_start, main.frame_end
    place = os.path.join(folder, "animations")
    os.makedirs(place, exist_ok=True)
    written, result = set(), []
    roots = [o for o in main.objects if o.get("kinetics_actor")]
    members = {r: [r] + list(r.children_recursive) for r in roots}
    bones = {r: next((o for o in members[r] if o.type == "ARMATURE" and "kinetics_skeleton" in o), None) for r in roots}

    # Things without bones may move in any way: by keys, constraints, physics. What counts is where they are.
    still = [r for r in roots if not bones[r]]
    path_of = {o: [] for r in still for o in members[r]}
    if path_of:
        for frame in range(first, last + 1):
            main.frame_set(frame)
            for r in still:
                for o in members[r]:
                    m = o.matrix_world.copy()
                    path_of[o].append(m if o is r else o.parent.matrix_world.inverted_safe() @ m if o.parent else m)
        main.frame_set(now)

    for root in roots:
        scene = bpy.data.scenes.new("Kinetics clip")
        scene.render.fps, scene.render.fps_base = main.render.fps, main.render.fps_base
        twins, names, own = {}, [], []
        try:
            clips = []
            if bones[root]:
                clips = [(a.name.split("@", 1)[-1], a) for a in actions_of(root, bones[root])]
            else:
                moves = {}
                for o in members[root]:
                    ms = path_of[o]
                    if any(abs(a - b) > 1e-5 for m in ms for r1, r2 in zip(m, ms[0]) for a, b in zip(r1, r2)):
                        moves[o] = ms
                if moves:
                    named = [o.animation_data.action.name for o in members[root] if o.animation_data and o.animation_data.action]
                    clips = [(next((n.split("@", 1)[1] for n in named if "@" in n), "Animation"), moves)]
            if not clips:
                continue
            # A copy of the object in a scene of its own, under the very same names.
            for o in members[root]:
                twin = o.copy()
                twin.animation_data_clear()
                name = o.name
                o.name, twin.name = name + " original", name
                names.append((o, name))
                scene.collection.objects.link(twin)
                twins[o] = twin
            for o, twin in twins.items():
                if o.parent in twins:
                    twin.parent = twins[o.parent]
                for m in twin.modifiers:
                    if getattr(m, "object", None) in twins:
                        m.object = twins[m.object]
                if not bones[root]:
                    for c in list(twin.constraints):
                        twin.constraints.remove(c)
            top = twins[root]
            top.location.x = top.location.y = 0
            arm = twins.get(bones[root])
            if arm:
                other = bpy.data.objects.get("Skeleton")
                if other and other is not arm:
                    other_name = other.name
                    other.name = "Skeleton original"
                    names.append((other, other_name))
                arm.name = "Skeleton"
                for b in arm.pose.bones:
                    b.matrix_basis.identity()
            window.scene = scene
            layer = scene.view_layers[0]
            taken = set()
            for clip, what in clips:
                clip = base = file_name(clip)
                number = 2
                while clip in taken:
                    clip, number = f"{base}_{number}", number + 1
                taken.add(clip)
                if arm:
                    start, end = (int(round(f)) for f in what.frame_range)
                    play(arm, what)
                    chosen = [top, arm]
                else:
                    start, end = first, last
                    begin = what[root][0].translation.copy() if root in what else None
                    for o, ms in what.items():
                        twin = twins[o]
                        twin.matrix_parent_inverse.identity()
                        twin.rotation_mode = "QUATERNION"
                        action = bpy.data.actions.new(clip)
                        own.append(action)
                        slot = action.slots.new(id_type="OBJECT", name=twin.name)
                        bag = action.layers.new("Layer").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
                        rows, turn = [], None
                        for m in ms:
                            t, q, s = m.decompose()
                            if turn is not None:
                                q.make_compatible(turn)
                            turn = q
                            if o is root:
                                t.x, t.y = t.x - begin.x, t.y - begin.y
                            rows.append((*t, *q, *s))
                        for i in range(10):
                            where, index = (("location", i), ("rotation_quaternion", i - 3), ("scale", i - 7))[0 if i < 3 else 1 if i < 7 else 2]
                            curve = bag.fcurves.new(where, index=index)
                            curve.keyframe_points.add(len(rows))
                            curve.keyframe_points.foreach_set("co", [v for f, row in enumerate(rows) for v in (first + f, row[i])])
                            for k in curve.keyframe_points:
                                k.interpolation = "LINEAR"
                            curve.update()
                        data = twin.animation_data_create()
                        data.action, data.action_slot = action, slot
                    chosen = list(twins.values())
                scene.frame_start, scene.frame_end = start, max(end, start + 1)
                scene.frame_set(start)
                scene.name = f"{file_name(root.name.removesuffix(' original'))}@{clip}"
                for o in layer.objects:
                    o.select_set(o in chosen)
                layer.update()
                file = f"{scene.name}.fbx"
                try:
                    bpy.ops.export_scene.fbx(
                        filepath=os.path.join(place, file), use_selection=True, object_types={"EMPTY", "ARMATURE"} if arm else {"EMPTY", "ARMATURE", "MESH", "OTHER"},
                        use_mesh_modifiers=True, mesh_smooth_type="FACE", global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
                        axis_forward="Y", axis_up="Z", bake_space_transform=False, add_leaf_bones=False, bake_anim=True, bake_anim_use_nla_strips=False,
                        bake_anim_use_all_actions=False, bake_anim_simplify_factor=0.0, path_mode="COPY", embed_textures=not arm,
                    )
                    written.add(file)
                except Exception as e:
                    problems.append(f"{file}: {e}")
                result.append({"object": root.name.removesuffix(" original"), "clip": clip, "seconds": round((end - start) / fps, 2), "file": file, "whole": f"{file_name(root.name.removesuffix(' original'))}.glb"})
                # The clips one after the other as tracks, for the file that has them all.
                for twin in [arm] if arm else [twins[o] for o in what]:
                    data = twin.animation_data
                    action, slot = data.action, data.action_slot
                    data.action = None
                    track = data.nla_tracks.new()
                    track.name = clip
                    strip = track.strips.new(clip, start, action)
                    strip.action_slot = slot
                    track.mute = False
            if arm:
                for b in arm.pose.bones:
                    b.matrix_basis.identity()
            file = f"{file_name(root.name.removesuffix(' original'))}.glb"
            try:
                bpy.ops.export_scene.gltf(
                    filepath=os.path.join(place, file), export_format="GLB", export_apply=True, use_active_scene=True, export_cameras=False, export_lights=False,
                    export_animations=True, export_animation_mode="NLA_TRACKS", export_merge_animation="NLA_TRACK", export_anim_slide_to_zero=True,
                )
                written.add(file)
            except Exception as e:
                problems.append(f"{file}: {e}")
        except Exception as e:
            problems.append(f"{root.name.removesuffix(' original')}: {type(e).__name__}: {e}")
        finally:
            window.scene = main
            for twin in list(scene.objects):
                bpy.data.objects.remove(twin)
            bpy.data.scenes.remove(scene)
            for a in own:
                bpy.data.actions.remove(a)
            for o, name in names:
                o.name = name
    # Files of clips that are gone would only confuse.
    for file in os.listdir(place):
        if file.endswith((".fbx", ".glb")) and file not in written:
            os.remove(os.path.join(place, file))
    main.frame_set(now)
    return result
