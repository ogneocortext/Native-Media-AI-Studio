/**
 * ShaderVisualizer — shader lane of the visualizer (WebGPU/TSL shaders).
 *
 * Purpose: the WebGL2/WebGPU shader half of the visualizer. Applies shader
 * presets (per shaderPresets) to an audio-reactive canvas, driven by the
 * track's analysis. Exports a ShaderFrameAccurateApi so the frame-accurate
 * exporter can drive shader time synchronously.
 *
 * Module split (AGENTS.md D14): shader presets live in ./shaders and
 * ./shaderPresets; preferences (getPreferences/setPreference) live in
 * services/api. Keep new shader logic in those modules rather than here.
 *
 * Three.js stack (Guidelines.md v3 §2.2): WebGPU accelerated with TSL,
 * WebGL2 fallback via WebGLNodesHandler.
 *
 * Audio-library rule (D16): this component receives its audio data as props;
 * it does not read the library itself. The caller (Visualizer) uses
 * useAudioLibrary() only — not listAudioFiles().
 */
import type React from "react";
import { useRef, useEffect, useState, useCallback } from "react";
import { ShaderCanvas } from "./components/ShaderCanvas";
import { SHADER_PRESETS, type ShaderPresetName } from "./shaders";
import { getShaderPresetForTrack, SHADER_PRESET_INFO } from "./shaderPresets";
import { getPreferences, setPreference } from "../../services/api";
import type { AudioData, StemAnalysisData } from "./types";
import type { StemName } from "./components/StemMixer";
import type { LyricLine } from "./components/LyricOverlay";
import { getSectionPreset } from "./sectionStateMachine";
import { getWarpPreset, nextWarpPresetId, type WarpPresetId } from "./warpPresets";
import { useSpectralTimeline } from "./useSpectralTimeline";
import {
  AudioReactivityProcessor,
  composeReactivityConfig,
  DEFAULT_REACTIVITY_CONFIG,
  type FrequencyFocus,
  type ReactivityConfig,
  type ReactivityTriad,
} from "./audioReactivityProcessor";
import { useKeyPalette } from "./useKeyPalette";
import { chromaHueAtTime, type ChromaFramesLike } from "./keyPalette";
import { synthesizeLiveFrame } from "./liveSpectralFrame";
import {
  buildShaderMotionInput,
  createMotionHistory,
  resolveMotion,
  type MotionHistory,
} from "./motion/useMotionDriver";
import type { AudioAnalysisData } from "./types";
import { ShaderHud, DEFAULT_SHADER_FX, type ShaderFxValues } from "./ShaderHud";

const FX_STORAGE_PREFIX = "visualizerFx:";
const FX_PREF_KEY = "visualizer_fx_defaults";

function readFxNumber(key: string, fallback: number): number {
  try {
    const raw = localStorage.getItem(FX_STORAGE_PREFIX + key);
    if (raw !== null) {
      const parsed = parseFloat(raw);
      if (Number.isFinite(parsed)) return parsed;
    }
  } catch {
    // no-op
  }
  return fallback;
}

function writeFxNumber(key: string, value: number) {
  try {
    localStorage.setItem(FX_STORAGE_PREFIX + key, String(value));
  } catch {
    // no-op
  }
}

async function readFxFromApi(): Promise<ShaderFxValues | null> {
  return getPreferences("visualizer")
    .then((prefs) => {
      const raw = prefs[FX_PREF_KEY];
      if (raw && typeof raw === "object") {
        const candidate = raw as Partial<ShaderFxValues>;
        const next: ShaderFxValues = {
          speed: typeof candidate.speed === "number" ? candidate.speed : DEFAULT_SHADER_FX.speed,
          brightness:
            typeof candidate.brightness === "number"
              ? candidate.brightness
              : DEFAULT_SHADER_FX.brightness,
          contrast:
            typeof candidate.contrast === "number"
              ? candidate.contrast
              : DEFAULT_SHADER_FX.contrast,
          hue: typeof candidate.hue === "number" ? candidate.hue : DEFAULT_SHADER_FX.hue,
          saturation:
            typeof candidate.saturation === "number"
              ? candidate.saturation
              : DEFAULT_SHADER_FX.saturation,
        };
        return next;
      }
      return null;
    })
    .catch(() => null);
}

function sampleStemEnergy(
  stem: StemAnalysisData[keyof StemAnalysisData] | undefined,
  elapsed: number,
): number {
  if (!stem || stem.energy_curve.length === 0 || !Number.isFinite(elapsed)) return 0;
  const duration = stem.duration > 0 ? stem.duration : 1;
  const index = Math.min(
    stem.energy_curve.length - 1,
    Math.max(0, Math.floor((elapsed / duration) * stem.energy_curve.length)),
  );
  return Math.min(1, Math.max(0, stem.energy_curve[index] ?? 0));
}

async function writeFxToApi(values: ShaderFxValues): Promise<void> {
  return setPreference(FX_PREF_KEY, values, "visualizer").catch(() => {
    // no-op
  });
}

