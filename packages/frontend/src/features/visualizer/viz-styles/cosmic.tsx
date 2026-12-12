import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import * as THREE from "three";
import type { VizProps } from "./types";
import { getTrackFeatures } from "../trackFeatures";
import { InstancedParticles } from "./instancedParticles";
import { getStemEnergy } from "./helpers";
import { attackRelease, beatSnap, energyHue, lerpHue, rolloff } from "./vizMotion";
import { useLrcViz } from "../LrcVizController";

const SECTION_HUE_BLEND = 0.35;

// =============================================================================
// COSMIC DUST — Galaxy spiral with differential rotation
// =============================================================================
export function OrbitalParticles({
  audioData,
  vizParams,
  sceneFrozen,
  prefersReducedMotion,
  stems,
  audioElapsedRef,
}: VizProps) {
  const shockRef = useRef<THREE.Mesh>(null);
  const groupRef = useRef<THREE.Group>(null);
  const rotRef = useRef(0);
  const beatPulse = useRef(0);
  const snapRef = useRef(0);
  const stemEnergyRef = useRef({ vocals: 0, drums: 0, bass: 0, other: 0 });
  // Section-driven palette: LrcVizController lerps currentColor toward the
  // verse/chorus/drop color every frame; the orb tint below blends toward
  // it so a section change reads as a recolor, not just a scale.
  const lrcViz = useLrcViz();
  const sectionHslRef = useRef({ h: 0, s: 0, l: 0 });
  const tintRef = useRef(new THREE.Color("#ffffff"));

  // TODO: add isWebGPU detection when TSL particle material is wired in
  useFrame((_s, delta) => {
    const { bass } = audioData.current;
    const features = getTrackFeatures();
    const dt60 = Math.min(delta, 0.1) * 60;

    getStemEnergy(stems, audioElapsedRef?.current ?? 0, stemEnergyRef.current);

    const beatTarget =
      audioData.current.beat || features.onset > 0.5 || stemEnergyRef.current.drums > 0.5
        ? 1.0
        : 0.0;
    beatPulse.current = attackRelease(beatPulse.current, beatTarget, 0.35, 0.88, dt60);
    const snap =
      audioData.current.beatPhase != null
        ? beatSnap(audioData.current.beatPhase)
        : beatPulse.current;
    // Beat thump channel for the shared InstancedParticles field.
    snapRef.current = snap;
    if (!sceneFrozen)
      rotRef.current +=
        0.004 *
        vizParams.rotationSpeed *
        (1 +
          bass * 2.5 +
          features.energy * 2 +
          stemEnergyRef.current.bass * 0.3 +
          stemEnergyRef.current.vocals * 0.2);

    // Palette tint (T-VIZ-91): the orb field's colors are baked at build
    // time, so it never joined the frame palette a chorus warms. Tint
    // pale toward the energy/section hue each frame — it biases the
    // per-orb hues rather than flattening them, per the Geometric
    // spiral fix. Kept pale (S 0.45 / L 0.78) for the same reason.
    const eHue = energyHue(features.energy);
    const beatHue = prefersReducedMotion ? 0 : beatPulse.current * 0.07;
    lrcViz.currentColor.getHSL(sectionHslRef.current);
    tintRef.current.setHSL(
      lerpHue(eHue + 0.1 + beatHue, sectionHslRef.current.h, SECTION_HUE_BLEND),
      0.45,
      0.78,
    );

    // Dead rotation, revived (T-VIZ-91): rotRef accumulated a galaxy spin
    // nobody ever applied — the group now turns with it.
    if (groupRef.current) groupRef.current.rotation.y = rotRef.current;

    if (shockRef.current) {
      const sScale = 0.5 + beatPulse.current * 6 + snap * 2 + stemEnergyRef.current.bass * 0.4;
      shockRef.current.scale.setScalar(sScale);
      const sm = shockRef.current.material as THREE.MeshStandardMaterial;
      sm.opacity = (1 - beatPulse.current) * 0.35 + stemEnergyRef.current.drums * 0.15;
      sm.emissiveIntensity = rolloff(
        (1 - beatPulse.current) * 4 + stemEnergyRef.current.drums * 1.2,
        1.0,
      );
      sm.color.setHSL(
        energyHue(features.energy) - features.brightness * 0.2 + stemEnergyRef.current.vocals * 0.1,
        0.9,
        0.5,
      );
      sm.emissive.setHSL(
        energyHue(features.energy) +
          0.05 -
          features.brightness * 0.2 +
          stemEnergyRef.current.vocals * 0.08,
        1.0,
        0.4,
      );
    }
  });

  return (
    <group ref={groupRef}>
      {/* 2026 declutter: 3000 → 2000. The spiral plus the
          shockwave read as a soft wash in a single frame;
          trimming keeps the galaxy structure legible. */}
      <InstancedParticles
        audioData={audioData}
        vizParams={vizParams}
        sceneFrozen={sceneFrozen}
        prefersReducedMotion={prefersReducedMotion}
        count={2000}
        baseSize={0.1}
        spread={5}
        hueBase={0.55}
        hueRange={0.25}
        stretch={3.2}
        beatRef={snapRef}
        tintRef={tintRef}
      />
      <mesh ref={shockRef} rotation={[Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.98, 1.0, 64]} />
        <meshStandardMaterial
          color="#06b6d4"
          emissive="#0891b2"
          emissiveIntensity={4}
          transparent
          opacity={0.35}
          side={THREE.DoubleSide}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </mesh>
    </group>
  );
}

