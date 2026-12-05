/**
 * BeatGridTimeline — the beat-grid arrangement surface (T-VID-61).
 *
 * Lays the song's sections out as colored bands (reusing the
 * SectionsDisplay / getEnergyColor palette), gives each section a clip slot
 * (the generated per-section render, when present), and lets the user pick
 * cut/xfade per join. "Assemble" calls the existing POST /api/assemble with
 * the song's beat/downbeat/phrase grid and shows the returned per-join
 * placement report (offset_ms, flagged) inline.
 *
 * No new backend endpoints — assemble + analysis already exist.
 */

import { useMemo, useState } from "react";
import { Clapperboard, Loader2, CheckCircle2, AlertTriangle } from "lucide-react";
import { getEnergyColor } from "../audio-analysis/components/EnergyChart";
import { getOutputUrl } from "../../utils/url";
import { friendlyPipelineError } from "../../utils/errorCopy";
import { assembleBeatQuantized } from "../../services/api/video-render";
import type { AssembleJoinReport } from "../../services/api/types";
import type { AudioAnalysis } from "./types";

type JoinTransition = "cut" | "xfade";

export function BeatGridTimeline({
  analysis,
  generatedSections,
  audioPath,
}: {
  analysis: AudioAnalysis | null;
  generatedSections: string[];
  audioPath?: string | null;
}) {
  const sections = analysis?.sections ?? [];
  const [transitions, setTransitions] = useState<Record<number, JoinTransition>>({});
  const [assembling, setAssembling] = useState(false);
  const [result, setResult] = useState<{
    success: boolean;
    outputPath: string | null;
    joins: AssembleJoinReport[];
    error: string | null;
  } | null>(null);

  const totalDuration = useMemo(
    () => (sections.length ? sections[sections.length - 1].end : 0),
    [sections],
  );

  const setJoin = (i: number, t: JoinTransition) =>
    setTransitions((prev) => ({ ...prev, [i]: t }));

  // A slot with no rendered clip can't be assembled — the backend would fail
  // on a missing input with a cryptic ffmpeg error. Count them so the UI can
  // explain the blocker before the user clicks.
  const missingClips = sections.reduce(
    (n, _s, i) => n + (generatedSections[i] ? 0 : 1),
    0,
  );

  const handleAssemble = async () => {
    if (!sections.length) return;
    if (missingClips > 0) {
      setResult({
        success: false,
        outputPath: null,
        joins: [],
        error: `${missingClips} section${missingClips > 1 ? "s have" : " has"} no rendered clip yet. Generate the section clips first, then assemble.`,
      });
      return;
    }
    setAssembling(true);
    setResult(null);
    // Build a shot manifest: one shot per section, using the generated clip
    // when present (else the section's expected clip name). The join AFTER
    // shot i carries that shot's transition.
    const shotManifest = sections.map((s, i) => {
      const clip = generatedSections[i];
      const shot: Record<string, unknown> = {
        section: s.type,
        duration_seconds: Math.max(0.1, s.end - s.start),
        anchor: "phrase",
      };
      if (clip) shot.output_path = clip;
      if (i < sections.length - 1) shot.transition = transitions[i] ?? "xfade";
      return shot;
    });
    try {
      const res = await assembleBeatQuantized({
        shot_manifest: shotManifest,
        audio_path: audioPath ?? analysis?.stored_path ?? null,
        transition: "xfade",
        transition_duration: 0.5,
        beat_times: analysis?.beat_times ?? null,
        downbeat_times: analysis?.downbeat_times ?? null,
        phrase_times: analysis?.phrase_times ?? null,
      });
      setResult({
        success: res.success,
        outputPath: res.output_path,
        joins: res.joins ?? [],
        error: res.success
          ? null
          : friendlyPipelineError(res.error, "Assembly failed").headline,
      });
    } catch (e) {
      const raw = e instanceof Error ? e.message : "assembly failed";
      setResult({
        success: false,
        outputPath: null,
        joins: [],
        error: friendlyPipelineError(raw, "Assembly failed").headline,
      });
    } finally {
      setAssembling(false);
    }
  };

  if (!sections.length) {
    return (
      <div className="p-4 bg-gray-900 rounded-xl border border-gray-700 text-sm text-gray-400">
        No sections to arrange yet — run analysis on a track first.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Clapperboard size={15} className="text-violet-400" /> Beat-Grid Arrangement
        </h3>
        <span className="text-[11px] text-gray-500">
          {sections.length} sections · {Math.round(totalDuration)}s
        </span>
      </div>

      {/* Section bands — colored by energy, width by duration. */}
      <div className="flex w-full h-6 rounded-lg overflow-hidden border border-gray-700">
        {sections.map((s, i) => {
          const width = totalDuration > 0 ? ((s.end - s.start) / totalDuration) * 100 : 0;
          return (
            <div
              key={i}
              className="h-full flex items-center justify-center text-[9px] text-black/70 font-semibold capitalize"
              style={{ width: `${width}%`, backgroundColor: getEnergyColor(s.energy) }}
              title={`${s.type} · ${s.start.toFixed(1)}s–${s.end.toFixed(1)}s`}
            >
              {width > 5 ? s.type : ""}
            </div>
          );
        })}
      </div>

      {/* Clip slots + per-join transition toggles. */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        {sections.map((s, i) => {
          const clip = generatedSections[i];
          const join = transitions[i] ?? "xfade";
          return (
            <div key={i} className="bg-gray-900 rounded-lg p-2 border border-gray-700">
              <div
                className="aspect-video rounded flex items-center justify-center relative overflow-hidden bg-gray-800"
                style={{ borderTop: `3px solid ${getEnergyColor(s.energy)}` }}
              >
                {clip ? (
                  <video src={getOutputUrl(clip)} className="w-full h-full object-cover" muted />
                ) : (
                  <span className="text-[10px] text-gray-600">no clip</span>
                )}
              </div>
              <p className="text-[11px] text-gray-400 capitalize mt-1 truncate">{s.type}</p>
              {i < sections.length - 1 && (
                <div className="flex gap-1 mt-1">
                  {(["cut", "xfade"] as JoinTransition[]).map((t) => (
                    <button
                      key={t}
                      onClick={() => setJoin(i, t)}
                      className={`flex-1 text-[10px] px-1 py-0.5 rounded border ${
                        join === t
                          ? "bg-violet-600/30 border-violet-500/50 text-violet-200"
                          : "bg-gray-800 border-gray-700 text-gray-400"
                      }`}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <button
        onClick={() => void handleAssemble()}
        disabled={assembling}
        className="w-full md:w-auto px-6 py-2.5 bg-violet-600 hover:bg-violet-500 disabled:opacity-60 text-white rounded-xl flex items-center justify-center gap-2 font-semibold mx-auto"
      >
        {assembling ? <Loader2 size={16} className="animate-spin" /> : <Clapperboard size={16} />}
        {assembling ? "Assembling…" : "Assemble on the grid"}
      </button>

      {result && (
        <div className="space-y-2">
          {result.success ? (
            <p className="text-xs text-emerald-300 flex items-center gap-1">
              <CheckCircle2 size={13} /> Assembled{result.outputPath ? ` → ${result.outputPath}` : ""}
            </p>
          ) : (
            <p className="text-xs text-red-300 flex items-center gap-1">
              <AlertTriangle size={13} /> {result.error ?? "assembly failed"}
            </p>
          )}
          {result.joins.length > 0 && (
            <div className="bg-gray-900 rounded-lg border border-gray-700 p-2 space-y-1">
              <p className="text-[11px] text-gray-500 font-semibold">Per-join placement</p>
              {result.joins.map((j) => (
                <div
                  key={j.index}
                  className="flex items-center justify-between text-[11px]"
                >
                  <span className="text-gray-400 capitalize">
                    join {j.index + 1} · {j.type}
                  </span>
                  <span className={j.flagged ? "text-amber-300" : "text-emerald-300"}>
                    {j.offset_ms.toFixed(1)} ms {j.flagged ? "⚠ flagged" : "✓"}
                  </span>
                </div>
              ))}
              <p className="text-[10px] text-gray-600 pt-1">
                Offset from the nearest beat/phrase. Flagged (&gt;40 ms) means a join
                landed off the grid — adjust the clip lengths or transitions.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}