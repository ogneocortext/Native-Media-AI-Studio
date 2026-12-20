"""
Ollama adapter core.
Provides integration with local LLM via Ollama.
Implements BaseAdapter interface for storyboard prompt generation.

Tool definitions/implementations live in ``ollama_tools.OllamaToolsMixin``.
Model lifecycle operations live in ``ollama_models.OllamaModelMixin``.

Ollama 0.40.14 compatibility note (2026-11-03):
   - OpenAI-compatible endpoints (/v1/chat/completions, /v1/completions,
     /v1/responses) no longer override model-packaged temperature/top_p
     when clients omit them — they now use the model's own defaults
     instead of 1.0. This adapter calls Ollama's **native** /api/chat
     and /api/generate endpoints, which were never affected by this
     change.
   - All callers pass ``temperature`` explicitly in ``options`` where it
     matters, so explicit values continue to override model defaults
     under 0.40.14. No code change required for 0.40.14.

Ollama 0.40.18 compatibility note (2026-11-24, verified live):
   - Engine-level release only (llama.cpp b12651, MLX runner helpers,
     Inkling 2 decode) — no API surface change on this ``ggml``/
     ``llamacpp`` Windows build. The 0.40.17 rules still apply: ``tools``
     on a model without the ``tools`` capability is HTTP 400, and
     ``_supports_tools`` already gates on ``capabilities``. No code
     change required.

Ollama 0.40.19 compatibility note (2026-11-28, verified live):
   - Engine-level release only (inkling2 faster short histories / draft
     proposals / conv snapshots, mlxrunner compact Engram history
     buffers, llama-server bump) — no API surface change on this
     Windows ``ggml``/``llamacpp`` build. No endpoints, fields, or
     capabilities changed; every note above still stands.

Ollama 0.40.20-0.40.21 compatibility note (2026-12-04, verified live):
   - 0.40.20: llama-server bump only — no API surface change relevant
     to this adapter's native endpoints.
   - 0.40.21: **`/api/show` now includes a `licenses` field** — the only
      client-facing API-surface addition since 0.40.18 that this adapter
      could use. No breaking changes: `think: false`, capability-gating,
      tool-keyword preservation, and all `format`/structured output
      behaviour is unchanged.

Ollama 0.40.22 compatibility note (2026-12-11, verified live):
   - Smoke-verified on this rig (Windows, GTX 1070 Ti sm_61): all
      native endpoints unchanged; ``/api/show`` returns ``licenses``,
      capabilities intact, ``details.runner`` still ``llamacpp`` where
      reported. No endpoints, fields, or capabilities changed.

Ollama 0.40.23 compatibility note (2026-12-14, verified live):
   - Nemotron 3.5 Decision 8B added — decision models advertise
      ``decision`` (not ``chat``/``tools``/``thinking``) in
      ``/api/show`` capabilities. The adapter already routes decision
      models away from tool calling via ``_supports_tools`` (which
      consults ``/api/show`` capabilities directly). No code change
      required.
   - Engine-level release only otherwise; no endpoint, field, or
      capability change on this Windows ``ggml``/``llamacpp`` build.

Ollama 0.40.24 compatibility note (2026-12-17, verified live):
   - MolmoWeb2 browser agents added — a new model family, not an API
      change; routed like any other model via ``/api/tags`` entries.
   - More reliable tool calling through the OpenAI-compatible
      (``/v1/*``) API — this adapter calls Ollama's **native**
      ``/api/chat`` and ``/api/generate`` endpoints, unaffected.
   - Qwen models no longer error on malformed tool calls when no tools
      are requested — server-side fix, no client change required.
   - No endpoints, fields, or capabilities changed on this Windows
      build.

Ollama 0.40.25 compatibility note (2026-12-19, verified live):
   - NemoChonk (Mistral 5) MLX support — Apple Silicon only, not
      applicable to this Windows ``ggml``/``llamacpp`` build.
   - Headless Linux signin fix — not applicable to this Windows rig.
   - llama.cpp version bump b13494 — engine-level, no API surface
      change; ``details.runner`` still ``ggml``/``llamacpp`` here.
   - muse-glimmer-1.5 model added — a new model entry, not an API
      change.
   - No breaking changes: `think: false`, capability-gating,
      tool-keyword preservation, and all `format`/structured output
      behaviour is unchanged.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

import aiohttp

from .base import AdapterStatus, BaseAdapter
from .ollama_models import OllamaModelMixin
from .ollama_tools import OllamaToolsMixin

logger = logging.getLogger(__name__)


class OllamaAdapter(OllamaToolsMixin, OllamaModelMixin, BaseAdapter):
    """
    Adapter for Ollama API.

    Supports:
    - Local LLM inference (Qwen, Llama, etc.)
    - Storyboard prompt generation with structured JSON output
    - Chat completion with system prompts
    - Built-in LLM-callable tools (3D scene, media list, job queue, etc.)

    Tool and model mixins are composed via multiple inheritance:
    ``OllamaToolsMixin`` provides ``get_tool_definitions`` and all
    ``_tool_*`` implementations; ``OllamaModelMixin`` provides
    ``list_models``, ``pull_model``, ``delete_model`` and default-model
    accessors.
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
        Initialize the Ollama adapter.

        Args:
            base_url: Base URL for the Ollama API. Falls back to config.ollama_url.
            mock_mode: If True, skip service checks and use mock generation
        """
        from ..core.config import config as _cfg

        _base = base_url or _cfg.ollama_url
        super().__init__(_base, "Ollama", mock_mode=mock_mode)
        self._available_models: list[str] = []
        try:
            from ..core.config import config as _cfg

            _def = _cfg.default_model
        except Exception:
            _def = "gemma4:e2b-it-qat"
        self._default_model: str = _def
        self._last_model: str = self._default_model
        self._last_health_log: str | None = None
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

    def set_default_model(self, model: str) -> None:
        """Set the default model name used when none is specified."""
        self._default_model = model

    def get_default_model(self) -> str:
        """Get the default model name."""
        return self._default_model

    def set_activity(
        self, model: str, task: str = "generate", description: str = "", timeout: float = 180
    ) -> None:
        """Register that a model is actively processing a task.

        Args:
            timeout: Max seconds before this task is considered stale (default 10 min).
        """
        import time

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
        import time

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

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    async def health_check(self) -> bool:
        """Check if Ollama is available

        Returns True on first successful /api/tags call, False otherwise.
        Retries on transient failures (network errors, HTTP 5xx) for up to
        4 seconds total. Ollama can briefly hiccup under load; the caller
        should not rely on health_check to wait for Ollama to recover from a
        cold start (~52 s); it is a point-in-time check, not a wait-for-ready.

        HTTP 4xx responses are not retried — they indicate a real problem,
        not temporary overload.
        """
        deadline = time.monotonic() + 4.0
        while True:
            try:
                result = await self._health_check_attempt()
                if result is True:
                    return True
                if result is False:
                    return False  # 4xx: don't retry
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
        """Single /api/tags attempt.

        Returns True on success, False on 4xx (don't retry), None on 5xx
        or timeout (retry).
        """
        session = await self._get_session()
        async with session.get(
            f"{self.base_url}/api/tags",
            timeout=aiohttp.ClientTimeout(total=5.0),
        ) as resp:
            if resp.status == 200:
                try:
                    payload = await resp.json()
                    self._available_models = [
                        str(item.get("name", "")).strip()
                        for item in payload.get("models", [])
                        if item.get("name")
                    ]
                except Exception:
                    self._available_models = []
                if self._status != AdapterStatus.AVAILABLE:
                    logger.info(
                        "Ollama is now online (%d models available)",
                        len(self._available_models),
                    )
                self._last_health_log = None
                self.set_status(AdapterStatus.AVAILABLE)
                return True
            # HTTP 5xx: server busy, retry
            if resp.status >= 500:
                last_error = f"HTTP {resp.status}"
                if self._last_health_log != last_error:
                    self._last_health_log = last_error
                    logger.warning(
                        "Ollama health check returned HTTP %s, retrying",
                        resp.status,
                    )
                return None
            # HTTP 4xx: not transient overload, don't retry
            last_error = f"HTTP {resp.status}"
            if self._last_health_log != last_error:
                self._last_health_log = last_error
                logger.warning("Ollama health check returned HTTP %s", resp.status)
                self.set_status(AdapterStatus.ERROR)
                return False

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------

    async def generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Generate text using Ollama.

        Args:
            params: Dictionary containing:
                - prompt: The input prompt
                - model: Model name (optional, defaults to _default_model)
                - system: System prompt (optional)
                - options: Generation options (optional)

        Returns:
            Dictionary containing:
                - response: Generated text
                - model: Model used
                - done: Whether generation completed
        """
        prompt = params.get("prompt", "")
        model = params.get("model", self._default_model)
        system = params.get("system")
        options = params.get("options", {})

        # Track activity
        task_desc = (system or prompt)[:80]
        self.set_activity(model, "generate", task_desc)

        try:
            # Ollama 0.33+: structured output & VRAM-aware options
            payload: dict[str, Any] = {
                "model": model,
                "prompt": prompt,
                "stream": False,
            }
            if "format" in params:
                payload["format"] = params["format"]
            if "keep_alive" in params:
                payload["keep_alive"] = params["keep_alive"]
            if params.get("think") is not None:
                payload["think"] = params["think"]

            if system:
                payload["system"] = system
            if options:
                if "num_ctx" not in options:
                    options["num_ctx"] = 8192
                else:
                    try:
                        requested = int(options["num_ctx"])
                        if requested > 8192:
                            logger.warning(
                                "generate num_ctx %d capped to 8192 for 8GB VRAM", requested
                            )
                            options["num_ctx"] = 8192
                    except Exception:
                        pass
                # Thinking-budget inflation (T-PLT-142, same rule as chat()):
                # reasoning spends from num_predict, so a caller-sized budget
                # can be consumed entirely by the trace (empty response,
                # done_reason="length" — measured live on qwen3.5:4b).
                if params.get("think") is not False and options.get("num_predict") is not None:
                    try:
                        options["num_predict"] = self._thinking_budget(int(options["num_predict"]))
                    except (TypeError, ValueError):
                        pass
                payload["options"] = options

            session = await self._get_session()
            result: dict[str, Any] = {}
            first_attempt: dict[str, Any] | None = None
            for attempt in range(2):
                async with session.post(
                    f"{self.base_url}/api/generate",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=300),
                ) as resp:
                    if resp.status != 200:
                        error = await resp.text()
                        raise RuntimeError(f"Ollama error: {error}")
                    result = await resp.json()
                # Empty-content recovery: thinking ate the whole budget
                # (response empty, thinking present, done_reason=length).
                # Retry ONCE with a doubled budget (floor 2048).
                if (
                    attempt == 0
                    and not result.get("response")
                    and result.get("thinking")
                    and result.get("done_reason") == "length"
                ):
                    opts = dict(payload.get("options") or {})
                    try:
                        current = int(opts.get("num_predict") or 0)
                    except (TypeError, ValueError):
                        current = 0
                    retry_budget = self._retry_budget(current)
                    logger.warning(
                        "Ollama generate: thinking exhausted the %s-token budget "
                        "with empty response; retrying once with num_predict=%d",
                        current or "default",
                        retry_budget,
                    )
                    first_attempt = result
                    opts["num_predict"] = retry_budget
                    payload = {**payload, "options": opts}
                    continue
                break
            thinking = result.get("thinking", "")
            return {
                "response": result.get("response", ""),
                # Reasoning survives generate() too (T-PLT-141 parity with
                # chat()): /api/generate puts thinking at top level,
                # separate from response — dropping it made a
                # thinking-only completion look like an empty answer.
                "thinking": thinking,
                "reasoning_content": thinking,
                "model": model,
                "done": result.get("done", True),
                # Counters sum both attempts after a retry (T-PLT-143);
                # the duration/reason fields complete the chat() parity
                # T-PLT-141 claimed (it shipped without them).
                "eval_count": self._attempt_total(first_attempt, result, "eval_count"),
                "prompt_eval_count": self._attempt_total(
                    first_attempt, result, "prompt_eval_count"
                ),
                "total_duration": self._attempt_total(first_attempt, result, "total_duration"),
                "load_duration": result.get("load_duration"),
                "eval_duration": result.get("eval_duration"),
                "done_reason": result.get("done_reason"),
            }
        finally:
            self.clear_activity(model)

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------

    async def chat(
        self,
        messages: list[dict[str, Any]],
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
        Chat completion with Ollama, supporting tool calling and streaming.

        Args:
            messages: List of message dicts with 'role' and 'content'
            model: Model name
            tools: Optional list of tool definitions for function calling
            stream: Whether to stream the response
            think: Enable thinking mode (bool or "high"/"medium"/"low"/"max")
            format: Structured output format ("json" or JSON schema dict) -- Ollama 0.33+
            keep_alive: Keep model alive duration (e.g. "10m", 0, -1) -- Ollama 0.33 caching
            **kwargs: Additional options (num_ctx, temperature, etc. -- VRAM-aware caps apply)
              Pass options={...} as a nested dict or pack options directly into kwargs.

        Returns:
            Dictionary containing the response, or async iterator if streaming
        """
        if model is None:
            model = self._default_model

        # Extract options dict: support both options={...} as a named kwarg
        # and options packed into **kwargs (e.g. num_ctx, num_predict passed
        # directly by callers using **chat_options unpacking).
        options = kwargs.pop("options", None) or {}
        options.update(kwargs)

        if tools and not await self._supports_tools(model):
            logger.warning(
                "Model %s does not advertise the tools capability; sending without tool definitions",
                model,
            )
            tools = None
        if "num_ctx" not in options:
            options["num_ctx"] = 8192
        else:
            try:
                requested = int(options["num_ctx"])
                if requested > 8192:
                    logger.warning(
                        "num_ctx %d requested -- capping to 8192 for 8GB VRAM", requested
                    )
                    options["num_ctx"] = 8192
            except Exception:
                pass
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": stream,
        }
        if tools:
            payload["tools"] = tools
        # Thinking control: the documented field is top-level `think`
        # (bool or a level name from /api/show's `thinking.values`).
        # String levels like "low"/"high"/"max" are only meaningful
        # through `think`.
        if think is not None:
            payload["think"] = think
        if format is not None:
            payload["format"] = format
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        if options:
            # Thinking budget inflation (T-PLT-142): reasoning spends from
            # the same budget as the answer, so a caller-sized num_predict
            # mostly evaporates into the trace and returns empty content.
            # Inflate to max(requested*4, 1024) — generation stops at the
            # answer, so a larger ceiling costs nothing when thinking is
            # short. (Replaces the old flat +200, far too small against
            # measured 400-800+ token traces.)
            # Ollama uses `num_predict`, not `max_tokens` (that's an OpenAI
            # field Ollama ignores).
            opts = dict(options)
            max_tokens = opts.get("num_predict")
            if max_tokens is not None and think is not False:
                try:
                    opts["num_predict"] = self._thinking_budget(int(max_tokens))
                except (TypeError, ValueError):
                    pass
            payload["options"] = opts

        # Track last used model for VRAM manager
        self._last_model = model
        logger.info(
            "Ollama chat request: model=%s, stream=%s, tools=%d, think=%s [route=ollama]",
            model,
            stream,
            len(tools) if tools else 0,
            think,
        )

        if stream:
            return self._stream_chat(payload)
        else:
            return await self._chat_request(payload, model)

    async def _chat_request(self, payload: dict[str, Any], model: str) -> dict[str, Any]:
        """Non-streaming chat request."""
        logger.info("Starting Ollama non-stream request: model=%s", payload.get("model"))
        session = await self._get_session()

        async def _post(p: dict[str, Any]) -> dict[str, Any]:
            async with session.post(
                f"{self.base_url}/api/chat",
                json=p,
                timeout=aiohttp.ClientTimeout(total=300),
            ) as resp:
                if resp.status != 200:
                    error = await resp.text()
                    logger.error("Ollama non-stream error: status=%d, error=%s", resp.status, error)
                    raise RuntimeError(f"Ollama error: {error}")
                return await resp.json()

        result = await _post(payload)
        first_attempt = result
        message = result.get("message", {}) or {}
        # Empty-content recovery (T-PLT-142): thinking present + content
        # empty + done_reason=length means the trace ate the whole budget.
        # Retry ONCE with a doubled budget (floor 2048) — the production
        # pattern for this failure class. A still-empty retry returns as-is.
        if (
            not message.get("content")
            and message.get("thinking")
            and result.get("done_reason") == "length"
        ):
            opts = dict(payload.get("options") or {})
            try:
                current = int(opts.get("num_predict") or 0)
            except (TypeError, ValueError):
                current = 0
            retry_budget = self._retry_budget(current)
            logger.warning(
                "Ollama chat: thinking exhausted the %s-token budget with empty "
                "content; retrying once with num_predict=%d",
                current or "default",
                retry_budget,
            )
            opts["num_predict"] = retry_budget
            result = await _post({**payload, "options": opts})
            message = result.get("message", {}) or {}
        logger.info(
            "Ollama non-stream complete: content_len=%d, tool_calls=%d",
            len(message.get("content", "")),
            len(message.get("tool_calls", [])),
        )
        return {
            "model": result.get("model", model),
            "created_at": result.get("created_at"),
            "message": {
                "role": message.get("role", "assistant"),
                "content": message.get("content", ""),
                "tool_calls": message.get("tool_calls"),
            },
            "thinking": message.get("thinking", ""),
            "done": result.get("done", True),
            # Inference counters -- hardware_benchmark and the
            # "last inference took N tokens" display read these;
            # dropping them made eval_count silently absent. After a
            # retry they sum both attempts (T-PLT-143).
            "eval_count": self._attempt_total(first_attempt, result, "eval_count"),
            "prompt_eval_count": self._attempt_total(first_attempt, result, "prompt_eval_count"),
            "total_duration": self._attempt_total(first_attempt, result, "total_duration"),
            "load_duration": result.get("load_duration"),
            "eval_duration": result.get("eval_duration"),
            "done_reason": result.get("done_reason"),
        }

    async def _stream_chat(self, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        """Streaming chat request with tool call support."""
        logger.info("Starting Ollama stream request: model=%s", payload.get("model"))
        chunk_count = 0
        session = await self._get_session()
        async with session.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=aiohttp.ClientTimeout(total=300),
        ) as resp:
            if resp.status != 200:
                error = await resp.text()
                logger.error("Ollama stream error: status=%d, error=%s", resp.status, error)
                raise RuntimeError(f"Ollama error: {error}")

            async for line in resp.content:
                line = line.strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    # A malformed NDJSON line (truncated write, proxy noise)
                    # must not kill the whole stream — skip and continue.
                    logger.warning("Ollama stream: skipping malformed line: %r", line[:200])
                    continue
                chunk_count += 1
                yield chunk
        logger.info("Ollama stream complete: %d chunks received", chunk_count)

    # ------------------------------------------------------------------
    # Tool execution
    # ------------------------------------------------------------------

    async def execute_tool_call(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        tools_config: dict[str, Any],
    ) -> str:
        """
        Execute a tool call and return the result.

        Args:
            tool_name: Name of the tool to call
            arguments: Tool arguments
            tools_config: Configuration for available tools

        Returns:
            String result of the tool execution
        """
        built_in = self._get_built_in_tools()
        if tool_name in built_in:
            return await built_in[tool_name](**arguments)

        custom_tools = tools_config.get("custom_tools", {})
        if tool_name in custom_tools:
            return f"Custom tool '{tool_name}' executed with: {arguments}"

        return f"Unknown tool: {tool_name}"

    # ------------------------------------------------------------------
    # Storyboard generation
    # ------------------------------------------------------------------

    async def generate_storyboard(
        self,
        theme: str,
        model: str = "gemma4:e2b-it-qat",
        num_scenes: int = 5,
        *,
        use_structured_output: bool = True,
        num_ctx: int | None = None,
    ) -> dict[str, Any]:
        """
        Generate a structured storyboard prompt using LLM.

        Uses Ollama 0.33+ structured output (format=json) when available,
        with backward-compatible fallback to markdown stripping.

        Args:
            theme: The theme or concept for the storyboard
            model: Model to use (qwen2.5:3b, llama3.2, etc.)
            num_scenes: Target number of scenes (3-8)
            use_structured_output: If True, request format=json (Ollama 0.33+)
            num_ctx: Optional context window. VRAM-aware caps apply (see chat()).

        Returns:
            Dictionary containing:
                - scenes: List of scene objects
                - total_scenes: Total number of scenes
                - estimated_duration: Total estimated duration in seconds
                - style: Visual style
                - transitions: List of transitions
        """
        prompt = f"""Create a storyboard for: {theme}

Generate exactly {num_scenes} scenes. Make them creative and visually descriptive.
Each scene should have unique camera work and lighting suggestions."""

        messages = [
            {"role": "system", "content": self.STORYBOARD_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        chat_kwargs: dict[str, Any] = {}
        if use_structured_output:
            chat_kwargs["format"] = "json"
            chat_kwargs["think"] = False
        if num_ctx is not None:
            chat_kwargs["num_ctx"] = num_ctx

        result = await self.chat(messages, model=model, keep_alive="10m", **chat_kwargs)

        if not isinstance(result, dict):
            raise RuntimeError("Unexpected async iterator from non-streaming chat")
        response_text = result.get("message", {}).get("content", "")

        try:
            if "```json" in response_text:
                json_start = response_text.find("```json") + 7
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()
            elif "```" in response_text:
                json_start = response_text.find("```") + 3
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()

            storyboard = json.loads(response_text)
            return storyboard

        except json.JSONDecodeError as e:
            raise RuntimeError(
                f"Failed to parse LLM response as JSON: {e}\nResponse: {response_text}"
            ) from e

    # ------------------------------------------------------------------
    # Mock generation
    # ------------------------------------------------------------------

    async def _mock_generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Mock generation for testing without Ollama service.

        Returns a realistic mock storyboard response.
        """
        await asyncio.sleep(2)

        num_scenes = params.get("num_scenes", 5)
        theme = params.get("prompt", "A mysterious adventure")

        scene_templates = [
            {
                "title": "Opening Shot",
                "duration": 5,
                "camera": "wide shot",
                "lighting": "golden hour",
                "mood": "mysterious",
            },
            {
                "title": "Character Introduction",
                "duration": 8,
                "camera": "medium shot",
                "lighting": "soft fill",
                "mood": "dramatic",
            },
            {
                "title": "Action Sequence",
                "duration": 12,
                "camera": "tracking shot",
                "lighting": "high contrast",
                "mood": "intense",
            },
            {
                "title": "Climax",
                "duration": 15,
                "camera": "close-up",
                "lighting": "dramatic rim",
                "mood": "powerful",
            },
            {
                "title": "Resolution",
                "duration": 10,
                "camera": "wide shot",
                "lighting": "warm",
                "mood": "peaceful",
            },
            {
                "title": "Finale",
                "duration": 8,
                "camera": "aerial shot",
                "lighting": "sunset",
                "mood": "triumphant",
            },
            {
                "title": "Transition",
                "duration": 3,
                "camera": "panning",
                "lighting": "neutral",
                "mood": "neutral",
            },
            {
                "title": "Flashback",
                "duration": 6,
                "camera": "tilt up",
                "lighting": "desaturated",
                "mood": "nostalgic",
            },
        ]

        scenes = []
        for i in range(min(num_scenes, len(scene_templates))):
            template = scene_templates[i]
            scenes.append(
                {
                    "scene_number": i + 1,
                    "title": f"{template['title']}: {theme[:30]}",
                    "description": f"Visual depiction of {theme} with {template['mood']} atmosphere. "
                    f"Features dynamic composition with {template['camera']} framing.",
                    "duration_seconds": template["duration"],
                    "camera_angle": template["camera"],
                    "lighting": template["lighting"],
                    "mood": template["mood"],
                    "visual_elements": [
                        f"{theme.split()[0].lower()}-inspired backdrop",
                        f"{template['mood']}-colored atmosphere",
                        "dynamic shadow play",
                        "focal point composition",
                    ],
                    "narrative_purpose": f"Scene {i + 1} of {min(num_scenes, len(scene_templates))}",
                }
            )

        estimated_duration = sum(s["duration_seconds"] for s in scenes)

        return {
            "scenes": scenes,
            "total_scenes": len(scenes),
            "estimated_duration_seconds": estimated_duration,
            "style": "cinematic",
            "transitions": ["fade_in", "cut", "dissolve", "wipe"],
            "theme": theme,
            "model_used": "mock-model",
            "mock": True,
        }


# OllamaAdapter is instantiated lazily via AdapterRegistry.get_adapter("ollama")
# or directly by code that needs it. No module-level singleton is created so
# that Ollama remains an optional dependency — the app works fine without it.
