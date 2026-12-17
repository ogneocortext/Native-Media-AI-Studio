"""Tests for checkpoint filtering and AnimateDiff checkpoint validation.

Covers the hardening added during the ComfyUI model audit:
- ``is_image_checkpoint`` keyword filter (single source of truth shared by
  the adapter auto-select, the /comfyui/checkpoints listing, and the
  generate endpoint validation)
- ``_generate_video`` rejecting non-SD1.5 checkpoints on the AnimateDiff
  path with an actionable ValueError instead of an opaque ComfyUI failure
- gen3d ``REQUIRED_NODES`` covering every ComfyUI-backed 3D backend
"""

import asyncio

import pytest

from app.adapters.comfyui import (
    ComfyUIAdapter,
    is_image_checkpoint,
    is_txt2img_checkpoint,
)


class TestIsImageCheckpoint:
    @pytest.mark.parametrize(
        "name",
        [
            "v1-5-pruned-emaonly.safetensors",
            "sd_xl_base_1.0.safetensors",
            "realisticVision_v60.safetensors",
        ],
    )
    def test_accepts_sd_family(self, name: str):
        assert is_image_checkpoint(name)

    @pytest.mark.parametrize(
        "name",
        [
            "kandinsky5lite_i2v_5s.safetensors",  # video i2v, not SD
            "hunyuan3d-dit-v2-mini.safetensors",  # 3D diffusion
            "triposr.ckpt",  # 3D reconstruction
            "stable-fast-3d.safetensors",  # 3D reconstruction
            "wan2.2_ti2v_5B_gguf_q4.gguf",  # video model
            "animatediff_motion.safetensors",  # motion module
        ],
    )
    def test_rejects_non_sd(self, name: str):
        assert not is_image_checkpoint(name)

    def test_keywords_cover_historical_junk(self):
        # The exact placeholder filenames found in the audit must be caught.
        for junk in ("triposr.safetensors", "stable-fast-3d.safetensors"):
            assert not is_image_checkpoint(junk)


class TestIsTxt2imgCheckpoint:
    """SD1.5 checkpoints stay valid for AnimateDiff but are excluded from
    general txt2img selection (heavy prompt drift -- model sweep 2026-12)."""

    @pytest.mark.parametrize(
        "name",
        [
            "animagine-xl-4.0.safetensors",
            "sd_xl_base_1.0.safetensors",
            "realisticVision_v60.safetensors",
        ],
    )
    def test_accepts_txt2img_models(self, name: str):
        assert is_txt2img_checkpoint(name)

    @pytest.mark.parametrize(
        "name",
        [
            "v1-5-pruned-emaonly.safetensors",  # AnimateDiff base only
            "v1-5-pruned-emaonly.ckpt",
            "sd_v1-5.ckpt",
        ],
    )
    def test_rejects_animatediff_base(self, name: str):
        # Still an SD-family checkpoint for the AnimateDiff validator...
        assert is_image_checkpoint(name)
        # ...but never offered for general image generation.
        assert not is_txt2img_checkpoint(name)

    def test_rejects_non_sd(self):
        assert not is_txt2img_checkpoint("kandinsky5lite_i2v_5s.safetensors")

    @pytest.mark.parametrize(
        "name",
        [
            "flux1-schnell-Q4_0.gguf",
            "flux1-dev-Q4_0.gguf",
            "sd3.5_large_turbo-Q4_0.gguf",
        ],
    )
    def test_accepts_gguf_image_models(self, name: str):
        # GGUF UNet image weights are valid txt2img selections; they route
        # through UnetLoaderGGUF, not CheckpointLoaderSimple.
        assert is_txt2img_checkpoint(name)

    def test_rejects_video_gguf(self):
        assert not is_txt2img_checkpoint("wan2.2-ti2v-5b-q4_k_m.gguf")


