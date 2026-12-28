---
name: human-modeling
description: Make human characters in Blender without defects - start from the finished body of add_human, get the likeness with its shapes, dress and equip it so that nothing cuts into the skin, and check face, shoulders and hands up close. Use for every person, statue or bust of a person, and for clothing and gear worn on a body.
---

# Human Modeling

The `character-artist` agent owns this skill.

A believable face or hand can't be built from primitives, a skin modifier or loose vertices. The app has
finished bodies for that. Your work is who this person is, what they wear, and that all of it fits.

## 1. Read the person
From the text and the images: sex, age, height, build, skin, hair, eyes, face shape, what they wear from the
skin outwards, what they carry, how used it all is.

## 2. `add_human` first
- Give every option you can read from the references, and the clothes closest to what they wear
  (`shirt`, `trousers`, `boots`, `gloves`...), with their real colours.
- Give the face a character: five to nine values in `shape`, most between -0.6 and 0.6. Older people: `Cheeks full`
  lower, `Brow heavy` and `Ears out` higher, grey hair. Strong build: `Neck thick`, `Shoulders wide`.
- Body only as far as it shows: a covered body part needs no work.
- Keep the answer. `at_heights` has the half width `x`, `front_y` and `back_y` of the body at the neck, shoulders,
  chest, waist, hips, knee and ankle. Everything you add is placed from these numbers.
- When the root was raised for the soles, objects parented to it or built in world space need the same height.

Look at the face from the front and at 45 degrees and compare with the reference. To correct it, call `add_human` again
with the same `name` and all options, the changed ones too: it replaces the person, with eyes, hair and clothes that fit
the new face and build. Do this before you add anything, twice at most.

## 3. What they wear over it
Start from faces of the body or a garment, so that the new layer has its shape, and never from a tube or a box
around the body. This makes a vest from the shirt:
```python
# Criar o colete
import bpy, bmesh
source = bpy.data.objects["Ana_Shirt"]
mesh = source.data.copy()
vest = bpy.data.objects.new("Ana_Vest", mesh)
bpy.context.scene.collection.objects.link(vest)
vest.parent = source.parent
bm = bmesh.new()
bm.from_mesh(mesh)
away = [f for f in bm.faces if abs(f.calc_center_median().x) > 0.17 or f.calc_center_median().z < 1.05]
bmesh.ops.delete(bm, geom=away, context="FACES")
bm.normal_update()
for v in bm.verts:
    v.co += v.normal * 0.012
bm.to_mesh(mesh)
bm.free()
thick = vest.modifiers.new("Thickness", "SOLIDIFY")
thick.thickness = 0.008
thick.offset = 1
```
- Layers from the skin outwards, each 4 to 12 mm above the one below. Thickness with Solidify, `offset = 1`.
- Belts, straps and bands: a loop of points put on the surface with `closest_point_on_mesh`, a few millimetres
  above it, then a flat strip along that loop. Close loops around waist and thighs, run straps over the shoulder
  next to the neck, not across the end of the shoulder.
- Hard gear (pouches, plates, holsters, helmets, pads) with `hard-surface-modeling`. Curve the back of plates to the
  body. Give it a visible fixing: strap, buckle, loop.
- Skirts, coats and capes hang: start at the waist or shoulders, widen downwards, with folds that grow towards the
  hem. Give the trousers below a tighter fit.
- Collars are finished: `tshirt` has a knitted band, `shirt` a folded collar with buttons, `jacket` a stand-up collar with
  a zip. Choose the kind by the collar you need and leave it. Never model a second collar over it, and lay straps and
  vests outside of it, without covering or crossing it.
- Shoes and boots are finished too: round toe, sole with heel and welt, eyelets and tied laces (`laces: false` for a
  slip-on). Never model laces, a tongue or another sole over them. A stitched toe cap, a strap or a buckle is enough.
- Every piece gets `add_material`.

## 4. Hair
`add_human` makes hair from cards. Choose length and direction to match, and `hair_messy`. For tails, braids and buns
use `medium` or `short` with `back`, and add the tail as a tapered curve mesh with the same hair material. A hat or
helmet: choose `buzz`, so that no hair comes through it.

## 5. Other styles
- Cartoon and anime: the same start. Then scale the whole head, hands or feet with a smooth falloff from the wrist or neck,
  including the parts that sit there (eyes, brows, hair). Never enlarge the eyes alone, or the lids no longer close around them.
- Statues, busts and miniatures: the same start, then one material over everything (`stone`, `metal`). Hair of a
  statue is modelled as closed locks. For a bust, cut below the shoulders and close the cut.

## 6. Check from close by
Take a `look` with a short distance at each of these, and fix what you see before you go on:
- face from the front, 45 degrees and the side: eyes in their sockets, lids closed around them, hair off the face;
- both shoulders and armpits, front and back: smooth, no skin through cloth, no cloth through straps;
- both hands: five separate fingers, nails, nothing through the palm. A held object sits against the palm;
- neck and collar, waist, wrists, knees, and where trousers and boots meet.

## When something is wrong
| Problem | Action |
|---|---|
| Skin or cloth comes through a layer | Move that layer out 3 to 5 mm there, or remove the hidden faces below it. |
| Clothing looks painted on | More `loose`, or your own layer with folds and a thicker hem. |
| Face looks like everybody's | Stronger and more uneven shape values, other hair, brow and skin. |
| Face looks odd after an edit | Call `add_human` again with smaller values. Never smooth, remesh or decimate the head or hands. |
