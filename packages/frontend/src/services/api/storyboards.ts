/**
 * Frontend client for the canonical storyboard board store
 * (services/storyboard_boards.py on the backend).
 */

import { getApiBase } from "./core";
import { fetchJson, getJson, postForm, postJson } from "./typed-fetch";
import type {
  StoryboardBoard,
  StoryboardBoardSummary,
  StoryboardStrip,
  StoryboardStripSummary,
} from "../../features/storyboards/boardTypes";

const BOARDS_BASE = "/api/storyboards";

export async function listStoryboardBoards(): Promise<StoryboardBoardSummary[]> {
  const base = getApiBase();
  const data = await getJson<{ boards: StoryboardBoardSummary[] }>(`${base}${BOARDS_BASE}`, {
    timeout: 30000,
  });
  return data.boards;
}

export async function getStoryboardBoard(slug: string): Promise<StoryboardBoard> {
  const base = getApiBase();
  return getJson<StoryboardBoard>(`${base}${BOARDS_BASE}/${encodeURIComponent(slug)}`, {
    timeout: 30000,
  });
}

export async function saveStoryboardBoard(
  slug: string,
  board: StoryboardBoard,
): Promise<{ success: boolean; scene_count: number; board: StoryboardBoard }> {
  const base = getApiBase();
  return fetchJson(`${base}${BOARDS_BASE}/${encodeURIComponent(slug)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ board }),
    timeout: 30000,
  });
}

const STRIPS_BASE = "/api/storyboards/strips";

export async function listStoryboardStrips(): Promise<StoryboardStripSummary[]> {
  const base = getApiBase();
  const data = await getJson<{ strips: StoryboardStripSummary[] }>(`${base}${STRIPS_BASE}`, {
    timeout: 30000,
  });
  return data.strips;
}

export async function createStoryboardStrip(
  title: string,
  boardSlug: string | null,
): Promise<StoryboardStrip> {
  const base = getApiBase();
  return postJson(`${base}${STRIPS_BASE}`, { title, board_slug: boardSlug });
}

export async function getStoryboardStrip(id: string): Promise<StoryboardStrip> {
  const base = getApiBase();
  return getJson<StoryboardStrip>(`${base}${STRIPS_BASE}/${encodeURIComponent(id)}`, {
    timeout: 30000,
  });
}

export async function saveStoryboardStrip(
  id: string,
  strip: StoryboardStrip,
): Promise<{ success: boolean; strip: StoryboardStrip }> {
  const base = getApiBase();
  return fetchJson(`${base}${STRIPS_BASE}/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strip }),
    timeout: 30000,
  });
}

export async function uploadStripFrames(
  id: string,
  files: File[],
): Promise<{ success: boolean; strip: StoryboardStrip }> {
  const base = getApiBase();
  const form = new FormData();
  for (const file of files) form.append("files", file);
  return postForm(`${base}${STRIPS_BASE}/${encodeURIComponent(id)}/frames`, form);
}

/** URL for one frame image in a strip (served from its frames directory). */
export function stripFrameUrl(id: string, file: string): string {
  const base = getApiBase();
  return `${base}${STRIPS_BASE}/${encodeURIComponent(id)}/frame/${encodeURIComponent(file)}`;
}

/**
 * URL for the preview composite. The composite is built server-side from
 * the SAVED record, so the revision query both busts the cache and names
 * exactly which saved order the preview shows.
 */
export function stripPreviewUrl(id: string, revision: number): string {
  const base = getApiBase();
  return `${base}${STRIPS_BASE}/${encodeURIComponent(id)}/preview?rev=${revision}`;
}
