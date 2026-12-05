---
tags:
  - technical
  - rag
  - ollama
aliases:
  - Hybrid Search Service
cssclasses:
  - technical-guide
date: 2026-12-05
type: entity
---

> [!info] Purpose
> The backend hybrid search service at `/api/retrieval` as it exists
> now: endpoints, pipeline, models, and how it differs from the
> standalone `tools/local_rag` system.

---

## The short version

The retrieval service searches the app's docs corpus with a hybrid
pipeline: BM25 and vector search run together, their rankings are
fused with Reciprocal Rank Fusion, and a local cross-encoder reranks
the result. Embeddings come from the local Ollama, the reranker runs
on the local machine, and nothing leaves the rig. The frontend calls
it through `packages/frontend/src/services/api/retrieval.ts`.

## Endpoints

| Route | What it does |
|-------|--------------|
| `POST /api/retrieval/index` | (Re)build the BM25 and vector index over the docs corpus. Accepts a forced rebuild and an embedding-model override. |
| `POST /api/retrieval/search` | Hybrid search: BM25 + vector, RRF fusion, then reranking. |
| `GET /api/retrieval/status` | Index state: built or not, chunk and document counts, embedding model, reranker loaded or not, content hash, build time. |

Code: `packages/backend/app/api/retrieval.py` (routes) over
`packages/backend/app/services/retrieval_service.py` (the index and
pipeline).

## Models

- Embeddings: `nomic-embed-text:v1.5` via Ollama (768 dimensions),
  taken from `config.embedding_model`, so the app-wide embedding
  choice governs this service too.
- Alternate embedder: `embeddinggemma-2:270m`.
- Reranker: `BAAI/bge-reranker-v2-m3`, a local cross-encoder. It loads
  on demand and **idle-unloads to reclaim about 1.1 GB of RAM**, so a
  loaded reranker in `/status` is a temporary state, not a leak.

## Indexing behavior

- Content-hash caching: unchanged chunks keep their embeddings across
  rebuilds, so a reindex mostly pays for what actually changed.
- Smart model assignment: indexing can pin a specific embedding model
  per build (see the `model` override on the index route) instead of
  silently following later config changes.

## Two retrieval systems, do not confuse them

- **This service** (`/api/retrieval`) is the in-backend API the app
  itself calls. It is the subject of this page.
- **`tools/local_rag`** is a standalone, local-first RAG tool for
  agent-side workflows, designed in [[local-rag-redesign-2026]].
  That document's criticism of `/api/retrieval` (slow, index lost on
  restart, no hybrid search, no reranking) describes the service's
  earlier incarnation; the current service was rebuilt in place with
  the hybrid pipeline above. Read the redesign doc for the standalone
  tool and the design reasoning, not for this service's present state.
- Retrieval quality measurement for both lives in
  [[knowledge-retrieval-evaluation-2026]].

## Related

- [[local-rag-redesign-2026|local-rag-redesign-2026]] :see-also
- [[knowledge-retrieval-evaluation-2026|knowledge-retrieval-evaluation-2026]] :see-also
