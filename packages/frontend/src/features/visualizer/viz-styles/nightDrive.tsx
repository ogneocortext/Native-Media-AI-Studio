import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { VizProps } from "./types";
import { useDisposeOnUnmount } from "./helpers";
import { beatSnap } from "./vizMotion";

// =============================================================================
// NIGHT DRIVE (T-VIZ-63) — the flagship world of the 3D overhaul.
//
// One designed place instead of a floating object: an indigo highway at
// night, driven toward a striped sunset sun that IS the spectrum — its halo
// rings swell with the bands, its core burns past 1.0 so the threshold-first
// bloom (T-VIZ-62) catches it and nothing else. Reflective road with a
// scrolling grid on both shoulders, wireframe-lit ridge silhouettes, light
// poles and a gantry streaming past. The world scrolls; the camera stays.
//
// Idioms follow TerrainFlyover (T-VIZ-23): scroll phase integrates from the
// AUDIO clock (pause freezes the drive, seeks don't teleport it), spectrum
// comes from the 24 resampled perceptual bands, and every reactive value
// passes through an attack/release follower so motion feels musical —
// fast attack, slow release (overhaul research, 2026-12-05).
//
// Palette discipline (measured synthwave): indigo carries the frame, the
// sunset gradient is energy only, cyan appears nowhere, white only in the
// road's centre dashes at low intensity.
// =============================================================================

const BAND_COUNT = 24;
const POLE_SPACING = 19;
const POLES_PER_SIDE = 13;
const SPAN = POLE_SPACING * POLES_PER_SIDE; // 247 world units per wrap cycle
const ROAD_Y = -3.4;

const SUNSET_LOW = new THREE.Color("#ff2e7e"); // magenta (sunset-1)
const SUNSET_HIGH = new THREE.Color("#ff9e45"); // amber (sunset-2)

// Attack/release follower — the mapping craft from the overhaul research:
// values jump toward a hit quickly and fall back slowly, like real light.
function follow(cur: number, target: number, dt: number): number {
  const lambda = target > cur ? 20 : 5;
  return cur + (target - cur) * (1 - Math.exp(-lambda * dt));
}

// Deterministic 1D value noise for the ridge silhouettes.
function ridgeHeight(x: number, seed: number): number {
  const xi = Math.floor(x);
  const xf = x - xi;
  const h = (n: number) => {
    const s = Math.sin(n * 127.1 + seed * 311.7) * 43758.5453;
    return s - Math.floor(s);
  };
  const u = xf * xf * (3 - 2 * xf);
  return h(xi) * (1 - u) + h(xi + 1) * u;
}

function buildRidge(
  seed: number,
  amp: number,
  z: number,
  color: string,
  lineOpacity: number,
): { mesh: THREE.Mesh; line: THREE.Line } {
  const xs: number[] = [];
  for (let x = -190; x <= 190; x += 5) xs.push(x);
  const positions: number[] = [];
  const top: number[] = [];
  for (let i = 0; i < xs.length - 1; i++) {
    const x0 = xs[i];
    const x1 = xs[i + 1];
    const y0 = ROAD_Y + 1.2 + (ridgeHeight(x0 * 0.02, seed) * 0.7 + ridgeHeight(x0 * 0.11, seed + 9) * 0.3) * amp;
    const y1 = ROAD_Y + 1.2 + (ridgeHeight(x1 * 0.02, seed) * 0.7 + ridgeHeight(x1 * 0.11, seed + 9) * 0.3) * amp;
    // Two triangles per segment: (x0, base)-(x1, base)-(x1, y1) / (x0, base)-(x1, y1)-(x0, y0)
    positions.push(x0, ROAD_Y, z, x1, ROAD_Y, z, x1, y1, z, x0, ROAD_Y, z, x1, y1, z, x0, y0, z);
    if (i === 0) top.push(x0, y0, z);
    top.push(x1, y1, z);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  const mesh = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color }));
  const lg = new THREE.BufferGeometry();
  lg.setAttribute("position", new THREE.Float32BufferAttribute(top, 3));
  const line = new THREE.Line(
    lg,
    new THREE.LineBasicMaterial({ color: "#ff2e7e", transparent: true, opacity: lineOpacity }),
  );
  return { mesh, line };
}

const SKY_VERT = /* glsl */ `
  varying vec3 vDir;
  void main(){
    vDir = position;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    gl_Position = projectionMatrix * mv;
  }
`;

