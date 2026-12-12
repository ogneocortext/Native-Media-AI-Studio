/**
 * Per-track parametric EQ built on native Web Audio API `BiquadFilterNode`.
 *
 * AI-agent contract:
 *  - `createEQ(ctx, bands)` → `{ input, output, filters, setBands, applyPreset, dispose }`
 *  - `input` connects to the audio source; `output` connects to the analyser/gain chain
 *  - `setBands(bands)` and `applyPreset(name)` are safe to call from any agent/tool
 *  - Band config is plain JSON: `{ id, type, frequency, Q, gain }`
 *  - Live updates are smoothed with `setTargetAtTime` (no zipper noise on
 *    slider drags / preset jumps), and an auto-preamp on `input` compensates
 *    the worst-case cumulative boost so stacked boosts cannot clip the
 *    destination (T-PLT-146; baseline + findings in
 *    docs/knowledge-library/technical/visualizer-eq-baseline-bands-smoothing-and-auto-preamp-headroom-2026.md)
 *
 * Reference:
 *  - MDN BiquadFilterNode: https://developer.mozilla.org/en-US/docs/Web/API/BiquadFilterNode
 *  - Tone.js EQ3: https://tonejs.github.io/docs/14.7.39/EQ3
 *  - Audio EQ Cookbook (W3C): https://www.w3.org/TR/audio-eq-cookbook/
 */

export type EQBandType = "lowshelf" | "highshelf" | "peaking";

export interface EQBand {
  /** Stable id for React keys / agent patches. */
  id: string;
  /** Filter type. */
  type: EQBandType;
  /** Center / cutoff frequency in Hz. */
  frequency: number;
  /** Q factor. For peaking it controls bandwidth; for shelves it sets the
   * slope (Audio EQ Cookbook shelf-slope S) — most UIs fix it at 0.7. */
  Q: number;
  /** Boost / cut in dB. */
  gain: number;
}

export interface EQInstance {
  /** Connect your source here. */
  input: GainNode;
  /** Connect this to the analyser or next effect. */
  output: GainNode;
  /** Ordered filter nodes. */
  filters: BiquadFilterNode[];
  /** Replace the active band set atomically. */
  setBands(bands: EQBand[]): void;
  /** Apply a named preset. */
  applyPreset(name: string): void;
  /** Currently applied auto-preamp, in dB (≤ 0; 0 = unity/no compensation). */
  getPreampDb(): number;
  /** Release nodes from the graph. */
  dispose(): void;
}

export type EQPresets = Record<string, EQBand[]>;

/** Studio-friendly starting points. */
export const DEFAULT_EQ_PRESETS: EQPresets = {
  flat: [],

  warm: [
    { id: "low", type: "lowshelf", frequency: 80, Q: 0.7, gain: 3 },
    { id: "lowMid", type: "peaking", frequency: 250, Q: 0.8, gain: 2 },
    { id: "high", type: "highshelf", frequency: 12000, Q: 0.7, gain: -2 },
  ],

  bright: [
    { id: "low", type: "lowshelf", frequency: 80, Q: 0.7, gain: -2 },
    { id: "highMid", type: "peaking", frequency: 4000, Q: 1.0, gain: 3 },
    { id: "high", type: "highshelf", frequency: 12000, Q: 0.7, gain: 4 },
  ],

  vocalPresence: [
    { id: "low", type: "lowshelf", frequency: 100, Q: 0.7, gain: -3 },
    { id: "lowMid", type: "peaking", frequency: 250, Q: 1.2, gain: -2 },
    { id: "presence", type: "peaking", frequency: 3000, Q: 1.4, gain: 4 },
    { id: "air", type: "highshelf", frequency: 10000, Q: 0.7, gain: 2 },
  ],

  bassBoost: [
    { id: "sub", type: "lowshelf", frequency: 60, Q: 0.7, gain: 6 },
    { id: "low", type: "peaking", frequency: 120, Q: 0.9, gain: 4 },
    { id: "high", type: "highshelf", frequency: 10000, Q: 0.7, gain: -3 },
  ],

  aiStudio: [
    { id: "sub", type: "lowshelf", frequency: 60, Q: 0.7, gain: 2 },
    { id: "low", type: "peaking", frequency: 100, Q: 0.8, gain: 1 },
    { id: "lowMid", type: "peaking", frequency: 250, Q: 1.0, gain: -1 },
    { id: "presence", type: "peaking", frequency: 3000, Q: 1.2, gain: 2 },
    { id: "air", type: "highshelf", frequency: 10000, Q: 0.7, gain: 1.5 },
  ],
};

