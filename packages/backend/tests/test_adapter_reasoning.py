"""Unit tests for Bolt-era reasoning handling in the local-model adapters.

Covers:
- ``thinking`` is preserved from the response (not dropped) -- Ollama uses
  ``message.thinking``, not OpenAI's ``reasoning_content``
- ``think`` param maps to the documented top-level ``think`` field only
  (no undocumented ``chat_template_kwargs``)
- Thinking-budget inflation (max(requested*4, 1024)) applied to
  ``num_predict``/``max_tokens`` when thinking is on -- Ollama uses
  ``num_predict``, not OpenAI's ``max_tokens``
- Empty-content recovery: thinking present + content empty +
  done_reason/finish_reason="length" retries once with a doubled
  budget (floor 2048) instead of returning an empty answer
- Route truth: each chat call logs the serving route

These tests mock the HTTP layer so they run without a live Ollama/Atomic
server.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

REPO_ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
import sys

sys.path.insert(0, str(REPO_ROOT))


class _FakeResponse:
    """Minimal aiohttp-like response mock."""

    def __init__(self, payload: dict[str, Any], status: int = 200):
        self.status = status
        self._payload = payload

    async def json(self) -> dict[str, Any]:
        return self._payload

    async def text(self) -> str:
        return json.dumps(self._payload)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeSession:
    """Minimal aiohttp-like session mock (supports get and post).

    ``payload`` may be a list: each POST pops the next queued response
    (the last one repeats), which lets retry-on-empty tests script a
    truncated first response followed by a complete second one.
    """

    def __init__(self, payload: dict[str, Any] | list[dict[str, Any]], status: int = 200):
        self._queue = list(payload) if isinstance(payload, list) else [payload]
        self._payload = self._queue[0]
        self.status = status
        self.last_payload: dict[str, Any] | None = None
        self.last_url: str | None = None
        self.posts = 0

    def get(self, url: str, **kwargs):
        self.last_url = url
        return _FakeResponse(self._queue[0], self.status)

    def post(self, url: str, *, json: Any = None, **kwargs):
        self.last_url = url
        self.last_payload = json
        self.posts += 1
        if len(self._queue) > 1:
            return _FakeResponse(self._queue.pop(0), self.status)
        return _FakeResponse(self._queue[0], self.status)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


async def _run_with_mock(adapter_cls, base_url: str, payload: dict[str, Any], status: int, coro):
    """Run ``coro(adapter, session)`` with ``get_shared_session`` mocked."""
    session = _FakeSession(payload, status)
    with patch("app.adapters.adapter_base.get_shared_session", new=AsyncMock(return_value=session)):
        adapter = adapter_cls(base_url=base_url)
        return await coro(adapter, session)


# ---------------------------------------------------------------------------
# Atomic Chat adapter
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_atomic_preserves_reasoning_content():
    """``reasoning_content`` from the response surfaces at the result top level."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    resp_payload = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "created": 1730000000,
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "10",
                    "reasoning_content": "Step 1: divide both sides by 2",
                },
            }
        ],
        "usage": {"prompt_tokens": 11, "completion_tokens": 42, "total_tokens": 53},
    }

    async def _coro(adapter, session):
        result = await adapter.chat(
            messages=[{"role": "user", "content": "What is 2 * 5?"}],
            think=True,
        )
        return result

    result = await _run_with_mock(
        AtomicChatAdapter,
        "http://127.0.0.1:1337",
        resp_payload,
        200,
        _coro,
    )

    assert result["reasoning_content"] == "Step 1: divide both sides by 2"
    assert result["message"]["content"] == "10"
    assert result["model"] == "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M"
    # Usage counters surface in the Ollama-adapter shape (eval/prompt counts)
    # so hardware_benchmark-style consumers work identically on both adapters.
    assert result["prompt_eval_count"] == 11
    assert result["eval_count"] == 42
    assert result["usage"]["total_tokens"] == 53


