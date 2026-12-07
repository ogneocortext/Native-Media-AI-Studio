import { useState, useCallback, useEffect } from "react";
import {
  Sparkles,
  Wand2,
  Check,
  Loader2,
  RefreshCw,
  ChevronDown,
  Music2,
  Shield,
  Eye,
  AlertCircle,
  Zap,
  Palette,
  Code2,
  Shuffle,
} from "lucide-react";
import {
  generateVisualizerPreset,
  generateVisualizerPresetAtomic,
  getOllamaModels,
  getBenchmarkResults,
} from "../../../services/api";
import type { AIGeneratedPreset, OllamaModel, OllamaBenchmarkResult } from "../../../services/api";
import type { VisualPreset } from "../aiPresetCatalog";
import { AIPresetGallery } from "./AIPresetGallery";

const TOOL_CAPABLE_MODELS = ["llama3.1:8b", "gemma4:e2b-it-qat", "qwen3.5:4b"];

/**
 * One-click style prompts — each fills the description box with a phrase
 * tuned to the preset schema's vocabulary (style names, moods, reactivity).
 * The user can still edit before generating; Shuffle picks one at random.
 */
const STYLE_TEMPLATES: { label: string; prompt: string }[] = [
  {
    label: "Phonk Grid",
    prompt:
      "dark phonk cyberpunk — aggressive red glitch, screen shake on the beat, synthwave grid, high energy",
  },
  {
    label: "Lo-fi Study",
    prompt:
      "calm lo-fi chill — warm analog colors, slow waveform, gentle pulse, low intensity, cozy",
  },
  {
    label: "Synthwave Outrun",
    prompt:
      "synthwave outrun — neon pink and cyan, retro perspective grid, pulsing beat, 80s airbrush sunset",
  },
  {
    label: "Cosmic Drift",
    prompt:
      "ambient space drift — deep galaxy particles, slow rotation, cool blues and purples, minimal and vast",
  },
  {
    label: "Trap Heavy",
    prompt:
      "trap hip-hop — heavy 808 bass shake, dark metallic particles, slow menacing zoom on the beat",
  },
  {
    label: "Neon Rain",
    prompt:
      "cyberpunk neon rain — magenta and cyan glow, glitch postfx, falling rain-like particles, moody",
  },
  {
    label: "Acoustic Warm",
    prompt:
      "acoustic folk — warm earthy tones, soft waveform, gentle motion, fingerpicked intimacy",
  },
  {
    label: "Drum & Bass",
    prompt:
      "drum and bass — fast breakbeat energy, electric blue and orange, rapid particle bursts on the breaks",
  },
  {
    label: "VHS Horror",
    prompt:
      "analog horror — grainy VHS static, desaturated green, slow dread, glitch artifacts, unsettling",
  },
  {
    label: "Kawaii Pop",
    prompt:
      "cute pastel pop — soft pink and mint, bouncy particles, playful rotation, bright and bubbly",
  },
];

interface TrackMeta {
  bpm?: number;
  energy?: number;
  duration_seconds?: number;
  genre?: string;
}

interface AIVisualizerPromptProps {
  onApplyPreset: (preset: VisualPreset) => void;
  trackMeta?: TrackMeta | null;
  trackName?: string;
}