/** Safe dB range for UI controls. */
export const EQ_MIN_DB = -12;
export const EQ_MAX_DB = 12;
export const EQ_DEFAULT_FREQUENCIES = [80, 250, 1000, 4000, 12000] as const;
export type EQFrequency = (typeof EQ_DEFAULT_FREQUENCIES)[number];

/** Parameter-smoothing time constant (seconds) for live band updates.
 * 20ms is the consensus de-zipper range for UI-driven AudioParam changes
 * (transparent de-clicking without smearing fast moves). */
export const EQ_SMOOTH_TIME_CONSTANT = 0.02;

/** Sanitization bounds applied to every band in `setBands` (and thus presets). */
export const EQ_MIN_HZ = 10;
export const EQ_MAX_Q = 40;

/** Clamp a band gain into safe hearing / DSP range. */
export function clampGain(gain: number): number {
  return Math.max(EQ_MIN_DB, Math.min(EQ_MAX_DB, Number.isFinite(gain) ? gain : 0));
}

function sanitizeBand(band: EQBand, sampleRate: number): EQBand {
  const maxHz = Math.min(20000, sampleRate * 0.49);
  return {
    ...band,
    frequency: Number.isFinite(band.frequency)
      ? Math.max(EQ_MIN_HZ, Math.min(maxHz, band.frequency))
      : 1000,
    Q: Number.isFinite(band.Q) ? Math.max(0.0001, Math.min(EQ_MAX_Q, band.Q)) : 1,
    gain: clampGain(band.gain),
  };
}

/** Snap near-zero gains to exact 0 so sliders find center detent easily.
 * UI affordance only — the engine itself accepts any gain in range. */
export function snapGainToCenter(gain: number, epsilon = 0.4): number {
  return Math.abs(gain) <= epsilon ? 0 : gain;
}

/**
 * Panel-facing EQ handle that exists before the audio graph does (T-PLT-151).
 *
 * The Master EQ panel mounts when a track is selected, but the shared
 * AudioContext (and its EQ instance) is created lazily on first play.
 * Bands set in that window used to land on a null ref and vanish: the
 * panel showed the preset, the graph started flat. This handle queues
 * the latest band set and forwards it once an instance attaches, so
 * pre-play settings survive graph creation. `pendingBands()` is what
 * the graph seeds `createEQ` with; `attach(null)` on context teardown
 * keeps the queue for the rebuilt graph.
 */
export interface PendingEQHandle {
  setBands(bands: EQBand[]): void;
  applyPreset(name: string): void;
  getPreampDb(): number;
  /** Latest queued band set (a copy; safe to hand to `createEQ`). */
  pendingBands(): EQBand[];
  /** Bind the live instance, or null when its context is torn down. */
  attach(instance: EQInstance | null): void;
}

export function createPendingEQHandle(): PendingEQHandle {
  let queued: EQBand[] = [];
  let instance: EQInstance | null = null;
  const setBands = (bands: EQBand[]) => {
    queued = bands.map((b) => ({ ...b }));
    instance?.setBands(queued);
  };
  return {
    setBands,
    applyPreset(name: string) {
      const preset = DEFAULT_EQ_PRESETS[name] as EQBand[] | undefined;
      if (!preset) return;
      setBands(preset);
    },
    getPreampDb: () => instance?.getPreampDb() ?? 0,
    pendingBands: () => queued.map((b) => ({ ...b })),
    attach(next: EQInstance | null) {
      instance = next;
    },
  };
}

/** Create a per-track EQ chain.
 *
 *  Audio graph:
 *    input → filter1 → filter2 → … → output
 *
 *  Caller wiring:
 *    source.connect(eq.input)
 *    eq.output.connect(analyser)
 */
