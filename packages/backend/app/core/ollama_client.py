"""
Shared Ollama HTTP helpers.

Consolidates the per-request ``aiohttp.ClientSession()`` blocks and
endpoint URLs previously duplicated across:
- ``api/integrations_generation.py`` (``/api/chat`` enrich, ``/api/embed`` x3)
- ``api/integrations_config.py`` (``/api/tags`` x2)
- ``api/integrations_misc.py`` (``/api/generate`` x2)
- ``api/audio.py`` (``/api/chat`` section labeling)
- ``adapters/ollama.py`` falls back to its own instance session, but the
  URL builders here keep endpoint paths consistent.

All calls share one module-level session (same rationale as
``core/comfyui_client.get_shared_session`` -- see
knowledge-library/technical/backend-debugging-guide.md section Adapter Connection Reuse).

Ollama 0.40.14 compatibility note (2026-11-03):
   - OpenAI-compatible endpoints (/v1/chat/completions, /v1/completions,
     /v1/responses) no longer override model-packaged temperature/top_p
     when clients omit them — they now use the model's own defaults
     instead of 1.0. This module calls Ollama's **native** /api/chat and
     /api/generate endpoints, which were never affected by this change.
   - All callers pass ``temperature`` explicitly in ``extra``/``options``
     where it matters, so explicit values continue to override model
     defaults under 0.40.14. No code change required for 0.40.14.

Ollama 0.40.17 compatibility note (2026-11-21, verified live):
   - ``/api/chat`` now **validates ``tools`` against the model's advertised
     capabilities** and returns HTTP 400 ``<model> does not support tools``
     instead of silently ignoring the definitions. Callers must gate on
     ``capabilities`` (via ``get_model_capabilities`` / the ``supports_tools``
     flag) before attaching tools; the adapter already does this in
     ``ollama_adapter._supports_tools``.
   - Tool-parameter JSON-Schema keywords Ollama does not model (``minimum``,
     ``maximum``, ``exclusiveMinimum``/``exclusiveMaximum``, ``multipleOf``,
     ``default``, ``format``, ``pattern``, ``minLength``/``maxLength``,
     ``minItems``/``maxItems``, ``const``) are now **preserved and reach the
     model** instead of being dropped at parse time (upstream #17142).
     Constraints no longer need duplicating into the parameter description.
   - No endpoints added or removed; ``details.runner`` is still ``ggml``/
     ``llamacpp`` on this Windows build.

Ollama 0.40.18 compatibility note (2026-11-24, verified live):
   - Engine-level release only (llama.cpp b12651, MLX runner helpers,
     Inkling 2 decode) — none of it touches this Windows ``ggml``/
     ``llamacpp`` build's API surface. No endpoints, fields, or
     capabilities changed; every note above still stands. Probe exits 0
     and ``test_ollama_live.py`` passes 10/10 against the live server.

Ollama 0.40.19 compatibility note (2026-11-28, verified live):
   - Engine-level release only (inkling2 faster short histories / draft
     proposals / conv snapshots, mlxrunner compact Engram history
     buffers, llama-server bump) — no API surface change on this
     Windows ``ggml``/``llamacpp`` build. No endpoints, fields, or
     capabilities changed; every note above still stands.

Ollama 0.40.20-0.40.21 compatibility note (2026-12-04, verified live):
   - 0.40.20: llama-server bump only — no API surface change relevant
     to this repo's native endpoints.
   - 0.40.21: **`/api/show` now includes a `licenses` field** — the only
     client-facing API-surface addition since 0.40.18 that this repo
     could use. Qwen4-35B-A3B model now available in the Ollama library
     (cloud model; not pulled locally — 8 GB VRAM budget). llama.cpp
     bump b12973 and `sm120` CUDA WOA preset (Blackwell; not relevant
     to GTX 1070 Ti sm_61). No breaking changes: `think: false`,
     capability-gating, tool-keyword preservation, and all `format`/
     structured output behaviour below is unchanged.
   - No endpoints added or removed; ``details.runner`` is still
     ``ggml``/``llamacpp`` on this Windows build.

Ollama 0.40.22 compatibility note (2026-12-11, verified live):
   - Smoke-verified on this rig (Windows, GTX 1070 Ti sm_61): ``/api/tags``,
      ``/api/embed`` (nomic-embed-text:v1.5 dim 768, embeddinggemma-2:270m
      dim 768), ``/api/show`` (``licenses`` present, capabilities intact,
      ``details.runner`` still ``llamacpp`` where reported), and
      ``/api/chat`` on llama3.1:8b — Pascal sm_61 remains in the Windows
      CUDA build despite the llama.cpp bumps and the added B300 sm103
      preset. No endpoints, fields, or capabilities changed.
   - EmbeddingGemma 2 **image** embeddings now use the reference
      280-token budget (better similarity to the original model). This
      repo's embedding use is text-only (retrieval), so no code change;
      text-vector dims verified unchanged above. If the fallback
      embedder's cached index was built pre-0.40.22, re-indexing remains
      cheap insurance — the primary embedder (nomic) is unaffected.
   - Everything else in 0.40.22 is MLX/Apple (conversation paging,
      DeepSeek V4.1 Flash, Inkling) or Go-SDK/desktop-app reporting —
      not applicable to this Windows rig or its Python native clients.

Ollama 0.40.23 compatibility note (2026-12-14, verified live):
   - Nemotron 3.5 Decision 8B added to the library — decision models that
      return yes/no probabilities and scores instead of generated text.
      This repo already gates on the ``decision`` capability via
      ``normalize_capabilities`` / ``_DECISION_ONLY_BLOCKED``, and the
      adapter's ``_supports_tools`` already excludes decision models from
      tool routing. No code change required; decision models simply
      advertise ``decision`` (not ``chat``/``tools``/``thinking``) in
      ``/api/show`` capabilities.
   - Engine-level release only otherwise; no endpoint, field, or
      capability change on this Windows ``ggml``/``llamacpp`` build.

Ollama 0.40.24 compatibility note (2026-12-17, verified live):
   - MolmoWeb2 browser agents (Ai2's open browser agents, 2B/4B/9B/27B)
      added to the library — a new model family, not an API change.
      No code change required; they appear as ordinary ``/api/tags``
      entries and are routed like any other model.
   - More reliable tool calling through the OpenAI-compatible
      (``/v1/*``) API. This repo calls Ollama's **native** ``/api/chat``
      and ``/api/generate`` endpoints, which were unaffected.
   - Qwen models no longer return an error when a reply contains a
      malformed tool call and no tools were requested — server-side
      fix, no client change required.
   - No endpoints, fields, or capabilities changed on this Windows
      build.

Ollama 0.40.25 compatibility note (2026-12-19, verified live):
   - NemoChonk (Mistral 5) with quantized trunk import in the MLX
      runner — Apple Silicon only, not applicable to this Windows
      ``ggml``/``llamacpp`` build.
   - Skip opening a browser for signin on headless Linux — not
      applicable to this Windows rig.
   - llama.cpp version bump b13494 — engine-level, no API surface
      change. ``details.runner`` is still ``ggml``/``llamacpp`` here.
   - muse-glimmer-1.5 model added — a new model entry, not an API
      change.
   - The ``/api/embed`` endpoint accepts a ``dimensions`` parameter for
      server-side truncation of embedding vectors. This module now
      passes ``dimensions`` when ``expected_dim`` is set, so Ollama
      truncates server-side instead of the client rejecting and
      falling back. See ``embed_text_raw`` / ``embed_text``.
   - No breaking changes: ``think: false``, capability-gating,
      tool-keyword preservation, and all ``format``/structured output
      behaviour below is unchanged.
   - ``details.runner`` is still ``ggml``/``llamacpp`` on this
      Windows build.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import aiohttp

from . import http as _http
from .config import config
from .urls import ollama_url

logger = logging.getLogger(__name__)

_SESSION_KEY = "ollama"

#: Embedding model warm-up state. Ollama's /api/embed has no persistent
#: server-side "loaded" flag for embedding models the way chat models do, so we
#: track warm-up client-side: the first /api/embed call for a given model pays
#: cold-start latency; subsequent calls are warm.
_embed_warmed_up: set[str] = set()

#: Ordered list of embedding models to try. Primary first, then fallbacks.
#: All produce 768-dim vectors so they are interchangeable in the vector index.
_EMBED_MODEL_FALLBACKS: tuple[str, ...] = (
    "nomic-embed-text:v1.5",
    "embeddinggemma-2:270m",
)

#: In-memory capture of Ollama /api/pull progress events, keyed by model name.
#: Each entry holds the most recent NDJSON event from the pull stream so the
#: frontend can query download progress beyond a binary success/error.
_PULL_PROGRESS: dict[str, dict[str, Any]] = {}

#: Logger for pull progress events (writes to ollama.log via the
#: app.adapters.ollama handler configured in logging_config.py).
pull_logger = logging.getLogger("app.adapters.ollama")

#: Concurrency cap for batched embedding during indexing. Ollama /api/embed is
#: a lightweight local round trip; modest parallelism speeds up indexing without
#: overwhelming the GPU.
_EMBED_BATCH_CONCURRENCY = 4


async def get_shared_session() -> aiohttp.ClientSession:
    """Module-level shared session for stateless Ollama API routes.

    Backed by the ``core.http`` registry (per-service tuning lives there).
    """
    return await _http.get_shared_session(_SESSION_KEY, **_http.session_defaults(_SESSION_KEY))


async def close_shared_session() -> None:
    """Close the shared session (app shutdown)."""
    await _http.close_shared_session(_SESSION_KEY)


async def _post_json(path: str, payload: dict[str, Any], timeout: float) -> tuple[int, str] | None:
    """POST ``path`` with a JSON body; returns ``(status, body_text)``.

    Returns None on transport failure or timeout (logged at debug). The
    caller decides what a non-200 means and parses the body — this keeps
    one place owning the session + dual-timeout boilerplate instead of
    repeating it in every endpoint helper. The outer ``asyncio.timeout``
    bounds session acquisition plus the whole exchange; the inner
    ``ClientTimeout`` bounds the request itself.
    """
    try:
        session = await get_shared_session()
        async with (
            asyncio.timeout(timeout),
            session.post(
                ollama_url(path),
                json=payload,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            return resp.status, await resp.text()
    except Exception as e:
        logger.debug("Ollama %s failed: %s", path, e)
        return None


def _json_body(body: str) -> dict[str, Any] | None:
    """Parse a response body as a JSON object; None on malformed input."""
    try:
        data = json.loads(body)
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


async def list_models(timeout: float = 10) -> list[dict] | None:
    """GET ``/api/tags``; returns the model list or None on failure.

    Distinguishes connection-refused (Ollama not running) from HTTP errors so
    callers can surface the right message to the user.

    Bounded by ``asyncio.timeout(timeout)``."""
    try:
        session = await get_shared_session()
        async with (
            asyncio.timeout(timeout),
            session.get(
                ollama_url("/api/tags"),
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            if resp.status != 200:
                logger.warning(
                    "Ollama /api/tags returned HTTP %s; is the server at %s reachable?",
                    resp.status,
                    ollama_url(),
                )
                return None
            data = await resp.json()
            return data.get("models", [])
    except aiohttp.ClientConnectorError as e:
        logger.warning(
            "Ollama /api/tags connection refused: Ollama server may not be running at %s (%s)",
            ollama_url(),
            e,
        )
        return None
    except Exception as e:
        logger.debug("Ollama /api/tags failed: %s", e)
        return None


def estimate_model_vram_mb(model_name: str, model_size_bytes: int | None = None) -> int:
    """Estimate VRAM from Ollama's reported model size when available.

    Name heuristics remain as a fallback for older API responses, but actual
    GGUF sizes are much more accurate for quant variants (q4, e2b, 4b, 8b).
    """
    if model_size_bytes and model_size_bytes > 0:
        # Runtime needs more than the disk/weights size for KV cache and
        # buffers. Keep a conservative 1.5x multiplier for the 8GB workstation.
        return round(model_size_bytes / (1024 * 1024) * 1.5)
    name = model_name.lower()
    if "70b" in name:
        return 40000
    if "34b" in name:
        return 20000
    if "13b" in name:
        return 8000
    if "7b" in name:
        return 5000
    if "3b" in name:
        return 3000
    if "1.5b" in name or "1b" in name:
        return 2000
    return 4000


# ---------------------------------------------------------------------------
# Model capabilities (Ollama >= 0.5 exposes these; required to be correct here)
# ---------------------------------------------------------------------------
#
# These used to be guessed from the model *name*, and the guesses were wrong.
# Measured against `/api/show` on the 17 models installed on this workstation:
#   - 4 models were reported as NOT vision-capable when they are
#     (qwen3.5:9b, qwen3.5:4b, ornith-1.5:9b) -
#     every one a false negative, so working models were hidden from the user.
#   - `tools` and `thinking` were never reported for ANY model, because no name
#     heuristic emitted them. Both are real capabilities in `/api/show`.
#   - `audio` (gemma4) and `decision` (0.35 decision models) were unknown here.
#
# `/api/show` is authoritative and cheap locally, so the name heuristic is now only
# a fallback for when the call fails - which does happen: at least one remote model
# in `/api/tags` returns an error from `/api/show`, because the model lives on
# Ollama's servers, not on this machine.

#: How long a `/api/show` answer is trusted. Capabilities are a property of an
#: installed model and do not change under a running server, so this only needs to
#: be short enough to pick up a newly pulled or rebuilt model.
CAPABILITY_TTL_SEC = 300

_CAPABILITY_CACHE: dict[str, tuple[float, list[str]]] = {}

#: Ollama's vocabulary mapped onto what this app's UI expects. Ollama says
#: "completion" where the frontend says "chat", and "embedding" where it says
#: "embed". The rest are passed through, including `audio` and `decision`.
_CAPABILITY_ALIASES = {
    "completion": "chat",
    "embedding": "embed",
}

#: Capabilities a decision model does NOT have, even though it may be multimodal.
#: Ollama 0.35.1 reports `decision` *instead of* the others for these models, so
#: this is belt-and-braces against a server that also lists `completion`.
_DECISION_ONLY_BLOCKED = ("chat", "tools", "thinking")


def normalize_capabilities(raw: list[str] | None) -> list[str]:
    """Map Ollama's capability names onto this app's vocabulary."""
    out: list[str] = []
    for cap in raw or []:
        name = _CAPABILITY_ALIASES.get(cap, cap)
        if name not in out:
            out.append(name)
    if "decision" in out:
        out = [c for c in out if c not in _DECISION_ONLY_BLOCKED]
    return out


#: Short-lived cache of installed model names. ``/api/tags`` is a local
#: round trip but not free — embed callers were paying it on EVERY call.
#: 30 s is short enough to notice a pull/delete promptly.
_MODEL_NAMES_CACHE: tuple[float, frozenset[str]] | None = None
_MODEL_NAMES_TTL_SEC = 30.0


async def _installed_model_names(timeout: float = 5) -> frozenset[str] | None:
    """Installed model names from ``/api/tags``, cached for
    ``_MODEL_NAMES_TTL_SEC``. Returns None when the server can't be
    reached (failures are never cached)."""
    global _MODEL_NAMES_CACHE
    now = time.monotonic()
    if _MODEL_NAMES_CACHE and now - _MODEL_NAMES_CACHE[0] < _MODEL_NAMES_TTL_SEC:
        return _MODEL_NAMES_CACHE[1]
    models = await list_models(timeout=timeout)
    if models is None:
        return None
    names = frozenset(m["name"] for m in models if m.get("name"))
    _MODEL_NAMES_CACHE = (time.monotonic(), names)
    return names


def clear_model_names_cache() -> None:
    """Drop the cached model list (after a pull/delete, or in tests)."""
    global _MODEL_NAMES_CACHE
    _MODEL_NAMES_CACHE = None


async def get_model_capabilities(model: str, timeout: float = 8) -> list[str] | None:
    """Authoritative capabilities for `model` via ``/api/show``, or None on failure.

    Returns None rather than an empty list when the call fails, so callers can tell
    "this model has no capabilities" from "we could not ask".

    Bounded by ``asyncio.timeout(timeout)``."""
    if not (model or "").strip():
        return None
    now = time.monotonic()
    hit = _CAPABILITY_CACHE.get(model)
    if hit and now - hit[0] < CAPABILITY_TTL_SEC:
        return list(hit[1])
    result = await _post_json("/api/show", {"model": model}, timeout)
    if result is None:
        return None
    status, body = result
    if status != 200:
        logger.debug("Ollama /api/show %s -> HTTP %s", model, status)
        return None
    data = _json_body(body)
    if data is None:
        logger.debug("Ollama /api/show %s -> malformed JSON", model)
        return None
    caps = normalize_capabilities(data.get("capabilities"))
    _CAPABILITY_CACHE[model] = (time.monotonic(), caps)
    return list(caps)


async def get_capabilities_bulk(
    models: list[str], timeout: float = 8
) -> dict[str, list[str] | None]:
    """``/api/show`` for many models concurrently.

    Concurrent because this runs per model-list request and each call is a local
    round trip; serially, 17 models would add visible latency to a dropdown.
    """
    if not models:
        return {}
    results = await asyncio.gather(
        *(get_model_capabilities(m, timeout=timeout) for m in models),
        return_exceptions=True,
    )
    out: dict[str, list[str] | None] = {}
    for model, result in zip(models, results, strict=True):
        out[model] = None if isinstance(result, BaseException) else result
    return out


async def resolve_capabilities_for_entries(
    entries: list[dict], timeout: float = 8
) -> dict[str, list[str] | None]:
    """Capabilities for every model in a ``/api/tags`` list.

    Measured on Ollama 0.35.1: ``/api/tags`` ALREADY carries authoritative
    ``capabilities`` for every model, identical to what ``/api/show`` returns.
    So the cheap path is to read them from the list we already have, and only
    pay for ``/api/show`` on the models where they are missing - which is the
    older-server case this fallback exists for, not the normal one.

    Doing it the other way round (one /api/show per model) means 17 extra round
    trips on this workstation to learn something /api/tags had already said.
    """
    resolved: dict[str, list[str] | None] = {}
    missing: list[str] = []
    for m in entries:
        name = m.get("name")
        if not name:
            continue
        raw = m.get("capabilities")
        if raw:
            resolved[name] = normalize_capabilities(raw)
        else:
            missing.append(name)
    if missing:
        resolved.update(await get_capabilities_bulk(missing, timeout=timeout))
    return resolved


def clear_capability_cache() -> None:
    """Drop cached capabilities and the model-name list (after a pull,
    delete, or rebuild — or in tests)."""
    _CAPABILITY_CACHE.clear()
    clear_model_names_cache()


def get_pull_progress(model: str) -> dict[str, Any] | None:
    """Return the latest pull progress entry for ``model``, or None.

    The entry contains status, digest, total/completed bytes, percent,
    any error, and an ``updated_at`` monotonic timestamp.
    """
    entry = _PULL_PROGRESS.get(model)
    if entry is None:
        return None
    return dict(entry)


def list_pull_progress() -> dict[str, dict[str, Any]]:
    """Return a copy of all pull progress entries (model -> record)."""
    return {name: dict(entry) for name, entry in _PULL_PROGRESS.items()}


def is_tool_capable_model(model_name: str) -> bool:
    """Fallback tool-support guess from the model family name.

    Only used when ``/api/show`` capabilities are unreachable — the
    authoritative check is ``get_model_capabilities`` (see
    ``ollama_models._supports_tools``). Name matching both misses capable
    models (e.g. ``ibm/granite4.2``, ``Bonsai-27B``) and can admit
    incapable ones, which is a hard HTTP 400 on Ollama >= 0.40.17.
    """
    name = model_name.lower()
    return any(
        k in name
        for k in [
            "llama3",
            "mistral",
            "command-r",
            "gemma2",
            "gemma3",
            "gemma4",
            "qwen3",
            "qwen2.5",
            "minicpm-v",
        ]
    )


async def _embed_warmup(model: str) -> None:
    """Run a dummy /api/embed call to load `model` into Ollama memory.

    Ollama loads embedding models on first use; this avoids cold-start latency
    on the first real query. Safe to call repeatedly — second call is a no-op.
    """
    if model in _embed_warmed_up:
        return
    try:
        await embed_text_raw(model, "warm-up")
        _embed_warmed_up.add(model)
        logger.debug("Embedding model warmed up: %s", model)
    except Exception as exc:
        logger.debug("Embedding warm-up failed for %s (non-fatal): %s", model, exc)


async def _embed_model_available(model: str, timeout: float = 5) -> bool:
    """Return True if `model` is listed in Ollama /api/tags.

    Uses the short-lived ``_installed_model_names`` cache so repeated
    embed calls don't each pay a /api/tags round trip. Used to verify the
    embedding model is actually installed before we commit to it, so
    failures surface as configuration errors rather than silent
    vector-search degradation.
    """
    names = await _installed_model_names(timeout=timeout)
    return names is not None and model in names


async def embed_text_raw(
    model: str,
    text: str,
    timeout: float = 30,
    dimensions: int | None = None,
) -> list[float] | None:
    """POST ``/api/embed`` for one text using the exact `model` requested.

    No warm-up, no fallback, no logging — the raw primitive. Used by
    :func:`embed_text` (which adds warm-up/fallback) and by :func:`_embed_warmup`.
    Returns the embedding vector or None on failure.

    Args:
        dimensions: If set, passed to Ollama's ``/api/embed`` as the
            ``dimensions`` parameter so the server truncates the vector
            to this size (Ollama >= 0.40.24). Saves a client-side
            dimension check and avoids fallbacks when the native output
            is wider than needed.

    Bounded by ``asyncio.timeout(timeout)``."""
    if not (text or "").strip():
        return None
    payload: dict[str, Any] = {"model": model, "input": text}
    if dimensions is not None:
        payload["dimensions"] = dimensions
    result = await _post_json("/api/embed", payload, timeout)
    if result is None:
        return None
    status, body = result
    if status != 200:
        logger.debug("Ollama /api/embed %s -> HTTP %s: %s", model, status, body[:200])
        return None
    data = _json_body(body)
    if data is None:
        logger.debug("Ollama /api/embed %s -> malformed JSON", model)
        return None
    embs = data.get("embeddings") or [data.get("embedding")]
    return embs[0] if embs and embs[0] is not None else None


async def embed_text(
    text: str,
    model: str | None = None,
    timeout: float = 30,
    expected_dim: int | None = None,
) -> list[float] | None:
    """POST ``/api/embed`` for one text; returns the embedding or None.

    Resolves the model with this priority:
      1. explicit ``model`` argument
      2. ``config.embedding_model``
      3. first available fallback from ``_EMBED_MODEL_FALLBACKS``

    Warms up the chosen model on first use and falls back to the next model in
    the tuple if the primary is unavailable or the call fails.

    Args:
        text: Text to embed.
        model: Explicit model name to use.
        timeout: Request timeout in seconds.
        expected_dim: If set, passed to Ollama's ``/api/embed`` as the
            ``dimensions`` parameter so the server truncates the vector
            to this size (Ollama >= 0.40.24). The client-side length
            check below remains as a safety net in case the server
            ignores or cannot honor the request — a mismatch still
            triggers fallback to the next model.

    Bounded by ``asyncio.timeout(timeout)`` per candidate model."""
    if not (text or "").strip():
        return None

    candidates = [m for m in (model or config.embedding_model, *_EMBED_MODEL_FALLBACKS) if m]
    # Dedup while preserving order.
    seen: set[str] = set()
    candidates = [m for m in candidates if not (m in seen or seen.add(m))]

    last_error: str | None = None
    for candidate in candidates:
        # Verify the model is installed before we pay for a call.
        if not await _embed_model_available(candidate):
            last_error = f"{candidate} not installed in Ollama"
            logger.warning("Embedding model %s not installed; trying next fallback", candidate)
            continue

        await _embed_warmup(candidate)
        emb = await embed_text_raw(candidate, text, timeout=timeout, dimensions=expected_dim)
        if emb is not None:
            if expected_dim is not None and len(emb) != expected_dim:
                last_error = f"{candidate} returned {len(emb)}-dim vector, expected {expected_dim}"
                logger.warning(
                    "Embedding dimension mismatch for %s: got %d, expected %d; trying next fallback",
                    candidate,
                    len(emb),
                    expected_dim,
                )
                continue
            return emb
        last_error = f"{candidate} returned empty embedding"
        logger.warning("Embedding call for %s returned empty; trying next fallback", candidate)

    logger.warning("All embedding models failed (last error: %s); returning None", last_error)
    return None


async def embed_text_batch_concurrent(
    texts: list[str],
    model: str | None = None,
    timeout: float = 30,
    expected_dim: int | None = None,
) -> list[list[float] | None]:
    """Embed multiple texts concurrently via /api/embed.

    Unlike :func:`_embed_batch` (serial), this issues up to
    ``_EMBED_BATCH_CONCURRENCY`` requests at once, cutting indexing time for
    large corpora roughly in proportion to concurrency. Results are returned in
    input order; a failed embedding yields ``None`` at that position (callers
    decide how to handle it).

    Args:
        texts: Texts to embed.
        model: Explicit model name to use.
        timeout: Request timeout in seconds.
        expected_dim: If set, passed to Ollama's ``/api/embed`` as the
            ``dimensions`` parameter so the server truncates each vector
            to this size (Ollama >= 0.40.24). The client-side length
            check below remains as a safety net.

    Each individual embed call is bounded by ``asyncio.timeout(timeout)``."""
    if not texts:
        return []

    # Resolve the model once for the whole batch.
    resolved = None
    for candidate in [model or config.embedding_model, *_EMBED_MODEL_FALLBACKS]:
        if not candidate:
            continue
        if await _embed_model_available(candidate):
            resolved = candidate
            break
    if resolved is None:
        return [None] * len(texts)

    await _embed_warmup(resolved)

    semaphore = asyncio.Semaphore(_EMBED_BATCH_CONCURRENCY)

    async def _one(text: str) -> list[float] | None:
        async with semaphore:
            emb = await embed_text_raw(resolved, text, timeout=timeout, dimensions=expected_dim)
            if emb is not None and expected_dim is not None and len(emb) != expected_dim:
                logger.warning(
                    "Embedding dimension mismatch for %s: got %d, expected %d",
                    resolved,
                    len(emb),
                    expected_dim,
                )
                return None
            return emb

    return await asyncio.gather(*(_one(t) for t in texts))


async def chat_content(
    messages: list[dict],
    model: str | None = None,
    timeout: float = 30,
    extra: dict[str, Any] | None = None,
    *,
    think: bool | str | None = None,
) -> str | None:
    """POST ``/api/chat`` (non-streaming); returns message content or None.

    Args:
        messages: Chat messages with 'role' and 'content'.
        model: Model name; defaults to ``config.default_model``.
        timeout: Request timeout in seconds.
        extra: Additional payload keys merged into the request body.
        think: Thinking mode (bool or ``"high"``/``"medium"``/``"low"``/``"max"``).
            Passed as the top-level ``think`` key. Use ``False`` to disable
            thinking on thinking-capable models -- measured ~65x faster on
            section-labeling tasks (39.5s -> 0.6s on gemma4:e2b-it-qat).

    Bounded by ``asyncio.timeout(timeout)``."""
    payload: dict[str, Any] = {
        "model": model or config.default_model,
        "messages": messages,
        "stream": False,
    }
    if think is not None:
        payload["think"] = think
    payload.update(extra or {})
    result = await _post_json("/api/chat", payload, timeout)
    if result is None:
        return None
    status, body = result
    if status != 200:
        # A 400 here is usually meaningful (bad model, tools on an
        # incapable model, malformed think level) — log enough to tell
        # it apart from a timeout, which logs at debug inside the helper.
        logger.warning("Ollama /api/chat -> HTTP %s: %s", status, body[:300])
        return None
    data = _json_body(body)
    if data is None:
        logger.debug("Ollama /api/chat -> malformed JSON")
        return None
    return (data.get("message", {}).get("content") or "").strip() or None


async def generate_content(
    prompt: str,
    model: str,
    timeout: float = 30,
    extra: dict[str, Any] | None = None,
    *,
    think: bool | str | None = None,
) -> str | None:
    """POST ``/api/generate`` (non-streaming); returns response text or None.

    Args:
        prompt: The input prompt.
        model: Model name (required -- no default, since generate is used for
            specific tasks rather than the default model).
        timeout: Request timeout in seconds.
        extra: Additional payload keys merged into the request body.
        think: Thinking mode (bool or ``"high"``/``"medium"``/``"low"``/``"max"``).
            Note: /api/generate does not honor ``think`` reliably for Qwen3.5/
            DeepSeek models -- prefer ``/api/chat`` with ``think=False`` for
            those. See docs/knowledge-library/ai/ollama-thinking-structured-outputs.md.

    Bounded by ``asyncio.timeout(timeout)``."""
    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
    }
    if think is not None:
        payload["think"] = think
    payload.update(extra or {})
    result = await _post_json("/api/generate", payload, timeout)
    if result is None:
        return None
    status, body = result
    if status != 200:
        logger.warning("Ollama /api/generate -> HTTP %s: %s", status, body[:300])
        return None
    data = _json_body(body)
    if data is None:
        logger.debug("Ollama /api/generate -> malformed JSON")
        return None
    return (data.get("response", "") or "").strip() or None


# ---------------------------------------------------------------------------
# Model lifecycle (pull / delete / ps)
# ---------------------------------------------------------------------------
async def pull_model(model: str, timeout: float = 300) -> dict[str, Any]:
    """POST ``/api/pull`` with streaming progress capture.

    Ollama's /api/pull returns NDJSON progress events (status/digest/total/
    completed) as layers download. Each event is stored in ``_PULL_PROGRESS``
    keyed by model name so the frontend can query progress via
    ``GET /api/integrations/ollama/pull-progress`` instead of only learning
    success/failure at the end.

    Returns ``{"status": "success", "data": {...}}`` or
    ``{"status": "error", "error": "..."}``.
    """
    try:
        session = await get_shared_session()
        async with (
            asyncio.timeout(timeout),
            session.post(
                ollama_url("/api/pull"),
                json={"model": model},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            if resp.status != 200:
                body = await resp.text()
                return {
                    "status": "error",
                    "error": f"Pull failed with HTTP {resp.status}: {body[:300]}",
                }

            last_event: dict[str, Any] = {}
            while True:
                line = await resp.content.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                if not isinstance(event, dict):
                    continue
                last_event = event
                # Normalise into a progress record.
                status = event.get("status", "")
                total = event.get("total", 0) or 0
                completed = event.get("completed", 0) or 0
                percent = None
                if total and total > 0:
                    percent = round(completed / total * 100, 1)
                record = {
                    "model": model,
                    "status": status,
                    "digest": event.get("digest", ""),
                    "total": total,
                    "completed": completed,
                    "percent": percent,
                    "error": event.get("error"),
                    "updated_at": time.monotonic(),
                }
                _PULL_PROGRESS[model] = record
                if status:
                    pull_logger.info(
                        "Ollama pull %s: %s (%s%%)",
                        model,
                        status,
                        f"{percent}" if percent is not None else "-",
                    )

            # Final outcome.
            if last_event.get("status") == "success":
                clear_capability_cache()
                return {"status": "success", "data": last_event}
            if last_event.get("error"):
                return {"status": "error", "error": last_event["error"]}
            return {"status": "success", "data": last_event}
    except Exception as e:
        pull_logger.warning("Ollama /api/pull %s failed: %s", model, e)
        return {"status": "error", "error": str(e)}


async def delete_model(model: str, timeout: float = 30) -> dict[str, Any]:
    """DELETE ``/api/delete`` to remove a model from Ollama.

    Returns ``{"status": "success"}`` or ``{"status": "error", "error": "..."}``.
    """
    try:
        session = await get_shared_session()
        async with (
            asyncio.timeout(timeout),
            session.delete(
                ollama_url("/api/delete"),
                json={"model": model},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            if resp.status != 200:
                body = await resp.text()
                return {
                    "status": "error",
                    "error": f"Delete failed with HTTP {resp.status}: {body[:300]}",
                }
            return {"status": "success"}
    except Exception as e:
        logger.debug("Ollama /api/delete %s failed: %s", model, e)
        return {"status": "error", "error": str(e)}


async def ps(timeout: float = 10) -> list[dict[str, Any]] | None:
    """GET ``/api/ps`` - list currently loaded models and VRAM usage.

    Returns the model list or None if the server can't be reached."""
    try:
        session = await get_shared_session()
        async with (
            asyncio.timeout(timeout),
            session.get(
                ollama_url("/api/ps"),
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            if resp.status != 200:
                return None
            data = await resp.json()
            return data.get("models", [])
    except Exception as e:
        logger.debug("Ollama /api/ps failed: %s", e)
        return None