const SKY_FRAG = /* glsl */ `
  uniform float uTime;
  uniform float uTreble;
  uniform vec3 uSunDir;
  varying vec3 vDir;

  float hash(vec3 p){ return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }

  void main(){
    vec3 dir = normalize(vDir);
    float h = clamp(dir.y, -1.0, 1.0);
    vec3 col = mix(vec3(0.055, 0.07, 0.17), vec3(0.008, 0.01, 0.035), smoothstep(-0.02, 0.55, h));
    col = mix(vec3(0.012, 0.014, 0.05), col, smoothstep(-0.25, 0.0, h));
    // Warm breath around the sun's position on the horizon.
    float s = max(dot(dir, normalize(uSunDir)), 0.0);
    col += vec3(1.0, 0.24, 0.45) * pow(s, 6.0) * 0.16;
    col += vec3(1.0, 0.55, 0.22) * pow(s, 24.0) * 0.22;
    // Stars: hashed cells, treble-fed twinkle, only well above the horizon.
    vec3 cell = floor(dir * 220.0);
    float star = step(0.9975, hash(cell));
    float twinkle = 0.55 + 0.45 * sin(uTime * (1.5 + uTreble * 3.0) + hash(cell + 7.0) * 40.0);
    col += vec3(0.75, 0.8, 1.0) * star * twinkle * (0.25 + uTreble * 0.9) * smoothstep(0.04, 0.3, h);
    gl_FragColor = vec4(col, 1.0);
  }
`;

const SUN_VERT = /* glsl */ `
  varying vec2 vUv;
  void main(){
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const SUN_FRAG = /* glsl */ `
  uniform float uTime;
  uniform float uBass;
  uniform float uOnset;
  uniform float uBands[${BAND_COUNT}];
  varying vec2 vUv;

  void main(){
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    float ang = atan(p.y, p.x);
    vec3 col = vec3(0.0);
    float alpha = 0.0;

    // ── The disc: sunset gradient, amber crown to magenta base, with the
    // classic gap stripes widening toward the bottom and drifting down.
    if (r < 0.36) {
      vec3 disc = mix(vec3(1.0, 0.24, 0.5), vec3(1.0, 0.62, 0.27), smoothstep(-0.36, 0.36, p.y));
      float stripeZone = smoothstep(0.06, -0.3, p.y);
      float stripeFreq = mix(26.0, 9.0, stripeZone);
      float s = fract(p.y * stripeFreq - uTime * 0.07);
      float cut = step(s, stripeZone * 0.45) * stripeZone;
      float burn = min(1.06 + uBass * 0.20 + uOnset * 0.14, 1.28);
      col = disc * burn;
      alpha = 1.0 - cut;
    }

    // ── The halo rings: two segmented spectrum rings. Angle picks the band,
    // the band pushes the ring's radius and brightness — bass swells the
    // inner ring, treble sparks the outer.
    float seg = (ang / 6.2831853 + 0.5) * 48.0;
    int bi = int(mod(seg, 24.0));
    float band = uBands[bi];
    float segEdge = smoothstep(0.0, 0.08, fract(seg)) * smoothstep(1.0, 0.92, fract(seg));
    float ring1 = 1.0 - smoothstep(0.0, 0.035, abs(r - (0.47 + band * 0.13)));
    float ring2 = 1.0 - smoothstep(0.0, 0.028, abs(r - (0.66 + band * 0.09)));
    vec3 ringCol = mix(vec3(1.0, 0.24, 0.5), vec3(1.0, 0.62, 0.27), clamp(p.y + 0.5, 0.0, 1.0));
    float ringGlow = ring1 * (0.35 + band * 1.5) + ring2 * (0.2 + band * 1.0);
    col += ringCol * ringGlow * segEdge * 1.3;
    alpha = max(alpha, clamp(ringGlow * segEdge, 0.0, 1.0));

    if (alpha < 0.003) discard;
    gl_FragColor = vec4(col, alpha);
  }
