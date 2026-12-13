"""
Unit tests for the UI-sampler -> ComfyUI sampler/scheduler mapping (T-PLT-158).

ComfyUI's KSampler takes sampler_name and scheduler as separate inputs and
has no fused names: the A1111-style UI names ("DPM++ 2M Karras") must be
split into sampler "dpmpp_2m" + scheduler "karras" before submit. Before
T-PLT-158 the fused form ("dpmpp_2m_karras") was sent verbatim and ComfyUI
rejected the prompt, so every Image Generation page submit that used a
Karras preset - including the page default - failed with a 500.

These tests run without ComfyUI; they exercise the pure mapping helpers in
app.adapters.comfyui_models.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.comfyui_models import (  # noqa: E402
    SAMPLER_MAP,
    _map_sampler,
    _resolve_scheduler,
    _sampler_implies_karras,
)

# ComfyUI core KSampler sampler_name enum (comfy/samplers.py KSAMPLER_NAMES).
VALID_COMFYUI_SAMPLERS = {
    "euler",
    "euler_cfg_pp",
    "euler_ancestral",
    "euler_ancestral_cfg_pp",
    "heun",
    "heunpp2",
    "exp_heun_2_x0",
    "exp_heun_2",
    "dpm_2",
    "dpm_2_ancestral",
    "lms",
    "dpm_fast",
    "dpm_adaptive",
    "dpmpp_2s_ancestral",
    "dpmpp_2s_ancestral_cfg_pp",
    "dpmpp_sde",
    "dpmpp_sde_gpu",
    "dpmpp_2m",
    "dpmpp_2m_cfg_pp",
    "dpmpp_2m_sde",
    "dpmpp_2m_sde_gpu",
    "dpmpp_2m_sde_heun",
    "dpmpp_2m_sde_heun_gpu",
    "dpmpp_3m_sde",
    "dpmpp_3m_sde_gpu",
    "ddim",
    "uni_pc",
    "uni_pc_bh2",
    "lcm",
    "ipndm",
    "ipndm_v",
    "deis",
}

FUSED_KARRAS = {
    "DPM++ 2M Karras": "dpmpp_2m",
    "DPM++ SDE Karras": "dpmpp_sde",
    "DPM++ 3M SDE Karras": "dpmpp_3m_sde",
    "DPM++ 2M SDE Karras": "dpmpp_2m_sde",
    "LMS Karras": "lms",
}


def test_every_mapped_sampler_is_a_valid_comfyui_sampler():
    for ui_name, comfy_name in SAMPLER_MAP.items():
        assert comfy_name in VALID_COMFYUI_SAMPLERS, (
            f"{ui_name!r} maps to {comfy_name!r}, which ComfyUI's KSampler "
            "does not offer and would reject at submit"
        )


def test_no_mapped_sampler_keeps_a_fused_karras_suffix():
    for ui_name, comfy_name in SAMPLER_MAP.items():
        assert not comfy_name.endswith("_karras"), (
            f"{ui_name!r} still maps to the fused name {comfy_name!r}"
        )


def test_fused_karras_names_map_to_their_base_sampler():
    for ui_name, base_sampler in FUSED_KARRAS.items():
        assert _map_sampler(ui_name) == base_sampler


def test_plain_names_map_unchanged():
    assert _map_sampler("DPM++ 2M") == "dpmpp_2m"
    assert _map_sampler("Euler a") == "euler_ancestral"
    assert _map_sampler("Euler") == "euler"
    assert _map_sampler("UniPC BH2") == "uni_pc_bh2"


def test_unmapped_fused_name_is_split_by_the_fallback_path():
    # Not in SAMPLER_MAP: the fallback normalization produces
    # "euler_karras", and the fused suffix must still be stripped.
    assert _map_sampler("Euler Karras") == "euler"
    assert _sampler_implies_karras("Euler Karras")


def test_raw_comfyui_names_pass_through():
    assert _map_sampler("dpmpp_2m") == "dpmpp_2m"
    assert _map_sampler("euler_ancestral") == "euler_ancestral"


def test_scheduler_explicit_value_always_wins():
    assert _resolve_scheduler("DPM++ 2M Karras", "normal") == "normal"
    assert _resolve_scheduler("DPM++ 2M Karras", "exponential") == "exponential"
    assert _resolve_scheduler("Euler a", "karras") == "karras"


def test_scheduler_implied_karras_only_for_fused_names():
    assert _resolve_scheduler("DPM++ 2M Karras", None) == "karras"
    assert _resolve_scheduler("DPM++ 2M Karras", "") == "karras"
    assert _resolve_scheduler("LMS Karras", None) == "karras"


def test_scheduler_defaults_to_normal():
    assert _resolve_scheduler("Euler a", None) == "normal"
    assert _resolve_scheduler("DPM++ 2M", None) == "normal"
    assert _resolve_scheduler("dpmpp_2m", None) == "normal"


def test_scheduler_unknown_explicit_value_falls_back_to_normal():
    assert _resolve_scheduler("Euler a", "not-a-scheduler") == "normal"
