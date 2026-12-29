"""
Blender service layer.

Provides high-level business logic for Blender integration. All Blender
operations go through the ``BlenderAdapter`` adapter -- this service layer
contains no Blender-specific protocol details, only business logic.

Dependency direction: api -> services -> adapters. This module imports
only from app.adapters.blender_adapter. It never imports from app.api.
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters.blender_adapter import BlenderAdapter

logger = logging.getLogger(__name__)


class BlenderService:
    """
    Service for Blender integration via the Blender MCP bridge.

    This service owns the business logic for Blender operations:
    scene loading, material creation, animation, and rendering.
    All communication with Blender goes through the ``BlenderAdapter``,
    which handles the MCP protocol and subprocess lifecycle.

    If Blender's MCP protocol changes, only ``BlenderAdapter`` needs
    updating -- this service layer and all API endpoints remain unchanged.
    """

    def __init__(self, adapter: BlenderAdapter | None = None):
        """
        Initialize the Blender service.

        Args:
            adapter: Optional BlenderAdapter instance. If not provided,
                a new one is created (mock mode based on environment).
        """
        self._adapter = adapter or BlenderAdapter()
        self._started = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the Blender MCP bridge subprocess."""
        if self._started:
            return
        await self._adapter.start()
        self._started = True
        logger.info("Blender service started")

    async def stop(self) -> None:
        """Stop the Blender MCP bridge subprocess."""
        if not self._started:
            return
        await self._adapter.stop()
        self._started = False
        logger.info("Blender service stopped")

    async def restart(self) -> None:
        """Restart the Blender MCP bridge subprocess."""
        await self._adapter.restart()

    async def close(self) -> None:
        """Close the adapter and release resources."""
        await self.stop()

    @property
    def is_started(self) -> bool:
        """Return True if the service has been started."""
        return self._started

    @property
    def adapter(self) -> BlenderAdapter:
        """Return the underlying Blender adapter."""
        return self._adapter

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    async def health_check(self) -> bool:
        """Check if Blender and the MCP bridge are reachable."""
        return await self._adapter.health_check()

    # ------------------------------------------------------------------
    # Scene management
    # ------------------------------------------------------------------

    async def load_scene(self, path: str) -> dict[str, Any]:
        """Load a Blender scene file.

        Args:
            path: Path to the .blend file.

        Returns:
            Result dictionary from Blender.
        """
        logger.info("Blender service: Loading scene %s", path)
        return await self._adapter.load_scene(path)

    async def get_blender_status(self) -> dict[str, Any]:
        """Get Blender status (version, render engine, etc.)."""
        return await self._adapter.blender_status()

    # ------------------------------------------------------------------
    # Materials
    # ------------------------------------------------------------------

    async def create_material(
        self,
        name: str,
        color: str | None = None,
        roughness: float | None = None,
        metallic: float | None = None,
    ) -> dict[str, Any]:
        """Create a Blender material.

        Args:
            name: Material name.
            color: Optional base color (hex string).
            roughness: Optional roughness value (0-1).
            metallic: Optional metallic value (0-1).

        Returns:
            Result dictionary from Blender.
        """
        logger.info("Blender service: Creating material %s", name)
        return await self._adapter.create_material(
            name=name,
            color=color,
            roughness=roughness,
            metallic=metallic,
        )

    async def assign_material(
        self,
        object_name: str,
        material_name: str,
    ) -> dict[str, Any]:
        """Assign a material to an object.

        Args:
            object_name: Name of the target object.
            material_name: Name of the material to assign.

        Returns:
            Result dictionary from Blender.
        """
        logger.info("Blender service: Assigning %s to %s", material_name, object_name)
        return await self._adapter.set_material(object_name, material_name)

    # ------------------------------------------------------------------
    # Animation
    # ------------------------------------------------------------------

    async def animate_object(
        self,
        object_name: str,
        property_path: str,
        frame: int,
        value: float,
    ) -> dict[str, Any]:
        """Set an animation keyframe on an object property.

        Args:
            object_name: Name of the target object.
            property_path: Blender data path (e.g. "location.x").
            frame: Frame number for the keyframe.
            value: Property value at the keyframe.

        Returns:
            Result dictionary from Blender.
        """
        logger.info(
            "Blender service: Animating %s.%s at frame %d",
            object_name,
            property_path,
            frame,
        )
        return await self._adapter.animate_object(
            object_name=object_name,
            property_path=property_path,
            frame=frame,
            value=value,
        )

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    async def render_scene(
        self,
        scene: str | None = None,
        output: str | None = None,
        frame_start: int | None = None,
        frame_end: int | None = None,
        engine: str | None = None,
        samples: int | None = None,
    ) -> dict[str, Any]:
        """Render a Blender scene.

        Args:
            scene: Scene name to render.
            output: Output file path.
            frame_start: Optional start frame.
            frame_end: Optional end frame.
            engine: Render engine (BLENDER_EEVEE, BLENDER_WORKBENCH, CYCLES).
            samples: Optional render samples.

        Returns:
            Result dictionary from Blender.
        """
        logger.info(
            "Blender service: Rendering scene %s to %s",
            scene or "active",
            output or "default",
        )
        return await self._adapter.render_scene(
            scene=scene,
            output=output,
            frame_start=frame_start,
            frame_end=frame_end,
            engine=engine,
            samples=samples,
        )

    async def render_audio_visualization(
        self,
        audio_path: str,
        output_path: str,
        scene_path: str | None = None,
        bpm: float | None = None,
    ) -> dict[str, Any]:
        """Render an audio-reactive visualization using Blender.

        Loads or creates a scene, creates an audio-reactive material,
        and renders the animation synced to the audio.

        Args:
            audio_path: Path to the audio file.
            output_path: Output video file path.
            scene_path: Optional Blender scene path.
            bpm: Optional detected BPM for beat synchronization.

        Returns:
            Result dictionary from Blender.
        """
        logger.info(
            "Blender service: Rendering audio visualization %s -> %s",
            audio_path,
            output_path,
        )

        # Load or create the scene
        if scene_path:
            await self.load_scene(scene_path)

        # Create an audio-reactive material
        await self.create_material(
            name="AudioReactive",
            color="#00ffff",
            roughness=0.3,
            metallic=0.7,
        )

        # Ensure a target object exists for animation
        await self._ensure_audio_object()

        # Assign the material to the object
        await self.assign_material(object_name="AudioObject", material_name="AudioReactive")

        # Batch all keyframes into a single MCP round-trip for efficiency
        frame_start = 0
        frame_end = int((bpm or 120) * 2)  # 2 frames per beat at 24 fps
        code_lines = ["import bpy", 'obj = bpy.data.objects["AudioObject"]']
        for frame in range(frame_start, frame_end + 1):
            value = 0.5 + 0.5 * ((frame % 24) / 24.0)  # Simple pulse
            code_lines.extend(
                (
                    f"obj.scale = ({value:.6f}, {value:.6f}, {value:.6f})",
                    f'obj.keyframe_insert(data_path="scale", frame={frame})',
                )
            )
        code = "\n".join(code_lines)
        await self.execute_command(code)

        # Render the animation
        return await self.render_scene(
            scene=scene_path,
            output=output_path,
            frame_start=frame_start,
            frame_end=frame_end,
            engine="CYCLES",
            samples=128,
        )

    async def _ensure_audio_object(self) -> None:
        """Ensure an ``AudioObject`` exists for audio-reactive animation."""
        # Check if the object already exists via scene info
        result = await self.execute_command(
            "obj = bpy.data.objects.get('AudioObject'); print('EXISTS' if obj else 'MISSING')"
        )
        output = str(result)
        if "MISSING" in output:
            await self.execute_command(
                "import bpy\n"
                "bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))\n"
                "bpy.context.active_object.name = 'AudioObject'"
            )

    # ------------------------------------------------------------------
    # Generic escape hatch
    # ------------------------------------------------------------------

    async def execute_command(
        self,
        command: str,
        parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an arbitrary Blender pipeline command.

        This is the escape hatch for any Blender command not covered by
        the convenience methods above.

        Args:
            command: Blender command name.
            parameters: Command parameters.

        Returns:
            Result dictionary from Blender.
        """
        return await self._adapter.execute_blender_command(command, parameters)

    # ------------------------------------------------------------------
    # New upstream mcp-for-blender capabilities (2.4.0+)
    # ------------------------------------------------------------------

    async def generate_3d(
        self,
        prompt: str,
        *,
        provider: str | None = None,
        quality: str | None = None,
    ) -> dict[str, Any]:
        """Generate a 3D model via mcp-for-blender ``generate_3d``.

        Args:
            prompt: Text description of the model to generate.
            provider: Optional generator provider (Tripo, Hunyuan3D, Hyper3D Rodin, Meshy).
            quality: Optional quality setting ("standard" or "high").

        Returns:
            Result dictionary from Blender, including the generated model path.
        """
        logger.info("Blender service: Generating 3D model: %s", prompt)
        return await self._adapter.generate_3d(prompt=prompt, provider=provider, quality=quality)

    async def rig_model(
        self,
        model_path: str,
        *,
        provider: str | None = None,
        rig_type: str | None = None,
    ) -> dict[str, Any]:
        """Rig a model with skeleton and skin weights via ``rig_model``.

        Args:
            model_path: Path to the model file to rig.
            provider: Optional rigging provider (Tripo, Meshy, or Blender-side).
            rig_type: Optional rig type (biped, quadruped, etc.).

        Returns:
            Result dictionary from Blender, including the rigged model path.
        """
        logger.info("Blender service: Rigging model: %s", model_path)
        return await self._adapter.rig_model(
            model_path=model_path, provider=provider, rig_type=rig_type
        )

    async def generate_image(
        self,
        prompt: str,
        *,
        negative_prompt: str | None = None,
        width: int | None = None,
        height: int | None = None,
    ) -> dict[str, Any]:
        """Generate an image via mcp-for-blender ``generate_image`` (Nano Banana).

        Args:
            prompt: Text description of the image to generate.
            negative_prompt: Optional negative prompt.
            width: Optional image width in pixels.
            height: Optional image height in pixels.

        Returns:
            Result dictionary from Blender, including the image path.
        """
        logger.info("Blender service: Generating image: %s", prompt)
        return await self._adapter.generate_image(
            prompt=prompt,
            negative_prompt=negative_prompt,
            width=width,
            height=height,
        )

    async def generate_video(
        self,
        prompt: str,
        *,
        negative_prompt: str | None = None,
        width: int | None = None,
        height: int | None = None,
        duration: int | None = None,
    ) -> dict[str, Any]:
        """Generate a video via mcp-for-blender ``generate_video`` (MiniMax H3 Max).

        Args:
            prompt: Text description of the video to generate.
            negative_prompt: Optional negative prompt.
            width: Optional video width in pixels.
            height: Optional video height in pixels.
            duration: Optional video duration in seconds.

        Returns:
            Result dictionary from Blender, including the video path.
        """
        logger.info("Blender service: Generating video: %s", prompt)
        return await self._adapter.generate_video(
            prompt=prompt,
            negative_prompt=negative_prompt,
            width=width,
            height=height,
            duration=duration,
        )

    async def look(
        self,
        *,
        mode: str | None = None,
        target: str | None = None,
        views: list[str] | None = None,
        shading: str | None = None,
    ) -> dict[str, Any]:
        """Get a visual snapshot of the Blender scene via ``look``.

        Args:
            mode: View mode ("viewport", "camera", "angles", "frames").
            target: Optional object names to frame.
            views: Optional list of view angles.
            shading: Optional shading mode ("rendered", "material", "solid", "wireframe", "xray").

        Returns:
            Result dictionary from Blender, including the snapshot image path.
        """
        logger.info("Blender service: Taking scene snapshot")
        return await self._adapter.look(mode=mode, target=target, views=views, shading=shading)

    async def get_scene_info(
        self,
        *,
        query: str | None = None,
        root: str | None = None,
        fields: list[str] | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Get compact scene info via mcp-for-blender ``get_scene_info``.

        Args:
            query: Optional name filter across all objects.
            root: Optional object whose hierarchy to list.
            fields: Optional fields to show per object.
            limit: Maximum object lines.

        Returns:
            Result dictionary from Blender with scene object details.
        """
        logger.info("Blender service: Getting scene info")
        return await self._adapter.get_scene_info(
            query=query, root=root, fields=fields, limit=limit
        )