class TestBuildWorkflowCheckpointSelection:
    """The image picker sends ckpt_name; the workflow must honor it.

    Regression: _build_workflow previously ignored ckpt_name entirely and
    always used _get_available_checkpoint() (animagine-xl-4.0), so selecting
    Illustrious-XL-v2.0 in the UI silently generated with Animagine.
    """

    def _adapter(self) -> ComfyUIAdapter:
        return ComfyUIAdapter(mock_mode=True)

    def test_safetensors_ckpt_name_reaches_checkpoint_loader(self):
        adapter = self._adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            20,
            6.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="Illustrious-XL-v2.0.safetensors",
        )
        node4 = wf["prompt"]["4"]
        assert node4["class_type"] == "CheckpointLoaderSimple"
        assert node4["inputs"]["ckpt_name"] == "Illustrious-XL-v2.0.safetensors"

    def test_flux_gguf_routes_to_unet_loader(self):
        adapter = self._adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            4,
            1.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="flux1-schnell-Q4_0.gguf",
        )
        nodes = wf["prompt"]
        unet = next(n for n in nodes.values() if n["class_type"] == "UnetLoaderGGUF")
        assert unet["inputs"]["unet_name"] == "flux1-schnell-Q4_0.gguf"
        clip = next(n for n in nodes.values() if n["class_type"] == "DualCLIPLoaderGGUF")
        assert clip["inputs"]["type"] == "flux"
        # schnell is guidance-distilled: no FluxGuidance node, cfg pinned to 1
        assert not any(n["class_type"] == "FluxGuidance" for n in nodes.values())
        ksampler = next(n for n in nodes.values() if n["class_type"] == "KSampler")
        assert ksampler["inputs"]["cfg"] == 1.0

    def test_flux_dev_gets_guidance_node(self):
        adapter = self._adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            20,
            1.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="flux1-dev-Q4_0.gguf",
        )
        guidance = next(n for n in wf["prompt"].values() if n["class_type"] == "FluxGuidance")
        assert guidance["inputs"]["guidance"] == 3.5

    def test_sd35_gguf_routes_to_triple_clip_loader(self):
        adapter = self._adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            8,
            4.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="sd3.5_large_turbo-Q4_0.gguf",
        )
        nodes = wf["prompt"]
        assert any(n["class_type"] == "UnetLoaderGGUF" for n in nodes.values())
        clip = next(n for n in nodes.values() if n["class_type"] == "TripleCLIPLoaderGGUF")
        assert set(clip["inputs"]) == {"clip_name1", "clip_name2", "clip_name3"}
        vae = next(n for n in nodes.values() if n["class_type"] == "VAELoader")
        assert vae["inputs"]["vae_name"] == "sd3_vae.safetensors"

    def test_schnell_steps_clamped_for_distilled_model(self):
        adapter = self._adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            30,
            6.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="flux1-schnell-Q4_0.gguf",
        )
        ksampler = next(n for n in wf["prompt"].values() if n["class_type"] == "KSampler")
        assert ksampler["inputs"]["steps"] == 8

    def test_sd35_turbo_cfg_and_steps_clamped(self):
        adapter = self._adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            30,
            6.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="sd3.5_large_turbo-Q4_0.gguf",
        )
        ksampler = next(n for n in wf["prompt"].values() if n["class_type"] == "KSampler")
        assert ksampler["inputs"]["steps"] == 8
        assert ksampler["inputs"]["cfg"] == 2.0


class TestAnimateDiffCheckpointValidation:
    def _adapter(self) -> ComfyUIAdapter:
        return ComfyUIAdapter(mock_mode=True)

    def test_rejects_kandinsky_on_animatediff_path(self):
        adapter = self._adapter()
        with pytest.raises(ValueError, match="not an SD1.5-family"):
            asyncio.run(
                adapter._generate_video(
                    {
                        "prompt": "test",
                        "num_frames": 16,
                        "ckpt_name": "kandinsky5lite_i2v_5s.safetensors",
                    }
                )
            )

    def test_rejects_triposr_on_animatediff_path(self):
        adapter = self._adapter()
        with pytest.raises(ValueError, match="not an SD1.5-family"):
            asyncio.run(
                adapter._generate_video(
                    {
                        "prompt": "test",
                        "num_frames": 16,
                        "ckpt_name": "triposr.ckpt",
                    }
                )
            )


class TestGen3dRequiredNodes:
    def test_every_comfyui_backend_has_required_nodes(self):
        from app.services.gen3d.gen3d_service import MODEL_BACKENDS, REQUIRED_NODES

        # point_e / shap_e run via ComfyUI custom nodes; hunyuan3d_2gp_external
        # is a standalone app and is intentionally not in MODEL_BACKENDS.
        for backend in MODEL_BACKENDS:
            assert backend in REQUIRED_NODES, f"{backend} missing REQUIRED_NODES entry"
            assert REQUIRED_NODES[backend], f"{backend} has empty REQUIRED_NODES"

    def test_hunyuan_backends_require_kijai_wrapper_nodes(self):
        from app.services.gen3d.gen3d_service import REQUIRED_NODES

        for backend in ("hunyuan3d_2mini", "hunyuan3d_2mv"):
            assert "Hy3DModelLoader" in REQUIRED_NODES[backend]
        # 2mv runs the multi-view node (front/left/right/back inputs); the
        # single-view variants use Hy3DGenerateMesh.
        assert "Hy3DGenerateMesh" in REQUIRED_NODES["hunyuan3d_2mini"]
        assert "Hy3DGenerateMeshMultiView" in REQUIRED_NODES["hunyuan3d_2mv"]
