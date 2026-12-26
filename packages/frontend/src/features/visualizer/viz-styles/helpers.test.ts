import { describe, it, expect } from "vitest";
import * as THREE from "three";
import {
  getStemEnergy,
  isWebGPURendererInstance,
  setPositionAttribute,
} from "./helpers";
import type { StemAnalysisData } from "../types";

describe("getStemEnergy", () => {
  const makeStem = (
    energy_curve: number[],
    duration: number,
    overrides: Partial<StemAnalysisData["vocals"]> = {},
  ) => ({
    file: "test.mp3",
    url: "http://localhost/test.mp3",
    duration,
    sample_rate: 44100,
    rms_mean: 0,
    rms_std: 0,
    centroid_mean: 0,
    zcr_mean: 0,
    energy_curve,
    energy_curve_points: energy_curve.length,
    ...overrides,
  });

  it("returns zeros when stems is undefined", () => {
    const result = getStemEnergy(undefined, 0);
    expect(result).toEqual({ vocals: 0, drums: 0, bass: 0, other: 0 });
  });

  it("returns zeros when out is provided but stems is undefined", () => {
    const out = { vocals: 1, drums: 1, bass: 1, other: 1 };
    const result = getStemEnergy(undefined, 0, out);
    expect(result).toBe(out);
    expect(result).toEqual({ vocals: 0, drums: 0, bass: 0, other: 0 });
  });

  it("samples energy curve at elapsed time", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([0.0, 0.5, 1.0], 2),
    };
    // elapsed=0 -> idx 0 -> 0.0
    expect(getStemEnergy(stems, 0).vocals).toBe(0);
    // elapsed=1 -> idx 1 -> 0.5
    expect(getStemEnergy(stems, 1).vocals).toBe(0.5);
    // elapsed=2 -> idx 2 (clamped to last) -> 1.0
    expect(getStemEnergy(stems, 2).vocals).toBe(1.0);
  });

  it("clamps elapsed beyond duration to last curve value", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([0.0, 0.5, 1.0], 2),
    };
    // elapsed=3 > duration=2 -> idx clamped to last -> 1.0
    expect(getStemEnergy(stems, 3).vocals).toBe(1.0);
    // elapsed=10 > duration=2 -> idx clamped to last -> 1.0
    expect(getStemEnergy(stems, 10).vocals).toBe(1.0);
  });

  it("clamps negative elapsed to first curve value", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([0.5, 0.0], 1),
    };
    // elapsed=-1 -> idx clamped to 0 -> 0.5
    expect(getStemEnergy(stems, -1).vocals).toBe(0.5);
    // elapsed=-10 -> idx clamped to 0 -> 0.5
    expect(getStemEnergy(stems, -10).vocals).toBe(0.5);
  });

  it("clamps energy to [0, 1]", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([-0.5, 1.5], 1),
    };
    expect(getStemEnergy(stems, 0).vocals).toBe(0);
    expect(getStemEnergy(stems, 1).vocals).toBe(1);
  });

  it("handles missing individual stems", () => {
    const stems: StemAnalysisData = {
      drums: makeStem([0.25, 0.75], 2),
    };
    const result = getStemEnergy(stems, 1);
    expect(result.vocals).toBe(0);
    expect(result.drums).toBe(0.75);
    expect(result.bass).toBe(0);
    expect(result.other).toBe(0);
  });

  it("handles NaN elapsed", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([0.5], 1),
    };
    expect(getStemEnergy(stems, NaN).vocals).toBe(0);
  });

  it("handles Infinity elapsed", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([0.5], 1),
    };
    expect(getStemEnergy(stems, Infinity).vocals).toBe(0);
  });

  it("handles zero duration", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([0.5], 0),
    };
    expect(getStemEnergy(stems, 0).vocals).toBe(0);
  });

  it("handles empty energy curve", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([], 1),
    };
    expect(getStemEnergy(stems, 0).vocals).toBe(0);
  });

  it("reuses the out parameter", () => {
    const stems: StemAnalysisData = {
      vocals: makeStem([0.3, 0.7], 2),
    };
    const out = { vocals: 0, drums: 0, bass: 0, other: 0 };
    const result = getStemEnergy(stems, 1, out);
    expect(result).toBe(out);
    expect(out.vocals).toBe(0.7);
  });
});

