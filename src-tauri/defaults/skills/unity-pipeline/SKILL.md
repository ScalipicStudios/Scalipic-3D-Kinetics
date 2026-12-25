---
name: unity-pipeline
description: Export Zolt 3D Studio assets from Blender 5.3.1 as FBX for Unity 6000.7.1f1 HDRP and validate them in Unity - pre-export checks, studio FBX settings (scale 1.0, Forward Y, Up Z, front +Y in Blender), static/skinned/animation profiles, LOD and collision naming, HDRP Lit material and texture import setup, the Unity validation checklist, and glTF (.glb) as the secondary format. Use whenever an asset is exported, re-exported, or needs Unity import settings or HDRP materials.
---

# Unity Pipeline

The path from a validated Blender asset to a verified Unity HDRP asset. The
`technical-artist` agent owns this skill.

## When to use
- Exporting or re-exporting any asset to FBX (or glTF as the secondary format).
- Setting up Unity import settings, HDRP materials, LODs or colliders.
- Answering "does it work in Unity?" The answer is only "yes" after a real import.

## Required inputs
- The asset collection organised per `blender-control`, with the `quality-control` low-poly
  and texturing stages passed (no FAIL).
- The export profile: `static` (props, environment, weapons without skinning), `skinned`
  (characters, creatures, skinned equipment) or `animation` (clips).
- The output path: `projects/<category>/<Asset>/exports/<Asset>[_<Part>]_v###.fbx`.

## Dependencies
- **Blender MCP**, for export (see `blender-control`).
- **A Unity 6000.7.1f1 HDRP project**, for validation. *No Unity project is referenced in this
  repository yet.* Its path must be added to `docs/pipeline/` when it exists.
- **Optional: MCP for Unity**, for automated validation. The user-level skill `unity-mcp-skill`
  describes it, but no Unity MCP tools are connected in this workspace. Without it, Unity
  validation is a manual checklist that the user runs; until then the Unity checks are NOT RUN
  ("awaiting Unity import").

## Step-by-step

### 1. Pre-export (in Blender)
1. Run `quality-control` with `stage="lowpoly"` or `"texturing"`. **No FAIL may remain.**
2. Apply the transforms on objects meant to be static (after a versioned save):
   ```python
   import bpy
   # select only the target objects first
   bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
   ```
   Location usually stays at the pivot position. Moving parts keep their rest transforms, as
   agreed with the Technical Artist.
3. Name check:
   - LODs: `<Asset>_LOD0`, `_LOD1`, `_LOD2`, all as children of one parent empty or object
     named `<Asset>`. Unity builds the LOD Group automatically from the `_LOD<n>` suffix.
     Unity puts that LOD Group on the model root; `ZoltUnityImport.cs` v1.2.0 moves it, with the same
     levels and renderers, onto a single `<Asset>_LOD_Root` child and applies the approved per-asset
     transition heights (table `LodHeights` in the importer). It never assembles levels itself.
   - Collision: `<Asset>_COL` (or `_COL_01`, ...). Converted to a MeshCollider by the Unity
     postprocessor. Keep the collision meshes convex and simple where possible.
   - Armature: `<Asset>_Armature`.
4. Materials: one Blender material per Unity material. Names follow `Material_*`.

### 2. Export (studio FBX settings)
Run `scripts/export_fbx.py` with `mcp__blender__execute_blender_code` after setting its `CONFIG`.

| Setting | Value | Why |
|---|---|---|
| Scale | `global_scale=1.0`, `apply_unit_scale=True`, `apply_scale_options='FBX_SCALE_ALL'` | 1 BU = 1 m = 1 Unity unit |
| Axes | `axis_forward='Y'`, `axis_up='Z'` | studio standard (technical-standards §2, since 2026-12-22; was -Z / Y) |
| Apply Transform | `bake_space_transform=False` (all profiles) | with Forward Y / Up Z the static root imports at (0,0,0) (verified on Prop_MilitaryCrate_001 v014); skinned and animation not verified yet with these axes |
| Smoothing | `mesh_smooth_type='FACE'`, `use_tspace=True` | exports custom normals and tangents. Ngons break tangent export. |
| Modifiers | `use_mesh_modifiers=True` | the evaluated mesh is exported |
| Armature | `add_leaf_bones=False`, `use_armature_deform_only=True`, `primary_bone_axis='Y'`, `secondary_bone_axis='X'` | clean Unity skeleton |
| Textures | `path_mode='AUTO'`, `embed_textures=False` | textures are delivered separately |

The script:
- checks each argument against the real operator properties of this Blender build, and lists
  any it couldn't apply;
- **refuses to overwrite** an existing FBX (`allow_overwrite=True` needs explicit user approval);
- restores your selection;
- prints the settings used. Copy them into `<Asset>_TechReport.md`.

