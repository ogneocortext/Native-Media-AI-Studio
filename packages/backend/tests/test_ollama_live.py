"""Live characterisation tests for the Ollama adapter.

These talk to a real Ollama server, so they skip automatically when none is
running (``NMA_OLLAMA_TESTS=1`` requires one, ``NMA_OLLAMA_URL`` repoints it).
They exist because the adapter had **no** coverage, and because what it depends
on are server behaviours rather than code behaviours:

  * with ``think=False`` the ``thinking`` key is **absent**, not empty;
  * ``tool_calls[].function.arguments`` is a **dict**, not a JSON string, which
    is what ``execute_tool_call``'s ``**arguments`` relies on;
  * an unknown model is HTTP 404 with ``{"error": ...}``;
  * an empty ``messages`` list is HTTP 200, *not* an error.

Pinning the last one matters: an empty conversation looks like success, so a
caller trusting `done` will happily persist nothing.

The model is chosen once per session and reused, because the first call pays a
model load - measured at 52 s here versus 0.7 s warm.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import urllib.request

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

OLLAMA_URL = os.environ.get("NMA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
FORCE = os.environ.get("NMA_OLLAMA_TESTS") == "1"


def _ollama_reachable() -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/version", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (FORCE or _ollama_reachable()),
        reason=f"no Ollama at {OLLAMA_URL} (set NMA_OLLAMA_TESTS=1 to require it)",
    ),
]


_ADAPTERS: list = []


def _adapter():
    """A fresh adapter, tracked so the autouse fixture can close its session."""
    from app.adapters.ollama import OllamaAdapter

    a = OllamaAdapter(base_url=OLLAMA_URL)
    _ADAPTERS.append(a)
    return a


def _post(payload: dict, timeout: float = 120.0) -> dict:
    """POST JSON to the live server and return the parsed body."""
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _is_remote(model: dict) -> bool:
    """True when a `/api/tags` entry proxies to ollama.com rather than being local.

    Ollama marks these with `remote_host`/`remote_model`. It matters here
    because a remote entry reports `size: 326`, which would win the
    "smallest local model" sort and then fail with HTTP 402 — measuring the
    network rather than the adapter under test.
    """
    return bool(model.get("remote_host") or model.get("remote_model"))


def _smallest_local_model(*, need_tools: bool = False) -> str | None:
    """Cheapest local text model, so the suite stays quick.

    Remote models are excluded by `remote_host`/`remote_model`, not by name,
    so a remote entry cannot be selected and turn the suite into a paid
    network call.

    `need_tools=True` restricts the choice to models that advertise the
    `tools` capability. Ollama 0.40.17 validates `tools` against the model's
    capabilities and answers HTTP 400 ("<model> does not support tools")
    instead of silently ignoring them, so the tool-call test must not pick a
    vision-only model such as `moondream` - the smallest local model overall,
    which is exactly what a plain size sort returns.

    Non-GGUF formats are excluded too: a manifest-only stub pulled from a
    raw-IP registry can carry `format: safetensors` + `runner: mlx` (seen
    2026-11-24 — a 254-byte "model" that 500s on Windows, which has no MLX
    runtime). `remote_host`/`remote_model` do not mark those, so the format
    check is the only guard.
    """
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=10) as r:
            models = json.loads(r.read().decode("utf-8")).get("models", [])
    except Exception:
        return None
    local = [
        m
        for m in models
        if not _is_remote(m)
        and "embed" not in m.get("name", "")
        and m.get("details", {}).get("format") == "gguf"
    ]
    if need_tools:
        local = [m for m in local if "tools" in (m.get("capabilities") or [])]
    if not local:
        return None
    return min(local, key=lambda m: int(m.get("size", 0)))["name"]


@pytest.fixture(scope="module")
def model() -> str:
    name = _smallest_local_model()
    if not name:
        pytest.skip("no local Ollama model available")
    return name


@pytest.fixture(scope="module")
def tool_model() -> str:
    """Smallest local model that advertises the `tools` capability.

    Separate from `model` because 0.40.17 rejects `tools` on a model without
    that capability (HTTP 400), and the smallest local model overall is
    vision-only on this host.
    """
    name = _smallest_local_model(need_tools=True)
    if not name:
        pytest.skip("no local tool-capable Ollama model available")
    return name


@pytest.fixture(autouse=True)
def _close_adapters():
    """Close each adapter's aiohttp session after the test.

    `_adapter()` is a fresh instance per call and each opens a `ClientSession`
    on first use. Without this, aiohttp logs "Unclosed connector" at
    interpreter shutdown - a genuine handle leak in the test, not in the
    adapter (which does expose `close()`).
    """
    yield
    created = list(_ADAPTERS)
    _ADAPTERS.clear()
    for adapter in created:
        asyncio.run(adapter.close())


def test_health_check_true_against_live_server():
    """Ollama must respond to /api/tags within the retry window.

    Under full-suite load Ollama may be temporarily busy (cold-starting a
    model ~52 s vs ~0.7 s warm, or processing a long generation). Retry up
    to 30 seconds total so a transient overload doesn't fail the test.
    """
    deadline = time.monotonic() + 30.0
    result = False
    last_exc = None
    while True:
        try:
            result = asyncio.run(_adapter().health_check())
            if result is True:
                return
        except Exception as exc:  # adapter may raise before returning False
            last_exc = exc
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        asyncio.run(asyncio.sleep(min(2.0, remaining)))
    assert result is True, f"Ollama did not recover within 30 s: {last_exc}"


def test_is_remote_detects_both_signals():
    """`remote_host`/`remote_model` are the only signals for a remote model."""
    assert _is_remote({"name": "x", "remote_host": "https://ollama.com"}) is True
    assert _is_remote({"name": "x", "remote_model": "y"}) is True
    assert _is_remote({"name": "llama3.2:3b", "size": 2019393189}) is False
    assert _is_remote({"name": "x"}) is False


def test_model_selection_never_returns_a_remote_model():
    """Local-only is a requirement, not a convenience.

    A remote entry reports `size: 326`, so without an explicit filter it wins
    the "smallest model" sort and the suite becomes a paid network call that
    fails with HTTP 402.
    """
    with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=10) as r:
        models = json.loads(r.read().decode("utf-8")).get("models", [])

    chosen = _smallest_local_model()
    if chosen is None:
        pytest.skip("no local model to select")
    entry = next(m for m in models if m.get("name") == chosen)
    assert not _is_remote(entry), f"selected a remote model: {chosen}"
    assert int(entry.get("size", 0)) > 1000, (
        "a remote entry reports size 326; picking one means the sort chose a "
        "remote model despite the filter"
    )


def test_chat_without_think_omits_the_thinking_key(model):
    """`think=False` removes the key entirely.

    A caller doing `msg["thinking"]` would raise; the adapter and frontend both
    use `.get(...)`, which is why this is worth pinning.
    """
    result = asyncio.run(
        _adapter().chat(
            messages=[{"role": "user", "content": "Reply with exactly: OK"}],
            model=model,
            think=False,
            num_predict=16,
        )
    )
    assert "message" in result
    msg = result["message"]
    assert isinstance(msg.get("content"), str)
    assert "thinking" not in msg, (
        "with think=False the server omits 'thinking'; a caller using [] would break"
    )
    assert msg.get("thinking", "") == ""


def test_chat_returns_done_and_counters(model):
    result = asyncio.run(
        _adapter().chat(
            messages=[{"role": "user", "content": "Reply with exactly: OK"}],
            model=model,
            think=False,
            num_predict=16,
        )
    )
    assert result.get("done") is True
    # eval_count is what the "last inference took N" display reads.
    assert isinstance(result.get("eval_count"), int)


def test_unknown_model_raises_runtime_error(model):
    """A bad model must raise, not return an empty result that looks like success.

    `_chat_request` raises `RuntimeError(f"Ollama error: {error}")` on a non-200,
    so the type is pinned rather than catching a blind `Exception`.
    """
    with pytest.raises(RuntimeError, match="Ollama error"):
        asyncio.run(
            _adapter().chat(
                messages=[{"role": "user", "content": "hi"}],
                model="definitely-not-a-real-model",
                think=False,
            )
        )


def test_empty_messages_is_accepted_by_the_server(model):
    """Characterisation: an empty conversation is HTTP 200, not an error.

    It looks like success and yields nothing, so a caller must not treat `done`
    alone as proof of a usable answer. Pinned so a change here is noticed.
    """
    body = _post({"model": model, "messages": [], "stream": False, "think": False})
    assert body.get("message", {}).get("content", "") == ""


def test_tool_call_arguments_arrive_as_a_dict(tool_model):
    """`execute_tool_call` does `**arguments`, which requires a dict.

    If a server ever returned a JSON *string* here, every tool call would raise
    TypeError. This pins the shape the adapter depends on.

    Uses `tool_model`, not `model`: Ollama 0.40.17 answers HTTP 400
    "<model> does not support tools" for a model that does not advertise the
    capability, so the smallest local model (vision-only here) cannot serve
    this test.
    """
    body = _post(
        {
            "model": tool_model,
            "messages": [{"role": "user", "content": "What is 2+2? Use the calculator."}],
            "stream": False,
            "think": False,
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "calculator",
                        "description": "Evaluate arithmetic",
                        "parameters": {
                            "type": "object",
                            "properties": {"expression": {"type": "string"}},
                            "required": ["expression"],
                        },
                    },
                }
            ],
            "options": {"num_predict": 48},
        }
    )
    calls = body.get("message", {}).get("tool_calls")
    if not calls:
        pytest.skip("model declined to call the tool; shape not observable")
    fn = calls[0]["function"]
    assert isinstance(fn["arguments"], dict), (
        "execute_tool_call uses **arguments, which breaks on a JSON string"
    )
    # Splattable is the real contract, not merely "is a dict".

    def _sink(**kwargs):
        return kwargs

    assert _sink(**fn["arguments"]) == fn["arguments"]


def test_execute_tool_call_splats_arguments():
    """The built-in calculator path proves `**arguments` works end to end."""
    out = asyncio.run(_adapter().execute_tool_call("calculator", {"expression": "2+2"}, {}))
    assert out is not None


def test_unknown_tool_returns_a_marker_string_not_an_exception():
    """Characterisation: an unknown tool does NOT raise.

    `execute_tool_call` ends with `return f"Unknown tool: {tool_name}"`, so a
    caller that never checks the result will feed that sentence back to the model
    as a successful tool result. My first version of this test asserted a raise,
    which was the test being wrong about the contract rather than the code
    disagreeing. Pinned so a future change to raising is noticed.
    """
    out = asyncio.run(_adapter().execute_tool_call("no_such_tool", {}, {}))
    assert isinstance(out, str)
    assert out.startswith("Unknown tool")
