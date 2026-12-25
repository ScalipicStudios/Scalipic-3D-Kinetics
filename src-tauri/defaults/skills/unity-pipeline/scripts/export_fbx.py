"""Zolt 3D Studio - FBX export for Unity 6000.7.1f1 HDRP.

Run inside Blender via mcp__blender__execute_blender_code after editing CONFIG.
- Exports only the listed objects (or the asset collection, excluding _WIP/_ collections).
- Uses the studio settings: scale 1.0, Forward Y, Up Z, Apply Transform off (v1.1.0,
  technical-standards section 2; the asset's front must face +Y in Blender).
- Filters arguments against the operator's real properties (Blender 5.x safety)
  and prints any setting it could not apply.
- Refuses to overwrite an existing file unless allow_overwrite is True
  (which requires explicit user approval).
- Restores the previous selection and active object.
"""
import json
import os

import bpy

SCRIPT_VERSION = "1.1.0"

CONFIG = {
    "asset": "",                # e.g. "Prop_MilitaryCrate_001"
    "collection": None,         # defaults to asset name
    "objects": [],              # explicit object names; empty = whole collection
    "output_path": r"",         # absolute .fbx path in projects/<cat>/<Asset>/exports/
    "profile": "static",        # "static" | "skinned" | "animation"
    "allow_overwrite": False,   # True ONLY with explicit user approval
}

COMMON = {
    "use_selection": True,
    "use_active_collection": False,
    "global_scale": 1.0,
    "apply_unit_scale": True,
    "apply_scale_options": "FBX_SCALE_ALL",
    "axis_forward": "Y",   # v1.1.0 (was -Z): with Up Z and no baked transform the Unity root is (0, 0, 0)
    "axis_up": "Z",        # v1.1.0 (was Y)
    "use_space_transform": True,
    "use_mesh_modifiers": True,
    "mesh_smooth_type": "FACE",
    "use_tspace": True,
    "use_triangles": False,
    "use_custom_props": False,
    "path_mode": "AUTO",
    "embed_textures": False,
    "add_leaf_bones": False,
    "primary_bone_axis": "Y",
    "secondary_bone_axis": "X",
    "armature_nodetype": "NULL",
}

PROFILES = {
    # Static meshes (v1.1.0): no baked transform. With Forward Y / Up Z the FBX already matches Blender's
    # Z-up axes, so Unity (Bake Axis Conversion on) imports the root at (0, 0, 0). Verified 2026-12-22.
    "static": {"object_types": {"MESH", "EMPTY"}, "bake_space_transform": False, "bake_anim": False},
    # Skinned meshes: Apply Transform is experimental with armatures; keep it off and validate in Unity.
    "skinned": {"object_types": {"MESH", "ARMATURE", "EMPTY"}, "bake_space_transform": False,
                "use_armature_deform_only": True, "bake_anim": False},
    "animation": {"object_types": {"ARMATURE"}, "bake_space_transform": False,
                  "use_armature_deform_only": True, "bake_anim": True,
                  "bake_anim_use_all_bones": True, "bake_anim_use_nla_strips": False,
                  "bake_anim_use_all_actions": True, "bake_anim_force_startend_keying": True,
                  "bake_anim_simplify_factor": 0.0},
}


def resolve_objects():
    if CONFIG["objects"]:
        missing = [n for n in CONFIG["objects"] if n not in bpy.data.objects]
        if missing:
            raise ValueError(f"Objects not found: {missing}")
        return [bpy.data.objects[n] for n in CONFIG["objects"]]
    coll = bpy.data.collections.get(CONFIG["collection"] or CONFIG["asset"])
    if coll is None:
        raise ValueError("Asset collection not found; set CONFIG['collection'] or CONFIG['objects'].")
    excluded = set()
    for c in [coll] + list(coll.children_recursive):
        if c.name.endswith("_WIP") or c.name.startswith("_"):
            excluded.update(o.name for o in c.all_objects)
    return [o for o in coll.all_objects if o.name not in excluded]


def main():
    out = CONFIG["output_path"]
    if not out.lower().endswith(".fbx"):
        raise ValueError("CONFIG['output_path'] must be an absolute .fbx path.")
    if os.path.exists(out) and not CONFIG["allow_overwrite"]:
        raise FileExistsError(f"Refusing to overwrite {out}. Use a new version name or get user approval.")
    os.makedirs(os.path.dirname(out), exist_ok=True)

    objs = resolve_objects()
    if not objs:
        raise ValueError("Nothing to export.")

    available = {p.identifier for p in bpy.ops.export_scene.fbx.get_rna_type().properties}
    wanted = dict(COMMON, **PROFILES[CONFIG["profile"]])
    kwargs = {k: v for k, v in wanted.items() if k in available}
    dropped = sorted(set(wanted) - set(kwargs))

    view_layer = bpy.context.view_layer
    prev_sel = [o for o in view_layer.objects if o.select_get()]
    prev_active = view_layer.objects.active
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    try:
        for o in view_layer.objects:
            o.select_set(False)
        not_in_layer = []
        for o in objs:
            if o.name in view_layer.objects:
                o.select_set(True)
            else:
                not_in_layer.append(o.name)
        view_layer.objects.active = objs[0] if objs[0].name in view_layer.objects else None
        result = bpy.ops.export_scene.fbx(filepath=out, **kwargs)
    finally:
        for o in view_layer.objects:
            o.select_set(o in prev_sel)
        view_layer.objects.active = prev_active

    print(json.dumps({
        "result": list(result),
        "file": out,
        "exists": os.path.exists(out),
        "size_bytes": os.path.getsize(out) if os.path.exists(out) else 0,
        "objects": [o.name for o in objs],
        "objects_not_in_view_layer": not_in_layer,
        "profile": CONFIG["profile"],
        "settings_applied": {k: (sorted(v) if isinstance(v, set) else v) for k, v in kwargs.items()},
        "settings_unavailable_in_this_blender": dropped,
        "script_version": SCRIPT_VERSION,
        "blender": bpy.app.version_string,
    }, indent=1))


main()
