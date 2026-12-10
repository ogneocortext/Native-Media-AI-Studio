/**
 * VisualizationFX — 2026-quality rendering infrastructure for the 3D visualizer.
 *
 * Implements the current three.js "professional look" stack:
 *  1. PostFX           — EffectComposer pipeline: UnrealBloomPass (beat-reactive
 *                        strength) → final grade pass (vignette + film grain +
 *                        edge chromatic aberration) → OutputPass (tone mapping).
 *  2. Terrain material — GPU vertex-shader simplex-noise displacement with
 *                        finite-difference normals + fresnel rim (replaces CPU
 *                        per-vertex displacement for waveform/ocean/aurora).
 *  3. Streak material  — velocity-stretched soft particles (the 2026 "particle
 *                        streaks" look) for galaxy/ember/cosmic dust systems.
 *  4. TSL terrain      — WebGPU-native terrain using Three Shading Language for
 *                        native vertex displacement + audio-reactive uniforms.
 *
 * All effects are additive-blend friendly and react to the shared AudioData ref.
 */
import type React from "react";
import { useEffect, useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import {
  Fn,
  float,
  uniform,
  vec2,
  vec3,
  vec4,
  positionLocal,
  normalWorld,
  cameraPosition,
  positionWorld,
  triNoise3D,
  uv,
  attribute,
} from "three/tsl";
import type { AudioData } from "./types";
import { getSectionMotionIntensity } from "./sectionStateMachine";
import type { Node } from "three/webgpu";

/**
 * Node-graph materials built with TSL. The classic `MeshStandardMaterial` /
 * `PointsMaterial` classes accept `*Node` overrides at runtime under
 * WebGPURenderer; the typings only declare them on `NodeMaterial`, so the
 * factory functions return these narrow extensions instead of `any`.
 */
// The *Node overrides already exist on the three.js material typings (the
// node-material properties are merged into the classic material interfaces),
// so each redeclaration uses the base property's own type to stay compatible.
export interface TerrainTSLMaterial extends THREE.MeshStandardMaterial {
  positionNode: THREE.MeshStandardMaterial["positionNode"];
  normalNode: THREE.MeshStandardMaterial["normalNode"];
  colorNode: THREE.MeshStandardMaterial["colorNode"];
}

export interface AudioReactiveTSLMaterial extends THREE.MeshStandardMaterial {
  colorNode: THREE.MeshStandardMaterial["colorNode"];
  emissiveNode: THREE.MeshStandardMaterial["emissiveNode"];
  opacityNode: THREE.MeshStandardMaterial["opacityNode"];
}

export interface StreakTSLMaterial extends THREE.PointsMaterial {
  sizeNode: THREE.PointsMaterial["sizeNode"];
  colorNode: THREE.PointsMaterial["colorNode"];
}

/** `{ value }` handle stored under `material.userData.uniforms` by the TSL factories. */
interface TSLUniform<T> {
  value: T;
}

export interface TerrainTSLUniforms {
  uTime: TSLUniform<number>;
  uBass: TSLUniform<number>;
  uMid: TSLUniform<number>;
  uTreble: TSLUniform<number>;
  uEnergy: TSLUniform<number>;
  uGlow: TSLUniform<number>;
  uColorA: TSLUniform<THREE.Color>;
  uColorB: TSLUniform<THREE.Color>;
  uRim: TSLUniform<THREE.Color>;
  uTint: TSLUniform<THREE.Color>;
  uTintMix: TSLUniform<number>;
  uDisplace: TSLUniform<number>;
  uFreq1: TSLUniform<number>;
  uFreq2: TSLUniform<number>;
  uSpeed: TSLUniform<number>;
  uRipple: TSLUniform<number>;
}

export interface AudioReactiveTSLUniforms {
  uBass: TSLUniform<number>;
  uMid: TSLUniform<number>;
  uTreble: TSLUniform<number>;
  uEnergy: TSLUniform<number>;
  uGlow: TSLUniform<number>;
  uColor: TSLUniform<THREE.Color>;
  uEmissive: TSLUniform<THREE.Color>;
  uOpacity: TSLUniform<number>;
  uRoughness: TSLUniform<number>;
  uMetalness: TSLUniform<number>;
}

export interface StreakTSLUniforms {
  uBass: TSLUniform<number>;
  uTreble: TSLUniform<number>;
  uStretchLocal: TSLUniform<number>;
  uOpacity: TSLUniform<number>;
  uPixelRatio: TSLUniform<number>;
}

/** Read the `{ uniforms }` bag the TSL factories stash on `material.userData`. */
function tslUniforms(mat: { userData: Record<string, unknown> }): unknown {
  const bag = mat.userData as { uniforms?: unknown } | undefined;
  return bag?.uniforms;
}

/**
 * `.mix` exists on every TSL node at runtime (method chaining) but the bundled
 * typings only declare it on float nodes — narrow the color uniform once.
 * `node.mix(b, t)` evaluates `mix(b, t, node)` (see `mixElement` in three).
 */
interface TSLColorMixNode {
  mix(other: Node, factor: Node): Node<"vec4">;
}

// ─────────────────────────────────────────────────────────────────────────────
// Shared GLSL: Ashima simplex noise (used by terrain vertex shader)
// ─────────────────────────────────────────────────────────────────────────────
export const SIMPLEX_NOISE_GLSL = /* glsl */ `
vec3 mod289(vec3 x){ return x - floor(x * (1.0/289.0)) * 289.0; }
vec4 mod289(vec4 x){ return x - floor(x * (1.0/289.0)) * 289.0; }
vec4 permute(vec4 x){ return mod289(((x*34.0)+1.0)*x); }
vec4 taylorInvSqrt(vec4 r){ return 1.79284291400159 - 0.85373472095314 * r; }
float snoise(vec3 v){
  const vec2 C = vec2(1.0/6.0, 1.0/3.0);
  const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
  vec3 i  = floor(v + dot(v, C.yyy));
  vec3 x0 = v - i + dot(i, C.xxx);
  vec3 g = step(x0.yzx, x0.xyz);
  vec3 l = 1.0 - g;
  vec3 i1 = min(g.xyz, l.zxy);
  vec3 i2 = max(g.xyz, l.zxy);
  vec3 x1 = x0 - i1 + C.xxx;
  vec3 x2 = x0 - i2 + C.yyy;
  vec3 x3 = x0 - D.yyy;
  i = mod289(i);
  vec4 p = permute(permute(permute(
      i.z + vec4(0.0, i1.z, i2.z, 1.0))
    + i.y + vec4(0.0, i1.y, i2.y, 1.0))
    + i.x + vec4(0.0, i1.x, i2.x, 1.0));
  float n_ = 0.142857142857;
  vec3 ns = n_ * D.wyz - D.xzx;
  vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
  vec4 x_ = floor(j * ns.z);
  vec4 y_ = floor(j - 7.0 * x_);
  vec4 x = x_ * ns.x + ns.yyyy;
  vec4 y = y_ * ns.x + ns.yyyy;
  vec4 h = 1.0 - abs(x) - abs(y);
  vec4 b0 = vec4(x.xy, y.xy);
  vec4 b1 = vec4(x.zw, y.zw);
  vec4 s0 = floor(b0) * 2.0 + 1.0;
  vec4 s1 = floor(b1) * 2.0 + 1.0;
  vec4 sh = -step(h, vec4(0.0));
  vec4 a0 = b0.xzyw + s0.xzyw * sh.xxyy;
  vec4 a1 = b1.xzyw + s1.xzyw * sh.zzww;
  vec3 p0 = vec3(a0.xy, h.x);
  vec3 p1 = vec3(a0.zw, h.y);
  vec3 p2 = vec3(a1.xy, h.z);
  vec3 p3 = vec3(a1.zw, h.w);
  vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));
  p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
  vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
  m = m * m;
  return 42.0 * dot(m*m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
}
`;

// ─────────────────────────────────────────────────────────────────────────────
// PostFX — bloom + grain/vignette/aberration grade, beat-reactive
// ─────────────────────────────────────────────────────────────────────────────

const FinalGradeShader = {
  uniforms: {
    tDiffuse: { value: null as THREE.Texture | null },
    uVignette: { value: 0.35 },
    uVignetteInner: { value: 0.35 },
    uGrain: { value: 0.05 },
    uAberration: { value: 0.0014 },
    uSharpen: { value: 0 },
    uTexel: { value: new THREE.Vector2(1 / 1920, 1 / 1080) },
    uTime: { value: 0 },
    uKnee: { value: 1.0 },
    uCeilSlope: { value: 0.48 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uVignette, uVignetteInner, uGrain, uAberration, uSharpen, uTime, uKnee, uCeilSlope;
    uniform vec2 uTexel;
    varying vec2 vUv;
    float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    void main(){
      vec2 c = vUv - 0.5;
      float d = length(c);
      vec2 off = c * uAberration * (0.4 + d * 2.2);
      vec3 col;
      col.r = texture(tDiffuse, vUv + off).r;
      col.g = texture(tDiffuse, vUv).g;
      col.b = texture(tDiffuse, vUv - off).b;
      // Unsharp mask — T-VIZ-73, driven by postfx.sharpen (0 = skipped)
      if (uSharpen > 0.001) {
        vec3 blur = (texture(tDiffuse, vUv + vec2(uTexel.x, 0.0)).rgb
          + texture(tDiffuse, vUv - vec2(uTexel.x, 0.0)).rgb
          + texture(tDiffuse, vUv + vec2(0.0, uTexel.y)).rgb
          + texture(tDiffuse, vUv - vec2(0.0, uTexel.y)).rgb) * 0.25;
        col += (col - blur) * uSharpen;
      }
      float m = max(col.r, max(col.g, col.b));
      if (m > uKnee) {
        float mc = uKnee + (m - uKnee) / (1.0 + (m - uKnee) * uCeilSlope);
        col *= mc / m;
      }
      col *= 1.0 - uVignette * smoothstep(uVignetteInner, 0.95, d);
      col += (hash(vUv * vec2(1917.0, 1031.0)) - 0.5) * uGrain;
      gl_FragColor = vec4(col, 1.0);
    }
  `,
};

// ─────────────────────────────────────────────────────────────────────────────
// Kaleidoscope pass — N-fold mirror symmetry (T-VIZ-24)
// ─────────────────────────────────────────────────────────────────────────────
//
// Folds the frame into a wedge around centre and mirrors it `uFold` times.
// `uIntensity` 0 = passthrough (the default — presets/sections raise it);
// the radius is scaled by 0.7 so folded samples always land inside [0,1]²
// and no edge clamp streaks appear at fold boundaries.
const KaleidoscopeShader = {
  uniforms: {
    tDiffuse: { value: null as THREE.Texture | null },
    uIntensity: { value: 0 },
    uFold: { value: 8 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uIntensity, uFold;
    varying vec2 vUv;
    void main(){
      vec3 orig = texture(tDiffuse, vUv).rgb;
      if (uIntensity <= 0.001) { gl_FragColor = vec4(orig, 1.0); return; }
      vec2 p = vUv - 0.5;
      float r = length(p);
      // Normalise angle to [-PI, PI); GLSL mod is floor-mod, always >= 0.
      float a = mod(atan(p.y, p.x) + 3.14159265, 6.2831853) - 3.14159265;
      float seg = 6.2831853 / uFold;
      float folded = mod(a + seg * 0.5, seg) - seg * 0.5;
      vec2 q = vec2(cos(folded), sin(folded)) * r * 0.7;
      vec2 uv2 = clamp(q + 0.5, 0.001, 0.999);
      vec3 kaleido = texture(tDiffuse, uv2).rgb;
      gl_FragColor = vec4(mix(orig, kaleido, clamp(uIntensity, 0.0, 1.0)), 1.0);
    }
  `,
};

export function PostFX({
  audioData,
  lrcSync,
  lrcSyncRef,
  safeMode = false,
  postfx,
  glowBoost,
}: {
  audioData: React.MutableRefObject<AudioData>;
  lrcSync?: { isPhraseStart: boolean; currentSection: string } | null;
  lrcSyncRef?: { current: { isPhraseStart: boolean; currentSection: string } | null };
  safeMode?: boolean;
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
  /** T-VIZ-73 — preset audioReactivity "glow" bands add bloom headroom */
  glowBoost?: React.MutableRefObject<number>;
}) {
  const { gl, scene, camera, size } = useThree();
  const beatPulse = useRef(0);

  const fx = useMemo(() => {
    const c = new EffectComposer(gl);
    c.addPass(new RenderPass(scene, camera));
    // T-VIZ-62 — threshold-first bloom. The washed-out look was a threshold
    // problem, not an intensity problem: at 0.72 every ordinarily bright
    // surface (the pale orb above all) crossed into bloom and smeared. At
    // 0.85 only near-emissive surfaces glow; the night-drive world (T-VIZ-63)
    // authors its emitters past 1.0 deliberately. Strength stays beat-reactive
    // below — it was never the wash source.
    const b = new UnrealBloomPass(new THREE.Vector2(size.width, size.height), 0.7, 0.55, 0.85);
    c.addPass(b);
    // T-VIZ-24 — kaleidoscope mirror pass between bloom and grade.
    // uIntensity defaults to 0 (inert passthrough) until a preset/section
    // raises it; the fragment shader early-outs at <= 0.001 so the idle
    // cost is one uniform check + one texture fetch.
    const k = new ShaderPass(KaleidoscopeShader);
    c.addPass(k);
    const g = new ShaderPass(FinalGradeShader);
    c.addPass(g);
    c.addPass(new OutputPass());
    return { gl, composer: c, bloom: b, kaleido: k, grade: g, lastW: 0, lastH: 0 };
    // `size` is deliberately excluded: the composer is rebuilt only when the
    // renderer/scene/camera change. Resizing is handled by the dedicated effect
    // below via `lastW`/`lastH`, so including `size` here would recreate the
    // entire post-processing chain on every resize tick.
  }, [gl, scene, camera]);

  useEffect(() => {
    // Diagnostic handle (test harness only) — assigned *inside* the effect.
    // Assigning it during render meant the previous effect's cleanup (which runs
    // after the new render assigned the fresh handle) deleted the new one, so
    // after any composer rebuild (camera swap, WebGPU toggle, preset switch)
    // window.__postfx stayed permanently undefined.
    const w = window as unknown as { __postfx?: unknown };
    w.__postfx = fx;
    return () => {
      fx.composer.dispose();
      if (w.__postfx === fx) delete w.__postfx;
    };
  }, [fx]);

  const phrasePulse = useRef(0);
  useFrame((state) => {
    const el = gl.domElement;
    const w = el.clientWidth;
    const h = el.clientHeight;
    if (fx.lastW !== w || fx.lastH !== h) {
      gl.setSize(w, h, false);
      fx.composer.setSize(w, h);
      fx.lastW = w;
      fx.lastH = h;
    }
    const { bass, beat, energy } = audioData.current;
    if (beat) beatPulse.current = 1;
    beatPulse.current *= 0.9;
    // Prefer the per-frame live sync; fall back to the React-state snapshot.
    if ((lrcSyncRef?.current ?? lrcSync)?.isPhraseStart) phrasePulse.current = 1;
    phrasePulse.current *= 0.88;
    // Safe mode (prefers-reduced-motion): halve flash-driven gain and cap the
    // ceiling so strobe-like bloom punches stay below seizure-trigger levels
    // (WCAG 2.3.1 — see docs/knowledge-library/creative/3d-visualization-best-practices-2026.md).
    const beatGain = safeMode ? 0.17 : 0.35;
    const phraseGain = safeMode ? 0.12 : 0.25;
    const bloomCap = safeMode ? 0.55 : 0.9;
    const baseBloom = postfx?.bloom ?? 0.22;
    const baseVignette = postfx?.vignette ?? 0.35;
    // T-VIZ-73 — preset-driven bloom shape + grade uniforms (all optional;
    // absent fields keep the pre-T-VIZ-62 tuned defaults).
    fx.bloom.radius = postfx?.bloomRadius ?? 0.55;
    fx.bloom.threshold = postfx?.bloomThreshold ?? 0.85;
    fx.bloom.strength = Math.min(
      bloomCap,
      0.02 +
        baseBloom *
          (bass * 0.6 +
            beatPulse.current * beatGain +
            energy * 0.15 +
            phrasePulse.current * phraseGain +
            (glowBoost?.current ?? 0) * 0.8),
    );
    fx.grade.uniforms.uTime.value = state.clock.elapsedTime;
    const gu = fx.grade.uniforms;
    gu.uAberration.value = Math.min(0.02, postfx?.chromaticAberration ?? 0.0014);
    gu.uGrain.value = Math.min(0.3, postfx?.filmGrain ?? 0.05);
    // vignetteRadius (0-3) maps to the clear-center edge: bigger radius = the
    // vignette reaches further inward. Unset keeps the legacy 0.35 edge.
    gu.uVignetteInner.value =
      postfx?.vignetteRadius != null
        ? Math.min(0.85, Math.max(0.08, 1.0 - postfx.vignetteRadius * 0.5))
        : 0.35;
    gu.uSharpen.value = Math.min(0.6, (postfx?.sharpen ?? 0) * 0.6);
    (gu.uTexel.value as THREE.Vector2).set(1 / Math.max(1, w), 1 / Math.max(1, h));
    // Phrase-driven vignette pulse via uniform (subtle; damped in safe mode)
    const vignettePulse = safeMode ? phrasePulse.current * 0.08 : phrasePulse.current * 0.2;
    gu.uVignette.value =
      phrasePulse.current > 0.1 ? baseVignette + vignettePulse : baseVignette;
    // T-VIZ-24 — kaleidoscope intensity: preset base (postfx.kaleido) modulated
    // by section energy (build vs drop) and the T-VIZ-16 onset envelope, then
    // damped so symmetry blooms in rather than snapping. Fold count is static
    // per preset; only uniforms are touched per frame.
    const kaleido = postfx?.kaleido;
    const kaleidoBase = kaleido?.intensity ?? 0;
    const section = (lrcSyncRef?.current ?? lrcSync)?.currentSection;
    const sectionGain = getSectionMotionIntensity(section);
    const onsetEnv = audioData.current.onset ?? 0;
    const kaleidoTarget = kaleidoBase * (0.5 + 0.5 * sectionGain) * (0.6 + 0.4 * onsetEnv);
    const uK = fx.kaleido.uniforms;
    uK.uIntensity.value += (kaleidoTarget - uK.uIntensity.value) * 0.08;
    uK.uFold.value = kaleido?.fold ?? 8;
    fx.composer.render();
  }, 1);

  return null;
}

// ─────────────────────────────────────────────────────────────────────────────
// Terrain material — GPU noise displacement + fresnel rim
// ─────────────────────────────────────────────────────────────────────────────

export interface TerrainMaterialOpts {
  colorA?: string; // valley color
  colorB?: string; // peak color
  rim?: string; // fresnel rim color
  opacity?: number;
  displace?: number; // base displacement amplitude
  freq1?: number; // large noise frequency
  freq2?: number; // detail noise frequency
  speed?: number; // noise evolution speed
  ripple?: number; // radial ripple strength
}

export function makeTerrainMaterial(opts: TerrainMaterialOpts = {}): THREE.ShaderMaterial {
  const o = {
    colorA: "#0b1530",
    colorB: "#7dd3fc",
    rim: "#c4b5fd",
    opacity: 1,
    displace: 1.1,
    freq1: 0.55,
    freq2: 1.8,
    speed: 0.6,
    ripple: 0.35,
    ...opts,
  };
  return new THREE.ShaderMaterial({
    transparent: o.opacity < 1,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uBass: { value: 0 },
      uMid: { value: 0 },
      uTreble: { value: 0 },
      uEnergy: { value: 0.5 },
      uGlow: { value: 0.5 },
      uColorA: { value: new THREE.Color(o.colorA) },
      uColorB: { value: new THREE.Color(o.colorB) },
      uRim: { value: new THREE.Color(o.rim) },
      // Palette tint: callers (aurora/ocean energy hue, section color) lerp the
      // shaded terrain toward uTint by uTintMix. White + 0 = no-op default.
      uTint: { value: new THREE.Color("#ffffff") },
      uTintMix: { value: 0 },
      uOpacity: { value: o.opacity },
      uDisplace: { value: o.displace },
      uFreq1: { value: o.freq1 },
      uFreq2: { value: o.freq2 },
      uSpeed: { value: o.speed },
      uRipple: { value: o.ripple },
    },
    vertexShader: /* glsl */ `
      uniform float uTime, uBass, uMid, uTreble, uEnergy, uDisplace, uFreq1, uFreq2, uSpeed, uRipple;
      varying float vH;
      varying vec3 vN;
      varying vec3 vView;
      ${SIMPLEX_NOISE_GLSL}
      float height(vec2 p, float t){
        float n1 = snoise(vec3(p * uFreq1, t * uSpeed));
        float n2 = snoise(vec3(p * uFreq2 + 13.7, t * uSpeed * 1.6));
        float ripple = sin(length(p) * 2.2 - t * 2.4) * uRipple;
        return n1 * (0.35 + uBass * uDisplace * 0.8) + n2 * (0.12 + uMid * 0.5) * 0.5 + ripple * (0.15 + uTreble * 0.6);
      }
      void main(){
        vec3 p = position;
        float t = uTime + uEnergy * 2.0;
        float h = height(p.xy, t);
        float e = 0.12;
        float hx = height(p.xy + vec2(e, 0.0), t);
        float hy = height(p.xy + vec2(0.0, e), t);
        p.z += h;
        vH = h;
        vec3 n = normalize(vec3(-(hx - h) / e, -(hy - h) / e, 1.0));
        vN = normalize(normalMatrix * n);
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        vView = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform vec3 uColorA, uColorB, uRim, uTint;
      uniform float uOpacity, uGlow, uBass, uTintMix;
      varying float vH;
      varying vec3 vN;
      varying vec3 vView;
      void main(){
        float m = smoothstep(-1.2, 1.4, vH);
        vec3 col = mix(uColorA, uColorB, m);
        // Energy/section tint applied to the base gradient only — the fresnel
        // rim below keeps its own accent color.
        col = mix(col, uTint, uTintMix);
        float fres = pow(1.0 - abs(dot(normalize(vN), normalize(vView))), 2.4);
        col += uRim * fres * (0.35 + uGlow * 0.7 + uBass * 0.35);
        col *= 0.8 + uGlow * 0.35;
        // Filmic soft rolloff — keeps peaks inside bloom's sweet spot
        col = col / (1.0 + 0.28 * col);
        gl_FragColor = vec4(col, uOpacity);
      }
    `,
  });
}

/** Optional palette tint for the terrain material (energy hue / section color). */
export interface TerrainTint {
  color: THREE.Color;
  /** 0 = off, 1 = fully replaced by `color`. ~0.3-0.45 reads as a hue shift. */
  mix: number;
}

/** Per-frame uniform update helper for terrain materials. */
export function updateTerrainMaterial(
  mat: THREE.ShaderMaterial,
  t: number,
  audio: { bass: number; mid: number; treble: number; energy?: number },
  glow: number,
  tint?: TerrainTint,
) {
  const u = mat.uniforms;
  u.uTime.value = t;
  u.uBass.value = audio.bass;
  u.uMid.value = audio.mid;
  u.uTreble.value = audio.treble;
  u.uEnergy.value = audio.energy ?? 0.5;
  u.uGlow.value = glow;
  if (tint) {
    (u.uTint.value as THREE.Color).copy(tint.color);
    u.uTintMix.value = tint.mix;
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// WebGPU terrain — MeshStandardMaterial fallback (no vertex displacement)
// ─────────────────────────────────────────────────────────────────────────────

/** WebGPU-safe terrain material (MeshStandardMaterial, no vertex displacement). */
export function makeTerrainMaterialWebGPU(
  opts: TerrainMaterialOpts = {},
): THREE.MeshStandardMaterial {
  const o = {
    colorA: "#0b1530",
    colorB: "#7dd3fc",
    rim: "#c4b5fd",
    opacity: 1,
    displace: 1.1,
    freq1: 0.55,
    freq2: 1.8,
    speed: 0.6,
    ripple: 0.35,
    ...opts,
  };
  return new THREE.MeshStandardMaterial({
    color: new THREE.Color(o.colorA),
    emissive: new THREE.Color(o.colorB),
    emissiveIntensity: 0.5,
    transparent: o.opacity < 1,
    opacity: o.opacity,
    side: THREE.DoubleSide,
    roughness: 0.4,
    metalness: 0.3,
  });
}

/** Per-frame update for WebGPU terrain material (JS-driven audio reactivity). */
export function updateTerrainMaterialWebGPU(
  mat: THREE.MeshStandardMaterial,
  audio: { bass: number; mid: number; treble: number; energy?: number },
  glow: number,
) {
  mat.emissiveIntensity = 0.4 + audio.bass * 1.5 + glow * 0.5;
  mat.roughness = Math.max(0.1, 0.4 - audio.bass * 0.3);
  mat.metalness = Math.min(1, 0.3 + audio.mid * 0.5);
}

// ─────────────────────────────────────────────────────────────────────────────
// Streak material — velocity-stretched additive particles
// ─────────────────────────────────────────────────────────────────────────────

/** Adds an `aVel` (vec3) attribute used by makeStreakMaterial for motion stretch. */
export function applyStreakVelocity(
  geom: THREE.BufferGeometry,
  getVel: (i: number, x: number, y: number, z: number) => [number, number, number],
  n: number,
) {
  // getAttribute can return undefined at runtime for a missing attribute.
  const existingVel = geom.getAttribute("aVel") as
    | THREE.BufferAttribute
    | THREE.InterleavedBufferAttribute
    | undefined;
  if (!existingVel) {
    const pos = geom.getAttribute("position").array as Float32Array;
    const vel = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const [vx, vy, vz] = getVel(i, pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]);
      vel[i * 3] = vx;
      vel[i * 3 + 1] = vy;
      vel[i * 3 + 2] = vz;
    }
    geom.setAttribute("aVel", new THREE.BufferAttribute(vel, 3));
  }
}

export interface StreakMaterialOpts {
  size?: number;
  stretch?: number;
  opacity?: number;
}

export function makeStreakMaterial(opts: StreakMaterialOpts = {}): THREE.ShaderMaterial {
  const { size = 42, stretch = 2.6, opacity = 0.85 } = opts;
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    vertexColors: true,
    uniforms: {
      uSize: { value: size },
      uStretch: { value: stretch },
      uOpacity: { value: opacity },
      uBass: { value: 0 },
      uTreble: { value: 0 },
      uPixelRatio: { value: Math.min(window.devicePixelRatio || 1, 2) },
      uAspect: { value: 16 / 9 },
    },
    vertexShader: /* glsl */ `
      attribute vec3 aVel;
      uniform float uSize, uBass, uPixelRatio, uAspect;
      varying vec3 vColor;
      varying vec2 vDir;
      varying float vSpeed;
      void main(){
        vColor = color;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vec4 clip = projectionMatrix * mv;
        vec4 clipPrev = projectionMatrix * (modelViewMatrix * vec4(position - aVel * 0.08, 1.0));
        vec2 ndc = clip.xy / max(0.0001, clip.w);
        vec2 ndcPrev = clipPrev.xy / max(0.0001, clipPrev.w);
        vec2 delta = ndc - ndcPrev;
        delta.x *= uAspect;
        vSpeed = clamp(length(delta) * 24.0, 0.0, 1.0);
        vDir = length(delta) > 0.00001 ? normalize(delta) : vec2(1.0, 0.0);
        float ps = uSize * uPixelRatio * (1.0 + uBass * 1.2) / max(0.5, -mv.z);
        // Clamp so particles passing near the camera don't blow up into
        // huge blurry quads (the classic gl_PointSize failure mode).
        gl_PointSize = min(ps, uPixelRatio * 80.0);
        gl_Position = clip;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uStretch, uOpacity, uTreble;
      varying vec3 vColor;
      varying vec2 vDir;
      varying float vSpeed;
      void main(){
        vec2 pc = gl_PointCoord * 2.0 - 1.0;
        vec2 d = vDir;
        mat2 R = mat2(d.x, d.y, -d.y, d.x);
        vec2 q = R * pc;
        q.x /= (1.0 + vSpeed * uStretch);
        float r2 = dot(q, q);
        if (r2 > 1.0) discard;
        float a = exp(-r2 * 3.2) * uOpacity * (0.65 + vSpeed * 0.6 + uTreble * 0.25);
        gl_FragColor = vec4(vColor * (0.75 + vSpeed * 0.8), a);
      }
    `,
  });
}

