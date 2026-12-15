---
tags:
  - ai
aliases:
  - Ollama Prompting Guide
  - Local LLM Prompt Best Practices
cssclasses:
  - ai-guide
date: 2026-09-29
type: concept
---

# 🤖 Ollama Prompting 2026 — Vision Grounding & Structured Output

> Research synthesis (Sept 2026, refreshed Nov 2026) applied to `tools/mcp/*`, `tools/vision/*`,
> `packages/frontend/.../AISceneGenerator.tsx`,
> `packages/backend/app/services/music_prompt_generator.py`.
> Sources: Prompt Bench multimodal guides, CodeWorm production VLM patterns,
> UnAC (ACL 2026 Findings), CVPR 2026 VGA hallucination study, Toolsmart VLM
> guide, Ollama structured-outputs docs/blog, GBNF/grammar agent reports,
> arXiv 2609.23742 (constrained decoding vs scale).
> **Nov 2026 refresh sources:** Ollama structured-outputs/thinking docs,
> RunItLocal structured-output guide (Oct 2026), NVIDIA VLM prompt-engineering
> guide, arXiv 2606.10400 (textual-prior reliance / no-image ablation),
> arXiv 2601.05201 (prompt-induced hallucination vs object count),
> web.dev small-model prompting, llamay/addaly small-model guides,
> CanRun thinking-mode taxonomy (Oct 2026), prompt-caching prefix-stability
> studies (arXiv 2601.06007, Codot).

## 1. Vision prompts: locate → task → steps → output

Directing a VLM is like directing an intern with no shared context. Every
vision prompt needs four layers (Toolsmart golden template):

1. **Locate** — what to look at (regions, positions, not "this image").
2. **Task** — one verb-led job ("verify X", not "look for problems").
3. **Steps** — observe → describe → reason → conclude (visual chain-of-thought;
   measurably better on multi-step tasks, skip for pure transcription).
4. **Output** — exact shape (JSON fields / table columns / bullets).

## 2. Grounding + uncertainty (highest ROI per token)

Failure modes are predictable: hallucinated details, missed small text,
confident wrong counts. Mitigations, now appended to EVERY vision call in
`tools/vision/analyze.mjs` (`GROUNDING_SUFFIX`):

- "Describe only what is actually visible. Do not infer beyond the pixels."
- "If an element is not visible, say NOT VISIBLE — do not guess."
- "For text: transcribe verbatim; mark unreadable regions [unclear]."
- "For counts: enumerate each item before stating the total."

Per Claude/Anthropic guidance: "If you cannot tell, say so" is the single
highest-ROI sentence — it converts silent hallucinations into routable
uncertainty. OCR/table/chart modes additionally run at temperature 0.

**Nov 2026 evidence strengthens two rules:**

- **Counting degrades with object count** (arXiv 2601.05201): models
  resist a wrong presupposed count at 2–4 objects but conform to the
  prompt's number as scenes get busier — prompt-induced hallucination,
  not misreading. Enumerate-first is the mitigation, already in
  `GROUNDING_SUFFIX`.
- **Textual priors beat pixels under phrasing pressure** (arXiv
  2606.10400): a no-image ablation collapses small open VLMs to 1–9%
  accuracy, proving they do read images — but leading questions
  ("how many X are there?" when X may be absent) invite prior-driven
  answers. Ask open observation questions first; only then ask the
  targeted question. This is why our prompts say "describe what is
  visible" before "evaluate whether…".

## 3. Structured output: constrain the sampler, not just the prompt

- "Return ONLY JSON" is a _request_ the model may ignore (our Blender/Unity
  planners needed regex salvage for exactly this).
- Ollama `format: <JSON-schema>` compiles to a GBNF grammar that _masks_
  invalid tokens — the model physically cannot emit malformed JSON
  (our server is 0.40.x ✓; `OllamaAdapter` already passes
  `format` through — see `adapters/ollama.py`).
