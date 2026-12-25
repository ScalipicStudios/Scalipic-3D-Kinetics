"""Zolt 3D Studio - asset validation (read-only on the scene).

Run inside Blender via mcp__blender__execute_blender_code after editing CONFIG.
Checks an asset collection against CLAUDE.md section 8 and
docs/standards/technical-standards.md, prints a JSON result and, if
report_dir is set, writes <Asset>_QA_<stage>_<YYYYMMDD>.json/.md
(never overwriting an existing report).

Statuses: PASS, WARNING, FAIL, NOT RUN, NOT APPLICABLE.
- NOT RUN is never counted as PASS (it makes the result PASS WITH WARNINGS).
- NOT APPLICABLE is used ONLY for checks the STAGE_RULES table declares out of
  scope for the configured stage (e.g. UVs at highpoly). It is neutral in the
  overall result and is always listed in the report. Geometry, normals,
  dimensions, transforms and integrity checks are never NOT APPLICABLE.
"""
import datetime
import json
import os
import re

import bmesh
import bpy

SCRIPT_VERSION = "1.1.0"

CONFIG = {
    "asset": "",                 # e.g. "Prop_MilitaryCrate_001"
    "collection": None,          # defaults to the asset name
    "category": None,            # character | creature | weapon | equipment | environment | prop
    "stage": "check",            # blockout | highpoly | lowpoly | uv | texturing | rig | export | final
    "deforming": None,           # True/False; None = auto-detect from Armature modifiers
    "budgets": {                 # ONLY values approved in the brief. None = report without limit.
        "tris_total": None,
        "tris_per_object": {},   # {"ObjectName": 12000}
        "materials_total": None,
        "texture_max_px": None,
        "max_bone_influences": 4,  # Unity default skin weights; change only if the project changes it
    },
    "report_dir": None,          # absolute path to projects/<cat>/<Asset>/reports, or None
}

# Which stage-dependent check groups are REQUIRED at each pipeline stage (CLAUDE.md section 4).
# False -> the group is reported once as NOT APPLICABLE. Unknown stages raise an error.
STAGE_RULES = {
    #             UVs    materials textures
    "blockout":  {"uv": False, "materials": False, "textures": False},
    "highpoly":  {"uv": False, "materials": False, "textures": False},
    "lowpoly":   {"uv": False, "materials": False, "textures": False},
    "uv":        {"uv": True,  "materials": False, "textures": False},
    "texturing": {"uv": True,  "materials": True,  "textures": True},
    "rig":       {"uv": True,  "materials": True,  "textures": True},
    "export":    {"uv": True,  "materials": True,  "textures": True},
    "final":     {"uv": True,  "materials": True,  "textures": True},
    "check":     {"uv": True,  "materials": True,  "textures": True},
}
STATUSES = ("FAIL", "WARNING", "NOT RUN", "NOT APPLICABLE", "PASS")

NAME_RE = re.compile(r"^(Character|Creature|Weapon|Equipment|Environment|Prop)_[A-Za-z0-9]+(_[A-Za-z0-9]+)*$")
DUP_SUFFIX_RE = re.compile(r"\.\d{3}$")
EPS = 1e-6

results = []


def add(check, status, detail, obj=None, owner=None):
    results.append({"check": check, "status": status, "object": obj, "detail": detail, "owner": owner})


def gather_objects(coll_name):
    coll = bpy.data.collections.get(coll_name)
    if coll is None:
        return None, []
    excluded = set()
    for c in [coll] + list(coll.children_recursive):
        if c.name.endswith("_WIP") or c.name.startswith("_"):
            excluded.update(o.name for o in c.all_objects)
    objs = [o for o in coll.all_objects if o.name not in excluded]
    return coll, objs


def check_scene():
    us = bpy.context.scene.unit_settings
    # technical-standards.md section 2: METRIC, scale 1.0 (1 BU = 1 m), METERS, DEGREES
    ok = (us.system == "METRIC" and abs(us.scale_length - 1.0) < EPS
          and us.length_unit == "METERS" and us.system_rotation == "DEGREES")
    add("Units (METRIC, scale 1.0, METERS, DEGREES)", "PASS" if ok else "FAIL",
        f"system={us.system} scale_length={us.scale_length} length_unit={us.length_unit} "
        f"rotation={us.system_rotation}", owner="technical-artist")
    add("File saved", "PASS" if bpy.data.filepath else "FAIL",
        bpy.data.filepath or "unsaved file", owner="technical-artist")
    if bpy.data.is_dirty:
        add("Unsaved changes", "WARNING", "file has unsaved changes; save a version before delivery")


