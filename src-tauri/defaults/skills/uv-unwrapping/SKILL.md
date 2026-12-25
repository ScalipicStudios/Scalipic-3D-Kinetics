---
name: uv-unwrapping
description: Create and validate production UV layouts in Blender 5.3.1 for Unity HDRP - seam strategy, unwrapping, texel density, packing with padding, intentional overlaps/mirroring, trim-sheet UVs and lightmap UV2 - plus a scripted UV report (islands, density, overlap, out-of-range). Use after low-poly/retopology is approved and before baking or texturing, or whenever UVs need fixing or checking.
---

# UV Unwrapping

The `technical-artist` agent owns this skill. The modeling artists may use it for their own
low-poly meshes, and the `texture-artist` agent reads its results.

## When to use
- After the low-poly is approved and before baking.
- When the QA report flags UV problems, or when texel density needs to change.

## Required inputs
- The low-poly mesh(es), with transforms applied (versioned save first).
- The **target texel density** (px/m) and the texture resolution, both from the brief. Don't
  invent a universal density. If there is none, the Technical Artist proposes one per camera
  distance and the user approves it.
- Whether the brief allows mirrored or overlapping UVs, and whether lightmap UVs are needed
  (environment pieces with baked GI).

## Step-by-step

### 1. Seams
Place seams where they are least visible and where the hard edges are:
- hard-surface: on hard (sharp) edges and at material boundaries;
- organic: on the inner sides of limbs, under the jaw, behind the hairline, and along natural folds;
- environment: along trim boundaries.

```python
import bpy, math
ob = bpy.context.view_layer.objects.active          # the low-poly mesh
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_mode(type="EDGE")
bpy.ops.mesh.select_all(action="DESELECT")
bpy.ops.mesh.edges_select_sharp(sharpness=math.radians(60))   # hard-surface start point
bpy.ops.mesh.mark_seam(clear=False)
bpy.ops.object.mode_set(mode="OBJECT")
```
Review the seams visually (`look`, `shading="wireframe"`) and adjust them per area. Automatic
seams are only a starting point.

### 2. Unwrap
```python
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.002)
bpy.ops.object.mode_set(mode="OBJECT")
```
- Read the available `method` enums first (`bpy.ops.uv.unwrap.get_rna_type().properties["method"].enum_items`),
  because the options change between versions.
- For quick props and non-hero pieces, `bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.003)`
  is acceptable, but inspect the result.
- Straighten the islands of long hard-surface parts when it helps packing and texturing
  (the Follow Active Quads approach).

### 3. Texel density
1. Measure with `scripts/uv_report.py` (`texture_px` = the set resolution, `target_density`
   from the brief).
2. Scale the islands to bring their density into range. Uniform density is the default.
   Intentional exceptions (more density on first-person areas, less on hidden areas) must be
   listed in the brief.
3. Measure again.

### 4. Pack
```python
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, margin=0.004)
bpy.ops.object.mode_set(mode="OBJECT")
```
- Padding guideline: 8 px at 1024, 16 px at 2048, 32 px at 4096 (margin ≈ px / resolution).
- Read the `pack_islands` properties before using advanced options (shape method, scale lock),
  because they changed in recent Blender versions.
- For several objects that share one texture set, pack them together. Select all their meshes in Edit mode.

### 5. Overlaps and mirroring
- These are allowed **only when intentional** (CLAUDE.md §4 Stage 6). Typical uses are
  symmetric parts and repeated bolts.
- Offset the mirrored or stacked islands by exactly +1 in U before baking so that only one
  copy receives the bake, then move them back by -1 after baking. Document this in the brief.
- Never mirror UVs over areas with text or asymmetric detail.

### 6. Lightmap UVs (UV1)
- For static environment pieces that use baked GI: either let Unity generate them (model
  importer "Generate Lightmap UVs"), or author a second UV layer named `UVMap_Lightmap`
  without any overlap. Agree with the Technical Artist which one to use, and record it in the brief.

### 7. Validate
- `scripts/uv_report.py`: the island count, coverage, overlap between islands, density spread,
  and UVs outside 0-1.
- Visual check: `mcp__blender__look` with `shading="material"` or `"rendered"` using a checker
  texture. Assign the checker in a **copy** of the material, or in a temporary `_QA` material
  that you remove afterwards; never in the production material. Check for stretching and
  scale consistency.

## Quality validation criteria
| Check | Threshold |
|---|---|
| UV layer present | required (FAIL if missing) |
| Overlap between islands | 0%, unless it is intentional and documented |
| Out-of-range UVs | 0, unless the material tiles (environment tiling or trims) |
| Zero-area UV faces | 0 |
| Density spread | within the brief tolerance (default ±20% around the target) |
| Padding | at least the guideline for the resolution |
| Coverage | as high as practical without breaking the padding rules (informational) |

## Expected deliverables
- UV layers `UVMap` (UV0) and, optionally, `UVMap_Lightmap` (UV1) on each low-poly mesh.
- The UV report output, attached to the QA report.
- A versioned `.blend`.

## Error handling and recovery
| Problem | Action |
|---|---|
| An operator `poll() failed` | You must be in Edit mode with the mesh active and the faces selected. Set this explicitly. |
| Islands overlap after packing | Overlapping input islands were packed together. Unstack them, or check them for intentional mirrors. |
| Heavy stretching on organic meshes | Add relief seams, or try the `CONFORMAL` method if it is available. |
| Density out of range after packing | Packing rescales the whole layout. Lock the scale if supported, or adjust the texture resolution with the Technical Artist. |
| The report's overlap % is small but not zero | The raster check is approximate at `grid=512`. Raise `grid` to 1024 to confirm before you report a FAIL. |
