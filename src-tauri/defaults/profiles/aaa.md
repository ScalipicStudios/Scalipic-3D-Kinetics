---
name: aaa
title: AAA
description: Qualidade de jogo AAA. Detalhe rico, desgaste real e texturas PBR em 4K.
textures: 4096
---

# AAA game asset

The model goes into a high-end game and is seen up close. It has to look like the real thing under any light. A clean, simple shape with flat colours is a failure here, however correct it is.

- Three levels of detail, all of them modelled: primary shapes and proportions, secondary parts (panels, frames, handles, straps, hinges), and small ones that tell how it is made and used (bolts, welds, seams, stitching, cables, vents, labels, gaps). Group the small ones and leave calm areas between.
- Triangles where they show. Small prop 10,000 to 30,000, hero prop or weapon 40,000 to 120,000, vehicle 150,000 to 300,000, character with outfit 120,000 to 250,000. If you end far below, detail is missing: go back and add it.
- Every hard edge has a bevel of real size with two or three segments and weighted normals. No edge is razor sharp and no curve shows corners.
- Every visible surface has a material from `add_material`, or one of your own that is at least as rich. Different materials for what is really different: painted metal, bare metal, rubber, leather, fabric, wood. Usually four to eight on a model.
- Tell a story with `wear` and `dirt`: more where hands, ground and other parts touch, little where nothing does. Wear 0.3 to 0.6 on used things. Two parts of the same material may differ slightly in colour and wear.
- Colours as in photographs: muted, never fully saturated, black or white. Strong colours only as small accents.
- Parts that move in a game are separate objects with the origin at their pivot.
- Look with rendered shading from close by before you finish, and ask of every surface: would this pass in a photograph? Improve the weakest two areas, then finish.