def check_names(objs):
    for ob in objs:
        if DUP_SUFFIX_RE.search(ob.name):
            add("Naming", "WARNING", "Blender duplicate suffix (.###) in name", ob.name)
        elif ob.type in {"MESH", "ARMATURE"} and not NAME_RE.match(ob.name):
            add("Naming", "WARNING", "does not match Category_Name_... convention", ob.name)


def check_transforms(objs):
    for ob in objs:
        if ob.type not in {"MESH", "ARMATURE", "EMPTY"}:
            continue
        sc = ob.scale
        if any(v < 0 for v in sc):
            add("Negative scale", "FAIL", f"scale={tuple(round(v, 4) for v in sc)}", ob.name, "technical-artist")
        elif any(abs(v - 1.0) > EPS for v in sc):
            add("Scale applied", "FAIL", f"scale={tuple(round(v, 4) for v in sc)}", ob.name, "technical-artist")
        angle = ob.matrix_basis.to_quaternion().angle
        if angle > 1e-5:
            add("Rotation applied", "WARNING",
                f"non-zero rotation ({angle * 57.29578:.3f} deg; allowed for intentional moving-part pivots; confirm)",
                ob.name)


def evaluated_mesh(ob, depsgraph):
    ob_eval = ob.evaluated_get(depsgraph)
    return ob_eval, ob_eval.to_mesh()


def shell_orientation(bm):
    """Signed volume per connected shell. Returns (closed_outward, closed_inward, open_shells)."""
    bm.faces.ensure_lookup_table()
    seen, outward, inward, open_sh = set(), 0, 0, 0
    for f0 in bm.faces:
        if f0.index in seen:
            continue
        stack, vol, is_open = [f0], 0.0, False
        seen.add(f0.index)
        while stack:
            f = stack.pop()
            co = [v.co for v in f.verts]
            for i in range(1, len(co) - 1):
                vol += co[0].dot(co[i].cross(co[i + 1])) / 6.0
            for e in f.edges:
                if not e.is_manifold:
                    is_open = True
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        if is_open:
            open_sh += 1
        elif vol > 0:
            outward += 1
        else:
            inward += 1
    return outward, inward, open_sh


