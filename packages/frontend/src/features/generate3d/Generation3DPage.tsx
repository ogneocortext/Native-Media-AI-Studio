import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useGeneration3D } from "./useGeneration3D";
import { PageHeader } from "./PageHeader";
import { WizardStepper } from "./WizardStepper";
import { ModelSelector } from "./ModelSelector";
import { AdvancedParams } from "./AdvancedParams";
import { PromptSection } from "./PromptSection";
import { CharacterBiblePanel } from "./CharacterBiblePanel";
import { ReferenceImageSection } from "./ReferenceImageSection";
import { GenerateButton } from "./GenerateButton";
import { ResultPanel } from "./ResultPanel";
import { ServiceStatusCard } from "./ServiceStatusCard";
import { GeneratedHistoryCard } from "./GeneratedHistoryCard";
import { RenderingGuideCard } from "./RenderingGuideCard";
import { PipelineCard } from "./PipelineCard";
import { ConfigurationSummary } from "./ConfigurationSummary";
import { getGoGpuSnapshot, generate3DCharacter } from "../../services/api/gpu-3d";
import type { GPUSnapshot, CharacterBuildResponse } from "../../services/api/types";

interface CharBuildState {
  name: string;
  height: number;
  gender: "male" | "female" | "neutral" | "nonbinary";
  character_type: "humanoid" | "avatar_bust" | "creature" | "robot";
  style: "stylized" | "realistic" | "cartoon" | "low_poly" | "cyberpunk";
}

