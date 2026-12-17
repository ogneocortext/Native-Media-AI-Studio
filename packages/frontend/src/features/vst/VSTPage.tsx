import { useState, useEffect } from "react";
import {
  Cpu,
  Music,
  FolderOpen,
  FileAudio,
  Sparkles,
  PlugZap,
  AlertTriangle,
} from "lucide-react";
import { getApiBase } from "../../services/api/core";
import { fetchWithTimeout } from "../../services/fetchWithTimeout";
import { DS } from "../../styles/designSystem";
import { showToast } from "../../utils/toast";
import { Card } from "../../components/common";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import { VSTPluginCard } from "./components/VSTPluginCard";
import { VSTChainBuilder } from "./components/VSTChainBuilder";
import type { PluginInfo, Chain, ProcessResult } from "./types";
import { formatTime } from "../../utils/format";
import styles from "./VSTPage.module.css";

// Kept as fmtTime for the existing test/vstUtils consumers — same mm:ss
// output as utils/format's formatTime.
export const fmtTime = formatTime;

const api = getApiBase();

/**
 * ProcessResponse.output_path is an absolute path under output/audio/.
 * /api/audio/file/* resolves AUDIO_DIR-relative paths (both / and \\ in the
 * backend path), so strip everything through "output/audio/" when present
 * and fall back to the basename — output_name is validated as a plain
 * filename, so the file always lands directly in AUDIO_DIR.
 */
const audioFileUrl = (outputPath: string): string => {
  const normalized = outputPath.replace(/\\/g, "/");
  const rel =
    /(?:^|\/)output\/audio\/(.+)$/.exec(normalized)?.[1] ??
    normalized.split("/").pop() ??
    "";
  return `/api/audio/file/${rel}`;
};

