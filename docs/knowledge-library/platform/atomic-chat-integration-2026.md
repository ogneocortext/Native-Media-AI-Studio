---
tags:
  - platform
aliases:
  - Atomic Chat Adapter
cssclasses:
  - platform-guide
date: 2026-12-05
type: entity
---

> [!info] Purpose
> How the Studio talks to Atomic Chat, the desktop local-model app
> that is not Ollama: where the adapter lives, the one-model rule
> that shapes its design, and when work should route here.

---

## The short version

Atomic Chat is a desktop app that serves an OpenAI-compatible API on
port 1337 and holds exactly **one loaded model at a time**, in its own
VRAM slice, separate from Ollama's pool. The backend adapter therefore
never names a model: it discovers the currently loaded one from
`/v1/models` and sends chat or generate requests to
`/v1/chat/completions`, streaming or not. Callers reach it through the
adapter registry, like every other bridge in the app.

## The adapter

- Code: `packages/backend/app/adapters/atomic_chat.py`
  (`AtomicChatAdapter`, implementing `BaseAdapter`).
- Operations: chat and generate, streaming and non-streaming.
- Model discovery: `GET /v1/models` at call time. If the operator
  swaps the model inside Atomic Chat, the next call uses the new one;
  nothing in the Studio needs reconfiguring.
- Service control: `atomic-chat` is a named service in
  `scripts/manage-servers.ps1`.
- Storyboard generation is a named use: the adapter carries a default
  storyboard system prompt that asks for scene descriptions as
  structured JSON (scene number, title, and the production fields the
  video pipeline consumes).

## Atomic Chat or Ollama?

- Route to Atomic Chat when the job should use the specific model the
  operator has loaded there, for example a session model chosen for
  storyboard or chat work.
- Route to Ollama for the general model pool: many models, per-request
  model selection, embeddings, and the vision loop.
- The failure mode to remember: Atomic Chat answers with whatever is
  loaded. A caller that assumes a particular model without checking
  `/v1/models` will silently get a different one.

## History note

The adapter's streaming path was aligned with the fleet's other
adapters in December 2026, so streaming behavior (chunk shape, error
surfacing) now matches the Ollama path instead of drifting on its own
conventions.

## Related

- [[integration-ollama|integration-ollama]] :compares-to
- [[local-model-operating-brief-2026|local-model-operating-brief-2026]] :see-also
- [[agent-chat-architecture-2026|agent-chat-architecture-2026]] :see-also