**Re-import check (in Blender).** Import the FBX into a temporary scene and compare the object
count, dimensions and triangle counts with the source. Then delete that temporary scene only.
Never touch the source scene.

```python
import bpy
tmp = bpy.data.scenes.new("_FBX_Check")
win = bpy.context.window
prev = win.scene
win.scene = tmp
try:
    bpy.ops.import_scene.fbx(filepath=r"<exported.fbx>")
    for o in tmp.objects:
        print(o.name, o.type, tuple(round(d, 4) for d in o.dimensions))
finally:
    win.scene = prev
    for o in list(tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.scenes.remove(tmp)
```
(Check `bpy.ops.import_scene.fbx` or `bpy.ops.wm.fbx_import` availability in 5.3.1 first,
as described in `blender-control` step 3.)

### 3. Texture delivery
Copy the final maps into the export package, named `Texture_<Asset>_<Map>.png`:

| Map | Unity import | HDRP Lit slot |
|---|---|---|
| `_BaseColor` | sRGB on | Base Map |
| `_Normal` | Texture Type = Normal map | Normal Map (OpenGL / Y+, the same convention as Blender) |
| `_MaskMap` | sRGB **off** | Mask Map: R Metallic, G AO, B Detail Mask, A Smoothness |
| `_Emissive` | sRGB on | Emissive Color |

Build the Mask Map with `.claude/skills/pbr-texturing/scripts/pack_hdrp_maskmap.py`.

### 4. Unity import (in the Unity project)
1. Put the asset in `Assets/Zolt/<Category>/<Asset>/`, with `Models/`, `Textures/` and `Materials/`.
2. Install `unity/ZoltUnityImport.cs` once, at `Assets/Editor/`. **It is a template that has not
   been tested yet. Verify it in the project first.**
3. Model import settings: Scale Factor 1, Convert Units on, Import Cameras and Lights off.
   Normals Import, Tangents Calculate Mikktspace.
4. Rig: Humanoid for human characters (Avatar Configure: all required bones mapped, T-pose or
   A-pose validated); Generic for creatures and props.
5. Materials: select the textures, then use the menu **Zolt → Create HDRP Lit Material From
   Selected Textures**, or create HDRP/Lit by hand. Assign the material on the model importer's
   Materials tab (Remapped Materials).

### 5. Unity validation checklist (CLAUDE.md §6 and §8)
| Check | How |
|---|---|
| Scale | Next to a 1 m cube and a 1.8 m capsule, the dimensions match the brief |
| Orientation | The asset faces +Z in Unity; the root rotation is (0,0,0) for static meshes. **Verified 2026-12-22 (Prop_MilitaryCrate_001): Unity maps Blender +Y to Unity +Z whatever the export axes, so the front must face +Y in Blender. The old assumption (front -Y) put the front at -Z.** |
| Pivot | The gizmo is at the agreed pivot |
| Materials | HDRP/Lit, the correct maps, no pink shaders, normals correct (light from several angles) |
| Textures | sRGB and linear flags per the table; resolution and compression per platform (PC + Xbox: one PC override and one per selected Xbox model) |
| LODs | The LOD Group exists and the transitions are acceptable |
| Collision | A MeshCollider on `_COL`, with no renderer |
| Rig | The Avatar is valid (Humanoid) and the skinning deforms in a test animation |
| Animations | The clips are named, the loop flags are set, and root motion is as specified |
| Console | No import warnings or errors in the Console |

Record the results in `reports/<Asset>_TechReport.md` and hand off to Quality Assurance.
**Without this step, the Unity validation checks are NOT RUN ("awaiting Unity import"), never PASS.**

### 6. glTF export (secondary format)

FBX stays the **primary** format and the only one used for production Unity HDRP assets.
glTF is **secondary**: use it only when the brief or the user asks for it (for example web or
external review, tools that cannot read FBX, or archival interchange).

**Dependencies and status**
- Unity 6000.7.1f1 does **not** import glTF natively. It needs the **glTFast** package
  (`com.unity.cloud.gltfast`), which supports HDRP. It is not installed or verified here (there is
  no Unity project yet). Check that the package version supports Unity 6000.7 before relying on it.
- The Blender glTF exporter (`bpy.ops.export_scene.gltf`) is bundled with Blender 5.3.1. Its
  property names change between versions: check them against this build, as `export_fbx.py` does.
- This procedure has **not been executed yet**. Treat the first glTF export as a pilot.

**Format:** prefer **`.glb`** (one binary file, tracked by Git LFS). `.gltf` with separate
`.bin` and textures is allowed only on request; the `.bin` file is not in `.gitattributes`.

**Settings**