def check_meshes(objs, deforming_flag, category, budgets, rules):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    stats = {}
    for ob in [o for o in objs if o.type == "MESH"]:
        deforming = deforming_flag
        if deforming is None:
            deforming = any(m.type == "ARMATURE" for m in ob.modifiers)
        ob_eval, me = evaluated_mesh(ob, depsgraph)
        try:
            me.calc_loop_triangles()
            tris = len(me.loop_triangles)
            total_tris += tris
            bm = bmesh.new()
            bm.from_mesh(me)
            non_manifold = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
            boundary = sum(1 for e in bm.edges if e.is_boundary)
            loose_v = sum(1 for v in bm.verts if not v.link_edges)
            wire_e = sum(1 for e in bm.edges if e.is_wire)
            ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
            zero_faces = sum(1 for f in bm.faces if f.calc_area() < 1e-10)
            doubles = len(bmesh.ops.find_doubles(bm, verts=bm.verts, dist=1e-5)["targetmap"])
            out_sh, in_sh, open_sh = shell_orientation(bm)
            bm.free()

            # Normals orientation (scripted, every stage): closed shells must enclose positive volume.
            if in_sh:
                add("Normals orientation", "FAIL", f"{in_sh} closed shell(s) with inward normals "
                    f"({out_sh} outward)", ob.name, "technical-artist")
            elif open_sh:
                add("Normals orientation", "NOT RUN", f"{open_sh} open shell(s) cannot be tested by volume; "
                    f"verify with Face Orientation ({out_sh} closed shells outward)", ob.name)
            else:
                add("Normals orientation", "PASS", f"{out_sh}/{out_sh} closed shells outward", ob.name)

            stats[ob.name] = {"tris": tris, "verts": len(me.vertices), "ngons": ngons,
                              "non_manifold": non_manifold, "boundary_edges": boundary}

            add("Non-manifold edges", "FAIL" if non_manifold else "PASS", f"{non_manifold}", ob.name, "technical-artist")
            if boundary:
                st = "WARNING" if category in {"character", "creature"} else "PASS"
                add("Open boundary edges", st, f"{boundary} (intentional for floating/detail parts?)", ob.name)
            if loose_v or wire_e:
                add("Loose geometry", "WARNING", f"loose verts={loose_v} wire edges={wire_e}", ob.name, "technical-artist")
            if ngons:
                add("Ngons", "WARNING",
                    f"{ngons} ngons{' on deforming mesh' if deforming else ''}; FBX tangent export needs tris/quads",
                    ob.name, "technical-artist")
            if zero_faces:
                add("Zero-area faces", "WARNING", f"{zero_faces}", ob.name, "technical-artist")
            if doubles:
                add("Duplicate vertices", "WARNING", f"{doubles} within 0.01 mm", ob.name, "technical-artist")

            limit = budgets.get("tris_per_object", {}).get(ob.name)
            if limit is not None:
                add("Triangle budget (object)", "PASS" if tris <= limit else "FAIL", f"{tris} / {limit}", ob.name, "technical-artist")

            # UVs (stage-dependent; NOT APPLICABLE is reported once in main())
            uvs = ob.data.uv_layers
            if not rules["uv"]:
                pass
            elif len(uvs) == 0:
                add("UV map present", "FAIL", "no UV layers", ob.name, "technical-artist")
            else:
                if len(uvs) > 2:
                    add("UV layer count", "WARNING", f"{len(uvs)} layers (studio expects UV0 textures, UV1 lightmap)", ob.name)
                uv = me.uv_layers.active.data if me.uv_layers.active else None
                if uv is not None:
                    outside = sum(1 for d in uv if not (-EPS <= d.uv.x <= 1 + EPS and -EPS <= d.uv.y <= 1 + EPS))
                    if outside:
                        add("UVs inside 0-1", "WARNING", f"{outside} loops outside 0-1 (ok only for tiling materials)", ob.name)

            # Materials (stage-dependent; NOT APPLICABLE is reported once in main())
            slots = ob.material_slots
            if not rules["materials"]:
                pass
            elif not slots:
                add("Material assigned", "FAIL", "no material slots", ob.name, "texture-artist")
            else:
                empty = [i for i, s in enumerate(slots) if s.material is None]
                if empty:
                    add("Empty material slots", "FAIL", f"slots {empty}", ob.name, "texture-artist")
                used = {p.material_index for p in me.polygons}
                unused = [i for i in range(len(slots)) if i not in used]
                if unused:
                    add("Unused material slots", "WARNING", f"slots {unused}", ob.name, "technical-artist")

            if deforming:
                check_weights(ob, budgets.get("max_bone_influences", 4))
        finally:
            ob_eval.to_mesh_clear()

        mods = [m.type for m in ob.modifiers if m.show_render]
        if mods:
            add("Unapplied modifiers", "WARNING", f"{mods} (exported only if use_mesh_modifiers=True)", ob.name)

    add("Triangle count (total, evaluated)", "PASS", f"{total_tris}")
    if budgets.get("tris_total") is not None:
        lim = budgets["tris_total"]
        add("Triangle budget (total)", "PASS" if total_tris <= lim else "FAIL", f"{total_tris} / {lim}", owner="technical-artist")
    else:
        add("Triangle budget (total)", "WARNING", "no approved budget in brief")
    return stats, total_tris


def check_weights(ob, max_influences):
    arm_mods = [m for m in ob.modifiers if m.type == "ARMATURE"]
    if not arm_mods or not any(m.object for m in arm_mods):
        add("Armature modifier", "FAIL", "deforming mesh without armature target", ob.name, "technical-artist")
        return
    arm = next(m.object for m in arm_mods if m.object)
    deform_names = {b.name for b in arm.data.bones if b.use_deform}
    group_names = {g.index: g.name for g in ob.vertex_groups}
    unweighted, over = 0, 0
    for v in ob.data.vertices:
        infl = [g for g in v.groups if group_names.get(g.group) in deform_names and g.weight > 1e-4]
        if not infl:
            unweighted += 1
        elif len(infl) > max_influences:
            over += 1
    add("Unweighted vertices", "FAIL" if unweighted else "PASS", f"{unweighted}", ob.name, "technical-artist")
    if over:
        add("Bone influences", "WARNING", f"{over} verts exceed {max_influences} influences", ob.name, "technical-artist")


def check_armatures(objs):
    arms = [o for o in objs if o.type == "ARMATURE"]
    for arm in arms:
        bones = arm.data.bones
        roots = [b.name for b in bones if b.parent is None]
        deform = sum(1 for b in bones if b.use_deform)
        add("Armature hierarchy", "PASS" if len(roots) == 1 else "WARNING",
            f"bones={len(bones)} deform={deform} roots={roots}", arm.name, "technical-artist")
    if arms:
        add("Unity Humanoid/Generic mapping", "NOT RUN", "must be verified in Unity Avatar configuration")


