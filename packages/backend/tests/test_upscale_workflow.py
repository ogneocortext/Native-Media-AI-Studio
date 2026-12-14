"""T-PLT-173: the upscale workflow must honor the requested scale in pixels.

Measured on the owner's rig (2026-12-14): a 2x request on an 832x1216
image returned 3328x4864 (the model's native 4x) labeled as 2x, because
_build_upscale_workflow had no resize step. These tests pin the contract:
requested scale == output dimensions / source dimensions.
"""

from app.services.upscale_service import _build_upscale_workflow, _native_factor


def test_native_factor_parsed_from_model_name():
    assert _native_factor("4x-UltraSharp.pth") == 4.0
    assert _native_factor("4x-ClearRealityV1.safetensors") == 4.0
    assert _native_factor("2x-AnimeSharp.pth") == 2.0
    assert _native_factor("RealESRGAN.pth") is None


def test_2x_request_on_4x_model_resizes_to_exact_2x():
    wf = _build_upscale_workflow("in.png", "4x-UltraSharp.pth", 2, "pfx", (832, 1216))
    nodes = wf["prompt"]
    assert nodes["4"]["class_type"] == "ImageScale"
    assert nodes["4"]["inputs"]["width"] == 1664
    assert nodes["4"]["inputs"]["height"] == 2432
    assert nodes["5"]["inputs"]["images"] == ["4", 0]


def test_4x_request_on_4x_model_skips_resize():
    wf = _build_upscale_workflow("in.png", "4x-UltraSharp.pth", 4, "pfx", (832, 1216))
    nodes = wf["prompt"]
    assert "4" not in nodes
    assert nodes["5"]["inputs"]["images"] == ["3", 0]


def test_unknown_source_size_keeps_native_output():
    wf = _build_upscale_workflow("in.png", "4x-UltraSharp.pth", 2, "pfx", None)
    assert "4" not in wf["prompt"]


def test_4x_request_on_2x_model_resizes_up_to_exact_4x():
    wf = _build_upscale_workflow("in.png", "2x-AnimeSharp.pth", 4, "pfx", (100, 50))
    nodes = wf["prompt"]
    assert nodes["4"]["inputs"]["width"] == 400
    assert nodes["4"]["inputs"]["height"] == 200
