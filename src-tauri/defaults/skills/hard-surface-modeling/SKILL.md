---
name: hard-surface-modeling
description: Model realistic manufactured objects in Blender 5.3.1 - firearms, military and tactical equipment, armour, mechanical parts, vehicles, industrial and sci-fi hardware - from a dimension sheet through blockout, non-destructive construction (bevel, boolean, mirror, array, weighted normals), high-poly for baking, game-ready low-poly with correct pivots and separate moving parts. Use for any Weapon_*, Equipment_* or mechanical Prop_* asset.
---

# Hard Surface Modeling

The `hard-surface-artist` agent owns this skill.

## When to use
- Any manufactured object: weapons, equipment, armour, vehicles, mechanical or industrial props.
- Environment pieces with mechanical detail (the `environment-art` skill refers to this one).

## Required inputs
- The approved brief, with a **dimension sheet**: overall size plus the key sub-dimensions,
  each labelled *observed* (from a reference) or *assumed*.
- Orthographic references where possible (`references/` or the asset's `references/`).
- The list of moving parts, the attachment points and the intended pivot (grip, base or hinge).
- The approved budget and the camera use (first person needs denser silhouettes than third person).

## Step-by-step

### 1. Setup
- `blender-control` steps 1–2 (connect, inspect, metric units, collections `<Asset>_High`,
  `<Asset>_Low`, `<Asset>_WIP`).
- Optional reference planes: load the orthographic images as empties (image) in `<Asset>_WIP`,
  scaled so that a known measurement matches in metres.
```python
import bpy
img = bpy.data.images.load(r"<abs path to side reference>")
e = bpy.data.objects.new("REF_Side", None)
e.empty_display_type = "IMAGE"; e.data = img
e.empty_display_size = 0.85            # set so the reference length matches the dimension sheet
e.rotation_euler = (1.5708, 0, 0)      # stand it up on the XZ plane (side view)
bpy.data.collections["<Asset>_WIP"].objects.link(e)
```

### 2. Blockout (checkpoint)
- Build the main volumes from primitives at **real size**, with dimensions set in metres
  (`ob.dimensions = (x, y, z)`, then apply the scale).
- Orientation convention: the object's front faces **+Y** in Blender (it becomes +Z forward in
  Unity with the studio export; technical-standards §2, since 2026-12-22). Weapons point the muzzle along +Y.
- Check the overall dimensions against the sheet:
  `mcp__blender__get_scene_info` with `root="<Asset>"` and `fields=["size"]`.
- **Checkpoint:** `look` with `mode="angles"`, `views=["front","left","top","three_quarter"]`,
  `shading="solid"`. Send it to the Art Director and stop for approval.

### 3. Construction pass (non-destructive)
Typical modifier stack, in order: Mirror → Boolean(s) → Bevel → Weighted Normal (low) or
Subdivision (high).
```python
import bpy, math
ob = bpy.data.objects["<Asset>_Receiver_High"]
m = ob.modifiers.new("Mirror", "MIRROR"); m.use_axis[0] = True; m.use_clip = True
b = ob.modifiers.new("Bool_Cut", "BOOLEAN"); b.operation = "DIFFERENCE"
b.object = bpy.data.objects["CUT_Port"]       # cutters live in <Asset>_WIP, shown as wire
# read solver enum names, they changed across versions:
print([i.identifier for i in b.bl_rna.properties["solver"].enum_items])
bv = ob.modifiers.new("Bevel", "BEVEL")
bv.width = 0.0015; bv.segments = 3; bv.limit_method = "ANGLE"; bv.angle_limit = math.radians(30)
bv.harden_normals = True
wn = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL"); wn.keep_sharp = True
```
- Bevel widths in **real metres**: about 0.5–2 mm on machined metal, larger on cast or moulded parts.
- Cutter objects: prefix them `CUT_`, keep them in `<Asset>_WIP`, and set `display_type = "WIRE"` and `hide_render = True`.
- Manufacturing logic: consistent wall thicknesses, believable fasteners (screws and rivets
  as separate floating geometry in the high-poly), seams between parts, and draft on moulded plastics.
- Moving parts are separate objects from the start (for example `<Asset>_Bolt`, `<Asset>_Trigger`, `<Asset>_Mag`).

### 4. High-poly (for baking)
- A Subdivision Surface over support loops, or a bevel with several segments plus smooth shading.
- Floating details (screws, text plates, vents) can float over the surface. They bake into the
  normal map and are not part of the low-poly.
- Names: `<Asset>_<Part>_High` must pair with `<Asset>_<Part>_Low` (for baking by name and for exploded bakes).

### 5. Low-poly (game mesh)
- Remove or reduce the subdivision and bevels: 1–2 bevel segments on silhouette edges only, plus
  a Weighted Normal modifier.
- Smoothing: hard edges = UV seams. Use Smooth by Angle for the rest (`blender-control` step 3:
  check that the operator exists).
- Remove faces the player never sees (inside the receiver or under fixed parts), unless they
  are needed for animation.
- Keep within the approved budget (`retopology` skill for the cleanup and LODs).

### 6. Pivots and attachment
Use `scripts/set_origin.py`:
- Props and equipment: `anchor="BOTTOM_CENTER"`.
- Weapons: place the 3D cursor at the grip or attachment point from the brief, then `anchor="CURSOR"`.
- Moving parts: set the cursor on the hinge or slide axis, then `anchor="CURSOR"`, then check the
  motion range with a quick rotation or translation test (and undo it).
- Optionally add attachment empties: `SOCKET_<Name>` (for example `SOCKET_Muzzle`, `SOCKET_Optic`),
  parented to the asset root.

### 7. Validate
- `quality-control` with `stage="highpoly"` or `"lowpoly"`.
- `look` with `shading="rendered"` (or `"solid"` with matcap) to catch shading artefacts on flat
  faces, plus close-ups with `distance`.

## Quality validation criteria
- The dimensions match the sheet within the brief tolerance (default ±2%).
- Clean shading on the low-poly: no smoothing artefacts on large flat faces.
- High and low pairs are complete and named consistently; moving parts are separate and their
  pivots are correct.
- No real trademarks or logos unless the user has confirmed the rights to use them.

## Expected deliverables
- `<Asset>_High` and `<Asset>_Low` collections, an optional `<Asset>_COL`, sockets, and a versioned `.blend`.
- The dimension sheet and the part list in the brief, and the blockout and final previews in `renders/`.

## Error handling and recovery
| Problem | Action |
|---|---|
| A boolean produces artefacts or no result | Check that the cutter normals and manifold state are correct, try the other solver (read the enum names), and bevel after the boolean. |
| Bevel spikes or overlaps | Reduce the width, turn on `clamp_overlap`, or fix the duplicate vertices first. |
| Shading artefacts on flat faces | Add a Weighted Normal modifier (`keep_sharp`), add support edges, or triangulate the ngons. |
| Wrong scale after applying the scale | Re-check the units (`blender-control`), and measure with `get_scene_info` `fields=["size"]`. |
| Mirror seam visible | Merge along the axis (`use_mirror_merge`) and keep clipping on; remove the centre faces that are offset from the axis. |
