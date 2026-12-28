---
name: pbr-texturing
description: Give a model realistic physically based surfaces in Blender - layered materials with add_material, real colours, wear and dirt that make sense, own node materials for what is special, and what the app needs to turn them into textures. Use whenever materials are made, improved or fixed.
---

# PBR Texturing

The `texture-artist` agent owns this skill.

You make materials. The app makes the textures: when it saves the model, every material made of nodes becomes an image set
(BaseColor, Normal, Roughness, Metallic, occlusion) with UVs of its own, in the GLB, in the FBX and in the folder
`textures`. So don't bake, don't write image files and don't unwrap for it.

## 1. List what it is made of
Go through the parts and name the real material of each. Most things have four to eight. Separate what is separate in
reality: the paint of the body, the bare metal of the handle, the rubber of the feet, the leather of the strap.

## 2. `add_material` for each
- Apply scale to the objects first (`bpy.ops.object.transform_apply`), or patterns get the wrong size.
- `surface` says what it is, `color` the clean colour. Take colours from the reference, a little less saturated than you
  think: olive `#4d5138`, gunmetal `#4a4c4f`, brass `#a8894f`, oak `#8a6440`, tan leather `#7a5033`.
- `wear` and `dirt` differ from part to part. New: 0.05 to 0.15. Used: 0.3 to 0.5. Neglected: 0.6 to 0.9.
- `grain` is the long axis of a plank, a pipe or a brushed plate.
- `scale` stays 1, except for miniatures and very large things.
- Edges wear only where there is an edge with a bevel, so bevel first.
- One name for each material, for example `Paint_Green`, and a second one such as `Paint_Green_Worn` for parts that are
  used more.

## 3. What is special, with your own nodes
Markings, camouflage, stripes, screens, glowing parts, patterns. Start from the material that `add_material` made and mix
into its Base Color:
```python
# Pintar a faixa de aviso
import bpy
tree = bpy.data.materials["Paint_Green"].node_tree
skin = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
before = skin.inputs["Base Color"].links[0].from_socket
place = tree.nodes.new("ShaderNodeNewGeometry")
axes = tree.nodes.new("ShaderNodeSeparateXYZ")
band = tree.nodes.new("ShaderNodeMath")
band.operation = "COMPARE"
band.inputs[1].default_value = 0.30
band.inputs[2].default_value = 0.02
mix = tree.nodes.new("ShaderNodeMixRGB")
mix.inputs[2].default_value = (0.55, 0.32, 0.03, 1)
tree.links.new(place.outputs["Position"], axes.inputs[0])
tree.links.new(axes.outputs[2], band.inputs[0])
tree.links.new(band.outputs[0], mix.inputs[0])
tree.links.new(before, mix.inputs[1])
tree.links.new(mix.outputs[0], skin.inputs["Base Color"])
```
- Position and object coordinates, not UVs, unless you made the UVs for it.
- Everything ends in one Principled BSDF: Base Color, Metallic, Roughness, Normal. Mixing several shaders gets lost.
- Glass, transparency and light can't be put in the images. Give them a material of their own with plain values.
- Metallic is 0 or 1, in between only where dirt lies on metal. Dielectric colours stay between sRGB 30 and 230.
- Roughness never is one number over a whole surface.
- Relief below a millimetre with Bump, all larger forms as geometry.

## 4. Look
Use `look` with `shading="rendered"`, the whole and close up. Fine wear on edges is stronger in the saved textures than
in this picture, so don't raise `wear` only because it seems faint.
- Can you name every material without being told?
- Do the materials differ in how they shine, not only in colour?
- Is there a calm area next to every busy one?
- Do skin, eyes and hair still have the materials that `add_human` gave them? Leave those alone.
