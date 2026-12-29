"""
Blender MCP adapter — upstream mcp-for-blender 2.5.0.

Wraps the upstream ``mcp-for-blender`` MCP server (stdio, JSON-RPC 2.0)
that controls Blender via the official Blender MCP addon. All Blender
interaction goes through this adapter; the rest of the application depends
only on this abstract interface.

License notice: upstream mcp-for-blender is GPL-3.0-or-later as of v2.4.0
(the repo-local fork at tools/mcp/blender-mcp-bridge.mjs was MIT).
If your project cannot adopt GPL, keep using the fork adapter instead.

Dependency direction: api -> services -> adapters (this module only).
Nothing in this module imports from app.api or app.services.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

from .adapter_base import AdapterBase, AdapterStatus

logger = logging.getLogger(__name__)

MCP_PROTOCOL_VERSION = "2024-11-05"

# Upstream mcp-for-blender tool names (protocol 23, addon v2.12+).
# See docs/knowledge-library/platform/blender-mcp.md for the full tool surface.
TOOL_EXECUTE_CODE = "execute_blender_code"
TOOL_LOOK = "look"
TOOL_SCENE_INFO = "get_scene_info"
TOOL_GENERATE_3D = "generate_3d"
TOOL_RIG_MODEL = "rig_model"
TOOL_GENERATE_IMAGE = "generate_image"
TOOL_GENERATE_VIDEO = "generate_video"
TOOL_SEARCH_ASSETS = "search_assets"
TOOL_IMPORT_ASSET = "import_asset"
TOOL_GET_GUIDE = "get_guide"
TOOL_ADDON_STATUS = "get_addon_status"

# Studio boundary (owner ruling, 2026-12-29): a cloud generation
# endpoint may be present in the Studio only when the provider API
# has a recurring free tier; one-time signup credits do not count.
# Audited 2026-12-29 against that line: none of the mcp-for-blender
# cloud generation routes qualify. The Tripo API price list is
# pay-as-you-go (the free plan's monthly credits are a Studio/MCP
# allowance, and free output is public and non-commercial); Meshy
# and Hyper3D Rodin both gate API access behind paid plans; the
# Gemini image API lists no free tier for image output; the
# MiniMax video API is prepaid per second; Tencent Hunyuan shows
# no recurring free API tier; and the upstream Premium route is
# itself a paid credit product. The four cloud passthrough methods
# below therefore refuse instead of calling out. Local generation
# lives in the ComfyUI adapter. Re-enable a route only with fresh
# evidence that its API gained a recurring free tier.
_CLOUD_GENERATION_DISABLED = (
    "cloud generation is disabled in the Studio: {capability} has no "
    "recurring free-tier API access (owner boundary ruling, 2026-12-29). "
    "Use the local ComfyUI generation routes instead."
)


class BlenderAdapter(AdapterBase):
    """
    Adapter for Blender via the upstream mcp-for-blender MCP server.

    Launches ``uvx mcp-for-blender`` as a stdio subprocess and speaks the
    MCP JSON-RPC 2.0 protocol to it. All Blender operations (scene
    creation, material assignment, animation, rendering) go through
    ``execute_blender_code`` under the hood, with convenience methods for
    the common cases.

    Example usage::

        adapter = BlenderAdapter()
        await adapter.start()
        result = await adapter.load_scene("my_scene.blend")
        result = await adapter.render_scene(output="/output/render.png")
        await adapter.close()
    """

    def __init__(
        self,
        *,
        mock_mode: bool = False,
        startup_timeout: float = 30.0,
        health_timeout: float = 10.0,
    ):
        """
        Initialize the Blender adapter.

        Args:
            mock_mode: If True, skip subprocess lifecycle and use mock responses.
            startup_timeout: Seconds to wait for the MCP server to become ready.
            health_timeout: Seconds to wait for health check responses.
        """
        super().__init__(name="blender", mock_mode=mock_mode)
        self._startup_timeout = startup_timeout
        self._health_timeout = health_timeout
        self._process: asyncio.subprocess.Process | None = None
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._read_task: asyncio.Task[None] | None = None
        self._request_id = 0
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._initialized = False

    # ------------------------------------------------------------------
    # MCP stdio client
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the mcp-for-blender MCP server and complete the initialize handshake."""
        if self._mock_mode:
            self._status = AdapterStatus.CONNECTED
            logger.info("%s: Mock mode enabled, skipping subprocess start", self.name)
            return

        if self._process is not None and self._process.returncode is None:
            logger.warning("%s: MCP server process already running", self.name)
            return

        try:
            self._process = await asyncio.create_subprocess_exec(
                "uvx",
                "mcp-for-blender",
                env={**os.environ},
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            logger.error("%s: uvx or mcp-for-blender not found", self.name)
            raise RuntimeError(f"{self.name}: uvx or mcp-for-blender executable not found") from exc
        except Exception as exc:
            logger.error("%s: Failed to start MCP server: %s", self.name, exc)
            raise RuntimeError(f"{self.name}: Failed to start MCP server: {exc}") from exc

        assert self._process.stdin is not None
        assert self._process.stdout is not None
        self._writer = self._process.stdin
        self._reader = self._process.stdout

        # Start the response reader loop
        self._read_task = asyncio.create_task(self._read_loop())

        # Complete the MCP initialize handshake
        await self._mcp_request(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "nma-studio", "version": "1.0.0"},
            },
        )
        # Send the initialized notification (no response expected)
        await self._mcp_notification("initialized", {})

        self._initialized = True

        # Wait for the server to become healthy
        deadline = asyncio.get_event_loop().time() + self._startup_timeout
        while asyncio.get_event_loop().time() < deadline:
            if await self.health_check():
                self._status = AdapterStatus.CONNECTED
                self.record_activity()
                logger.info("%s: MCP server started successfully", self.name)
                return
            if self._process.returncode is not None:
                stderr = await self._process.stderr.read() if self._process.stderr else b""
                raise RuntimeError(
                    f"{self.name}: MCP server process exited with code "
                    f"{self._process.returncode}: {stderr.decode(errors='replace')[:200]}"
                )
            await asyncio.sleep(0.5)

        raise RuntimeError(
            f"{self.name}: MCP server did not become ready within {self._startup_timeout}s"
        )

    async def stop(self) -> None:
        """Stop the MCP server subprocess gracefully."""
        if self._mock_mode:
            self._status = AdapterStatus.DISCONNECTED
            return

        if self._read_task is not None:
            self._read_task.cancel()
            try:
                await self._read_task
            except asyncio.CancelledError:
                pass
            self._read_task = None

        if self._writer is not None:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception:
                pass
            self._writer = None
        self._reader = None

        if self._process is not None:
            try:
                if self._process.returncode is None:
                    self._process.terminate()
                    try:
                        await asyncio.wait_for(self._process.wait(), timeout=5.0)
                    except TimeoutError:
                        self._process.kill()
                        await self._process.wait()
            except Exception:
                pass
            self._process = None

        self._initialized = False
        self._status = AdapterStatus.DISCONNECTED

    async def restart(self) -> None:
        """Restart the MCP server subprocess."""
        await self.stop()
        await self.start()

    async def _read_loop(self) -> None:
        """Read JSON-RPC responses from the MCP server stdout and resolve pending futures."""
        assert self._reader is not None
        while True:
            try:
                line = await self._reader.readline()
            except Exception:
                break
            if not line:
                break
            line = line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                logger.debug("%s: Non-JSON line from MCP server: %s", self.name, line[:200])
                continue
            req_id = message.get("id")
            if req_id is not None and req_id in self._pending:
                future = self._pending.pop(req_id)
                if not future.done():
                    future.set_result(message)

    async def _mcp_request(
        self, method: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send an MCP JSON-RPC request and wait for the response."""
        if self._writer is None or (self._initialized is False and method != "initialize"):
            # "initialize" is the handshake itself: start() sends it while
            # _initialized is still False and only sets the flag after the
            # handshake completes, so it must be allowed through.
            raise RuntimeError(f"{self.name}: MCP server not initialized")
        self._request_id += 1
        req_id = self._request_id
        message: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
        }
        if params is not None:
            message["params"] = params
        future: asyncio.Future[dict[str, Any]] = asyncio.get_event_loop().create_future()
        self._pending[req_id] = future
        payload = (json.dumps(message) + "\n").encode("utf-8")
        assert self._writer is not None
        self._writer.write(payload)
        await self._writer.drain()
        try:
            return await asyncio.wait_for(future, timeout=self._health_timeout)
        except TimeoutError:
            self._pending.pop(req_id, None)
            raise

    async def _mcp_notification(self, method: str, params: dict[str, Any] | None = None) -> None:
        """Send an MCP JSON-RPC notification (no response expected)."""
        if self._writer is None:
            raise RuntimeError(f"{self.name}: MCP server not initialized")
        message: dict[str, Any] = {
            "jsonrpc": "2.0",
            "method": method,
        }
        if params is not None:
            message["params"] = params
        payload = (json.dumps(message) + "\n").encode("utf-8")
        assert self._writer is not None
        self._writer.write(payload)
        await self._writer.drain()

    async def _mcp_call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Call an MCP tool via ``tools/call`` and return its result."""
        result = await self._mcp_request(
            "tools/call",
            {
                "name": tool_name,
                "arguments": arguments or {},
            },
        )
        if result.get("error"):
            raise RuntimeError(f"{self.name}: MCP tool {tool_name} error: {result['error']}")
        return result.get("result", {})

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    async def health_check(self) -> bool:
        """Check if the MCP server and Blender are reachable."""
        if self._mock_mode:
            return True
        if not self._initialized or self._writer is None:
            return False
        try:
            result = await self._mcp_call_tool(
                TOOL_ADDON_STATUS,
                {},
            )
            return isinstance(result, dict) and "error" not in result
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Blender-specific convenience methods
    # ------------------------------------------------------------------

    async def list_commands(self) -> dict[str, Any]:
        """List available MCP tools as pipeline commands."""
        result = await self._mcp_request("tools/list", {})
        tools = result.get("tools", [])
        return {
            "commands": [
                {
                    "name": t.get("name", ""),
                    "description": t.get("description", ""),
                }
                for t in tools
            ]
        }

    async def blender_status(self) -> dict[str, Any]:
        """Get Blender status (version, render engine, etc.)."""
        return await self._mcp_call_tool(TOOL_SCENE_INFO, {})

    async def load_scene(self, path: str) -> dict[str, Any]:
        """Load a Blender scene file via execute_blender_code."""
        code = f"import bpy; bpy.ops.wm.open_mainfile(filepath={path!r})"
        return await self._mcp_call_tool(TOOL_EXECUTE_CODE, {"code": code})

    async def render_scene(
        self,
        scene: str | None = None,
        output: str | None = None,
        frame_start: int | None = None,
        frame_end: int | None = None,
        engine: str | None = None,
        samples: int | None = None,
    ) -> dict[str, Any]:
        """Render a Blender scene via execute_blender_code."""
        lines = ["import bpy"]
        if scene:
            lines.append(f"bpy.context.window.scene = bpy.data.scenes[{scene!r}]")
        lines.append("scene = bpy.context.scene")
        if engine:
            lines.append(f"scene.render.engine = {engine!r}")
        if samples is not None:
            lines.append(f"scene.render.samples = {samples}")
        if frame_start is not None:
            lines.append(f"scene.frame_start = {frame_start}")
        if frame_end is not None:
            lines.append(f"scene.frame_end = {frame_end}")
        if output:
            lines.append(f"scene.render.filepath = {output!r}")
        lines.append("bpy.ops.render.render(animation=True)")
        code = "\n".join(lines)
        return await self._mcp_call_tool(TOOL_EXECUTE_CODE, {"code": code})

    async def create_material(
        self,
        name: str,
        color: str | None = None,
        roughness: float | None = None,
        metallic: float | None = None,
    ) -> dict[str, Any]:
        """Create a Blender material via execute_blender_code."""
        lines = [
            "import bpy",
            f"mat = bpy.data.materials.new(name={name!r})",
            "mat.use_nodes = True",
            "bsdf = mat.node_tree.nodes.get('Principled BSDF')",
        ]
        if color:
            lines.append(f"bsdf.inputs['Base Color'].default_value = (*({color}), 1.0)")
        if roughness is not None:
            lines.append(f"bsdf.inputs['Roughness'].default_value = {roughness}")
        if metallic is not None:
            lines.append(f"bsdf.inputs['Metallic'].default_value = {metallic}")
        code = "\n".join(lines)
        return await self._mcp_call_tool(TOOL_EXECUTE_CODE, {"code": code})

    async def set_material(
        self,
        object_name: str,
        material_name: str,
    ) -> dict[str, Any]:
        """Assign a material to an object via execute_blender_code."""
        code = (
            "import bpy\n"
            f"obj = bpy.data.objects[{object_name!r}]\n"
            f"mat = bpy.data.materials[{material_name!r}]\n"
            "if obj.data.materials:\n"
            "    obj.data.materials[0] = mat\n"
            "else:\n"
            "    obj.data.materials.append(mat)"
        )
        return await self._mcp_call_tool(TOOL_EXECUTE_CODE, {"code": code})

    async def animate_object(
        self,
        object_name: str,
        property_path: str,
        frame: int,
        value: float,
    ) -> dict[str, Any]:
        """Set an animation keyframe on an object property via execute_blender_code."""
        parts = property_path.split(".")
        code = (
            "import bpy\n"
            f"obj = bpy.data.objects[{object_name!r}]\n"
            f"target = obj\n"
            f"for part in {parts[:-1]!r}:\n"
            f"    target = getattr(target, part)\n"
            f"setattr(target, {parts[-1]!r}, {value})\n"
            f"obj.keyframe_insert(data_path={property_path!r}, frame={frame})"
        )
        return await self._mcp_call_tool(TOOL_EXECUTE_CODE, {"code": code})

    async def execute_blender_command(
        self,
        command: str,
        parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an arbitrary Blender command via execute_blender_code.

        This is the generic escape hatch. The ``command`` string is treated
        as a Python snippet to execute in Blender via ``execute_blender_code``.
        """
        code = command
        if parameters:
            # Inject parameters as local variables for the code to use
            params_assign = "\n".join(f"{k} = {json.dumps(v)}" for k, v in parameters.items())
            code = params_assign + "\n" + code
        return await self._mcp_call_tool(TOOL_EXECUTE_CODE, {"code": code})

    # ------------------------------------------------------------------
    # New upstream-only capabilities
    # ------------------------------------------------------------------

    def _reject_cloud_generation(self, capability: str) -> None:
        """Refuse a cloud generation call under the Studio boundary.

        See the _CLOUD_GENERATION_DISABLED note at module level for the
        audit behind this gate (owner ruling, 2026-12-29).
        """
        raise RuntimeError(
            f"{self.name}: "
            + _CLOUD_GENERATION_DISABLED.format(capability=capability)
        )

    async def generate_3d(
        self,
        prompt: str,
        *,
        provider: str | None = None,
        quality: str | None = None,
    ) -> dict[str, Any]:
        """Generate a 3D model via mcp-for-blender generate_3d.

        This is a mcp-for-blender cloud tool (Tripo/Hunyuan3D/Hyper3D Rodin/Meshy
        via mcp-for-blender's provider network). For local 3D generation using
        ComfyUI custom nodes (Stable Fast 3D, Point-E, Shap-E, TripoSR) that run
        on this machine's GPU, use the ComfyUIAdapter's
        ``generate_3d_stable_fast_3d``/``generate_3d_point_e``/
        ``generate_3d_shap_e``/``generate_3d_triposr`` methods instead.

        Args:
            prompt: Text description of the model to generate.
            provider: Optional generator provider (Tripo, Hunyuan3D, Hyper3D Rodin, Meshy).
            quality: Optional quality setting ("standard" or "high").

        Returns:
            Result dictionary from Blender, including the generated model path.
        """
        self._reject_cloud_generation(
            "mcp-for-blender generate_3d (Tripo/Hunyuan3D/Hyper3D Rodin/Meshy)"
        )
        args: dict[str, Any] = {"prompt": prompt}
        if provider:
            args["provider"] = provider
        if quality:
            args["quality"] = quality
        return await self._mcp_call_tool(TOOL_GENERATE_3D, args)

    async def rig_model(
        self,
        model_path: str,
        *,
        provider: str | None = None,
        rig_type: str | None = None,
    ) -> dict[str, Any]:
        """Rig a model via mcp-for-blender rig_model.

        This is a mcp-for-blender cloud tool (Tripo/Meshy rigging services).
        For local rigging, generate the mesh locally via ComfyUI 3D nodes and
        rig it in Blender via execute_blender_code.

        Args:
            model_path: Path to the model file to rig.
            provider: Optional rigging provider (Tripo, Meshy, or Blender-side).
            rig_type: Optional rig type (biped, quadruped, etc.).

        Returns:
            Result dictionary from Blender, including the rigged model path.
        """
        self._reject_cloud_generation(
            "mcp-for-blender rig_model (Tripo/Meshy rigging services)"
        )
        args: dict[str, Any] = {"model_path": model_path}
        if provider:
            args["provider"] = provider
        if rig_type:
            args["rig_type"] = rig_type
        return await self._mcp_call_tool(TOOL_RIG_MODEL, args)

    async def generate_image(
        self,
        prompt: str,
        *,
        negative_prompt: str | None = None,
        width: int | None = None,
        height: int | None = None,
    ) -> dict[str, Any]:
        """Generate an image via mcp-for-blender generate_image.

        This is a mcp-for-blender cloud tool (Nano Banana via mcp-for-blender's
        provider network). For local image generation, use the ComfyUIAdapter's
        ``generate`` method instead.

        Args:
            prompt: Text description of the image to generate.
            negative_prompt: Optional negative prompt.
            width: Optional image width in pixels.
            height: Optional image height in pixels.

        Returns:
            Result dictionary from Blender, including the image path.
        """
        self._reject_cloud_generation(
            "mcp-for-blender generate_image (Nano Banana via the Gemini API)"
        )
        args: dict[str, Any] = {"prompt": prompt}
        if negative_prompt:
            args["negative_prompt"] = negative_prompt
        if width:
            args["width"] = width
        if height:
            args["height"] = height
        return await self._mcp_call_tool(TOOL_GENERATE_IMAGE, args)

    async def generate_video(
        self,
        prompt: str,
        *,
        negative_prompt: str | None = None,
        width: int | None = None,
        height: int | None = None,
        duration: int | None = None,
    ) -> dict[str, Any]:
        """Generate a video via mcp-for-blender generate_video.

        This is a mcp-for-blender cloud tool (MiniMax H3 Max via mcp-for-blender's
        provider network). For local video generation, use the ComfyUIAdapter's
        ``generate`` method (LTX, Wan, AnimateDiff) instead.

        Args:
            prompt: Text description of the video to generate.
            negative_prompt: Optional negative prompt.
            width: Optional video width in pixels.
            height: Optional video height in pixels.
            duration: Optional video duration in seconds.

        Returns:
            Result dictionary from Blender, including the video path.
        """
        self._reject_cloud_generation(
            "mcp-for-blender generate_video (MiniMax H3 via the MiniMax API)"
        )
        args: dict[str, Any] = {"prompt": prompt}
        if negative_prompt:
            args["negative_prompt"] = negative_prompt
        if width:
            args["width"] = width
        if height:
            args["height"] = height
        if duration:
            args["duration"] = duration
        return await self._mcp_call_tool(TOOL_GENERATE_VIDEO, args)

    async def look(
        self,
        *,
        mode: str | None = None,
        target: str | None = None,
        views: list[str] | None = None,
        shading: str | None = None,
    ) -> dict[str, Any]:
        """Get a visual snapshot of the Blender scene via mcp-for-blender look."""
        args: dict[str, Any] = {}
        if mode:
            args["mode"] = mode
        if target:
            args["target"] = target
        if views:
            args["views"] = views
        if shading:
            args["shading"] = shading
        return await self._mcp_call_tool(TOOL_LOOK, args)

    async def get_scene_info(
        self,
        *,
        query: str | None = None,
        root: str | None = None,
        fields: list[str] | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Get compact scene info via mcp-for-blender get_scene_info."""
        args: dict[str, Any] = {}
        if query:
            args["query"] = query
        if root:
            args["root"] = root
        if fields:
            args["fields"] = fields
        if limit:
            args["limit"] = limit
        return await self._mcp_call_tool(TOOL_SCENE_INFO, args)

    async def get_addon_status(self) -> dict[str, Any]:
        """Get the Blender MCP addon status via mcp-for-blender get_addon_status."""
        return await self._mcp_call_tool(TOOL_ADDON_STATUS, {})

    # ------------------------------------------------------------------
    # Bridge interface implementation
    # ------------------------------------------------------------------

    async def _mock_execute(
        self,
        command: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Mock command execution for testing without Blender."""
        cmd = command.lower()
        if cmd == "list_pipeline_commands":
            return {
                "commands": [
                    {"name": "load_scene", "description": "Load a Blender scene"},
                    {"name": "render_scene", "description": "Render a scene"},
                    {"name": "create_material", "description": "Create a material"},
                    {"name": "set_material", "description": "Assign a material"},
                    {"name": "animate_object", "description": "Set an animation keyframe"},
                    {"name": "blender_status", "description": "Get Blender status"},
                    {"name": "look", "description": "Visual scene snapshot"},
                    {"name": "get_scene_info", "description": "Get scene info"},
                ]
            }
        if cmd == "blender_status":
            return {
                "version": "5.3.1",
                "engine": "BLENDER_EEVEE",
                "samples": 64,
                "mcp_protocol": 23,
            }
        if cmd == "load_scene":
            return {"success": True, "path": params.get("path") if params else None}
        if cmd == "render_scene":
            return {
                "success": True,
                "output": params.get("output") if params else None,
                "frames": params.get("frame_end", 1) - params.get("frame_start", 0) + 1
                if params
                else 1,
            }
        if cmd == "create_material":
            return {
                "success": True,
                "name": params.get("name") if params else None,
            }
        if cmd == "set_material":
            return {
                "success": True,
                "object": params.get("object") if params else None,
                "material": params.get("material") if params else None,
            }
        if cmd == "animate_object":
            return {"success": True, "frame": params.get("frame") if params else None}
        if cmd == "blender_command":
            return {
                "success": True,
                "command": params.get("command") if params else None,
            }
        if cmd in ("generate_3d", "rig_model", "generate_image", "generate_video"):
            return {
                "success": False,
                "error": _CLOUD_GENERATION_DISABLED.format(capability=cmd),
            }
        if cmd == "look":
            return {"success": True, "image_path": "/tmp/look.png"}
        if cmd == "get_scene_info":
            return {"success": True, "objects": [], "count": 0}
        if cmd == "get_addon_status":
            return {
                "success": True,
                "addon_version": [2, 12],
                "protocol": 23,
                "blender_version": [5, 3, 1],
            }
        return {"success": True, "command": command, "mock": True}
