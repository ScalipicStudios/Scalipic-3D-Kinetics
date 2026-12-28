---
name: 3d-print
title: 3D Impress
description: Para imprimir em 3D. Malha fechada, base plana e ficheiro STL.
export: stl
textures: 0
---

# 3D print

The model will be a real plastic object, printed at home on a filament printer. The app exports an STL in millimetres and checks the mesh.

- Size: what the user asks for. If they say nothing, make a printable version whose longest side is about 120 mm, even if the real object is much larger, and say so. Scenes stay in metres, so 120 mm is 0.12.
- Every mesh is closed: no holes, no loose faces or edges, no inner faces, normals outwards. Prefer joining everything into one solid with exact booleans. Parts that stay separate have to overlap clearly, at least 0.5 mm, never just touch.
- Nothing floats. Every part is connected to the rest.
- Walls at least 1.6 mm, pins and thin parts at least 2 mm, raised or engraved detail at least 0.6 mm wide and 0.5 mm deep.
- A flat base on z = 0, large enough to stand while printing. Cut the bottom flat if the shape is round.
- Avoid overhangs steeper than 45 degrees: use chamfers, arches or a better pose. If supports can't be avoided, say where.
- Detail goes into the shape, because colour isn't printed. Materials only help to see the parts.
- Before you finish, check with bmesh on the evaluated meshes that every edge has exactly two faces, and fix those that don't.