describe("isWebGPURendererInstance", () => {
  it("returns true for WebGPURenderer instance", () => {
    expect(isWebGPURendererInstance({ isWebGPURenderer: true })).toBe(true);
  });

  it("returns false for WebGLRenderer (no isWebGPURenderer)", () => {
    expect(isWebGPURendererInstance({})).toBe(false);
    expect(isWebGPURendererInstance({ isWebGPURenderer: false })).toBe(false);
    expect(isWebGPURendererInstance({ isWebGPURenderer: undefined })).toBe(false);
  });

  it("returns false for null and undefined", () => {
    expect(isWebGPURendererInstance(null)).toBe(false);
    expect(isWebGPURendererInstance(undefined)).toBe(false);
  });

  it("returns false for primitives", () => {
    expect(isWebGPURendererInstance("string")).toBe(false);
    expect(isWebGPURendererInstance(42)).toBe(false);
    expect(isWebGPURendererInstance(true)).toBe(false);
  });
});

describe("setPositionAttribute", () => {
  it("creates new position attribute when none exists", () => {
    const geometry = new THREE.BufferGeometry();
    const values = new Float32Array([0, 0, 0, 1, 0, 0]);
    setPositionAttribute(geometry, values, 2);
    const attr = geometry.getAttribute("position");
    expect(attr).toBeDefined();
    expect(attr.count).toBe(2);
    expect(geometry.drawRange.count).toBe(2);
  });

  it("updates in place when array reference is unchanged", () => {
    const geometry = new THREE.BufferGeometry();
    const values = new Float32Array([0, 0, 0, 1, 0, 0]);
    setPositionAttribute(geometry, values, 2);
    const attrBefore = geometry.getAttribute("position");
    setPositionAttribute(geometry, values, 2);
    const attrAfter = geometry.getAttribute("position");
    // Same attribute object is reused (no new BufferAttribute created)
    expect(attrAfter).toBe(attrBefore);
    expect(geometry.drawRange.count).toBe(2);
  });

  it("flags needsUpdate when the same array is updated in place", () => {
    const geometry = new THREE.BufferGeometry();
    const values = new Float32Array([0, 0, 0, 1, 0, 0]);
    setPositionAttribute(geometry, values, 2);
    const attr = geometry.getAttribute("position") as THREE.BufferAttribute;
    const versionBefore = attr.version;
    values[0] = 5;
    setPositionAttribute(geometry, values, 2);
    // The same-array branch must bump the attribute version, or three.js
    // never re-uploads the mutated positions and per-frame callers (the
    // neural style's connection lines) freeze at first-frame positions.
    expect(attr.version).toBeGreaterThan(versionBefore);
  });

  it("creates new attribute when array reference changes", () => {
    const geometry = new THREE.BufferGeometry();
    const values1 = new Float32Array([0, 0, 0, 1, 0, 0]);
    const values2 = new Float32Array([1, 1, 1, 2, 2, 2]);
    setPositionAttribute(geometry, values1, 2);
    const attrBefore = geometry.getAttribute("position");
    setPositionAttribute(geometry, values2, 2);
    const attrAfter = geometry.getAttribute("position");
    // Different array reference -> new BufferAttribute
    expect(attrAfter).not.toBe(attrBefore);
    expect(geometry.drawRange.count).toBe(2);
  });

  it("sets draw range to count", () => {
    const geometry = new THREE.BufferGeometry();
    const values = new Float32Array([0, 0, 0, 1, 0, 0, 2, 0, 0]);
    setPositionAttribute(geometry, values, 3);
    expect(geometry.drawRange.count).toBe(3);
  });
});
