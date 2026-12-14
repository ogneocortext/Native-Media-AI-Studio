/**
 * AnimationStudio — animation timeline and playback control.
 *
 * Purpose: build, preview, and export keyframe animations over five
 * tracks (position X/Y, scale, rotation, opacity) on a fixed 4-second
 * timeline. The tracks animate one subject (the built-in tile, an
 * uploaded image, or a text layer) over a studio, image, or
 * transparent background; the timeline is the source of truth for
 * keyframe timing. A transparent background is the title-card case:
 * exports keep their alpha for compositing over footage downstream.
 * An optional soundtrack plays a chosen 4-second slice of a track
 * under the scene, with a BPM beat grid on the timeline that seeks
 * and new keyframes can snap to.
 *
 * Theatre.js is the value bus, not the timing source: core 0.7.2 has no
 * public keyframe-write API, so keyframes live in React state, are
 * interpolated locally, and each frame is mirrored into the Theatre
 * sequence position. The pure pieces (tracks, presets, interpolation,
 * frame drawing, project IO, persistence) live in animationCore.ts.
 *
 * Export path: project JSON (re-importable from the same card; the
 * file describes the scene and never embeds image pixels), a
 * single-frame PNG, or a WebM video rendered frame-by-frame from the
 * same interpolation the preview uses.
 */
import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import {
  Play,
  Pause,
  RotateCcw,
  Film,
  Sparkles,
  Plus,
  Trash2,
  Download,
  Upload,
  Clapperboard,
  SkipBack,
  SkipForward,
  Music,
} from "lucide-react";
import { getProject, type ISheet } from "@theatre/core";
import { Card } from "../../components/common";
import { showToast } from "../../utils/toast";
import {
  TRACKS,
  PRESETS,
  DURATION,
  FPS,
  drawFrame,
  frameValuesAt,
  serializeProject,
  parseProject,
  storeScene,
  loadScene,
  DEFAULT_SUBJECT,
  DEFAULT_BACKGROUND,
  DEFAULT_BPM,
  DEFAULT_BEAT_SHIFT,
  beatTimes,
  nearestBeat,
  computePeaks,
  type Keyframe,
  type Preset,
  type SubjectConfig,
  type BackgroundKind,
} from "./animationCore";

