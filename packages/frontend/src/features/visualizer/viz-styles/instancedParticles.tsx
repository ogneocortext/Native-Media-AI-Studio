import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { VizProps } from "./types";
import { getParticleTex } from "./textures";
import { useDisposeOnUnmount, getStemEnergy } from "./helpers";
import { createSeededRandom } from "../../../shared/seededRandom";

// =============================================================================
// Instanced quad particle system — replaces THREE.Points with real quads.
//
// Uses InstancedBufferGeometry + ShaderMaterial so particles:
//  - Are actual triangles (not gl_PointSize sprites)
//  - Billboard toward the camera each frame (in vertex shader)
//  - Support per-instance color, size, phase, and velocity stretch
//  - Work under both WebGL and WebGPU renderers (GLSL transpiles to WGSL)
// =============================================================================

const QUAD_VERTS = new Float32Array([-0.5, -0.5, 0, 0.5, -0.5, 0, -0.5, 0.5, 0, 0.5, 0.5, 0]);
const QUAD_INDEX = new Uint16Array([0, 1, 2, 2, 1, 3]);

interface ParticleState {
  positions: Float32Array;
  baseSizes: Float32Array;
  phases: Float32Array;
  velocities: Float32Array;
  colors: Float32Array;
  /** Seeded PRNG shared by spawn + respawn so remounts are deterministic. */
  rng: () => number;
}

export interface InstancedParticlesOpts {
  count?: number;
  baseSize?: number;
  spread?: number;
  /** base color hue (0-1) for random variation */
  hueBase?: number;
  hueRange?: number;
  /** velocity stretch factor */
  stretch?: number;
  /**
   * Beat envelope (0-1) written by the parent each frame — drives the
   * beat-quantized size thump in the vertex shader. A ref, not a number,
   * so per-frame updates never re-render.
   */
  beatRef?: { current: number };
  /**
   * Upward rise per frame (default 0). A beat-scaled surge plus a small
   * constant drift, so a particle field reads as rising (Inferno embers)
   * instead of lateral wander. A static tuning constant, not a per-frame
   * channel. Defaults to 0 — other scenes are unaffected.
   */
  rise?: number;
  /**
   * Palette tint written by the parent each frame — multiplies the
   * per-instance colors in the vertex shader so the field joins the
   * frame's energy/section palette instead of sitting on its build-time
   * hues. A ref, not a value, so per-frame updates never re-render.
   * Defaults to white (identity) when the parent passes nothing.
   */
  tintRef?: { current: THREE.Color };
}

