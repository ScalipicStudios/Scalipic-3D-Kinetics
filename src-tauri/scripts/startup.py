"""Runs in the Blender that the app opens: starts the MCP server on the app's own port."""
import importlib.util
import os
import sys

import addon_utils
import bpy

# A Blender of the user may not have the add-on. The app's own copy is used then, and nothing is installed there.
if os.environ.get("KINETICS_ADDONS") and not importlib.util.find_spec("blender_mcp"):
    sys.path.append(os.environ["KINETICS_ADDONS"])
if not addon_utils.check("blender_mcp")[1]:
    addon_utils.enable("blender_mcp", default_set=False)
import blender_mcp

old = getattr(bpy.types, "blendermcp_server", None)
if old and old.running:
    old.stop()
# The add-on starts a server a moment later by itself, unless one is already running.
server = blender_mcp.BlenderMCPServer(host="localhost", port=int(os.environ["KINETICS_PORT"]))
bpy.types.blendermcp_server = server
server.start()

if not bpy.data.filepath:
    for thing in list(bpy.data.objects):
        bpy.data.objects.remove(thing)
