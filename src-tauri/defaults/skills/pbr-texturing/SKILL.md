---
name: pbr-texturing
description: Create physically based materials and texture sets for Unity HDRP in Blender 5.3.1 - Cycles high-to-low baking (normal, AO, curvature, ID), Principled BSDF authoring with plausible values, wear and damage masks, skin/fabric/leather/metal/plastic materials, texture naming and colour spaces, and HDRP Mask Map packing. Use after UVs pass QA, or whenever materials or textures are created, fixed or exported.
---

# PBR Texturing

The `texture-artist` agent owns this skill.

## When to use
- After the low-poly UVs have passed `quality-control` (stage `uv`).
- To bake, author, fix, preview or export materials and textures.

## Required inputs
- `<Asset>_Low` with validated UVs, and `<Asset>_High` (for baking). Optionally a cage `<Asset>_Cage`.
- The material intent from the brief (materials, palette, wear level).
- The resolution per texture set (see `technical-standards.md` §4) and the number of sets,
  as agreed with the Technical Artist.

## Output naming and colour spaces
`Texture_<Asset>_<Map>.png` in `projects/<category>/<Asset>/textures/`, and the unpacked
sources in `textures/source/`.

| Map | Colour space | Notes |
|---|---|---|
| `BaseColor` | sRGB | No baked lighting |
| `Normal` | Non-Color | Tangent space, **OpenGL (Y+)**, which matches Unity |
| `Metallic`, `Roughness`, `AO` | Non-Color | Sources for the Mask Map |
| `MaskMap` | Non-Color | HDRP: R Metallic, G AO, B Detail Mask, A Smoothness |
| `Emissive` | sRGB | Only if used |
| `Height` | Non-Color | Only if the HDRP material uses displacement or parallax |

## Step-by-step

### 1. Prepare
1. Run `blender-control` step 1, and check that `uv` QA passed.
2. The high-poly and low-poly must overlap in world space, with transforms applied. For
   complex hard-surface assets, use exploded bakes: move parts apart in a copy, and never in
   the source collection.
3. Make sure the engine is Cycles (baking requires it):
   ```python
   import bpy
   s = bpy.context.scene
   try:
       s.render.engine = 'CYCLES'
   except TypeError as e:
       print("engine options:", e)
   print(s.render.engine)
   ```

### 2. Bake (Cycles)
```python
import bpy, os
s = bpy.context.scene
low, high = bpy.data.objects["<Asset>_Low"], bpy.data.objects["<Asset>_High"]
size, out_dir = 2048, r"<abs>/projects/<cat>/<Asset>/textures/source"
img = bpy.data.images.new("Texture_<Asset>_Normal", size, size, alpha=False, is_data=True)

mat = low.active_material
nt = mat.node_tree
node = nt.nodes.new("ShaderNodeTexImage")
node.image = img
nt.nodes.active = node                     # the bake target is the ACTIVE image node

b = s.render.bake
b.use_selected_to_active = True
b.cage_extrusion = 0.01                   # metres; tune per asset
b.margin = 16                             # px of padding (8 at 1024, 16 at 2048, 32 at 4096)
for o in s.objects: o.select_set(False)
high.select_set(True); low.select_set(True)
bpy.context.view_layer.objects.active = low

bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT",
                    normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")   # OpenGL
path = os.path.join(out_dir, img.name + ".png")
if os.path.exists(path): raise FileExistsError(path)
img.filepath_raw = path; img.file_format = "PNG"; img.save()
nt.nodes.remove(node)                     # don't leave bake nodes in the material
print("baked", path)
```
- **AO:** the same pattern with `type="AO"`.
- **Curvature or pointiness:** a temporary material on the high-poly with Geometry →
  Pointiness → Emission, baked with `type="EMIT"`. Remove the temporary material afterwards.
- **Material ID:** flat emission colours per part on the high-poly, baked with `type="EMIT"`.
- Every low-poly material slot needs the active target image node, otherwise the bake fails
  with a "no active image" error.
- Use a cage object (`b.use_cage = True; b.cage_object = cage`) when the extrusion causes overlapping projections.

**Bake QA.** Look at the result with `mcp__blender__look`, `shading="rendered"` and close-ups.
Check for waviness, skewed details, cage clipping, seam lines and missing projection.

### 3. Author materials
- Find the Principled BSDF **by type**:
  `bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")`.
- Connect the images: BaseColor → Base Color; Metallic → Metallic; Roughness → Roughness;
  Normal → Normal Map node (Tangent space) → Normal.
- Set the colour spaces on the images: `img.colorspace_settings.is_data = True` for data maps.
  If you need a named colour space, read the valid names first instead of hardcoding them.
- **Plausible values:**
  - Dielectrics: metallic 0; Base Color roughly sRGB 30–240 (avoid pure black or white).
  - Metals: metallic 1; Base Color taken from measured values (linear): iron ≈ (0.56, 0.57, 0.58),
    aluminium ≈ (0.91, 0.92, 0.92), copper ≈ (0.95, 0.64, 0.54), gold ≈ (1.00, 0.71, 0.29).
  - Roughness carries most of the realism. Vary it with wear, grime and handling (handles and
    edges are smoother, recesses rougher).
  - Skin: Subsurface Weight > 0 in Blender for the preview only. In HDRP it needs a Diffusion
    Profile, set up in Unity.
  - Fabric: high roughness, a fine normal weave, and no metallic.
  - Leather: medium roughness, creases and scuffs in the normal and roughness.
- **Wear:** masks from the AO and curvature bakes combined with noise drive edge wear
  (exposed metal: metallic 1, lower roughness), dirt in cavities (darker, rougher) and scratches.
  The amount of wear follows the brief.

### 4. Lighting validation
Preview with `mcp__blender__look` (`shading="rendered"`) under at least three lighting setups:
- a neutral studio (the HDRI from `search_assets`, source `polyhaven`, `asset_type="hdris"`);
- overcast;
- a harsh directional sun.

Look for baked-in lighting, values that are too saturated or too dark, and metal-versus-dielectric mistakes.

### 5. Export and pack
1. Export the maps at the agreed resolution, without overwriting existing files.
2. Pack the HDRP Mask Map with `scripts/pack_hdrp_maskmap.py`: set `metallic`, `ao`, `roughness`
   (inverted automatically to smoothness), optionally `detail_mask`, and `output`.
3. Record the material sheet in the brief: the sets, the maps, the resolutions, the packing and the colour spaces.

## Quality validation criteria
- No bake artefacts at gameplay distance; padding is enough for the mip levels.
- Colour spaces are correct, as in the table above (validated by `validate_asset.py`).
- Values are physically plausible; the material reads correctly in all three lighting setups.
- Resolutions fit the agreed budget. The Mask Map layout matches HDRP.

## Expected deliverables
- The texture set in `textures/`, sources in `textures/source/`, and Blender materials in the versioned `.blend`.
- Material preview renders in `renders/`, and the material sheet in the brief.

## Error handling and recovery
| Problem | Action |
|---|---|
| `No active image found in material` | Add and activate a target image node in **every** material slot of the low-poly. |
| `Bake: no valid selected objects` or `selected to active` errors | Select the high-poly, make the low-poly active, and use Object mode. |
| Black or empty bakes | The ray distance or cage is too small, or the normals are flipped. Increase the extrusion, check the normals, and bake again. |
| Seams in the normal map | Use hard edges only at UV seams, add more padding, and triangulate before baking if the export triangulates differently. |
| The engine can't be set to Cycles | Read the valid engines from the `TypeError` message, and report it if Cycles is unavailable. |
| An output file exists | Write a new version name. Overwriting needs user approval. |