// ─────────────────────────────────────────────────────────────────────────────
// TSL Terrain material — WebGPU-native with vertex displacement (r185)
// ─────────────────────────────────────────────────────────────────────────────

export interface TSLTerrainMaterialOpts {
  colorA?: string;
  colorB?: string;
  rim?: string;
  opacity?: number;
  displace?: number;
  freq1?: number;
  freq2?: number;
  speed?: number;
  ripple?: number;
}

export function makeTerrainMaterialTSL(opts: TSLTerrainMaterialOpts = {}): TerrainTSLMaterial {
  const o = {
    colorA: "#0b1530",
    colorB: "#7dd3fc",
    rim: "#c4b5fd",
    opacity: 1,
    displace: 1.1,
    freq1: 0.55,
    freq2: 1.8,
    speed: 0.6,
    ripple: 0.35,
    ...opts,
  };

  const uTime = uniform(0);
  const uBass = uniform(0);
  const uMid = uniform(0);
  const uTreble = uniform(0);
  const uEnergy = uniform(0.5);
  const uGlow = uniform(0.5);
  const uColorA = uniform(new THREE.Color(o.colorA));
  const uColorB = uniform(new THREE.Color(o.colorB));
  const uRim = uniform(new THREE.Color(o.rim));
  // Palette tint — same contract as the GLSL path: white + mix 0 = no-op.
  const uTint = uniform(new THREE.Color("#ffffff"));
  const uTintMix = uniform(0);
  const uDisplace = uniform(o.displace);
  const uFreq1 = uniform(o.freq1);
  const uFreq2 = uniform(o.freq2);
  const uSpeed = uniform(o.speed);
  const uRipple = uniform(o.ripple);

  const heightFn = Fn(([p, t]: [Node<"vec2">, Node<"float">]) => {
    const n1 = triNoise3D(vec3(p.x.mul(uFreq1), p.y.mul(uFreq1), float(0)), uSpeed, t);
    const n2 = triNoise3D(
      vec3(p.x.mul(uFreq2).add(13.7), p.y.mul(uFreq2), float(0)),
      uSpeed,
      t,
    );
    // NOTE: `Math.sin` runs at graph-build time on the node (pre-existing
    // behavior — preserved verbatim); the cast only satisfies the `number`
    // signature, it does not change the emitted graph.
    const ripple = float(Math.sin(p.length().mul(2.2).sub(t.mul(2.4)) as unknown as number)).mul(
      uRipple,
    );
    return n1
      .mul(float(0.35).add(uBass.mul(uDisplace).mul(0.8)))
      .add(n2.mul(float(0.12).add(uMid.mul(0.5))).mul(0.5))
      .add(ripple.mul(float(0.15).add(uTreble.mul(0.6))));
  });

  const material = new THREE.MeshStandardMaterial({
    transparent: o.opacity < 1,
    side: THREE.DoubleSide,
  });

  material.positionNode = Fn(() => {
    const p = positionLocal;
    const t = uTime.add(uEnergy.mul(2.0));
    const h = heightFn(p.xy, t);
    return vec3(p.x, p.y, p.z.add(h));
  })();

  material.normalNode = Fn(() => {
    const p = positionLocal;
    const t = uTime.add(uEnergy.mul(2.0));
    const h = heightFn(p.xy, t);
    const eps = float(0.01);
    const hx = heightFn(vec2(p.x.add(eps), p.y), t);
    const hy = heightFn(vec2(p.x, p.y.add(eps)), t);
    return vec3(h.sub(hx).div(eps), h.sub(hy).div(eps), 1.0).normalize();
  })();

  material.colorNode = Fn(() => {
    const p = positionLocal;
    const t = uTime.add(uEnergy.mul(2.0));
    const h = heightFn(p.xy, t);

    let col: Node<"vec4"> = (uColorA as unknown as TSLColorMixNode).mix(
      uColorB,
      h.add(1.2).div(2.6).clamp(0, 1),
    );

    // Energy/section tint on the base gradient only — the fresnel rim below
    // keeps its own accent color (mirrors the GLSL `mix(col, uTint, uTintMix)`).
    col = col
      .mul(float(1).sub(uTintMix))
      .add(vec4(uTint, float(1)).mul(uTintMix));

    const fres = float(1.0)
      .sub(normalWorld.normalize().dot(cameraPosition.sub(positionWorld).normalize()).abs())
      .pow(2.4);
    col = col.add(uRim.mul(fres).mul(float(0.35).add(uGlow.mul(0.7)).add(uBass.mul(0.35))));
    col = col.mul(float(0.8).add(uGlow.mul(0.35)));

    // Filmic soft rolloff
    col = col.div(float(1.0).add(float(0.28).mul(col)));
    return col;
  })();

  material.userData = {
    ...material.userData,
    uniforms: {
      uTime,
      uBass,
      uMid,
      uTreble,
      uEnergy,
      uGlow,
      uColorA,
      uColorB,
      uRim,
      uTint,
      uTintMix,
      uDisplace,
      uFreq1,
      uFreq2,
      uSpeed,
      uRipple,
    },
  };

  return material;
}