- Rules: keep schemas FLAT (deep nesting degrades output); keep the
  "return JSON" instruction in the prompt anyway (grammar controls shape,
  prompt controls intent); temperature ≤0.2 for extraction; still validate
  semantically — constrained decoding guarantees _valid_ JSON, not _correct_
  values (arXiv 2609.23742: type errors are rescued, semantic errors are not).
- **Nov 2026 additions** (RunItLocal/RefusalRate guides):
  - **Allow `null`/optional for fields that might be missing** — a
    required field the image doesn't contain gets invented to satisfy
    the schema. `"role": {"type": ["string","null"]}` beats a required
    string that forces hallucination.
  - **Field names are prompts** — `invoice_total_usd` gets better
    values than `amt`.
  - **`think: false` for simple extraction** — thinking burns tokens
    and context; reserve it for multi-step reasoning. (Exception:
    our own finding below — on thinking models `format` + thinking-off
    has dropped the constraint; verify per model.)
  - **Ollama cloud models do NOT support structured outputs** — local
    only, which is fine here.
- Applied 2026-09-23: `plan_blender_script` and Unity `plan_unity_scene`
  now send `format` schemas. Backend `music_prompt_generator` already used
  `format: "json"` (upgrading it to a full schema is future work — its
  `_normalize`+`validate_output` repair path works).

## 4. Code-gen prompts: contract + forbidden list + few-shot

The strong template (`AISceneGenerator.tsx`): numbered CONTRACT the validator
checks, explicit FORBIDDEN list, one minimal few-shot example (copy structure,
change content), line budget, capability allow-list ("use ONLY these APIs").
The Unity planner was upgraded to the same shape 2026-09-23 (was: one-line
system prompt, zero examples). Rule of thumb: one negative example
("don't do X") is worth a paragraph of rules for small (3–9B) models.

**Nov 2026 small-model rules** (web.dev, llamay, addaly — convergent
across sources, aimed at ≤8B):

- **3–5 instructions per call, max.** A small model honours the first
  few constraints and drops the middle ones. Need more? Split into two
  focused calls — a pipeline of narrow prompts beats one comprehensive
  prompt.
- **Numbered ordered steps > prose.** Structure survives compression
  better than semantics.
- **Say what to DO, not what to avoid.** "Write flowing prose" beats
  "do not use markdown" — a prohibition puts the forbidden thing into
  context.
- **Task first, context second.** Small models weight the start and
  end of a prompt; lead with the instruction, then the material.
