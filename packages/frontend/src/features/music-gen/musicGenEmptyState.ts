/**
 * First-run prompt visibility for the Music Gen page.
 *
 * Lives apart from `MusicGenPage.tsx` on purpose: the unit suite runs in a
 * node environment and only collects `.test.ts` files, and its config
 * deliberately excludes React/CSS/asset imports. Importing the component to
 * reach one pure function would pull the whole react chain into a unit test
 * for no reason.
 */

/** Inputs the first-run prompt decision reads. `historyCount` is the number
 *  of entries in the page's generation history (the local cache merged with
 *  the durable server history), not just tracks made this session. */
export interface MusicEmptyStateInput {
  audioUrl: string;
  busy: boolean;
  error: string;
  historyCount: number;
}

/**
 * The "No music generated yet" prompt is a first-run state: it shows only
 * when nothing has been generated in this session AND the loaded history is
 * empty. Loaded history on its own suppresses it: a returning user with past
 * generations is not a first run, even before they generate anything new.
 */
export function shouldShowMusicEmptyState(input: MusicEmptyStateInput): boolean {
  return !input.audioUrl && !input.busy && !input.error && input.historyCount === 0;
}