| Setting | Value | Why |
|---|---|---|
| Format | `export_format='GLB'` | single file |
| Scope | `use_selection=True` (or `use_active_collection=True`) | export only the asset |
| Axes | `export_yup=True` | glTF is Y-up, right-handed, in metres. Do **not** apply the FBX axis settings. |
| Modifiers | `export_apply=True` | the evaluated mesh is exported (shape keys may be dropped with modifiers; check) |
| Geometry | `export_normals=True`, `export_tangents=True`, `export_texcoords=True` | custom normals and tangents |
| Materials | `export_materials='EXPORT'` | Principled BSDF → glTF metallic-roughness |
| Skinning / animation | `export_skins=True`, `export_animations=True`, `export_morph=True` (skinned assets only) | |
| Compression | `export_draco_mesh_compression_enable=False` | Draco needs an extra decoder in Unity |
| Extras | `export_cameras=False`, `export_lights=False` | asset only |

```python
import bpy, os
out = r"<projects/<category>/<Asset>/exports/<Asset>_v###.glb>"
if os.path.exists(out):
    raise FileExistsError(f"Refusing to overwrite {out}. Use a new version or get user approval.")
wanted = dict(export_format="GLB", use_selection=True, export_yup=True, export_apply=True,
              export_normals=True, export_tangents=True, export_texcoords=True,
              export_materials="EXPORT", export_draco_mesh_compression_enable=False,
              export_cameras=False, export_lights=False)
available = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}
kwargs = {k: v for k, v in wanted.items() if k in available}
print("skipped (not in this build):", sorted(set(wanted) - available))
print(bpy.ops.export_scene.gltf(filepath=out, **kwargs), kwargs)
```

**Limitations (document them in the TechReport)**
- **Materials:** glTF uses metallic-roughness, with Metallic in B and Roughness in G of one
  texture and Occlusion separate. That is **not** the HDRP Mask Map (R Metallic, G AO, B Detail,
  A Smoothness). glTFast creates its own materials; they are not the studio HDRP/Lit materials.
- Only Principled BSDF inputs connected directly to image textures survive. Procedural nodes,
  layered or mixed shaders are lost. Bake them first (`pbr-texturing`).
- No LOD Group and no `_COL` → MeshCollider conversion: `ZoltUnityImport.cs` only handles the
  FBX ModelImporter.
- Rigs import as Generic. Unity Humanoid avatars are not created automatically.
- Custom properties are exported only as glTF `extras`, and only if enabled.

**Validation**
1. Re-import the `.glb` into a temporary scene (same pattern as the FBX re-import check, with
   `bpy.ops.import_scene.gltf`) and compare object count, dimensions and triangle counts.
2. If available, run the Khronos glTF Validator. It is not installed in this workspace; if it is
   not run, record it as NOT RUN.
3. In Unity with glTFast: scale (1 unit = 1 m), forward +Z, materials and textures present,
   no console errors. Until this is done, the Unity glTF checks are **NOT RUN**
   ("awaiting Unity import").
4. Record the settings, the skipped properties and the results in `reports/<Asset>_TechReport.md`.
   Publishing to the root `exports/gltf/` happens only after final approval.

## Quality validation criteria
- The FBX exists, the export settings are recorded, and the re-import matches the source.
- The Unity checklist passed in the real project (or the Unity checks are explicitly NOT RUN, with the reason).

## Expected deliverables
- `exports/<Asset>_v###.fbx` (plus `_Anim_<Clip>_v###.fbx` if needed) and the texture set.
- `reports/<Asset>_TechReport.md`: the export settings, statistics and Unity checklist results.
- Optional: `exports/<Asset>_v###.glb` when glTF is requested (step 6).
- Publishing to the root `exports/fbx/` or `exports/gltf/` happens only after final approval (CLAUDE.md §3).

## Error handling and recovery
| Problem | Action |
|---|---|
| `FileExistsError` from the script | Export to the next `_v###`. Overwriting needs user approval. |
| A tangent-space error on export | There are ngons. Triangulate or fix them (versioned save first), or set `use_tspace=False` and report it. |
| The asset is rotated ±90° X (or 180° Y) in Unity | The export did not use Forward Y / Up Z with `bake_space_transform=False`, or Unity "Bake Axis Conversion" is off. Re-export with the studio settings and re-validate. |
| The asset is 100× too big or too small | The scene `scale_length` is not 1.0, or `apply_scale_options` is wrong. Fix the units in Blender and export again. |
| Bones get leaf bones or a wrong orientation | Check `add_leaf_bones=False` and the bone axes, then re-export. |
| Materials are pink in Unity | They are not HDRP shaders. Rebuild them as HDRP/Lit. |
| No Unity project available | Deliver the FBX, mark the Unity checks NOT RUN ("awaiting Unity import"), and list it in the known limitations. |