// =============================================================================
// COSMIC DUST — Vortex funnel draining into a black hole
// Wide top → narrow drain, particles spiral down like water
// =============================================================================
export function EnergyWaves({
  audioData,
  vizParams,
  sceneFrozen,
  prefersReducedMotion,
  stems,
  audioElapsedRef,
}: VizProps) {
  const drainRef = useRef<THREE.Mesh>(null);
  const funnelRef = useRef<THREE.Mesh>(null);
  const jetRef = useRef<THREE.Mesh>(null);
  const glowRef = useRef<THREE.Mesh>(null);

  const rotRef = useRef(0);
  const suckRef = useRef(0);
  const snapRef = useRef(0);
  const stemEnergyRef = useRef({ vocals: 0, drums: 0, bass: 0, other: 0 });
  // Section-driven palette (same pattern as OrbitalParticles above).
  const lrcViz = useLrcViz();
  const sectionHslRef = useRef({ h: 0, s: 0, l: 0 });
  const tintRef = useRef(new THREE.Color("#ffffff"));

  // TODO: add isWebGPU detection when TSL material path is needed
  useFrame((_s, delta) => {
    const { bass, peak, beat, energy } = audioData.current;
    const dt60 = Math.min(delta, 0.1) * 60;

    getStemEnergy(stems, audioElapsedRef?.current ?? 0, stemEnergyRef.current);

    const suckTarget = beat || stemEnergyRef.current.drums > 0.5 ? 1.0 : 0.0;
    suckRef.current = attackRelease(suckRef.current, suckTarget, 0.4, 0.95, dt60);
    const snap =
      audioData.current.beatPhase != null ? beatSnap(audioData.current.beatPhase) : suckRef.current;
    // Beat thump channel for the shared InstancedParticles field.
    snapRef.current = snap;
    const eHue = energyHue(energy);
    // Section hue for this frame — the beam, funnel and glow used the
    // energy hue alone, so a section change recolored nothing here.
    lrcViz.currentColor.getHSL(sectionHslRef.current);
    const secHue = sectionHslRef.current.h;
    // Orb tint (T-VIZ-91): the vortex orbs share the build-time-fixed
    // colors Particle Storm just fixed — same pale tint, same blend.
    tintRef.current.setHSL(
      lerpHue(eHue + 0.1 + snap * 0.07, secHue, SECTION_HUE_BLEND),
      0.45,
      0.78,
    );

    if (!sceneFrozen)
      rotRef.current +=
        0.005 * vizParams.rotationSpeed * (1 + energy * 2 + stemEnergyRef.current.bass * 0.4);

    if (drainRef.current) {
      const ds = 0.3 + bass * 0.4 + snap * 0.5 + stemEnergyRef.current.other * 0.2;
      drainRef.current.scale.setScalar(ds);
      const dm = drainRef.current.material as THREE.MeshStandardMaterial;
      dm.emissiveIntensity = rolloff(
        2 + bass * 4 + peak * 3 + stemEnergyRef.current.drums * 1.5,
        1.0,
      );
    }

    if (funnelRef.current) {
      funnelRef.current.rotation.y = rotRef.current * 0.2;
      const fm = funnelRef.current.material as THREE.MeshStandardMaterial;
      fm.opacity = 0.15 + bass * 0.15 + stemEnergyRef.current.vocals * 0.1;
      fm.emissiveIntensity = 0.3 + rolloff(bass + stemEnergyRef.current.other * 0.2, 0.8);
      fm.color.setHSL(lerpHue(eHue, secHue, SECTION_HUE_BLEND), 0.8, 0.5);
    }

    if (jetRef.current) {
      const jLen = 2 + bass * 5 + snap * 3 + stemEnergyRef.current.bass * 0.4;
      jetRef.current.scale.set(
        0.8 + bass + stemEnergyRef.current.drums * 0.2,
        jLen,
        0.8 + bass + stemEnergyRef.current.drums * 0.2,
      );
      jetRef.current.position.y = -2 - jLen * 0.3;
      const jm = jetRef.current.material as THREE.MeshStandardMaterial;
      jm.opacity = 0.2 + bass * 0.4 + stemEnergyRef.current.drums * 0.15;
      jm.emissiveIntensity = rolloff(1 + bass * 3 + stemEnergyRef.current.other * 0.3, 1.0);
      jm.color.setHSL(lerpHue(eHue + 0.1, secHue, SECTION_HUE_BLEND), 0.85, 0.55);
    }

    if (glowRef.current) {
      const gs = 0.5 + bass * 0.6 + peak * 0.4 + snap * 0.3 + stemEnergyRef.current.vocals * 0.2;
      glowRef.current.scale.setScalar(gs);
      const gm = glowRef.current.material as THREE.MeshStandardMaterial;
      gm.emissiveIntensity = rolloff(
        1 + bass * 3 + peak * 2 + stemEnergyRef.current.drums * 1,
        1.0,
      );
      gm.color.setHSL(lerpHue(eHue + 0.05, secHue, SECTION_HUE_BLEND), 0.9, 0.5);
    }
  });

  return (
    <group>
      {/* 2026 declutter: 3500 → 2400 for the vortex funnel */}
      <InstancedParticles
        audioData={audioData}
        vizParams={vizParams}
        sceneFrozen={sceneFrozen}
        prefersReducedMotion={prefersReducedMotion}
        count={2400}
        baseSize={0.09}
        spread={5}
        hueBase={0.6}
        hueRange={0.15}
        stretch={2.8}
        beatRef={snapRef}
        tintRef={tintRef}
      />
      <mesh ref={funnelRef}>
        <coneGeometry args={[4, 6, 32, 1, true]} />
        <meshStandardMaterial
          color="#6366f1"
          emissive="#4338ca"
          emissiveIntensity={0.5}
          transparent
          opacity={0.15}
          wireframe
          side={THREE.DoubleSide}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </mesh>
      <mesh ref={glowRef} position={[0, -3, 0]}>
        <sphereGeometry args={[0.5, 24, 24]} />
        <meshStandardMaterial
          color="#f97316"
          emissive="#ea580c"
          emissiveIntensity={2}
          transparent
          opacity={0.5}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </mesh>
      <mesh ref={drainRef} position={[0, -3, 0]}>
        <sphereGeometry args={[0.3, 24, 24]} />
        <meshBasicMaterial color="#000000" />
      </mesh>
      <mesh ref={jetRef} position={[0, -4, 0]}>
        <coneGeometry args={[0.4, 5, 16, 1, true]} />
        <meshStandardMaterial
          color="#38bdf8"
          emissive="#0ea5e9"
          emissiveIntensity={2}
          transparent
          opacity={0.3}
          side={THREE.DoubleSide}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </mesh>
    </group>
  );
}