export function AIVisualizerPrompt({
  onApplyPreset,
  trackMeta,
  trackName,
}: AIVisualizerPromptProps) {
  const [description, setDescription] = useState("");
  const [backend, setBackend] = useState<"ollama" | "atomic-chat">("ollama");
  const [model, setModel] = useState("gemma4:e2b-it-qat");
  const [atomicModel, setAtomicModel] = useState("qwen3.5:4b");
  const [models, setModels] = useState<OllamaModel[]>([]);
  const [benchmarks, setBenchmarks] = useState<Record<string, OllamaBenchmarkResult>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [generatedPreset, setGeneratedPreset] = useState<AIGeneratedPreset | null>(null);
  const [showModelPicker, setShowModelPicker] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    getOllamaModels(true)
      .then(async (data) => {
        if (data.length) {
          setModels(data);

          // Fetch benchmarks in parallel
          let benchMap: Record<string, OllamaBenchmarkResult> = {};
          try {
            // API payloads may omit `results` despite the declared type.
            const benchData = (await getBenchmarkResults()) as {
              results?: Record<string, OllamaBenchmarkResult>;
            };
            benchMap = benchData.results ?? {};
            setBenchmarks(benchMap);
          } catch {
            /* no benchmarks yet */
          }

          // Sort by benchmark score desc, then latency asc — best first
          // Verified models first
          const sorted = [...data].sort((a, b) => {
            if (a.verified !== b.verified) return a.verified ? -1 : 1;
            // Benchmark entries are absent for unscored models at runtime.
            const benchA = benchMap[a.name] as OllamaBenchmarkResult | undefined;
            const benchB = benchMap[b.name] as OllamaBenchmarkResult | undefined;
            const sa = a.benchmark?.score ?? benchA?.validation.score ?? -1;
            const sb = b.benchmark?.score ?? benchB?.validation.score ?? -1;
            if (sa !== sb) return sb - sa;
            const la = a.benchmark?.latency_ms ?? benchA?.latency_ms ?? 999999;
            const lb = b.benchmark?.latency_ms ?? benchB?.latency_ms ?? 999999;
            return la - lb;
          });
          setModels(sorted);

          // Prefer verified model with visualizer support
          const visualizerModel = sorted.find((m) => m.verified_features?.includes("visualizer"));
          const toolModel = sorted.find((m) => TOOL_CAPABLE_MODELS.includes(m.name));
          if (visualizerModel) setModel(visualizerModel.name);
          else if (toolModel) setModel(toolModel.name);
          else if (sorted[0]) setModel(sorted[0].name);
        }
      })
      .catch(() => {
        void 0;
      });
  }, []);

  const handleGenerate = useCallback(async () => {
    if (!description.trim()) return;
    setLoading(true);
    setError(null);
    setGeneratedPreset(null);
    try {
      if (backend === "atomic-chat") {
        const result = await generateVisualizerPresetAtomic(
          description,
          atomicModel,
          0.7,
          trackMeta ?? undefined,
        );
        setGeneratedPreset(result.preset);
      } else {
        const result = await generateVisualizerPreset(
          description,
          model,
          0.7,
          trackMeta ?? undefined,
        );
        setGeneratedPreset(result.preset);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Generation failed");
    } finally {
      setLoading(false);
    }
  }, [description, model, atomicModel, backend, trackMeta]);

  const handleApply = useCallback(() => {
    console.log("[AIVisualizerPrompt] handleApply called, generatedPreset:", !!generatedPreset);
    if (!generatedPreset) return;
    onApplyPreset(generatedPreset as unknown as VisualPreset);
    setRefreshKey((k) => k + 1);
    setGeneratedPreset(null);
    setDescription("");
  }, [generatedPreset, onApplyPreset]);

  const hasTrack = trackMeta && (trackMeta.bpm ?? trackMeta.energy !== undefined);

  const presetSummary = generatedPreset
    ? [
        { label: "Style", value: generatedPreset.visualizer.style },
        {
          label: "Colors",
          value: `${generatedPreset.theme.primary}, ${generatedPreset.theme.secondary}`,
        },
        {
          label: "Intensity",
          value: `${Math.round(((generatedPreset.visualizer.intensity as number | undefined) ?? 0.5) * 100)}%`,
        },
        { label: "Particles", value: generatedPreset.visualizer.particleCount.toString() },
        { label: "Lyrics", value: generatedPreset.lyrics.style },
        { label: "Bass React", value: generatedPreset.audioReactivity.bass },
      ].filter((v) => v.value)
    : [];

  return (
    <div className="viz-ai-panel">
      <div className="viz-ai-header">
        <Sparkles size={16} />
        <span>AI Visualizer</span>
        <div className="viz-ai-backend-toggle">
          <button
            data-testid="viz-ai-backend-ollama"
            className={`viz-ai-backend-btn ${backend === "ollama" ? "active" : ""}`}
            onClick={() => setBackend("ollama")}
            title="Ollama (gemma4 / qwen3.5)"
          >
            Ollama
          </button>
          <button
            data-testid="viz-ai-backend-atomic-chat"
            className={`viz-ai-backend-btn ${backend === "atomic-chat" ? "active" : ""}`}
            onClick={() => setBackend("atomic-chat")}
            title="Atomic Chat (Qwen via port 1337)"
          >
            Atomic Chat
          </button>
        </div>
      </div>

      {hasTrack && (
        <div className="viz-ai-track-context">
          <Music2 size={12} />
          <span>{trackName ?? "Loaded track"}</span>
          {trackMeta.bpm && <span className="viz-ai-track-stat">{trackMeta.bpm} BPM</span>}
          {trackMeta.energy !== undefined && (
            <span className="viz-ai-track-stat">
              {trackMeta.energy > 0.6 ? "high" : trackMeta.energy < 0.35 ? "low" : "med"} energy
            </span>
          )}
        </div>
      )}

      <div className="viz-ai-input-row">
        <textarea
          data-testid="viz-ai-input"
          className="viz-ai-input"
          placeholder="Describe your visual style... e.g. 'dark phonk with aggressive red glitch and screen shake on the beat'"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void handleGenerate();
          }}
          rows={3}
        />
      </div>

      <div className="viz-ai-templates">
        {STYLE_TEMPLATES.map((t) => (
          <button
            key={t.label}
            className="viz-ai-template-chip"
            title={t.prompt}
            onClick={() => setDescription(t.prompt)}
          >
            {t.label}
          </button>
        ))}
        <button
          className="viz-ai-template-chip viz-ai-template-shuffle"
          title="Fill a random style prompt"
          aria-label="Random style prompt"
          onClick={() => {
            const pick = STYLE_TEMPLATES[Math.floor(Math.random() * STYLE_TEMPLATES.length)];
            setDescription(pick.prompt);
          }}
        >
          <Shuffle size={11} />
        </button>
      </div>

      <div className="viz-ai-controls">
        <div className="viz-ai-model-wrap">
          {backend === "ollama" ? (
            <>
              <button
                className="viz-ai-model-btn"
                onClick={() => setShowModelPicker(!showModelPicker)}
                title="Select model"
              >
                <Wand2 size={12} />
                <span>{model}</span>
                <ChevronDown size={10} />
              </button>
              {showModelPicker && (
                <div className="viz-ai-model-dropdown">
                  {models.length === 0 ? (
                    <div className="viz-ai-model-empty">No verified models loaded</div>
                  ) : (
                    models.map((m) => {
                      const bench = benchmarks[m.name] as OllamaBenchmarkResult | undefined;
                      const score = bench?.validation.score ?? m.benchmark?.score ?? null;
                      const latency = bench?.latency_ms ?? m.benchmark?.latency_ms ?? null;
                      const success = bench?.success ?? m.benchmark?.success ?? null;
                      let badge = "";
                      if (score !== null && score >= 0) {
                        const s = Math.round(score);
                        const ok = success === false ? "✗" : s >= 70 ? "✓" : s >= 40 ? "~" : "✗";
                        badge = ` [${ok} ${s}/100${latency ? ` ${(latency / 1000).toFixed(1)}s` : ""}]`;
                      } else if (score === null) {
                        badge = " [—]";
                      }
                      const isBest = models[0]?.name === m.name && score !== null && score >= 60;
                      return (
                        <button
                          key={m.name}
                          className={`viz-ai-model-option ${m.name === model ? "active" : ""}`}
                          onClick={() => {
                            setModel(m.name);
                            setShowModelPicker(false);
                          }}
                        >
                          <span>
                            {m.name}
                            {m.verified ? " ✅" : " ⚠️"}
                            {badge}
                          </span>
                          {isBest && (
                            <span
                              className="viz-ai-badge"
                              style={{ color: "#fbbf24" }}
                              title="Best"
                            >
                              ★ Best
                            </span>
                          )}
                          {m.verified && (
                            <span className="viz-ai-badge" title="Verified">
                              <Shield />
                            </span>
                          )}
                          {!m.verified && m.broken_reason && (
                            <span className="viz-ai-badge" title={m.broken_reason}>
                              <AlertCircle />
                            </span>
                          )}
                          {m.verified_features?.includes("visualizer") && (
                            <span className="viz-ai-badge" title="Visualizer">
                              <Palette />
                            </span>
                          )}
                          {m.verified_features?.includes("blender") && (
                            <span className="viz-ai-badge" title="Blender">
                              <Code2 />
                            </span>
                          )}
                          {m.supportsVision && (
                            <span className="viz-ai-badge" title="Vision">
                              <Eye />
                            </span>
                          )}
                          {m.supportsTools && (
                            <span className="viz-ai-badge" title="Tools">
                              <Zap />
                            </span>
                          )}
                          {m.performance?.vision_latency_sec && (
                            <span className="viz-ai-vram">
                              👁 ~{m.performance.vision_latency_sec}s
                            </span>
                          )}
                        </button>
                      );
                    })
                  )}
                </div>
              )}
            </>
          ) : (
            <>
              <label className="viz-ai-model-label">Atomic Chat model</label>
              <input
                className="viz-ai-model-input"
                value={atomicModel}
                onChange={(e) => setAtomicModel(e.target.value)}
                placeholder="qwen3.5:4b"
                title="Model name served by Atomic Chat (port 1337)"
              />
            </>
          )}
        </div>

        <button
          data-testid="viz-ai-generate"
          className="viz-ai-generate-btn"
          onClick={() => void handleGenerate()}
          disabled={loading || !description.trim()}
        >
          {loading ? <Loader2 size={14} className="spin" /> : <Wand2 size={14} />}
          <span>{loading ? "Generating..." : "Generate"}</span>
        </button>
      </div>

      {error && <div className="viz-ai-error">{error}</div>}

      {generatedPreset && (
        <div className="viz-ai-preview">
          <div className="viz-ai-preview-header">
            <span className="viz-ai-preview-name">{generatedPreset.name}</span>
            <span className="viz-ai-preview-desc">{generatedPreset.description}</span>
          </div>
          <div className="viz-ai-summary">
            {presetSummary.map((s) => (
              <div key={s.label} className="viz-ai-summary-item">
                <span className="viz-ai-summary-label">{s.label}</span>
                <span className="viz-ai-summary-value">{s.value}</span>
              </div>
            ))}
          </div>
          <div className="viz-ai-preview-actions">
            <button data-testid="viz-ai-apply" className="viz-ai-apply-btn" onClick={handleApply}>
              <Check size={14} />
              <span>Apply</span>
            </button>
            <button
              data-testid="viz-ai-regenerate"
              className="viz-ai-regen-btn"
              onClick={() => void handleGenerate()}
              disabled={loading}
            >
              <RefreshCw size={12} />
              <span>Regenerate</span>
            </button>
          </div>
        </div>
      )}

      <div className="viz-ai-gallery-wrap">
        <AIPresetGallery onApplyPreset={onApplyPreset} refreshKey={refreshKey} />
      </div>
    </div>
  );
}
