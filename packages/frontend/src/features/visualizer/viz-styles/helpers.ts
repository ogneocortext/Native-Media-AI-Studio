import { useEffect } from "react";
import * as THREE from "three";
import {
  getSectionColor as getSectionColorHelper,
  getSectionIntensity as getSectionIntensityHelper,
} from "../sectionHelpers";
import type { StemAnalysisData } from "../types";

/** Any three.js resource with a dispose() method. */
export interface Disposable {
  dispose?: () => void;
}

/**
 * R3F's `gl` is a `WebGPURenderer` when the opt-in `gl` factory ran
 * (see `webgpu/WebGPURendererDetector.ts`), otherwise a `WebGLRenderer`.
 * `isWebGPURenderer` only exists on the WebGPU renderer, so probe it through
 * this narrow shape instead of casting `gl` to `any`.
 */
export function isWebGPURendererInstance(gl: unknown): boolean {
  return (
    typeof gl === "object" &&
    gl !== null &&
    (gl as { isWebGPURenderer?: unknown }).isWebGPURenderer === true
  );
}

/**
 * Dispose manually-created three.js resources when the owning component unmounts.
 *
 * Why this is needed: R3F only auto-disposes objects *it* created from JSX
 * (`<meshStandardMaterial />`). Materials/geometries we build ourselves (via
 * `useMemo`) and hand over with `<primitive object={mat} attach="material" />`
 * or as `material={m}` / `geometry={g}` props are never disposed. Style
 * switches unmount whole scene subtrees, so without this every preset change
 * leaks a compiled shader program + GPU buffers until the context dies
 * (a long session accumulates one leak per switch).
 *
 * Safe to pass a module-scoped shared resource (e.g. the particle texture):
 * only call this for instances the component owns.
 */
export function useDisposeOnUnmount(...resources: (Disposable | null | undefined)[]): void {
  useEffect(() => {
    return () => {
      for (const resource of resources) {
        try {
          resource?.dispose?.();
        } catch {
          /* already disposed / renderer gone */
        }
      }
    };
    // Deliberately keyed on the resources themselves: they are useMemo'd, so
    // their identity only changes when the resource is rebuilt.
  }, resources);
}

/**
 * Remove a geometry attribute created per-frame-safe: replaces the attribute
 * only when its array length changed, otherwise updates in place. Per-frame
 * `setAttribute(new Float32BufferAttribute(...))` churns a GPU buffer per frame
 * (three's attribute cache is a WeakMap, so orphaned buffers are never freed).
 */
export function setPositionAttribute(
  geometry: THREE.BufferGeometry,
  values: Float32Array,
  count: number,
): void {
  const existing = geometry.getAttribute("position") as THREE.BufferAttribute | undefined;
  if (existing?.array === values) {
    // The caller mutated the shared array in place; without needsUpdate
    // three.js keeps the first-uploaded buffer and the geometry freezes
    // at its first-frame positions.
    existing.needsUpdate = true;
    geometry.setDrawRange(0, count);
    return;
  }
  geometry.setAttribute("position", new THREE.BufferAttribute(values, 3));
  geometry.setDrawRange(0, count);
}

/** Get color based on current LRC section */
export function getSectionColor(section: string, meshColor: string): THREE.Color {
  return new THREE.Color(getSectionColorHelper(section, meshColor));
}

/** Get intensity multiplier based on section */
export function getSectionIntensity(section: string): number {
  return getSectionIntensityHelper(section);
}

/** Sample a single stem energy curve at a given elapsed time. Hoisted to module
 *  scope so it isn't recreated on every `getStemEnergy` call (this runs at 60fps
 *  in every style that has stems wired up). */
function sampleStemEnergy(curve: number[] | undefined, elapsed: number, duration: number | undefined): number {
  if (!curve || curve.length === 0 || !Number.isFinite(elapsed) || !duration || duration <= 0)
    return 0;
  const idx = Math.min(
    curve.length - 1,
    Math.max(0, Math.floor((elapsed / duration) * curve.length)),
  );
  return Math.min(1, Math.max(0, curve[idx] ?? 0));
}

/** Sample per-stem energy at a given elapsed time, with safe fallbacks. */
export function getStemEnergy(
  stems: StemAnalysisData | undefined,
  elapsed: number,
  out?: { vocals: number; drums: number; bass: number; other: number },
): { vocals: number; drums: number; bass: number; other: number } {
  // `out` lets the per-frame callers reuse one object instead of allocating a
  // fresh result every frame — this ran at 60 fps in every style that has
  // stems wired up, pure GC churn for a 4-field record.
  const target = out ?? { vocals: 0, drums: 0, bass: 0, other: 0 };
  if (!stems) {
    target.vocals = 0;
    target.drums = 0;
    target.bass = 0;
    target.other = 0;
    return target;
  }

  target.vocals = sampleStemEnergy(stems.vocals?.energy_curve, elapsed, stems.vocals?.duration);
  target.drums = sampleStemEnergy(stems.drums?.energy_curve, elapsed, stems.drums?.duration);
  target.bass = sampleStemEnergy(stems.bass?.energy_curve, elapsed, stems.bass?.duration);
  target.other = sampleStemEnergy(stems.other?.energy_curve, elapsed, stems.other?.duration);
  return target;
}
