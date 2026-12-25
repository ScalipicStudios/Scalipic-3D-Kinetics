"""Zolt 3D Studio - UV report (read-only).

Run inside Blender via mcp__blender__execute_blender_code after editing CONFIG.
Per mesh object and UV layer it reports:
  - island count, UV coverage of the 0-1 square
  - loops outside 0-1, zero-area UV faces, mirrored (flipped) UV faces
  - texel density (px/m) per island: min / median / max and spread
  - approximate overlap between different islands (raster test, CONFIG["grid"])
"""
import json
import math
import statistics

import bmesh
import bpy
from bpy_extras.bmesh_utils import bmesh_linked_uv_islands

CONFIG = {
    "objects": [],            # mesh names; empty = all meshes in collection
    "collection": None,       # used when objects is empty
    "uv_layer": None,         # None = active UV layer
    "texture_px": 2048,       # texture resolution the density is measured against
    "target_density": None,   # px/m approved in the brief, or None
    "tolerance": 0.2,         # +/-20% around target_density
    "grid": 512,              # raster resolution for the overlap estimate
}


def tri_area2d(a, b, c):
    return 0.5 * ((b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y))


def face_uv_area(face, uv):
    loops = face.loops
    a = loops[0][uv].uv
    total = 0.0
    for i in range(1, len(loops) - 1):
        total += tri_area2d(a, loops[i][uv].uv, loops[i + 1][uv].uv)
    return total  # signed


def point_in_tri(px, py, a, b, c):
    d1 = (px - b.x) * (a.y - b.y) - (a.x - b.x) * (py - b.y)
    d2 = (px - c.x) * (b.y - c.y) - (b.x - c.x) * (py - c.y)
    d3 = (px - a.x) * (c.y - a.y) - (c.x - a.x) * (py - a.y)
    neg = d1 < 0 or d2 < 0 or d3 < 0
    pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (neg and pos)


def raster_islands(islands, uv, grid):
    owner = {}
    overlap = set()
    for idx, faces in enumerate(islands):
        for f in faces:
            loops = f.loops
            a = loops[0][uv].uv
            for i in range(1, len(loops) - 1):
                b, c = loops[i][uv].uv, loops[i + 1][uv].uv
                xs, ys = (a.x, b.x, c.x), (a.y, b.y, c.y)
                x0, x1 = max(0, int(min(xs) * grid)), min(grid - 1, int(max(xs) * grid))
                y0, y1 = max(0, int(min(ys) * grid)), min(grid - 1, int(max(ys) * grid))
                for gx in range(x0, x1 + 1):
                    for gy in range(y0, y1 + 1):
                        if point_in_tri((gx + 0.5) / grid, (gy + 0.5) / grid, a, b, c):
                            key = gx * grid + gy
                            prev = owner.get(key)
                            if prev is None:
                                owner[key] = idx
                            elif prev != idx:
                                overlap.add(key)
    return len(owner), len(overlap)


def report_object(ob):
    me = ob.data
    if not me.uv_layers:
        return {"object": ob.name, "status": "FAIL", "detail": "no UV layers"}
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(ob.matrix_world)  # world-space areas for density
    layer_name = CONFIG["uv_layer"] or me.uv_layers.active.name
    uv = bm.loops.layers.uv.get(layer_name)
    if uv is None:
        bm.free()
        return {"object": ob.name, "status": "FAIL", "detail": f"UV layer '{layer_name}' missing"}

    islands = bmesh_linked_uv_islands(bm, uv)
    outside = sum(1 for f in bm.faces for l in f.loops
                  if not (0.0 <= l[uv].uv.x <= 1.0 and 0.0 <= l[uv].uv.y <= 1.0))
    zero_uv, flipped = 0, 0
    densities = []
    for faces in islands:
        a3, a2 = 0.0, 0.0
        for f in faces:
            sa = face_uv_area(f, uv)
            if abs(sa) < 1e-12:
                zero_uv += 1
            elif sa < 0:
                flipped += 1
            a3 += f.calc_area()
            a2 += abs(sa)
        if a3 > 1e-12 and a2 > 0:
            densities.append(math.sqrt(a2 / a3) * CONFIG["texture_px"])

    covered, overlapped = raster_islands(islands, uv, CONFIG["grid"])
    cells = CONFIG["grid"] ** 2
    bm.free()

    res = {
        "object": ob.name, "uv_layer": layer_name, "uv_layers": [l.name for l in me.uv_layers],
        "islands": len(islands),
        "coverage_pct": round(100.0 * covered / cells, 2),
        "overlap_pct_between_islands": round(100.0 * overlapped / cells, 3),
        "loops_outside_0_1": outside, "zero_area_uv_faces": zero_uv, "mirrored_uv_faces": flipped,
    }
    if densities:
        res["texel_density_px_per_m"] = {
            "min": round(min(densities), 1), "median": round(statistics.median(densities), 1),
            "max": round(max(densities), 1),
            "spread_pct": round(100.0 * (max(densities) - min(densities)) / statistics.median(densities), 1),
        }
        tgt = CONFIG["target_density"]
        if tgt:
            lo, hi = tgt * (1 - CONFIG["tolerance"]), tgt * (1 + CONFIG["tolerance"])
            res["islands_out_of_density_range"] = sum(1 for d in densities if not lo <= d <= hi)
    status = "PASS"
    if zero_uv or outside or overlapped:
        status = "WARNING"  # overlap/outside may be intentional (mirroring, tiling) - human decision
    res["status"] = status
    return res


def main():
    if CONFIG["objects"]:
        objs = [bpy.data.objects[n] for n in CONFIG["objects"]]
    elif CONFIG["collection"]:
        objs = [o for o in bpy.data.collections[CONFIG["collection"]].all_objects if o.type == "MESH"]
    else:
        raise ValueError("Set CONFIG['objects'] or CONFIG['collection'].")
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")  # make sure mesh data is up to date
    print(json.dumps([report_object(o) for o in objs if o.type == "MESH"], indent=1))


main()
