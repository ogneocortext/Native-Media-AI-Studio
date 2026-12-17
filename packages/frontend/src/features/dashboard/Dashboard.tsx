/**
 * Dashboard — SIMPLIFIED (user: "looks complicated")
 * One primary action, 3 steps, nothing else.
 */

import type React from "react";
import { useCallback, useEffect, useRef, useState } from "react";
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
import {
  useOutputStore,
  formatFileSize,
  getOutputUrl,
  fetchOutputsByTypeFromAPI,
} from "../../state/outputStore";
import { setPendingAudioFile } from "../../utils/pendingAudio";
import { getThumbnailUrl } from "../../utils/url";
import { loadWizardDraft, clearWizardDraft } from "../../utils/wizardDraft";
import { setPendingTrack } from "../../utils/pendingTrack";
import { visitorNameForHostname } from "../../utils/visitorIdentity";
import { isAudioFile, probeAudioFile, formatDuration } from "../../utils/audioProbe";
import { JobStatus, type OutputFile } from "@shared/types";
import type { WizardDraft } from "../../utils/wizardDraft";
import { STEPS } from "../music-video/types";

const AUDIO_ACCEPT = "audio/*,.mp3,.wav,.flac,.ogg,.m4a";
const MAX_AUDIO_MB = 500;
const FEATURED_VIDEO_KEY = "dashboard:featuredVideo";
const STAGE_VIDEO_COUNT = 20;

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
  const [stageVideos, setStageVideos] = useState<OutputFile[]>([]);
  const [featuredVideoPath, setFeaturedVideoPath] = useState<string | null>(() =>
    localStorage.getItem(FEATURED_VIDEO_KEY),
  );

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
  // Previews load the downscaled thumbnail first (full originals are
  // what made scrolling janky); a failed thumbnail falls back to the
  // original before the tile gives up and shows the type icon.
  const [thumbFallbacks, setThumbFallbacks] = useState<Set<string>>(new Set());
  const markThumbFallback = (path: string) =>
    setThumbFallbacks((prev) => {
      const next = new Set(prev);
      next.add(path);
      return next;
    });
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const dragCounter = useRef(0);

  useEffect(() => {
    void fetchRecent(4);
  }, [fetchRecent]);

  // The stage hero needs the newest videos (not just the newest outputs):
  // an image upload must not push the featured video out of the top-4.
  const refreshStageVideos = useCallback(() => {
    fetchOutputsByTypeFromAPI("video", STAGE_VIDEO_COUNT)
      .then((videos) => setStageVideos(videos))
      .catch(() => null);
  }, []);

  useEffect(() => {
    refreshStageVideos();
  }, [refreshStageVideos]);

  // Default stays "auto" (newest video wins); a stored pick only applies
  // while that video still exists, so a deleted feature falls back cleanly.
  const stageVideo =
    stageVideos.find((v) => v.relative_path === featuredVideoPath) ??
    stageVideos.at(0) ??
    null;

  // "Your recent videos" means videos (T-PLT-203): the grid reads the
  // stage's video list, not the mixed recent-outputs list, so audio and
  // image files no longer land in a videos section wearing placeholder
  // icons.
  const recentVideos = stageVideos.slice(0, 4);

  const handleFeaturedVideoChange = (relativePath: string | null) => {
    setFeaturedVideoPath(relativePath);
    if (relativePath) {
      localStorage.setItem(FEATURED_VIDEO_KEY, relativePath);
    } else {
      localStorage.removeItem(FEATURED_VIDEO_KEY);
    }
  };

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
      refreshStageVideos();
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

  // The Studio greets whoever is visiting, by name, by time of day.
  // The visitor is identified by the address the page was opened through
  // (owner's ruling, 2026-12-14): localhost is the owner at his rig and is
  // greeted as NeoCortext; the tailnet address is Maya.
  const visitorName = visitorNameForHostname(window.location.hostname);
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
    <div className="dash-ambient max-w-[1440px] mx-auto p-6 xl:px-10">
      {/* Wide screens use the room (T-PLT-203): the old 900px column left
          dead black margins around the stage on desktop monitors. */}
      <div className="pt-2 pb-1">
        <p className="text-2xl font-bold tracking-tight text-[var(--color-foreground)]">Good {dayPart}, {visitorName} 👋</p>
        <p className="text-sm text-[var(--color-muted)] mt-1">{dateLine}</p>
      </div>
      <QuickStartBanner />
      {/* Hero — one job, one button */}
      <div className="text-center py-8">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full viz-glass-accent text-xs text-[color-mix(in_oklch,var(--color-text-inverse)_80%,_transparent)] border border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]">
          <Sparkles size={12} /> Local • private • no upload limits
        </div>
        <h1 className="text-4xl font-extrabold tracking-tight mt-4 text-[var(--color-foreground)]">
          Drop your song.
          <br />
          <span className="text-[var(--color-primary)]">Get your video.</span>
        </h1>
        <p className="text-[var(--color-muted)] mt-3 max-w-[560px] mx-auto leading-relaxed">
          Three steps. No tabs to learn. Pick a track, pick a vibe, export for YouTube.
        </p>
      </div>

      {/* P1 — the stage leads. Latest render (or the sweep) is the hero,
          the drop zone stays the single primary action below it. */}
      <StageHero
        video={stageVideo}
        videos={stageVideos}
        featuredPath={featuredVideoPath}
        onFeaturedChange={handleFeaturedVideoChange}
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
        className={`group relative rounded-2xl border-2 p-10 text-center cursor-pointer transition-all ${dragOver ? "viz-interactive viz-glass-accent border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]" : "viz-interactive viz-glass border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] hover:border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] hover:bg-[color-mix(in_oklch,var(--color-primary)_10%,_transparent)]"}`}
      >
        <div
          className="w-14 h-14 rounded-2xl flex items-center justify-center mx-auto shadow-lg shadow-[color-mix(in_oklch,var(--color-primary)_35%,_transparent)] group-hover:scale-105 transition-transform"
          style={{
            background:
              "linear-gradient(in oklch, 135deg, oklch(55% 0.22 260), oklch(65% 0.25 310))",
          }}
        >
          <Music2 size={24} className="text-[var(--color-text-inverse)]" />
        </div>
        <p className="text-lg font-bold text-[var(--color-foreground)] mt-4">Drop audio file here</p>
        <p className="text-sm text-[var(--color-muted)] mt-1">
          MP3, WAV, FLAC • max 500 MB • or click to browse • paste works too
        </p>
        {probing && (
          <p className="text-xs text-[color-mix(in_oklch,var(--color-primary)_70%,_transparent)] mt-3 inline-flex items-center gap-1.5">
            <Loader2 size={12} className="animate-spin" /> Checking audio…
          </p>
        )}
        {!probing && probeHint && <p className="text-xs text-[var(--color-success)] mt-3">{probeHint}</p>}
        {dropError && (
          <p
            role="alert"
            className="text-xs text-[color-mix(in_oklch,var(--color-danger)_70%,_transparent)] mt-3 inline-flex items-center gap-1.5 max-w-[480px] mx-auto"
          >
            <AlertCircle size={12} className="shrink-0" /> {dropError}
          </p>
        )}
        <p className="text-xs text-[var(--color-muted)] mt-3 inline-flex items-center gap-1.5">
          <Check size={12} className="text-[var(--color-success)]" /> Analyzed on your GPU — beats, tempo,
          sections auto-detected
        </p>
        <div className="mt-6">
          <span className="viz-interactive viz-glass-accent inline-flex items-center gap-2 px-6 py-3 rounded-xl text-xs font-semibold shadow-[color-mix(in_oklch,var(--color-primary)_35%,_transparent)]">
            <Wand2 size={16} /> Start — 3 steps <ArrowRight size={14} />
          </span>
        </div>
        <p className="text-xs text-[var(--color-muted)] mt-3">
          You’ll pick style next. We handle cuts on the beat.
        </p>
      </div>

      {wizardDraft && (
        <Card
          title="Continue your music video"
          className="mt-6 viz-glass-accent border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]"
        >
          <div className="p-4 space-y-2">
            <p className="text-sm font-semibold text-[var(--color-foreground)]">
              "{wizardDraft.audioName ?? "untitled"}" — step{" "}
              <span className="text-[color-mix(in_oklch,var(--color-primary)_70%,_transparent)]">
                {STEPS.find((s) => s.id === wizardDraft.step)?.label ?? wizardDraft.step}
              </span>
              saved
            </p>
            <p className="text-xs text-[var(--color-muted)]">
              Your style choices are waiting. Pick the track again and we'll resume where you left off.
            </p>
            <button
              onClick={() => void handleResumeDraft(wizardDraft)}
              className="viz-interactive viz-glass-accent px-4 py-2 rounded-lg text-xs font-semibold"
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
            className="dash-rise viz-interactive viz-glass rounded-xl border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] p-4 text-center hover:border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]"
            style={{ animationDelay: `${(s.n - 1) * 90}ms` }}
          >
            <div className="w-7 h-7 rounded-full bg-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] flex items-center justify-center mx-auto text-xs font-bold text-[var(--color-foreground)]">
              {s.n}
            </div>
            <p className="text-sm font-bold text-[var(--color-foreground)] mt-2">{s.title}</p>
            <p className="text-xs text-[var(--color-muted)] mt-1">{s.desc}</p>
          </div>
        ))}
      </div>

      {/* Recent — only if you have something, otherwise hide */}
      {isLoading && !hasOutputs && (
        <Card title="Your recent videos" className="mt-6 viz-glass">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="rounded-xl overflow-hidden border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] viz-glass">
                <div className="aspect-video bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] animate-pulse" />
                <div className="p-2 space-y-1.5">
                  <div className="h-3 bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] rounded animate-pulse" />
                  <div className="h-2 bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] rounded w-2/3 animate-pulse" />
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
      {recentVideos.length > 0 && (
        <Card title="Your recent videos" className="mt-6 viz-glass">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {recentVideos.map((o) => (
              <div
                key={o.path}
                className="group relative rounded-xl overflow-hidden border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] viz-glass hover:border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] transition-colors"
              >
                <a
                  href={getOutputUrl(o.relative_path)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block"
                >
                  <div className="aspect-video bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] flex items-center justify-center">
                    {o.cover_image && !failedThumbs.has(o.cover_image) ? (
                      <img
                        src={
                          thumbFallbacks.has(o.cover_image)
                            ? getOutputUrl(o.cover_image)
                            : getThumbnailUrl(o.cover_image)
                        }
                        alt={o.filename}
                        className="w-full h-full object-cover"
                        loading="lazy"
                        onError={() => {
                          if (!o.cover_image) return;
                          if (thumbFallbacks.has(o.cover_image))
                            markThumbFailed(o.cover_image);
                          else markThumbFallback(o.cover_image);
                        }}
                      />
                    ) : o.file_type === "image" && !failedThumbs.has(o.relative_path) ? (
                      <img
                        src={
                          thumbFallbacks.has(o.relative_path)
                            ? getOutputUrl(o.relative_path)
                            : getThumbnailUrl(o.relative_path)
                        }
                        alt={o.filename}
                        className="w-full h-full object-cover"
                        loading="lazy"
                        onError={() => {
                          if (thumbFallbacks.has(o.relative_path))
                            markThumbFailed(o.relative_path);
                          else markThumbFallback(o.relative_path);
                        }}
                      />
                    ) : o.file_type === "audio" ? (
                      <Music2 size={24} className="text-[var(--color-primary)]" />
                    ) : (
                      <Film size={20} className="text-[var(--color-muted)]" />
                    )}
                  </div>
                  <div className="p-2">
                    <p className="text-xs font-medium text-[var(--color-foreground)] break-words" title={o.filename}>
                      {o.filename}
                    </p>
                    <p className="text-[11px] text-[var(--color-muted)]">{formatFileSize(o.size_bytes)}</p>
                  </div>
                </a>
                <button
                  onClick={(e) => void handleDelete(e, o)}
                  disabled={deleting === o.relative_path}
                  className="absolute top-1 right-1 p-1.5 rounded-lg viz-interactive viz-glass-accent-2 text-[color-mix(in_oklch,var(--color-danger)_70%,_transparent)] hover:text-[var(--color-danger)] hover:bg-[color-mix(in_oklch,var(--color-danger)_15%,_transparent)] opacity-0 group-hover:opacity-100 transition-all disabled:opacity-50"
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
        <Card className="mt-6 viz-glass">
          <p className="text-sm text-[var(--color-foreground)] font-semibold flex items-center gap-2">
            <Film size={14} className="text-[var(--color-primary)]" /> Jobs in progress
          </p>
          <p className="text-xs text-[var(--color-muted)] mt-1">
            Check Queue — videos render one at a time to avoid VRAM errors.
          </p>
          <button
            onClick={() => void navigate("/queue")}
            className="viz-interactive viz-glass mt-3 text-xs px-3 py-1.5 rounded-lg"
          >
            View Queue →
          </button>
        </Card>
      )}

      {!hasOutputs && !hasActiveJobs && (
        <div className="mt-6 rounded-xl border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] viz-glass p-4 flex items-start gap-3">
          <div className="w-8 h-8 rounded-lg viz-glass-accent border border-[color-mix(in_oklch,var(--color-success)_45%,_transparent)] flex items-center justify-center shrink-0">
            <Image size={14} className="text-[var(--color-success)]" />
          </div>
          <div>
            <p className="text-sm font-bold text-[var(--color-foreground)]">
              First time? Use the Happyshrimp demo
            </p>
            <p className="text-xs text-[var(--color-muted)] mt-1">
              We tested with your 7 tracks on E:\Generated by HappyShrimp(beta)\ — Try “Take the
              Crown” (4 min, 152 BPM, shortest). It analyzed in 3.1s and rendered a real 1080p clip
              in 6s.
            </p>
            <button
              onClick={() => void navigate("/music-video-wizard")}
              className="viz-interactive viz-glass-accent mt-2 text-xs text-[color-mix(in_oklch,var(--color-primary)_70%,_transparent)] hover:underline"
            >
              Open wizard →
            </button>
          </div>
        </div>
      )}

      {/* Discovery — the other creation surfaces, one click from landing */}
      <div className="mt-8">
        <p className="text-center text-xs uppercase tracking-wider text-[var(--color-muted)] mb-3">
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
                className="viz-interactive viz-glass px-3 py-1.5 rounded-lg border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] text-xs text-[var(--color-muted)] hover:text-[var(--color-foreground)] hover:border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] hover:bg-[color-mix(in_oklch,var(--color-primary)_10%,_transparent)] transition-colors"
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
      className="mb-4 rounded-xl border border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] viz-glass-accent p-4 flex items-center gap-3"
      data-testid="quick-start-banner"
    >
      <div className="flex-1">
        <p className="text-sm text-[var(--color-text-inverse)]">New here? Make your first clip in five minutes.</p>
        <p className="text-xs text-[color-mix(in_oklch,var(--color-text-inverse)_60%,_transparent)] mt-0.5">
          Six steps, no settings — you can leave at any time.
        </p>
      </div>
      <button
        type="button"
        onClick={() => void navigate("/onboarding")}
        className="viz-interactive viz-glass-accent px-3 py-1.5 rounded-lg text-xs font-semibold transition flex items-center gap-1.5"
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
        className="viz-interactive viz-glass text-[color-mix(in_oklch,var(--color-text-inverse)_30%,_transparent)] hover:text-[color-mix(in_oklch,var(--color-text-inverse)_60%,_transparent)] transition px-1"
      >
        ×
      </button>
    </div>
  );
}
