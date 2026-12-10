"""
Regression tests for the ComfyUI adapter logger routing (T-PLT-121).

The dedicated comfyui.log file handler (core/logging_config.py) and the
analytics source label (core/logs.py _SOURCE_MAP) are both registered
under the exact logger name "app.adapters.comfyui". The T-PLT-120 split
moved 16 logger calls into comfyui_models.py and comfyui_workflows.py,
whose getLogger(__name__) names are siblings of that logger, not
children of it, so their records silently stopped reaching comfyui.log
and the "comfyui" analytics label. The split modules therefore carry
the adapter's logger name explicitly (precedent: the explicit
"app.adapters.ollama" logger in core/ollama_client.py).

T-PLT-122 split comfyui_workflows.py into image/video/wan/ltx modules;
this test now pins all of them (the logger fix was ported verbatim).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters import (
    comfyui,
    comfyui_image_workflows,
    comfyui_ltx_workflows,
    comfyui_models,
    comfyui_video_workflows,
    comfyui_wan_workflows,
)
from app.core.logs import _SOURCE_MAP

ADAPTER_LOGGER = "app.adapters.comfyui"


def _analytics_label(logger_name: str) -> str | None:
    for prefix, source in _SOURCE_MAP.items():
        if logger_name == prefix or logger_name.startswith(prefix + "."):
            return source
    return None


def test_adapter_modules_share_the_registered_logger_name():
    assert comfyui.logger.name == ADAPTER_LOGGER
    assert comfyui_models.logger.name == ADAPTER_LOGGER
    assert comfyui_image_workflows.logger.name == ADAPTER_LOGGER
    assert comfyui_video_workflows.logger.name == ADAPTER_LOGGER
    assert comfyui_wan_workflows.logger.name == ADAPTER_LOGGER
    assert comfyui_ltx_workflows.logger.name == ADAPTER_LOGGER


def test_adapter_logger_name_resolves_to_the_comfyui_analytics_label():
    assert _analytics_label(comfyui_models.logger.name) == "comfyui"
    assert _analytics_label(comfyui_image_workflows.logger.name) == "comfyui"
    assert _analytics_label(comfyui_video_workflows.logger.name) == "comfyui"
    assert _analytics_label(comfyui_wan_workflows.logger.name) == "comfyui"
    assert _analytics_label(comfyui_ltx_workflows.logger.name) == "comfyui"
