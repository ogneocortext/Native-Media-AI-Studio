/**
 * Frontend client for /api/retrieval — hybrid BM25 + vector search with
 * local reranking. Nothing leaves the machine: all models run in the
 * local Ollama instance.
 */
import { getJson, postJson } from "./typed-fetch";
import type {
  RetrievalStatus,
  RetrievalIndexRequest,
  RetrievalIndexResponse,
  RetrievalSearchResponse,
} from "./types";

const BASE = "/api/retrieval";

/**
 * Get retrieval index status and model availability.
 */
export async function getRetrievalStatus(): Promise<RetrievalStatus> {
  return getJson<RetrievalStatus>(`${BASE}/status`, { timeout: 30000 });
}

/**
 * (Re)index the docs corpus into BM25 + vector index.
 *
 * Long-running for large corpora — returns once indexing is complete.
 */
export async function indexRetrieval(
  body: RetrievalIndexRequest = {},
): Promise<RetrievalIndexResponse> {
  return postJson<RetrievalIndexResponse>(`${BASE}/index`, body, {
    timeout: 600000,
  });
}

/**
 * Hybrid search: BM25 + vector -> RRF -> rerank -> top-k.
 *
 * Returns ranked document chunks matching the query.
 */
export async function searchRetrieval(
  query: string,
  options?: { limit?: number; vault_only?: boolean; model?: string },
): Promise<RetrievalSearchResponse> {
  return postJson<RetrievalSearchResponse>(
    `${BASE}/search`,
    {
      query,
      limit: options?.limit ?? 5,
      vault_only: options?.vault_only ?? false,
      model: options?.model ?? undefined,
    },
    { timeout: 120000 },
  );
}