@pytest.mark.asyncio
async def test_atomic_maps_think_to_chat_template_kwargs():
    """``think=True`` becomes ``chat_template_kwargs: {"enable_thinking": True}``."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    resp_payload = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "created": 1730000000,
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
        )
        return session

    session = await _run_with_mock(
        AtomicChatAdapter,
        "http://127.0.0.1:1337",
        resp_payload,
        200,
        _coro,
    )

    payload = session.last_payload
    assert payload is not None
    assert payload.get("chat_template_kwargs") == {"enable_thinking": True}


@pytest.mark.asyncio
async def test_atomic_think_false_disable_reasoning():
    """``think=False`` becomes ``chat_template_kwargs: {"enable_thinking": False}``."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    resp_payload = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "created": 1730000000,
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=False,
        )
        return session

    session = await _run_with_mock(
        AtomicChatAdapter,
        "http://127.0.0.1:1337",
        resp_payload,
        200,
        _coro,
    )

    payload = session.last_payload
    assert payload is not None
    assert payload.get("chat_template_kwargs") == {"enable_thinking": False}


@pytest.mark.asyncio
async def test_atomic_no_think_omits_chat_template_kwargs():
    """When ``think`` is None, no ``chat_template_kwargs`` key is sent."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    resp_payload = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "created": 1730000000,
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
        )
        return session

    session = await _run_with_mock(
        AtomicChatAdapter,
        "http://127.0.0.1:1337",
        resp_payload,
        200,
        _coro,
    )

    payload = session.last_payload
    assert payload is not None
    assert "chat_template_kwargs" not in payload


@pytest.mark.asyncio
async def test_atomic_adds_reasoning_headroom():
    """``max_tokens`` inflates to max(requested*4, 1024) when thinking is on."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    resp_payload = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "created": 1730000000,
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
            options={"max_tokens": 60},
        )
        return session

    session = await _run_with_mock(
        AtomicChatAdapter,
        "http://127.0.0.1:1337",
        resp_payload,
        200,
        _coro,
    )

    payload = session.last_payload
    assert payload is not None
    # Generation options go TOP-LEVEL (OpenAI shape): Atomic Chat's
    # llama-server ignores a nested `options` object (measured 2026-12-12:
    # nested max_tokens=5 generated 529 tokens; top-level honored exactly).
    assert "options" not in payload
    assert payload.get("max_tokens") == 1024, (
        f"expected max_tokens 1024 (max(60*4, 1024) inflation), got {payload.get('max_tokens')}"
    )


