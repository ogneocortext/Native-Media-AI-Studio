"""ComfyUI tooling for the Native Media AI Studio.

Modules:
    blender_mv_client   - Blender MCP music-video client (port 9876 socket)
    comfyui-queue-report - ComfyUI queue diagnostics (/history + /queue)
    update-comfyui-doc   - In-place doc updater for comfyui-workflows.md

blender_mcp_addon.py is the Blender addon itself — it runs inside Blender's
embedded Python, not as a standalone script, so it is not importable here.
"""
