import { Environment, Lightformer, OrbitControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { LrcVizController } from "./LrcVizController";
import { VisualizerCharacter } from "./components/VisualizerCharacter";
import { PostFX } from "./VisualizationFX";
import { WebGPUPostFX } from "./webgpu/WebGPUPostFX";
import {
  AudioReactiveCore,
  AuroraRibbon,
  EnergyWaves,
  FractalViz,
  FrequencyRings,
  GeometricViz,
  InfernoViz,
  NightDrive,
  OceanWaves,
  OrbitalParticles,
  PpanikBlobField,
  PulseRings,
  SpectrumBars,
  StageEnvironment,
  StemScene,
  StormViz,
  TerrainFlyover,
  ThreeParticlesDemo,
  VinylDisc,
} from "./viz-styles";
import { useDemoAudio, useRealAudio } from "./audioHooks";
import { useAudioAnalysisWorker } from "./useAudioAnalysisWorker";
import { computeLrcSync, computeSectionBounds, EMPTY_LRC_SYNC } from "./useLrcSync";
import type { LrcSyncData } from "./useLrcSync";
import { getStoryState } from "./storyboard";
import { isWebGPURendererInstance } from "./viz-styles/helpers";
import type { StoryBeat, Storyboard } from "./storyboard";
import type { LyricLine } from "./components/LyricOverlay";
import { getSectionIntensity } from "./sectionHelpers";
import { updateTrackFeatures } from "./trackFeatures";
import { VISUALIZATION_OPTIONS } from "./trackConceptAnalyzer";
import { getConfigAtTime, type VisualPreset as AiVisualPreset } from "./aiPresetCatalog";
import type { AudioData, VisualizerSceneProps } from "./types";
import type { Group, PerspectiveCamera } from "three";

// ---------------------------------------------------------------------------
// PostFX selector — chooses TSL (WebGPU) or GLSL (WebGL) pipeline
// ---------------------------------------------------------------------------
function PostFXSelector({
  audioData,
  lrcSync,
  lrcSyncRef,
  prefersReducedMotion,
  postfx,
  glowBoost,
}: {
  audioData: React.MutableRefObject<AudioData>;
  lrcSync?: { isPhraseStart: boolean; currentSection: string } | null;
  lrcSyncRef?: { current: { isPhraseStart: boolean; currentSection: string } | null };
  prefersReducedMotion?: boolean;
  postfx?: {
    bloom?: number;
    vignette?: number;
    glitch?: number;
    kaleido?: { fold?: number; intensity?: number };
    bloomRadius?: number;
    bloomThreshold?: number;
    chromaticAberration?: number;
    filmGrain?: number;
    vignetteRadius?: number;
    sharpen?: number;
  } | null;
  /** T-VIZ-73 — preset audioReactivity "glow" bands boost bloom through this ref */
  glowBoost?: React.MutableRefObject<number>;
}) {
  const { gl } = useThree();
  const isWebGPU = isWebGPURendererInstance(gl);
  if (isWebGPU) {
    return (
      <WebGPUPostFX
        audioData={audioData}
        lrcSync={lrcSync}
        lrcSyncRef={lrcSyncRef}
        postfx={postfx}
        glowBoost={glowBoost}
      />
    );
  }
  return (
    <PostFX
      audioData={audioData}
      lrcSync={lrcSync}
      lrcSyncRef={lrcSyncRef}
      safeMode={prefersReducedMotion}
      postfx={postfx}
      glowBoost={glowBoost}
    />
  );
}

// ---------------------------------------------------------------------------
// Designed-world camera (T-VIZ-63 slice 2) — a designed world authors its
// own framing, so while one is active this rig pins the camera to the
// authored drive pose and OrbitControls is not mounted at all. On unmount
// (style switch away) the Canvas default pose is restored so the orbiting
// styles get exactly the shell they expect.
// ---------------------------------------------------------------------------
function DesignedWorldCamera() {
  const camera = useThree((s) => s.camera);
  useEffect(() => {
    camera.position.set(0, 0, 8.5);
    camera.lookAt(0, 0.7, -60);
    camera.updateProjectionMatrix();
    return () => {
      camera.position.set(0, 0, 7);
      camera.lookAt(0, 0, 0);
      camera.updateProjectionMatrix();
    };
  }, [camera]);
  return null;
}

// ---------------------------------------------------------------------------
// AI-preset camera + audio-reactivity rig (T-VIZ-73)
// ---------------------------------------------------------------------------
// Consumes the parts of a generated VisualPreset that previously landed in
// `_trackAlignment` unread: camera keyframes/mode/fov and the per-band
// audioReactivity effect map. In "orbit" mode the rig leaves the camera to
// OrbitControls but still applies fov + band effects; keyframe modes
// (fixed/flythrough/handheld) own the camera while OrbitControls is unmounted.
function AiPresetCamera({
  preset,
  audioData,
  audioElapsedRef,
  vizGroupRef,
  glowRef,
}: {
  preset: AiVisualPreset;
  audioData: React.MutableRefObject<AudioData>;
  audioElapsedRef?: React.MutableRefObject<number>;
  vizGroupRef: React.MutableRefObject<Group | null>;
  glowRef: React.MutableRefObject<number>;
}) {
  const camera = useThree((s) => s.camera) as PerspectiveCamera;
  const cam = preset.camera as AiVisualPreset["camera"] | undefined;
  const mode = cam?.mode ?? "orbit";
  const fov = cam?.fov ?? 60;
  const keyframes = cam?.keyframes ?? [];
  const ar = preset.audioReactivity as AiVisualPreset["audioReactivity"] | undefined;
  const drives = mode !== "orbit" && keyframes.length > 0;
  const pulseEnv = useRef(0);
  const flashEnv = useRef(0);
  const prevFov = useRef<number | null>(null);
  // T-VIZ-74 — preset audioReactivity.smoothing/beatDecay shape the band and
  // beat envelopes every preset channel consumes (camera, group, glow->bloom).
  const smoothRef = useRef({ bass: 0, mid: 0, treble: 0 });
  const beatEnvRef = useRef(0);
  const lastTRef = useRef(0);

  useEffect(() => {
    prevFov.current = camera.fov;
    return () => {
      camera.fov = prevFov.current ?? 55;
      camera.position.set(0, 0, 7);
      camera.lookAt(0, 0, 0);
      camera.updateProjectionMatrix();
    };
  }, [camera]);

  useFrame((state) => {
    const d = audioData.current;
    const t = audioElapsedRef?.current ?? state.clock.elapsedTime;
    const dt = Math.min(0.1, Math.max(0, t - lastTRef.current));
    lastTRef.current = t;

    // smoothing (0-1): higher = heavier one-pole smoothing on band levels.
    const smoothing = Math.min(0.95, Math.max(0, ar?.smoothing ?? 0.8));
    const k = 1 - smoothing * 0.9;
    const sm = smoothRef.current;
    sm.bass += (d.bass - sm.bass) * k;
    sm.mid += (d.mid - sm.mid) * k;
    sm.treble += (d.treble - sm.treble) * k;
    // beatDecay (0-1): fraction of the beat envelope lost per 250 ms.
    const beatDecay = Math.min(1, Math.max(0, ar?.beatDecay ?? 0.5));
    beatEnvRef.current = d.beat
      ? 1
      : Math.max(0, beatEnvRef.current - (beatDecay * dt) / 0.25);

    // audioReactivity: each band/beat maps to one effect channel.
    const bandLevels = [sm.bass, sm.mid, sm.treble];
    const bandFx = [ar?.bass, ar?.mid, ar?.treble];
    let shake = 0;
    let zoom = 0;
    let pulse = 0;
    let scaleFx = 0;
    let glow = 0;
    let flash = 0;
    bandFx.forEach((eff, i) => {
      const v = bandLevels[i];
      if (eff === "shake") shake = Math.max(shake, v);
      else if (eff === "zoom") zoom = Math.max(zoom, v);
      else if (eff === "pulse") pulse = Math.max(pulse, v);
      else if (eff === "scale") scaleFx = Math.max(scaleFx, v);
      else if (eff === "glow") glow = Math.max(glow, v);
    });
    const beat = beatEnvRef.current;
    if (ar?.beat === "shake") shake = Math.max(shake, beat);
    if (ar?.beat === "zoom") zoom = Math.max(zoom, beat);
    if (ar?.beat === "pulse") pulse = Math.max(pulse, beat);
    if (ar?.beat === "flash") flash = Math.max(flash, beat);

    glowRef.current = glow;
    pulseEnv.current = Math.max(pulseEnv.current * 0.9, pulse);
    flashEnv.current = Math.max(flashEnv.current * 0.85, flash);

    // Visualization group: pulse/scale breathe the whole scene; flash rolls it.
    const g = vizGroupRef.current;
    if (g) {
      g.scale.setScalar(1 + pulseEnv.current * 0.05 + scaleFx * 0.12);
      g.rotation.z = flashEnv.current * 0.02 * Math.sin(state.clock.elapsedTime * 45);
    }

    // FOV: preset base minus zoom punch and a touch of pulse breathing.
    const targetFov = Math.min(
      100,
      Math.max(30, fov - zoom * 8 - pulseEnv.current * 2),
    );
    if (Math.abs(camera.fov - targetFov) > 0.01) {
      camera.fov = targetFov;
      camera.updateProjectionMatrix();
    }

    if (!drives) return;

    let px = keyframes[0].position;
    let tx = keyframes[0].target;
    if (mode !== "fixed" && keyframes.length > 1) {
      const cfg = getConfigAtTime(preset, t);
      px = cfg.camera.position;
      tx = cfg.camera.target;
    }
    const handheld = mode === "handheld" ? 0.04 : 0;
    camera.position.set(
      px[0] + Math.sin(t * 1.7) * handheld + (Math.random() - 0.5) * shake * 0.3,
      px[1] + Math.sin(t * 2.3 + 1.3) * handheld + (Math.random() - 0.5) * shake * 0.3,
      px[2] + (Math.random() - 0.5) * shake * 0.2,
    );
    camera.lookAt(tx[0], tx[1], tx[2]);
  });
  return null;
}

interface Props extends VisualizerSceneProps {
  /** LRC lyric data for phrase-synchronized visuals */
  lyrics?: LyricLine[];
  /** Current LRC sync state — full type from VisualizerSceneProps */
  lrcSync?: VisualizerSceneProps["lrcSync"];
  /** Narrative storyboard (acts) for story-driven modulation */
  storyboard?: Storyboard | null;
  /** When false, the scene is hidden but kept mounted to preserve graph stability */
  active?: boolean;
  /** T-VIZ-18 — governor bottom rung drops the post-processing chain */
  postfxEnabled?: boolean;
  /** Character layer toggle — shows the rigged hero_dj in the 3D scene */
  characterVisible?: boolean;
  /** T-VIZ-73 — full AI preset; camera/audioReactivity/lyrics blocks become live */
  aiPreset?: AiVisualPreset | null;
}

export function VisualizerScene({
  analyserRef,
  transientRef,
  isPlaying,
  isPaused,
  demoEnabled,
  demoBpm,
  onAudioData,
  visualizationStyle,
  vizParams,
  bgColor = "#050505",
  meshColor = "#6366f1",
  analysisData,
  audioElapsedRef,
  sceneFrozen,
  lyrics = [],
  lrcSync = null,
  storyboard = null,
  prefersReducedMotion = false,
  perceptualScale = "mel",
  active = true,
  postfxEnabled = true,
  characterVisible = false,
  aiPreset = null,
  sampleAudio,
  stems,
}: Props) {
  // Pass elapsed ref to hook so it reads live value inside useFrame
  const audioWorker = useAudioAnalysisWorker({
    // The worker is only needed for the real analyser path. Avoid creating
    // and messaging a worker while the demo/paused visualizer is running.
    enabled: isPlaying,
    perceptualScale,
  });
  const realData = useRealAudio(
    analyserRef,
    isPlaying,
    isPaused,
    analysisData,
    audioElapsedRef,
    perceptualScale,
    undefined,
    audioWorker,
    transientRef,
  );
  const demoData = useDemoAudio(demoEnabled && !isPlaying && !isPaused, demoBpm, perceptualScale);
  const audioData = isPlaying ? realData : demoData;

  // Per-frame LRC + story state from the compensated audio clock (see audioTiming.ts).
  // The React-state `lrcSync` prop is quantized to ~20 fps — too coarse for the
  // 150 ms phrase-pulse window — so frame-critical children read these refs.
  const sectionBounds = useMemo(() => computeSectionBounds(lyrics), [lyrics]);
  const storyboardRef = useRef(storyboard);
  storyboardRef.current = storyboard;
  const lrcSyncLiveRef = useRef<LrcSyncData>(EMPTY_LRC_SYNC);
  const storyLiveRef = useRef<StoryBeat | null>(null);

  // Update track features once per frame (shared across all visualizations)
  useFrame(() => {
    // Prefer the latency-compensated clock callback when the parent supplies one;
    // this avoids a potential one-frame lag between the parent rAF update and
    // the R3F useFrame callback.
    const heard = sampleAudio ? sampleAudio() : (audioElapsedRef?.current ?? 0);
    updateTrackFeatures(analysisData, heard);
    lrcSyncLiveRef.current = lyrics.length
      ? computeLrcSync(lyrics, heard, sectionBounds)
      : EMPTY_LRC_SYNC;
    storyLiveRef.current = getStoryState(storyboardRef.current, heard).beat;
  });

  // Pass audio data to parent for spectrum display
  const onAudioDataRef = useRef(onAudioData);
  onAudioDataRef.current = onAudioData;
  useEffect(() => {
    if (!isPlaying) {
      // One final snapshot after the audio hook zeroes its data on pause
      // (T-VIZ-92): without it the parent's React state keeps the last
      // playing values forever, so the HUD meters, footer and overlays
      // freeze mid-song on every pause. The delay lets the hook's next
      // frame land the zeroed data before the snapshot is taken.
      const timeout = setTimeout(() => {
        if (onAudioDataRef.current) {
          onAudioDataRef.current(audioData.current);
        }
      }, 120);
      return () => clearTimeout(timeout);
    }
    const interval = setInterval(() => {
      if (onAudioDataRef.current) {
        onAudioDataRef.current(audioData.current);
      }
    }, 50);
    return () => clearInterval(interval);
  }, [isPlaying, audioData]);

  const renderVisualization = () => {
    const props = {
      audioData,
      vizParams,
      analysisData,
      sceneFrozen,
      lrcSync,
      lyrics,
      prefersReducedMotion,
      stems,
      audioElapsedRef,
    };
    // Wrap with LRC controller for section-synchronized color/intensity
    const viz = (() => {
      switch (visualizationStyle) {
        case "waveform":
          return <AudioReactiveCore {...props} />;
        case "particles":
          return <OrbitalParticles {...props} />;
        case "neural":
          return <FrequencyRings {...props} />;
        case "cosmic":
          return <EnergyWaves {...props} />;
        case "fractal":
          return <FractalViz {...props} />;
        case "pulse":
          return <PulseRings {...props} />;
        case "storm":
          return <StormViz {...props} />;
        case "vinyl":
          return <VinylDisc {...props} />;
        case "synthwave":
          return <SpectrumBars {...props} />;
        case "aurora":
          return <AuroraRibbon {...props} />;
        case "inferno":
          return <InfernoViz {...props} />;
        case "ocean":
          return <OceanWaves {...props} />;
        case "geometric":
        default:
          return <GeometricViz {...props} />;
        case "three-particles":
          return <ThreeParticlesDemo {...props} />;
        case "pppanik":
          return <PpanikBlobField {...props} />;
        case "stem-scene":
          return <StemScene {...props} />;
        case "terrain":
          return <TerrainFlyover {...props} />;
        case "stage-env":
          return <StageEnvironment {...props} />;
        case "night-drive":
          return <NightDrive {...props} />;
      }
    })();

    return (
      <LrcVizController
        audioData={audioData}
        vizParams={vizParams}
        analysisData={analysisData}
        audioElapsedRef={audioElapsedRef}
        lyrics={lyrics}
        lrcSync={lrcSync}
        lrcSyncRef={lrcSyncLiveRef}
        storyRef={storyLiveRef}
      >
        {viz}
      </LrcVizController>
    );
  };

  // T-VIZ-63 slice 2 — designed worlds (Night Drive) own their framing:
  // no orbit camera, and the kaleidoscope pass is forced off for the style
  // regardless of the loaded preset (a mirrored fold across an authored
  // scene reads as a bug, not an effect).
  const designedWorld =
    VISUALIZATION_OPTIONS.find((o) => o.id === visualizationStyle)?.designedWorld ?? false;
  const effectivePostfx =
    designedWorld && vizParams.postfx
      ? { ...vizParams.postfx, kaleido: { ...(vizParams.postfx.kaleido ?? {}), intensity: 0 } }
      : vizParams.postfx;

  // T-VIZ-73 — preset camera/audioReactivity wiring.
  const reactiveVizRef = useRef<Group | null>(null);
  const aiGlowRef = useRef(0);
  const aiPresetCamera = aiPreset?.camera;
  const aiDrivesCamera =
    !!aiPresetCamera &&
    aiPresetCamera.mode !== "orbit" &&
    Array.isArray(aiPresetCamera.keyframes) &&
    aiPresetCamera.keyframes.length > 0;

  return (
    <group visible={active}>
      <>
        {vizParams.fogEnabled && (
          <fogExp2 attach="fog" args={[bgColor, vizParams.fogDensity]} />
        )}
        {/* IBL studio environment (local Lightformers — no HDR fetch) gives metals
            and clearcoat materials real reflections; 2026 standard lighting rig. */}
        <Environment resolution={64} frames={1}>
          <Lightformer
            form="rect"
            intensity={2.2 * (lrcSync ? getSectionIntensity(lrcSync.currentSection) : 1)}
            position={[0, 5, -4]}
            rotation={[Math.PI / 2.4, 0, 0]}
            scale={[9, 4, 1]}
            color="#dfe8ff"
          />
          <Lightformer
            form="circle"
            intensity={1.6}
            position={[-5, 2, 3]}
            scale={3}
            color="#8ea2ff"
          />
          <Lightformer
            form="circle"
            intensity={1.1}
            position={[5, -1, 2]}
            scale={2.4}
            color={meshColor}
          />
          <Lightformer
            form="rect"
            intensity={0.9}
            position={[0, -4, 2]}
            rotation={[-Math.PI / 2.6, 0, 0]}
            scale={[8, 3, 1]}
            color="#2a2f45"
          />
        </Environment>
        {/* Key/fill/rim — physical falloff (decay 2) instead of legacy decay-0 */}
        <ambientLight intensity={vizParams.lightIntensity * 0.35} color={vizParams.ambientColor} />
        <pointLight
          position={[6, 6, 6]}
          intensity={vizParams.lightIntensity * (prefersReducedMotion ? 15 : 40)}
          decay={2}
          color="#fff"
        />
        <pointLight
          position={[-5, -3, 4]}
          intensity={vizParams.lightIntensity * (prefersReducedMotion ? 8 : 22)}
          decay={2}
          color="#4da6ff"
        />
        <pointLight
          position={[0, 4, -6]}
          intensity={vizParams.lightIntensity * (prefersReducedMotion ? 6 : 16)}
          decay={2}
          color={meshColor}
        />

        <group ref={reactiveVizRef}>{renderVisualization()}</group>

        {/* Rigged hero_dj — the 3D-lane character (replaces the 2D
            BuilderFigure silhouette, which stays for 2D/FX modes). */}
        <VisualizerCharacter
          audioData={audioData}
          visible={characterVisible}
          prefersReducedMotion={prefersReducedMotion}
          sceneFrozen={sceneFrozen ?? false}
        />

        {vizParams.showGround && (
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -3, 0]} receiveShadow={false}>
            <planeGeometry args={[20, 20]} />
            <meshStandardMaterial color="#111111" metalness={0.9} roughness={0.15} />
          </mesh>
        )}

        {/* Post pipeline: bloom + film grade — now LRC-reactive (phrase pulse boosts bloom) */}
        {postfxEnabled && (
          <PostFXSelector
            audioData={audioData}
            lrcSync={lrcSync}
            lrcSyncRef={lrcSyncLiveRef}
            prefersReducedMotion={prefersReducedMotion}
            postfx={effectivePostfx}
            glowBoost={aiGlowRef}
          />
        )}

        {designedWorld ? (
          <DesignedWorldCamera />
        ) : aiPreset ? (
          <>
            <AiPresetCamera
              preset={aiPreset}
              audioData={audioData}
              audioElapsedRef={audioElapsedRef}
              vizGroupRef={reactiveVizRef}
              glowRef={aiGlowRef}
            />
            {!aiDrivesCamera && (
              <OrbitControls
                enablePan={false}
                enableZoom={true}
                minDistance={3}
                maxDistance={15}
                autoRotate={false}
                dampingFactor={0.05}
                enableDamping
              />
            )}
          </>
        ) : (
          <OrbitControls
            enablePan={false}
            enableZoom={true}
            minDistance={3}
            maxDistance={15}
            autoRotate={false}
            dampingFactor={0.05}
            enableDamping
          />
        )}
      </>
    </group>
  );
}
