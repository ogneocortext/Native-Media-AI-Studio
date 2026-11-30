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
 * Phase 2 adds movement over time: a motion timeline spanning the
 * scene's slice of the song, with the beat grid drawn from the board's
 * measured beat_times when it carries them and from its bpm otherwise.
 * Keyframes (floor position, facing, pose preset) snap to beats when
 * dragged close, a scaffold button drops a keyframe on every downbeat
 * as a starting shape the owner edits, and playback runs the stand-in
 * through the interpolation. Saving writes the keyframes onto the scene
 * as its motion record through the same board edit flow; the compiler
 * carries the record into the manifest untouched (T-VID-47 passthrough
 * posture). Poses are blockout presets, not animation craft.
 *
 * Nothing here generates video, starts a service, or writes anywhere but
 * the board edit the owner triggers.
 */

import { useEffect, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type {
  BoardCharacter,
  BoardLocks,
  BoardMotionKeyframe,
  BoardScene,
} from "./boardTypes";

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

/* ------------------------------------------------------------------ */
/* Phase 2: motion                                                     */
/* ------------------------------------------------------------------ */

export const MOTION_POSES = ["stand", "step", "reach", "turn", "sit"] as const;

interface PoseTargets {
  legL: number;
  legR: number;
  armL: number;
  armR: number;
  bodyY: number;
  torsoX: number;
}

const POSE_TARGETS: Record<string, PoseTargets> = {
  stand: { legL: 0, legR: 0, armL: 0.28, armR: -0.28, bodyY: 0, torsoX: 0 },
  step: { legL: -0.55, legR: 0.4, armL: 0.5, armR: -0.5, bodyY: 0.02, torsoX: 0.07 },
  reach: { legL: 0, legR: 0, armL: 0.28, armR: -2.5, bodyY: 0, torsoX: -0.05 },
  turn: { legL: -0.15, legR: 0.15, armL: 1.15, armR: -1.15, bodyY: 0, torsoX: 0 },
  sit: { legL: -1.35, legR: -1.35, armL: 0.35, armR: -0.35, bodyY: -0.44, torsoX: 0.03 },
};

export interface MotionState {
  x: number;
  z: number;
  facingDeg: number;
  pose: string;
}

/** Interpolated figure state at time t: position and facing blend
 * between the surrounding keyframes (facing by the shortest arc); the
 * pose is the latest keyframe's at or before t. Before the first
 * keyframe the figure holds it; after the last it holds that. */
export function motionAt(keyframes: BoardMotionKeyframe[], t: number): MotionState {
  if (keyframes.length === 0) return { x: 0, z: 0, facingDeg: 0, pose: "stand" };
  const sorted = [...keyframes].sort((a, b) => a.t - b.t);
  const first = sorted[0];
  const last = sorted[sorted.length - 1];
  if (t <= first.t) return { x: first.x, z: first.z, facingDeg: first.facing_deg, pose: first.pose };
  if (t >= last.t) return { x: last.x, z: last.z, facingDeg: last.facing_deg, pose: last.pose };
  let i = 0;
  while (i < sorted.length - 2 && sorted[i + 1].t <= t) i += 1;
  const a = sorted[i];
  const b = sorted[i + 1];
  const span = Math.max(0.0001, b.t - a.t);
  const f = (t - a.t) / span;
  let facingDelta = (b.facing_deg - a.facing_deg) % 360;
  if (facingDelta > 180) facingDelta -= 360;
  if (facingDelta < -180) facingDelta += 360;
  return {
    x: a.x + (b.x - a.x) * f,
    z: a.z + (b.z - a.z) * f,
    facingDeg: a.facing_deg + facingDelta * f,
    pose: a.pose,
  };
}

/** Beats inside a scene's slice, as times relative to the scene start.
 * Measured beat_times win when the board carries them; otherwise the
 * grid is derived from the board's bpm. Every fourth beat from the
 * first in the slice counts as a downbeat. */
export function sliceBeats(
  beatTimes: number[] | undefined,
  bpm: number | null | undefined,
  start: number,
  end: number,
): { t: number; downbeat: boolean }[] {
  const absolute: number[] = [];
  if (beatTimes && beatTimes.length > 0) {
    for (const bt of beatTimes) {
      if (bt >= start && bt <= end) absolute.push(bt);
    }
  } else if (bpm && bpm > 0) {
    const interval = 60 / bpm;
    for (let t = Math.ceil(start / interval) * interval; t <= end + 0.0001; t += interval) {
      absolute.push(t);
    }
  }
  return absolute.map((bt, i) => ({ t: Math.round((bt - start) * 1000) / 1000, downbeat: i % 4 === 0 }));
}

type DraftKeyframe = BoardMotionKeyframe & { _id: number };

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

/** The stand-in figure, articulated at blockout grade: hip and shoulder
 * pivots, a pose preset per keyframe, position and facing interpolated
 * by motionAt. Playback time lives in timeRef (seconds from the scene
 * start); this component advances it while playingRef is set and poses
 * the figure every frame, damping limb swings toward the pose targets
 * so preset changes land as movement instead of pops. */
function MotionFigure({
  keyframes,
  timeRef,
  playingRef,
  duration,
  onEnded,
}: {
  keyframes: BoardMotionKeyframe[];
  timeRef: React.MutableRefObject<{ t: number }>;
  playingRef: React.MutableRefObject<boolean>;
  duration: number;
  onEnded: () => void;
}) {
  const root = useRef<THREE.Group>(null);
  const body = useRef<THREE.Group>(null);
  const legL = useRef<THREE.Group>(null);
  const legR = useRef<THREE.Group>(null);
  const armL = useRef<THREE.Group>(null);
  const armR = useRef<THREE.Group>(null);
  const endedRef = useRef(false);

  useFrame((_, delta) => {
    if (playingRef.current) {
      timeRef.current.t += delta;
      if (timeRef.current.t >= duration) {
        timeRef.current.t = duration;
        playingRef.current = false;
        if (!endedRef.current) {
          endedRef.current = true;
          onEnded();
        }
      } else {
        endedRef.current = false;
      }
    }
    const s = motionAt(keyframes, timeRef.current.t);
    const target = POSE_TARGETS[s.pose] ?? POSE_TARGETS.stand;
    const damp = (current: number, goal: number) => THREE.MathUtils.damp(current, goal, 10, delta);
    if (root.current) {
      root.current.position.set(s.x, 0, s.z);
      root.current.rotation.y = THREE.MathUtils.degToRad(s.facingDeg);
    }
    if (body.current) {
      body.current.position.y = damp(body.current.position.y, target.bodyY);
      body.current.rotation.x = damp(body.current.rotation.x, target.torsoX);
    }
    if (legL.current) legL.current.rotation.x = damp(legL.current.rotation.x, target.legL);
    if (legR.current) legR.current.rotation.x = damp(legR.current.rotation.x, target.legR);
    if (armL.current) armL.current.rotation.z = damp(armL.current.rotation.z, target.armL);
    if (armR.current) armR.current.rotation.z = damp(armR.current.rotation.z, target.armR);
  });

  return (
    <group ref={root} position={[0, 0, 0]}>
      <group ref={legL} position={[-0.16, 0.92, 0]}>
        <mesh position={[0, -0.46, 0]}>
          <capsuleGeometry args={[0.09, 0.7, 4, 12]} />
          <meshStandardMaterial color="#4b4453" />
        </mesh>
      </group>
      <group ref={legR} position={[0.16, 0.92, 0]}>
        <mesh position={[0, -0.46, 0]}>
          <capsuleGeometry args={[0.09, 0.7, 4, 12]} />
          <meshStandardMaterial color="#4b4453" />
        </mesh>
      </group>
      <group ref={body} position={[0, 0, 0]}>
        <mesh position={[0, 1.15, 0]}>
          <capsuleGeometry args={[0.26, 0.55, 4, 16]} />
          <meshStandardMaterial color="#6A4C98" />
        </mesh>
        <group ref={armL} position={[-0.36, 1.42, 0]}>
          <mesh position={[0, -0.3, 0]}>
            <capsuleGeometry args={[0.07, 0.55, 4, 10]} />
            <meshStandardMaterial color="#5a417f" />
          </mesh>
        </group>
        <group ref={armR} position={[0.36, 1.42, 0]}>
          <mesh position={[0, -0.3, 0]}>
            <capsuleGeometry args={[0.07, 0.55, 4, 10]} />
            <meshStandardMaterial color="#5a417f" />
          </mesh>
        </group>
        <mesh position={[0, 1.74, 0]}>
          <sphereGeometry args={[0.17, 20, 16]} />
          <meshStandardMaterial color="#d9c7a7" />
        </mesh>
      </group>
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
  beatTimes,
  bpm,
  onSaveCamera,
  onSaveMotion,
  onClose,
}: {
  scene: BoardScene;
  locks?: BoardLocks;
  character?: BoardCharacter;
  beatTimes?: number[];
  bpm?: number | null;
  onSaveCamera: (patch: Partial<BoardScene>) => void;
  onSaveMotion: (patch: Partial<BoardScene>) => void;
  onClose: () => void;
}) {
  const rigRef = useRef<CameraRigHandle | null>(null);
  const readoutRef = useRef<CameraReadout>({ distance: 8.8, azimuthDeg: 39, height: 2.4 });
  const wrapRef = useRef<HTMLDivElement>(null);
  const [readout, setReadout] = useState<CameraReadout>(readoutRef.current);
  const [saved, setSaved] = useState(false);

  /* Phase 2 motion state */
  const sceneStart = typeof scene.start === "number" ? scene.start : 0;
  const sceneEnd = typeof scene.end === "number" ? scene.end : 0;
  const duration = Math.max(0, sceneEnd - sceneStart);
  const hasTiming = duration > 0.1;
  const nextId = useRef(1);
  const [keyframes, setKeyframes] = useState<DraftKeyframe[]>(() =>
    (scene.motion?.keyframes ?? []).map((kf) => ({ ...kf, _id: nextId.current++ })),
  );
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const playingRef = useRef(false);
  const timeRef = useRef<{ t: number }>({ t: 0 });
  const [displayTime, setDisplayTime] = useState(0);
  const [savedMotion, setSavedMotion] = useState(false);
  const trackRef = useRef<HTMLDivElement>(null);

  const beats = hasTiming ? sliceBeats(beatTimes, bpm, sceneStart, sceneEnd) : [];
  const selected = keyframes.find((kf) => kf._id === selectedId) ?? null;
  const plainKeyframes: BoardMotionKeyframe[] = keyframes.map(({ _id, ...rest }) => rest);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setReadout({ ...readoutRef.current });
      setDisplayTime(timeRef.current.t);
    }, 120);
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

  /* ---- motion authoring ---- */

  const snapToBeat = (t: number): number => {
    let best = t;
    let bestDist = 0.12;
    for (const beat of beats) {
      const d = Math.abs(beat.t - t);
      if (d < bestDist) {
        bestDist = d;
        best = beat.t;
      }
    }
    return best;
  };

  const updateKeyframe = (id: number, patch: Partial<BoardMotionKeyframe>) => {
    setKeyframes((prev) =>
      prev
        .map((kf) => (kf._id === id ? { ...kf, ...patch } : kf))
        .sort((a, b) => a.t - b.t),
    );
  };

  const addKeyframe = () => {
    const at = motionAt(plainKeyframes, timeRef.current.t);
    const kf: DraftKeyframe = {
      _id: nextId.current++,
      t: Math.round(timeRef.current.t * 100) / 100,
      x: at.x,
      z: at.z,
      facing_deg: Math.round(at.facingDeg),
      pose: at.pose,
    };
    setKeyframes((prev) => [...prev, kf].sort((a, b) => a.t - b.t));
    setSelectedId(kf._id);
  };

  const scaffoldDownbeats = () => {
    const fresh: DraftKeyframe[] = beats
      .filter((beat) => beat.downbeat)
      .map((beat, i) => ({
        _id: nextId.current++,
        t: beat.t,
        x: 0,
        z: 0,
        facing_deg: 0,
        pose: i === 0 ? "stand" : "step",
      }));
    if (fresh.length > 0) {
      setKeyframes(fresh);
      setSelectedId(fresh[0]._id);
      timeRef.current.t = 0;
    }
  };

  const saveMotion = () => {
    const clean = [...plainKeyframes]
      .sort((a, b) => a.t - b.t)
      .map((kf) => ({
        t: Math.round(kf.t * 100) / 100,
        x: Math.round(kf.x * 100) / 100,
        z: Math.round(kf.z * 100) / 100,
        facing_deg: Math.round(kf.facing_deg),
        pose: kf.pose,
      }));
    onSaveMotion({ motion: { keyframes: clean } });
    setSavedMotion(true);
    window.setTimeout(() => setSavedMotion(false), 2500);
  };

  const togglePlay = () => {
    if (playing) {
      playingRef.current = false;
      setPlaying(false);
      return;
    }
    if (timeRef.current.t >= duration - 0.001) timeRef.current.t = 0;
    playingRef.current = true;
    setPlaying(true);
  };

  const seekFromClientX = (clientX: number) => {
    const el = trackRef.current;
    if (!el || duration <= 0) return;
    const rect = el.getBoundingClientRect();
    const f = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
    timeRef.current.t = Math.round(f * duration * 100) / 100;
    setDisplayTime(timeRef.current.t);
  };

  const startMarkerDrag = (id: number) => (e: React.PointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setSelectedId(id);
    const el = trackRef.current;
    if (!el || duration <= 0) return;
    const rect = el.getBoundingClientRect();
    const move = (ev: PointerEvent) => {
      const f = Math.min(1, Math.max(0, (ev.clientX - rect.left) / rect.width));
      const raw = Math.round(f * duration * 100) / 100;
      updateKeyframe(id, { t: snapToBeat(raw) });
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const placeOnFloor = (e: { point: { x: number; z: number } }) => {
    if (selectedId === null) return;
    const clamp = (v: number) => Math.round(Math.min(3.2, Math.max(-3.2, v)) * 20) / 20;
    updateKeyframe(selectedId, { x: clamp(e.point.x), z: clamp(e.point.z) });
  };

  const pct = (t: number) => `${duration > 0 ? (t / duration) * 100 : 0}%`;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
      <div className="w-[min(980px,96vw)] max-h-[94vh] overflow-y-auto rounded-xl border border-gray-700 bg-[#0b0b13] shadow-2xl">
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
        <div ref={wrapRef} className="h-[380px] w-full">
          <Canvas gl={{ preserveDrawingBuffer: true }} camera={{ position: [5.5, 2.4, 6.8], fov: 45 }}>
            <color attach="background" args={["#0a0a12"]} />
            <ambientLight intensity={0.7} />
            <directionalLight position={[lightFromLeft ? -4 : 4, 6, 3]} intensity={1.4} />
            <mesh
              position={[0, -0.01, 0]}
              rotation={[-Math.PI / 2, 0, 0]}
              onClick={placeOnFloor}
            >
              <circleGeometry args={[7, 40]} />
              <meshStandardMaterial color="#111118" />
            </mesh>
            <gridHelper args={[14, 28, "#3a3a4a", "#1c1c26"]} position={[0, 0.01, 0]} />
            <SetBlocks />
            <MotionFigure
              keyframes={plainKeyframes}
              timeRef={timeRef}
              playingRef={playingRef}
              duration={duration}
              onEnded={() => setPlaying(false)}
            />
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
        {hasTiming && (
          <div className="px-4 py-3 border-t border-gray-800">
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <button
                type="button"
                onClick={togglePlay}
                className="px-2.5 py-1 bg-purple-600 hover:bg-purple-500 text-white rounded text-[11px] font-medium"
              >
                {playing ? "Pause" : "Play"}
              </button>
              <span className="text-[11px] font-mono text-gray-400">
                {displayTime.toFixed(2)}s / {duration.toFixed(2)}s
              </span>
              <span className="text-[10px] text-gray-600">
                {beats.length > 0
                  ? `${beats.length} beats${beatTimes && beatTimes.length > 0 ? " (measured)" : " (from bpm)"}`
                  : "no beat grid on this board"}
              </span>
              <span className="flex-1" />
              <button
                type="button"
                onClick={addKeyframe}
                className="px-2 py-1 bg-gray-800 hover:bg-gray-700 text-gray-200 rounded text-[11px]"
              >
                Add keyframe at playhead
              </button>
              <button
                type="button"
                onClick={scaffoldDownbeats}
                disabled={beats.length === 0}
                className="px-2 py-1 bg-gray-800 hover:bg-gray-700 text-gray-200 rounded text-[11px] disabled:opacity-40"
              >
                Scaffold downbeats
              </button>
              <button
                type="button"
                onClick={saveMotion}
                className="px-2.5 py-1 bg-indigo-600 hover:bg-indigo-500 text-white rounded text-[11px] font-medium"
              >
                {savedMotion ? "Motion saved" : "Save motion to scene"}
              </button>
            </div>
            <div
              ref={trackRef}
              onClick={(e) => seekFromClientX(e.clientX)}
              className="relative h-12 rounded bg-[#12121c] border border-gray-800 cursor-pointer select-none"
            >
              {beats.map((beat, i) => (
                <div
                  key={i}
                  className={`absolute top-0 w-px ${beat.downbeat ? "h-full bg-violet-400/50" : "h-2/3 bg-gray-500/40"}`}
                  style={{ left: pct(beat.t) }}
                />
              ))}
              {keyframes.map((kf) => (
                <button
                  key={kf._id}
                  type="button"
                  onPointerDown={startMarkerDrag(kf._id)}
                  onClick={(e) => e.stopPropagation()}
                  className={`absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-3.5 h-3.5 rotate-45 rounded-[3px] border ${
                    kf._id === selectedId
                      ? "bg-violet-400 border-violet-200"
                      : "bg-indigo-500 border-indigo-300"
                  }`}
                  title={`${kf.t.toFixed(2)}s · ${kf.pose}`}
                />
              ))}
              <div
                className="absolute top-0 h-full w-0.5 bg-amber-300 pointer-events-none"
                style={{ left: pct(displayTime) }}
              />
            </div>
            {selected && (
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2 mt-2 text-[11px] text-gray-300">
                <span className="font-mono text-gray-400">key {selected.t.toFixed(2)}s</span>
                <label className="flex items-center gap-1">
                  x
                  <input
                    type="range"
                    min={-3.2}
                    max={3.2}
                    step={0.1}
                    value={selected.x}
                    onChange={(e) => updateKeyframe(selected._id, { x: Number(e.target.value) })}
                    className="w-20 accent-violet-500"
                  />
                  <span className="font-mono w-8">{selected.x.toFixed(1)}</span>
                </label>
                <label className="flex items-center gap-1">
                  z
                  <input
                    type="range"
                    min={-3.2}
                    max={3.2}
                    step={0.1}
                    value={selected.z}
                    onChange={(e) => updateKeyframe(selected._id, { z: Number(e.target.value) })}
                    className="w-20 accent-violet-500"
                  />
                  <span className="font-mono w-8">{selected.z.toFixed(1)}</span>
                </label>
                <label className="flex items-center gap-1">
                  facing
                  <input
                    type="range"
                    min={0}
                    max={359}
                    step={1}
                    value={selected.facing_deg}
                    onChange={(e) =>
                      updateKeyframe(selected._id, { facing_deg: Number(e.target.value) })
                    }
                    className="w-24 accent-violet-500"
                  />
                  <span className="font-mono w-8">{Math.round(selected.facing_deg)}°</span>
                </label>
                <label className="flex items-center gap-1">
                  pose
                  <select
                    value={selected.pose}
                    onChange={(e) => updateKeyframe(selected._id, { pose: e.target.value })}
                    className="bg-gray-800 border border-gray-700 rounded px-1 py-0.5 text-[11px]"
                  >
                    {MOTION_POSES.map((pose) => (
                      <option key={pose} value={pose}>
                        {pose}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setKeyframes((prev) => prev.filter((kf) => kf._id !== selected._id));
                    setSelectedId(null);
                  }}
                  className="px-2 py-0.5 bg-red-900/40 hover:bg-red-900/60 text-red-300 rounded"
                >
                  Delete key
                </button>
                <span className="text-gray-600">tip: with a key selected, click the floor to place it</span>
              </div>
            )}
          </div>
        )}
        <p className="px-4 pb-3 text-[10px] text-gray-600">
          Drag to orbit, wheel to zoom. Saving writes the shot onto the scene
          as its camera record (numbers the compiler honors, plus a plain-words line) through the
          board's normal save flow. Keyframes drag along the timeline and snap to beats; the
          motion record saves onto the scene the same way.
        </p>
      </div>
    </div>
  );
}
