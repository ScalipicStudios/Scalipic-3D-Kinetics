---
name: creature-modeling
description: Model realistic creatures in Blender 5.3.1 - real animals, zombies/infected humans and mutated organisms - from an anatomy plan (base species, locomotion, skeleton) through armature-proxy blockout, primary anatomical forms, biological surface pass, decay/wound/mutation pass and deformation-ready hand-off. Use for any Creature_* asset.
---

# Creature Modeling

The `creature-artist` agent owns this skill.

## When to use
- Animals, zombies or infected humans, mutations and other organic non-human forms.
- Not for normal humans (`human-modeling`).

## Required inputs
- The approved brief: the base species or human base, the size in metres (shoulder height,
  length), the locomotion, behaviour and gameplay role, the damage or mutation level, and how
  many copies will be on screen.
- Anatomical references for the base species, and any concept art.
- The approved budget (crowds of infected need far lower budgets than a boss creature).

## Honest capability note
The same limitation as `human-modeling`: scripted blockout, base mesh and procedural surface
detail work well; free-hand sculpting does not. High-frequency biological detail (scales,
wrinkles, wounds) uses displacement or texture-driven detail, licensed or user-provided
sculpts, or a recommended manual sculpting pass. Say which one was used.

## Step-by-step

### 1. Anatomy plan (write it into the brief)
- **Base:** the real species or species mix, and their skeletal references.
- **Locomotion:** plantigrade, digitigrade or unguligrade; biped, quadruped, hexapod or other.
  This defines the leg joint order and the rig.
- **Joint list:** every articulated joint, with its rotation axes. Highlight non-standard joints
  (extra limbs, split jaws) for a Technical Artist feasibility check **before** the blockout is approved.
- **Size:** the reference measurements in metres, labelled observed or assumed.
- **Zombie or infected from a human base:** keep the human proportions traceable, and list each
  deviation (elongated limbs, posture, missing tissue).

### 2. Armature-proxy blockout
Build a simple proxy skeleton first (the edges follow the bones), then the volumes with the
Skin modifier, as in `human-modeling` step 2, using the creature joint list.
```python
import bpy
me = bpy.data.meshes.new("<Asset>_Blockout")
# quadruped example (half body, mirror X); replace with measured joint positions
verts = [(0,0.45,0.80),(0,0.0,0.85),(0,-0.45,0.82),(0,-0.75,0.95),   # pelvis, spine, chest, head
         (0.12,0.45,0.78),(0.13,0.50,0.45),(0.13,0.42,0.12),(0.13,0.47,0.0),   # hind leg (digitigrade)
         (0.14,-0.45,0.75),(0.14,-0.47,0.40),(0.14,-0.45,0.0)]                 # front leg
edges = [(0,1),(1,2),(2,3),(0,4),(4,5),(5,6),(6,7),(2,8),(8,9),(9,10)]
me.from_pydata(verts, edges, [])
ob = bpy.data.objects.new("<Asset>_Blockout", me)
bpy.data.collections["<Asset>_WIP"].objects.link(ob)
ob.modifiers.new("Mirror", "MIRROR").use_clip = True
ob.modifiers.new("Skin", "SKIN"); ob.modifiers.new("Subsurf", "SUBSURF").levels = 2
```
- Rest pose: the limbs in a neutral, slightly bent stance, the digits separated, and the jaw
  slightly open if it will be animated.
- Facing **+Y** in Blender (it becomes +Z in Unity; technical-standards §2, since 2026-12-22). The feet or support points sit on Z = 0.
- Balance check: the centre of mass (the approximate volume centroid) should be inside the
  support polygon formed by the feet.
- **Checkpoint:** `look` with `mode="angles"`, `views=["left","front","top","three_quarter"]`,
  `shading="solid"`. Stop for Art Director and user approval.

### 3. Primary forms
- The mass of the rib cage, pelvis and skull, the muscle masses that drive the silhouette, and
  the neck and tail mass.
- Compare the silhouettes with the base species references from the side and the top.

### 4. Biological surface pass
- Skin types: folds at the joints, loose skin (neck, belly), scales or plates following growth
  direction, keratin (claws, horns, hooves).
- Fur: plan shells or cards with the Technical Artist. In the high-poly, keep only the
  underlying volume that is needed for baking.
- Make sure these details don't break the deformation zones defined in the joint list.

### 5. Decay, wound and mutation pass
- Only to the level written in the brief; ask before escalating it.
- Wounds and exposed tissue: separate the layers (skin edge, tissue, bone) as distinct material
  zones, which the Texture Artist needs.
- Mutations: asymmetric growth is allowed, but it has to come out of plausible anatomy (it
  grows from a bone or muscle origin) and stay away from joint loops unless planned with the
  Technical Artist.

### 6. Hand-off
- A versioned save, `quality-control` with `stage="highpoly"`, and a handoff to `retopology`
  and `rigging-animation`. List the non-standard joints explicitly.

## Quality validation criteria
- The silhouette reads as the intended creature at the gameplay distance (check it with `look` and `distance`).
- The anatomy is plausible: the joints are where the skeleton plan puts them, and the balance is believable.
- The deformation zones are clean. The material zones for wounds and mutations are separated.
- The size matches the brief within ±3%.

## Expected deliverables
- `<Asset>_High`, the anatomy plan in the brief, the blockout and high-poly previews in
  `renders/`, and a versioned `.blend`.

## Error handling and recovery
| Problem | Action |
|---|---|
| A non-standard limb is not riggable | Stop. Agree a joint solution with the Technical Artist before you continue. |
| Skin modifier branching artefacts at the pelvis or shoulders | Add bridging vertices, mark the root, and adjust the radii. |
| Silhouette unreadable at distance | Exaggerate the primary forms slightly (with Art Director approval) rather than adding detail. |
| Gore beyond the brief requested by an agent | Reject it, and ask the user. |
