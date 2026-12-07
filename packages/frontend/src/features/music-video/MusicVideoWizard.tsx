import type React from "react";
import { useState, useCallback, useMemo, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, ChevronLeft, AlertCircle, Check } from "lucide-react";
import { STEPS } from "./types";
import type { WizardStep, AudioAnalysis, GenerationConfig } from "./types";
import type { WizardDraft } from "../../utils/wizardDraft";
import { UploadStep, AnalyzeStep, ConfigureStep, GenerateStep, ReviewStep } from "./steps";
import { savePromptVersion, lipsyncClip, separateAudioFile } from "../../services/api";
import { PromptHistoryPanel } from "./PromptHistoryPanel";
import { consumePendingAudioFile, peekPendingAudioName } from "../../utils/pendingAudio";
import { peekPendingTrack, clearPendingTrack, setPendingTrack } from "../../utils/pendingTrack";
import { loadWizardDraft, saveWizardDraft, clearWizardDraft } from "../../utils/wizardDraft";
import { isAudioFile } from "../../utils/audioProbe";
import { MusicPromptGenerator } from "../music-prompts/MusicPromptGenerator";

const DEFAULT_CONFIG: GenerationConfig = {
  prompt: "",
  negativePrompt: "blurry, low quality, distorted, deformed, ugly, bad anatomy, watermark, text",
  steps: 20,
  cfgScale: 7.0,
  seed: -1,
  styleReferences: [],
  structuredPrompt: {
    shotSize: "Medium",
    cameraAngle: "Eye Level",
    subject: "",
    action: "",
    setting: "",
    lighting: "",
    mood: "",
  },
  verticalFirst: false,
  sectionOverrides: {},
  lipSyncChorus: false,
};

