---
name: human-modeling
description: Model realistic human characters in Blender 5.3.1 - anatomical proportion guides, skin-modifier/primitive blockout in A-pose or T-pose, primary and secondary anatomical forms, head and face structure, clothing layers and worn gear, hair strategy for real time, and preparation for retopology and rigging. Use for any Character_* asset or human base mesh.
---

# Human Modeling

The `character-artist` agent owns this skill.

## When to use
- Any realistic human character, human base mesh or body part (heads, hands).
- Not for creatures (`creature-modeling`) or standalone gear (`hard-surface-modeling`).

## Required inputs
- The approved brief: sex, age, build, height in metres, the pose (A-pose or T-pose), the
  outfit and gear list, and the camera distance.
- References: ideally a front and a side orthographic view, and photographs of real people
  with consent or licensed stock. Real likenesses need the user's confirmation that they hold
  the rights.
- The approved budget (from the Technical Artist).

## Honest capability note
Through Python, Claude can build accurate **proportion guides, blockouts, base meshes and
procedural detail**, and it can deform meshes precisely. **Free-hand sculpting with brushes
cannot be reproduced faithfully by script.** For high-frequency organic detail (pores, wrinkles,
fine muscle definition):
- use displacement or texture-driven detail (the Displace modifier with a texture, baked to a normal map), or
- import a licensed or user-provided base sculpt (`references/` or `import_asset`; `generate_3d`
  only on the user's explicit request, because it can cost credits), or
- recommend a human sculpting pass, with Claude preparing the base mesh and checking proportions.

State in the handoff which detail was generated procedurally and which needs manual work.

## Step-by-step

### 1. Proportion guide
Build landmark empties in `<Asset>_WIP` from the brief's height H (in metres). Default
proportions for an adult (adjust them per the references and record the values used):

| Landmark | Height (× H) |
|---|---|
| Top of head | 1.000 |
| Chin | 0.870 |
| Shoulder line | 0.818 |
| Nipple line | 0.720 |
| Navel | 0.600 |
| Crotch (pubic) | 0.480 |
| Knee (centre) | 0.285 |
| Ankle | 0.039 |

```python
import bpy
H = 1.80
marks = {"Head_Top":1.0,"Chin":0.87,"Shoulder":0.818,"Nipple":0.72,"Navel":0.60,
         "Crotch":0.48,"Knee":0.285,"Ankle":0.039}
coll = bpy.data.collections["<Asset>_WIP"]
for n, f in marks.items():
    e = bpy.data.objects.new(f"GUIDE_{n}", None)
    e.empty_display_type = "PLAIN_AXES"; e.empty_display_size = 0.15
    e.location = (0, 0, H * f)
    coll.objects.link(e)
print("guides at", {n: round(H * f, 3) for n, f in marks.items()})
```
- The shoulder width (biacromial) is about 0.23–0.26 × H for males and 0.21–0.23 × H for females.
  The arm span is about H. Record the values you used.
- Feet on Z = 0, the body centred on X = 0, facing **+Y** (so that it faces +Z in Unity; technical-standards §2, since 2026-12-22).

### 2. Blockout (skin modifier base)
```python
import bpy
me = bpy.data.meshes.new("<Asset>_Blockout")
# vertices along the skeleton landmarks (half body, mirrored on X)
verts = [(0,0,0.95),(0,0,1.25),(0,0,1.45),(0,0,1.62),      # pelvis, chest, neck, head
         (0.10,0,0.92),(0.11,0,0.52),(0.11,0.03,0.07),      # hip, knee, ankle
         (0.19,0,1.45),(0.45,0,1.30),(0.66,0,1.15)]         # shoulder, elbow, wrist (A-pose)
edges = [(0,1),(1,2),(2,3),(0,4),(4,5),(5,6),(2,7),(7,8),(8,9)]
me.from_pydata(verts, edges, [])
ob = bpy.data.objects.new("<Asset>_Blockout", me)
bpy.data.collections["<Asset>_WIP"].objects.link(ob)
ob.modifiers.new("Mirror", "MIRROR").use_clip = True
skin = ob.modifiers.new("Skin", "SKIN")
ob.modifiers.new("Subsurf", "SUBSURF").levels = 2
# per-vertex radius: me.skin_vertices[0].data[i].radius = (rx, ry)
```
- Place the vertices from the landmark guides, not from these example numbers.
- Set the radii from reference widths (waist, chest, thigh and calf circumferences ÷ 2π).
- **Checkpoint:** `look` with `mode="angles"`, `views=["front","left","back","three_quarter"]`,
  `shading="solid"`, with the guides visible. Compare against the references, and stop for
  Art Director and user approval.

### 3. Base mesh
- Convert the approved blockout (apply the Skin and Mirror modifiers on a **copy**), then
  Voxel Remesh for an even surface, or start from an approved base mesh.
- Add a Multires modifier for detail levels when you continue in sculpt mode (manual), or
  keep it procedural.

### 4. Primary and secondary forms
- Primary: the rib cage, pelvis and skull masses, and the limb volumes, checked against the
  references from all views.
- Secondary: the major muscle groups (deltoid, pectoral, latissimus, the gluteal masses,
  quadriceps, gastrocnemius), clavicle and scapula landmarks, and the knee and elbow
  structure. Modify with proportional editing or lattice deformation by script, measuring
  against the guides.
- Keep the symmetry until the asymmetry pass.

### 5. Head and face
- Skull proportions: the eyes at about the middle of the head height, the nose base about one
  third down from the brow to the chin, and the mouth corners aligned with the pupils (adjust per reference).
- The topology must support expressions: loops around the eyes and mouth, and the nasolabial fold.

### 6. Clothing and worn gear
- Model the garments as separate objects (`<Asset>_<Garment>_High`) offset from the body.
  Use Shrinkwrap with an offset plus Solidify for thickness (about 1–5 mm for fabric, more for padded gear).
- Folds: a cloth simulation in a `_WIP` copy, or modelled folds. Apply the result to a new object.
- Hard gear (pouches, plates, holsters): use `hard-surface-modeling`, and attach it to the
  character with sockets or parenting.
- Mark the body areas hidden under clothing for deletion at the low-poly stage (vertex group `HIDDEN_BY_CLOTH`).

### 7. Hair and facial hair
- For real time: hair cards (textured strips) or a sculpted hair volume plus cards. The
  particle or curve hair systems are for previews only and must be converted.
- Agree the card count and the alpha strategy with the Technical Artist (HDRP alpha clipping
  or hair shader).

### 8. Hand-off
- A versioned save, then `quality-control` with `stage="highpoly"`, then a handoff to
  `retopology` and `rigging-animation`.

## Quality validation criteria
- The landmarks match the guides within ±2% of H (measure with `get_scene_info` `fields=["size"]`
  or vertex bounds).
- The silhouette matches the references from the front, side and back.
- The pose is a clean A-pose or T-pose (wrists, palms and fingers as specified) for rigging.
- No clothing intersections visible from the six standard views.

## Expected deliverables
- `<Asset>_High` (body, head, garments, gear), the proportion guides in `_WIP`, and a versioned `.blend`.
- The proportion sheet in the brief, and the blockout and high-poly previews in `renders/`.

## Error handling and recovery
| Problem | Action |
|---|---|
| Skin modifier twists or artefacts | Mark a root vertex (`skin_vertices` `use_root`), avoid sharp angle changes, and add intermediate vertices. |
| Proportions drift after editing | Re-measure against the guides, revert to the last versioned file if needed, and report it. |
| Clothing pokes through the body | Increase the Shrinkwrap offset, add a Corrective Smooth pass, or remove the hidden body faces at the low-poly stage. |
| Remesh loses fingers or ears | Reduce the voxel size for those areas, or model them separately and join them after remeshing. |