/**
 * Plan 2.9 — deterministic render API published by ShaderVisualizer
 * for frame-accurate export. The exporter (not the rAF loop) drives
 * time; each call renders exactly one frame synchronously.
 */
export interface ShaderFrameAccurateApi {
  /**
   * Reset motion history + reactivity processor and quiesce the live
   * rAF loop, so frame 0 starts clean and no live frame can mutate
   * driver state mid-export.
   */
  beginDeterministicRun: () => void;
  /**
   * Render one frame at virtual time `tSec` (seconds), stepping at
   * `1/fps`. Synchronous w.r.t. the canvas: when it returns, the
   * canvas holds frame `tSec`. Live inputs (audio graph, FFT, beat
   * pulse) are frozen — the frame is a pure function of the
   * analysis timeline at `tSec`.
   */
  renderAtVirtualTime: (tSec: number, fps: number) => void;
  /** Re-enable the live rAF loop after the export. */
  endDeterministicRun: () => void;
  /**
   * The canvas these frames land on. Published (rather than queried from the
   * DOM) because the visualizer page always mounts a three-js canvas too, so
   * "the first canvas" is not reliably this one.
   */
  canvas: () => HTMLCanvasElement | null;
}

interface ShaderVisualizerProps {
  audioData: React.MutableRefObject<AudioData>;
  /**
   * Human-readable track name — used for the on-canvas label and for preset
   * selection. Deliberately *not* an API key: see `trackFile`.
   */
  trackName: string;
  /**
   * The raw library reference (`currentFilename`), used as the API/cache key for
   * `useKeyPalette` and `useSpectralTimeline`.
   *
   * This is a separate prop because a display string and a cache key are
   * different things. `Visualizer.tsx` passed `cleanTrackName(currentFilename)`
   * here, so a library file stored as `a6792f53_SunoV6Mini-Ad-Nauseam.wav` was
   * requested as `SunoV6Mini-Ad-Nauseam` and 404'd — every hash-prefixed file
   * (which is every uploaded file, see the content-addressed naming in the
   * CHANGELOG) lost its spectral timeline and key palette. Cleaning *less* is not
   * the fix: D16 keeps display rules in `cleanTrackName`; the mistake was using
   * its output as a lookup key.
   */
  trackFile: string;
  isPlaying: boolean;
  className?: string;
  lrcSync?: {
    currentSection: string;
    sectionProgress: number;
    isPhraseStart: boolean;
    lineProgress: number;
  } | null;
  /**
   * Per-frame live sync written by the parent's elapsed loop (see audioTiming.ts).
   * Preferred over `lrcSync` in the rAF loop — the React-state snapshot is
   * quantized to ~20 fps. Falls back to `lrcSync` when null (e.g. demo mode).
   */
  lrcSyncLive?: { current: ShaderVisualizerProps["lrcSync"] };
  lyrics?: LyricLine[];
  /** Per-stem energy curves from the backend, sampled at the current audio clock. */
  stems?: StemAnalysisData | null;
  /** Current audio position used to sample stem energy curves. */
  sampleAudio?: () => number;
  /** Current mute state from the stem mixer. Muted stems contribute zero energy. */
  stemsMuted?: Record<StemName, boolean>;
  /** Current volume state from the stem mixer. Stems are scaled by volume. */
  stemsVolumes?: Record<StemName, number>;
  /** Live per-stem meters from the professional mixer (overrides stemsVolumes when present). */
  stemsProMeters?: Record<StemName, { rms: number; peak: number; dBFS: number }>;
  /**
   * Backend analysis for the current track. Carries the real
   * `tempo_bpm` + `beat_times` grid (plan 2.10): the reactivity
   * processor's beat phase is computed against this grid instead
   * of a phantom 120 BPM. Null for unanalyzed tracks — the
   * processor then falls back to 120 BPM + live onsets.
   */
  analysisData?: AudioAnalysisData | null;
  /**
   * The shared graph's live `AnalyserNode` (plan 2.11). When the
   * track has no spectral timeline, a `SpectralFrame` is
   * synthesized from its FFT each frame so the reactivity uniforms
   * keep moving instead of freezing.
   */
  analyserRef?: React.MutableRefObject<AnalyserNode | null>;
  /**
   * Plan 2.2 — the user-facing reactivity controls (triad +
   * boost + frequency focus), owned by `Visualizer`. Composed
   * into the AudioReactivityProcessor's config each frame, so
   * the HUD's sliders move the visuals, not just the meters.
   * Null/undefined keeps the default config.
   */
  reactivity?: {
    triad: ReactivityTriad;
    gain: number;
    focus: FrequencyFocus;
  } | null;
  /**
   * Plan 1.3 — the FX panel is one of three mutually exclusive floating
   * overlays (shortcuts / More / FX), so its open state is owned by
   * `Visualizer` (`openOverlay`), not by local state here. Opening FX closes
   * the other two, and vice versa.
   */
  fxOpen: boolean;
  onFxOpenChange: (open: boolean) => void;
  /** Active shader preset controlled externally (e.g. from quick-bar) */
  activePreset?: ShaderPresetName;
  onPresetChange?: (preset: ShaderPresetName) => void;
  /**
   * Plan 2.9 — frame-accurate export. When provided, the component
   * publishes its deterministic render API here after mount; the
   * exporter drives frames manually at 1/fps steps. Only meaningful
   * in shader mode (the one mode the plan scopes).
   */
  frameAccurateApiRef?: React.MutableRefObject<ShaderFrameAccurateApi | null>;
}

