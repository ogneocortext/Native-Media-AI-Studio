/**
 * Frame strip state for the Storyboards page (T-VID-46): lists strips,
 * loads the selected one, tracks edits (reorder, tray moves, labels,
 * holds), uploads frame images, and saves the record back through the
 * API. Mirrors useStoryboardBoard's shape so the two editors behave the
 * same way: edits are local until Save, and Save is what the preview
 * and any other consumer read.
 */

import { useCallback, useEffect, useState } from "react";
import {
  createStoryboardStrip,
  getStoryboardStrip,
  listStoryboardStrips,
  saveStoryboardStrip,
  uploadStripFrames,
} from "../../services/api/storyboards";
import type { StoryboardStrip, StoryboardStripSummary } from "./boardTypes";

export function useStoryboardStrip(boardSlug: string | null) {
  const [summaries, setSummaries] = useState<StoryboardStripSummary[]>([]);
  const [stripId, setStripId] = useState<string | null>(null);
  const [strip, setStrip] = useState<StoryboardStrip | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const refreshSummaries = useCallback(async () => {
    try {
      setSummaries(await listStoryboardStrips());
    } catch {
      setSummaries([]);
    }
  }, []);

  useEffect(() => {
    void refreshSummaries();
  }, [refreshSummaries]);

  // Default selection: the strip bound to this board when one exists,
  // otherwise the most recently edited strip. Runs only while nothing
  // is selected, so it never yanks a strip out from under the user.
  useEffect(() => {
    if (stripId || summaries.length === 0) return;
    const forBoard = boardSlug ? summaries.find((s) => s.board_slug === boardSlug) : undefined;
    setStripId((forBoard ?? summaries[0]).id);
  }, [summaries, stripId, boardSlug]);

  useEffect(() => {
    if (!stripId) {
      setStrip(null);
      return;
    }
    let cancelled = false;
    getStoryboardStrip(stripId)
      .then((data) => {
        if (cancelled) return;
        setStrip(data);
        setDirty(false);
        setError(null);
        setSaved(false);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [stripId]);

  const editStrip = useCallback((patch: Partial<StoryboardStrip>) => {
    setStrip((prev) => (prev ? { ...prev, ...patch } : prev));
    setDirty(true);
    setSaved(false);
  }, []);

  const handleCreate = useCallback(
    async (title: string) => {
      setError(null);
      try {
        const created = await createStoryboardStrip(title, boardSlug);
        await refreshSummaries();
        setStripId(created.id);
        setStrip(created);
        setDirty(false);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    },
    [boardSlug, refreshSummaries],
  );

  const handleSave = useCallback(async () => {
    if (!strip) return;
    setSaving(true);
    setError(null);
    try {
      const result = await saveStoryboardStrip(strip.id, strip);
      setStrip(result.strip);
      setDirty(false);
      setSaved(true);
      await refreshSummaries();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }, [strip, refreshSummaries]);

  const handleUpload = useCallback(
    async (files: File[]) => {
      if (!strip || files.length === 0) return;
      setUploading(true);
      setError(null);
      try {
        const result = await uploadStripFrames(strip.id, files);
        setStrip(result.strip);
        setDirty(false);
        setSaved(true);
        await refreshSummaries();
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setUploading(false);
      }
    },
    [strip, refreshSummaries],
  );

  return {
    summaries,
    stripId,
    setStripId,
    strip,
    dirty,
    saving,
    uploading,
    error,
    saved,
    editStrip,
    handleCreate,
    handleSave,
    handleUpload,
  };
}
