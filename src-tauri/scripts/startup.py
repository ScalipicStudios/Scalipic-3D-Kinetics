"""Runs in the Blender that the app opens: starts the MCP server on the app's own port."""
import os

import addon_utils
import bpy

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
