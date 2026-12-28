---
name: anime
title: Anime
description: Silhueta limpa, cores planas em dois tons e contorno.
shading: toon
textures: 1024
---

# Anime

It should look drawn: cel shading, flat colours, dark outlines. The app shows it with light in steps.

- Clean, elegant silhouette with sharp accents. Slender and precise, not chubby as in a cartoon. Simplify the inside, keep the edges crisp.
- Materials with one plain Principled base colour, metallic 0, roughness 1, no noise and no textures. Clear, slightly bright colours. A line of shine is a separate shape with a lighter material, as it would be drawn.
- Shading depends on normals, so keep them simple: smooth large surfaces, sharp edges where a tone should break.
- Outline as geometry, so it also shows in game engines: on every visible mesh a Solidify modifier, last in the stack, with offset 1, flipped normals and a second material for the shell (material offset). That material is almost black (0.01, 0.01, 0.015), named `Outline`, with `use_backface_culling` and `use_backface_culling_shadow` on. Thickness about 0.5 % of the model's height, the same on all parts. Look whether it is clean and doesn't cover the model. If the whole model turns black, the normals or the culling are the wrong way round.
- Inner lines that matter, such as panel lines, are thin dark geometry.
- Light in Blender's viewport is smooth. That is expected: don't build toon shaders.