@pytest.mark.asyncio
async def test_atomic_no_headroom_when_think_false():
    """No headroom added when ``think=False``."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    resp_payload = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "created": 1730000000,
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=False,
            options={"max_tokens": 60},
        )
        return session

    session = await _run_with_mock(
        AtomicChatAdapter,
        "http://127.0.0.1:1337",
        resp_payload,
        200,
        _coro,
    )

    payload = session.last_payload
    assert payload is not None
    assert "options" not in payload
    assert payload.get("max_tokens") == 60


# ---------------------------------------------------------------------------
# Ollama adapter
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ollama_preserves_thinking():
    """Ollama ``message.thinking`` surfaces at the result top level as ``thinking``."""
    from app.adapters.ollama_adapter import OllamaAdapter

    resp_payload = {
        "model": "qwen3.5:4b",
        "created_at": "2026-11-01T00:00:00Z",
        "message": {
            "role": "assistant",
            "content": "10",
            "thinking": "Step 1: divide both sides by 2",
        },
        "done": True,
    }

    async def _coro(adapter, session):
        result = await adapter.chat(
            messages=[{"role": "user", "content": "What is 2 * 5?"}],
            think=True,
        )
        return result

    result = await _run_with_mock(
        OllamaAdapter,
        "http://127.0.0.1:11434",
        resp_payload,
        200,
        _coro,
    )

    assert result["thinking"] == "Step 1: divide both sides by 2"
    assert result["message"]["content"] == "10"


@pytest.mark.asyncio
async def test_ollama_think_uses_documented_field_only():
    """Ollama ``think=True`` sends only the documented top-level ``think`` field,
    not the undocumented ``chat_template_kwargs``."""
    from app.adapters.ollama_adapter import OllamaAdapter

    resp_payload = {
        "model": "qwen3.5:4b",
        "created_at": "2026-11-01T00:00:00Z",
        "message": {"role": "assistant", "content": "ok"},
        "done": True,
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
        )
        return session

    session = await _run_with_mock(
        OllamaAdapter,
        "http://127.0.0.1:11434",
        resp_payload,
        200,
        _coro,
    )

    payload = session.last_payload
    assert payload is not None
    assert payload.get("think") is True
    assert "chat_template_kwargs" not in payload, (
        "chat_template_kwargs is not a documented /api/chat field and must not be sent"
    )


@pytest.mark.asyncio
async def test_ollama_adds_reasoning_headroom():
    """Ollama ``num_predict`` inflates to max(requested*4, 1024) when thinking is on."""
    from app.adapters.ollama_adapter import OllamaAdapter

    resp_payload = {
        "model": "qwen3.5:4b",
        "created_at": "2026-11-01T00:00:00Z",
        "message": {"role": "assistant", "content": "ok"},
        "done": True,
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
            options={"num_predict": 60},
        )
        return session

    session = await _run_with_mock(
        OllamaAdapter,
        "http://127.0.0.1:11434",
        resp_payload,
        200,
        _coro,
    )

    payload = session.last_payload
    assert payload is not None
    opts = payload.get("options", {})
    assert opts.get("num_predict") == 1024, (
        f"expected num_predict 1024 (max(60*4, 1024) inflation), got {opts.get('num_predict')}"
    )


# ---------------------------------------------------------------------------
# Route truth logging
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_atomic_logs_route_atomic_chat(caplog):
    """Atomic chat logs include [route=atomic-chat]."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    resp_payload = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "created": 1730000000,
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
        )

    await _run_with_mock(
        AtomicChatAdapter,
        "http://127.0.0.1:1337",
        resp_payload,
        200,
        _coro,
    )

    route_logs = [r for r in caplog.records if "route=atomic-chat" in r.getMessage()]
    assert route_logs, "expected a log line containing [route=atomic-chat]"


@pytest.mark.asyncio
async def test_ollama_logs_route_ollama(caplog):
    """Ollama chat logs include [route=ollama]."""
    from app.adapters.ollama_adapter import OllamaAdapter

    resp_payload = {
        "model": "qwen3.5:4b",
        "created_at": "2026-11-01T00:00:00Z",
        "message": {"role": "assistant", "content": "ok"},
        "done": True,
    }

    async def _coro(adapter, session):
        await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
        )

    await _run_with_mock(
        OllamaAdapter,
        "http://127.0.0.1:11434",
        resp_payload,
        200,
        _coro,
    )

    route_logs = [r for r in caplog.records if "route=ollama" in r.getMessage()]
    assert route_logs, "expected a log line containing [route=ollama]"


# ---------------------------------------------------------------------------
# Streaming seam: Atomic Chat reasoning_content must survive the API layer
# ---------------------------------------------------------------------------


class _AtomicStreamAdapter:
    """Fake adapter yielding Atomic-shaped streaming chunks
    (message.reasoning_content, no message.thinking)."""

    async def chat(self, **kwargs):
        async def gen():
            yield {
                "message": {"role": "assistant", "content": "", "reasoning_content": "think step"},
                "done": False,
            }
            yield {
                "message": {"role": "assistant", "content": "the answer"},
                "done": False,
            }
            yield {"message": {"role": "assistant", "content": ""}, "done": True}

        return gen()


