---
name: quality-control
description: Validate a Zolt 3D Studio asset against CLAUDE.md §8 and docs/standards/technical-standards.md and produce the PASS/WARNING/FAIL/NOT RUN quality report. Use after every production stage (blockout, high-poly, low-poly, UV, texturing, rig, export), before any delivery, and whenever someone asks whether an asset is production-ready. Runs scripted technical checks in Blender plus a mandatory visual pass.
---

# Quality Control

Validation and reporting for any asset. The `quality-assurance` agent owns this skill, but
any agent can run it to check their own work. Only Quality Assurance's report counts for delivery.

## When to use
- At the end of each production stage listed in the brief.
- Before export, before delivery, and when the user asks "is this ready?".

## Required inputs
- Asset name, category and stage.
- The brief (`projects/<category>/<Asset>/reports/<Asset>_ArtDirection.md`), with the
  **approved** budgets if they exist.
- A Blender MCP connection (see `blender-control`). Without it, every scene check is NOT RUN.

## Status rules (mandatory, defined in CLAUDE.md §8)
| Status | Meaning |
|---|---|
| PASS | Verified with evidence (a number, script output or image) |
| WARNING | Needs attention or a human decision; not blocking by itself |
| FAIL | Requirement not met; blocks delivery |
| NOT RUN | Could not be checked (state why). **Never counted as PASS.** |

The overall result is FAIL if any check FAILs, PASS WITH WARNINGS if any check is WARNING or
NOT RUN, otherwise PASS. Failed checks are never hidden, merged or downgraded (CLAUDE.md §8).

### Stage applicability (`validate_asset.py` ≥ 1.1.0, approved by the user 2026-12-21)
Some check groups only apply from a given pipeline stage. Out of scope, a group is reported **once**
as `NOT APPLICABLE` (neutral in the overall result, always listed in the report). Unknown stages
are an error, never a silent skip.

| Stage | UVs | Materials | Textures |
|---|---|---|---|
| blockout, highpoly, lowpoly | NOT APPLICABLE | NOT APPLICABLE | NOT APPLICABLE |
| uv | required | NOT APPLICABLE | NOT APPLICABLE |
| texturing, rig, export, final, check | required | required | required |

Never NOT APPLICABLE at any stage: units, file saved, naming, transforms, mesh integrity
(non-manifold, loose, ngons, zero-area, duplicates), **normals orientation** (scripted: signed
volume per closed shell; open shells → NOT RUN), triangle counts and budgets, pivots, hidden
objects. Unity import is always NOT RUN until verified in Unity.
`NOT APPLICABLE` is defined in CLAUDE.md §8 (added with user approval, 2026-12-21).

## Step-by-step

1. **Connect.** Run `mcp__blender__get_addon_status`. If it fails, write a report with
   everything NOT RUN and stop.
2. **Context.** Read the brief and earlier QA reports in `reports/`.
3. **Scene facts.** `mcp__blender__get_scene_info` with `root="<Asset>"` and
   `fields=["details","materials","modifiers","topology","weights","scale","rotation","ground"]`.
4. **Scripted checks.** Read `scripts/validate_asset.py` and set `CONFIG`:
   - `asset`, `category`, `stage`;
   - `budgets`: only the values approved in the brief, otherwise leave them `None`;
   - `report_dir`: the absolute path to `projects/<category>/<Asset>/reports`.

   Send it with `mcp__blender__execute_blender_code`. It is read-only on the scene, and it
   writes `<Asset>_QA_<stage>_<YYYYMMDD>.json/.md` without overwriting an existing report.

   **Who runs it:** the main session (or the Technical Artist checking their own work). The
   `quality-assurance` agent is read-only by tool restriction and cannot call
   `execute_blender_code`; it receives the script output, or reads the generated files, and
   verifies them independently with `get_scene_info` and `look`.
5. **UV checks** (stage `uv` and later): the main session runs `.claude/skills/uv-unwrapping/scripts/uv_report.py`
   and the overlap check described in the `uv-unwrapping` skill.
6. **Visual pass (mandatory for important assets).**
   - `mcp__blender__look` with `mode="angles"`, `views=["front","back","left","right","top","three_quarter"]`, `shading="solid"`: silhouette and form.
   - The same views with `shading="wireframe"`: topology density and flow (low-poly stages).
   - `shading="rendered"`: shading artefacts, normal map seams, materials (texturing stage and later).
   - Close-ups with `distance` on the problem areas: joints, seams, bevels, bake edges.
   - Normals: check the faces visually. Shading artefacts or black faces point to flipped normals.
7. **Complete the report.** Quality Assurance returns the "Visual inspection" section (what
   each view shows, and the issues with locations) and "Unity validation" (NOT RUN, "awaiting
   Unity import", unless it was actually imported). The main session saves them as
   `<Asset>_QA_<stage>_<YYYYMMDD>_review.md` next to the generated report.
8. **Hand off** with the format in `.claude/agents/quality-assurance.md`.

## Stage-specific focus
| Stage | Blocking checks |
|---|---|
| blockout | units, scale, silhouette versus brief (visual) |
| highpoly | no non-manifold geometry where the bake needs it, form fidelity (visual) |
| lowpoly | transforms, non-manifold, ngons, loose geometry, triangle budget, smoothing |
| uv | UVs present, overlap only when intentional, texel density in range, padding |
| texturing | missing textures, colour spaces, resolutions, bake artefacts (visual) |
| rig | unweighted vertices, influences, hierarchy, deformation test (`look`, `mode="frames"`) |
| export | FBX exists, export settings recorded, re-import check, Unity import NOT RUN (awaiting import) or PASS |
| final | all of the above, plus the CLAUDE.md §12 final delivery standard |

## Report contents (CLAUDE.md §8)
The asset identification, the stage, polygon statistics, material statistics, texture
information, rigging information where relevant, the export format, the validation results,
and the known limitations (each accepted deviation names who approved it).

## Expected deliverables
- `reports/<Asset>_QA_<stage>_<YYYYMMDD>.json` and `.md`, completed with the visual and Unity sections.
- A handoff that lists each FAIL with its owner agent.

## Error handling and recovery
| Problem | Action |
|---|---|
| The collection is not found | The asset is not organised per `blender-control`. Report a FAIL and ask the owner to fix the collections; don't move objects yourself. |
| `to_mesh` or bmesh error on an object | Record NOT RUN for that object with the exception text, and continue with the others. |
| The report directory is not writable | Print the report, include it in the handoff, and flag a WARNING. |
| No approved budget | Report the numbers, plus a WARNING "no approved budget". Never invent a limit. |
| Unity is not available | "Unity import: NOT RUN (awaiting Unity import)". Never PASS. |
