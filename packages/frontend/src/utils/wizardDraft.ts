/**
 * Wizard draft persistence — lets an in-progress music video survive a reload.
 *
 * Only a lightweight draft is stored (step + config + audio name). The actual
 * `File` object can't cross a reload, so on resume the wizard restores the step
 * and config and prompts Maya to pick the track again (drop or Media Library).
 * The draft lives in `sessionStorage` so it's scoped to the tab and cleared
 * when the tab closes.
 *
 * Shape:
 *   { step, config, audioName, updatedAt }
 */

import type { GenerationConfig, WizardStep } from "../features/music-video/types";

const DRAFT_KEY = "__nma.wizardDraft";

export interface WizardDraft {
  step: WizardStep;
  config: GenerationConfig;
  audioName: string | null;
  updatedAt: number;
}

export function loadWizardDraft(): WizardDraft | null {
  try {
    const raw = sessionStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    let parsed: unknown;
    try {
      parsed = JSON.parse(raw);
    } catch {
      return null;
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
    const draft = parsed as WizardDraft;
    if (!("step" in draft) || !("config" in draft)) return null;
    return draft;
  } catch {
    return null;
  }
}

export function saveWizardDraft(draft: WizardDraft): void {
  try {
    sessionStorage.setItem(
      DRAFT_KEY,
      JSON.stringify({ ...draft, updatedAt: Date.now() }),
    );
  } catch {
    /* private mode / storage unavailable — ignore */
  }
}

export function clearWizardDraft(): void {
  try {
    sessionStorage.removeItem(DRAFT_KEY);
  } catch {
    /* ignore */
  }
}
