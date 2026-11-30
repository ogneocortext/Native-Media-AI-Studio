import { getJson, postJson } from "./typed-fetch";

const BASE = "/api/models";

export interface LocalModel {
  id: string;
  category: string;
  name: string;
  filename: string;
  relative_path: string;
  size_bytes: number;
  format: string;
  base_model: string;
  trigger_words: string[];
  purpose: string;
  tags: string[];
  lora_type: string;
  trigger_category: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface LocalModelCategorySummary {
  category: string;
  count: number;
  size_bytes: number;
  size_mb: number;
}

export interface LocalModelSummaryResponse {
  categories: LocalModelCategorySummary[];
  total_bytes: number;
  total_mb: number;
  total_gb: number;
}

export async function fetchLocalModels(category?: string): Promise<LocalModel[]> {
  const url = category
    ? `${BASE}/local?category=${encodeURIComponent(category)}`
    : `${BASE}/local`;
  const data = await getJson<{ models: LocalModel[]; count: number; category?: string }>(
    url
  );
  return data.models;
}

export async function fetchLocalModelSummary(): Promise<LocalModelSummaryResponse> {
  return getJson<LocalModelSummaryResponse>(`${BASE}/local/summary`);
}

export async function scanLocalModels(): Promise<{
  categories: Record<string, number>;
  total_upserted: number;
  message: string;
}> {
  return postJson(`${BASE}/local/scan`, {});
}

export async function deleteLocalModel(modelId: string): Promise<{ success: boolean; model_id: string }> {
  return postJson(`${BASE}/local/${encodeURIComponent(modelId)}/delete`, {});
}
