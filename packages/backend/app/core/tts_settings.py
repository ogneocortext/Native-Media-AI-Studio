"""Single source of truth for TTS engine config.

Reads ``config/tts.json`` (mirrors ``config/logging.json``) so the Pocket TTS
proxy endpoint, token env-var name, default voice and timeout live in ONE
place instead of being hardcoded in ``app/api/voice_pocket.py``.

Loading is cached by file mtime so repeated calls in the request path are
cheap, while an operator edit to ``tts.json`` is picked up on the next call
without a restart (same hot-reload idea as logging.json).

The Bearer token itself is deliberately NOT here -- only the NAME of the
environment variable that carries it (``pocket.token_env``). The value is
read from the process environment at request time, server-side only.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from .config import CONFIG_DIR, load_local_config, tailnet_ipv4
from .config import deep_merge as _deep_merge

logger = logging.getLogger(__name__)


def _load_tailnet_ipv4() -> str:
    """The rig's tailnet IPv4 from config/local.json (machine-local,
    never committed); loopback on a fresh clone without that file."""
    return tailnet_ipv4()


def _substitute_tailnet(text: str) -> str:
    """Substitute ${TAILSCALE_IPV4} with the actual tailnet IP from config/local.json."""
    return text.replace("${TAILSCALE_IPV4}", _load_tailnet_ipv4())


def _substitute_tailnet_in_dict(d: dict) -> dict:
    """Recursively substitute ${TAILSCALE_IPV4} in all string values of a dict."""
    result = {}
    for key, value in d.items():
        if isinstance(value, str):
            result[key] = _substitute_tailnet(value)
        elif isinstance(value, dict):
            result[key] = _substitute_tailnet_in_dict(value)
        elif isinstance(value, list):
            result[key] = [
                _substitute_tailnet_in_dict(item)
                if isinstance(item, dict)
                else (_substitute_tailnet(item) if isinstance(item, str) else item)
                for item in value
            ]
        else:
            result[key] = value
    return result


TTS_CONFIG_PATH = CONFIG_DIR / "tts.json"

# Defaults mirror config/tts.json so behaviour is sane when the file is
# absent or only partially specified.
_DEFAULTS: dict[str, Any] = {
    "pocket": {
        "base_url": "${TAILSCALE_IPV4}:8811",
        "token_env": "POCKET_TTS_TOKEN",
        "token_file": "",
        "default_voice": "maya-blend65",
        "timeout_s": 30,
    },
    "zonos": {
        "base_url": "http://127.0.0.1:8820",
        "voice": "Maya (ZONOS)",
        "timeout_s": 120,
    },
    "live": {
        "stt_model": "base",
        "stt_device": "cuda",
        "stt_compute_type": "int8",
        "llm_model": "",
        "voice": "maya-blend65",
        "sample_rate_in": 16000,
        "endpoint_silence_ms": 800,
        "barge_speech_ms": 400,
        "max_utterance_s": 30,
    },
}

_cache: dict[str, Any] | None = None
_cache_mtime: float | None = None

_LOCAL_OVERRIDE_SECTIONS = ("pocket", "zonos", "live")


def _merge_local_overrides(cache: dict[str, Any]) -> dict[str, Any]:
    """Merge config/local.json section overrides onto the TTS config.

    local.json is gitignored and holds this machine's real service
    addresses (e.g. the Pocket TTS base_url on the tailnet IP); tracked
    tts.json only carries ``${TAILSCALE_IPV4}`` placeholders (D90). Without
    this merge those local.json sections were dead config.
    """
    local = load_local_config()
    for section in _LOCAL_OVERRIDE_SECTIONS:
        override = local.get(section)
        if isinstance(override, dict):
            cache[section] = _deep_merge(cache.get(section, {}), override)
    return cache


def _normalize_base_urls(cache: dict[str, Any]) -> dict[str, Any]:
    """Default a missing URL scheme to http:// on engine base_urls.

    base_url values may be written schemeless ("host:port"); httpx rejects
    those, so the scheme is normalized here rather than in every caller.
    """
    for section in ("pocket", "zonos"):
        sec = cache.get(section)
        if not isinstance(sec, dict):
            continue
        url = sec.get("base_url")
        if isinstance(url, str) and url and "://" not in url:
            sec["base_url"] = "http://" + url
    return cache


def load(*, force: bool = False) -> dict[str, Any]:
    """Return the merged TTS config (defaults + config/tts.json)."""
    global _cache, _cache_mtime
    try:
        mtime = TTS_CONFIG_PATH.stat().st_mtime
    except OSError:
        _cache = dict(_DEFAULTS)
        _cache_mtime = None
        return _cache

    if _cache is not None and not force and mtime == _cache_mtime:
        return _cache

    data: dict[str, Any] = {}
    try:
        with open(TTS_CONFIG_PATH, encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict):
            data = {k: v for k, v in loaded.items() if k != "_about"}
        else:
            logger.warning("%s is not a JSON object; using defaults", TTS_CONFIG_PATH)
    except Exception as exc:  # noqa: BLE001 - never let config kill requests
        logger.warning("Could not load %s (%s); using defaults", TTS_CONFIG_PATH, exc)
        data = {}

    _cache = _deep_merge(_DEFAULTS, data)
    _cache = _merge_local_overrides(_cache)
    # Substitute ${TAILSCALE_IPV4} placeholders with the actual tailnet IP
    _cache = _substitute_tailnet_in_dict(_cache)
    _cache = _normalize_base_urls(_cache)
    _cache_mtime = mtime
    return _cache


def pocket() -> dict[str, Any]:
    return load().get("pocket", {})


def zonos() -> dict[str, Any]:
    return load().get("zonos", {})


def live() -> dict[str, Any]:
    return load().get("live", {})
