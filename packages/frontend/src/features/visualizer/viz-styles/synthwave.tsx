import { useFrame, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { VizProps } from "./types";
import { getNoiseTex } from "./textures";
import { makeAudioReactiveMaterialTSL, updateAudioReactiveMaterialTSL } from "../VisualizationFX";
import { useDisposeOnUnmount, getStemEnergy, isWebGPURendererInstance } from "./helpers";
import { attackRelease, beatSnap, energyHue, rolloff } from "./vizMotion";

// 33 1/3 RPM in rad/s — a real LP's spin rate, so the disc turns like a
// record instead of a metronome (T-VIZ-91 step 2; the old 0.5 rad/s base
// was ~4.8 RPM and, with rotationally symmetric grooves, unreadable).
const LP_SPIN_RADS = 3.49;

// =============================================================================
// VINYL — Rotating disc with grooves
// =============================================================================
export function VinylDisc({
  audioData,
  vizParams,
  sceneFrozen,
  prefersReducedMotion,
  stems,
  audioElapsedRef,
}: VizProps) {
  const discRef = useRef<THREE.Mesh>(null);
  const groovesRef = useRef<THREE.Group>(null);
  const stemEnergyRef = useRef({ vocals: 0, drums: 0, bass: 0, other: 0 });
  const beatPulseRef = useRef(0);

  const { gl } = useThree();
  const isWebGPU = isWebGPURendererInstance(gl);

  const discMat = useMemo(
    () =>
      isWebGPU
        ? makeAudioReactiveMaterialTSL({
            color: "#14141f",
            emissive: "#2a2a44",
            opacity: 1,
            roughness: 0.12,
            metalness: 0.85,
          })
        : null,
    [isWebGPU],
  );

  const grooveMat = useMemo(
    () =>
      isWebGPU
        ? makeAudioReactiveMaterialTSL({
            color: "#333",
            emissive: "#222",
            opacity: 0.5,
            roughness: 0.4,
            metalness: 0.5,
          })
        : null,
    [isWebGPU],
  );

  const labelMat = useMemo(
    () =>
      isWebGPU
        ? makeAudioReactiveMaterialTSL({
            color: "#6366f1",
            emissive: "#4338ca",
            opacity: 1,
            roughness: 0.3,
            metalness: 0.6,
          })
        : null,
    [isWebGPU],
  );

  const ringMat = useMemo(
    () =>
      isWebGPU
        ? makeAudioReactiveMaterialTSL({
            color: "#818cf8",
            emissive: "#6366f1",
            opacity: 0.6,
            roughness: 0.3,
            metalness: 0.6,
          })
        : null,
    [isWebGPU],
  );
  useDisposeOnUnmount(discMat, grooveMat, labelMat, ringMat);

  useFrame((_s, delta) => {
    const t = _s.clock.elapsedTime;
    const { bass, treble, peak, beat, energy } = audioData.current;
    const speedMul = prefersReducedMotion ? 0.35 : 1;
    const dt60 = Math.min(delta, 0.1) * 60;

    getStemEnergy(stems, audioElapsedRef?.current ?? 0, stemEnergyRef.current);

    // Beat-synced rotation kick (2026): the disc's spin
    // accelerates on the beat, then releases — a record
    // being struck, not a metronome.
    const beatTarget = beat ? 1.0 : 0.0;
    beatPulseRef.current = attackRelease(beatPulseRef.current, beatTarget, 0.3, 0.9, dt60);
    const snap =
      audioData.current.beatPhase != null
        ? beatSnap(audioData.current.beatPhase)
        : beatPulseRef.current;
    // Energy-driven hue: cool indigo at rest → warm amber when loud
    const eHue = energyHue(peak * 0.6 + stemEnergyRef.current.other * 0.3);

    const stemScale = 1 + stemEnergyRef.current.drums * 0.15 + stemEnergyRef.current.bass * 0.1;

    if (discRef.current) {
      if (!sceneFrozen)
        discRef.current.rotation.y =
          t * LP_SPIN_RADS * vizParams.rotationSpeed * speedMul * (1 + bass + snap * 0.8);
      discRef.current.scale.setScalar(vizParams.scale * stemScale * (1 + snap * 0.05));
      if (isWebGPU && discMat) {
        updateAudioReactiveMaterialTSL(
          discMat,
          { bass, mid: 0, treble, energy },
          vizParams.glowIntensity,
        );
      } else {
        const m = discRef.current.material as THREE.MeshStandardMaterial;
        m.emissiveIntensity =
          0.1 +
          rolloff(
            treble * vizParams.glowIntensity * 0.8 +
              stemEnergyRef.current.vocals * 0.3 +
              stemEnergyRef.current.other * 0.2,
            0.8,
          );
        m.roughness = 0.2 - peak * 0.1;
        m.metalness = 0.85;
        m.color.setHSL(eHue, 0.6, 0.2);
      }
    }
    if (groovesRef.current && !sceneFrozen)
      groovesRef.current.rotation.y =
        t * LP_SPIN_RADS * vizParams.rotationSpeed * speedMul * (1 + bass + snap * 0.8);
  });

  return (
    // Tilted toward the camera (T-VIZ-91): the disc lies flat in the XZ
    // plane, so from the default camera only its 0.05-thick rim showed.
    // rotation.x = +1.1 tips the top face (where the grooves and label
    // sit) toward +Z, i.e. toward the camera — the negative sign would
    // show the bare underside instead. Only rotation.y is written per
    // frame, so the JSX tilt persists and the spin axis tilts with it.
    <group rotation={[1.1, 0, 0]}>
      <mesh ref={discRef}>
        <cylinderGeometry args={[2.5, 2.5, 0.05, 96]} />
        {isWebGPU && discMat ? (
          <primitive object={discMat} attach="material" />
        ) : (
          <meshPhysicalMaterial
            color="#0b0b12"
            emissive="#1a1a2e"
            emissiveIntensity={0.1}
            roughness={0.12}
            metalness={0.85}
            clearcoat={1}
            clearcoatRoughness={0.06}
            map={getNoiseTex()}
          />
        )}
      </mesh>
      <group ref={groovesRef}>
        {Array.from({ length: 20 }).map((_, i) => (
          <mesh key={i} rotation={[Math.PI / 2, 0, 0]} position={[0, 0.03, 0]}>
            {/* Groove radii stay inside the disc (T-VIZ-91): the old
                0.5 + i * 0.12 put rings 17-19 past the 2.5 radius,
                floating in air. */}
            <torusGeometry args={[0.5 + i * 0.1, 0.003, 4, 128]} />
            {isWebGPU && grooveMat ? (
              <primitive object={grooveMat} attach="material" />
            ) : (
              <meshStandardMaterial
                color="#333"
                emissive="#222"
                emissiveIntensity={0.1}
                transparent
                opacity={0.5}
              />
            )}
          </mesh>
        ))}
        {/* Spin marker (T-VIZ-91): the grooves are rotationally symmetric,
            so nothing on the disc showed its rotation. A bright dot over
            the label rides with the grooves and makes the 33 1/3 RPM spin
            visible. */}
        <mesh position={[0.35, 0.05, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <circleGeometry args={[0.06, 16]} />
          <meshBasicMaterial color="#fbbf24" toneMapped={false} />
        </mesh>
      </group>
      {/* Label lies flat on the disc (T-VIZ-91): it carried a [PI/2, 0, 0]
          rotation that stood it vertical, facing the camera, while the
          disc and grooves lay flat — the dim disc in the live pass was
          most plausibly this vertical indigo label, not the record. */}
      <mesh position={[0, 0.035, 0]}>
        <cylinderGeometry args={[0.6, 0.6, 0.02, 32]} />
        {isWebGPU && labelMat ? (
          <primitive object={labelMat} attach="material" />
        ) : (
          <meshStandardMaterial
            color="#6366f1"
            emissive="#4338ca"
            emissiveIntensity={0.3}
            roughness={0.3}
            metalness={0.6}
          />
        )}
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0.04, 0]}>
        <ringGeometry args={[0.55, 0.6, 32]} />
        {isWebGPU && ringMat ? (
          <primitive object={ringMat} attach="material" />
        ) : (
          <meshStandardMaterial
            color="#818cf8"
            emissive="#6366f1"
            emissiveIntensity={0.5}
            transparent
            opacity={0.6}
            side={THREE.DoubleSide}
          />
        )}
      </mesh>
    </group>
  );
}
