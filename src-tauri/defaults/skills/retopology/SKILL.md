---
name: retopology
description: Build production (low-poly) topology from high-poly or sculpted meshes in Blender 5.3.1 - choosing manual vs. automatic methods (Quadriflow, voxel remesh, decimate, shrinkwrap projection), deformation-friendly edge loops, triangle budgets from the brief, hard-surface low-poly from modifier stacks, and LOD generation. Use when a high-poly is approved and a game mesh or LODs are needed, or when topology fails QA.
---

# Retopology

The `technical-artist` agent owns this skill. The character, creature and hard-surface artists
may use it for their own assets when the brief assigns it to them.

## When to use
- After the high-poly is approved (or directly after the blockout for simple props).
- To create LODs, or to fix topology that failed `quality-control`.

## Required inputs
- The approved `<Asset>_High`.
- The **approved triangle budget** for LOD0 and the number of LODs, from the brief.
  Don't use universal polygon limits (technical-standards §5). If no budget exists, stop and
  ask the Technical Artist to propose one; the user approves it.
- Whether the mesh deforms (rigged) or is static.

## Honest capability note
Claude drives Blender through Python. That works well for procedural and modifier-based
low-poly meshes, automatic remeshing and decimation, but **interactive manual retopology
(drawing quads over a sculpt) cannot be done faithfully by script**. For hero deforming meshes
(faces, hands, main characters):
1. Use the automatic methods below, then inspect and correct them (CLAUDE.md §4 Stage 5), or
2. Recommend that the user, or a human artist, retopologises the critical areas by hand, with
   Claude preparing guides, budgets and validation.

State clearly which approach was used in the handoff.

## Step-by-step

### 0. Safety
Do a versioned save (`blender-control`). Work on a **duplicate** of the high-poly. Never on the source.
```python
import bpy
src = bpy.data.objects["<Asset>_High"]
low = src.copy(); low.data = src.data.copy()
low.name = "<Asset>_Low"
bpy.data.collections["<Asset>_Low"].objects.link(low)
```

### 1. Choose the method
| Asset type | Method |
|---|---|
| Hard surface (modifier-based) | Rebuild from the blockout cage: remove or reduce the Subdivision, set Bevel segments to 1–2 or use Weighted Normal, dissolve the support loops. Usually the cleanest result. |
| Hard surface (booleans or sculpt) | Decimate (Planar, then Collapse), then clean up, or rebuild it manually from primitives snapped to the high-poly. |
| Organic, static (rocks, debris) | Voxel Remesh, then Decimate Collapse to the budget. |
| Organic, deforming (characters, creatures) | Quadriflow at the budget, then project with Shrinkwrap, then **inspect the joint loops**, then correct them or ask for manual work. |

### 2. Automatic options (scripts)
```python
import bpy
ob = bpy.data.objects["<Asset>_Low"]
bpy.context.view_layer.objects.active = ob
for o in bpy.context.selected_objects: o.select_set(False)
ob.select_set(True)

# A) Quadriflow - target faces about budget_tris / 2 (all quads)
bpy.ops.object.quadriflow_remesh(target_faces=8000, use_preserve_sharp=True,
                                 use_preserve_boundary=True, use_mesh_symmetry=True)

# B) Voxel remesh, then decimate
ob.data.remesh_voxel_size = 0.005          # metres; set from the detail size
bpy.ops.object.voxel_remesh()
dec = ob.modifiers.new("Decimate", "DECIMATE")
dec.decimate_type = "COLLAPSE"
dec.ratio = 0.1                            # iterate until within the budget

# C) Project onto the high-poly to recover the form
sw = ob.modifiers.new("Shrinkwrap", "SHRINKWRAP")
sw.target = bpy.data.objects["<Asset>_High"]
sw.wrap_method = "NEAREST_SURFACEPOINT"
```
- Read the operator properties before use. Quadriflow arguments can differ between versions:
  `bpy.ops.object.quadriflow_remesh.get_rna_type().properties`.
- Quadriflow can fail on non-manifold input. Clean the input first, or use a voxel remesh as a
  pre-pass.
- Apply the modifiers only after inspection, and with a versioned save first.

### 3. Deformation requirements (rigged meshes)
- Joints: at least 3 edge loops around the elbows, knees and fingers, aligned with the bend axis.
- Shoulders, hips and the groin: loops that follow the muscle flow, with no poles on the bend.
- Face: concentric loops around the eyes and mouth, and the nasolabial loop.
- Avoid ngons. Triangles are acceptable in flat, non-deforming areas.

### 4. Smoothing and normals (hard surface)
- Mark the hard edges at the UV seams. Use the Weighted Normal modifier (`keep_sharp=True`) for
  large flat faces.
- In Blender 4.1 and later, the auto-smooth property was replaced by "Smooth by Angle".
  Use `bpy.ops.object.shade_smooth_by_angle(angle=...)` if it is available; check with
  `hasattr(bpy.ops.object, "shade_smooth_by_angle")`.

### 5. LODs
```python
import bpy
base = bpy.data.objects["<Asset>_LOD0"]
for i, ratio in enumerate([0.5, 0.25], start=1):     # ratios from the brief
    lod = base.copy(); lod.data = base.data.copy(); lod.name = f"<Asset>_LOD{i}"
    base.users_collection[0].objects.link(lod)
    m = lod.modifiers.new("Decimate", "DECIMATE"); m.ratio = ratio
```
- Keep the silhouette, the UV seams and the material slots. Lower LODs may drop interior detail.
- Inspect each LOD at its intended switch distance (`look` with `distance`).

### 6. Validate
- `mcp__blender__get_scene_info` with `fields=["topology","details"]`: quads, tris, ngons,
  non-manifold edges and poles.
- `quality-control` with `stage="lowpoly"` and the budgets from the brief.
- `look` with `shading="wireframe"` (density distribution) and `"solid"` (silhouette compared
  with the high-poly from the same views).

## Quality validation criteria
- The triangle count is within the approved budget (each LOD too).
- No non-manifold geometry, loose geometry, zero-area faces or ngons on deforming meshes.
- The silhouette matches the high-poly from all six views at the gameplay distance.
- Deforming meshes have the required joint loops (visual check, and a test pose with `rigging-animation`).

## Expected deliverables
- `<Asset>_Low` / `<Asset>_LOD0..n` in their collections, and a versioned `.blend`.
- Triangle statistics per LOD in `<Asset>_TechReport.md`.

## Error handling and recovery
| Problem | Action |
|---|---|
| Quadriflow fails or freezes | Clean the input (merge doubles, fill holes) or do a voxel remesh first. Reduce `target_faces` and try again. |
| Shrinkwrap creates spikes or folds | Use the `PROJECT` wrap method with a positive or negative direction, or smooth first. |
| Lost hard edges after decimation | Use Planar decimation first. Mark sharp edges and seams before collapsing. |
| Over budget after all the passes | Report the options to the Technical Artist and the Art Director (remove hidden faces, bake detail to the normal map, fewer bevels). Don't silently degrade the silhouette. |