export function Generation3DPage() {
  const navigate = useNavigate();
  const hook = useGeneration3D(navigate);

  // VRAM monitoring during 3D generation — polls go-gpu (:3854) which keeps a
  // ~2s-fresh nvidia-smi ring buffer without blocking the Python event loop.
  const [vram, setVram] = useState<GPUSnapshot | null>(null);
  const [vramInterval, setVramInterval] = useState<ReturnType<typeof setInterval> | null>(null);
  const [vramPollIntervalMs, setVramPollIntervalMs] = useState(2000);

  // Character building state
  const [charBuildState, setCharBuildState] = useState<CharBuildState>({
    name: "",
    height: 1.7,
    gender: "neutral",
    character_type: "humanoid",
    style: "stylized",
  });
  const [charBuildGenerating, setCharBuildGenerating] = useState(false);
  const [charBuildResult, setCharBuildResult] = useState<{
    name: string;
    blend_file: string;
    manifest?: CharacterBuildResponse["manifest"];
  } | null>(null);
  const [charBuildError, setCharBuildError] = useState<string | null>(null);

  useEffect(() => {
    if (!hook.generating) {
      if (vramInterval) {
        clearInterval(vramInterval);
        setVramInterval(null);
      }
      return;
    }

    let cancelled = false;

    const pollAndSchedule = async () => {
      try {
        const snapshot = await getGoGpuSnapshot();
        if (!cancelled) setVram(snapshot);
      } catch {
        // go-gpu briefly unreachable — keep last known snapshot.
      }
    };

    void pollAndSchedule();
    const iv = setInterval(() => void pollAndSchedule(), vramPollIntervalMs);
    setVramInterval(iv);

    return () => {
      cancelled = true;
      clearInterval(iv);
    };
  }, [hook.generating, vramPollIntervalMs]);

  const handleCharacterTemplate = (_prompt: string, bible: string, label: string) => {
    hook.setCharNotes(bible);
    if (!hook.charName.trim()) hook.setCharName(label);
  };

  const handleReset = () => {
    hook.setWizardStep("describe");
    hook.setPrompt("");
    hook.setModel("hunyuan3d_2mini");
    hook.setSteps(15);
    hook.setCharName("");
    hook.setCharNotes("");
    hook.setSeed(42);
    hook.setGenMode("text");
    hook.handleReferenceFile(null);
    hook.setError(null);
    hook.setResult(null);
    hook.setGenTiming(null);
  };

  const handleCharBuild = async () => {
    setCharBuildGenerating(true);
    setCharBuildError(null);
    setCharBuildResult(null);
    try {
      const data: CharacterBuildResponse = await generate3DCharacter({
        name: charBuildState.name,
        height: charBuildState.height,
        gender: charBuildState.gender,
        character_type: charBuildState.character_type,
        style: charBuildState.style,
      });
      if (!data.success) {
        setCharBuildError(data.error ?? "Character build failed");
        return;
      }
      setCharBuildResult({
        name: data.name,
        blend_file: data.blend_file,
        manifest: data.manifest,
      });
    } catch (err: unknown) {
      setCharBuildError(err instanceof Error ? err.message : "Character build failed");
    } finally {
      setCharBuildGenerating(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-8">
      <PageHeader hook={hook} />
      <WizardStepper step={hook.wizardStep} onStepChange={hook.setWizardStep} />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-8">
          {hook.wizardStep === "describe" && (
            <>
              <div className="bg-gray-800 rounded-xl border border-gray-700">
                <div className="p-5 border-b border-gray-700">
                  <h2 className="text-sm font-semibold text-gray-200">Prompt</h2>
                  <p className="text-xs text-gray-400 mt-1">
                    Start with what you want to build. Pick a template or write your own prompt,
                    then lock the character identity if this is a recurring subject.
                  </p>
                </div>
                <div className="p-5">
                  <PromptSection
                    prompt={hook.prompt}
                    setPrompt={hook.setPrompt}
                    wordCount={hook.wordCount}
                    genMode={hook.genMode}
                    setGenMode={hook.setGenMode}
                    onCharacterTemplateSelect={handleCharacterTemplate}
                  />
                </div>
              </div>

              <div className="bg-gray-800 rounded-xl border border-gray-700">
                <div className="p-5 border-b border-gray-700">
                  <h2 className="text-sm font-semibold text-gray-200">Character Bible</h2>
                  <p className="text-xs text-gray-400 mt-1">
                    Optional but recommended for characters. This bibles the model so reruns stay
                    consistent across shots.
                  </p>
                </div>
                <div className="p-5">
                  <CharacterBiblePanel hook={hook} />
                </div>
              </div>

              <ReferenceImageSection hook={hook} />

              <div className="flex justify-end">
                <button
                  onClick={() => hook.setWizardStep("style")}
                  disabled={!hook.prompt.trim() || hook.wordCount > 75}
                  className="px-4 py-2 bg-violet-600 hover:bg-violet-500 disabled:bg-gray-700 disabled:text-gray-400 text-white rounded-lg border border-violet-500 transition-colors"
                >
                  Next: Style &rarr;
                </button>
              </div>
            </>
          )}

          {hook.wizardStep === "style" && (
            <>
              <div className="bg-gray-800 rounded-xl border border-gray-700">
                <div className="p-5 border-b border-gray-700">
                  <h2 className="text-sm font-semibold text-gray-200">Model</h2>
                  <p className="text-xs text-gray-400 mt-1">
                    Pick the model and quality level. Hunyuan3D-2mini is the safe default for 8GB
                    VRAM.
                  </p>
                </div>
                <div className="p-5">
                  <ModelSelector hook={hook} />
                </div>
              </div>

              <div className="bg-gray-800 rounded-xl border border-gray-700">
                <div className="p-5 border-b border-gray-700">
                  <h2 className="text-sm font-semibold text-gray-200">Advanced Parameters</h2>
                  <p className="text-xs text-gray-400 mt-1">
                    Fine-tune generation behavior. Leave these at defaults unless you know what
                    you&apos;re changing.
                  </p>
                </div>
                <div className="p-5">
                  <AdvancedParams hook={hook} />
                </div>
              </div>

              <div className="flex justify-between">
                <button
                  onClick={() => hook.setWizardStep("describe")}
                  className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-gray-200 rounded-lg border border-gray-600 transition-colors"
                >
                  &larr; Back
                </button>
                <button
                  onClick={() => hook.setWizardStep("generate")}
                  className="px-4 py-2 bg-violet-600 hover:bg-violet-500 text-white rounded-lg border border-violet-500 transition-colors"
                >
                  Next: Generate &rarr;
                </button>
              </div>
            </>
          )}

          {hook.wizardStep === "generate" && (
            <>
              <ConfigurationSummary hook={hook} />

              <div className="bg-gray-800 rounded-xl border border-gray-700">
                <div className="p-5 border-b border-gray-700">
                  <h2 className="text-sm font-semibold text-gray-200">Generate</h2>
                  <p className="text-xs text-gray-400 mt-1">
                    Ready to render. Keep this tab open; VRAM swapping may pause Ollama while the
                    model loads.
                  </p>
                  {vram && (
                    <div className="mt-3 bg-gray-900/50 rounded-lg border border-gray-700 p-2">
                      <div className="flex items-center justify-between text-xs text-gray-300 mb-1">
                        <span>VRAM</span>
                        <span>
                          {vram.memory_used_mb.toFixed(0)}MB /{" "}
                          {vram.memory_total_mb.toFixed(0)}MB
                        </span>
                      </div>
                      <div className="w-full bg-gray-700 rounded-full h-2 overflow-hidden">
                        <div
                          className="h-full bg-violet-500 rounded-full transition-all duration-1000"
                          style={{
                            width: `${Math.min(100, vram.memory_percent)}%`,
                          }}
                        />
                      </div>
                      <div className="flex items-center gap-4 text-[10px] text-gray-500 mt-1">
                        <span>{vram.temperature_c != null ? `${vram.temperature_c}°C` : "—"}</span>
                        <span>
                          {vram.gpu_utilization != null ? `${vram.gpu_utilization}% util` : "—"}
                        </span>
                        <span>
                          Poll:{" "}
                          <select
                            value={vramPollIntervalMs}
                            onChange={(e) =>
                              setVramPollIntervalMs(Number(e.target.value))
                            }
                            className="bg-gray-800 border border-gray-600 rounded px-1 py-0.5 text-[10px] text-gray-200 focus:ring-1 focus:ring-violet-500"
                          >
                            <option value={1000}>1s</option>
                            <option value={2000}>2s</option>
                            <option value={3000}>3s</option>
                            <option value={5000}>5s</option>
                          </select>
                        </span>
                      </div>
                    </div>
                  )}
                </div>
                <div className="p-5 space-y-4">
                  <GenerateButton hook={hook} />
                  {hook.error && (
                    <div className="bg-red-900/30 border border-red-700 text-red-300 rounded-lg p-3 text-xs">
                      {hook.error}
                    </div>
                  )}
                </div>
              </div>

              {/* Character builder section */}
              <div className="bg-gray-800 rounded-xl border border-gray-700">
                <div className="p-5 border-b border-gray-700">
                  <h2 className="text-sm font-semibold text-gray-200">Build Character (Blender)</h2>
                  <p className="text-xs text-gray-400 mt-1">
                    Create a poseable 3D character using Blender. Result is a .blend file
                    that can be opened in Blender or exported to GLB for the Visualizer.
                  </p>
                </div>
                <div className="p-5 space-y-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div className="flex flex-col gap-2">
                      <label className="text-xs text-gray-400">Name</label>
                      <input
                        type="text"
                        value={charBuildState.name}
                        onChange={(e) =>
                          setCharBuildState((s) => ({ ...s, name: e.target.value }))
                        }
                        className="w-full px-2 py-1 bg-gray-800 border border-gray-700 rounded text-xs text-gray-300 focus:border-violet-500 focus:outline-none"
                        placeholder="Character name"
                      />
                    </div>
                    <div className="flex flex-col gap-2">
                      <label className="text-xs text-gray-400">Height (meters)</label>
                      <input
                        type="number"
                        value={charBuildState.height}
                        onChange={(e) =>
                          setCharBuildState((s) => ({ ...s, height: parseFloat(e.target.value) || 1.7 }))
                        }
                        min="1"
                        max="3"
                        step="0.1"
                        className="w-full px-2 py-1 bg-gray-800 border border-gray-700 rounded text-xs text-gray-300 focus:border-violet-500 focus:outline-none"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="flex flex-col gap-2">
                      <label className="text-xs text-gray-400">Gender</label>
                      <select
                        value={charBuildState.gender}
                        onChange={(e) =>
                          setCharBuildState((s) => ({
                            ...s,
                            gender: e.target.value as CharBuildState["gender"],
                          }))
                        }
                        className="w-full px-2 py-1 bg-gray-800 border border-gray-700 rounded text-xs text-gray-300 focus:border-violet-500 focus:outline-none"
                      >
                        <option value="neutral">Neutral</option>
                        <option value="male">Male</option>
                        <option value="female">Female</option>
                        <option value="nonbinary">Nonbinary</option>
                      </select>
                    </div>
                    <div className="flex flex-col gap-2">
                      <label className="text-xs text-gray-400">Character Type</label>
                      <select
                        value={charBuildState.character_type}
                        onChange={(e) =>
                          setCharBuildState((s) => ({
                            ...s,
                            character_type: e.target.value as CharBuildState["character_type"],
                          }))
                        }
                        className="w-full px-2 py-1 bg-gray-800 border border-gray-700 rounded text-xs text-gray-300 focus:border-violet-500 focus:outline-none"
                      >
                        <option value="humanoid">Humanoid</option>
                        <option value="avatar_bust">Avatar Bust</option>
                        <option value="creature">Creature</option>
                        <option value="robot">Robot</option>
                      </select>
                    </div>
                  </div>
                  <div className="flex flex-col gap-2">
                    <label className="text-xs text-gray-400">Style</label>
                    <select
                      value={charBuildState.style}
                      onChange={(e) =>
                        setCharBuildState((s) => ({
                          ...s,
                          style: e.target.value as CharBuildState["style"],
                        }))
                      }
                      className="w-full px-2 py-1 bg-gray-800 border border-gray-700 rounded text-xs text-gray-300 focus:border-violet-500 focus:outline-none"
                    >
                      <option value="stylized">Stylized</option>
                      <option value="realistic">Realistic</option>
                      <option value="cartoon">Cartoon</option>
                      <option value="low_poly">Low Poly</option>
                      <option value="cyberpunk">Cyberpunk</option>
                    </select>
                  </div>
                  <button
                    onClick={() => void handleCharBuild()}
                    disabled={charBuildGenerating}
                    className="w-full py-2 bg-green-600 hover:bg-green-500 disabled:bg-gray-600 disabled:text-gray-400 text-white rounded-xl font-medium flex items-center justify-center gap-2"
                  >
                    {charBuildGenerating ? (
                      <>
                        <svg
                          className="w-4 h-4 animate-spin"
                          xmlns="http://www.w3.org/2000/svg"
                          fill="none"
                          viewBox="0 0 24 24"
                        >
                          <circle className="opacity-25" cx="12" cy="12" r="10" />
                          <path
                            className="opacity-75"
                            fill="currentColor"
                            d="M4 12a8 8 0 018-8V0A5 5 0 003 9a5 5 0 002 1z"
                          />
                        </svg>
                        Building character...
                      </>
                    ) : "Build Character"}
                  </button>
                  {charBuildError && (
                    <div className="bg-red-900/30 border border-red-700 text-red-300 rounded-lg p-3 text-xs">
                      {charBuildError}
                    </div>
                  )}
                  {charBuildResult && (
                    <div className="bg-green-900/30 border border-green-700 text-green-300 rounded-lg p-3 text-xs">
                      <div className="flex items-start gap-3">
                        <span className="text-green-400">✓</span>
                        <div>
                          <p className="font-semibold text-sm">Character built: {charBuildResult.name}</p>
                          <p className="text-xs text-gray-400 mt-1">
                            Blend file: {charBuildResult.blend_file}
                          </p>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <ResultPanel hook={hook} />

              <div className="flex justify-between">
                <button
                  onClick={handleReset}
                  className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-gray-200 rounded-lg border border-gray-600 transition-colors"
                >
                  ↺ Start Over
                </button>
                <button
                  onClick={() => hook.setWizardStep("style")}
                  className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-gray-200 rounded-lg border border-gray-600 transition-colors"
                >
                  &larr; Back to Style
                </button>
              </div>
            </>
          )}
        </div>

        <div className="space-y-6">
          <ServiceStatusCard hook={hook} />
          <PipelineCard />
          {hook.wizardStep === "describe" && (
            <>
              <GeneratedHistoryCard hook={hook} />
              <RenderingGuideCard />
            </>
          )}
          {hook.wizardStep === "style" && <RenderingGuideCard />}
        </div>
      </div>
    </div>
  );
}
