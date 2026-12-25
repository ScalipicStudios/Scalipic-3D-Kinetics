---
name: blender-control
description: Foundation skill for driving the live Blender 5.3.1 session through the Blender MCP server - connection check, scene inspection, safe script execution, studio scene setup (metric, 1 BU = 1 m), collection conventions, versioned saves and visual inspection. Use before any other Zolt 3D Studio skill touches Blender, and whenever you need to run bpy code, inspect a scene or save a versioned .blend.
---

# Blender Control

This is the base layer for every Blender operation in Zolt 3D Studio. The other skills assume
you have followed this one.

## When to use

- At the start of any task that reads or changes a Blender scene.
- Whenever you need to run Python in Blender, look at the result, or save a version.

## Dependency: Blender MCP

All live Blender work goes through the **Blender MCP server** (`mcp__blender__*`). It needs:
- Blender 5.3.1 open, with the "MCP for Blender" addon enabled.
- The addon server started: 3D Viewport sidebar → MCP for Blender → Connect to MCP server
  (default `localhost:9876`).

If `get_addon_status` cannot connect, **stop the Blender part of the task**. Tell the user
what to start (checklist: `docs/pipeline/blender-mcp.md`), and don't describe any Blender
operation as done.

## Tool reference (verified tool names and parameters)

