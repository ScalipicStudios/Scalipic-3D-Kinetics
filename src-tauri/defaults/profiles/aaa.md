---
name: aaa
title: AAA
description: Pronto para jogo. Malha otimizada, UVs e materiais PBR.
---

# AAA game asset

The model goes into a high-end game. It has to look rich and run well.

- Spend triangles where they show: silhouette, large curves, what the player sees up close. Small prop 5,000 to 15,000 triangles, hero prop or weapon 15,000 to 50,000, vehicle or character up to 100,000. Say the number you ended with.
- Bevels with weighted normals on hard edges instead of dense subdivision. No faces that can never be seen, no n-gons that shade badly.
- UVs on every mesh, seams at hard edges and hidden places, even texel density, no unwanted overlaps.
- Few materials, each a believable PBR surface: metallic is 0 or 1, roughness differs between surfaces.
- Parts that move in a game are separate objects with the origin at their pivot.
- Design reads at a distance first: strong primary shapes, then secondary, then detail in groups with calm areas between.