export function InstancedParticles({
  audioData,
  sceneFrozen,
  prefersReducedMotion,
  stems,
  audioElapsedRef,
  count = 2000,
  spread = 5,
  baseSize = 0.4,
  hueBase = 0.6,
  hueRange = 0.25,
  stretch = 2.5,
  beatRef,
  tintRef,
  rise = 0,
}: VizProps & InstancedParticlesOpts) {
  const meshRef = useRef<THREE.Mesh>(null);
  const stemEnergyRef = useRef({ vocals: 0, drums: 0, bass: 0, other: 0 });

  // TODO: isWebGPU branch for TSL streak material (currently GLSL transpiles to WGSL)
  // const { gl } = useThree();
  // const isWebGPU = (gl as any)?.isWebGPURenderer === true;

  const state = useMemo<ParticleState>(() => {
    // Seeded PRNG (not Math.random): a remount must reproduce the same field —
    // export/screenshot determinism and snapshot tests depend on it. The same
    // stream continues into the per-frame respawn below.
    const rng = createSeededRandom((Math.floor(hueBase * 10000) ^ count) >>> 0);
    const pos = new Float32Array(count * 3);
    const sizes = new Float32Array(count);
    const phases = new Float32Array(count);
    const vels = new Float32Array(count * 3);
    const cols = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const r = 0.5 + rng() * spread;
      const theta = rng() * Math.PI * 2;
      const phi = Math.acos(2 * rng() - 1);
      pos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      pos[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
      pos[i * 3 + 2] = r * Math.cos(phi);
      sizes[i] = baseSize * (1 + rng() * 2.5);
      phases[i] = rng() * Math.PI * 2;
      vels[i * 3] = (rng() - 0.5) * 0.02;
      vels[i * 3 + 1] = (rng() - 0.5) * 0.02;
      vels[i * 3 + 2] = (rng() - 0.5) * 0.02;
      const c = new THREE.Color().setHSL(
        hueBase + rng() * hueRange,
        0.8 + rng() * 0.2,
        0.4 + rng() * 0.3,
      );
      cols[i * 3] = c.r;
      cols[i * 3 + 1] = c.g;
      cols[i * 3 + 2] = c.b;
    }
    return { positions: pos, baseSizes: sizes, phases, velocities: vels, colors: cols, rng };
  }, [count, spread, baseSize, hueBase, hueRange]);

  const geometry = useMemo(() => {
    const geo = new THREE.InstancedBufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(QUAD_VERTS, 3));
    geo.setIndex(new THREE.BufferAttribute(QUAD_INDEX, 1));
    geo.setAttribute("instancePosition", new THREE.InstancedBufferAttribute(state.positions, 3));
    geo.setAttribute("instanceSize", new THREE.InstancedBufferAttribute(state.baseSizes, 1));
    geo.setAttribute("instanceColor", new THREE.InstancedBufferAttribute(state.colors, 3));
    geo.setAttribute("instancePhase", new THREE.InstancedBufferAttribute(state.phases, 1));
    geo.setAttribute("instanceVelocity", new THREE.InstancedBufferAttribute(state.velocities, 3));
    geo.instanceCount = count;
    return geo;
  }, [state, count]);

  const material = useMemo(
    () =>
      new THREE.ShaderMaterial({
        uniforms: {
          uTexture: { value: getParticleTex() },
          uTime: { value: 0 },
          uBass: { value: 0 },
          uTreble: { value: 0 },
          uBeat: { value: 0 },
          uTint: { value: new THREE.Color("#ffffff") },
          uAlpha: { value: 1.0 },
          uPixelRatio: { value: Math.min(window.devicePixelRatio || 1, 2) },
          uStretch: { value: stretch },
        },
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        vertexShader: /* glsl */ `
          attribute vec3 instancePosition;
          attribute float instanceSize;
          attribute vec3 instanceColor;
          attribute float instancePhase;
          attribute vec3 instanceVelocity;

          // NOTE: viewMatrix is a built-in three uniform — it must NOT be
          // redeclared here (three's shader prefix already declares it, and
          // the duplicate declaration failed the vertex compile, which left
          // every draw through this program invalid: "program not valid").
          uniform float uTime;
          uniform float uBass;
          uniform float uBeat;
          uniform vec3 uTint;
          uniform float uPixelRatio;
          uniform float uStretch;

          varying vec3 vColor;
          varying vec2 vUv;
          varying float vAlpha;

          void main() {
            vColor = instanceColor * uTint;
            vUv = position.xy + 0.5;

            // Audio-reactive size: band energy swells the field, uBeat adds
            // the beat-quantized thump the parents feed from beatSnap.
            float s = instanceSize * (1.0 + uBass * 1.2 + uBeat * 0.9);

            // Billboard in VIEW space: the quad offset must be added after the
            // modelView transform. Building it from world-space camera axes let
            // the LrcViz group's rotation.y shear the quads — they went
            // edge-on/back-facing once per turn and brightness swung from 0.71
            // (face-on, frame-filling wash) to 0.03 (invisible slivers).
            float speed = length(instanceVelocity);
            vec3 velDir = normalize(instanceVelocity + vec3(0.0001));
            vec3 velDirView = normalize((modelViewMatrix * vec4(velDir, 0.0)).xyz + vec3(0.0001));
            vec3 stretchDir = normalize(mix(vec3(1.0, 0.0, 0.0), velDirView, 0.5) + vec3(0.0001));
            float stretchAmt = 1.0 + speed * uStretch;

            vec2 corner = position.xy;
            float along = dot(corner, stretchDir.xy);
            vec2 perp = corner - along * stretchDir.xy;
            vec2 finalOffset = perp + along * stretchDir.xy * stretchAmt;

            vec4 mvPosition = modelViewMatrix * vec4(instancePosition, 1.0);
            mvPosition.xy += finalOffset * s;
            gl_Position = projectionMatrix * mvPosition;

            // Distance attenuation: fade far particles out, and near ones too —
            // a close quad at full alpha fills the frame (additive white-out).
            float dist = length(mvPosition.xyz);
            vAlpha = (1.0 - smoothstep(2.0, 14.0, dist)) * smoothstep(1.0, 3.0, dist);
          }
        `,
        fragmentShader: /* glsl */ `
          uniform sampler2D uTexture;
          uniform float uTime;
          uniform float uAlpha;
          varying vec3 vColor;
          varying vec2 vUv;
          varying float vAlpha;

          void main() {
            vec4 tex = texture(uTexture, vUv);
            float a = tex.a * vAlpha * uAlpha;
            if (a < 0.01) discard;
            gl_FragColor = vec4(vColor * tex.rgb, a);
          }
        `,
      }),
    [stretch],
  );

  // Geometry + material are created here and handed to R3F as props, so R3F
  // will not dispose them (it only disposes JSX-created objects). The shared
  // particle texture is module-scoped and deliberately left alone.
  useDisposeOnUnmount(geometry, material);

  useFrame((state3f) => {
    if (!meshRef.current || sceneFrozen) return;
    const t = state3f.clock.elapsedTime;
    const { bass, mid, treble, energy } = audioData.current;
    const speedMul = prefersReducedMotion ? 0.35 : 1;

    getStemEnergy(stems, audioElapsedRef?.current ?? 0, stemEnergyRef.current);

    // Drive the shader uniform: the vertex shader sizes quads with
    // instanceSize * (1 + uBass * 1.2), but nothing ever wrote uBass — the
    // reactive particle size was dead (the uniform stayed 0 forever).
    material.uniforms.uBass.value = bass + stemEnergyRef.current.bass * 0.3;
    // Beat thump channel — parents pass their beatSnap/beatPulse ref.
    material.uniforms.uBeat.value = beatRef?.current ?? 0;
    // Palette tint — parents that pass a tintRef recolor the field toward
    // the frame hue each frame; without one the tint stays white (identity).
    if (tintRef) (material.uniforms.uTint.value as THREE.Color).copy(tintRef.current);

    const posAttr = geometry.getAttribute("instancePosition") as THREE.InstancedBufferAttribute;
    const posArr = posAttr.array as Float32Array;
    const phaseArr = state.phases;
    const velArr = state.velocities;

    for (let i = 0; i < count; i++) {
      const idx = i * 3;
      const phase = phaseArr[i];

      const drift =
        Math.sin(t * 2 + phase) * treble * 0.3 +
        Math.cos(t * 1.5 + phase) * mid * 0.2 +
        Math.sin(t * 3 + phase) * bass * 0.15 +
        stemEnergyRef.current.vocals * 0.1;
      posArr[idx] +=
        velArr[idx] * (1 + energy * 2) * speedMul +
        drift * 0.02 +
        stemEnergyRef.current.drums * 0.01;
      posArr[idx + 1] +=
        velArr[idx + 1] * (1 + energy * 2) * speedMul +
        drift * 0.03 +
        stemEnergyRef.current.bass * 0.01;
      // Rising embers (Inferno): beat-scaled upward surge plus a small
      // constant upward drift, so the field reads as rising fire rather
      // than lateral wander. Defaults to 0 — other scenes are unaffected.
      posArr[idx + 1] += (beatRef?.current ?? 0) * rise * speedMul + rise * 0.3 * speedMul;
      posArr[idx + 2] +=
        velArr[idx + 2] * (1 + energy * 2) * speedMul +
        drift * 0.02 +
        stemEnergyRef.current.other * 0.01;

      const dist = Math.sqrt(posArr[idx] ** 2 + posArr[idx + 1] ** 2 + posArr[idx + 2] ** 2);
      if (dist > spread * 1.2) {
        // Respawn on the same seeded stream as the initial fill — a
        // Math.random here made every remount a different field.
        const rng = state.rng;
        const r = 0.5 + rng() * spread;
        const theta = rng() * Math.PI * 2;
        const phi = Math.acos(2 * rng() - 1);
        posArr[idx] = r * Math.sin(phi) * Math.cos(theta);
        posArr[idx + 1] = r * Math.sin(phi) * Math.sin(theta);
        posArr[idx + 2] = r * Math.cos(phi);
      }

      // Audio size is applied in shader via instanceSize * (1 + uBass * 1.2)
      // No JS-side size update needed
    }

    posAttr.needsUpdate = true;
  });

  return <mesh geometry={geometry} material={material} frustumCulled={false} />;
}
