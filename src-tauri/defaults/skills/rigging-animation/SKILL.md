---
name: rigging-animation
description: Rig, skin and prepare animation for Unity in Blender 5.3.1 - deform skeletons for Unity Humanoid (characters) and Generic (creatures, props, weapons), bone naming and hierarchy, automatic weights with normalisation and influence limits, deformation tests, mechanical rigs for moving parts, action/clip setup and FBX animation export. Use after the low-poly is approved, or whenever a rig, weights or animation clips are created or fixed.
---

# Rigging and Animation

The `technical-artist` agent owns this skill.

## When to use
- Characters and creatures after their low-poly has passed QA.
- Weapons, vehicles and props with moving parts (bolt, trigger, doors).
- Creating or fixing skin weights, or creating animation clips for Unity.

## Required inputs
- The approved low-poly in an A-pose or T-pose (characters), or in its rest pose (creatures and props).
- The rig type: **Humanoid** (human bipeds that need Unity retargeting) or **Generic** (everything else).
- The list of animations needed, the loop flags, and whether root motion is used (from the brief).

## Unity Humanoid requirements
Unity needs these 15 bones mapped (the names are free, but keep them clear):
Hips, Spine, Head; Left and Right UpperLeg, LowerLeg and Foot; Left and Right UpperArm,
LowerArm and Hand.
Optional bones: Chest, UpperChest, Neck, Shoulders, Toes, Eyes, Jaw and fingers (3 per digit).

Studio rules:
- A single root bone (`Root`) at the origin on the floor, parent of `Hips`. Required for root motion.
- Bone names follow the Left and Right convention with a `.L` / `.R` or `_L` / `_R` suffix, used
  consistently, so that Blender symmetry tools work.
- The FBX skeleton contains **deform bones only** (`use_armature_deform_only=True` in the export).

## Step-by-step

### 0. Safety
Do a versioned save. Rig a mesh that has its transforms applied:
```python
import bpy
for name in ["<Asset>_Low"]:
    ob = bpy.data.objects[name]
    print(name, tuple(ob.scale), tuple(ob.rotation_euler))   # must be (1,1,1), (0,0,0)
```

### 1. Build the skeleton
Choose one:
- **A. Rigify, for a control rig** (if the Rigify addon is enabled; check with
  `"rigify" in bpy.context.preferences.addons`). Generate the meta-rig, fit it to the mesh, and
  generate the rig. Rigify's `DEF-` bones are the deform skeleton. **Verify that the DEF
  hierarchy is continuous** (every DEF bone has a DEF parent up to the root). If it isn't, build
  a separate clean game skeleton that follows the control rig with Copy Transforms
  constraints, and export that one.
- **B. A direct game skeleton, by script** (simple creatures and props):
```python
import bpy
arm_data = bpy.data.armatures.new("<Asset>_Armature")
arm = bpy.data.objects.new("<Asset>_Armature", arm_data)
bpy.data.collections["<Asset>_Rig"].objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones
root = eb.new("Root"); root.head = (0, 0, 0); root.tail = (0, 0.2, 0)
hips = eb.new("Hips"); hips.head = (0, 0, 0.95); hips.tail = (0, 0, 1.05); hips.parent = root
# ... continue the chain using positions measured on the mesh (get_scene_info / vertex bounds)
bpy.ops.object.mode_set(mode="OBJECT")
```
- Take the joint positions from the mesh (the pivots of the joint loops). Don't guess.
- Bone roll: keep it consistent (for limbs, the bend axis is the same on both sides). Use Blender's
  recalculate-roll tools in Edit mode when needed.
- **Mechanical rigs** (weapons and vehicles): one bone per moving part, positioned at the real
  hinge or slide axis. Rigid parts use 100% weight on one bone (or object parenting for Generic rigs).

### 2. Skin
```python
import bpy
mesh, arm = bpy.data.objects["<Asset>_Low"], bpy.data.objects["<Asset>_Armature"]
bpy.ops.object.mode_set(mode="OBJECT")
for o in bpy.context.view_layer.objects: o.select_set(False)
mesh.select_set(True); arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.parent_set(type="ARMATURE_AUTO")

bpy.context.view_layer.objects.active = mesh
bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)   # Unity default: 4
bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
```
- Automatic weights fail on non-manifold or intersecting meshes ("Bone Heat Weighting failed").
  Fix the mesh, or use a temporary voxel-remeshed proxy with Data Transfer for the weights.
- Clothing: transfer the weights from the body (Data Transfer modifier, vertex groups, nearest
  face interpolated), then clean them up.
- Raising the 4-influence limit needs the Unity project's Skin Weights quality setting, so
  agree it with the Technical Artist.

### 3. Deformation test
1. Create a test action `<Asset>@ROM` (range of motion): about 90° bends at the knees and
   elbows, shoulder raises, spine twist, neck turn, and finger curls.
2. Inspect it with `mcp__blender__look`, `mode="frames"`, `frame_count=6`, `shading="solid"`,
   plus close-ups of the shoulders, hips and elbows.
3. Look for collapsing volume, candy-wrapper twists, vertices left behind, and clothing poking
   through the body.
4. Fix the weights, then test again. Keep the ROM action out of the export unless it is requested.

### 4. Animation clips
- One Blender Action per clip, named `<Asset>@<Clip>` (for example `Character_Operator_001@Idle`).
- Keep the actions with a fake user (`action.use_fake_user = True`) so they are saved.
- Frame rate from the brief (default 30 fps if none is given; record it). The clip ranges must
  be exact (no extra frames on loops).
- Root motion: animate `Root` only when the brief requires root motion. Otherwise keep `Root` static.

### 5. Export
Use `unity-pipeline` with `profile="skinned"` for the mesh and rig, and `profile="animation"`
for clips (or include the clips in the skinned export if the brief prefers one file).

### 6. Validate
- `mcp__blender__get_scene_info` with `fields=["weights"]`: vertices with no deform bone, and
  deform bones with no group.
- `quality-control` with `stage="rig"`.
- In Unity: Avatar configuration (Humanoid) with all required bones mapped and no muscle
  warnings; a test animation plays without deformation errors. Otherwise mark it NOT RUN ("awaiting Unity import").

## Quality validation criteria
- No unweighted vertices; ≤ 4 influences unless agreed otherwise; weights normalised.
- One root; a continuous deform hierarchy; no leaf bones in the export.
- The ROM test shows acceptable deformation (with visual evidence attached to the report).
- The clip names, ranges and loop flags match the brief.

## Expected deliverables
- `<Asset>_Armature` in `<Asset>_Rig`, the skinned mesh, the actions, and a versioned `.blend`.
- ROM preview frames in `renders/`, and rig notes in `<Asset>_TechReport.md` (bone count,
  Humanoid mapping, influences, clips).

## Error handling and recovery
| Problem | Action |
|---|---|
| `Bone Heat Weighting: failed to find solution` | The mesh is non-manifold, has duplicates or is scaled. Clean it, apply the scale, or use a proxy and Data Transfer. |
| The mesh explodes or offsets on export or in Unity | The armature or mesh transforms are not applied, or the axis settings differ. Check the scale, the rest pose and the export profile. |
| Unity Avatar errors | Missing required bones or a wrong hierarchy. Rename or remap the bones, or fix the parent chain, then re-export. |
| Extra `_end` bones in Unity | `add_leaf_bones` was on. Re-export with the studio settings. |
| Twisted forearms | Add twist bones (optional, budget permitting), or fix the roll consistency. |
