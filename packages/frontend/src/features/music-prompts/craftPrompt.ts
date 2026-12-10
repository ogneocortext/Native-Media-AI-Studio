/**
 * Craft mode for the music-prompts workbench: deterministic prompt assembly.
 *
 * The LLM draft path asks a local model to write a Suno prompt from a brief,
 * then filters its tags. Craft mode skips the model entirely: the backend
 * translates house songwriting craft (the genre craft library) into a Suno v6
 * prompt for the chosen family -- style string in Suno's weighing order,
 * exclude styles drawn from the family's failure modes, and a lyrics scaffold
 * with bracketed structure tags, scanned by the lyric-safety preflight.
 *
 * This module is the pure half of that flow (form metadata, brief assembly,
 * safety-verdict normalization, and the typed endpoint call with an injectable
 * fetch) so it can be unit-tested in the repo's node-only vitest suite, the
 * same split tagSelection.ts uses for the tag picker.
 */

export type CraftFamily = "phonk" | "synthwave" | "dubstep" | "trance" | "blues" | "rnb_soul";

export type CraftSubstyle = "classic" | "outrun" | "darksynth";

export type CraftVocal = "instrumental" | "female" | "male" | "duet";

export interface CraftSubstyleSpec {
  id: CraftSubstyle;
  label: string;
  /** Tempo band from the genre craft article, shown as a form hint. */
  tempoHint: string;
}

export interface CraftFamilySpec {
  id: CraftFamily;
  label: string;
  /** Tempo band from the genre craft article, shown as a form hint. */
  tempoHint: string;
  substyles?: CraftSubstyleSpec[];
}

export const CRAFT_FAMILIES: CraftFamilySpec[] = [
  { id: "phonk", label: "Phonk", tempoHint: "around 130 BPM" },
  {
    id: "synthwave",
    label: "Synthwave",
    tempoHint: "80-140 BPM by substyle",
    substyles: [
      { id: "classic", label: "Classic", tempoHint: "95-118 BPM" },
      { id: "outrun", label: "Outrun", tempoHint: "100-118 BPM" },
      { id: "darksynth", label: "Darksynth", tempoHint: "105-140 BPM" },
    ],
  },
  { id: "dubstep", label: "Dubstep", tempoHint: "138-145 BPM" },
  { id: "trance", label: "Trance / Melodic House", tempoHint: "128-138 BPM" },
  { id: "blues", label: "Blues", tempoHint: "50-130 BPM" },
  { id: "rnb_soul", label: "RnB / Soul", tempoHint: "60-100 BPM" },
];

export const CRAFT_VOCALS: { id: CraftVocal; label: string }[] = [
  { id: "instrumental", label: "Instrumental" },
  { id: "female", label: "Female" },
  { id: "male", label: "Male" },
  { id: "duet", label: "Duet" },
];

/** Raw craft form state; tempo stays a string because the input may be empty. */
export interface CraftFormState {
  family: CraftFamily;
  substyle: CraftSubstyle;
  tempo: string;
  vocal: CraftVocal;
  theme: string;
}

/** Request body for POST /api/music-prompts/craft. Optional fields are omitted, never blank. */
export interface CraftRequest {
  family: CraftFamily;
  substyle?: CraftSubstyle;
  tempo_bpm?: number;
  vocal: CraftVocal;
  theme?: string;
}

/**
 * One lyric-safety finding, mirroring the backend scanner's output shape
 * (services/lyric_safety.py): the same shape the LLM path receives as
 * result warnings, so craft findings render through the existing UI.
 */
export interface CraftSafetyFinding {
  kind: string;
  line?: number;
  text: string;
  suggestion: string;
  message: string;
}

/**
 * The endpoint's safety verdict. The contract fixes only that it is an
 * object; the fields below are the shapes the backend scanner produces
 * (an ok/passed flag plus a findings list under one of these keys). The
 * index signature keeps unknown extra fields from breaking the parse.
 */
export interface CraftSafety {
  ok?: boolean;
  passed?: boolean;
  warnings?: (string | CraftSafetyFinding)[];
  findings?: (string | CraftSafetyFinding)[];
  issues?: (string | CraftSafetyFinding)[];
  [key: string]: unknown;
}

/** Response body of POST /api/music-prompts/craft. */
export interface CraftResult {
  platform: string;
  title: string;
  style: string;
  exclude: string;
  lyrics: string;
  safety?: CraftSafety;
}

/** The tempo band hint for the current form state (substyle band wins for synthwave). */
export function craftTempoHint(form: Pick<CraftFormState, "family" | "substyle">): string {
  const family = CRAFT_FAMILIES.find((f) => f.id === form.family);
  if (!family) return "";
  const sub = family.substyles?.find((s) => s.id === form.substyle);
  return sub ? sub.tempoHint : family.tempoHint;
}

/**
 * Assemble the endpoint request from form state. Empty optionals are left
 * out so the backend applies its own defaults (family tempo band, family
 * theme handling); substyle only exists for synthwave, so it is dropped
 * for every other family even if the form still holds a stale value.
 */
export function buildCraftRequest(form: CraftFormState): CraftRequest {
  const req: CraftRequest = { family: form.family, vocal: form.vocal };
  if (form.family === "synthwave") req.substyle = form.substyle;
  const bpm = Number.parseInt(form.tempo.trim(), 10);
  if (Number.isFinite(bpm) && bpm > 0) req.tempo_bpm = bpm;
  const theme = form.theme.trim();
  if (theme) req.theme = theme;
  return req;
}

/** Normalize a safety verdict's findings list out of whichever key carries it. */
export function safetyFindings(
  safety: CraftSafety | undefined | null,
): (string | CraftSafetyFinding)[] {
  if (!safety) return [];
  for (const key of ["warnings", "findings", "issues"] as const) {
    const value = safety[key];
    if (Array.isArray(value)) return value;
  }
  return [];
}

/** True when the safety verdict reports any problem: a false flag or any finding. */
export function safetyHasProblems(safety: CraftSafety | undefined | null): boolean {
  if (!safety) return false;
  if (safety.ok === false || safety.passed === false) return true;
  return safetyFindings(safety).length > 0;
}

/** Minimal Response shape the caller needs; the global fetch satisfies it. */
export interface CraftFetchResponse {
  ok: boolean;
  status: number;
  statusText: string;
  json: () => Promise<unknown>;
}

export type CraftFetchFn = (url: string, init: RequestInit) => Promise<CraftFetchResponse>;

/**
 * POST the assembled brief to the craft endpoint. Mirrors the generator's
 * /generate call (same base, same detail-on-error handling); the fetch is
 * injectable so tests can drive it without a server.
 */
export async function generateCraftPrompt(
  request: CraftRequest,
  deps: { apiBase: string; fetchFn?: CraftFetchFn },
): Promise<CraftResult> {
  const doFetch: CraftFetchFn = deps.fetchFn ?? (async (url, init) => await fetch(url, init));
  const res = await doFetch(`${deps.apiBase}/api/music-prompts/craft`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (!res.ok) {
    const err = (await res.json().catch(() => ({ detail: res.statusText }))) as {
      detail?: string;
    };
    throw new Error(err.detail ?? "Craft generation failed");
  }
  return (await res.json()) as CraftResult;
}