export function VSTPage() {
  const [plugins, setPlugins] = useState<PluginInfo[]>([]);
  const [chains, setChains] = useState<Chain[]>([]);
  const [selectedPlugin, setSelectedPlugin] = useState<PluginInfo | null>(null);
  const [selectedChain, setSelectedChain] = useState<Chain | null>(null);
  const [activeTab, setActiveTab] = useState<"plugins" | "chains" | "presets">("plugins");
  const [loading, setLoading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [processingChain, setProcessingChain] = useState<string | null>(null);
  const [availableInputs, setAvailableInputs] = useState<string[]>([]);
  const [processingResult, setProcessingResult] = useState<ProcessResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  void processingChain;

  const { refresh: refreshAudioLibrary } = useAudioLibrary();

  useEffect(() => {
    void loadAll();
  }, []);

  const loadAll = async (): Promise<void> => {
    setLoading(true);
    try {
      const [pluginsRes, chainsRes] = await Promise.all([
        fetchWithTimeout(`${api}/api/vst/plugins`, { timeout: 10000 }).then(async (r) => (await r.json()) as { plugins: PluginInfo[] }),
        fetchWithTimeout(`${api}/api/vst/chains`, { timeout: 10000 }).then(async (r) => (await r.json()) as { chains: Chain[] }),
      ]);
      setPlugins(pluginsRes.plugins);
      setChains(chainsRes.chains);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(`Failed to load VST data: ${msg}`);
      showToast(`Failed to load VST data: ${msg}`, "error");
    } finally {
      setLoading(false);
    }
  };

  const scanPlugins = async (): Promise<void> => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchWithTimeout(`${api}/api/vst/scan`, { method: "GET", timeout: 30000 });
      const data = await res.json() as { plugins: PluginInfo[] };
      setPlugins(data.plugins);
      showToast(`Scanned ${data.plugins.length} plugins`, "success");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(`Scan failed: ${msg}`);
      showToast(`Scan failed: ${msg}`, "error");
    } finally {
      setLoading(false);
    }
  };

  const handleSaveChain = async (chain: Chain) => {
    try {
      const res = await fetch(`${api}/api/vst/chains`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(chain),
      });
      const saved = await res.json() as Chain;
      setChains(prev => [...prev.filter(c => c.name !== chain.name), saved]);
      setSelectedChain(saved);
      showToast("Chain saved", "success");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(`Save chain failed: ${msg}`);
      showToast(`Save chain failed: ${msg}`, "error");
    }
  };

  const handleDeleteChain = async () => {
    if (!selectedChain) return;
    try {
      await fetch(`${api}/api/vst/chains/${selectedChain.name}`, { method: "DELETE" });
      setChains(prev => prev.filter(c => c.name !== selectedChain.name));
      setSelectedChain(null);
      showToast("Chain deleted", "success");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(`Delete chain failed: ${msg}`);
      showToast(`Delete chain failed: ${msg}`, "error");
    }
  };

  const handleProcessChain = async (chainName: string, inputPath?: string) => {
    setProcessing(true);
    setProcessingChain(chainName);
    setError(null);
    try {
      const res = await fetch(`${api}/api/vst/process`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chain_name: chainName, input_path: inputPath }),
      });
      const result = await res.json() as ProcessResult;
      setProcessingResult(result);
      await refreshAudioLibrary();
      await refreshInputs();
      showToast("Chain processed", "success");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(`Process failed: ${msg}`);
      showToast(`Process failed: ${msg}`, "error");
    } finally {
      setProcessing(false);
      setProcessingChain(null);
    }
  };

  const refreshInputs = async () => {
    try {
      const res = await fetch(`${api}/api/audio/files`);
      const data = await res.json() as { files: { relative_path: string; filename: string }[] };
      // /api/vst/process resolves input_path under output/, so prefix the
      // audio-dir-relative path with "audio/".
      setAvailableInputs(data.files.map(f => `audio/${f.relative_path}`));
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(`Failed to refresh inputs: ${msg}`);
    }
  };

  const handlePluginSelect = (plugin: PluginInfo) => {
    setSelectedPlugin(plugin);
  };

  const handleLoadParams = (_plugin: PluginInfo) => {
    // Params are loaded inline in the plugin card
  };

  const tabs: { id: "plugins" | "chains" | "presets"; label: string; icon: React.ReactNode }[] = [
    { id: "plugins", label: "Plugins", icon: <PlugZap size={16} /> },
    { id: "chains", label: "Chains", icon: <Music size={16} /> },
    { id: "presets", label: "Presets", icon: <Sparkles size={16} /> },
  ];

  return (
    // pt-16 clears the absolutely-positioned layout topbar (status dot,
    // presence chips, notification bell) that overlays the top-right corner —
    // without it the Scan button sits under the overlay and clicks are
    // intercepted.
    <div className={`${DS.page} pt-16`}>
      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>
            <Cpu size={24} className="text-accent" />
            VST Host
          </h1>
          <p className={styles.subtitle}>
            Load VST3 plugins, build chains, process audio - AI-powered sound design
          </p>
        </div>
        <button
          onClick={() => void scanPlugins()}
          disabled={loading}
          className={styles.scanBtn}
        >
          <FolderOpen size={14} />
          {loading ? <div className={styles.spinner} /> : <Sparkles size={14} />}
          Scan VST3
        </button>
      </div>

      {/* Tabs */}
      <div className={styles.tabs}>
        {tabs.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`${styles.tab} ${activeTab === tab.id ? styles.tabActive : ""}`}
          >
            {tab.icon}
            {tab.label}
            {tab.id === "presets" && (
              <span className="ml-1 rounded bg-white/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-gray-400">
                Soon
              </span>
            )}
          </button>
        ))}
      </div>

      {activeTab === "plugins" && (
        <div className={styles.pluginGrid}>
          {plugins.length === 0 ? (
            <div className={styles.emptyState}>
              <PlugZap size={48} className={styles.emptyIcon} />
              <p className={styles.emptyText}>No plugins found</p>
              <p className={styles.emptySubtext}>Click "Scan VST3" to discover plugins</p>
            </div>
          ) : (
            plugins.map(plugin => (
              <VSTPluginCard
                key={plugin.name}
                plugin={plugin}
                onSelect={handlePluginSelect}
                onLoadParams={handleLoadParams}
                isSelected={selectedPlugin?.name === plugin.name}
              />
            ))
          )}
        </div>
      )}

      {activeTab === "chains" && (
        <div className="space-y-4">
          {chains.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              {chains.map((c) => (
                <button
                  key={c.name}
                  onClick={() => setSelectedChain(c)}
                  className={`px-3 py-1.5 rounded-lg text-sm border transition-colors ${
                    selectedChain?.name === c.name
                      ? "bg-indigo-500/20 border-indigo-500/50 text-indigo-300"
                      : "bg-white/5 border-white/10 text-gray-300 hover:bg-white/10"
                  }`}
                >
                  {c.name}
                </button>
              ))}
              <button
                onClick={() => setSelectedChain(null)}
                className="px-3 py-1.5 rounded-lg text-sm border border-dashed border-white/20 text-gray-400 hover:bg-white/5 transition-colors"
              >
                + New Chain
              </button>
            </div>
          )}
          <VSTChainBuilder
            key={selectedChain?.name ?? "__new__"}
            chain={selectedChain}
            plugins={plugins}
            onSave={(c) => void handleSaveChain(c)}
            onDelete={() => void handleDeleteChain()}
            onProcess={(name, input) => void handleProcessChain(name, input)}
            isProcessing={processing}
            availableInputs={availableInputs}
          />
        </div>
      )}

      {activeTab === "presets" && (
        <div className="space-y-4">
          <p className={DS.textSm}>
            Preset management - select a plugin in the Plugins tab to manage its presets
          </p>
          {selectedPlugin && (
            <Card title={`Presets for ${selectedPlugin.name}`} icon={<Sparkles size={18} />}>
              <p className={`${DS.textSm} text-gray-400`}>
                Preset save/load is coming soon — this section is a placeholder.
              </p>
            </Card>
          )}
        </div>
      )}

      {/* Processing Result */}
      {processingResult && (
        <Card title="Processing Result" icon={<FileAudio size={18} />} className={styles.resultCard}>
          <div className={styles.resultGrid}>
            <div className={styles.resultItem}>
              <span className={styles.resultLabel}>Output</span>
              <a
                href={audioFileUrl(processingResult.output_path)}
                target="_blank"
                rel="noopener noreferrer"
                className={styles.resultValueCyan}
              >
                {processingResult.output_path.split(/[\\/]/).pop()}
              </a>
            </div>
            <div className={styles.resultItem}>
              <span className={styles.resultLabel}>Duration</span>
              <span className={styles.resultValue}>
                {fmtTime(processingResult.duration)}
              </span>
            </div>
            <div className={styles.resultItem}>
              <span className={styles.resultLabel}>Sample Rate</span>
              <span className={styles.resultValue}>
                {processingResult.sample_rate} Hz
              </span>
            </div>
            <div className={styles.resultItem}>
              <span className={styles.resultLabel}>Channels</span>
              <span className={styles.resultValue}>
                {processingResult.channels}
              </span>
            </div>
          </div>
          <audio controls src={audioFileUrl(processingResult.output_path)} className={styles.audioPlayer} />
        </Card>
      )}

      {/* Error banner */}
      {error && (
        <div className="mb-4 p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-xs flex items-center gap-2">
          <AlertTriangle size={14} className="text-red-500 shrink-0" />
          <span>{error}</span>
          <button
            onClick={() => setError(null)}
            className="ml-auto text-xs text-red-400 underline underline-offset-2 hover:text-red-300"
          >
            Dismiss
          </button>
        </div>
      )}
    </div>
  );
}
