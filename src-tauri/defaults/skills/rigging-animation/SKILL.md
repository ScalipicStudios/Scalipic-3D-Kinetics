---
name: rigging-animation
description: Rig characters in Blender with the standard skeleton that all characters of the app share - always the same 64 bone names, so every animation fits every character - with eyes that turn, lids that blink, lips and a jaw that open the mouth, weights, deformation tests, and simple mechanical rigs for things with moving parts. Use whenever a skeleton, weights, eyes or a mouth are made or corrected.
---

# Rigging

## The standard skeleton
Every character gets the same bones, with the same names, in the same resting pose. `add_skeleton` makes it. Never build, rename or leave out bones: an animation finds them by name.

| Part | Bones |
|---|---|
| Trunk | Root > Hips > Spine > Chest > UpperChest > Neck > Head |
| Eyes, under Head | LeftEye, RightEye, LeftUpperLid, RightUpperLid, LeftLowerLid, RightLowerLid |
| Mouth, under Head | Jaw, UpperLip, LowerLip, LeftMouthCorner, RightMouthCorner |
| Arm, under UpperChest | LeftShoulder > LeftUpperArm > LeftLowerArm > LeftHand |
| Hand | LeftThumbMetacarpal > LeftThumbProximal > LeftThumbDistal, and Index, Middle, Ring, Little each with Proximal > Intermediate > Distal |
| Leg, under Hips | LeftUpperLeg > LeftLowerLeg > LeftFoot > LeftToes |

The right side has the same with `Right`. Unity Humanoid and the humanoid profile of Godot know these names. Left is the character's own left, which is +X, since the front is -Y.

## Joints
Characters that were made with `add_human` and not changed need no measuring. For others measure the middle of the limb, on the mesh:

- Shoulder: inside the ball of the shoulder, about 3 to 4 cm below its top. Not at the edge of the trunk.
- Elbow and knee: the middle of the thickness, where the limb bends.
- Hip joint: at the height of the crotch or slightly above, in the middle of the thigh.
- Ankle: middle of the joint. LeftToes: at the ball of the foot, near the sole.
- Head: where the skull sits on the neck, below the ears.

```python
# Medir o meio do braço à altura do cotovelo
import bpy
from mathutils import Vector
body = bpy.data.objects["Hero_Body"]
near = [body.matrix_world @ v.co for v in body.data.vertices]
ring = [p for p in near if p.x > 0.2 and abs(p.z - 1.08) < 0.01]
print(sum(ring, Vector()) / len(ring))
```

## Eyes
- Each eyeball is a mesh, or a part of one, that is a whole ball behind the opening of the lids. LeftEye goes exactly in its middle, or the eye slides out of its socket when it turns.
- The iris belongs to the eyeball and turns with it. A cornea in a mesh of its own must follow the same bone.
- The lids need edges of their own around the opening. They turn about the middle of the eyeball, so that they glide over it.
- Test: `Look` [0, 22], [0, -22], [-15, 0], [15, 0], `Blink` 0.5 and 1. Closed lids meet without a gap, and the eye never comes through.
- Eyes that are painted on the face can't turn. Make eyeballs, or say that this character only turns its head.

## Mouth
- The lips must be cut from each other: two edges that lie on one another, not one skin across. `Mouth` in `joints` is the point between them in the middle, LeftMouthCorner where they end.
- The jaw turns in front of the ears. Chin, lower lip and lower teeth go with it, the upper lip and upper teeth stay with the head, and the cheeks stretch between them.
- Inside there have to be teeth, a tongue and a dark cavity. `add_skeleton` puts them there. If the model has its own, give `mouth` false and bind those: upper teeth to Head, lower teeth and tongue to Jaw.
- Test: `Mouth` 0.4 and 1, `Smile` 1 and -0.5, and both together with `Blink`. Look from the front, the side and close up. Lips don't tear at the corners, teeth don't cut through the lips.
- Beards, moustaches and masks go with the skin below them. A hard mask or helmet only follows Head.

## Weights
- Weights of a point add up to 1, with at most 4 bones.
- Clothes take the weights of the body below them, so that they bend together.
- What is hard follows one bone: `rigid` {"Helmet": "Head"}. What hangs on the belt goes with Hips, a backpack with UpperChest.
- A cape or a wide skirt far from the body: `cloth`.

```python
# Prender o capacete só à cabeça
import bpy
o = bpy.data.objects["Helmet"]
o.vertex_groups.clear()
o.vertex_groups.new(name="Head").add(range(len(o.data.vertices)), 1.0, "REPLACE")
```

## Test poses
| Pose | Shows |
|---|---|
| Both UpperArm [0, 90, 0], then [150, 20, 0] | shoulders, armpits, straps |
| LowerArm 130 | elbows, sleeves |
| UpperLeg 90 and LowerLeg 90 | hips, crotch, holsters, knees |
| Spine, Chest 25, then twist 30 | belts, vests, backpacks |
| LeftFist, RightFist 1 | fingers, gloves, nails |
| Head [30, 0, 50] | neck, collar, hair, beard |

## Common faults
| Fault | Cause |
|---|---|
| A piece stays behind | no weights, or an object that isn't below the character: bind it |
| A piece at the hip follows the hand | the hand rests next to it: `rigid` to Hips |
| The side is pulled up with the arm | the arm touches the trunk in rest: check LeftUpperArm and LeftLowerArm |
| Shoulder collapses | the joint sits too low or too far out |
| The eye bulges out when it looks aside | the eye joint isn't in the middle of the ball |
| The mouth opens but the lips stick | the lips aren't cut, or `Mouth` is too high or too low |

## Things with moving parts
A door, a wheel or a trigger needs no skeleton: an empty at the real hinge or axis, and the part below it. Only what bends needs bones.
