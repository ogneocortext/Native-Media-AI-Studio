import { useFrame } from "@react-three/fiber";
import { useRef, useEffect } from "react";
import * as THREE from "three";
import type { VizProps } from "./types";
import {
  createParticleSystem,
  type ParticleSystem,
  type ParticleSystemConfig,
  type RendererType,
  type Shape,
} from "@newkrok/three-particles";
import { getStemEnergy } from "./helpers";
import { attackRelease, beatSnap, energyHue } from "./vizMotion";

// Scratch color — written per frame for the particle startColor below.
const startColorScratch = new THREE.Color();

// =============================================================================
// THREE.PARTICLES DEMO — GPU-accelerated particles with trail renderer
// Integrates @newkrok/three-particles into the 3D visualizer scene.
// =============================================================================
export function ThreeParticlesDemo({ audioData, sceneFrozen, stems, audioElapsedRef }: VizProps) {
  const systemRef = useRef<ParticleSystem | null>(null);
  const groupRef = useRef<THREE.Group>(null);
  const coreRef = useRef<THREE.Mesh>(null);
  const coreMatRef = useRef<THREE.MeshBasicMaterial>(null);
  const stemEnergyRef = useRef({ vocals: 0, drums: 0, bass: 0, other: 0 });
  const burstRef = useRef(0);

  useEffect(() => {
    if (systemRef.current) return;
    const config: ParticleSystemConfig = {
      maxParticles: 800,
      duration: 3,
      looping: true,
      startLifetime: 2,
      startSpeed: 4,
      startSize: 0.6,
      startColor: {
        min: { r: 1, g: 1, b: 0.8 },
        max: { r: 1, g: 0.9, b: 0.2 },
      },
      emission: { rateOverTime: 100 },
      shape: { shape: "SPHERE" as Shape, sphere: { radius: 2 } },
      renderer: {
        // RendererType/Shape are const enums — under isolatedModules only
        // their types are importable, so the literals are asserted to them.
        rendererType: "POINTS" as RendererType,
        blending: THREE.AdditiveBlending,
        discardBackgroundColor: false,
        backgroundColorTolerance: 0.1,
        backgroundColor: { r: 0, g: 0, b: 0 },
        transparent: true,
        depthTest: true,
        depthWrite: false,
      },
    };
    const system = createParticleSystem(config);
    systemRef.current = system;
    if (groupRef.current) {
      groupRef.current.add(system.instance);
      // Disable frustum culling so the particle system is never culled
      system.instance.frustumCulled = false;
    }

    return () => {
      // dispose() releases the emitter's geometry/material/state — removing the
      // instance from the group alone leaked all of it on every style switch.
      systemRef.current = null;
      if (groupRef.current) {
        groupRef.current.remove(system.instance);
      }
      try {
        system.dispose();
      } catch {
        /* already disposed */
      }
    };
  }, []);

  useFrame((_, delta) => {
    if (sceneFrozen || !systemRef.current) return;
    const d = audioData.current;
    const dt60 = Math.min(delta, 0.1) * 60;

    getStemEnergy(stems, audioElapsedRef?.current ?? 0, stemEnergyRef.current);

    // Beat-reactive emission burst (2026): the emitter
    // rate spikes on the beat, so particles are born in
    // bursts synced to the grid — not a flat stream.
    const burstTarget = d.beat ? 1.0 : 0.0;
    burstRef.current = attackRelease(burstRef.current, burstTarget, 0.3, 0.9, dt60);
    const snap = d.beatPhase != null ? beatSnap(d.beatPhase) : burstRef.current;
    // Energy-driven palette: cool white-gold at rest →
    // warm amber when loud.
    const eHue = energyHue(d.energy);

    const speed =
      1 +
      d.energy * 3 +
      d.bass * 2 +
      snap * 1.5 +
      stemEnergyRef.current.drums * 0.5 +
      stemEnergyRef.current.other * 0.3;
    systemRef.current.update({
      now: performance.now(),
      delta: Math.min(delta, 0.1) * speed,
      elapsed: performance.now() * 0.001,
    });
    // Drive the emitter rate with the beat burst. `emission` only exists on
    // the internal ParticleSystemInstance — the public API is updateConfig.
    // New particles also pick up the frame hue (T-VIZ-91): startColor was
    // fixed white-to-yellow at build, so the field never joined the
    // palette while the core sphere beside it tints per frame. The
    // library's own docs example is literally changing startColor via
    // updateConfig; particles age out within their 2 s lifetime, so the
    // field warms and cools with the track like the core.
    startColorScratch.setHSL(eHue, 0.9, 0.6);
    systemRef.current.updateConfig({
      emission: { rateOverTime: 100 + snap * 400 },
      startColor: {
        min: {
          r: startColorScratch.r * 0.7,
          g: startColorScratch.g * 0.7,
          b: startColorScratch.b * 0.7,
        },
        max: {
          r: startColorScratch.r,
          g: startColorScratch.g,
          b: startColorScratch.b,
        },
      },
    });
    if (groupRef.current) {
      groupRef.current.rotation.y +=
        delta * 0.2 * (1 + d.bass + snap * 0.5 + stemEnergyRef.current.bass * 0.3);
      groupRef.current.rotation.x += delta * 0.1 * d.mid + stemEnergyRef.current.vocals * 0.05;
    }
    // Central sphere pulses on the beat (2026): the
    // single static glow read as dead in a single frame.
    if (coreRef.current) {
      coreRef.current.scale.setScalar(1 + snap * 0.6 + d.bass * 0.3);
    }
    if (coreMatRef.current) {
      coreMatRef.current.color.setHSL(eHue, 0.95, 0.55 + snap * 0.2);
    }
  });

  return (
    <group ref={groupRef}>
      <mesh ref={coreRef}>
        <sphereGeometry args={[0.5, 16, 16]} />
        <meshBasicMaterial ref={coreMatRef} color="#ffff00" />
      </mesh>
    </group>
  );
}
