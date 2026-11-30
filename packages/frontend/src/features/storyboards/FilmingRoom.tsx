/**
 * Virtual filming room, Phase 1 (brief: filming-room-brief-2026-11-30).
 *
 * A directing room for one board scene: a deliberately simple 3D space
 * (floor, a few set blocks, one articulated stand-in figure for the
 * scene's character) with an orbit camera the owner moves by hand. The
 * geometry stays dumb on purpose — the field research behind T-VID-42
 * found detailed blockouts produced worse downstream video, because the
 * generator fills detail itself. The room answers camera questions only.
 *
 * Saving a shot writes it back onto the scene through the board's normal
 * edit flow: the camera dict the compiler honors (T-VID-47's dict path)
 * plus a plain-language "Filming room: ..." line in camera_text, which
 * replaces any earlier filming-room line and leaves the rest of the
 * authored direction untouched. The dict records the shot's character
 * (framing as a held scale, orbit side as a pan, camera height as a
 * tilt); it does not pretend to simulate the orbit in the composition.
 *
 * Nothing here generates video, starts a service, or writes anywhere but
 * the board edit the owner triggers.
 */

import { useEffect, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import type { BoardCharacter, BoardLocks, BoardScene } from "./boardTypes";

export interface CameraReadout {
  distance: number;
  azimuthDeg: number;
  height: number;
}

export interface CameraRigHandle {
  setView: (position: [number, number, number]) => void;
}

/** drei's OrbitControls instance type, without importing three-stdlib. */
type OrbitControlsInstance = React.ComponentRef<typeof OrbitControls>;

const SUBJECT_EYE = 1.5;

function framingFor(distance: number): "close" | "medium" | "wide" {
  if (distance <= 3.5) return "close";
  if (distance <= 6.5) return "medium";
  return "wide";
}

/** The saved camera record for a shot, per the brief's ruling 2 (both). */
export function cameraPatchForShot(
  readout: CameraReadout,
  existingCameraText: string | undefined,
): Partial<BoardScene> {
  const distance = readout.distance;
  const scale = Math.min(1.18, Math.max(1.0, 1.22 - distance * 0.03));
  const azimuth = Math.max(-80, Math.min(80, readout.azimuthDeg));
  const xTo = Math.round((azimuth / 80) * 18);
  const yTo = Math.round(Math.max(-3, Math.min(3, SUBJECT_EYE - readout.height)) * 5);
  const framing = framingFor(distance);
  const side =
    Math.abs(readout.azimuthDeg) < 12
      ? "front"
      : Math.abs(readout.azimuthDeg) > 100
        ? "back"
        : readout.azimuthDeg > 0
          ? `${Math.round(Math.abs(readout.azimuthDeg))}° right`
          : `${Math.round(Math.abs(readout.azimuthDeg))}° left`;
  const level =
    readout.height > SUBJECT_EYE + 0.6
      ? "high angle"
      : readout.height < SUBJECT_EYE - 0.6
        ? "low angle"
        : "eye level";
  const line = `Filming room: ${framing}, ${side}, ${level}`;
  const kept = (existingCameraText ?? "")
    .split(";")
    .map((part) => part.trim())
    .filter((part) => part.length > 0 && !part.startsWith("Filming room:"));
  return {
    camera: {
      move: "static_scale",
      scale_from: Math.round(scale * 1000) / 1000,
      scale_to: Math.round(scale * 1000) / 1000,
      x_to_px: xTo,
      y_to_px: yTo,
      noise_px: 0,
    },
    camera_text: [...kept, line].join("; "),
  };
}

function CameraRig({
  rigRef,
  readoutRef,
}: {
  rigRef: React.MutableRefObject<CameraRigHandle | null>;
  readoutRef: React.MutableRefObject<CameraReadout>;
}) {
  const controlsRef = useRef<OrbitControlsInstance | null>(null);
  const { camera } = useThree();
  const frame = useRef(0);

  useEffect(() => {
    rigRef.current = {
      setView: (position) => {
        camera.position.set(position[0], position[1], position[2]);
        if (controlsRef.current) {
          controlsRef.current.target.set(0, 1, 0);
          controlsRef.current.update();
        }
      },
    };
  }, [camera, rigRef]);

  useFrame(() => {
    frame.current += 1;
    if (frame.current % 6 !== 0) return;
    const p = camera.position;
    const dx = p.x;
    const dz = p.z;
    readoutRef.current = {
      distance: Math.sqrt(dx * dx + dz * dz + (p.y - 1) * (p.y - 1)),
      azimuthDeg: (Math.atan2(dx, dz) * 180) / Math.PI,
      height: p.y,
    };
  });

  // Pan stays off: the shot record (azimuth/distance/height) is measured
  // around the fixed subject, so a moved orbit target would save a lie.
  // Polar limits keep the camera above the floor (y > 0 at maxDistance)
  // while still allowing ground-level low angles.
  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      target={[0, 1, 0]}
      enableDamping
      enablePan={false}
      minDistance={1.0}
      maxDistance={14}
      minPolarAngle={0.01}
      maxPolarAngle={Math.PI / 2 + 0.05}
    />
  );
}