export function updateTerrainMaterialTSL(
  mat: TerrainTSLMaterial,
  t: number,
  audio: { bass: number; mid: number; treble: number; energy?: number },
  glow: number,
  tint?: TerrainTint,
) {
  const u = tslUniforms(mat) as TerrainTSLUniforms | undefined;
  if (!u) return;
  u.uTime.value = t;
  u.uBass.value = audio.bass;
  u.uMid.value = audio.mid;
  u.uTreble.value = audio.treble;
  u.uEnergy.value = audio.energy ?? 0.5;
  u.uGlow.value = glow;
  if (tint) {
    u.uTint.value.copy(tint.color);
    u.uTintMix.value = tint.mix;
  }
}

export interface AudioReactiveMaterialOpts {
  color?: string;
  emissive?: string;
  opacity?: number;
  roughness?: number;
  metalness?: number;
}

export function makeAudioReactiveMaterialTSL(
  opts: AudioReactiveMaterialOpts = {},
): AudioReactiveTSLMaterial {
  const o = {
    color: "#6366f1",
    emissive: "#4338ca",
    opacity: 1,
    roughness: 0.35,
    metalness: 0.6,
    ...opts,
  };

  const uBass = uniform(0);
  const uMid = uniform(0);
  const uTreble = uniform(0);
  const uEnergy = uniform(0.5);
  const uGlow = uniform(0.5);
  const uColor = uniform(new THREE.Color(o.color));
  const uEmissive = uniform(new THREE.Color(o.emissive));
  const uOpacity = uniform(o.opacity);
  const uRoughness = uniform(o.roughness);
  const uMetalness = uniform(o.metalness);

  const material = new THREE.MeshStandardMaterial({
    transparent: o.opacity < 1,
    roughness: o.roughness,
    metalness: o.metalness,
    side: THREE.DoubleSide,
  });

  material.colorNode = Fn(() => {
    const audioTint = float(0.15).add(uBass.mul(0.35)).add(uMid.mul(0.2));
    return uColor.mul(float(1.0).add(audioTint));
  })();

  material.emissiveNode = Fn(() => {
    const intensity = float(0.4)
      .add(uBass.mul(1.8))
      .add(uMid.mul(0.6))
      .add(uTreble.mul(0.4))
      .add(uGlow.mul(0.5));
    return uEmissive.mul(intensity);
  })();

  material.opacityNode = Fn(() => {
    return float(o.opacity).sub(uBass.mul(0.15)).clamp(0.05, 1.0);
  })();

  material.userData = {
    ...material.userData,
    uniforms: {
      uBass,
      uMid,
      uTreble,
      uEnergy,
      uGlow,
      uColor,
      uEmissive,
      uOpacity,
      uRoughness,
      uMetalness,
    },
  };

  return material;
}