export function AnimationStudio() {
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [keyframes, setKeyframes] = useState<Keyframe[]>([]);
  const [selectedTrack, setSelectedTrack] = useState<string | null>(null);
  const [theatreReady, setTheatreReady] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [exportProgress, setExportProgress] = useState<{ done: number; total: number } | null>(null);
  const exportCancelRef = useRef<{ cancelled: boolean }>({ cancelled: false });
  const fileInputRef = useRef<HTMLInputElement>(null);
  const hydratedRef = useRef(false);
  const [subject, setSubject] = useState<SubjectConfig>({ ...DEFAULT_SUBJECT });
  const [background, setBackground] = useState<BackgroundKind>(DEFAULT_BACKGROUND);
  const [subjectImageUrl, setSubjectImageUrl] = useState<string | null>(null);
  const [backgroundImageUrl, setBackgroundImageUrl] = useState<string | null>(null);
  const subjectImageRef = useRef<HTMLImageElement | null>(null);
  const backgroundImageRef = useRef<HTMLImageElement | null>(null);
  const [sceneVersion, setSceneVersion] = useState(0);
  const subjectFileRef = useRef<HTMLInputElement>(null);
  const backgroundFileRef = useRef<HTMLInputElement>(null);
  const [bpm, setBpm] = useState(DEFAULT_BPM);
  const [beatShift, setBeatShift] = useState(DEFAULT_BEAT_SHIFT);
  const [audioOffset, setAudioOffset] = useState(0);
  const [snapEnabled, setSnapEnabled] = useState(false);
  const [audioName, setAudioName] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioDuration, setAudioDuration] = useState(0);
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const decodeTokenRef = useRef(0);
  const audioOffsetRef = useRef(0);
  const audioFileRef = useRef<HTMLInputElement>(null);
  const waveCanvasRef = useRef<HTMLCanvasElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const keyframeIdRef = useRef(0);
  const sheetRef = useRef<ISheet | null>(null);
  const theatreObjRef = useRef<{ value: Record<string, number> } | null>(null);
  // Latest keyframes without re-subscribing the values listener.
  const keyframesRef = useRef<Keyframe[]>([]);
  keyframesRef.current = keyframes;
  // Mirror of currentTime for the rAF clock (avoids stale closures).
  const timeRef = useRef(0);

  const [values, setValues] = useState<Record<string, number>>(() => {
    const v: Record<string, number> = {};
    for (const track of TRACKS) {
      v[track.id] = track.default;
    }
    return v;
  });

  // Load picked images into element refs for the canvas; bump
  // sceneVersion so the preview redraws when an image arrives.
  useEffect(() => {
    let cancelled = false;
    if (!subjectImageUrl) {
      subjectImageRef.current = null;
      return;
    }
    const img = new Image();
    img.onload = () => {
      if (!cancelled) {
        subjectImageRef.current = img;
        setSceneVersion((v) => v + 1);
      }
    };
    img.src = subjectImageUrl;
    return () => {
      cancelled = true;
    };
  }, [subjectImageUrl]);

  useEffect(() => {
    let cancelled = false;
    if (!backgroundImageUrl) {
      backgroundImageRef.current = null;
      return;
    }
    const img = new Image();
    img.onload = () => {
      if (!cancelled) {
        backgroundImageRef.current = img;
        setSceneVersion((v) => v + 1);
      }
    };
    img.src = backgroundImageUrl;
    return () => {
      cancelled = true;
    };
  }, [backgroundImageUrl]);

  // Soundtrack: one audio element for the picked track. When the
  // track changes, load it, learn its duration, and decode its peaks
  // for the waveform strip.
  useEffect(() => {
    audioRef.current ??= new Audio();
    const audio = audioRef.current;
    if (!audioUrl) {
      audio.removeAttribute("src");
      setAudioDuration(0);
      setPeaks(null);
      return;
    }
    audio.src = audioUrl;
    const onMeta = () => setAudioDuration(audio.duration || 0);
    audio.addEventListener("loadedmetadata", onMeta);
    // A token identifies this decode run; if the track changes
    // mid-decode, the stale run sees a newer token and drops its
    // result instead of overwriting the new track's waveform.
    const token = ++decodeTokenRef.current;
    void (async () => {
      try {
        const buf = await (await fetch(audioUrl)).arrayBuffer();
        const win = window as unknown as {
          AudioContext?: typeof AudioContext;
          webkitAudioContext?: typeof AudioContext;
        };
        const Ctor = win.AudioContext ?? win.webkitAudioContext;
        if (!Ctor) {
          if (decodeTokenRef.current === token) setPeaks(null);
          return;
        }
        const ctx = new Ctor();
        const decoded = await ctx.decodeAudioData(buf);
        const channels: Float32Array[] = [];
        for (let i = 0; i < decoded.numberOfChannels; i++) {
          channels.push(decoded.getChannelData(i));
        }
        if (decodeTokenRef.current === token) setPeaks(computePeaks(channels, 1200));
        void ctx.close();
      } catch {
        if (decodeTokenRef.current === token) setPeaks(null);
      }
    })();
    return () => {
      decodeTokenRef.current++;
      audio.removeEventListener("loadedmetadata", onMeta);
    };
  }, [audioUrl]);

  useEffect(() => {
    audioOffsetRef.current = audioOffset;
  }, [audioOffset]);

  // Persistence: restore the working keyframes once on mount, then
  // save on every change. The hydration flag keeps the save effect
  // from overwriting storage with the initial empty state before the
  // load effect has run.
  useEffect(() => {
    const loaded = loadScene(() => `kf-${keyframeIdRef.current++}`);
    if (loaded) {
      keyframesRef.current = loaded.keyframes;
      setKeyframes(loaded.keyframes);
      setSubject(loaded.subject);
      setBackground(loaded.background);
      if (loaded.subjectImageDataUrl) setSubjectImageUrl(loaded.subjectImageDataUrl);
      if (loaded.backgroundImageDataUrl) setBackgroundImageUrl(loaded.backgroundImageDataUrl);
      setBpm(loaded.bpm);
      setBeatShift(loaded.beatShift);
      setAudioOffset(loaded.audioOffset);
      setSnapEnabled(loaded.snapToBeat);
      if (loaded.audioDataUrl) {
        setAudioUrl(loaded.audioDataUrl);
        if (loaded.audioName) setAudioName(loaded.audioName);
      }
      setValues(frameValuesAt(loaded.keyframes, 0));
    }
    hydratedRef.current = true;
  }, []);

  useEffect(() => {
    if (!hydratedRef.current) return;
    storeScene({
      keyframes,
      subject,
      background,
      subjectImageDataUrl: subjectImageUrl ?? undefined,
      backgroundImageDataUrl: backgroundImageUrl ?? undefined,
      bpm,
      beatShift,
      audioOffset,
      snapToBeat: snapEnabled,
      audioName: audioName ?? undefined,
      audioDataUrl: audioUrl ?? undefined,
    });
  }, [
    keyframes,
    subject,
    background,
    subjectImageUrl,
    backgroundImageUrl,
    bpm,
    beatShift,
    audioOffset,
    snapEnabled,
    audioName,
    audioUrl,
  ]);

  // Create the Theatre project/sheet/object. core 0.7.2 sheet objects
  // are NOT app-writable (measured: `value` is getter-only, no setter
  // even with studio loaded), so this object is the read side: Studio
  // edits flow in via onValuesChange, and our clock mirrors its
  // sequence position. Studio is initialized first because getProject
  // logs a console error when project state is empty.
  const initSheet = useCallback(() => {
    const project = getProject("Animation Studio");
    const sheet = project.sheet("Scene");
    sheetRef.current = sheet;
    const obj = sheet.object("Transform", {
      posX: 0,
      posY: 0.5,
      scale: 1,
      rotation: 0,
      opacity: 1,
    });
    theatreObjRef.current = obj;
    const unsubscribe = obj.onValuesChange((vals) => {
      const v = vals as Record<string, number>;
      setValues((prev) => {
        if (
          prev.posX === v.posX &&
          prev.posY === v.posY &&
          prev.scale === v.scale &&
          prev.rotation === v.rotation &&
          prev.opacity === v.opacity
        ) {
          return prev;
        }
        return { ...prev, ...v };
      });
    });
    setTheatreReady(true);
    return unsubscribe;
  }, []);

  useEffect(() => {
    let cancelled = false;
    const isCancelled = () => cancelled;
    let unsubscribe: (() => void) | undefined;
    void (async () => {
      const studioMod = await import("@theatre/studio");
      try {
        studioMod.default.initialize();
      } catch {
        // Already initialized - safe to ignore.
      }
      try {
        studioMod.default.ui.hide();
      } catch {
        // UI hide not available (repo convention: own controls only).
      }
      if (isCancelled()) return;
      unsubscribe = initSheet();
    })();
    return () => {
      cancelled = true;
      unsubscribe?.();
      sheetRef.current = null;
      theatreObjRef.current = null;
    };
  }, [initSheet]);

  const drawPreview = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    drawFrame(ctx, canvas.width, canvas.height, values, {
      subject,
      background,
      subjectImage: subjectImageRef.current,
      backgroundImage: backgroundImageRef.current,
      chrome: true,
    });
  }, [values, subject, background, sceneVersion]);

  useEffect(() => {
    drawPreview();
  }, [drawPreview]);

  // Waveform strip: the current window's peaks with the beat grid
  // over them. The playhead is a separate overlay div, so this only
  // redraws when the track, the window, or the grid changes.
  useEffect(() => {
    const canvas = waveCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    if (peaks && peaks.length > 0) {
      const total = audioDuration > 0 ? audioDuration : DURATION;
      const startBucket = Math.floor((audioOffset / total) * peaks.length);
      const windowBuckets = Math.max(1, Math.ceil((DURATION / total) * peaks.length));
      ctx.fillStyle = "rgba(167, 139, 250, 0.55)";
      for (let x = 0; x < w; x++) {
        const idx = Math.min(
          peaks.length - 1,
          startBucket + Math.floor((x / w) * windowBuckets),
        );
        const amp = peaks[idx] ?? 0;
        const barH = Math.max(1, amp * h);
        ctx.fillRect(x, (h - barH) / 2, 1, barH);
      }
    }
    beatTimes(bpm, beatShift, DURATION).forEach((bt, i) => {
      ctx.fillStyle = i % 4 === 0 ? "rgba(255,255,255,0.35)" : "rgba(255,255,255,0.14)";
      ctx.fillRect(Math.round((bt / DURATION) * w), 0, 1, h);
    });
  }, [peaks, audioOffset, audioDuration, bpm, beatShift]);

  /**
   * Interpolate every track at `time` from the React keyframes.
   * core 0.7.2 exposes no public keyframe-write API (only the
   * read-only `sequence.__experimental_getKeyframes`), so keyframes
   * stay in React state and animationCore's resolver does the math.
   */
  const frameAt = useCallback((time: number): Record<string, number> => {
    return frameValuesAt(keyframesRef.current, time);
  }, []);

  /**
   * Push one frame at `time`: mirror the playhead into Theatre's
   * sequence (measured writable in 0.7.2; the object's `value` is
   * getter-only so React state is the write side) and update the
   * canvas + readouts on this tick.
   */
  const applyFrame = useCallback(
    (time: number) => {
      const t = Math.max(0, Math.min(DURATION, time));
      timeRef.current = t;
      const frame = frameAt(t);
      const sheet = sheetRef.current;
      if (sheet) sheet.sequence.position = t;
      setValues((prev) => {
        for (const track of TRACKS) {
          if (prev[track.id] !== frame[track.id]) return { ...prev, ...frame };
        }
        return prev;
      });
      setCurrentTime(t);
    },
    [frameAt],
  );

  // Discrete seeks also move the soundtrack, so what you hear always
  // matches the frame you are looking at.
  const seekAndSync = useCallback(
    (t: number) => {
      applyFrame(t);
      const audio = audioRef.current;
      if (audio && audioUrl) {
        try {
          audio.currentTime = audioOffsetRef.current + t;
        } catch {
          // Metadata not loaded yet; the play effect sets the position.
        }
      }
    },
    [applyFrame, audioUrl],
  );

  // The clock: our own rAF interpolates keyframes each tick (Theatre's
  // sequence cannot play keyframes it has no write API for), pushing
  // every frame through Theatre so the engine stays the value bus.
  // The soundtrack free-runs alongside it, re-synced when it drifts.
  useEffect(() => {
    const audio = audioRef.current;
    if (!isPlaying) {
      audio?.pause();
      return;
    }
    if (audio && audioUrl) {
      try {
        audio.currentTime = audioOffsetRef.current + timeRef.current;
      } catch {
        // Metadata not loaded yet; drift correction settles it below.
      }
      void audio.play().catch(() => {
        // A refused or broken source never stops the animation itself.
      });
    }
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      const next = timeRef.current + dt;
      if (next >= DURATION) {
        applyFrame(DURATION);
        audio?.pause();
        setIsPlaying(false);
        return;
      }
      applyFrame(next);
      if (audio && audioUrl && !audio.paused) {
        const expected = audioOffsetRef.current + next;
        if (Math.abs(audio.currentTime - expected) > 0.25) {
          audio.currentTime = expected;
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      audio?.pause();
    };
  }, [isPlaying, applyFrame, audioUrl]);

  const handleReset = () => {
    setIsPlaying(false);
    seekAndSync(0);
    showToast("Playback reset", "info");
  };

  const handleApplyPreset = (preset: Preset) => {
    const newKeyframes: Keyframe[] = preset.keyframes.map((kf) => ({
      id: `kf-${keyframeIdRef.current++}`,
      trackId: kf.trackId,
      time: kf.time,
      value: kf.value,
    }));
    keyframesRef.current = newKeyframes;
    setKeyframes(newKeyframes);
    // Jump to t=0 of the new preset so the preview shows its start
    // frame immediately (frameAt reads the ref updated synchronously).
    seekAndSync(0);
    showToast(`Applied "${preset.name}" preset`, "success");
  };

  const handleAddKeyframe = () => {
    if (!selectedTrack) {
      showToast("Select a track first, then click + to add a keyframe", "warning");
      return;
    }
    const track = TRACKS.find((t) => t.id === selectedTrack);
    if (!track) return;
    const newKf: Keyframe = {
      id: `kf-${keyframeIdRef.current++}`,
      trackId: selectedTrack,
      time: snapEnabled
        ? nearestBeat(currentTime, bpm, beatShift, DURATION)
        : Math.round(currentTime * FPS) / FPS,
      value: values[selectedTrack],
    };
    setKeyframes((prev) => [...prev, newKf]);
    showToast(`Keyframe added at ${newKf.time.toFixed(2)}s`, "success");
  };

  const handleDeleteKeyframe = (id: string) => {
    setKeyframes((prev) => prev.filter((k) => k.id !== id));
  };

  const handleClearKeyframes = () => {
    setKeyframes([]);
    showToast("All keyframes cleared", "info");
  };

  const handleExportJSON = () => {
    const data = serializeProject(keyframes, subject, background, { bpm, beatShift });
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "animation-project.json";
    a.click();
    URL.revokeObjectURL(url);
    showToast("Animation project exported", "success");
  };

  const handleExportFrame = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `frame-${currentTime.toFixed(2)}s.png`;
      a.click();
      URL.revokeObjectURL(url);
      showToast("Frame exported as PNG", "success");
    });
  };

  const readFileAsDataUrl = (file: File, apply: (url: string) => void) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") apply(reader.result);
    };
    reader.readAsDataURL(file);
  };

  const handleImportFile = async (file: File) => {
    try {
      const parsed: unknown = JSON.parse(await file.text());
      const imported = parseProject(parsed, () => `kf-${keyframeIdRef.current++}`);
      if (!imported) {
        showToast("That file is not an Animation Studio project", "warning");
        return;
      }
      keyframesRef.current = imported.keyframes;
      setKeyframes(imported.keyframes);
      setSubject(imported.subject);
      setBackground(imported.background);
      setBpm(imported.bpm);
      setBeatShift(imported.beatShift);
      setIsPlaying(false);
      // Jump to t=0 of the imported project so the preview shows its
      // start frame immediately (frameAt reads the ref updated above).
      seekAndSync(0);
      showToast(`Project imported (${imported.keyframes.length} keyframes)`, "success");
    } catch {
      showToast("Could not read that project file", "error");
    }
  };

  /**
   * Render the timeline to a WebM: step an offscreen canvas through
   * every frame of the same interpolation the preview uses and let a
   * MediaRecorder capture the stream. Deterministic (no realtime
   * playback pass), at the cost of about one real second per second
   * of timeline while the stepped frames pace themselves to FPS.
   */
  const handleExportVideo = async () => {
    if (isExporting) return;
    if (typeof MediaRecorder === "undefined") {
      showToast("Video export is not supported in this browser", "warning");
      return;
    }
    setIsPlaying(false);
    setIsExporting(true);
    exportCancelRef.current.cancelled = false;
    try {
      const width = 640;
      const height = 360;
      const offscreen = document.createElement("canvas");
      offscreen.width = width;
      offscreen.height = height;
      const ctx = offscreen.getContext("2d");
      if (!ctx) throw new Error("no 2d context");
      const stream = offscreen.captureStream(FPS);
      const mimeType = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"].find(
        (m) => MediaRecorder.isTypeSupported(m),
      );
      const recorder = new MediaRecorder(
        stream,
        mimeType ? { mimeType, videoBitsPerSecond: 5_000_000 } : undefined,
      );
      const chunks: Blob[] = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };
      const stopped = new Promise<void>((resolve) => {
        recorder.onstop = () => resolve();
      });
      recorder.start();
      const track = stream.getVideoTracks()[0] as unknown as {
        requestFrame?: () => void;
      };
      const totalFrames = Math.round(DURATION * FPS);
      setExportProgress({ done: 0, total: totalFrames });
      // Read through a call so control-flow narrowing can't prove the
      // flag stays false — the Cancel button flips it mid-loop.
      const exportCancelled = () => exportCancelRef.current.cancelled;
      let cancelled = false;
      for (let i = 0; i <= totalFrames; i++) {
        if (exportCancelled()) {
          cancelled = true;
          break;
        }
        const time = Math.min(DURATION, i / FPS);
        drawFrame(ctx, width, height, frameValuesAt(keyframesRef.current, time), {
          subject,
          background,
          subjectImage: subjectImageRef.current,
          backgroundImage: backgroundImageRef.current,
          chrome: false,
        });
        track.requestFrame?.();
        setExportProgress({ done: i + 1, total: totalFrames });
        // Yield to the UI between frames; MediaRecorder still needs the
        // paced timing to capture realtime.
        await new Promise((r) => setTimeout(r, 1000 / FPS));
      }
      recorder.stop();
      await stopped;
      if (cancelled) {
        showToast("Video export cancelled", "info");
        return;
      }
      const blob = new Blob(chunks, { type: "video/webm" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "animation.webm";
      a.click();
      URL.revokeObjectURL(url);
      showToast("Video exported (WebM)", "success");
    } catch {
      showToast("Video export failed in this browser", "error");
    } finally {
      setIsExporting(false);
      setExportProgress(null);
    }
  };

  const handleTimelineClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    let time = (x / rect.width) * DURATION;
    if (snapEnabled) time = nearestBeat(time, bpm, beatShift, DURATION);
    seekAndSync(time);
  };

  const sortedKeyframes = useMemo(
    () => [...keyframes].sort((a, b) => a.time - b.time),
    [keyframes],
  );

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-foreground">Animation Studio</h1>
        <p className="text-muted mt-1">
          Animate an image or a text layer over a still or transparency, timed against a
          soundtrack slice and its beat grid. Export JSON, a frame, or a WebM video.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <Card title="Preview">
            <div
              className={`relative rounded-xl overflow-hidden aspect-video flex items-center justify-center ${
                background === "transparent" ? "" : "bg-black/40"
              }`}
              style={
                background === "transparent"
                  ? {
                      backgroundImage:
                        "conic-gradient(#2b2b36 0 25%, #1d1d26 0 50%, #2b2b36 0 75%, #1d1d26 0)",
                      backgroundSize: "24px 24px",
                    }
                  : undefined
              }
            >
              <canvas ref={canvasRef} width={640} height={360} className="max-w-full max-h-full" />
              {!theatreReady && (
                <div className="absolute inset-0 flex items-center justify-center bg-[color-mix(in_oklch,var(--color-foreground)_60%,_transparent)]">
                  <p className="text-[var(--color-muted)] flex items-center gap-2">
                    <Sparkles size={16} className="animate-pulse" /> Loading Theatre.js...
                  </p>
                </div>
              )}
            </div>

            <div className="mt-4 space-y-3">
              <div className="flex items-center gap-2">
                <button
                  onClick={() => applyFrame(0)}
                  className="viz-interactive viz-glass p-2 rounded-lg"
                  title="Skip to start"
                >
                  <SkipBack size={14} />
                </button>
                <button
                  onClick={() => {
                    if (!isPlaying && timeRef.current >= DURATION) applyFrame(0);
                    setIsPlaying(!isPlaying);
                  }}
                  className="viz-interactive viz-glass-accent"
                >
                  {isPlaying ? <Pause size={16} /> : <Play size={16} />}
                  {isPlaying ? "Pause" : "Play"}
                </button>
                <button
                  onClick={() => applyFrame(DURATION)}
                  className="viz-interactive viz-glass p-2 rounded-lg"
                  title="Skip to end"
                >
                  <SkipForward size={14} />
                </button>
                <button onClick={handleReset} className="btn btn-secondary">
                  <RotateCcw size={16} /> Reset
                </button>
                <span className="text-sm text-[var(--color-muted)] font-mono ml-auto">
                  {currentTime.toFixed(2)}s / {DURATION}s
                </span>
              </div>

              <div
                className="relative h-12 bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] rounded-lg cursor-pointer overflow-hidden border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)]"
                onClick={handleTimelineClick}
              >
                <div className="absolute inset-0 flex items-end">
                  {TRACKS.map((track, i) => (
                    <div
                      key={track.id}
                      className="flex-1 border-r border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)]"
                      style={{ height: `${(i + 1) * 20}%` }}
                    />
                  ))}
                </div>
                {beatTimes(bpm, beatShift, DURATION).map((bt, i) => (
                  <div
                    key={`beat-${i}`}
                    className={`absolute top-0 bottom-0 pointer-events-none ${
                      i % 4 === 0 ? "w-px bg-white/25" : "w-px bg-white/10"
                    }`}
                    style={{ left: `${(bt / DURATION) * 100}%` }}
                  />
                ))}
                {sortedKeyframes.map((kf) => {
                  const track = TRACKS.find((t) => t.id === kf.trackId);
                  return (
                    <div
                      key={kf.id}
                      className="absolute w-2.5 h-2.5 rounded-full border-2 border-white shadow-md transform -translate-x-1/2 -translate-y-1/2 cursor-pointer hover:scale-125 transition-transform"
                      style={{
                        left: `${(kf.time / DURATION) * 100}%`,
                        top: `${TRACKS.findIndex((t) => t.id === kf.trackId) * 20 + 10}%`,
                        backgroundColor: track?.color ?? "#fff",
                      }}
                      title={`${track?.label}: ${kf.value.toFixed(2)} @ ${kf.time.toFixed(2)}s`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedTrack(kf.trackId);
                        seekAndSync(kf.time);
                      }}
                    />
                  );
                })}
                <div
                  className="absolute top-0 bottom-0 w-0.5 bg-white/80 pointer-events-none"
                  style={{ left: `${(currentTime / DURATION) * 100}%` }}
                />
              </div>

              <div
                className="relative h-10 bg-[color-mix(in_oklch,var(--color-foreground)_40%,_transparent)] rounded-lg cursor-pointer overflow-hidden mt-2"
                onClick={handleTimelineClick}
              >
                <canvas ref={waveCanvasRef} width={640} height={40} className="w-full h-full" />
                {!audioUrl && (
                  <div className="absolute inset-0 flex items-center justify-center text-[11px] text-muted pointer-events-none">
                    Add a soundtrack below and its waveform lands here
                  </div>
                )}
                <div
                  className="absolute top-0 bottom-0 w-0.5 bg-white/80 pointer-events-none"
                  style={{ left: `${(currentTime / DURATION) * 100}%` }}
                />
              </div>
            </div>
          </Card>

          <Card
            title="Keyframes"
            headerActions={
              <div className="flex items-center gap-2">
                <button
                  onClick={handleAddKeyframe}
                  className="btn btn-primary btn-sm"
                  disabled={!selectedTrack}
                >
                  <Plus size={14} /> Add Keyframe
                </button>
                <button
                  onClick={handleClearKeyframes}
                  className="btn btn-secondary btn-sm"
                  disabled={keyframes.length === 0}
                >
                  <Trash2 size={14} /> Clear All
                </button>
              </div>
            }
          >
            {sortedKeyframes.length === 0 ? (
              <p className="text-sm text-muted py-4 text-center">
                No keyframes yet. Select a track, adjust the slider, then click "Add Keyframe" — or
                apply a preset.
              </p>
            ) : (
              <div className="space-y-1 max-h-48 overflow-y-auto">
                <div className="grid grid-cols-12 gap-2 text-xs text-muted font-medium px-2 py-1 border-b border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)]">
                  <span className="col-span-1">#</span>
                  <span className="col-span-4">Track</span>
                  <span className="col-span-3">Time</span>
                  <span className="col-span-3">Value</span>
                  <span className="col-span-1"></span>
                </div>
                {sortedKeyframes.map((kf, i) => {
                  const track = TRACKS.find((t) => t.id === kf.trackId);
                  return (
                    <div
                      key={kf.id}
                      className="viz-interactive viz-glass grid grid-cols-12 gap-2 text-sm px-2 py-1.5 rounded hover:border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] items-center"
                    >
                      <span className="col-span-1 text-[var(--color-muted)]">{i + 1}</span>
                      <span className="col-span-4 flex items-center gap-2">
                        <span
                          className="w-2 h-2 rounded-full"
                          style={{ backgroundColor: track?.color }}
                        />
                        {track?.label}
                      </span>
                      <span className="col-span-3 font-mono text-[var(--color-muted)]">{kf.time.toFixed(2)}s</span>
                      <span className="col-span-3 font-mono">
                        {kf.value.toFixed(2)}
                        {track?.unit ?? ""}
                      </span>
                      <span className="col-span-1">
                        <button
                          onClick={() => handleDeleteKeyframe(kf.id)}
                          className="viz-interactive viz-glass p-1 rounded hover:border-[color-mix(in_oklch,var(--color-danger)_45%,_transparent)] text-[var(--color-muted)] hover:text-[var(--color-danger)] transition-colors"
                        >
                          <Trash2 size={12} />
                        </button>
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card title="Scene">
            <div className="space-y-4">
              <div>
                <p className="text-xs text-muted mb-2">Subject (what the tracks animate)</p>
                <div className="flex gap-2">
                  {(
                    [
                      ["tile", "Tile"],
                      ["image", "Image"],
                      ["text", "Text"],
                    ] as const
                  ).map(([kind, label]) => (
                    <button
                      key={kind}
                      onClick={() => setSubject((s) => ({ ...s, kind }))}
                      className={`btn btn-sm ${
                        subject.kind === kind ? "btn-primary" : "btn-secondary"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {subject.kind === "text" && (
                  <div className="mt-3 space-y-2">
                    <input
                      type="text"
                      value={subject.text}
                      onChange={(e) => setSubject((s) => ({ ...s, text: e.target.value }))}
                      placeholder="Title text"
                      className="w-full viz-glass rounded-lg px-3 py-2 text-sm text-[var(--color-foreground)]"
                    />
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-muted w-14">Size {subject.fontSize}px</span>
                      <input
                        type="range"
                        min={24}
                        max={96}
                        step={2}
                        value={subject.fontSize}
                        onChange={(e) =>
                          setSubject((s) => ({ ...s, fontSize: parseInt(e.target.value, 10) }))
                        }
                        className="flex-1"
                      />
                      <input
                        type="color"
                        value={subject.color}
                        onChange={(e) => setSubject((s) => ({ ...s, color: e.target.value }))}
                        className="w-9 h-9 bg-transparent cursor-pointer"
                        title="Text color"
                      />
                    </div>
                  </div>
                )}
                {subject.kind === "image" && (
                  <div className="mt-3">
                    <button
                      onClick={() => subjectFileRef.current?.click()}
                      className="btn btn-secondary btn-sm"
                    >
                      <Upload size={14} /> {subjectImageUrl ? "Replace image" : "Choose image"}
                    </button>
                    <input
                      ref={subjectFileRef}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        e.target.value = "";
                        if (file) readFileAsDataUrl(file, setSubjectImageUrl);
                      }}
                    />
                    <p className="text-[11px] text-muted mt-2">
                      A logo or plate works best, PNG with transparency if you have one.
                    </p>
                  </div>
                )}
              </div>

              <div>
                <p className="text-xs text-muted mb-2">Background</p>
                <div className="flex gap-2">
                  {(
                    [
                      ["studio", "Studio"],
                      ["image", "Image"],
                      ["transparent", "Transparent"],
                    ] as const
                  ).map(([kind, label]) => (
                    <button
                      key={kind}
                      onClick={() => setBackground(kind)}
                      className={`btn btn-sm ${
                        background === kind ? "btn-primary" : "btn-secondary"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {background === "image" && (
                  <div className="mt-3">
                    <button
                      onClick={() => backgroundFileRef.current?.click()}
                      className="btn btn-secondary btn-sm"
                    >
                      <Upload size={14} />
                      {backgroundImageUrl ? "Replace background" : "Choose background"}
                    </button>
                    <input
                      ref={backgroundFileRef}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        e.target.value = "";
                        if (file) readFileAsDataUrl(file, setBackgroundImageUrl);
                      }}
                    />
                    <p className="text-[11px] text-muted mt-2">
                      A still from the video makes a good stand-in for footage.
                    </p>
                  </div>
                )}
                {background === "transparent" && (
                  <p className="text-[11px] text-muted mt-2">
                    Exports keep their transparency, so the card can be composited over real
                    footage downstream.
                  </p>
                )}
              </div>
            </div>
          </Card>

          <Card title="Soundtrack">
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <button
                  onClick={() => audioFileRef.current?.click()}
                  className="btn btn-secondary btn-sm"
                >
                  <Music size={14} /> {audioUrl ? "Replace track" : "Choose track"}
                </button>
                <input
                  ref={audioFileRef}
                  type="file"
                  accept="audio/*"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (file) {
                      setAudioName(file.name);
                      readFileAsDataUrl(file, setAudioUrl);
                    }
                  }}
                />
                {audioName && <span className="text-xs text-muted truncate">{audioName}</span>}
              </div>

              <div className="flex items-end gap-3">
                <div>
                  <label className="text-xs text-muted block mb-1">Tempo (BPM)</label>
                  <input
                    type="number"
                    min={40}
                    max={240}
                    value={bpm}
                    onChange={(e) => {
                      const v = parseInt(e.target.value, 10);
                      if (Number.isFinite(v)) setBpm(Math.min(240, Math.max(40, v)));
                    }}
                    className="w-20 viz-glass border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] rounded-lg px-2 py-1.5 text-sm text-foreground"
                  />
                </div>
                <div className="flex-1">
                  <label className="text-xs text-muted block mb-1">
                    Beat shift {beatShift.toFixed(2)}s
                  </label>
                  <input
                    type="range"
                    min={0}
                    max={60 / bpm}
                    step={0.01}
                    value={beatShift}
                    onChange={(e) => setBeatShift(parseFloat(e.target.value))}
                    className="w-full"
                  />
                </div>
                <button
                  onClick={() => setSnapEnabled((s) => !s)}
                  className={`btn btn-sm ${snapEnabled ? "btn-primary" : "btn-secondary"}`}
                  aria-pressed={snapEnabled}
                >
                  Snap {snapEnabled ? "on" : "off"}
                </button>
              </div>

              {audioUrl && (
                <div>
                  <div className="flex justify-between text-xs text-muted mb-1">
                    <span>Window starts at</span>
                    <span>
                      {audioOffset.toFixed(1)}s
                      {audioDuration ? ` of ${audioDuration.toFixed(1)}s` : ""}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, audioDuration - DURATION)}
                    step={0.1}
                    value={audioOffset}
                    onChange={(e) => setAudioOffset(parseFloat(e.target.value))}
                    className="w-full"
                  />
                </div>
              )}

              <p className="text-[11px] text-muted">
                The timeline plays a 4 second slice of the track from the window start.
                Seeks and new keyframes snap to the beat grid while Snap is on. Large tracks
                are kept for this session only; the grid itself is saved with the scene and
                the project.
              </p>
            </div>
          </Card>

          <Card title="Presets">
            <div className="grid grid-cols-2 gap-2">
              {PRESETS.map((preset) => (
                <button
                  key={preset.name}
                  onClick={() => handleApplyPreset(preset)}
                  className="viz-interactive viz-glass p-3 rounded-xl border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] hover:border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] text-left transition-all"
                >
                  <Sparkles size={14} className="text-[var(--color-primary)] mb-1" />
                  <p className="text-sm font-medium text-[var(--color-foreground)]">{preset.name}</p>
                  <p className="text-[11px] text-[var(--color-muted)] leading-snug">{preset.description}</p>
                  <p className="text-[11px] text-[var(--color-muted)] mt-1">{preset.keyframes.length} keyframes</p>
                </button>
              ))}
            </div>
          </Card>

          <Card title="Tracks">
            <div className="space-y-3">
              {TRACKS.map((track) => (
                <div
                  key={track.id}
                  className={`viz-interactive p-2 rounded-lg border transition-colors ${
                    selectedTrack === track.id
                      ? "viz-glass-accent border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]"
                      : "viz-glass border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)]"
                  }`}
                >
                  <div
                    className="flex items-center justify-between mb-1 cursor-pointer"
                    onClick={() => setSelectedTrack(track.id)}
                  >
                    <label className="text-sm font-medium text-foreground flex items-center gap-2">
                      <span
                        className="w-2.5 h-2.5 rounded-full"
                        style={{ backgroundColor: track.color }}
                      />
                      {track.label}
                    </label>
                    <span className="text-xs text-muted font-mono">
                      {values[track.id].toFixed(2)}
                      {track.unit ?? ""}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={track.min}
                    max={track.max}
                    step={(track.max - track.min) / 100}
                    value={values[track.id]}
                    onChange={(e) => {
                      const v = parseFloat(e.target.value);
                      // Live value: set React state directly so the canvas
                      // follows even when no keyframe sits at the playhead
                      // (previously this slider silently snapped back to the
                      // interpolated value - a dead control). Theatre's
                      // object value is getter-only in core 0.7.2, so the
                      // object is not written here.
                      setValues((prev) => ({ ...prev, [track.id]: v }));
                      // Bake into a keyframe when one sits at the playhead.
                      const existingKf = keyframes.find(
                        (k) => k.trackId === track.id && Math.abs(k.time - currentTime) < 0.05,
                      );
                      if (existingKf) {
                        setKeyframes((prev) =>
                          prev.map((k) => (k.id === existingKf.id ? { ...k, value: v } : k)),
                        );
                      }
                    }}
                    className="w-full"
                    style={{ accentColor: track.color }}
                  />
                </div>
              ))}
            </div>
          </Card>

          <Card title="Export">
            <div className="space-y-2">
              <button onClick={handleExportJSON} className="btn btn-secondary w-full">
                <Download size={16} /> Export Project (JSON)
              </button>
              <button
                onClick={() => fileInputRef.current?.click()}
                className="btn btn-secondary w-full"
              >
                <Upload size={16} /> Import Project (JSON)
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept="application/json,.json"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) void handleImportFile(file);
                }}
              />
              <button onClick={handleExportFrame} className="btn btn-secondary w-full">
                <Film size={16} /> Export Frame (PNG)
              </button>
              <button
                onClick={() => void handleExportVideo()}
                className="btn btn-secondary w-full"
                disabled={isExporting}
              >
                <Clapperboard size={16} />
                {isExporting ? "Rendering video..." : "Export Video (WebM)"}
              </button>
              {isExporting && exportProgress && (
                <div className="w-full space-y-1">
                  <div className="h-2 w-full rounded bg-white/10 overflow-hidden">
                    <div
                      className="h-full bg-[var(--color-primary)] transition-all"
                      style={{
                        width: `${Math.round((exportProgress.done / exportProgress.total) * 100)}%`,
                      }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span>
                      Frame {exportProgress.done} / {exportProgress.total}
                    </span>
                    <button
                      onClick={() => {
                        exportCancelRef.current.cancelled = true;
                      }}
                      className="text-destructive hover:text-[color-mix(in_oklch,var(--color-danger)_80%,_transparent)] underline"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