function StandInFigure() {
  return (
    <group position={[0, 0, 0]}>
      <mesh position={[-0.16, 0.45, 0]}>
        <capsuleGeometry args={[0.09, 0.7, 4, 12]} />
        <meshStandardMaterial color="#4b4453" />
      </mesh>
      <mesh position={[0.16, 0.45, 0]}>
        <capsuleGeometry args={[0.09, 0.7, 4, 12]} />
        <meshStandardMaterial color="#4b4453" />
      </mesh>
      <mesh position={[0, 1.15, 0]}>
        <capsuleGeometry args={[0.26, 0.55, 4, 16]} />
        <meshStandardMaterial color="#6A4C98" />
      </mesh>
      <mesh position={[-0.4, 1.12, 0]} rotation={[0, 0, 0.28]}>
        <capsuleGeometry args={[0.07, 0.55, 4, 10]} />
        <meshStandardMaterial color="#5a417f" />
      </mesh>
      <mesh position={[0.4, 1.12, 0]} rotation={[0, 0, -0.28]}>
        <capsuleGeometry args={[0.07, 0.55, 4, 10]} />
        <meshStandardMaterial color="#5a417f" />
      </mesh>
      <mesh position={[0, 1.74, 0]}>
        <sphereGeometry args={[0.17, 20, 16]} />
        <meshStandardMaterial color="#d9c7a7" />
      </mesh>
      <mesh position={[0, 0.02, 0.6]} rotation={[Math.PI / 2, 0, 0]}>
        <coneGeometry args={[0.09, 0.3, 3]} />
        <meshBasicMaterial color="#B79CED" />
      </mesh>
    </group>
  );
}

function SetBlocks() {
  return (
    <group>
      <mesh position={[0, 1.5, -2.4]}>
        <boxGeometry args={[7.5, 3, 0.3]} />
        <meshStandardMaterial color="#2a2a35" />
      </mesh>
      <mesh position={[-2.5, 0.75, -0.7]}>
        <boxGeometry args={[1.6, 1.5, 0.7]} />
        <meshStandardMaterial color="#23232e" />
      </mesh>
      <mesh position={[2.7, 0.5, 0.3]}>
        <boxGeometry args={[1.2, 1, 0.9]} />
        <meshStandardMaterial color="#23232e" />
      </mesh>
    </group>
  );
}

const PRESETS: { label: string; position: [number, number, number] }[] = [
  { label: "Wide", position: [5.5, 2.4, 6.8] },
  { label: "Close", position: [1.5, 1.5, 2.3] },
  { label: "Overhead", position: [0.01, 9.5, 0.01] },
];

