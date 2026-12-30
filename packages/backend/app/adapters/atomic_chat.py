"""
Atomic Chat adapter.
Provides integration with the Atomic Chat desktop app's OpenAI-compatible API.
Implements BaseAdapter interface for chat and generate operations.
"""

import asyncio
import json
import logging
import os
import time
from collections.abc import AsyncIterator
from typing import Any

import aiohttp

from .base import AdapterStatus, BaseAdapter

logger = logging.getLogger(__name__)


class AtomicChatAdapter(BaseAdapter):
    """
    Adapter for Atomic Chat's OpenAI-compatible API.

    Atomic Chat runs as a desktop app on port 1337 and serves exactly one
    model at a time (loaded into its own VRAM slice). The model ID is
    discovered via /v1/models rather than passed by callers.

    Supports:
    - Local LLM inference via OpenAI-compatible /v1/chat/completions
    - Chat completion with system prompts
    - Streaming and non-streaming responses
    """

    # Default storyboard system prompt for structured JSON output
    STORYBOARD_SYSTEM_PROMPT = """You are a creative storyboard assistant. Generate detailed scene descriptions
for video production in structured JSON format.

Respond ONLY with valid JSON in this exact format:
{
    "scenes": [
        {
            "scene_number": 1,
            "title": "Scene title",
            "description": "Visual description of the scene",
            "duration_seconds": 5,
            "camera_angle": "wide shot",
            "lighting": "golden hour",
            "mood": "dramatic",
            "visual_elements": ["element1", "element2"],
            "narrative_purpose": "setup introduction"
        }
    ],
    "total_scenes": 4,
    "estimated_duration_seconds": 60,
    "style": "cinematic",
    "transitions": ["fade_in", "cut", "dissolve"]
}

Generate 3-8 scenes based on the input theme or concept."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        mock_mode: bool = False,
    ):
        """
        Initialize the Atomic Chat adapter.

        Args:
            base_url: Base URL for the Atomic Chat API. Falls back to
                config.atomic_chat_url (http://127.0.0.1:1337).
            mock_mode: If True, skip service checks and use mock generation.
        """
        from ..core.config import config as _cfg

        _base = base_url or _cfg.atomic_chat_url
        super().__init__(_base, "Atomic Chat", mock_mode=mock_mode)
        self._available_models: list[str] = []
        try:
            from ..core.config import config as _cfg

            _def = _cfg.default_model
        except Exception:
            _def = "gemma4:e2b-it-qat"
        self._default_model: str = _def
        self._last_model: str = self._default_model
        self._last_health_log: str | None = None
        # Atomic Chat enforces API-key auth on /v1/* when its "Remote access"
        # option is on. The key is a secret: read it from the environment only,
        # never from the tracked config files.
        self._api_key: str | None = os.getenv("ATOMIC_CHAT_API_KEY", "").strip() or None
        self._active_tasks: dict[str, dict[str, Any]] = {}
        self._scene_state: dict[str, Any] = {
            "objects": [],
            "lights": [],
            "particles": {"count": 300, "color": "#8b5cf6", "speed": 0.5},
            "camera": "orbit",
            "bloom": 0.8,
            "duration": 30,
            "keyframes": [],
        }
        # Reachability cache: avoids hammering a dead Atomic Chat with a
        # 3s timeout on every request. Cached for _REACHABILITY_TTL seconds.
        self._reachability_cache: bool | None = None
        self._reachability_cache_time: float | None = None

    # TTL for the reachability cache (seconds). When Atomic Chat is down we
    # don't want to pay the 3s timeout on every chat request.
    _REACHABILITY_TTL = 10.0

    def _auth_headers(self) -> dict[str, str]:
        """Authorization header when an API key is configured, else empty."""
        return {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

    def set_activity(
        self, model: str, task: str = "generate", description: str = "", timeout: float = 180
    ) -> None:
        """Register that a model is actively processing a task.

        Args:
            timeout: Max seconds before this task is considered stale (default 10 min).
        """
        self._active_tasks[model] = {
            "task": task,
            "description": description[:120],
            "started_at": time.time(),
            "timeout": timeout,
        }

    def clear_activity(self, model: str) -> None:
        """Mark a model's current task as complete."""
        self._active_tasks.pop(model, None)

    def get_activity(self) -> dict[str, dict[str, Any]]:
        """Get all currently active tasks, purging any that exceeded their timeout."""
        now = time.time()
        result = {}
        stale = []
        for model, info in self._active_tasks.items():
            elapsed = now - info["started_at"]
            if elapsed > info.get("timeout", 600):
                stale.append(model)
                continue
            result[model] = {
                **info,
                "elapsed_seconds": round(elapsed, 1),
            }
        for model in stale:
            self._active_tasks.pop(model, None)
        return result

    def get_tool_definitions(self) -> list[dict[str, Any]]:
        """Get JSON schema definitions for all built-in tools (OpenAI-compatible)."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "scene_add_object",
                    "description": "Add a 3D object (sphere, box, cylinder, cone, torus, crown) to the scene.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "obj_type": {
                                "type": "string",
                                "enum": ["sphere", "box", "cylinder", "cone", "torus", "crown"],
                            },
                            "position": {
                                "type": "array",
                                "items": {"type": "number"},
                                "description": "[x, y, z] position",
                            },
                            "color": {"type": "string", "description": "Hex color like #ff0000"},
                            "scale": {
                                "type": "array",
                                "items": {"type": "number"},
                                "description": "[x, y, z] scale",
                            },
                            "metalness": {"type": "number", "minimum": 0, "maximum": 1},
                            "roughness": {"type": "number", "minimum": 0, "maximum": 1},
                            "emissive": {
                                "type": "number",
                                "minimum": 0,
                                "maximum": 2,
                                "description": "Emissive glow intensity",
                            },
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "scene_add_light",
                    "description": "Add a light (point, spot, directional) to the scene.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "light_type": {
                                "type": "string",
                                "enum": ["point", "spot", "directional"],
                            },
                            "color": {"type": "string"},
                            "intensity": {"type": "number"},
                            "position": {"type": "array", "items": {"type": "number"}},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "scene_set_camera",
                    "description": "Set camera movement mode.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "mode": {
                                "type": "string",
                                "enum": ["orbit", "dolly", "handheld", "static"],
                            },
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "media_list",
                    "description": "List all available media files (video, images) in the studio output directory. Returns filenames and relative paths.",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": [],
                    },
                },
            },
        ]

    async def health_check(self) -> bool:
        """Check if Atomic Chat is available and can serve inference

        Retries on transient failures (network errors, timeouts) for up to
        15 seconds total. Atomic Chat may be temporarily busy loading a
        model, during which /v1/models or /v1/chat/completions can time out.
        Returns True only when both /v1/models and /v1/chat/completions succeed.

        HTTP 401 and "no models listed" are not retried — they indicate a
        configuration problem, not temporary overload.
        """
        if not self.base_url or self.base_url == "mock://internal":
            self.set_status(AdapterStatus.AVAILABLE)
            return True
        deadline = time.monotonic() + 15.0
        while True:
            try:
                result = await self._health_check_attempt()
                if result is True:
                    return True
                if result is False:
                    return False  # 401 or no models: don't retry
                # result is None: transient failure, retry below
            except Exception:
                pass  # network error or timeout, retry below
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            await asyncio.sleep(min(2.0, remaining))

        self.set_status(AdapterStatus.ERROR)
        return False

    async def _health_check_attempt(self) -> bool | None:
        """Single attempt at /v1/models + /v1/chat/completions.

        Returns True on success, False on 401 or no models (don't retry),
        None on transient failure (network error, timeout, HTTP 5xx) to
        trigger retry.
        """
        session = await self._get_session()
        target = f"{self.base_url.rstrip('/')}/v1/models"
        async with session.get(
            target, headers=self._auth_headers(), timeout=aiohttp.ClientTimeout(total=5)
        ) as resp:
            if resp.status == 401:
                reason = "HTTP 401 — set ATOMIC_CHAT_API_KEY to the key shown in Atomic Chat"
                if self._last_health_log != reason:
                    self._last_health_log = reason
                    logger.warning("Atomic Chat health check: %s", reason)
                self.set_status(AdapterStatus.ERROR)
                return False
            if resp.status != 200:
                # Transient server error, retry
                if self._last_health_log != f"HTTP {resp.status}":
                    self._last_health_log = f"HTTP {resp.status}"
                    logger.warning("Atomic Chat health check returned HTTP %s", resp.status)
                return None
            data = await resp.json()
        models = data.get("data") or data.get("models") or []
        if not models:
            reason = "no models listed"
            if self._last_health_log != reason:
                self._last_health_log = reason
                logger.warning("Atomic Chat health check: %s", reason)
            self.set_status(AdapterStatus.ERROR)
            return False
        model_id = (models[0].get("id") or models[0].get("name") or "").strip()
        if not model_id:
            reason = "empty model id"
            if self._last_health_log != reason:
                self._last_health_log = reason
                logger.warning("Atomic Chat health check: %s", reason)
            self.set_status(AdapterStatus.ERROR)
            return False

        # Confirm inference actually works with a minimal chat completion.
        # Thinking disabled: a health ping must stay cheap and deterministic
        # (Bolt would otherwise spend its 2-token budget reasoning).
        chat_target = f"{self.base_url.rstrip('/')}/v1/chat/completions"
        async with session.post(
            chat_target,
            json={
                "model": model_id,
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 2,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            headers=self._auth_headers(),
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            if resp.status == 200:
                if self._status != AdapterStatus.AVAILABLE:
                    logger.info("Atomic Chat is now online (%d models available)", len(models))
                self._last_health_log = None
                self.set_status(AdapterStatus.AVAILABLE)
                return True
            # Non-200 on chat completions, not retryable (could be model issue)
            reason = f"/v1/chat/completions returned HTTP {resp.status}"
            if self._last_health_log != reason:
                self._last_health_log = reason
                logger.warning("Atomic Chat health check: %s", reason)
            self.set_status(AdapterStatus.ERROR)
            return False

        self.set_status(AdapterStatus.ERROR)
        return False

    async def is_reachable(self) -> bool:
        """Quick reachability check: GET /v1/models with a short timeout.

        No retry, no chat-completion test — just "is the server accepting
        connections?" Used by the chat route to decide whether to route
        through Atomic Chat or fall back to Ollama before committing to a
        potentially slow request.

        Results are cached for _REACHABILITY_TTL seconds to avoid hammering
        a dead service with a 3s timeout on every request.
        """
        if not self.base_url or self.base_url == "mock://internal":
            return True
        now = time.monotonic()
        if (
            self._reachability_cache is not None
            and self._reachability_cache_time is not None
            and now - self._reachability_cache_time < self._REACHABILITY_TTL
        ):
            return self._reachability_cache
        try:
            session = await self._get_session()
            target = f"{self.base_url.rstrip('/')}/v1/models"
            async with session.get(
                target, headers=self._auth_headers(), timeout=aiohttp.ClientTimeout(total=3)
            ) as resp:
                result = resp.status == 200
        except Exception:
            result = False
        self._reachability_cache = result
        self._reachability_cache_time = now
        return result

    async def _discover_model(self) -> str | None:
        """Return the model ID Atomic Chat has resident, or None if unavailable.

        Atomic Chat serves exactly one model at a time (loaded into its own
        8 GB VRAM slice). When no explicit model is requested we must use the
        one Atomic Chat actually has loaded rather than the Ollama default,
        which Atomic Chat does not serve and would 404.
        """
        if not self.base_url or self.base_url == "mock://internal":
            return None
        try:
            session = await self._get_session()
            target = f"{self.base_url.rstrip('/')}/v1/models"
            async with session.get(
                target, headers=self._auth_headers(), timeout=aiohttp.ClientTimeout(total=5)
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
            models = data.get("data") or data.get("models") or []
            if models:
                return (models[0].get("id") or models[0].get("name") or "").strip() or None
        except Exception as e:
            logger.debug(f"Atomic Chat model discovery failed: {e}")
        return None

    @staticmethod
    def _to_atomic_chat_model(model: str) -> str:
        """Pass model name through to Atomic Chat unchanged.

        Atomic Chat is an OpenAI-compatible proxy that serves models under
        its own IDs. Rewriting Ollama IDs (e.g. ``qwen3.5:4b`` ->
        ``ollama/qwen3.5-4b``) sends a name Atomic almost certainly doesn't
        recognize. The correct model ID is discovered via /v1/models; this
        pass-through keeps the caller's intent intact.
        """
        if not model or not isinstance(model, str):
            return model
        return model

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        *,
        stream: bool = False,
        think: bool | str | None = None,
        format: Any | None = None,
        keep_alive: str | int | None = None,
        **kwargs,
    ) -> dict[str, Any] | AsyncIterator[dict[str, Any]]:
        """
        Chat completion via Atomic Chat's OpenAI-compatible API.

        When no model is specified, the resident model discovered from
        /v1/models is used. Atomic Chat serves exactly one model at a time.
        """
        # Atomic Chat serves exactly one model at a time; the resident model
        # discovered from /v1/models is the only ID it will accept, so it
        # overrides any caller-supplied name (e.g. an Ollama-style tag like
        # "qwen3.5:4b" that would 400 with model_not_found).
        discovered = await self._discover_model()
        if discovered:
            if model and model != discovered:
                logger.info(
                    "Atomic Chat resident model %s overrides requested %s",
                    discovered,
                    model,
                )
            model = discovered
        elif model is None:
            model = self._default_model

        # Extract options dict: support both options={...} as a named kwarg
        # and options packed into **kwargs (e.g. num_ctx, num_predict passed
        # directly by callers using **chat_options unpacking).
        options = kwargs.pop("options", None) or {}
        options.update(kwargs)

        # Atomic Chat serves tool calling for every model it hosts —
        # no per-model capability gate exists on that server.

        # NOTE: no num_ctx defaulting/capping here anymore. Atomic Chat owns
        # context size in its own settings and ignores per-request
        # num_ctx/n_ctx (measured 2026-12-12) — the old injection was a
        # silent no-op.
        self._last_model = model
        logger.info(
            "Atomic Chat chat request: model=%s, stream=%s, tools=%d, think=%s [route=atomic-chat]",
            model,
            stream,
            len(tools) if tools else 0,
            think,
        )

        if stream:
            return self._stream_chat(
                messages,
                model,
                tools,
                think=think,
                format=format,
                keep_alive=keep_alive,
                options=options,
            )
        return await self._chat_request(
            messages,
            model,
            tools,
            think=think,
            format=format,
            keep_alive=keep_alive,
            options=options,
        )

    @staticmethod
    def _normalize_tool_calls(tool_calls: Any) -> list[dict[str, Any]]:
        """Coerce history tool_calls into the OpenAI shape Atomic Chat parses.

        llama.cpp-derived responses can omit ``type`` and return
        ``function.arguments`` already parsed; Atomic Chat's message parser
        rejects both ("Missing tool call type").
        """
        normalized: list[dict[str, Any]] = []
        for tc in tool_calls or []:
            if not isinstance(tc, dict):
                continue
            tc = dict(tc)
            tc.setdefault("type", "function")
            fn = tc.get("function")
            if isinstance(fn, dict):
                fn = dict(fn)
                args = fn.get("arguments")
                if isinstance(args, (dict, list)):
                    fn["arguments"] = json.dumps(args)
                tc["function"] = fn
            normalized.append(tc)
        return normalized

    @classmethod
    def _build_payload(
        cls,
        messages: list[dict[str, str]],
        model: str,
        tools: list[dict[str, Any]] | None,
        *,
        think: bool | str | None,
        format: Any | None,
        keep_alive: str | int | None,
        options: dict[str, Any] | None,
        stream: bool,
    ) -> dict[str, Any]:
        """Build the OpenAI-compatible chat payload shared by both paths.

        Generation options are flattened to TOP-LEVEL fields: Atomic
        Chat's llama-server ignores a nested ``options`` object
        (measured 2026-12-12: nested ``options.max_tokens=5`` generated
        529 tokens; top-level ``max_tokens=5`` honored exactly, and the
        reasoning headroom below was silently ineffective while nested).
        ``num_ctx`` is dropped — per-request context size is ignored by
        Atomic Chat (both ``num_ctx`` and ``n_ctx`` probed no-ops);
        context is owned by Atomic Chat's own settings.
        """
        openai_messages: list[dict[str, Any]] = []
        for m in messages:
            entry: dict[str, Any] = {"role": m.get("role", "user"), "content": m.get("content", "")}
            if m.get("tool_calls"):
                entry["tool_calls"] = cls._normalize_tool_calls(m["tool_calls"])
            if m.get("tool_call_id"):
                entry["tool_call_id"] = m["tool_call_id"]
            openai_messages.append(entry)

        payload: dict[str, Any] = {
            "model": cls._to_atomic_chat_model(model),
            "messages": openai_messages,
            "stream": stream,
        }
        if tools:
            payload["tools"] = tools
        # Bolt-era thinking policy: map `think` to chat_template_kwargs
        # (measured: Atomic serves `chat_template_kwargs: {"enable_thinking": ...}`).
        if think is not None:
            payload["chat_template_kwargs"] = {"enable_thinking": think}
        if format is not None:
            payload["response_format"] = {"type": "json_object"} if format == "json" else format
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        if options:
            opts = dict(options)
            # Thinking-budget inflation (T-PLT-142, same rule as the Ollama
            # adapter): reasoning spends from max_tokens, so a caller-sized
            # budget can be consumed entirely by the trace (empty content,
            # finish_reason="length" — measured live: a 5-token cap produced
            # 529 reasoning tokens once flattened, and fleet data shows
            # 1000-token budgets returning empty on reasoning-heavy models).
            # Inflation to max(requested*4, 1024) replaces the old flat +200.
            max_tokens = opts.get("max_tokens")
            if max_tokens is not None and think is not False:
                try:
                    opts["max_tokens"] = cls._thinking_budget(int(max_tokens))
                except (TypeError, ValueError):
                    pass
            for key, value in opts.items():
                if key == "num_ctx":
                    continue
                payload[key] = value
        return payload

    async def _chat_request(
        self,
        messages: list[dict[str, str]],
        model: str,
        tools: list[dict[str, Any]] | None,
        *,
        think: bool | str | None,
        format: Any | None,
        keep_alive: str | int | None,
        options: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Non-streaming chat request via Atomic Chat OpenAI-compatible API."""
        if not self.base_url or self.base_url == "mock://internal":
            raise RuntimeError("Atomic Chat URL is not configured")

        payload = self._build_payload(
            messages,
            model,
            tools,
            think=think,
            format=format,
            keep_alive=keep_alive,
            options=options,
            stream=False,
        )

        session = await self._get_session()
        target = f"{self.base_url.rstrip('/')}/v1/chat/completions"

        async def _post(p: dict[str, Any]) -> dict[str, Any]:
            async with session.post(
                target,
                json=p,
                headers=self._auth_headers(),
                timeout=aiohttp.ClientTimeout(total=300),
            ) as resp:
                if resp.status != 200:
                    error = await resp.text()
                    raise RuntimeError(f"Atomic Chat error: {error}")
                return await resp.json()

        def _parse(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], str]:
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message", {}) or {}
            return choice, message, choice.get("finish_reason") or ""

        data = await _post(payload)
        first_data = data
        choice, message, finish_reason = _parse(data)
        # Empty-content recovery (T-PLT-142): reasoning_content present +
        # content empty + finish_reason="length" means thinking ate the
        # whole budget. Retry ONCE with a doubled budget (floor 2048);
        # a still-empty retry returns as-is.
        if (
            not message.get("content")
            and message.get("reasoning_content")
            and finish_reason == "length"
        ):
            try:
                current = int(payload.get("max_tokens") or 0)
            except (TypeError, ValueError):
                current = 0
            retry_budget = self._retry_budget(current)
            logger.warning(
                "Atomic Chat chat: reasoning exhausted the %s-token budget with "
                "empty content; retrying once with max_tokens=%d",
                current or "default",
                retry_budget,
            )
            data = await _post({**payload, "max_tokens": retry_budget})
            choice, message, finish_reason = _parse(data)
        reasoning = message.get("reasoning_content", "")
        usage = data.get("usage") or {}
        if first_data is not data:
            # The retry really spent both attempts; report summed usage
            # so cost counters stay honest (T-PLT-143).
            first_usage = first_data.get("usage") or {}
            usage = dict(usage)
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                total = self._attempt_total(first_usage, usage, key)
                if total is not None:
                    usage[key] = total
        return {
            "model": data.get("model", model),
            "created_at": data.get("created"),
            "message": {
                "role": message.get("role", "assistant"),
                "content": message.get("content", ""),
                "tool_calls": message.get("tool_calls"),
            },
            "reasoning_content": reasoning,
            "done": True,
            "finish_reason": finish_reason,
            # Inference counters, mirroring the Ollama adapter's shape
            # (hardware_benchmark reads eval/prompt counts from here).
            "usage": usage,
            "prompt_eval_count": usage.get("prompt_tokens"),
            "eval_count": usage.get("completion_tokens"),
        }

    async def _stream_chat(
        self,
        messages: list[dict[str, str]],
        model: str,
        tools: list[dict[str, Any]] | None,
        *,
        think: bool | str | None,
        format: Any | None,
        keep_alive: str | int | None,
        options: dict[str, Any] | None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Streaming chat request via Atomic Chat OpenAI-compatible API."""
        if not self.base_url or self.base_url == "mock://internal":
            raise RuntimeError("Atomic Chat URL is not configured")

        payload = self._build_payload(
            messages,
            model,
            tools,
            think=think,
            format=format,
            keep_alive=keep_alive,
            options=options,
            stream=True,
        )

        session = await self._get_session()
        target = f"{self.base_url.rstrip('/')}/v1/chat/completions"
        async with session.post(
            target,
            json=payload,
            headers=self._auth_headers(),
            timeout=aiohttp.ClientTimeout(total=300),
        ) as resp:
            if resp.status != 200:
                error = await resp.text()
                raise RuntimeError(f"Atomic Chat stream error: {error}")
            async for line in resp.content:
                if not line.strip():
                    continue
                text = (
                    line.decode("utf-8", errors="ignore")
                    if isinstance(line, (bytes, bytearray))
                    else line
                )
                text = text.removeprefix("data: ")
                if text == "[DONE]":
                    yield {"done": True}
                    continue
                try:
                    chunk = json.loads(text)
                    choice = (chunk.get("choices") or [{}])[0]
                    delta = choice.get("delta") or {}
                    yield {
                        "model": chunk.get("model"),
                        "created_at": chunk.get("created"),
                        "message": {
                            "role": delta.get("role"),
                            "content": delta.get("content", ""),
                            "reasoning_content": delta.get("reasoning_content", ""),
                        },
                        "done": choice.get("finish_reason") is not None,
                    }
                except Exception:
                    # Malformed SSE line: skip it, but leave a trace — a
                    # silently dropped stream hole is undebuggable later.
                    logger.debug("Atomic Chat stream: skipping malformed chunk: %r", text[:200])
                    continue

    async def generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Generate text via Atomic Chat's OpenAI-compatible chat API.

        Args:
            params: Dictionary containing:
                - prompt: The input prompt
                - model: Model name (optional, defaults to discovered model)
                - system: System prompt (optional)
                - options: Generation options (optional)

        Returns:
            Dictionary containing:
                - response: Generated text
                - model: Model used
                - done: Whether generation completed
        """
        prompt = params.get("prompt", "")
        system = params.get("system")
        options = params.get("options", {})
        format = params.get("format")
        think = params.get("think")
        keep_alive = params.get("keep_alive")

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        model = params.get("model")
        discovered = await self._discover_model()
        if discovered:
            if model and model != discovered:
                logger.info(
                    "Atomic Chat resident model %s overrides requested %s",
                    discovered,
                    model,
                )
            model = discovered
        elif model is None:
            model = self._default_model

        # No num_ctx defaulting here: Atomic Chat ignores per-request
        # context-size params (measured 2026-12-12) — see _build_payload.

        self._last_model = model
        self.set_activity(model, "generate", (system or prompt)[:80])

        try:
            result = await self._chat_request(
                messages,
                model,
                None,
                think=think,
                format=format,
                keep_alive=keep_alive,
                options=options,
            )
            return {
                "response": result.get("message", {}).get("content", ""),
                "reasoning_content": result.get("reasoning_content", ""),
                "model": result.get("model", model),
                "done": result.get("done", True),
                "usage": result.get("usage"),
                "prompt_eval_count": result.get("prompt_eval_count"),
                "eval_count": result.get("eval_count"),
            }
        finally:
            self.clear_activity(model)

    async def _mock_generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """Mock generation for testing without Atomic Chat running."""
        prompt = params.get("prompt", "")
        model = params.get("model", self._default_model)
        await asyncio.sleep(0.1)
        return {
            "response": f"[mock Atomic Chat] {prompt[:80]}...",
            "reasoning_content": "",
            "model": model,
            "done": True,
            "usage": None,
            "prompt_eval_count": None,
            "eval_count": None,
        }

    def set_default_model(self, model: str) -> None:
        """Set the default model name used when none is specified."""
        self._default_model = model

    def get_default_model(self) -> str:
        """Get the default model name."""
        return self._default_model

    def get_available_models(self) -> list[str]:
        """Return the list of available model names (from last health check)."""
        return self._available_models
