/**
 * PromptHistoryPanel — version history + repair log per song section.
 *
 * Implements the documented-but-missing "Prompt repair log + version history
 * per song section" (ai-video-trends-2026.md §5 P2; music-video-production.md
 * Phase 2: "save fails + 'no drums' style repairs, versioned").
 *
 * Lists past prompt versions for a track, lets the user fork a new version
 * (with a repair reason), view the ancestry chain, restore, and delete.
 */

import { useCallback, useEffect, useState } from "react";
import { History, Loader2, RefreshCw, GitBranch, Trash2, RotateCcw, X, Check } from "lucide-react";
import {
  getPromptHistory,
  savePromptVersion,
  getPromptChain,
  deletePromptVersion,
  type PromptHistoryEntry,
} from "../../services/api";

interface Props {
  trackFilename: string;
  section?: string;
  onApplyPrompt?: (prompt: string, negativePrompt: string) => void;
}

export function PromptHistoryPanel({ trackFilename, section = "full", onApplyPrompt }: Props) {
  const [entries, setEntries] = useState<PromptHistoryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [showFork, setShowFork] = useState<string | null>(null);
  const [forkReason, setForkReason] = useState("");
  const [forking, setForking] = useState(false);
  const [chain, setChain] = useState<PromptHistoryEntry[] | null>(null);
  const [chainEntry, setChainEntry] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!trackFilename) return;
    setLoading(true);
    try {
      const data = await getPromptHistory({ track_filename: trackFilename, section, limit: 50 });
      setEntries(data);
    } catch {
      /* ignore — no history yet */
    } finally {
      setLoading(false);
    }
  }, [trackFilename, section]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleFork = async (parent: PromptHistoryEntry) => {
    if (!trackFilename) return;
    setForking(true);
    try {
      const res = await savePromptVersion({
        track_filename: trackFilename,
        section: parent.section,
        section_index: parent.section_index,
        prompt: parent.prompt,
        negative_prompt: parent.negative_prompt,
        parent_id: parent.id,
        action: "repair",
        repair_reason: forkReason || "manual fork (versioned)",
        outcome: "draft",
      });
      onApplyPrompt?.(res.entry.prompt, res.entry.negative_prompt);
      setShowFork(null);
      setForkReason("");
      await load();
    } finally {
      setForking(false);
    }
  };

  const handleShowChain = async (id: string) => {
    setChainEntry(id);
    try {
      setChain(await getPromptChain(id));
    } catch {
      setChain(null);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await deletePromptVersion(id);
      await load();
    } catch {
      /* ignore */
    }
  };

  if (!trackFilename) return null;

  return (
    <div
      className="viz-glass rounded-xl border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] p-4 mt-3"
      data-testid="prompt-history"
    >
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm font-semibold text-[var(--color-foreground)] flex items-center gap-2">
          <History size={16} className="text-[var(--color-primary)]" /> Prompt History
          <span className="text-[10px] font-normal text-[var(--color-muted)]">({section})</span>
        </span>
        <div className="flex items-center gap-2">
          {loading && <Loader2 className="w-3.5 h-3.5 animate-spin text-[var(--color-muted)]" />}
          <button
            onClick={() => void load()}
            className="viz-interactive viz-glass p-1.5 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-foreground)]"
            title="Refresh"
          >
            <RefreshCw size={13} />
          </button>
        </div>
      </div>

      {entries.length === 0 && !loading && (
        <p className="text-xs text-[var(--color-muted)]">
          No version history yet — generations are auto-logged as they run.
        </p>
      )}

      <div className="space-y-2">
        {entries.map((e) => (
          <div
            key={e.id}
            className="viz-interactive viz-glass border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] rounded-lg px-3 py-2 hover:border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs">
                <span className="font-mono text-[var(--color-primary)]">v{e.version}</span>
                <span
                  className={`px-1.5 py-0.5 rounded-md text-[10px] border ${
                    e.action === "repair"
                      ? "viz-interactive viz-glass-accent text-[var(--color-warning)] border-[color-mix(in_oklch,var(--color-warning)_45%,_transparent)]"
                      : e.action === "create"
                        ? "viz-interactive viz-glass-accent text-[var(--color-success)] border-[color-mix(in_oklch,var(--color-success)_45%,_transparent)]"
                        : "viz-interactive viz-glass text-[var(--color-primary)] border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]"
                  }`}
                >
                  {e.action}
                </span>
                <span className="text-[10px] text-[var(--color-muted)]">
                  {new Date(e.created_at).toLocaleString()}
                </span>
                <span
                  className={`text-[10px] ${e.outcome === "failed" ? "text-[var(--color-danger)]" : e.outcome === "generated" ? "text-[var(--color-success)]" : "text-[var(--color-muted)]"}`}
                >
                  {e.outcome}
                </span>
              </div>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setShowFork(showFork === e.id ? null : e.id)}
                  className="viz-interactive viz-glass p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-foreground)]"
                  title="Fork repair"
                >
                  <GitBranch size={13} />
                </button>
                <button
                  onClick={() => void handleShowChain(e.id)}
                  className="viz-interactive viz-glass p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-foreground)]"
                  title="View chain"
                >
                  <RefreshCw size={13} />
                </button>
                <button
                  onClick={() => void handleDelete(e.id)}
                  className="viz-interactive viz-glass-accent p-1 rounded-lg text-[var(--color-danger)] hover:text-[var(--color-danger)]"
                  title="Delete"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
            {e.repair_reason && (
              <p className="text-[10px] text-[var(--color-warning)] mt-1">repair: {e.repair_reason}</p>
            )}
            <p className="text-xs text-[var(--color-foreground)]/90 font-mono mt-1 line-clamp-2" title={e.prompt}>
              {e.prompt}
            </p>
            {onApplyPrompt && (
              <button
                onClick={() => onApplyPrompt(e.prompt, e.negative_prompt)}
                className="mt-1.5 text-[10px] text-[var(--color-primary)] hover:text-[color-mix(in_oklch,var(--color-primary)_80%,_transparent)] flex items-center gap-1"
                title="Restore this version into the composer"
              >
                <RotateCcw size={11} /> restore
              </button>
            )}

            {showFork === e.id && (
              <div className="mt-2 flex items-center gap-2">
                <input
                  value={forkReason}
                  onChange={(e) => setForkReason(e.target.value)}
                  placeholder="Repair reason (e.g. 'drums clashed with vocal mix')"
                  className="flex-1 text-xs viz-glass border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] rounded-lg px-2 py-1.5 text-[var(--color-foreground)] placeholder-[var(--color-muted)]"
                />
                <button
                  onClick={() => setShowFork(null)}
                  className="viz-interactive viz-glass p-1.5 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-foreground)]"
                >
                  <X size={13} />
                </button>
                <button
                  onClick={() => void handleFork(e)}
                  disabled={forking}
                  className="viz-interactive viz-glass-accent px-2 py-1.5 rounded-lg text-xs text-[var(--color-text-inverse)] flex items-center gap-1.5 disabled:opacity-50"
                >
                  {forking ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} />}{" "}
                  Fork
                </button>
              </div>
            )}
          </div>
        ))}
      </div>

      {chain && chainEntry && (
        <div className="mt-3 rounded-lg viz-glass border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] p-3">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-[var(--color-foreground)]">Version chain</span>
            <button
              onClick={() => {
                setChain(null);
                setChainEntry(null);
              }}
              className="viz-interactive viz-glass p-1 rounded-lg text-[var(--color-muted)] hover:text-[var(--color-foreground)]"
            >
              <X size={13} />
            </button>
          </div>
          <div className="space-y-1">
            {chain.map((c) => (
              <div key={c.id} className="flex items-center gap-2 text-[11px]">
                <span className="font-mono text-[var(--color-primary)] shrink-0">v{c.version}</span>
                <span className="text-[var(--color-muted)] shrink-0">{c.action}</span>
                <span className="text-[var(--color-foreground)]/70 truncate">{c.prompt}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