`;

const GROUND_VERT = /* glsl */ `
  varying vec3 vWorld;
  void main(){
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorld = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const GROUND_FRAG = /* glsl */ `
  uniform float uPhase;
  uniform float uBass;
  varying vec3 vWorld;

  float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float vnoise(vec2 p){
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
  }

  void main(){
    float x = vWorld.x;
    float z = vWorld.z + uPhase;
    float dist = -vWorld.z;
    vec3 col = vec3(0.012, 0.014, 0.045);

    // Grid shoulders: violet lines every 8 units, scrolling with the world.
    vec2 gp = vec2(x, z) / 8.0;
    vec2 gd = abs(fract(gp) - 0.5) * 8.0;
    float gridLine = 1.0 - smoothstep(0.0, 0.09, min(gd.x, gd.y));
    float shoulder = smoothstep(6.8, 8.2, abs(x));
    col += vec3(0.36, 0.14, 0.85) * gridLine * shoulder * 0.5;

    // The road: dark strip, sunset edge lines, amber centre dashes.
    float onRoad = 1.0 - smoothstep(6.9, 7.3, abs(x));
    col = mix(col, vec3(0.008, 0.009, 0.028), onRoad);
    float edge = 1.0 - smoothstep(0.0, 0.14, abs(abs(x) - 6.9));
    col += mix(vec3(1.0, 0.24, 0.5), vec3(1.0, 0.62, 0.27), 0.5) * edge * 1.35;
    float dash = step(abs(x), 0.16) * step(fract(z / 6.0), 0.55);
    col += vec3(1.0, 0.8, 0.55) * dash * 0.5;

    // Sun reflection down the asphalt: a shimmering streak under the sun,
    // swelling with the bass.
    float shimmer = 0.65 + 0.7 * vnoise(vec2(x * 0.6, z * 0.12));
    float streak = exp(-abs(x) / 2.4) * onRoad * shimmer * (0.22 + uBass * 0.65);
    col += mix(vec3(1.0, 0.24, 0.5), vec3(1.0, 0.62, 0.27), 0.45) * streak * 1.5;

    // Distance fog into the indigo void.
    float fog = 1.0 - exp(-max(dist, 0.0) * 0.013);
    col = mix(col, vec3(0.016, 0.02, 0.06), fog);
    gl_FragColor = vec4(col, 1.0);
  }
`;

export function NightDrive({ audioData, audioElapsedRef, sceneFrozen, prefersReducedMotion }: VizProps) {
  const phaseRef = useRef(0);
  const lastElapsedRef = useRef<number | null>(null);
  const bandsRef = useRef(new Float32Array(BAND_COUNT));
  // Temporally smoothed copy the sun shader actually reads — the raw resample
  // lands in bandsRef first, then eases into this one, so the halo rings move
  // like light instead of jittering like a meter.
  const smoothedRef = useRef(new Float32Array(BAND_COUNT));
  const followers = useRef({ bass: 0, mid: 0, treble: 0, energy: 0, onset: 0 });
  const polesRef = useRef<THREE.InstancedMesh>(null);
  const headsRef = useRef<THREE.InstancedMesh>(null);
  const gantryRef = useRef<THREE.Group>(null);
  const lightbarRef = useRef<THREE.Mesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const parts = useMemo(() => {
    // Sky dome
    const skyGeo = new THREE.SphereGeometry(330, 24, 16);
    const skyMat = new THREE.ShaderMaterial({
      vertexShader: SKY_VERT,
      fragmentShader: SKY_FRAG,
      uniforms: {
        uTime: { value: 0 },
        uTreble: { value: 0 },
        uSunDir: { value: new THREE.Vector3(0, 0.06, -1).normalize() },
      },
      side: THREE.BackSide,
      depthWrite: false,
    });
    // Sun + spectrum halo
    const sunGeo = new THREE.PlaneGeometry(96, 96);
    const sunMat = new THREE.ShaderMaterial({
      vertexShader: SUN_VERT,
      fragmentShader: SUN_FRAG,
      uniforms: {
        uTime: { value: 0 },
        uBass: { value: 0 },
        uOnset: { value: 0 },
        uBands: { value: smoothedRef.current },
      },
      transparent: true,
      depthWrite: false,
    });
    // Ground: grid shoulders + road in one shader plane
    const groundGeo = new THREE.PlaneGeometry(520, 420, 1, 1);
    groundGeo.rotateX(-Math.PI / 2);
    groundGeo.translate(0, 0, -100);
    const groundMat = new THREE.ShaderMaterial({
      vertexShader: GROUND_VERT,
      fragmentShader: GROUND_FRAG,
      uniforms: {
        uPhase: { value: 0 },
        uBass: { value: 0 },
      },
    });
    // Ridges: far + near silhouettes with lit crest lines
    const ridgeFar = buildRidge(3, 15, -104, "#131a3d", 0.3);
    const ridgeNear = buildRidge(17, 9, -88, "#0d1330", 0.45);
    // Poles + lamp heads (instanced, one draw each)
    const poleGeo = new THREE.BoxGeometry(0.16, 6.4, 0.16);
    poleGeo.translate(0, 3.2, 0);
    const poleMat = new THREE.MeshBasicMaterial({ color: "#0a0f26" });
    const headGeo = new THREE.SphereGeometry(0.24, 8, 6);
    const headMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(2.2, 1.05, 0.5) });
    // Gantry: posts, crossbar, beat lightbar
    const gantryMat = new THREE.MeshBasicMaterial({ color: "#0a0f26" });
    const postGeo = new THREE.BoxGeometry(0.32, 7.2, 0.32);
    const barGeo = new THREE.BoxGeometry(17.4, 0.5, 0.3);
    const lightGeo = new THREE.BoxGeometry(10.5, 0.34, 0.12);
    return {
      skyGeo, skyMat, sunGeo, sunMat, groundGeo, groundMat,
      ridgeFar, ridgeNear, poleGeo, poleMat, headGeo, headMat,
      gantryMat, postGeo, barGeo, lightGeo,
    };
  }, []);

  useDisposeOnUnmount(
    parts.skyGeo, parts.skyMat, parts.sunGeo, parts.sunMat,
    parts.groundGeo, parts.groundMat,
    parts.ridgeFar.mesh.geometry, parts.ridgeFar.mesh.material as THREE.Material,
    parts.ridgeFar.line.geometry, parts.ridgeFar.line.material as THREE.Material,
    parts.ridgeNear.mesh.geometry, parts.ridgeNear.mesh.material as THREE.Material,
    parts.ridgeNear.line.geometry, parts.ridgeNear.line.material as THREE.Material,
    parts.poleGeo, parts.poleMat, parts.headGeo, parts.headMat,
    parts.gantryMat, parts.postGeo, parts.barGeo, parts.lightGeo,
  );

  useFrame((state, delta) => {
    const d = audioData.current;
    const dt = Math.min(delta, 0.05);
    const speedMul = prefersReducedMotion ? 0.35 : 1;
    const f = followers.current;
    f.bass = follow(f.bass, d.bass, dt);
    f.mid = follow(f.mid, d.mid, dt);
    f.treble = follow(f.treble, d.treble, dt);
    f.energy = follow(f.energy, d.energy, dt);
    f.onset = follow(f.onset, d.onset ?? 0, dt);

    // Audio-clock scroll (TerrainFlyover pattern): pause freezes the drive.
    const elapsed = audioElapsedRef?.current;
    let dClock: number;
    if (elapsed != null) {
      const last = lastElapsedRef.current ?? elapsed;
      dClock = Math.min(Math.max(elapsed - last, 0), 0.1);
      lastElapsedRef.current = elapsed;
    } else {
      lastElapsedRef.current = null;
      dClock = dt;
    }
    if (!sceneFrozen) {
      phaseRef.current += dClock * (7.5 + f.bass * 7 + f.energy * 3) * speedMul;
    }
    const phase = phaseRef.current;

    // Spectrum → 24 bands (TerrainFlyover resample + mixed-signal fallback)
    const bands = bandsRef.current;
    const percept = d.perceptualBands;
    if (percept && percept.length >= 8) {
      for (let i = 0; i < BAND_COUNT; i++) {
        const t = (i / (BAND_COUNT - 1)) * (percept.length - 1);
        const i0 = Math.floor(t);
        const i1 = Math.min(i0 + 1, percept.length - 1);
        const fr = t - i0;
        bands[i] = percept[i0] * (1 - fr) + percept[i1] * fr;
      }
    } else {
      for (let i = 0; i < BAND_COUNT; i++) {
        const t = i / (BAND_COUNT - 1);
        const low = Math.max(0, 1 - t * 1.7);
        const mid = Math.max(0, 1 - Math.abs(t - 0.45) * 2.4);
        const high = t < 0.55 ? 0 : (t - 0.55) / 0.45;
        bands[i] = Math.min(1, d.bass * low * 0.95 + d.mid * mid + d.treble * high * high * 0.95);
      }
    }
    // Ease the raw bands into the smoothed array the sun shader reads.
    const smoothed = smoothedRef.current;
    const ease = 1 - Math.exp(-14 * dt);
    for (let i = 0; i < BAND_COUNT; i++) {
      smoothed[i] += (bands[i] - smoothed[i]) * ease;
    }

    const t = state.clock.elapsedTime;
    parts.skyMat.uniforms.uTime.value = t;
    parts.skyMat.uniforms.uTreble.value = f.treble;
    parts.sunMat.uniforms.uTime.value = t;
    parts.sunMat.uniforms.uBass.value = f.bass;
    parts.sunMat.uniforms.uOnset.value = f.onset;
    parts.groundMat.uniforms.uPhase.value = phase;
    parts.groundMat.uniforms.uBass.value = f.bass;

    // Ridge crest lines breathe with the mids.
    const nearLine = parts.ridgeNear.line.material as THREE.LineBasicMaterial;
    nearLine.opacity = 0.35 + f.mid * 0.45;

    // Poles + heads stream toward the camera and wrap.
    const poles = polesRef.current;
    const heads = headsRef.current;
    if (poles && heads) {
      let idx = 0;
      for (let side = -1; side <= 1; side += 2) {
        for (let i = 0; i < POLES_PER_SIDE; i++) {
          const z = 12 - ((i * POLE_SPACING + phase) % SPAN);
          dummy.position.set(side * 8.6, ROAD_Y, z);
          dummy.rotation.set(0, 0, 0);
          dummy.updateMatrix();
          poles.setMatrixAt(idx, dummy.matrix);
          dummy.position.y = ROAD_Y + 6.55;
          dummy.updateMatrix();
          heads.setMatrixAt(idx, dummy.matrix);
          idx++;
        }
      }
      poles.instanceMatrix.needsUpdate = true;
      heads.instanceMatrix.needsUpdate = true;
    }

    // Gantry rides the same cycle, offset half a span from the pole grid.
    if (gantryRef.current) {
      gantryRef.current.position.z = 12 - ((phase + SPAN / 2) % SPAN);
    }
    // Lightbar: magenta at rest, swinging amber on the beat grid.
    if (lightbarRef.current) {
      const snap = d.beatPhase != null && !prefersReducedMotion ? beatSnap(d.beatPhase) : 0;
      const c = SUNSET_LOW.clone().lerp(SUNSET_HIGH, Math.min(1, snap + f.onset * 0.6));
      (lightbarRef.current.material as THREE.MeshBasicMaterial).color.copy(c).multiplyScalar(2.6);
    }
  });

  return (
    <group>
      <mesh geometry={parts.skyGeo} material={parts.skyMat} renderOrder={-10} frustumCulled={false} />
      <mesh
        geometry={parts.groundGeo}
        material={parts.groundMat}
        position={[0, ROAD_Y, 0]}
        frustumCulled={false}
      />
      <primitive object={parts.ridgeFar.mesh} />
      <primitive object={parts.ridgeFar.line} />
      <primitive object={parts.ridgeNear.mesh} />
      <primitive object={parts.ridgeNear.line} />
      <mesh
        geometry={parts.sunGeo}
        material={parts.sunMat}
        position={[0, 5, -118]}
        renderOrder={-5}
        frustumCulled={false}
      />
      <instancedMesh
        ref={polesRef}
        args={[parts.poleGeo, parts.poleMat, POLES_PER_SIDE * 2]}
        frustumCulled={false}
      />
      <instancedMesh
        ref={headsRef}
        args={[parts.headGeo, parts.headMat, POLES_PER_SIDE * 2]}
        frustumCulled={false}
      />
      <group ref={gantryRef} position={[0, ROAD_Y, -100]}>
        <mesh geometry={parts.postGeo} material={parts.gantryMat} position={[-8.4, 3.6, 0]} />
        <mesh geometry={parts.postGeo} material={parts.gantryMat} position={[8.4, 3.6, 0]} />
        <mesh geometry={parts.barGeo} material={parts.gantryMat} position={[0, 7.1, 0]} />
        <mesh ref={lightbarRef} geometry={parts.lightGeo} position={[0, 6.7, 0.22]}>
          <meshBasicMaterial color="#ff2e7e" />
        </mesh>
      </group>
    </group>
  );
}