def image_role(node, tree):
    for link in tree.links:
        if link.from_node == node:
            if link.to_node.type == "NORMAL_MAP":
                return "normal"
            if link.to_node.type == "BSDF_PRINCIPLED":
                sock = link.to_socket.identifier.lower()
                if "base" in sock or "emission" in sock:
                    return "color"
                return "data"
    name = (node.image.name if node.image else "").lower()
    if "normal" in name:
        return "normal"
    if any(k in name for k in ("maskmap", "roughness", "metallic", "_ao", "height", "smoothness")):
        return "data"
    return "color"


def check_textures(objs, budgets):
    mats = {s.material for o in objs if o.type == "MESH" for s in o.material_slots if s.material}
    add("Material count (unique)", "PASS", f"{len(mats)}: {sorted(m.name for m in mats)}")
    if budgets.get("materials_total") is not None:
        lim = budgets["materials_total"]
        add("Material budget", "PASS" if len(mats) <= lim else "FAIL", f"{len(mats)} / {lim}", owner="technical-artist")
    max_px = budgets.get("texture_max_px")
    seen = set()
    for mat in mats:
        if not mat.use_nodes or not mat.node_tree:
            add("Material uses nodes", "WARNING", "material without node tree", mat.name, "texture-artist")
            continue
        if not any(n.type == "BSDF_PRINCIPLED" for n in mat.node_tree.nodes):
            add("Principled BSDF", "WARNING", "no Principled BSDF (FBX/Unity mapping unclear)", mat.name, "texture-artist")
        for node in mat.node_tree.nodes:
            if node.type != "TEX_IMAGE":
                continue
            img = node.image
            if img is None:
                add("Image texture assigned", "FAIL", f"empty Image Texture node '{node.name}'", mat.name, "texture-artist")
                continue
            if img.name in seen:
                continue
            seen.add(img.name)
            path = bpy.path.abspath(img.filepath) if img.filepath else ""
            if not img.packed_file and img.source == "FILE" and (not path or not os.path.exists(path)):
                add("Texture file exists", "FAIL", f"missing file: {img.filepath}", img.name, "texture-artist")
                continue
            w, h = img.size[0], img.size[1]
            if w == 0 or h == 0:
                add("Texture loaded", "FAIL", "image has no data", img.name, "texture-artist")
                continue
            if (w & (w - 1)) or (h & (h - 1)):
                add("Power-of-two size", "WARNING", f"{w}x{h}", img.name, "texture-artist")
            if max_px is not None and max(w, h) > max_px:
                add("Texture resolution budget", "FAIL", f"{w}x{h} > {max_px}", img.name, "texture-artist")
            role = image_role(node, mat.node_tree)
            cs = img.colorspace_settings.name
            if role in {"normal", "data"} and cs.lower() not in {"non-color", "raw", "linear", "generic data"}:
                add("Colour space", "FAIL" if role == "normal" else "WARNING",
                    f"{role} map uses '{cs}', expected Non-Color", img.name, "texture-artist")


def check_hidden(objs):
    vl = bpy.context.view_layer.objects
    for ob in objs:
        hidden = ob.hide_render or (ob.name in vl and ob.hide_get())
        if hidden:
            add("Hidden objects in deliverable", "WARNING", "hidden object inside asset collection", ob.name)


def check_pivot(objs, category):
    if category not in {"prop", "equipment", "environment"}:
        return
    for ob in [o for o in objs if o.type == "MESH" and o.parent is None]:
        min_z = min((ob.matrix_world @ v.co).z for v in ob.data.vertices) if ob.data.vertices else 0.0
        offset = min_z - ob.matrix_world.translation.z
        if category == "prop" and abs(offset) > 1e-3:
            add("Pivot at base", "WARNING", f"lowest point is {offset:+.4f} m from origin", ob.name, "technical-artist")


def summarise():
    # NOT APPLICABLE is neutral: it neither passes nor fails a check that is out of scope for the stage.
    statuses = {r["status"] for r in results if r["status"] != "NOT APPLICABLE"}
    if "FAIL" in statuses:
        return "FAIL"
    if statuses & {"WARNING", "NOT RUN"}:
        return "PASS WITH WARNINGS"
    return "PASS"


def unique_path(path):
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = f"{base}_{n}{ext}"
        n += 1
    return path