export function createEQ(ctx: AudioContext, bands: EQBand[] = []): EQInstance {
  const input = ctx.createGain();
  const output = ctx.createGain();
  const filters: BiquadFilterNode[] = [];
  let preampGain = 1;

  const syncFilters = (next: EQBand[]) => {
    // Remove excess filters
    while (filters.length > next.length) {
      // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
      const f = filters.pop()!;
      try {
        f.disconnect();
      } catch {
        // already disconnected
      }
    }

    // Reuse existing + add new
    for (let i = 0; i < next.length; i++) {
      const b = next[i];
      // Sparse indexing: filters may be shorter than next at runtime.
      let filter = filters[i] as BiquadFilterNode | undefined;
      if (!filter) {
        filter = new BiquadFilterNode(ctx, {
          type: b.type,
          frequency: b.frequency,
          Q: b.Q,
          gain: b.gain,
        });
        filters.push(filter);
      } else {
        // Live update of an existing node: smooth every AudioParam so
        // slider drags and preset jumps don't zipper/click. `type` is an
        // enum setting with no ramp equivalent — direct assignment stands.
        const now = ctx.currentTime;
        filter.type = b.type;
        filter.frequency.setTargetAtTime(b.frequency, now, EQ_SMOOTH_TIME_CONSTANT);
        filter.Q.setTargetAtTime(b.Q, now, EQ_SMOOTH_TIME_CONSTANT);
        filter.gain.setTargetAtTime(b.gain, now, EQ_SMOOTH_TIME_CONSTANT);
      }
    }

    // Rewire: input → filters… → output
    try {
      input.disconnect();
    } catch {
      // already disconnected
    }
    let prev = input;
    for (const f of filters) {
      prev.connect(f);
      prev = f;
    }
    prev.connect(output);
  };

  /** Worst-case combined gain across the audible band, from the filters'
   * own `getFrequencyResponse` curves multiplied together (the standard
   * way to measure stacked-boost peak, incl. adjacent-band overlap). */
  const computePreampGain = (): number => {
    if (filters.length === 0) return 1;
    const points = 64;
    const freqs = new Float32Array(points);
    for (let i = 0; i < points; i++) {
      freqs[i] = 20 * Math.pow(1000, i / (points - 1)); // 20 Hz..20 kHz, log-spaced
    }
    const combined = new Float32Array(points).fill(1);
    const mag = new Float32Array(points);
    const phase = new Float32Array(points);
    for (const f of filters) {
      f.getFrequencyResponse(freqs, mag, phase);
      for (let i = 0; i < points; i++) combined[i] *= mag[i];
    }
    let peak = 1;
    for (const m of combined) if (m > peak) peak = m;
    return peak > 1 ? 1 / peak : 1;
  };

  const setBands = (next: EQBand[]) => {
    syncFilters(next.map((b) => sanitizeBand(b, ctx.sampleRate)));
    // Auto-preamp (T-PLT-146): pull the input down by the worst-case
    // cumulative boost so stacked bands cannot clip the destination.
    // Cuts-only settings measure peak <= 1, so preamp stays at unity and
    // loudness is untouched. Smoothed like every other live param.
    preampGain = computePreampGain();
    input.gain.setTargetAtTime(preampGain, ctx.currentTime, EQ_SMOOTH_TIME_CONSTANT);
  };

  const applyPreset = (name: string) => {
    // Unknown preset names resolve to undefined at runtime.
    const preset = DEFAULT_EQ_PRESETS[name] as EQBand[] | undefined;
    if (!preset) return;
    // Sanitization lives in setBands; presets go through it unchanged.
    setBands(preset);
  };

  const dispose = () => {
    try {
      input.disconnect();
    } catch {
      // ignore
    }
    try {
      output.disconnect();
    } catch {
      // ignore
    }
    for (const f of filters) {
      try {
        f.disconnect();
      } catch {
        // ignore
      }
    }
    filters.length = 0;
  };

  // Initialize with requested bands
  setBands(bands);

  return {
    input,
    output,
    filters,
    setBands,
    applyPreset,
    getPreampDb: () => (preampGain > 0 ? 20 * Math.log10(preampGain) : 0),
    dispose,
  };
}