@pytest.mark.asyncio
async def test_stream_events_carry_atomic_reasoning_content():
    import json

    from app.api.integrations_ollama import _stream_chat_events

    events = [
        ev
        async for ev in _stream_chat_events(
            _AtomicStreamAdapter(),
            messages=[{"role": "user", "content": "hi"}],
            model="nemotron-bolt",
            tools=[],
            think=True,
            ollama_options={},
            max_tool_calls=1,
            tool_adapter=None,
            message="hi",
        )
    ]

    content_events = [json.loads(ev["data"]) for ev in events if ev["event"] == "content"]
    thinking_payloads = [
        d for d in content_events if d.get("thinking") or d.get("reasoning_content")
    ]
    assert thinking_payloads, f"streaming dropped Atomic reasoning_content: {content_events}"
    assert thinking_payloads[0]["reasoning_content"] == "think step"
    assert any(d.get("content") == "the answer" for d in content_events)


@pytest.mark.asyncio
async def test_ollama_generate_preserves_thinking_and_counts():
    """/api/generate thinking surfaces in generate()'s return (parity with chat).

    Measured live on Ollama 0.40.22: /api/generate returns top-level
    ``thinking`` separate from ``response``; generate() dropped it, so a
    thinking-only completion looked like an empty answer (T-PLT-141).
    """
    from app.adapters.ollama_adapter import OllamaAdapter

    resp_payload = {
        "model": "qwen3.5:4b",
        "response": "The sky is blue.",
        "thinking": "Step 1: Rayleigh scattering...",
        "done": True,
        "done_reason": "stop",
        "eval_count": 42,
        "prompt_eval_count": 11,
        "total_duration": 123456,
        "load_duration": 111,
        "eval_duration": 222,
    }

    async def _coro(adapter, session):
        return await adapter.generate({"prompt": "why is the sky blue?", "think": True})

    result = await _run_with_mock(
        OllamaAdapter,
        "http://127.0.0.1:11434",
        resp_payload,
        200,
        _coro,
    )

    assert result["response"] == "The sky is blue."
    assert result["thinking"] == "Step 1: Rayleigh scattering..."
    assert result["reasoning_content"] == "Step 1: Rayleigh scattering..."
    assert result["eval_count"] == 42
    assert result["prompt_eval_count"] == 11
    # Full chat() parity incl. the fields T-PLT-141 shipped without
    # (total_duration was added by that commit but never asserted;
    # load/eval durations and done_reason arrived in T-PLT-143).
    assert result["total_duration"] == 123456
    assert result["load_duration"] == 111
    assert result["eval_duration"] == 222
    assert result["done_reason"] == "stop"