def write_reports(report):
    d = CONFIG["report_dir"]
    if not os.path.isdir(d):
        # Never create directories without approval (create the asset folder first, with approval).
        raise FileNotFoundError(f"report_dir does not exist: {d}. Create it with user approval, or set report_dir=None.")
    stem = f"{CONFIG['asset']}_QA_{CONFIG['stage']}_{datetime.date.today():%Y%m%d}"
    jpath = unique_path(os.path.join(d, stem + ".json"))
    mpath = unique_path(os.path.join(d, stem + ".md"))
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    lines = [f"# QA Report - {CONFIG['asset']}", "",
             f"- Stage: {CONFIG['stage']}", f"- Result: **{report['result']}**",
             f"- File: {report['file']}", f"- Blender: {report['blender']}",
             f"- Script: validate_asset.py {SCRIPT_VERSION}", f"- Date: {report['date']}", "",
             "| Status | Check | Object | Detail | Owner |", "|---|---|---|---|---|"]
    order = {s: i for i, s in enumerate(STATUSES)}
    for r in sorted(report["checks"], key=lambda r: order.get(r["status"], 9)):
        lines.append(f"| {r['status']} | {r['check']} | {r['object'] or ''} | {r['detail']} | {r['owner'] or ''} |")
    lines += ["", "## Visual inspection", "", "_To be completed by Quality Assurance with mcp__blender__look evidence._",
              "", "## Unity validation", "", "NOT RUN - awaiting import into Unity 6000.7.1f1 HDRP.", ""]
    with open(mpath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return jpath, mpath


def main():
    if not CONFIG["asset"]:
        raise ValueError("Set CONFIG['asset'].")
    stage = CONFIG["stage"]
    if stage not in STAGE_RULES:
        raise ValueError(f"Unknown stage '{stage}'. Valid: {sorted(STAGE_RULES)}")
    rules = STAGE_RULES[stage]
    coll_name = CONFIG["collection"] or CONFIG["asset"]
    check_scene()
    coll, objs = gather_objects(coll_name)
    if coll is None:
        add("Asset collection exists", "FAIL", f"collection '{coll_name}' not found", owner="technical-artist")
        objs = []
    elif not objs:
        add("Asset collection has objects", "FAIL", f"collection '{coll_name}' is empty")
    stats, total = {}, 0
    if objs:
        check_names(objs)
        check_transforms(objs)
        stats, total = check_meshes(objs, CONFIG["deforming"], CONFIG["category"], CONFIG["budgets"], rules)
        check_armatures(objs)
        if rules["materials"] or rules["textures"]:
            check_textures(objs, CONFIG["budgets"])
        check_hidden(objs)
        check_pivot(objs, CONFIG["category"])
    na = f"not required at stage '{stage}' (STAGE_RULES)"
    n_mesh = sum(1 for o in objs if o.type == "MESH")
    if not rules["uv"]:
        add("UV map present", "NOT APPLICABLE", f"{na}; {n_mesh} meshes not checked")
        add("UV overlap", "NOT APPLICABLE", na)
    else:
        add("UV overlap", "NOT RUN", "use uv-unwrapping skill overlap check")
    if not rules["materials"]:
        add("Material assigned / material budget", "NOT APPLICABLE", f"{na}; {n_mesh} meshes not checked")
    if not rules["textures"]:
        add("Textures (resolution, colour space, files)", "NOT APPLICABLE", na)
    add("Unity import", "NOT RUN", "awaiting Unity import - verify in Unity 6000.7.1f1 HDRP")

    report = {
        "asset": CONFIG["asset"], "stage": CONFIG["stage"], "category": CONFIG["category"],
        "result": summarise(), "file": bpy.data.filepath or "<unsaved>",
        "blender": bpy.app.version_string, "script_version": SCRIPT_VERSION,
        "date": datetime.datetime.now().isoformat(timespec="seconds"),
        "config": CONFIG, "mesh_stats": stats, "tris_total": total, "checks": results,
    }
    if CONFIG["report_dir"]:
        jpath, mpath = write_reports(report)
        report["written"] = [jpath, mpath]
    print(json.dumps({k: report[k] for k in ("asset", "stage", "result", "tris_total")}, indent=1))
    counts = {s: sum(1 for r in results if r["status"] == s) for s in STATUSES}
    print("COUNTS", counts)
    for r in results:
        if r["status"] != "PASS":
            print(f"{r['status']:8} {r['check']} | {r['object'] or '-'} | {r['detail']}")
    if report.get("written"):
        print("WRITTEN", report["written"])


main()
