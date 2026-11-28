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
    });
  }, [keyframes, subject, background, subjectImageUrl, backgroundImageUrl]);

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

  // The clock: our own rAF interpolates keyframes each tick (Theatre's
  // sequence cannot play keyframes it has no write API for), pushing
  // every frame through Theatre so the engine stays the value bus.
  useEffect(() => {
    if (!isPlaying) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      const next = timeRef.current + dt;
      if (next >= DURATION) {
        applyFrame(DURATION);
        setIsPlaying(false);
        return;
      }
      applyFrame(next);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [isPlaying, applyFrame]);

  const handleReset = () => {
    setIsPlaying(false);
    applyFrame(0);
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
    applyFrame(0);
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
      time: Math.round(currentTime * FPS) / FPS,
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
    const data = serializeProject(keyframes, subject, background);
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

  const readImageFile = (file: File, apply: (url: string) => void) => {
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
      setIsPlaying(false);
      // Jump to t=0 of the imported project so the preview shows its
      // start frame immediately (frameAt reads the ref updated above).
      applyFrame(0);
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
      for (let i = 0; i <= totalFrames; i++) {
        const time = Math.min(DURATION, i / FPS);
        drawFrame(ctx, width, height, frameValuesAt(keyframesRef.current, time), {
          subject,
          background,
          subjectImage: subjectImageRef.current,
          backgroundImage: backgroundImageRef.current,
          chrome: false,
        });
        track.requestFrame?.();
        await new Promise((r) => setTimeout(r, 1000 / FPS));
      }
      recorder.stop();
      await stopped;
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
    }
  };

  const handleTimelineClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const time = (x / rect.width) * DURATION;
    applyFrame(time);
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
          Animate an image or a text layer over a still or transparency. Set keyframes, scrub
          the timeline, and export JSON, a frame, or a WebM video.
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
                <div className="absolute inset-0 flex items-center justify-center bg-black/60">
                  <p className="text-muted flex items-center gap-2">
                    <Sparkles size={16} className="animate-pulse" /> Loading Theatre.js...
                  </p>
                </div>
              )}
            </div>

            <div className="mt-4 space-y-3">
              <div className="flex items-center gap-2">
                <button
                  onClick={() => applyFrame(0)}
                  className="p-2 rounded-lg bg-gray-700 hover:bg-gray-600 text-white transition-colors"
                  title="Skip to start"
                >
                  <SkipBack size={14} />
                </button>
                <button
                  onClick={() => {
                    if (!isPlaying && timeRef.current >= DURATION) applyFrame(0);
                    setIsPlaying(!isPlaying);
                  }}
                  className="btn btn-primary"
                >
                  {isPlaying ? <Pause size={16} /> : <Play size={16} />}
                  {isPlaying ? "Pause" : "Play"}
                </button>
                <button
                  onClick={() => applyFrame(DURATION)}
                  className="p-2 rounded-lg bg-gray-700 hover:bg-gray-600 text-white transition-colors"
                  title="Skip to end"
                >
                  <SkipForward size={14} />
                </button>
                <button onClick={handleReset} className="btn btn-secondary">
                  <RotateCcw size={16} /> Reset
                </button>
                <span className="text-sm text-muted font-mono ml-auto">
                  {currentTime.toFixed(2)}s / {DURATION}s
                </span>
              </div>

              <div
                className="relative h-12 bg-gray-800 rounded-lg cursor-pointer overflow-hidden"
                onClick={handleTimelineClick}
              >
                <div className="absolute inset-0 flex items-end">
                  {TRACKS.map((track, i) => (
                    <div
                      key={track.id}
                      className="flex-1 border-r border-gray-700/50"
                      style={{ height: `${(i + 1) * 20}%` }}
                    />
                  ))}
                </div>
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
                        applyFrame(kf.time);
                      }}
                    />
                  );
                })}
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
                <div className="grid grid-cols-12 gap-2 text-xs text-muted font-medium px-2 py-1 border-b border-gray-700">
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
                      className="grid grid-cols-12 gap-2 text-sm px-2 py-1.5 rounded hover:bg-white/5 items-center"
                    >
                      <span className="col-span-1 text-muted">{i + 1}</span>
                      <span className="col-span-4 flex items-center gap-2">
                        <span
                          className="w-2 h-2 rounded-full"
                          style={{ backgroundColor: track?.color }}
                        />
                        {track?.label}
                      </span>
                      <span className="col-span-3 font-mono text-muted">{kf.time.toFixed(2)}s</span>
                      <span className="col-span-3 font-mono">
                        {kf.value.toFixed(2)}
                        {track?.unit ?? ""}
                      </span>
                      <span className="col-span-1">
                        <button
                          onClick={() => handleDeleteKeyframe(kf.id)}
                          className="p-1 rounded hover:bg-red-500/20 text-muted hover:text-red-400 transition-colors"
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
                      className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-foreground"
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
                        if (file) readImageFile(file, setSubjectImageUrl);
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
                        if (file) readImageFile(file, setBackgroundImageUrl);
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

          <Card title="Presets">
            <div className="grid grid-cols-2 gap-2">
              {PRESETS.map((preset) => (
                <button
                  key={preset.name}
                  onClick={() => handleApplyPreset(preset)}
                  className="p-3 rounded-xl bg-gray-800 hover:bg-gray-700 border border-gray-700 hover:border-violet-500/30 text-left transition-all"
                >
                  <Sparkles size={14} className="text-violet-400 mb-1" />
                  <p className="text-sm font-medium text-foreground">{preset.name}</p>
                  <p className="text-[11px] text-muted leading-snug">{preset.description}</p>
                  <p className="text-[11px] text-muted mt-1">{preset.keyframes.length} keyframes</p>
                </button>
              ))}
            </div>
          </Card>

          <Card title="Tracks">
            <div className="space-y-3">
              {TRACKS.map((track) => (
                <div
                  key={track.id}
                  className={`p-2 rounded-lg border transition-colors ${
                    selectedTrack === track.id
                      ? "border-violet-500/50 bg-violet-500/5"
                      : "border-transparent"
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
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
