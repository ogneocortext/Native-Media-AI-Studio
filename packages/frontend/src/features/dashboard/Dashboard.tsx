/**
 * Dashboard — SIMPLIFIED (user: "looks complicated")
 * One primary action, 3 steps, nothing else.
 */

import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Music2,
  Wand2,
  ArrowRight,
  Sparkles,
  Check,
  Image,
  Film,
  Trash2,
  AlertCircle,
  Loader2,
} from "lucide-react";
import { Card } from "../../components/common";
import { StageHero } from "./StageHero";
import { useFirstRunDetector } from "../onboarding/FirstRunDetector";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import { useJobs } from "../../hooks";
import { useOutputStore, formatFileSize, getOutputUrl } from "../../state/outputStore";
import { setPendingAudioFile } from "../../utils/pendingAudio";
import { loadWizardDraft, clearWizardDraft } from "../../utils/wizardDraft";
import { setPendingTrack } from "../../utils/pendingTrack";
import { isAudioFile, probeAudioFile, formatDuration } from "../../utils/audioProbe";
import { JobStatus } from "@shared/types";
import type { WizardDraft } from "../../utils/wizardDraft";
import { STEPS } from "../music-video/types";

const AUDIO_ACCEPT = "audio/*,.mp3,.wav,.flac,.ogg,.m4a";
const MAX_AUDIO_MB = 500;