export function updateAudioReactiveMaterialTSL(
  mat: AudioReactiveTSLMaterial,
  audio: { bass: number; mid: number; treble: number; energy?: number },
  glow: number,
) {
  const u = tslUniforms(mat) as AudioReactiveTSLUniforms | undefined;
  if (!u) return;
  u.uBass.value = audio.bass;
  u.uMid.value = audio.mid;
  u.uTreble.value = audio.treble;
  u.uEnergy.value = audio.energy ?? 0.5;
  u.uGlow.value = glow;
}

// ─────────────────────────────────────────────────────────────────────────────
// TSL Particle streak material — WebGPU-native point sprites with velocity
// stretch and audio-reactive size/color (r185).
// ─────────────────────────────────────────────────────────────────────────────

export interface StreakMaterialOpts {
  size?: number;
  stretch?: number;
  opacity?: number;
}

export function makeStreakMaterialTSL(opts: StreakMaterialOpts = {}): StreakTSLMaterial {
  const { size = 42, stretch = 2.6, opacity = 0.85 } = opts;

  const uBass = uniform(0);
  const uTreble = uniform(0);
  const uStretchLocal = uniform(stretch);
  const uOpacity = uniform(opacity);
  const uPixelRatio = uniform(Math.min(window.devicePixelRatio || 1, 2));

  const material = new THREE.PointsMaterial({
    size,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    vertexColors: true,
    sizeAttenuation: true,
  });

  material.sizeNode = float(size)
    .mul(float(1).add(uBass.mul(1.2)))
    .div(uPixelRatio);

  material.colorNode = Fn(() => {
    const pointUV = uv().sub(0.5).mul(2.0);
    const vel = attribute("aVel", "vec3");
    const speed = vel.length();
    const velDir = vel.normalize();
    const stretchAmt = float(1).add(speed.mul(uStretchLocal));
    const along = pointUV.dot(velDir.xy);
    const perp = pointUV.sub(velDir.xy.mul(along));
    const finalOffset = perp.add(velDir.xy.mul(along.mul(stretchAmt)));
    const r2 = finalOffset.dot(finalOffset);
    // `Math.exp` runs at graph-build time on the node (pre-existing behavior —
    // preserved verbatim); the cast only satisfies the `number` signature.
    const alpha = float(Math.exp(-(r2.mul(3.2) as unknown as number)))
      .mul(uOpacity)
      .mul(float(0.65).add(speed.mul(0.6)).add(uTreble.mul(0.25)));
    const vColor = attribute("color", "vec3");
    return vec4(vColor.mul(float(0.75).add(speed.mul(0.8))), alpha);
  })();

  material.userData = {
    ...material.userData,
    uniforms: { uBass, uTreble, uStretchLocal, uOpacity, uPixelRatio },
  };

  return material;
}

export function updateStreakMaterialTSL(
  mat: StreakTSLMaterial,
  audio: { bass: number; mid: number; treble: number; energy?: number },
) {
  const u = tslUniforms(mat) as StreakTSLUniforms | undefined;
  if (!u) return;
  u.uBass.value = audio.bass;
  u.uTreble.value = audio.treble;
}
