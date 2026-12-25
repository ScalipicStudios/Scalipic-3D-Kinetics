"""Zolt 3D Studio - versioned save (v2.0.0).

Run inside Blender via mcp__blender__execute_blender_code after editing CONFIG.

Two modes:
- "plan" (default): validates everything and prints the save plan (destination, version,
  missing directories). Saves nothing, creates nothing. Run this first and show the plan
  to the user.
- "save": performs the save described by the plan. Refuses if any check fails.

Safety rules:
- Never overwrites an existing file (checked twice: during planning and right before saving).
- Never creates directories unless CONFIG["allow_create_dirs"] is True. Set it to True only
  after the user has approved the exact directories listed by the plan.
- Version numbers are sequential: next = highest existing _v### + 1 (gaps are never re-used).
- The asset name and the destination path are validated against the studio conventions
  (CLAUDE.md section 6 and section 7).
"""
import json
import os
import re

import bpy

SCRIPT_VERSION = "2.0.0"

CONFIG = {
    # Absolute path to the repository root (zolt-3d-studio).
    "project_root": r"",
    # Folder under projects/: characters | creatures | weapons | equipment | environments | props
    "category": "",
    # Asset name, e.g. "Prop_MilitaryCrate_001"
    "asset": "",
    # "plan" (no side effects) or "save"
    "mode": "plan",
    # True ONLY after the user approved the directories reported by the plan.
    "allow_create_dirs": False,
}

CATEGORY_PREFIX = {
    "characters": "Character",
    "creatures": "Creature",
    "weapons": "Weapon",
    "equipment": "Equipment",
    "environments": "Environment",
    "props": "Prop",
}
# <Prefix>_<PascalCaseName>[_<Part>...]  e.g. Prop_MilitaryCrate_001, Environment_AbandonedHospital
ASSET_RE = re.compile(r"^(Character|Creature|Weapon|Equipment|Environment|Prop)_[A-Z][A-Za-z0-9]*(_[A-Za-z0-9]+)*$")
ASSET_SUBDIRS = ("source", "references", "textures", "renders", "exports", "reports")


def norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def validate():
    """Return (plan, errors). Pure checks: no file system writes."""
    errors, warnings = [], []
    root, category, asset = CONFIG["project_root"], CONFIG["category"], CONFIG["asset"]

    if CONFIG["mode"] not in {"plan", "save"}:
        errors.append(f"mode must be 'plan' or 'save', got {CONFIG['mode']!r}")
    if not root or not os.path.isabs(root):
        errors.append("project_root must be an absolute path")
    elif not os.path.isdir(root):
        errors.append(f"project_root does not exist: {root}")
    elif not (os.path.isfile(os.path.join(root, "CLAUDE.md")) and os.path.isdir(os.path.join(root, "projects"))):
        errors.append(f"project_root does not look like the studio repository (no CLAUDE.md / projects/): {root}")

    if category not in CATEGORY_PREFIX:
        errors.append(f"category must be one of {sorted(CATEGORY_PREFIX)}, got {category!r}")
    if not ASSET_RE.match(asset or ""):
        errors.append(f"asset name {asset!r} does not match <Category>_<PascalName>[_<Part>] (e.g. Prop_MilitaryCrate_001)")
    elif category in CATEGORY_PREFIX and not asset.startswith(CATEGORY_PREFIX[category] + "_"):
        errors.append(f"asset {asset!r} must start with '{CATEGORY_PREFIX[category]}_' for category '{category}'")

    if errors:
        return {"errors": errors, "warnings": warnings}, errors

    projects_dir = os.path.join(root, "projects", category)
    asset_dir = os.path.join(projects_dir, asset)
    source_dir = os.path.join(asset_dir, "source")

    # The destination must stay inside <root>/projects/<category>/<asset>/source.
    if not norm(source_dir).startswith(norm(os.path.join(root, "projects")) + os.sep):
        errors.append(f"destination escapes projects/: {source_dir}")

    missing_dirs = [d for d in (projects_dir, asset_dir, source_dir) if not os.path.isdir(d)]
    for d in (projects_dir, asset_dir, source_dir):
        if os.path.exists(d) and not os.path.isdir(d):
            errors.append(f"path exists but is not a directory: {d}")

    # Sequential versioning: highest existing + 1, never fill gaps.
    pattern = re.compile(rf"^{re.escape(asset)}_v(\d{{3}})\.blend$")
    existing = []
    if os.path.isdir(source_dir):
        for f in os.listdir(source_dir):
            m = pattern.match(f)
            if m:
                existing.append(int(m.group(1)))
            elif f.lower().endswith(".blend") and f.startswith(asset):
                warnings.append(f"file in source/ does not follow <asset>_v###.blend: {f}")
    nxt = (max(existing) + 1) if existing else 1
    if nxt > 999:
        errors.append("version limit v999 reached - ask the user how to proceed")
    destination = os.path.join(source_dir, f"{asset}_v{nxt:03d}.blend")
    if os.path.exists(destination):
        errors.append(f"destination already exists (will not overwrite): {destination}")

    current = bpy.data.filepath
    if current and not norm(current).startswith(norm(asset_dir) + os.sep):
        warnings.append(f"the open file belongs elsewhere ({current}); saving re-targets the session to the new file")
    if missing_dirs:
        other = [os.path.join(asset_dir, s) for s in ASSET_SUBDIRS if s != "source" and not os.path.isdir(os.path.join(asset_dir, s))]
        if other:
            warnings.append("asset folder is incomplete; CLAUDE.md section 7 also expects: " + ", ".join(other))

    plan = {
        "script_version": SCRIPT_VERSION,
        "mode": CONFIG["mode"],
        "asset": asset,
        "category": category,
        "current_file": current or "<unsaved>",
        "existing_versions": sorted(existing),
        "next_version": f"v{nxt:03d}",
        "destination": destination,
        "directories_to_create": missing_dirs,
        "allow_create_dirs": CONFIG["allow_create_dirs"],
        "warnings": warnings,
        "errors": errors,
    }
    return plan, errors


def main():
    plan, errors = validate()
    print("PLAN " + json.dumps(plan, indent=1))
    if errors:
        raise ValueError("Versioned save blocked: " + "; ".join(errors))
    if CONFIG["mode"] == "plan":
        print("PLAN ONLY - nothing was created or saved. Show this plan to the user, then re-run with mode='save'.")
        return

    if plan["directories_to_create"] and not CONFIG["allow_create_dirs"]:
        raise PermissionError(
            "Directories must be created first and need user approval: "
            + ", ".join(plan["directories_to_create"])
            + ". Re-run with allow_create_dirs=True only after approval.")
    for d in plan["directories_to_create"]:
        os.makedirs(d, exist_ok=False)
        print(f"CREATED DIR {d}")

    dest = plan["destination"]
    if os.path.exists(dest):  # re-check right before writing (race protection)
        raise FileExistsError(f"Refusing to overwrite {dest}")
    print(f"SAVING TO {dest}")
    bpy.ops.wm.save_as_mainfile(filepath=dest)
    if not os.path.isfile(dest):
        raise RuntimeError(f"Save reported success but the file is missing: {dest}")
    print(f"SAVED {dest} ({os.path.getsize(dest)} bytes; previous file: {plan['current_file']})")


main()