export function FilmingRoom({
  scene,
  locks,
  character,
  onSaveCamera,
  onClose,
}: {
  scene: BoardScene;
  locks?: BoardLocks;
  character?: BoardCharacter;
  onSaveCamera: (patch: Partial<BoardScene>) => void;
  onClose: () => void;
}) {
  const rigRef = useRef<CameraRigHandle | null>(null);
  const readoutRef = useRef<CameraReadout>({ distance: 8.8, azimuthDeg: 39, height: 2.4 });
  const wrapRef = useRef<HTMLDivElement>(null);
  const [readout, setReadout] = useState<CameraReadout>(readoutRef.current);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    const timer = window.setInterval(() => setReadout({ ...readoutRef.current }), 150);
    return () => window.clearInterval(timer);
  }, []);

  const lightFromLeft = (locks?.lighting ?? "").toLowerCase().includes("left");

  const exportStill = () => {
    const canvas = wrapRef.current?.querySelector("canvas");
    if (!canvas) return;
    const link = document.createElement("a");
    link.download = `${scene.id || "scene"}-angle.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
  };

  const save = () => {
    onSaveCamera(cameraPatchForShot(readoutRef.current, scene.camera_text));
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2500);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
      <div className="w-[min(980px,96vw)] rounded-xl border border-gray-700 bg-[#0b0b13] shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-4 py-2.5 border-b border-gray-800">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Filming room · {scene.id}
              {scene.section ? <span className="text-gray-400 font-normal"> · {scene.section}</span> : null}
            </h3>
            <p className="text-[11px] text-gray-500">
              {character
                ? `Subject: ${character.name}${character.acting ? ` — acting: ${character.acting}` : ""}`
                : "Subject: unregistered stand-in"}
              {locks?.location_ref ? ` · Location: ${locks.location_ref}` : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="px-2.5 py-1 text-xs text-gray-300 hover:text-white bg-gray-800 hover:bg-gray-700 rounded"
          >
            Close
          </button>
        </div>
        <div ref={wrapRef} className="h-[430px] w-full">
          <Canvas gl={{ preserveDrawingBuffer: true }} camera={{ position: [5.5, 2.4, 6.8], fov: 45 }}>
            <color attach="background" args={["#0a0a12"]} />
            <ambientLight intensity={0.7} />
            <directionalLight position={[lightFromLeft ? -4 : 4, 6, 3]} intensity={1.4} />
            <mesh position={[0, -0.01, 0]} rotation={[-Math.PI / 2, 0, 0]}>
              <circleGeometry args={[7, 40]} />
              <meshStandardMaterial color="#111118" />
            </mesh>
            <gridHelper args={[14, 28, "#3a3a4a", "#1c1c26"]} position={[0, 0.01, 0]} />
            <SetBlocks />
            <StandInFigure />
            <CameraRig rigRef={rigRef} readoutRef={readoutRef} />
          </Canvas>
        </div>
        <div className="flex flex-wrap items-center gap-2 px-4 py-2.5 border-t border-gray-800">
          <span className="text-[11px] font-mono text-gray-400 mr-1">
            {framingFor(readout.distance)} · {readout.distance.toFixed(1)}m ·{" "}
            {Math.round(readout.azimuthDeg)}° · h {readout.height.toFixed(1)}m
          </span>
          {PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => rigRef.current?.setView(preset.position)}
              className="px-2 py-1 bg-gray-800 hover:bg-gray-700 text-gray-200 rounded text-[11px]"
            >
              {preset.label}
            </button>
          ))}
          <span className="flex-1" />
          <button
            type="button"
            onClick={exportStill}
            className="px-2.5 py-1 bg-gray-800 hover:bg-gray-700 text-gray-200 rounded text-[11px]"
          >
            Export still
          </button>
          <button
            type="button"
            onClick={save}
            className="px-2.5 py-1 bg-purple-600 hover:bg-purple-500 text-white rounded text-[11px] font-medium"
          >
            {saved ? "Saved to scene" : "Save camera to scene"}
          </button>
        </div>
        <p className="px-4 pb-3 text-[10px] text-gray-600">
          Drag to orbit, wheel to zoom. Saving writes the shot onto the scene
          as its camera record (numbers the compiler honors, plus a plain-words line) through the
          board's normal save flow.
        </p>
      </div>
    </div>
  );
}
