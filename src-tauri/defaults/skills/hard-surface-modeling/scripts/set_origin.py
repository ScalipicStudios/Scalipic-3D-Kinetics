"""Zolt 3D Studio - set object origin (pivot) without moving geometry.

Run inside Blender via mcp__blender__execute_blender_code after editing CONFIG.
Anchors (computed from the world-space bounding box of the mesh vertices):
  BOTTOM_CENTER  - props, equipment, characters (feet on floor)
  MIN_CORNER     - modular environment kit pieces (snap to grid corner)
  CENTER         - bounding-box centre
  WORLD_ORIGIN   - world (0,0,0)
  CURSOR         - 3D cursor (e.g. a hinge or grip point placed beforehand)
Children keep their world transforms. Meshes shared by several objects are skipped.
"""
import bpy
from mathutils import Vector, Matrix

CONFIG = {
    "objects": [],                 # object names
    "anchor": "BOTTOM_CENTER",
}


def anchor_point(ob, anchor):
    if anchor == "WORLD_ORIGIN":
        return Vector((0, 0, 0))
    if anchor == "CURSOR":
        return bpy.context.scene.cursor.location.copy()
    pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c = (mn + mx) / 2
    if anchor == "BOTTOM_CENTER":
        return Vector((c.x, c.y, mn.z))
    if anchor == "MIN_CORNER":
        return mn
    if anchor == "CENTER":
        return c
    raise ValueError(f"Unknown anchor {anchor}")


def main():
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for name in CONFIG["objects"]:
        ob = bpy.data.objects.get(name)
        if ob is None or ob.type != "MESH":
            print(f"SKIP {name}: not a mesh object")
            continue
        if ob.data.users > 1:
            print(f"SKIP {name}: mesh data shared by {ob.data.users} users (make single-user first)")
            continue
        if not ob.data.vertices:
            print(f"SKIP {name}: empty mesh")
            continue
        world_p = anchor_point(ob, CONFIG["anchor"])
        local_p = ob.matrix_world.inverted() @ world_p
        child_mats = {ch.name: ch.matrix_world.copy() for ch in ob.children}
        ob.data.transform(Matrix.Translation(-local_p))
        mw = ob.matrix_world.copy()
        mw.translation = world_p
        ob.matrix_world = mw
        bpy.context.view_layer.update()
        for ch in ob.children:
            ch.matrix_world = child_mats[ch.name]
        print(f"ORIGIN {name} -> {CONFIG['anchor']} at {tuple(round(v, 5) for v in world_p)}")


main()
