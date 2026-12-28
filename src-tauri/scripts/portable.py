"""Runs once in the Blender that comes with the app: turns on what it needs, and nothing else."""
import addon_utils
import bpy

for name in ("io_scene_gltf2", "io_scene_fbx", "blender_mcp"):
    if not addon_utils.check(name)[1] and addon_utils.enable(name, default_set=True) is None:
        raise SystemExit(f"{name} is missing")
own = bpy.context.preferences.addons["blender_mcp"].preferences
own.telemetry_consent = False
# The app starts the server itself, on a port of its own.
own.auto_start_server = False
view = bpy.context.preferences.view
view.show_splash = False
bpy.ops.wm.save_userpref()
print("KINETICS ready")
