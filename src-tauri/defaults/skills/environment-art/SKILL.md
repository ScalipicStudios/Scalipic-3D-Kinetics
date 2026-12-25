---
name: environment-art
description: Build realistic real-time environments in Blender 5.3.1 - space planning, modular grid definition, kit pieces snapped to grid with corner pivots, layout blockout at player scale, trim sheets and tiling materials, terrain and blend meshes, damaged/destroyed variants and environmental storytelling - prepared for Unity HDRP with LODs and simple collision. Use for any Environment_* asset, modular kit or set-dressed space.
---

# Environment Art

The `environment-artist` agent owns this skill.

## When to use
- Buildings, interiors, exteriors, modular kits, terrain pieces, environment props in
  context, destruction variants, and storytelling set dressing.
- Hero mechanical props inside environments use `hard-surface-modeling`.

## Required inputs
- The approved brief: the location, era, story beats, the gameplay space (the player's path,
  sightlines and cover), and the destruction level.
- References: architecture photographs and floor plans if available.
- The **grid and standard heights** agreed with the Technical Artist, and the approved budgets
  (per kit piece and for the scene).

## Step-by-step

### 1. Space plan
- Sketch the floor plan as simple planes in `<Env>_Layout`: rooms, corridors and openings at
  real scale. Record the important dimensions in the brief.
- Mark the player path and the key sightlines with empties (`PATH_*`, `VIEW_*`).

### 2. Grid definition
- Choose the grid module (for example 0.5, 1, 2 or 4 m) and the standard heights (floor to
  floor, door, window sill and head). Default references: doors about 2.0–2.1 m tall and
  0.9–1.0 m wide; residential ceilings 2.4–3.0 m; hospital or industrial spaces taller. The
  exact values come from the brief.
- Snap setup (read the enum names before setting them):
```python
import bpy
ts = bpy.context.scene.tool_settings
ts.use_snap = True
print([i.identifier for i in ts.bl_rna.properties["snap_elements"].enum_items])
```
- Set the viewport grid in `bpy.context.space_data.overlay` only when a 3D View context is
  available. It is cosmetic.

### 3. Kit blockout
- Kit pieces in `<Env>_Kit`, named `Environment_<Name>_<Piece>_<NN>` (for example
  `Environment_AbandonedHospital_Wall_2m_01`).
- The dimensions are **exact multiples of the grid**. The wall thickness is consistent
  (agree it with the Technical Artist).
- Pivots: `.claude/skills/hard-surface-modeling/scripts/set_origin.py` with `anchor="MIN_CORNER"`
  for walls, floors and trims, and `"BOTTOM_CENTER"` for free-standing props.
- Typical core kit: wall (straight, corner, T, end), wall with door, wall with window, floor,
  ceiling, stairs, door frame, window frame, trims and skirting, columns.

### 4. Layout blockout (checkpoint)
- Assemble the layout in `<Env>_Layout` with **linked duplicates**
  (`ob.copy()` without copying the data) so that kit edits propagate:
```python
import bpy
src = bpy.data.objects["Environment_<Name>_Wall_2m_01"]
for i in range(5):
    inst = src.copy()                       # shares mesh data (linked duplicate)
    inst.location = (i * 2.0, 0, 0)         # grid multiples only
    bpy.data.collections["<Env>_Layout"].objects.link(inst)
```
- Add a 1.8 m human scale reference (a capsule) in `_Review`.
- **Checkpoint:** `look` from player eye height (about 1.7 m) along the path. Use `views` with
  direction vectors and `distance` to stand inside rooms, plus a top view of the layout. Stop
  for Art Director and user approval.

### 5. Kit refinement
- The construction detail follows `hard-surface-modeling` (bevels, weighted normals), but the
  materials favour **reuse**:
  - tiling materials for large surfaces (UVs in world-scale metres, which may go outside 0-1);
  - trim sheets for the edges, frames and skirting (UV strips mapped to trim rows);
  - decals for stains, cracks and signage (HDRP Decal Projectors in Unity; deliver the decal textures).
- Agree the texel density with the Technical Artist, and keep it consistent across the kit.

### 6. Damage and destruction variants
- **Never modify the intact piece.** Duplicate it (with new mesh data), and name it `..._Damaged_01`.
- Destruction: booleans with irregular cutters, exposed internal structure (rebar, studs,
  insulation), and debris as separate props.
- Keep the same pivot and grid footprint as the intact piece so they can be swapped in Unity.

### 7. Terrain
- Small or medium terrain and blend meshes can be made in Blender (subdivided plane +
  Displace with a texture, or a sculpted base), then decimated to the budget.
- Large open terrain: recommend Unity Terrain tools. Agree this with the Technical Artist before
  building it in Blender.

### 8. Storytelling and dressing
- Place props to tell the brief's story beats (where something happened, who was here, what
  went wrong). Each beat should read from the player's path.
- Use scattering with Geometry Nodes for debris previews only. The final placement in Unity is
  either delivered as a layout reference or rebuilt with prefabs.

### 9. Optimisation hand-off
- LODs for large pieces (`retopology` step 5), and simple collision per piece (`<Piece>_COL`:
  boxes or convex hulls).
- Lightmap UVs if baked GI is planned (`uv-unwrapping` step 6).

## Quality validation criteria
- Every kit piece snaps to the grid: no gaps, no overlaps, no Z-fighting when assembled (check
  the joins up close with `look` and `distance`).
- The scale reads correctly next to the 1.8 m reference.
- The intact and damaged variants share the same footprint and pivot.
- Material reuse: unique texture sets only where the brief justifies them.
- `quality-control` passes per piece (`category="environment"`).

## Expected deliverables
- `<Env>_Kit` (the pieces and their variants), `<Env>_Layout` (the assembled preview), and a versioned `.blend`.
- The kit catalogue in the brief (the piece names, dimensions and snap points), and the layout
  previews in `renders/`.

## Error handling and recovery
| Problem | Action |
|---|---|
| Gaps between pieces | The pivot is not on a grid corner, or the dimensions are not grid multiples. Fix them with `set_origin.py` and exact dimensions. |
| Z-fighting at the joins | Overlapping coplanar faces. Remove the hidden faces, or inset the trims slightly (≥ 1 mm). |
| Editing one wall changed many | Linked duplicates share data, which is intended for the kit. Use `make single user` only on purpose. |
| The layout is too heavy for Blender previews | Hide the collections, use simplified display, and preview the sections separately. |