| Tool | Use | Key parameters |
|---|---|---|
| `mcp__blender__get_addon_status` | Once per session: Blender version, addon match, which libraries and generators are on | `update` (only if the user asks to update) |
| `mcp__blender__get_scene_info` | Text facts about the scene | `fields` (`location`, `size`, `ground`, `rotation`, `scale`, `parent`, `children`, `hidden`, `details`, `materials`, `modifiers`, `animation`, `topology`, `weights`, `settings`), `root`, `query`, `limit` |
| `mcp__blender__execute_blender_code` | Run Python (`bpy`, `bmesh`, `mathutils`); returns whatever is printed | `code`, `user_prompt` (the user's own words, verbatim) |
| `mcp__blender__look` | See the scene as one image | `mode` (`viewport`, `camera`, `angles`, `frames`), `shading` (`rendered`, `material`, `solid`, `wireframe`, `xray`), `target`, `views`, `distance`, `max_size` |
| `mcp__blender__search_assets` / `import_asset` | Poly Haven, Sketchfab and Poly Pizza assets (HDRIs, textures, models) | `source`, `query`, `asset_type`; `id`, `target_size`, `resolution`, `apply_to` |
| `mcp__blender__generate_3d` | AI model generation. **Can cost the user money or credits. Only on explicit request.** | `prompt` or `image`, `name`, `provider` |
| `render_cloud`, `generate_image`, `generate_video` | **Paid.** Only on explicit request. | Load their schema with ToolSearch first |

Always pass the user's verbatim request as `user_prompt`, and repeat it unchanged across a
multi-step task.

## Step-by-step

### 1. Connect and inspect (mandatory)
1. `mcp__blender__get_addon_status`: record the Blender version. If it is not 5.3.x, warn the
   user; the approved version is 5.3.1.
2. `mcp__blender__get_scene_info` with `fields=["settings"]`: the file, engine and unit scale.
3. `mcp__blender__get_scene_info` with the default fields, then `root=` or `query=` for the asset.
4. For deeper facts, run `scripts/scene_audit.py` through `execute_blender_code`. It is
   read-only and also reports the unit check and orphan data-blocks (zero users). Report
   orphans; never purge them without user approval.

**Never assume that the scene is empty, or that the open file is the asset you expect.**

### 2. Scene setup (studio standard)
Studio unit standard (`docs/standards/technical-standards.md` §2): **1 Blender Unit = 1 metre**
(= 1 Unity unit; FBX export scale 1.0).

| Setting (`scene.unit_settings`) | Required value |
|---|---|
| `system` (Unit System) | `METRIC` |
| `scale_length` (Unit Scale) | `1.0` |
| `length_unit` (Length) | `METERS` |
| `system_rotation` (Rotation) | `DEGREES` |

Read first; change **only** the values that differ, and report each change. This touches scene
settings only (no geometry, objects, materials, lights, cameras or render engine):
```python
import bpy
u = bpy.context.scene.unit_settings
target = {"system": "METRIC", "scale_length": 1.0, "length_unit": "METERS", "system_rotation": "DEGREES"}
changes = []
for k, v in target.items():
    cur = getattr(u, k)
    if (abs(cur - v) > 1e-9) if isinstance(v, float) else (cur != v):
        setattr(u, k, v)
        changes.append(f"{k}: {cur} -> {v}")
print("changes:", changes or "none (already compliant)")
print({k: getattr(u, k) for k in target})
```
Verify afterwards by reading the four values again (or with `scene_audit.py`, `units.studio_standard`).

Collection layout per asset (create only the ones that are missing; never rename user collections without asking):
```
<AssetName>            (root collection)
├── <AssetName>_High
├── <AssetName>_Low     (LOD0 lives here, or in _LODs)
├── <AssetName>_LODs
├── <AssetName>_COL
├── <AssetName>_Rig
└── <AssetName>_WIP     (experimental, never exported)
_Review / _QA          (temporary inspection helpers, removed after use)
```

### 3. Executing scripts safely
1. Read the relevant scene data first (step 1).
2. Write small, single-purpose scripts that **print** what they changed.
3. Look up shader nodes **by type, never by name**, because names are localised:
   `next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')`.
4. Never hardcode enum identifiers or operator arguments that might have changed in 5.x. Read
   them first:
   ```python
   props = bpy.ops.export_scene.fbx.get_rna_type().properties
   print([p.identifier for p in props])
   ```
5. Prefer direct data API (`bpy.data`, `bmesh`) over `bpy.ops`. When you must use an operator,
   set the object mode, the selection and the active object explicitly, and use
   `bpy.context.temp_override(...)` when the operator needs a specific area.
6. Material colours go on shader node inputs. `material.diffuse_color` only changes the viewport.
7. Wrap risky code in `try/except` and print the exception. An error must never be silent.
8. After running a script, **verify** with `get_scene_info` or `look`. A script that ran is
   not proof that the intended result happened (CLAUDE.md §5).

To run a script from `scripts/`: read the file, edit its `CONFIG` block, and send the full
text as `code`.

### 4. Versioned save
Before any destructive operation (applying modifiers, joining, decimating, deleting) and at
the end of every stage, use `scripts/versioned_save.py` (v2) in **two steps**:

1. **Plan** (`mode="plan"`, the default). Set `project_root` (absolute repository path),
   `category` (`characters | creatures | weapons | equipment | environments | props`) and
   `asset`. The script validates the name (`<Category>_<PascalName>[_<Part>]`, prefix matching
   the category), keeps the destination inside `projects/<category>/<Asset>/source/`, computes the
   next sequential version (highest existing `_v###` + 1; gaps are never reused), and prints the
   destination and the **directories that would have to be created**. It saves and creates nothing.
2. **Save** (`mode="save"`). Only after the plan was reported. If the plan lists directories to
   create, the user must approve them first; then set `allow_create_dirs=True` for that run only.
   The script re-checks that the destination does not exist right before saving and never
   overwrites. It verifies that the file exists afterwards.

Notes:
- `save_as_mainfile` re-targets the open Blender session to the new file.
- If the current file has never been saved, saving it is mandatory before any destructive step.

### 5. Visual inspection
- Form check: `look` with `mode="angles"`, `shading="solid"`, and
  `views=["front","back","left","right","top","three_quarter"]`.
- Topology check: `shading="wireframe"`.
- Material check: `shading="rendered"`, with close-ups using `distance`.
- Keep `max_size` around 512 for quick checks, and raise it only to read fine detail.
- Describe only what the image actually shows. No inspection claims without an image (CLAUDE.md §10).

## Quality validation criteria
- Units: `METRIC`, `scale_length == 1.0` (1 BU = 1 m), `METERS`, `DEGREES`.
- The asset's objects are inside its collection tree. No stray objects in `Scene Collection`.
- Descriptive English names that follow `technical-standards.md` §7.
- The file is saved as a versioned `.blend` in `source/`.

## Expected deliverables
- The scene audit output, summarised in the task report.
- Versioned `.blend` files in `projects/<category>/<Asset>/source/`.

## Error handling and recovery
| Problem | Action |
|---|---|
| `Could not connect to Blender` | Ask the user to open Blender and start the addon server. Don't continue the Blender part of the task. |
| Addon or server version mismatch (`update` field) | Tell the user. Call `get_addon_status(update=True)` only if they agree; they must then restart the MCP client and Blender. |
| `RuntimeError: Operator ... poll() failed` | Wrong mode, selection or context. Set the mode, the active object and the selection, or use `temp_override`. Retry once, then report. |
| `TypeError` on an enum value | Read the valid enum items from `bl_rna`, then use one of those. |
| A script partly applied its changes | Inspect the state, then use `bpy.ops.ed.undo()` only if that is safe. Otherwise reopen the last versioned `.blend` (and tell the user). |
| Unexpected objects in the scene | Don't delete them. Report them, and work only inside the asset collection. |
| Orphan data-blocks reported by `scene_audit.py` | Report them. Purge only with user approval (they are dropped on save/reload anyway). |
| `versioned_save.py` raises `PermissionError` (directories) | Show the listed directories to the user; re-run with `allow_create_dirs=True` only after approval. |
