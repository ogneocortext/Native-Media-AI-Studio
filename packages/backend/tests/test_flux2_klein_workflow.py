"""Tests for FLUX.2 Klein GGUF routing and workflow (T-PLT-163).

Klein shares the "flux" substring with FLUX.1 but needs the Flux2 graph:
UnetLoaderGGUF + CLIPLoader(type=flux2) + flux2-vae + EmptyFlux2LatentImage
sampled through KSamplerSelect/Flux2Scheduler/CFGGuider/SamplerCustomAdvanced.
The distilled variant (no "base" in the name) hardwires cfg=1 with a
zeroed negative and clamps steps, matching the official template.
"""

import pytest

from app.adapters.comfyui import ComfyUIAdapter
from app.adapters.comfyui_models import _gguf_image_family

KLEIN = "flux-2-klein-4b-Q4_K_M.gguf"


def _adapter() -> ComfyUIAdapter:
    return ComfyUIAdapter(mock_mode=True)


def _by_type(nodes: dict, class_type: str) -> dict:
    return next(n for n in nodes.values() if n["class_type"] == class_type)


def _build(
    ckpt_name: str,
    steps: int = 20,
    cfg: float = 5.0,
    width: int = 768,
    height: int = 512,
    **kw,
):
    adapter = _adapter()
    return adapter._build_workflow(
        "a cat",
        "blurry",
        steps,
        cfg,
        width,
        height,
        42,
        "euler",
        ckpt_name=ckpt_name,
        **kw,
    )["prompt"]


class TestFamilyRouting:
    @pytest.mark.parametrize(
        "name,expected",
        [
            (KLEIN, "flux2_klein"),
            ("flux-2-klein-base-4b-Q4_K_M.gguf", "flux2_klein"),
            ("flux1-dev-Q4_0.gguf", "flux"),
            ("flux1-schnell-Q4_0.gguf", "flux"),
            ("sd3.5_large_turbo-Q4_0.gguf", "sd3"),
        ],
    )
    def test_family(self, name, expected):
        assert _gguf_image_family(name) == expected

    def test_non_klein_flux2_rejected(self):
        with pytest.raises(ValueError, match="only FLUX.2 Klein"):
            _gguf_image_family("flux2-dev-Q4_0.gguf")


class TestDistilledGraph:
    def test_flux2_node_set(self):
        nodes = _build(KLEIN)
        types = {n["class_type"] for n in nodes.values()}
        assert {
            "UnetLoaderGGUF",
            "CLIPLoader",
            "VAELoader",
            "EmptyFlux2LatentImage",
            "KSamplerSelect",
            "Flux2Scheduler",
            "CFGGuider",
            "RandomNoise",
            "SamplerCustomAdvanced",
            "VAEDecode",
            "SaveImage",
        } <= types
        # FLUX.1-only nodes must not appear.
        assert "KSampler" not in types
        assert "FluxGuidance" not in types
        assert "DualCLIPLoaderGGUF" not in types

    def test_clip_loader_is_flux2_with_klein_te(self):
        nodes = _build(KLEIN)
        clip = _by_type(nodes, "CLIPLoader")
        assert clip["inputs"]["type"] == "flux2"
        assert "qwen" in clip["inputs"]["clip_name"]

    def test_vae_is_flux2(self):
        nodes = _build(KLEIN)
        vae = _by_type(nodes, "VAELoader")
        assert vae["inputs"]["vae_name"] == "flux2-vae.safetensors"

    def test_distilled_cfg1_and_zeroed_negative(self):
        nodes = _build(KLEIN, cfg=7.0)
        guider = _by_type(nodes, "CFGGuider")
        assert guider["inputs"]["cfg"] == 1.0
        zero = _by_type(nodes, "ConditioningZeroOut")
        assert guider["inputs"]["negative"] == [next(k for k, n in nodes.items() if n is zero), 0]

    def test_distilled_steps_clamped(self):
        nodes = _build(KLEIN, steps=50)
        sched = _by_type(nodes, "Flux2Scheduler")
        assert sched["inputs"]["steps"] == 8

    def test_dims_snapped_to_16(self):
        # 328 is not a multiple of 16 (the 21:9 preset size); the builder
        # must floor it so EmptyFlux2LatentImage and Flux2Scheduler agree.
        nodes = _build(KLEIN, width=768, height=328)
        latent = _by_type(nodes, "EmptyFlux2LatentImage")
        assert latent["inputs"]["height"] == 320
        sched = _by_type(nodes, "Flux2Scheduler")
        assert sched["inputs"]["height"] == 320

    def test_sampler_flows_to_ksamplerselect(self):
        nodes = _build(KLEIN)
        sel = _by_type(nodes, "KSamplerSelect")
        assert sel["inputs"]["sampler_name"] == "euler"
        adv = _by_type(nodes, "SamplerCustomAdvanced")
        sel_id = next(k for k, n in nodes.items() if n is sel)
        assert adv["inputs"]["sampler"] == [sel_id, 0]


class TestBaseGraph:
    def test_base_keeps_cfg_and_negative(self):
        nodes = _build("flux-2-klein-base-4b-Q4_K_M.gguf", cfg=5.0)
        guider = _by_type(nodes, "CFGGuider")
        assert guider["inputs"]["cfg"] == 5.0
        # Negative prompt feeds the guider directly; no zero-out node.
        assert not any(n["class_type"] == "ConditioningZeroOut" for n in nodes.values())
        encodes = [n for n in nodes.values() if n["class_type"] == "CLIPTextEncode"]
        neg_encode = next(n for n in encodes if n["inputs"]["text"] == "blurry")
        neg_id = next(k for k, n in nodes.items() if n is neg_encode)
        assert guider["inputs"]["negative"] == [neg_id, 0]

    def test_base_steps_not_clamped(self):
        nodes = _build("flux-2-klein-base-4b-Q4_K_M.gguf", steps=50)
        sched = _by_type(nodes, "Flux2Scheduler")
        assert sched["inputs"]["steps"] == 50


class TestLora:
    def test_lora_patches_unet_and_clip(self):
        nodes = _adapter()._build_workflow(
            "a cat",
            "",
            4,
            1.0,
            512,
            512,
            42,
            "euler",
            ckpt_name=KLEIN,
            lora_name="icon2.safetensors",
            lora_strength=0.7,
        )["prompt"]
        lora = _by_type(nodes, "LoraLoader")
        assert lora["inputs"]["model"] == ["1", 0]
        assert lora["inputs"]["clip"] == ["2", 0]
        lora_id = next(k for k, n in nodes.items() if n is lora)
        guider = _by_type(nodes, "CFGGuider")
        assert guider["inputs"]["model"] == [lora_id, 0]
        encodes = [n for n in nodes.values() if n["class_type"] == "CLIPTextEncode"]
        assert all(n["inputs"]["clip"] == [lora_id, 1] for n in encodes)