/**
 * Shader-driven visualization that auto-selects a preset based on track mood.
 * Audio data drives shader uniforms in real-time.
 */
export function ShaderVisualizer({
  audioData,
  trackName,
  trackFile,
  isPlaying,
  className,
  lrcSync,
  lrcSyncLive,
  stems,
  sampleAudio,
  stemsMuted,
  stemsVolumes,
  stemsProMeters,
  analysisData,
  analyserRef,
  reactivity,
  fxOpen,
  onFxOpenChange,
  activePreset,
  onPresetChange,
  frameAccurateApiRef,
}: ShaderVisualizerProps) {
  const [preset, setPreset] = useState<ShaderPresetName>(
    () => activePreset ?? getShaderPresetForTrack(trackName),
  );

  useEffect(() => {
    if (activePreset && activePreset !== preset) {
      setPreset(activePreset);
      applyFxDefaults(activePreset);
    }
  }, [activePreset]);
  const showFx = fxOpen;
  const [fxSpeed, setFxSpeed] = useState(() => readFxNumber("fxSpeed", DEFAULT_SHADER_FX.speed));
  const [fxBrightness, setFxBrightness] = useState(() =>
    readFxNumber("fxBrightness", DEFAULT_SHADER_FX.brightness),
  );
  const [fxContrast, setFxContrast] = useState(() =>
    readFxNumber("fxContrast", DEFAULT_SHADER_FX.contrast),
  );
  const [fxHue, setFxHue] = useState(() => readFxNumber("fxHue", DEFAULT_SHADER_FX.hue));
  const [fxSaturation, setFxSaturation] = useState(() =>
    readFxNumber("fxSaturation", DEFAULT_SHADER_FX.saturation),
  );
  const [loadedFromApi, setLoadedFromApi] = useState(false);
  const uniformsRef = useRef({
    bass: 0,
    mid: 0,
    treble: 0,
    beat: 0,
    // Tempo-locked beat-phase sawtooth, uploaded as u_beat_phase for
    // presets that want continuous (non-impulse) beat motion.
    beatPhase: 0,
    energy: 0,
    peak: 0,
    sub: 0,
    high: 0,
    transient: 0,
    centroid: 0,
    trail: 0,
    // Motion-vocabulary camera offset (plan 2.7). Currently reserved:
    // no shader preset declares u_camera_offset, so ShaderCanvas does
    // not upload it — the values are kept so a future preset can opt in
    // without rewiring the motion driver. Two scalars because
    // uniformsRef is a flat number map.
    cameraOffsetX: 0,
    cameraOffsetY: 0,
    // T-VIZ-20: audio-driven feedback warp uniforms, consumed by
    // ShaderCanvas's composite shader for swirl and radial flow.
    feedbackSwirl: 0,
    feedbackRadial: 0,
    // Key-derived palette, written by the rAF loop each frame from
    // keyPaletteRef (static per track). Declared here so the ref's inferred type
    // matches what the loop assigns.
    keyHue: 0,
    keySat: 0.08,
    keyConf: 0,
    // Tier 2 per-frame chroma hue (chroma-hue-mapping.md): -1 = inactive,
    // shaders keep the static key/centroid hue. Written per frame below.
    chromaHue: -1,
  });
  // Key-derived palette (docs/architecture/chroma-hue-mapping.md, Q5). Static
  // per track, so it lives in its own ref rather than in uniformsRef: the rAF
  // loop reassigns uniformsRef.current wholesale every frame and would discard
  // these values if they were part of that object.
  const { palette: keyPaletteState, chromaFrames, unavailable: keyUnavailable } =
    useKeyPalette(trackFile || null);
  const keyPaletteRef = useRef(keyPaletteState);
  keyPaletteRef.current = keyPaletteState;
  // Tier 2 chroma track in a ref so the rAF loop reads it without
  // re-subscribing (same rule as keyPaletteRef, D14 rule 2).
  const chromaFramesRef = useRef<ChromaFramesLike | null>(chromaFrames);
  chromaFramesRef.current = chromaFrames;
  const userSelectedPreset = useRef(false);
  const lrcSyncPropRef = useRef(lrcSync);
  lrcSyncPropRef.current = lrcSync;
  const stemsMutedRef = useRef(stemsMuted);
  stemsMutedRef.current = stemsMuted;
  const stemsVolumesRef = useRef(stemsVolumes);
  stemsVolumesRef.current = stemsVolumes;
  const stemsProMetersRef = useRef(stemsProMeters);
  stemsProMetersRef.current = stemsProMeters;
  // Plan 2.10/2.11: the analysis grid and the live analyser are
  // read inside the rAF loop, so they live in refs like every
  // other per-frame input (D14 rule 2 — refs, not props).
  const analysisDataRef = useRef(analysisData);
  analysisDataRef.current = analysisData;
  // The analyser is created lazily by the shared graph (first user
  // gesture), so the loop reads the prop ref directly rather than
  // copying `.current` during render — a copy would stay null until
  // the next re-render.
  const analyserRefProp = useRef(analyserRef);
  analyserRefProp.current = analyserRef;
  // Plan 2.2 — the reactivity controls are read inside the
  // rAF loop like every other per-frame input (D14 rule 2).
  // The composed config is applied to the processor only when
  // it actually changes, so slider drags don't allocate.
  const reactivityPropRef = useRef(reactivity);
  reactivityPropRef.current = reactivity;
  const lastAppliedReactivityRef = useRef<string>("");
  // Motion-vocabulary state (plan 2.7): the history owns the
  // impulse envelopes, so it persists across frames and resets on
  // a backwards seek (resolveMotion does that itself).
  const motionHistoryRef = useRef<MotionHistory | null>(null);
  motionHistoryRef.current ??= createMotionHistory();
  const prevLiveRmsRef = useRef(0);
  const lastFrameTimeRef = useRef<number | null>(null);
  // Plan 2.9 — virtual-time export state. When `virtualTimeRef` is
  // non-null, the frame loop renders the analysis timeline at that
  // exact time with live inputs frozen; `exportActiveRef` quiesces
  // the rAF loop so no live frame mutates driver state mid-export.
  const virtualTimeRef = useRef<number | null>(null);
  const exportFpsRef = useRef(30);
  const exportActiveRef = useRef(false);
  // Plan 2.9 — the canvas these frames land on, published to the exporter so
  // it captures this one and not the three-js canvas the page also mounts.
  const shaderCanvasRef = useRef<HTMLCanvasElement | null>(null);

  const reactivityProcessorRef = useRef<AudioReactivityProcessor | null>(null);
  const reactivityConfigRef = useRef<ReactivityConfig>(DEFAULT_REACTIVITY_CONFIG);

  // Keyed on the raw library reference, NOT the display name: the timeline
  // endpoint addresses files by their stored name, and every uploaded file is
  // hash-prefixed (see the CHANGELOG's content-addressed naming). Passing
  // `trackName` here 404'd for all of them.
  const {
    sampleAtTime: sampleSpectral,
    loading: spectralLoading,
    error: spectralError,
  } = useSpectralTimeline(trackFile, 24);
  const sectionPresetRef = useRef(getSectionPreset("verse"));
  const lastSectionRef = useRef<string>("");
  const warpPresetIdRef = useRef<WarpPresetId>("deepCalm");
  // T-VIZ-25: pinned warp preset for video production — null means the
  // section-boundary auto-cycle stays in charge (the default).
  const [warpPin, setWarpPin] = useState<WarpPresetId | null>(null);
  const warpPinRef = useRef<WarpPresetId | null>(null);
  const [feedbackEnabled, setFeedbackEnabled] = useState(false);
  const [feedbackZoom, setFeedbackZoom] = useState(1.0);
  const [feedbackRotation, setFeedbackRotation] = useState(0.0);
  const [feedbackDecay, setFeedbackDecay] = useState(0.97);

  // Load FX defaults from backend preferences once, then fall back to localStorage.
  useEffect(() => {
    let cancelled = false;
    void readFxFromApi().then((values) => {
      if (cancelled) return;
      if (values) {
        setFxSpeed(values.speed);
        setFxBrightness(values.brightness);
        setFxContrast(values.contrast);
        setFxHue(values.hue);
        setFxSaturation(values.saturation);
      }
      setLoadedFromApi(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Initialize audio reactivity processor
  useEffect(() => {
    reactivityProcessorRef.current = new AudioReactivityProcessor(reactivityConfigRef.current);
  }, []);

  // Update uniforms from audio — tight, analysis-driven (2026 fix: was lagging ~80ms)
  useEffect(() => {
    let raf = 0;
    let phraseFlash = 0;
    let beatPulse = 0;
    const update = () => {
      // Plan 2.9 — while a deterministic export drives frames manually,
      // the rAF loop stays alive but renders nothing: a live frame
      // mutating processor/motion state mid-export would break
      // determinism. Virtual frames bypass this gate via
      // renderAtVirtualTime (virtualTimeRef set).
      if (exportActiveRef.current && virtualTimeRef.current === null) {
        raf = requestAnimationFrame(update);
        return;
      }
      const virtualT = virtualTimeRef.current;
      const isVirtual = virtualT !== null;
      const live = audioData.current;
      // Plan 2.9 — virtual frames freeze every live input: the frame
      // must be a pure function of the analysis timeline at `elapsed`.
      const d = isVirtual ? { ...live, beat: false, bass: 0, mid: 0, treble: 0, energy: 0 } : live;
      const sync = lrcSyncLive?.current ?? lrcSyncPropRef.current;
      const elapsed = virtualT ?? sampleAudio?.() ?? 0;

      // Frame dt from the audio clock (never the wall clock — D14
      // rule 2), capped so a seek or a backgrounded tab cannot inject
      // a huge delta. Virtual frames step at exactly 1/fps. Computed
      // before the pulse decays so phraseFlash/beatPulse are
      // frame-rate independent; the motion driver below reuses it.
      const prevElapsed = lastFrameTimeRef.current;
      lastFrameTimeRef.current = elapsed;
      const dtSec = isVirtual
        ? 1 / exportFpsRef.current
        : prevElapsed !== null && elapsed >= prevElapsed
          ? Math.min(0.25, elapsed - prevElapsed)
          : 1 / 60;

      if (isVirtual) {
        phraseFlash = 0;
        beatPulse = 0;
      } else if (sync?.isPhraseStart) phraseFlash = 1;
      else phraseFlash = Math.max(0, phraseFlash - 0.07 * dtSec * 60);
      // Beat pulse: snap on beat, exponential decay (half-life ~80ms, not linear 0.12) — matches audioTiming RELEASE
      if (!isVirtual && d.beat) {
        beatPulse = 1;
      } else if (!isVirtual) {
        // dt-scaled decay: the old 0.88/frame @60fps factor expressed per second
        beatPulse *= Math.pow(0.88, dtSec * 60);
        if (beatPulse < 0.01) beatPulse = 0;
        // also shape by nextBeatIn for anticipatory swell (BPM-scaled)
        const nb = d.nextBeatIn;
        if (nb > 0 && nb < 0.12) {
          // tiny pre-beat lift (anticipation) — not a full beat
          beatPulse = Math.max(beatPulse, 0.15 * (1 - nb / 0.12));
        }
      }
      // Energy: live + phrase flash only (sectionProgress was biasing lag); analysis energy already blended in Visualizer
      const lrcEnergy = d.energy + phraseFlash * 0.3;
      const stemEnergy = {
        vocals:
          (stemsMutedRef.current?.vocals ? 0 : sampleStemEnergy(stems?.vocals, elapsed)) *
          (stemsVolumesRef.current?.vocals ?? 1),
        drums:
          (stemsMutedRef.current?.drums ? 0 : sampleStemEnergy(stems?.drums, elapsed)) *
          (stemsVolumesRef.current?.drums ?? 1),
        bass:
          (stemsMutedRef.current?.bass ? 0 : sampleStemEnergy(stems?.bass, elapsed)) *
          (stemsVolumesRef.current?.bass ?? 1),
        other:
          (stemsMutedRef.current?.other ? 0 : sampleStemEnergy(stems?.other, elapsed)) *
          (stemsVolumesRef.current?.other ?? 1),
      };

      // Professional mixer meters override analysis-based stem energy when active.
      // This gives the visualizer accurate real-time levels per stem channel.
      // Plan 2.9: virtual frames skip the live meters — determinism
      // requires the analysis curves alone.
      if (!isVirtual && stemsProMetersRef.current) {
        const pm = stemsProMetersRef.current;
        stemEnergy.vocals = pm.vocals.rms;
        stemEnergy.drums = pm.drums.rms;
        stemEnergy.bass = pm.bass.rms;
        stemEnergy.other = pm.other.rms;
      }
      const stemBoost =
        stemEnergy.vocals * 0.18 +
        stemEnergy.drums * 0.32 +
        stemEnergy.bass * 0.28 +
        stemEnergy.other * 0.12;

      // Plan 2.11: keep a live FFT frame every frame. On analyzed
      // tracks the spectral timeline wins; on unanalyzed tracks
      // (`sampleSpectral` → null) the live frame takes over, so
      // the reactivity uniforms keep moving instead of freezing at
      // stale values while the base uniforms stay live.
      // Plan 2.9: virtual frames skip the live FFT — determinism
      // requires the timeline alone.
      const liveFrame = isVirtual
        ? null
        : synthesizeLiveFrame(
            analyserRefProp.current?.current ?? null,
            prevLiveRmsRef.current,
            elapsed,
          );
      if (liveFrame) prevLiveRmsRef.current = liveFrame.rms;
      const spectral = sampleSpectral(elapsed) ?? liveFrame;
      // Plan 2.9 — virtual frames read the section from the analysis
      // timeline at the virtual time, never the live LRC sync: a live
      // section change mid-export would make two runs diverge.
      const analysisSections = analysisDataRef.current?.sections;
      const sectionType =
        isVirtual && analysisSections && analysisSections.length > 0
          ? (analysisSections.find((s) => elapsed >= s.start && elapsed < s.end)?.type ?? "verse")
          : (sync?.currentSection ?? "verse");

      if (sectionType && sectionType !== lastSectionRef.current) {
        lastSectionRef.current = sectionType;
        const mapping = getSectionPreset(sectionType);
        if (!userSelectedPreset.current) {
          setPreset(mapping.preset);
          applyFxDefaults(mapping.preset);
        }
        setFeedbackEnabled(mapping.feedback);
        setFeedbackZoom(mapping.feedbackZoom);
        setFeedbackRotation(mapping.feedbackRotation);
        setFeedbackDecay(mapping.feedbackDecay);
        // T-VIZ-20: cycle warp preset on section boundary. Transitions ride
        // the feedback buffer — only uniforms change, never a hard cut.
        // T-VIZ-25: suspended while a preset is pinned.
        if (warpPinRef.current === null) {
          const nextId = nextWarpPresetId(warpPresetIdRef.current);
          warpPresetIdRef.current = nextId;
        }
      }

      const sectionMapping = getSectionPreset(sectionType);
      sectionPresetRef.current = sectionMapping;

      // Update audio reactivity processor with spectral data.
      // Plan 2.10: the beat grid comes from the backend analysis
      // (`tempo_bpm` + `beat_times`) when present, so the
      // processor's beat phase completes one cycle per *real* beat
      // and `downbeat` fires on bar lines. Unanalyzed tracks keep
      // the 120 BPM + live-onset fallback.
      const processor = reactivityProcessorRef.current;
      const analysis = analysisDataRef.current;
      const bpm = analysis?.tempo_bpm && analysis.tempo_bpm > 0 ? analysis.tempo_bpm : 120;
      const beatTimes = analysis?.beat_times ?? [];
      // Plan 2.2: map the reactivity triad (sensitivity /
      // attack / release / beat response) plus the HUD's gain
      // and frequency focus onto the processor — but only when
      // the composed config actually changed, so a slider drag
      // costs one merge instead of an allocation per frame.
      const reactivityProp = reactivityPropRef.current;
      if (processor && reactivityProp) {
        const composed = composeReactivityConfig(reactivityProp.triad, {
          gain: reactivityProp.gain,
          focus: reactivityProp.focus,
        });
        const key = JSON.stringify(composed);
        if (key !== lastAppliedReactivityRef.current) {
          lastAppliedReactivityRef.current = key;
          processor.updateConfig(composed);
        }
      }
      if (processor && spectral) {
        processor.update(spectral, beatTimes, bpm);
      }
      const reactivityUniforms = processor?.getUniforms() ?? null;

      // Plan 2.7: resolve one frame of the motion vocabulary
      // (`motion/` module). Its camera offset lands in uniformsRef
      // as cameraOffsetX/Y — currently reserved (no preset declares
      // u_camera_offset). Impacts come from the band onsets; the grid
      // lookahead (next beat) drives anticipation on analyzed
      // tracks. `dtSec` was computed from the audio clock above
      // (never the wall clock — D14 rule 2) and is capped so a seek
      // or a backgrounded tab cannot inject a huge delta.
      let motionCameraOffsetX = 0;
      let motionCameraOffsetY = 0;
      const motionHistory = motionHistoryRef.current;
      if (motionHistory) {
        const motionState = resolveMotion(
          buildShaderMotionInput({
            nowSec: elapsed,
            dtSec,
            bpm,
            spectral,
            section: sectionType,
            beatTimes: analysis?.beat_times ?? [],
          }),
          motionHistory,
        );
        motionCameraOffsetX = motionState.cameraOffset[0];
        motionCameraOffsetY = motionState.cameraOffset[1];
      }

      // Base uniforms from audio + stems
      const baseBass = Math.min(1, d.bass * 0.7 + stemEnergy.bass * 0.3);
      const baseMid = Math.min(1, d.mid * 0.75 + stemEnergy.vocals * 0.25);
      const baseHigh = Math.min(1, d.treble * 0.75 + stemEnergy.other * 0.25);
      const baseBeat = Math.min(1, beatPulse + stemEnergy.drums * 0.45);
      const baseEnergy = Math.min(1, lrcEnergy + stemBoost * 0.25);

      // T-VIZ-20: audio-driven feedback warp. Swirl is driven by bass (kick
      // energy spins the vortex), radial by overall energy (push/pull from
      // center). Gains come from the current warp preset so each preset has
      // its own audio-response curve. Values are per-frame (consistent with
      // feedbackZoom/rotation/decay), so at quiet moments the warp fades to
      // near-zero and at loud moments it hits the preset's full strength.
      const currentWarpPreset = getWarpPreset(warpPresetIdRef.current);
      const feedbackSwirl = currentWarpPreset.swirl * currentWarpPreset.audioGains.bass * baseBass;
      const feedbackRadial =
        currentWarpPreset.radial * currentWarpPreset.audioGains.energy * baseEnergy;

      uniformsRef.current = {
        bass: reactivityUniforms
          ? Math.min(1, reactivityUniforms.bass * 0.6 + baseBass * 0.4)
          : baseBass,
        mid: reactivityUniforms
          ? Math.min(1, reactivityUniforms.mid * 0.6 + baseMid * 0.4)
          : baseMid,
        treble: reactivityUniforms
          ? Math.min(1, reactivityUniforms.high * 0.6 + baseHigh * 0.4)
          : baseHigh,
        // u_beat is a decaying impulse — the beatPulse snap blended
        // with drum-stem energy and a little smoothed transient —
        // not the beatPhase sawtooth (that moved to u_beat_phase for
        // presets that want tempo-locked, non-impulse motion).
        beat: reactivityUniforms
          ? Math.min(1, baseBeat * 0.85 + reactivityUniforms.transient * 0.3)
          : baseBeat,
        beatPhase: reactivityUniforms?.beatPhase ?? 0,
        energy: reactivityUniforms
          ? Math.min(1, reactivityUniforms.energy * 0.5 + baseEnergy * 0.5)
          : baseEnergy,
        peak: isVirtual ? stemBoost : Math.max(d.peak, stemBoost),
        // sub/high/transient/centroid go through the same smoothed
        // processor path as bass/mid/treble — raw spectral values
        // made spectralReactor's kick/glitch/hue channels jitter.
        sub: reactivityUniforms ? reactivityUniforms.sub : (spectral?.sub ?? 0),
        high: reactivityUniforms ? reactivityUniforms.high : (spectral?.high ?? 0),
        transient: reactivityUniforms
          ? reactivityUniforms.transient
          : (spectral?.transient ?? 0),
        centroid: reactivityUniforms
          ? reactivityUniforms.centroid
          : (spectral?.centroid ?? 0),
        trail: sectionMapping.trailIntensity,
        // Motion-vocabulary camera offset (plan 2.7) — reserved;
        // no preset declares u_camera_offset yet.
        cameraOffsetX: motionCameraOffsetX,
        cameraOffsetY: motionCameraOffsetY,
        // T-VIZ-20: audio-driven feedback warp uniforms, consumed by
        // ShaderCanvas's composite shader for swirl and radial flow.
        feedbackSwirl,
        feedbackRadial,
        // Static per track; merged here because uniformsRef is rebuilt each frame.
        keyHue: keyPaletteRef.current.hue,
        keySat: keyPaletteRef.current.saturation,
        keyConf: keyPaletteRef.current.confidence,
        // Tier 2: per-frame dominant-chroma hue at the current playhead.
        // -1 sentinel = no confident chroma -> shader keeps static palette.
        chromaHue: chromaHueAtTime(chromaFramesRef.current, elapsed) ?? -1,
      };
      // Pause the live render loop when the tab is hidden — WebGL shader
      // work is pointless off-screen. Virtual (export) frames keep running
      // so mid-export tab switches don't drop frames (plan 2.9).
      if (
        typeof document === "undefined" ||
        !document.hidden ||
        virtualTimeRef.current !== null
      ) {
        raf = requestAnimationFrame(update);
      } else {
        // Hidden tab: the loop stops here. Mark no frame pending so the
        // visibilitychange restart below can resume it (T-VIZ-97).
        raf = 0;
      }
    };
    // Plan 2.9 — publish the deterministic render API for
    // frame-accurate export. Re-published whenever the effect
    // re-runs so the closure always sees the current `update`.
    if (frameAccurateApiRef) {
      frameAccurateApiRef.current = {
        beginDeterministicRun: () => {
          exportActiveRef.current = true;
          motionHistoryRef.current = createMotionHistory();
          reactivityProcessorRef.current?.reset();
          lastFrameTimeRef.current = null;
        },
        renderAtVirtualTime: (tSec: number, fps: number) => {
          exportFpsRef.current = fps;
          virtualTimeRef.current = tSec;
          try {
            update();
          } finally {
            virtualTimeRef.current = null;
          }
        },
        endDeterministicRun: () => {
          exportActiveRef.current = false;
        },
        // The canvas these frames land on. The page always mounts a three-js
        // canvas, so the exporter must be told which one to capture.
        canvas: () => shaderCanvasRef.current,
      };
    }
    if (isPlaying) raf = requestAnimationFrame(update);
    // Restart the loop when the tab becomes visible again — it pauses
    // while hidden to avoid GPU work off-screen (T-VIZ-97).
    const onVisibilityChange = () => {
      if (!document.hidden && isPlaying && raf === 0) {
        raf = requestAnimationFrame(update);
      }
    };
    window.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("visibilitychange", onVisibilityChange);
      // Plan 2.9 — don't leave a stale api behind for an unmounted
      // (or mode-switched) visualizer to be driven by mistake.
      if (frameAccurateApiRef) frameAccurateApiRef.current = null;
    };
  }, [isPlaying, audioData, lrcSyncLive, stems, sampleAudio, sampleSpectral, frameAccurateApiRef]);

  // Auto-change preset when track changes (only if user hasn't manually overridden)
  useEffect(() => {
    const next = getShaderPresetForTrack(trackName);
    if (!userSelectedPreset.current) {
      setPreset(next);
      applyFxDefaults(next);
    }
  }, [trackName]);

  const handlePresetChange = useCallback(
    (newPreset: ShaderPresetName) => {
      userSelectedPreset.current = true;
      setPreset(newPreset);
      onPresetChange?.(newPreset);
      applyFxDefaults(newPreset);
    },
    [onPresetChange],
  );

  const applyFxDefaults = useCallback((presetName: ShaderPresetName) => {
    const defaults = SHADER_PRESET_INFO[presetName].fxDefaults;
    if (!defaults) return;
    if (defaults.speed !== undefined) setFxSpeed(defaults.speed);
    if (defaults.brightness !== undefined) setFxBrightness(defaults.brightness);
    if (defaults.contrast !== undefined) setFxContrast(defaults.contrast);
    if (defaults.hue !== undefined) setFxHue(defaults.hue);
    if (defaults.saturation !== undefined) setFxSaturation(defaults.saturation);
  }, []);

  const handleFxChange = useCallback((key: keyof ShaderFxValues, value: number) => {
    switch (key) {
      case "speed":
        setFxSpeed(value);
        break;
      case "brightness":
        setFxBrightness(value);
        break;
      case "contrast":
        setFxContrast(value);
        break;
      case "hue":
        setFxHue(value);
        break;
      case "saturation":
        setFxSaturation(value);
        break;
    }
  }, []);

  // T-VIZ-25: "auto" clears the pin so section-boundary cycling resumes at
  // the next boundary; a preset id pins warpPresetIdRef immediately, which
  // the render loop picks up on the next frame.
  const handleWarpPresetChange = useCallback((sel: WarpPresetId | "auto") => {
    const pin = sel === "auto" ? null : sel;
    setWarpPin(pin);
    warpPinRef.current = pin;
    if (pin !== null) warpPresetIdRef.current = pin;
  }, []);

  // Persist FX values to localStorage and backend whenever they change
  useEffect(() => {
    const values: ShaderFxValues = {
      speed: fxSpeed,
      brightness: fxBrightness,
      contrast: fxContrast,
      hue: fxHue,
      saturation: fxSaturation,
    };
    writeFxNumber("fxSpeed", fxSpeed);
    writeFxNumber("fxBrightness", fxBrightness);
    writeFxNumber("fxContrast", fxContrast);
    writeFxNumber("fxHue", fxHue);
    writeFxNumber("fxSaturation", fxSaturation);
    if (loadedFromApi) {
      void writeFxToApi(values);
    }
  }, [fxSpeed, fxBrightness, fxContrast, fxHue, fxSaturation, loadedFromApi]);

  // Plan 1.3/1.5 — this component used to listen for "f" and toggle the FX
  // panel, but Visualizer's stage keyboard map also binds "f" to focus mode
  // (the shortcut list documents F = Focus mode), so one keypress fired both.
  // The FX panel now opens from its own button in the HUD and is owned by
  // Visualizer's overlay state.

  return (
    <div className={`w-full h-full ${className ?? ""}`} style={{ position: "absolute", inset: 0 }}>
      <div
        className="absolute inset-0"
        style={{
          filter: `brightness(${fxBrightness}) contrast(${fxContrast}) saturate(${fxSaturation}) hue-rotate(${fxHue}deg)`,
          transition: "filter 0.1s ease-out",
          willChange: "filter",
        }}
      >
        <ShaderCanvas
          fragmentShader={SHADER_PRESETS[preset]}
          uniformsRef={uniformsRef}
          className="absolute inset-0"
          timeScale={fxSpeed}
          feedback={feedbackEnabled}
          feedbackZoom={feedbackZoom}
          feedbackRotation={feedbackRotation}
          feedbackDecay={feedbackDecay}
          canvasRef={shaderCanvasRef}
        />
      </div>

      <ShaderHud
        preset={preset}
        onPresetChange={handlePresetChange}
        showFx={showFx}
        onFxOpenChange={onFxOpenChange}
        fx={{
          speed: fxSpeed,
          brightness: fxBrightness,
          contrast: fxContrast,
          hue: fxHue,
          saturation: fxSaturation,
        }}
        onFxChange={handleFxChange}
        warpPreset={warpPin ?? "auto"}
        onWarpPresetChange={handleWarpPresetChange}
      />

      {/* Track info */}
      <div className="absolute bottom-2 left-2 z-10 flex items-center gap-1.5">
        <span className="text-xs text-white/40 bg-black/30 px-2 py-0.5 rounded">
          {trackName} · {SHADER_PRESET_INFO[preset].name}
        </span>
        {keyUnavailable && (
          <span
            className="text-[10px] text-amber-300 bg-amber-900/40 px-1.5 py-0.5 rounded border border-amber-500/30"
            title="This track hasn't been analyzed yet — open Audio Analysis to generate beat/key data for sharper visuals."
          >
            needs analysis
          </span>
        )}
        {spectralError && (
          <span
            className="text-[10px] text-rose-300 bg-rose-900/40 px-1.5 py-0.5 rounded border border-rose-500/30"
            title={`Spectral timeline failed: ${spectralError}`}
          >
            timeline error
          </span>
        )}
        {spectralLoading && !spectralError && (
          <span className="text-[10px] text-indigo-300 bg-indigo-900/40 px-1.5 py-0.5 rounded animate-pulse">
            timeline loading
          </span>
        )}
      </div>
    </div>
  );
}
