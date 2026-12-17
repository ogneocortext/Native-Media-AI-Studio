"""Tests for optional LoRA wiring in the image workflow builders (T-PLT-153).

One LoRA (name + strength) threads from ImageGenerationRequest through the
adapter into _build_workflow. The load-bearing invariant: an empty
lora_name produces a graph identical to the pre-LoRA builders, on every
family (safetensors, Flux GGUF, SD3.5 GGUF).
"""

import pytest
from pydantic import ValidationError

from app.adapters.comfyui import ComfyUIAdapter
from app.models.generation import ImageGenerationRequest

LORA = "vector_illustration.safetensors"


def _adapter() -> ComfyUIAdapter:
    return ComfyUIAdapter(mock_mode=True)


def _by_type(nodes: dict, class_type: str) -> dict:
    return next(n for n in nodes.values() if n["class_type"] == class_type)


class TestNoLoraGraphUnchanged:
    """Empty lora_name = byte-identical graph (the regression test)."""

    @pytest.mark.parametrize(
        "ckpt_name",
        [
            "Illustrious-XL-v2.0.safetensors",
            "flux1-schnell-Q4_0.gguf",
            "flux1-dev-Q4_0.gguf",
            "sd3.5_large_turbo-Q4_0.gguf",
        ],
    )
    def test_no_lora_loader_node(self, ckpt_name: str):
        adapter = _adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            20,
            6.0,
            768,
            512,
            42,
            "euler",
            ckpt_name=ckpt_name,
        )
        assert not any(n["class_type"] == "LoraLoader" for n in wf["prompt"].values())

    @pytest.mark.parametrize(
        "ckpt_name",
        [
            "Illustrious-XL-v2.0.safetensors",
            "flux1-schnell-Q4_0.gguf",
            "sd3.5_large_turbo-Q4_0.gguf",
        ],
    )
    def test_explicit_empty_matches_default(self, ckpt_name: str):
        adapter = _adapter()
        default = adapter._build_workflow(
            "a cat",
            "",
            20,
            6.0,
            768,
            512,
            42,
            "euler",
            ckpt_name=ckpt_name,
        )
        explicit = adapter._build_workflow(
            "a cat",
            "",
            20,
            6.0,
            768,
            512,
            42,
            "euler",
            ckpt_name=ckpt_name,
            lora_name="",
            lora_strength=1.0,
        )
        assert default == explicit


class TestSafetensorsLora:
    def test_lora_loader_wired_model_and_clip_vae_untouched(self):
        adapter = _adapter()
        wf = adapter._build_workflow(
            "a cat",
            "blurry",
            20,
            6.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="Illustrious-XL-v2.0.safetensors",
            lora_name=LORA,
            lora_strength=0.8,
        )
        nodes = wf["prompt"]
        lora = _by_type(nodes, "LoraLoader")
        assert lora["inputs"]["model"] == ["4", 0]
        assert lora["inputs"]["clip"] == ["4", 1]
        assert lora["inputs"]["lora_name"] == LORA
        assert lora["inputs"]["strength_model"] == 0.8
        assert lora["inputs"]["strength_clip"] == 0.8
        lora_id = next(k for k, n in nodes.items() if n is lora)
        ksampler = _by_type(nodes, "KSampler")
        assert ksampler["inputs"]["model"] == [lora_id, 0]
        encodes = [n for n in nodes.values() if n["class_type"] == "CLIPTextEncode"]
        assert len(encodes) == 2
        assert all(n["inputs"]["clip"] == [lora_id, 1] for n in encodes)
        vae_decode = _by_type(nodes, "VAEDecode")
        assert vae_decode["inputs"]["vae"] == ["4", 2]


class TestFluxGgufLora:
    def test_lora_loader_wired_unet_and_dual_clip(self):
        adapter = _adapter()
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
            lora_name=LORA,
            lora_strength=0.7,
        )
        nodes = wf["prompt"]
        lora = _by_type(nodes, "LoraLoader")
        assert lora["inputs"]["model"] == ["1", 0]
        assert lora["inputs"]["clip"] == ["2", 0]
        assert lora["inputs"]["strength_model"] == 0.7
        assert lora["inputs"]["strength_clip"] == 0.7
        lora_id = next(k for k, n in nodes.items() if n is lora)
        ksampler = _by_type(nodes, "KSampler")
        assert ksampler["inputs"]["model"] == [lora_id, 0]
        encodes = [n for n in nodes.values() if n["class_type"] == "CLIPTextEncode"]
        assert all(n["inputs"]["clip"] == [lora_id, 1] for n in encodes)
        # Guidance still wraps the (patched-clip) positive conditioning.
        guidance = _by_type(nodes, "FluxGuidance")
        assert guidance["inputs"]["guidance"] == 3.5


class TestSd35GgufLora:
    def test_model_sampling_wraps_lora_output(self):
        adapter = _adapter()
        wf = adapter._build_workflow(
            "a cat",
            "",
            8,
            2.0,
            768,
            512,
            42,
            "euler",
            ckpt_name="sd3.5_large_turbo-Q4_0.gguf",
            lora_name=LORA,
            lora_strength=1.2,
        )
        nodes = wf["prompt"]
        lora = _by_type(nodes, "LoraLoader")
        assert lora["inputs"]["model"] == ["1", 0]
        assert lora["inputs"]["clip"] == ["2", 0]
        lora_id = next(k for k, n in nodes.items() if n is lora)
        sampling = _by_type(nodes, "ModelSamplingSD3")
        assert sampling["inputs"]["model"] == [lora_id, 0]
        assert sampling["inputs"]["shift"] == 3.0
        sampling_id = next(k for k, n in nodes.items() if n is sampling)
        ksampler = _by_type(nodes, "KSampler")
        assert ksampler["inputs"]["model"] == [sampling_id, 0]
        encodes = [n for n in nodes.values() if n["class_type"] == "CLIPTextEncode"]
        assert all(n["inputs"]["clip"] == [lora_id, 1] for n in encodes)


class TestRequestModel:
    def test_adapter_params_carry_lora_when_set(self):
        req = ImageGenerationRequest(
            prompt="a cat",
            lora_name=LORA,
            lora_strength=0.8,
        )
        params = req.to_adapter_params()
        assert params["lora_name"] == LORA
        assert params["lora_strength"] == 0.8

    def test_adapter_params_carry_ckpt_name(self):
        # The queue route builds job params from to_adapter_params, so the
        # selected checkpoint must survive this conversion (T-PLT-154: the
        # page's Queue button sent it under a key the request model drops).
        req = ImageGenerationRequest(
            prompt="a cat",
            ckpt_name="Illustrious-XL-v2.0.safetensors",
        )
        params = req.to_adapter_params()
        assert params["ckpt_name"] == "Illustrious-XL-v2.0.safetensors"

    def test_adapter_params_omit_lora_when_unset(self):
        req = ImageGenerationRequest(prompt="a cat")
        params = req.to_adapter_params()
        assert "lora_name" not in params
        assert "lora_strength" not in params

    def test_strength_out_of_range_rejected(self):
        with pytest.raises(ValidationError):
            ImageGenerationRequest(
                prompt="a cat",
                lora_name=LORA,
                lora_strength=2.5,
            )