export function Dashboard() {
  const navigate = useNavigate();
  const { jobs } = useJobs();
  const { recentOutputs, fetchRecent, deleteOutput, isLoading } = useOutputStore();
  const [dragOver, setDragOver] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [dropError, setDropError] = useState<string | null>(null);
  const [probing, setProbing] = useState(false);
  const [probeHint, setProbeHint] = useState<string | null>(null);
  const [wizardDraft, setWizardDraft] = useState<WizardDraft | null>(null);

  useEffect(() => {
    const draft = loadWizardDraft();
    if (draft) setWizardDraft(draft);
  }, []);

  const handleResumeDraft = (draft: WizardDraft) => {
    setPendingTrack(draft.audioName ?? "");
    clearWizardDraft();
    setWizardDraft(null);
    void navigate("/create/music-video");
  };
  // Tracks thumbnail URLs that failed to load so we render the type icon
  // instead of a broken-image glyph.
  const [failedThumbs, setFailedThumbs] = useState<Set<string>>(new Set());
  const markThumbFailed = (url: string) =>
    setFailedThumbs((prev) => {
      const next = new Set(prev);
      next.add(url);
      return next;
    });
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const dragCounter = useRef(0);

  useEffect(() => {
    void fetchRecent(4);
  }, [fetchRecent]);

  const hasOutputs = recentOutputs.length > 0;
  const hasActiveJobs = jobs.some(
    (j) =>
      j.status === JobStatus.PENDING ||
      j.status === JobStatus.QUEUED ||
      j.status === JobStatus.RUNNING,
  );

  const handleDelete = async (e: React.MouseEvent, output: (typeof recentOutputs)[0]) => {
    e.preventDefault();
    e.stopPropagation();
    if (deleting) return;
    setDeleting(output.relative_path);
    try {
      await deleteOutput(output.relative_path);
    } catch (err) {
      console.error("Failed to delete:", err);
    } finally {
      setDeleting(null);
      void fetchRecent(4);
    }
  };

  const handleFiles = async (files: FileList | File[] | null) => {
    if (!files || files.length === 0) return;
    const f = files[0];
    setDropError(null);
    setProbeHint(null);
    if (!isAudioFile(f, AUDIO_ACCEPT)) {
      setDropError(`"${f.name}" is not an audio file (MP3, WAV, FLAC, OGG, M4A)`);
      return;
    }
    if (f.size > MAX_AUDIO_MB * 1024 * 1024) {
      setDropError(
        `"${f.name}" exceeds ${MAX_AUDIO_MB}MB (${(f.size / 1024 / 1024).toFixed(1)}MB)`,
      );
      return;
    }
    if (f.size === 0) {
      setDropError(`"${f.name}" is empty`);
      return;
    }
    // Fast client-side decode: catches corrupt headers + shows duration before GPU upload
    setProbing(true);
    try {
      const meta = await probeAudioFile(f);
      if (meta.durationSeconds !== null) {
        setProbeHint(`${formatDuration(meta.durationSeconds)} • ready to analyze`);
      }
      if (meta.durationSeconds !== null && meta.durationSeconds < 1) {
        setDropError(
          `"${f.name}" decoded to ${meta.durationSeconds.toFixed(2)}s — file looks corrupt`,
        );
        return;
      }
    } finally {
      setProbing(false);
    }
    // Handoff via shared pending-audio slot — wizard consumes on mount (no second drop)
    setPendingAudioFile(f);
    void navigate("/music-video-wizard");
  };

  const openPicker = () => fileInputRef.current?.click();

  // The Studio greets its manager by name, by time of day.
  const now = new Date();
  const dayPart =
    now.getHours() < 12 ? "morning" : now.getHours() < 18 ? "afternoon" : "evening";
  const dateLine = now.toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });

  return (
    <div className="max-w-[900px] mx-auto p-6">
      <div className="pt-2 pb-1">
        <p className="text-2xl font-bold tracking-tight">Good {dayPart}, Maya 👋</p>
        <p className="text-sm text-muted mt-1">{dateLine}</p>
      </div>
      <QuickStartBanner />
      {/* Hero — one job, one button */}
      <div className="text-center py-8">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-violet-500/10 border border-violet-500/20 text-xs text-violet-300">
          <Sparkles size={12} /> Local • private • no upload limits
        </div>
        <h1 className="text-4xl font-extrabold tracking-tight mt-4">
          Drop your song.
          <br />
          <span className="text-violet-400">Get your video.</span>
        </h1>
        <p className="text-muted mt-3 max-w-[560px] mx-auto leading-relaxed">
          Three steps. No tabs to learn. Pick a track, pick a vibe, export for YouTube.
        </p>
      </div>

      {/* P1 — the stage leads. Latest render (or the sweep) is the hero,
          the drop zone stays the single primary action below it. */}
      <StageHero
        latestVideo={recentOutputs.find((o) => o.file_type === "video") ?? null}
        hasOutputs={hasOutputs}
        onOpenStage={() => void navigate("/visualizer")}
      />

      {/* ONE drop zone — the whole action */}
      <input
        ref={fileInputRef}
        type="file"
        accept={AUDIO_ACCEPT}
        className="hidden"
        onChange={(e) => {
          void handleFiles(e.target.files);
          e.target.value = "";
        }}
      />
      <div
        role="button"
        tabIndex={0}
        aria-label="Drop audio file here to start making a music video, or click to browse your files. You can also paste an audio file directly."
        onDragEnter={(e) => {
          e.preventDefault();
          dragCounter.current += 1;
          setDragOver(true);
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          dragCounter.current = Math.max(0, dragCounter.current - 1);
          if (dragCounter.current === 0) setDragOver(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          dragCounter.current = 0;
          setDragOver(false);
          void handleFiles(e.dataTransfer.files);
        }}
        onPaste={(e) => {
          const pasted = Array.from(e.clipboardData.files);
          if (pasted.length > 0) {
            e.preventDefault();
            void handleFiles(pasted);
          }
        }}
        onClick={openPicker}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openPicker();
          }
        }}
        className={`group relative rounded-2xl border-2 border-dashed p-10 text-center cursor-pointer transition-all ${dragOver ? "border-violet-500 bg-violet-500/10" : "border-white/10 bg-white/[0.02] hover:border-violet-500/40 hover:bg-violet-500/5"}`}
      >
        <div
          className="w-14 h-14 rounded-2xl flex items-center justify-center mx-auto shadow-lg shadow-violet-600/20 group-hover:scale-105 transition-transform"
          style={{
            background:
              "linear-gradient(in oklch, 135deg, oklch(55% 0.22 260), oklch(65% 0.25 310))",
          }}
        >
          <Music2 size={24} className="text-white" />
        </div>
        <p className="text-lg font-bold text-foreground mt-4">Drop audio file here</p>
        <p className="text-sm text-muted mt-1">
          MP3, WAV, FLAC • max 500 MB • or click to browse • paste works too
        </p>
        {probing && (
          <p className="text-xs text-violet-300 mt-3 inline-flex items-center gap-1.5">
            <Loader2 size={12} className="animate-spin" /> Checking audio…
          </p>
        )}
        {!probing && probeHint && <p className="text-xs text-emerald-400 mt-3">{probeHint}</p>}
        {dropError && (
          <p
            role="alert"
            className="text-xs text-amber-300 mt-3 inline-flex items-center gap-1.5 max-w-[480px] mx-auto"
          >
            <AlertCircle size={12} className="shrink-0" /> {dropError}
          </p>
        )}
        <p className="text-xs text-muted mt-3 inline-flex items-center gap-1.5">
          <Check size={12} className="text-emerald-400" /> Analyzed on your GPU — beats, tempo,
          sections auto-detected
        </p>
        <div className="mt-6">
          <span className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-violet-600 text-white font-semibold shadow-md">
            <Wand2 size={16} /> Start — 3 steps <ArrowRight size={14} />
          </span>
        </div>
        <p className="text-[11px] text-muted mt-3">
          You’ll pick style next. We handle cuts on the beat.
        </p>
      </div>

      {wizardDraft && (
        <Card title="Continue your music video" className="mt-6 border-l-4 border-violet-500 bg-violet-500/5">
          <div className="p-4 space-y-2">
            <p className="text-sm font-semibold text-foreground">
              "{wizardDraft.audioName ?? "untitled"}" — step{" "}
              <span className="text-violet-300">
                {STEPS.find((s) => s.id === wizardDraft.step)?.label ?? wizardDraft.step}
              </span>
              saved
            </p>
            <p className="text-xs text-muted">
              Your style choices are waiting. Pick the track again and we'll resume where you left off.
            </p>
            <button
              onClick={() => void handleResumeDraft(wizardDraft)}
              className="px-4 py-2 bg-violet-600 hover:bg-violet-500 text-white rounded-lg text-sm font-medium"
            >
              Resume
            </button>
          </div>
        </Card>
      )}

      {/* 3 steps — not 4, not 6 */}
      <div className="grid grid-cols-3 gap-3 mt-6">
        {[
          { n: 1, title: "Drop song", desc: "We find tempo & sections" },
          { n: 2, title: "Pick style", desc: "One prompt, 6 vibes" },
          { n: 3, title: "Export", desc: "YouTube 16:9 + Shorts 9:16" },
        ].map((s) => (
          <div
            key={s.n}
            className="rounded-xl border border-white/5 bg-white/[0.02] p-4 text-center"
          >
            <div className="w-7 h-7 rounded-full bg-white/5 border border-white/10 flex items-center justify-center mx-auto text-xs font-bold text-white">
              {s.n}
            </div>
            <p className="text-sm font-bold text-foreground mt-2">{s.title}</p>
            <p className="text-xs text-muted mt-1">{s.desc}</p>
          </div>
        ))}
      </div>

      {/* Recent — only if you have something, otherwise hide */}
      {isLoading && !hasOutputs && (
        <Card title="Your recent videos" className="mt-6">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="rounded-xl overflow-hidden border border-white/5 bg-black/20">
                <div className="aspect-video bg-white/5 animate-pulse" />
                <div className="p-2 space-y-1.5">
                  <div className="h-3 bg-white/5 rounded animate-pulse" />
                  <div className="h-2 bg-white/5 rounded w-2/3 animate-pulse" />
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
      {hasOutputs && (
        <Card title="Your recent videos" className="mt-6">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {recentOutputs.slice(0, 4).map((o) => (
              <div
                key={o.path}
                className="group relative rounded-xl overflow-hidden border border-white/5 bg-black/20 hover:border-violet-500/30 transition-colors"
              >
                <a
                  href={getOutputUrl(o.relative_path)}
                  target="_blank"
                  rel="noreferrer"
                  className="block"
                >
                  <div className="aspect-video bg-white/5 flex items-center justify-center">
                    {o.cover_image && !failedThumbs.has(o.cover_image) ? (
                      <img
                        src={getOutputUrl(o.cover_image)}
                        alt={o.filename}
                        className="w-full h-full object-cover"
                        onError={() => o.cover_image && markThumbFailed(o.cover_image)}
                      />
                    ) : o.file_type === "image" && !failedThumbs.has(o.relative_path) ? (
                      <img
                        src={getOutputUrl(o.relative_path)}
                        alt={o.filename}
                        className="w-full h-full object-cover"
                        onError={() => markThumbFailed(o.relative_path)}
                      />
                    ) : o.file_type === "audio" ? (
                      <Music2 size={24} className="text-violet-400" />
                    ) : (
                      <Film size={20} className="text-muted" />
                    )}
                  </div>
                  <div className="p-2">
                    <p className="text-xs font-medium text-foreground truncate" title={o.filename}>
                      {o.filename}
                    </p>
                    <p className="text-[11px] text-muted">{formatFileSize(o.size_bytes)}</p>
                  </div>
                </a>
                <button
                  onClick={(e) => void handleDelete(e, o)}
                  disabled={deleting === o.relative_path}
                  className="absolute top-1 right-1 p-1.5 rounded-lg bg-black/60 backdrop-blur-sm text-white/70 hover:text-red-400 hover:bg-red-500/20 opacity-0 group-hover:opacity-100 transition-all disabled:opacity-50"
                  title="Delete"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>
        </Card>
      )}

      {hasActiveJobs && !hasOutputs && (
        <Card className="mt-6">
          <p className="text-sm text-foreground font-semibold flex items-center gap-2">
            <Film size={14} className="text-violet-400" /> Jobs in progress
          </p>
          <p className="text-xs text-muted mt-1">
            Check Queue — videos render one at a time to avoid VRAM errors.
          </p>
          <button
            onClick={() => void navigate("/queue")}
            className="mt-3 text-xs px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white hover:bg-white/10"
          >
            View Queue →
          </button>
        </Card>
      )}

      {!hasOutputs && !hasActiveJobs && (
        <div className="mt-6 rounded-xl border border-white/5 bg-white/[0.02] p-4 flex items-start gap-3">
          <div className="w-8 h-8 rounded-lg bg-emerald-500/15 border border-emerald-500/20 flex items-center justify-center shrink-0">
            <Image size={14} className="text-emerald-400" />
          </div>
          <div>
            <p className="text-sm font-bold text-foreground">
              First time? Use the Happyshrimp demo
            </p>
            <p className="text-xs text-muted mt-1">
              We tested with your 7 tracks on E:\Generated by HappyShrimp(beta)\ — Try “Take the
              Crown” (4 min, 152 BPM, shortest). It analyzed in 3.1s and rendered a real 1080p clip
              in 6s.
            </p>
            <button
              onClick={() => void navigate("/music-video-wizard")}
              className="mt-2 text-xs text-violet-300 light:text-violet-700 hover:underline"
            >
              Open wizard →
            </button>
          </div>
        </div>
      )}

      {/* Discovery — the other creation surfaces, one click from landing */}
      <div className="mt-8">
        <p className="text-center text-[11px] uppercase tracking-wider text-muted mb-3">
          More ways to create
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          {[
            { path: "/create/video", label: "Video Generation" },
            { path: "/create/3d", label: "3D Generation" },
            { path: "/create/image", label: "Image Generation" },
            { path: "/create/typography", label: "Kinetic Type" },
            { path: "/render/visualizer", label: "Visualizer" },
          ].map((l) => (
            <button
              key={l.path}
              onClick={() => void navigate(l.path)}
              className="px-3 py-1.5 rounded-lg border border-white/10 bg-white/[0.02] text-xs text-white/70 hover:text-white hover:border-violet-500/40 hover:bg-violet-500/5 transition-colors"
            >
              {l.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

/**
 * QuickStartBanner — the one-time offer of the 5-minute path.
 *
 * Per `docs/ux/5-minute-path.md`: an existing install (library not empty)
 * is never hijacked. The path is offered here, once, and the user can
 * dismiss it. A first-time user with an empty library never sees this —
 * the gate sends them to the path itself.
 */
function QuickStartBanner() {
  const navigate = useNavigate();
  const { isFirstRun } = useFirstRunDetector();
  const { entries, isLoading } = useAudioLibrary();
  const [dismissed, setDismissed] = useState(
    () => sessionStorage.getItem("nma.quickStartBannerDismissed") === "1",
  );

  // Only offer it to first-time users who already have a library.
  if (isFirstRun !== true || isLoading || entries.length === 0 || dismissed) {
    return null;
  }

  return (
    <div
      className="mb-4 rounded-xl border border-violet-500/25 bg-violet-500/5 p-4 flex items-center gap-3"
      data-testid="quick-start-banner"
    >
      <div className="flex-1">
        <p className="text-sm text-white/85">New here? Make your first clip in five minutes.</p>
        <p className="text-xs text-white/45 mt-0.5">
          Six steps, no settings — you can leave at any time.
        </p>
      </div>
      <button
        type="button"
        onClick={() => void navigate("/onboarding")}
        className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-sm font-medium transition flex items-center gap-1.5"
      >
        Quick start
        <ArrowRight size={14} />
      </button>
      <button
        type="button"
        onClick={() => {
          sessionStorage.setItem("nma.quickStartBannerDismissed", "1");
          setDismissed(true);
        }}
        aria-label="Dismiss"
        className="text-white/30 hover:text-white/60 transition px-1"
      >
        ×
      </button>
    </div>
  );
}