# ---------------------------------------------------------------------------
# Empty-content recovery: thinking exhausted the budget (T-PLT-142)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_atomic_retries_when_thinking_exhausts_budget():
    """Empty content + reasoning + finish_reason=length -> one retry at
    doubled budget (floor 2048), second response returned."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    first = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "long thought",
                },
                "finish_reason": "length",
            }
        ],
        "usage": {"prompt_tokens": 30, "completion_tokens": 1024},
    }
    second = {
        "model": "nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "the answer",
                    "reasoning_content": "short",
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 30, "completion_tokens": 42},
    }

    async def _coro(adapter, session):
        result = await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
            options={"max_tokens": 60},
        )
        return result, session

    result, session = await _run_with_mock(
        AtomicChatAdapter, "http://127.0.0.1:1337", [first, second], 200, _coro
    )

    assert session.posts == 2
    # First attempt inflated 60 -> 1024; retry doubles it (floor 2048).
    assert session.last_payload["max_tokens"] == 2048
    assert result["message"]["content"] == "the answer"
    assert result["finish_reason"] == "stop"
    # Usage sums BOTH attempts (T-PLT-143): the retry really spent the
    # first attempt's 1024 completion tokens too.
    assert result["eval_count"] == 1024 + 42
    assert result["prompt_eval_count"] == 30 + 30
    assert result["usage"]["completion_tokens"] == 1024 + 42


@pytest.mark.asyncio
async def test_ollama_chat_retries_when_thinking_exhausts_budget():
    """Ollama chat: content="" + thinking + done_reason=length -> retry once
    with doubled num_predict, second response returned."""
    from app.adapters.ollama_adapter import OllamaAdapter

    first = {
        "model": "qwen3.5:4b",
        "message": {"role": "assistant", "content": "", "thinking": "long thought"},
        "done": True,
        "done_reason": "length",
        "eval_count": 1024,
        "prompt_eval_count": 11,
    }
    second = {
        "model": "qwen3.5:4b",
        "message": {"role": "assistant", "content": "the answer", "thinking": "short"},
        "done": True,
        "done_reason": "stop",
        "eval_count": 42,
        "prompt_eval_count": 11,
    }

    async def _coro(adapter, session):
        result = await adapter.chat(
            messages=[{"role": "user", "content": "hi"}],
            think=True,
            options={"num_predict": 60},
        )
        return result, session

    result, session = await _run_with_mock(
        OllamaAdapter, "http://127.0.0.1:11434", [first, second], 200, _coro
    )

    assert session.posts == 2
    assert session.last_payload["options"]["num_predict"] == 2048
    assert result["message"]["content"] == "the answer"
    # Counters sum BOTH attempts (T-PLT-143).
    assert result["eval_count"] == 1024 + 42
    assert result["prompt_eval_count"] == 11 + 11


@pytest.mark.asyncio
async def test_ollama_generate_retries_when_thinking_exhausts_budget():
    """/api/generate: response="" + thinking + done_reason=length -> retry
    once with doubled num_predict."""
    from app.adapters.ollama_adapter import OllamaAdapter

    first = {
        "model": "qwen3.5:4b",
        "response": "",
        "thinking": "long thought",
        "done": True,
        "done_reason": "length",
        "eval_count": 1024,
        "prompt_eval_count": 5,
    }
    second = {
        "model": "qwen3.5:4b",
        "response": "the answer",
        "thinking": "short",
        "done": True,
        "done_reason": "stop",
        "eval_count": 42,
        "prompt_eval_count": 7,
    }

    async def _coro(adapter, session):
        result = await adapter.generate(
            {"prompt": "hi", "think": True, "options": {"num_predict": 60}}
        )
        return result, session

    result, session = await _run_with_mock(
        OllamaAdapter, "http://127.0.0.1:11434", [first, second], 200, _coro
    )

    assert session.posts == 2
    assert session.last_payload["options"]["num_predict"] == 2048
    assert result["response"] == "the answer"
    # Counters sum BOTH attempts (T-PLT-143).
    assert result["eval_count"] == 1024 + 42
    assert result["prompt_eval_count"] == 5 + 7


# ---------------------------------------------------------------------------
# Atomic health ping stays cheap (T-PLT-141 contract, covered T-PLT-143)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_atomic_health_ping_disables_thinking():
    """The health-check POST must carry enable_thinking=False and a
    2-token cap, so the ping cannot spend its budget on a reasoning
    episode. T-PLT-141 shipped this with live-only coverage; this test
    is the regression net."""
    from app.adapters.atomic_chat import AtomicChatAdapter

    models_payload = {"data": [{"id": "bolt-model"}]}

    async def _coro(adapter, session):
        ok = await adapter._health_check_attempt()
        return ok, session

    ok, session = await _run_with_mock(
        AtomicChatAdapter, "http://127.0.0.1:1337", models_payload, 200, _coro
    )

    assert ok is True
    assert session.posts == 1
    assert session.last_payload["model"] == "bolt-model"
    assert session.last_payload["max_tokens"] == 2
    assert session.last_payload["chat_template_kwargs"] == {"enable_thinking": False}
