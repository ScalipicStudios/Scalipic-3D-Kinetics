"""Zolt 3D Studio - scene audit (read-only, v1.2.0).

Run inside Blender via mcp__blender__execute_blender_code.
Prints a JSON summary of units, collections, objects and orphan data-blocks.
Changes nothing: no cleanup, no purge, no object/material edits, no saving.
"""
import json

import bpy

SCRIPT_VERSION = "1.2.0"

CONFIG = {
    # Limit the object list to one collection tree (name) or None for the whole scene.
    "collection": None,
}

# Studio standard (docs/standards/technical-standards.md section 2): 1 Blender Unit = 1 metre.
UNIT_STANDARD = {"system": "METRIC", "scale_length": 1.0, "length_unit": "METERS", "system_rotation": "DEGREES"}

# bpy.data collections scanned for orphans (only those present in this Blender build are used).
ORPHAN_SCAN = ("objects", "meshes", "curves", "armatures", "materials", "textures", "images",
               "node_groups", "lights", "cameras", "worlds", "actions", "collections",
               "grease_pencils", "particles", "lattices", "metaballs", "fonts", "speakers",
               "volumes", "pointclouds", "hair_curves", "sounds", "movieclips", "masks",
               "linestyles", "palettes", "cache_files", "lightprobes", "paint_curves")
# Images Blender manages itself; they normally have 0 users and are not real orphans.
INTERNAL_IMAGES = {"Render Result", "Viewer Node"}


def collection_objects(coll_name):
    coll = bpy.data.collections.get(coll_name)
    if coll is None:
        raise ValueError(f"Collection not found: {coll_name}")
    return list(coll.all_objects)


def unit_report(us):
    values = {k: getattr(us, k, None) for k in UNIT_STANDARD}
    checks = {}
    for k, v in UNIT_STANDARD.items():
        cur = values[k]
        checks[k] = (abs(cur - v) < 1e-6) if isinstance(v, float) and cur is not None else cur == v
    return {**values, "matches_standard": checks, "studio_standard": all(checks.values())}


def orphan_report():
    """Data-blocks with zero users (they would be dropped on save/reload or purge).
    Also lists data kept only by a fake user, separately. Read-only."""
    orphans, fake_only, internal = {}, {}, []
    scene_objects = {o.name for sc in bpy.data.scenes for o in sc.objects}
    for attr in ORPHAN_SCAN:
        coll = getattr(bpy.data, attr, None)
        if coll is None:
            continue
        for idb in coll:
            if getattr(idb, "library", None) is not None:
                continue  # linked data is managed by its library file
            if attr == "images" and idb.name in INTERNAL_IMAGES:
                internal.append(idb.name)
                continue
            if idb.users == 0:
                orphans.setdefault(attr, []).append(idb.name)
            elif idb.use_fake_user and idb.users == 1:
                fake_only.setdefault(attr, []).append(idb.name)
    unlinked_objects = sorted(o.name for o in bpy.data.objects if o.name not in scene_objects and o.users > 0)

    # Indirect orphans: data used ONLY by orphans (e.g. a material on an orphan mesh).
    # A recursive purge would remove them too. Computed from bpy.data.user_map (read-only).
    orphan_ids = set()
    for attr, names in orphans.items():
        coll = getattr(bpy.data, attr)
        orphan_ids.update(coll[n] for n in names if n in coll)
    user_map = bpy.data.user_map()
    indirect = {}
    changed = True
    while changed:
        changed = False
        for idb, users in user_map.items():
            if idb in orphan_ids or not users or getattr(idb, "use_fake_user", False):
                continue
            if getattr(idb, "library", None) is not None:
                continue
            if all(u in orphan_ids for u in users):
                orphan_ids.add(idb)
                indirect.setdefault(type(idb).__name__, []).append(
                    f"{idb.name} (used only by: {', '.join(sorted(u.name for u in users))})")
                changed = True

    return {
        "orphans_zero_users": orphans,
        "orphan_count": sum(len(v) for v in orphans.values()),
        "indirect_orphans": indirect,
        "indirect_orphan_count": sum(len(v) for v in indirect.values()),
        "kept_only_by_fake_user": fake_only,
        "objects_not_in_any_scene": unlinked_objects,
        "internal_images_ignored": internal,
    }


def main():
    scene = bpy.context.scene
    objs = collection_objects(CONFIG["collection"]) if CONFIG["collection"] else list(scene.objects)

    report = {
        "script_version": SCRIPT_VERSION,
        "blender_version": bpy.app.version_string,
        "file": bpy.data.filepath or "<unsaved>",
        "is_dirty": bpy.data.is_dirty,
        "scene": scene.name,
        "units": unit_report(scene.unit_settings),
        "render_engine": scene.render.engine,
        "fps": scene.render.fps / scene.render.fps_base,
        "collections": [
            {"name": c.name, "objects": len(c.objects), "children": [ch.name for ch in c.children]}
            for c in bpy.data.collections
        ],
        "datablock_counts": {a: len(getattr(bpy.data, a)) for a in ORPHAN_SCAN if getattr(bpy.data, a, None) is not None},
        "objects": [],
        "orphan_data": orphan_report(),
    }

    for ob in objs:
        entry = {
            "name": ob.name,
            "type": ob.type,
            "data": ob.data.name if ob.data else None,
            "collections": [c.name for c in ob.users_collection],
            "parent": ob.parent.name if ob.parent else None,
            "location": [round(v, 4) for v in ob.location],
            "rotation_euler_deg": [round(v * 57.29578, 3) for v in ob.rotation_euler],
            "scale": [round(v, 4) for v in ob.scale],
            "dimensions_m": [round(v, 4) for v in ob.dimensions],
            "hidden_viewport": ob.hide_get() if ob.name in bpy.context.view_layer.objects else None,
            "hidden_render": ob.hide_render,
            "modifiers": [f"{m.type}:{m.name}" for m in getattr(ob, "modifiers", [])],
        }
        if ob.type == "MESH":
            me = ob.data
            # Triangle count from polygons (no mesh cache is written).
            entry.update({
                "verts": len(me.vertices),
                "faces": len(me.polygons),
                "tris": sum(len(p.vertices) - 2 for p in me.polygons),
                "uv_layers": [uv.name for uv in me.uv_layers],
                "materials": [s.material.name if s.material else None for s in ob.material_slots],
            })
        elif ob.type == "ARMATURE":
            entry["bones"] = len(ob.data.bones)
        report["objects"].append(entry)

    print(json.dumps(report, indent=1))


main()