export function MusicVideoWizard() {
  const [currentStep, setCurrentStep] = useState<WizardStep>("upload");
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<AudioAnalysis | null>(null);
  const [config, setConfig] = useState<GenerationConfig>(DEFAULT_CONFIG);
  const [generating, setGenerating] = useState(false);
  const [generationProgress, setGenerationProgress] = useState(0);
  const [generatedSections, setGeneratedSections] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  // Lip-sync (D42) UX state: live status while a MuseTalk job runs, and a
  // persistent list of notes/warnings the user sees on Generate + Review.
  const [lipSyncStatus, setLipSyncStatus] = useState<string | null>(null);
  const [lipSyncNotes, setLipSyncNotes] = useState<string[]>([]);
  const [pendingHint, setPendingHint] = useState<string | null>(() => peekPendingAudioName());
  const [showMusicPrompt, setShowMusicPrompt] = useState(false);
  // Job that hit the poll timeout — polling pauses until the user resumes it.
  const [stalledJob, setStalledJob] = useState<{ jobId: string; sectionLabel: string } | null>(
    null,
  );
  const resumePollRef = useRef<(() => void) | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  /** An in-progress draft that survived a reload, offered for resume. */
  const [resumeDraft, setResumeDraft] = useState<WizardDraft | null>(null);

  const currentStepIndex = STEPS.findIndex((s) => s.id === currentStep);

  const handleFileUpload = useCallback((file: File) => {
    if (!isAudioFile(file)) {
      setError(`"${file.name}" is not an audio file (MP3, WAV, FLAC, OGG, M4A)`);
      return;
    }
    if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    const url = URL.createObjectURL(file);
    objectUrlRef.current = url;
    setAudioFile(file);
    setAudioUrl(url);
    setError(null);
    setPendingHint(null);
  }, []);

  // Dashboard handoff: consume a dropped track exactly once on mount.
  useEffect(() => {
    const pending = consumePendingAudioFile();
    if (pending) {
      handleFileUpload(pending);
      // A fresh drop abandons any stale draft.
      clearWizardDraft();
    } else {
      setPendingHint(null);
      // No live handoff: offer to resume an in-progress draft that survived
      // a reload (track must be re-picked, step + config are restored).
      if (!audioFile && !peekPendingTrack()) {
        const draft = loadWizardDraft();
        if (draft) setResumeDraft(draft);
      }
    }
    return () => {
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    };
  }, [handleFileUpload, audioFile]);

  // Media Library handoff: resume with an existing output/audio file.
  useEffect(() => {
    let cancelled = false;
    const pending = peekPendingTrack();
    if (!pending) return;
    fetch(`/api/audio/file/${encodeURIComponent(pending)}`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.blob();
      })
      .then((blob) => {
        if (cancelled) return;
        const ext = pending.split(".").pop()?.toLowerCase() ?? "mp3";
        const mime =
          ext === "wav"
            ? "audio/wav"
            : ext === "ogg"
              ? "audio/ogg"
              : ext === "m4a"
                ? "audio/mp4"
                : ext === "flac"
                  ? "audio/flac"
                  : "audio/mpeg";
        const file = new File([blob], pending, { type: mime });
        clearPendingTrack();
        handleFileUpload(file);
        // One-click resume: if a draft survived a reload, restore its step +
        // config now that the track is loaded, then clear the draft.
        const draft = loadWizardDraft();
        if (draft) {
          setCurrentStep(draft.step);
          setConfig(draft.config);
          clearWizardDraft();
        }
      })
      .catch(() => {
        if (!cancelled) setError("Failed to load track from Media Library");
      });
    return () => {
      cancelled = true;
    };
  }, [handleFileUpload]);

  // Persist the in-progress draft (step + config + track name) so a reload
  // doesn't lose Maya's work. Saved whenever the step, config, or selected
  // file changes; cleared when a generation finishes or a fresh track is
  // Persist the in-progress draft (step + config + track name) so a reload
  // doesn't lose Maya's work. Saved whenever the step, config, or selected
  // file changes; skipped while a resume draft is being applied so we don't
  // clobber the restored values; cleared when a generation finishes or a
  // fresh track is dropped.
  useEffect(() => {
    if (resumeDraft) return;
    saveWizardDraft({
      step: currentStep,
      config,
      audioName: audioFile ? audioFile.name : null,
      updatedAt: Date.now(),
    });
  }, [currentStep, config, audioFile, resumeDraft]);

  const applyResumeDraft = useCallback(() => {
    if (!resumeDraft) return;
    setCurrentStep(resumeDraft.step);
    setConfig(resumeDraft.config);
    setResumeDraft(null);
    clearWizardDraft();
    if (resumeDraft.audioName) {
      setPendingTrack(resumeDraft.audioName);
    }
  }, [resumeDraft]);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      const file = e.dataTransfer.files.item(0);
      if (file && isAudioFile(file)) handleFileUpload(file);
      else setError("Please upload an audio file (MP3, WAV, FLAC)");
    },
    [handleFileUpload],
  );

  const analyzeAudio = useCallback(async () => {
    if (!audioFile) return;
    setAnalyzing(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", audioFile);
      const res = await fetch("/api/audio/analyze", { method: "POST", body: formData });
      if (!res.ok) {
        const detail = (await res.json().catch(() => ({ detail: res.statusText }))) as {
          detail?: string;
        };
        throw new Error(detail.detail ?? `Analysis failed (${res.status})`);
      }
      const data = (await res.json()) as AudioAnalysis;
      if (data.sections.length === 0)
        throw new Error("Analysis returned no sections");
      setAnalysis(data);
      setCurrentStep("analyze");
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Analysis failed";
      let hint = "";
      if (msg.includes("librosa not installed"))
        hint = " — Backend needs: pip install librosa soundfile";
      else if (msg.includes("Failed to fetch") || msg.includes("Backend not available"))
        hint = " — Ensure backend is running";
      setError(`${msg}${hint}`);
    } finally {
      setAnalyzing(false);
    }
  }, [audioFile]);

  const composedPrompt = useMemo(() => {
    const s = config.structuredPrompt;
    return `${s.shotSize} shot, ${s.cameraAngle.toLowerCase()} angle, ${s.subject} ${s.action}, ${s.setting}, ${s.lighting} lighting, ${s.mood}, cinematic 35mm film`;
  }, [config.structuredPrompt]);

  // Contextual prerequisite note shown under the lip-sync checkbox: explains
  // the isolated-vocals requirement and warns when no chorus exists to sync.
  const lipSyncNote = useMemo<{ text: string; tone: "info" | "warn" } | undefined>(() => {
    if (!config.lipSyncChorus) return undefined;
    const hasChorus = (analysis?.sections ?? []).some((s) =>
      s.type.toLowerCase().includes("chorus"),
    );
    if (analysis && !hasChorus) {
      return {
        text: "No chorus sections detected in this track's analysis — lip-sync will not run.",
        tone: "warn",
      };
    }
    return {
      text: "Best results need the isolated vocals stem, not the full mix — the wizard separates it automatically on first use (one-time, can take minutes). Falls back to the full mix with a warning when separation is unavailable.",
      tone: "info",
    };
  }, [config.lipSyncChorus, analysis]);

  const generateVideo = useCallback(async (disableLipSync = false) => {
    setGenerating(true);
    setGenerationProgress(0);
    setError(null);
    setLipSyncStatus(null);
    setLipSyncNotes([]);
    if (disableLipSync) setConfig((prev) => ({ ...prev, lipSyncChorus: false }));
    const cfg = disableLipSync ? { ...config, lipSyncChorus: false } : config;
    const sections = analysis?.sections ?? [{ type: "full", start: 0, end: 10, energy: 0.5 }];
    // Lip-sync only runs on chorus sections — warn up front when the option
    // is on but the analysis has no chorus to sync.
    if (
      cfg.lipSyncChorus &&
      !sections.some((s) => s.type.toLowerCase().includes("chorus"))
    ) {
      setLipSyncNotes([
        "Lip-sync is enabled but the analysis found no chorus sections — nothing will be synced.",
      ]);
    }
    const results: string[] = [];

    const pollJob = async (
      jobId: string,
      sectionLabel: string,
      opts: {
        maxWaitSeconds?: number;
        onProgress?: (frac: number, message: string) => void;
      } = {},
    ) => {
      const maxWait = opts.maxWaitSeconds ?? 120;
      let start = Date.now();
      for (;;) {
        if ((Date.now() - start) / 1000 >= maxWait) {
          // The backend job may still finish — pause polling and let the
          // user keep waiting (re-attach to the same jobId) or check Queue.
          setStalledJob({ jobId, sectionLabel });
          await new Promise<void>((resolve) => {
            resumePollRef.current = resolve;
          });
          resumePollRef.current = null;
          setStalledJob(null);
          start = Date.now();
          continue;
        }
        const r = await fetch(`/api/jobs/${jobId}`);
        if (!r.ok) throw new Error(`Job poll failed ${r.status}`);
        const job = (await r.json()) as {
          status?: string;
          progress?: number;
          message?: string;
          output_path?: string | null;
          result?: Record<string, unknown> | null;
          error?: string | null;
        };
        // Jobs broadcast real progress (lipsync reports MuseTalk frame %);
        // surface it instead of a flat spinner.
        if (typeof job.progress === "number" && opts.onProgress) {
          opts.onProgress(job.progress, job.message ?? "");
        }
        if (job.status === "completed") {
          const resultPath = job.result?.output_path;
          const fromResult = typeof resultPath === "string" ? resultPath : "";
          const outPath = job.output_path ?? "";
          return (
            outPath ||
            fromResult ||
            `output/video/${sectionLabel}_${jobId}.mp4`
          );
        }
        if (job.status === "failed") throw new Error(job.error ?? `Section ${sectionLabel} failed`);
        await new Promise((res) => setTimeout(res, 1200));
      }
    };

    // Lip-sync prerequisite (D42): MuseTalk syncs markedly better against the
    // isolated vocals stem than the full mix. /api/audio/separate-file returns
    // filesystem paths in stems_paths on both fresh separation and cache hits
    // (stems itself carries playback URLs, which lipsync cannot resolve).
    // Resolve lazily on the first chorus so a track with no chorus never pays
    // for a separation it will not use.
    let lipSyncAudioResolved = false;
    let lipSyncAudioPath: string | null = null;
    const addLipSyncNote = (note: string) =>
      setLipSyncNotes((prev) => (prev.includes(note) ? prev : [...prev, note]));
    const resolveLipSyncAudio = async (): Promise<string | null> => {
      if (lipSyncAudioResolved) return lipSyncAudioPath;
      lipSyncAudioResolved = true;
      // relative_path is the AUDIO_DIR-relative name separate-file expects;
      // stored_path's basename is the fallback for older cached analyses.
      const libraryName =
        analysis?.relative_path ??
        (analysis?.stored_path ? analysis.stored_path.split(/[\\/]/).pop() : undefined);
      if (!libraryName) {
        addLipSyncNote("Lip-sync skipped: no stored audio file to derive a vocals stem from.");
        return null;
      }
      setLipSyncStatus("Separating vocals stem for lip-sync (one-time, can take minutes)…");
      try {
        const sep = await separateAudioFile(libraryName);
        // stems_paths carries absolute filesystem paths on both fresh runs and
        // cache hits; stems carries playback URLs which lipsync can't resolve.
        const vocals = sep.stems_paths?.vocals ?? sep.stems.vocals;
        if (sep.success && vocals && !vocals.startsWith("/") && !/^https?:/i.test(vocals)) {
          lipSyncAudioPath = vocals;
        } else {
          addLipSyncNote(
            "Lip-sync will use the full mix — an isolated vocals stem path was not available. Sync quality is reduced; re-run separation from the Visualizer if needed.",
          );
        }
      } catch (stemErr) {
        addLipSyncNote(
          `Lip-sync will use the full mix — vocals stem separation failed (${stemErr instanceof Error ? stemErr.message : "unknown error"}).`,
        );
      } finally {
        setLipSyncStatus(null);
      }
      return lipSyncAudioPath;
    };

    for (let i = 0; i < sections.length; i++) {
      const section = sections[i];
      const sectionPrompt =
        cfg.sectionOverrides[`${section.type}-${i}`] || cfg.prompt || composedPrompt;
      const duration = section.end - section.start || 10;
      try {
        const res = await fetch("/api/video/generate-section", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            prompt: sectionPrompt,
            negative_prompt: cfg.negativePrompt,
            steps: cfg.steps,
            cfg_scale: cfg.cfgScale,
            seed: cfg.seed === -1 ? Math.floor(Math.random() * 100000) : cfg.seed,
            section: section.type,
            duration,
            vertical_first: cfg.verticalFirst,
            audio_path: analysis?.stored_path ?? undefined,
            audio_filename: audioFile?.name,
          }),
        });
        if (!res.ok) {
          const detail = (await res.json().catch(() => ({ detail: res.statusText }))) as {
            detail?: string;
          };
          throw new Error(detail.detail ?? `Queue failed for ${section.type}`);
        }
        const data = (await res.json()) as { job_id?: string };
        const jobId: string | undefined = data.job_id;
        if (!jobId) throw new Error(`No job_id for ${section.type}`);
        const out = await pollJob(jobId, section.type);
        // Opt-in lip-sync pass on chorus sections (D42) — local MuseTalk only.
        // Best-effort: if it fails, the rendered section is kept as-is, but the
        // failure is surfaced to the user via lipSyncNotes (not just console).
        let finalOut = out;
        if (
          cfg.lipSyncChorus &&
          section.type.toLowerCase().includes("chorus") &&
          !out.startsWith("FAILED")
        ) {
          try {
            const vocalsPath = await resolveLipSyncAudio();
            const lsRes = await lipsyncClip({
              video_path: out,
              // Prefer the isolated vocals stem; fall back to the full mix.
              audio_path: vocalsPath ?? analysis?.stored_path ?? undefined,
              // audio_filename is only a fallback lookup under output/audio/ —
              // it must be the stored (hash-prefixed) library name, not the
              // original upload name, or the rglob misses.
              audio_filename:
                analysis?.stored_path?.split(/[\\/]/).pop() ?? audioFile?.name,
              section: section.type,
            });
            if (!lsRes.success || !lsRes.job_id) {
              throw new Error(lsRes.error ?? lsRes.message ?? "Lip-sync queue failed");
            }
            setLipSyncStatus(`Lip-syncing ${section.type} (MuseTalk)…`);
            // The backend caps MuseTalk at 600 s; poll a little past that so a
            // slow render is not reported as a client-side timeout.
            finalOut = await pollJob(lsRes.job_id, `${section.type}-lipsync`, {
              maxWaitSeconds: 660,
              onProgress: (frac, message) =>
                setLipSyncStatus(
                  `Lip-syncing ${section.type}: ${Math.round(frac * 100)}%${message ? ` — ${message}` : ""}`,
                ),
            });
          } catch (lsErr) {
            const msg = lsErr instanceof Error ? lsErr.message : String(lsErr);
            console.warn("Lip-sync pass failed, keeping original section:", lsErr);
            addLipSyncNote(`Lip-sync failed for ${section.type} — kept the original render. ${msg}`);
          } finally {
            setLipSyncStatus(null);
          }
        }
        results.push(finalOut);
        // Auto-log the successful generation — versioned per track+section
        void savePromptVersion({
          track_filename: audioFile?.name ?? undefined,
          section: section.type,
          section_index: i,
          prompt: sectionPrompt,
          negative_prompt: cfg.negativePrompt,
          action: "create",
          generation_params: { steps: cfg.steps, cfg_scale: cfg.cfgScale, seed: cfg.seed },
          outcome: "generated",
        }).catch(() => {
          void 0;
        });
      } catch (e) {
        const msg = e instanceof Error ? e.message : String(e);
        setError(`Section ${section.type}: ${msg}`);
        results.push(`FAILED:${section.type}`);
        // Log the failed attempt as a repair entry (repair log)
        void savePromptVersion({
          track_filename: audioFile?.name ?? undefined,
          section: section.type,
          section_index: i,
          prompt: sectionPrompt,
          negative_prompt: cfg.negativePrompt,
          action: "repair",
          repair_reason: "generation failed",
          failure_notes: msg,
          generation_params: { steps: cfg.steps, cfg_scale: cfg.cfgScale, seed: cfg.seed },
          outcome: "failed",
        }).catch(() => {
          void 0;
        });
      }
      setGenerationProgress(((i + 1) / sections.length) * 100);
    }
    setGeneratedSections(results.filter((r) => !r.startsWith("FAILED:")));
    if (results.some((r) => r.startsWith("FAILED:")))
      setError((prev) => (prev ? `${prev} — some sections failed` : null));
    setGenerating(false);
    clearWizardDraft();
    setCurrentStep("review");
  }, [config, analysis, composedPrompt, audioFile]);

  const addPromptSuggestion = (word: string) => {
    if (!config.prompt.toLowerCase().includes(word.toLowerCase()))
      setConfig((prev) => ({ ...prev, prompt: prev.prompt ? `${prev.prompt}, ${word}` : word }));
  };

  const renderStep = () => {
    switch (currentStep) {
      case "upload":
        return (
          <UploadStep
            audioFile={audioFile}
            audioUrl={audioUrl}
            onDrop={handleDrop}
            onFileSelect={handleFileUpload}
            onNext={() => void analyzeAudio()}
            analyzing={analyzing}
          />
        );
      case "analyze":
        if (error && !analysis) {
          return (
            <div className="viz-glass-accent-2 border border-[color-mix(in_oklch,var(--color-danger)_30%_transparent)] rounded-xl p-6 text-center">
              <AlertCircle size={32} className="text-[var(--color-danger)] mx-auto mb-3" />
              <h3 className="text-lg font-bold text-[var(--color-danger)] mb-1">Analysis failed</h3>
              <p className="text-sm text-[color-mix(in_oklch,var(--color-danger)_70%_transparent)] mb-4">{error}</p>
              <button
                onClick={() => {
                  setError(null);
                  void analyzeAudio();
                }}
                className="viz-interactive viz-glass-accent px-4 py-2 rounded-lg text-xs font-medium"
              >
                Try Again
              </button>
            </div>
          );
        }
        return analysis ? (
          <AnalyzeStep
            analysis={analysis}
            audioUrl={audioUrl}
            onNext={() => setCurrentStep("configure")}
          />
        ) : null;
      case "configure":
        return (
          <ConfigureStep
            config={config}
            composedPrompt={composedPrompt}
            onConfigChange={setConfig}
            onSuggestionClick={addPromptSuggestion}
            onNext={() => setCurrentStep("generate")}
            onGenerateMusicPrompt={() => setShowMusicPrompt(true)}
            lipSyncNote={lipSyncNote}
          />
        );
      case "generate":
        return (
          <GenerateStep
            generating={generating}
            progress={generationProgress}
            analysis={analysis}
            config={config}
            onStart={(disableLipSync) => void generateVideo(disableLipSync)}
            onConfigChange={setConfig}
            statusNote={lipSyncStatus}
          />
        );
      case "review":
        return (
          <>
            <ReviewStep
              generatedSections={generatedSections}
              audioUrl={audioUrl}
              analysis={analysis}
              notes={lipSyncNotes}
            />
            {audioFile?.name && (
              <PromptHistoryPanel
                trackFilename={audioFile.name}
                onApplyPrompt={(prompt, negative) => {
                  setConfig((prev) => ({
                    ...prev,
                    prompt,
                    negativePrompt: negative,
                  }));
                }}
              />
            )}
          </>
        );
      default:
        return null;
    }
  };

  return (
    <div className="max-w-5xl mx-auto p-6">
      <div className="mb-6">
        <div className="flex items-center gap-1 md:gap-0 justify-between bg-gray-800/70 border border-gray-700 rounded-xl p-3">
          {STEPS.map((step, index) => {
            const Icon = step.icon;
            const isActive = index === currentStepIndex;
            const isComplete = index < currentStepIndex;
            return (
              <div key={step.id} className="flex items-center flex-1 min-w-0">
                <div className="flex flex-col items-center flex-1 min-w-0 px-1">
                  <div
                    className={`w-9 h-9 rounded-full flex items-center justify-center text-sm font-bold transition-all shrink-0 ${isComplete ? "bg-[var(--color-success)] text-[var(--color-text-inverse)] shadow-lg shadow-[color-mix(in_oklch,var(--color-success)_30%_transparent)]" : isActive ? "bg-[var(--color-primary)] text-[var(--color-text-inverse)] ring-2 ring-[color-mix(in_oklch,var(--color-primary)_30%_transparent)] shadow-lg shadow-[color-mix(in_oklch,var(--color-primary)_30%_transparent)]" : "bg-[color-mix(in_oklch,var(--color-foreground)_10%_transparent)] text-[var(--color-muted)]"}`}
                  >
                    {isComplete ? <Check size={16} strokeWidth={3} /> : <Icon size={16} />}
                  </div>
                  <span
                    className={`text-[11px] md:text-xs mt-1.5 font-semibold truncate ${isActive ? "text-[color-mix(in_oklch,var(--color-primary)_70%_transparent)]" : isComplete ? "text-[color-mix(in_oklch,var(--color-success)_70%_transparent)]" : "text-[var(--color-muted)]"}`}
                  >
                    {step.label}
                  </span>
                  <span className="text-[10px] text-gray-500 hidden md:block truncate">
                    {step.desc}
                  </span>
                </div>
                {index < STEPS.length - 1 && (
                  <div
                    className={`hidden md:block flex-1 h-0.5 mx-1 rounded ${index < currentStepIndex ? "bg-emerald-600" : "bg-gray-700"}`}
                  />
                )}
              </div>
            );
          })}
        </div>
      </div>

      {error && (
        <div className="mb-4 p-3 bg-amber-900/20 border border-amber-700/50 rounded-lg flex items-start gap-2 text-amber-200 text-sm">
          <AlertCircle size={16} className="mt-0.5 shrink-0" />
          <span>{error}</span>
          <button
            onClick={() => setError(null)}
            className="ml-auto text-amber-300 hover:text-white text-xs"
          >
            Dismiss
          </button>
        </div>
      )}
      {stalledJob && (
        <div className="mb-4 p-3 bg-amber-900/20 border border-amber-700/50 rounded-lg flex items-center gap-2 text-amber-200 text-sm">
          <AlertCircle size={16} className="shrink-0" />
          <span className="flex-1">
            Still waiting on {stalledJob.sectionLabel} (job {stalledJob.jobId.slice(0, 8)}) - it may
            still be running on the backend.
          </span>
          <button
            onClick={() => resumePollRef.current?.()}
            className="px-3 py-1 bg-amber-600 hover:bg-amber-500 text-white rounded text-xs font-medium shrink-0"
          >
            Keep waiting
          </button>
          <Link
            to="/system/queue"
            className="px-3 py-1 border border-amber-500/50 text-amber-200 hover:text-white rounded text-xs shrink-0"
          >
            Check Queue
          </Link>
        </div>
      )}
      {showMusicPrompt && (
        <div className="fixed inset-0 z-50 bg-[color-mix(in_oklch,var(--color-foreground)_80%_transparent)] backdrop-blur-sm flex items-start justify-center p-4 overflow-auto">
          <div className="bg-gray-900 border border-gray-700 rounded-2xl max-w-5xl w-full my-8 shadow-2xl">
            <div className="flex items-center justify-between p-4 border-b border-gray-700">
              <h3 className="text-sm font-semibold text-white">Music Prompt Generator</h3>
              <button
                onClick={() => setShowMusicPrompt(false)}
                className="text-xs text-white/60 hover:text-white border border-white/10 rounded-lg px-3 py-1.5"
              >
                Back to Wizard
              </button>
            </div>
            <div className="max-h-[75vh] overflow-auto">
              <MusicPromptGenerator
                onClose={() => setShowMusicPrompt(false)}
                initialTheme={audioFile ? `Music for ${audioFile.name}` : undefined}
                initialTempo={analysis ? `${analysis.tempo_bpm} BPM` : undefined}
              />
            </div>
          </div>
        </div>
      )}
      {resumeDraft ? (
        <div className="mb-4 p-3 viz-glass-accent border border-[color-mix(in_oklch,var(--color-primary)_45%_transparent)] rounded-lg text-[var(--color-text-inverse)] text-sm">
          <p className="font-semibold text-[var(--color-text-inverse)] mb-1">
            Resume your music video "{resumeDraft.audioName ?? "untitled"}"?
          </p>
          <p className="text-xs text-[color-mix(in_oklch,var(--color-text-inverse)_80%_transparent)] mb-3">
            Step {STEPS.find((s) => s.id === resumeDraft.step)?.label ?? resumeDraft.step} is saved —
            pick the track again and we'll restore your style choices.
          </p>
          <button
            onClick={applyResumeDraft}
            className="viz-interactive viz-glass-accent px-3 py-1.5 text-xs rounded font-medium"
          >
            Resume
          </button>
          <button
            onClick={() => { setResumeDraft(null); clearWizardDraft(); }}
            className="viz-interactive viz-glass ml-2 px-3 py-1.5 text-xs text-[var(--color-muted)] hover:text-[var(--color-foreground)] rounded border border-[color-mix(in_oklch,var(--color-foreground)_20%_transparent)]"
          >
            Start over
          </button>
        </div>
      ) : pendingHint && !audioFile && (
        <div className="mb-4 p-3 viz-glass-accent border border-[color-mix(in_oklch,var(--color-warning)_45%_transparent)] rounded-lg text-[var(--color-warning)] text-sm">
          Last drop ("{pendingHint}") didn't survive a reload — drop the file again to continue.
        </div>
      )}

      <div className="viz-glass-raised rounded-xl border border-[color-mix(in_oklch,var(--color-foreground)_20%_transparent)] shadow-xl overflow-hidden">
        {renderStep()}
      </div>

      <div className="flex justify-between mt-4">
        <button
          onClick={() => {
            const prev = STEPS.at(currentStepIndex - 1);
            if (prev) setCurrentStep(prev.id);
          }}
          disabled={currentStepIndex === 0}
          className="px-4 py-2 bg-gray-700 hover:bg-gray-600 disabled:opacity-40 disabled:cursor-not-allowed text-white rounded-lg flex items-center gap-2 text-sm font-medium"
        >
          <ChevronLeft size={16} /> Back
        </button>
        <button
          onClick={() => {
            const next = STEPS.at(currentStepIndex + 1);
            if (next) setCurrentStep(next.id);
          }}
          disabled={currentStepIndex === STEPS.length - 1 || !audioFile}
          className="px-4 py-2 bg-violet-600 hover:bg-violet-500 disabled:opacity-40 disabled:cursor-not-allowed text-white rounded-lg flex items-center gap-2 text-sm font-medium"
        >
          Next <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}