- **One task per message.** Compound requests ("draft, translate,
  suggest subjects") should be chained calls.
- **Be literal.** Every decision left open (length, audience, angle)
  is decided randomly — spell it out.

## 5. Latency policy (8GB VRAM reality)

- `num_predict` is a CAP, not a target — short answers stop at EOS. Starting
  at 4096 costs nothing extra and avoids a second full generation
  (fixed 2026-09-23: 43s→17s on UI audits).
- Never retry into a different model on heuristic suspicion alone — model
  swaps churn VRAM (unload + cold load). Retry same-model on
  `done_reason == "length"` only; track best-non-empty across attempts.
- Keep-alive 30m on the vision model (`opencode.json`); warm before
  first use (`warmModel` in `vision-mcp.mjs`).
- **Thinking-mode taxonomy** (CanRun, Oct 2026 + Ollama docs): models
  fall into always-think (DeepSeek-R1 distills, gpt-oss — effort
  levels only, no off), on-by-default-can-disable (Qwen3/3.5/3.6/3.8,
  EXAONE 4.5), and off-by-default (Gemma 4). Discovery is per-model:
  `GET /api/show` → `thinking.values` + `thinking.default`. Rules:
  thinking OFF for classification/extraction/JSON/chat; ON (medium+)
  for planning, multi-step agents, debugging wrong answers; thinking
  fills `num_ctx` fast — raise context for long reasoning sessions.
  Note our own caveat stands: on thinking models `format` +
  thinking-off has silently dropped the constraint — verify per model.
- **Prefix stability = free prefill reuse** (prompt-caching studies,
  arXiv 2601.06007 + Codot): order prompt segments by volatility —
  static system prompt + tool schemas first, append-only history
  next, per-turn dynamic content (timestamps, retrieval results,
  user input) last. A timestamp or volatile value early in the prompt
  invalidates everything after it. Applies locally too: Ollama/llama.cpp
  reuse KV state for shared prefixes on a resident model, so stable
  prefixes shorten effective prefill on every agent-loop turn.

## 6. Task → model routing (implemented 2026-09-23, `analyze.mjs`)

One prompt skeleton serves all models; per-model differences live in
`MODEL_PROFILES` (temperature, `num_ctx`, max input resolution) plus a
`MODE_MODEL` map — NOT prompt forks:

| Task                | Model             | Why (measured)                                  |
| ------------------- | ----------------- | ----------------------------------------------- |
| ocr / table / chart | gemma4:e2b-it-qat | Vision primary; temp 0. Fallback `qwen3-vl:4b-instruct` (`vision.py`, re-pulled 2026-11-23). `minicpm-v:8b`/`qwen3-vl:*` pruned 2026-10-22 |
| compare / multicomp | gemma4:e2b-it-qat | Routed via Atomic Chat `unsloth/Qwen3_5-4B-…` in current `MODE_MODEL` |
| everything else     | gemma4:e2b-it-qat | best detailed audits                            |
| opt-in second opinion | `bonsai-2:9b`   | Ternary ~9B, 3.2 GB; verified vision read 2026-12-15 (3/3 on PNG, WebP, JPG) — pass via `--model`, never auto-routed |

Resolution rule: `min(computed, profile.maxDim)` — bigger is NOT better
past a model's native patches (qwen capped 1280; `minicpm-v` allowed
1792 for its 1.8MP OCR before being pruned). Override any routing with
`--model <name>`.

Stickiness (hysteresis): only one model fits in VRAM, and a cold load
costs 30–100s — more than any routing gain. So the mapped model loads
only when nothing vision-capable is resident; otherwise the resident
model serves (verified via `/api/show` capabilities, never basename
guessing — a resident _text_ model must not catch vision traffic).
`--json` reports the ACTUAL serving model (`Analyzing … with X (why)` on
stderr tells you which rule fired: `override|default|mode-map|
mode-map+resident|resident-sticky`).

## 7. Eval harness (`tools/tests/vision_eval.py`, baseline 2026-09-23)

Repeatable: 6 fixed cases (brief/full-res UI, brief/full-res OCR, grounding
probe, dark-vs-light compare) on checked-in screenshots. Run from repo root:
`python tools/tests/vision_eval.py [--only ID]`. Appends timestamped rows to
`vision_eval_results.jsonl` (status/secs/out_len/served_by). Re-run after any
prompt/routing change and diff the rows — that is the ground truth the
per-model tuning caveat above asks for.

Baseline (warm model, 8GB rig): 6/6 PASS — ui-low 24s, ocr-low 13s,
ui-full 29s, ocr-full 13s, grounding 10s, compare 39s. Unity planner fired
live through the edited bridge: 24s, zero invented commands. Blender schema
validated live with exact keys, no regex salvage.

## 6. What NOT to do

- Don't ask small VLMs to count without enumerating first.
- Don't put the whole 50-tool list in a planner prompt — narrow valid
  commands per call (the Unity planner sends only its 14 known commands).
- Don't use `format: "json"` (generic) when you can send a schema —
  `{"sure": "..."}` is valid JSON but useless.
- Don't disable thinking on thinking-capable models when using `format` —
  reported to silently drop the constraint (we use `think: false` only on
  non-reasoning models ✓).

## Related
- [[prompt-dialects-follow-training-data-2026]] :see-also — Prompt Dialects Follow Training Data

- [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] :see-also — Prompting guide for local GGUF image models — FLUX.1-schnell and SD3.5 Turbo
