/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { useState, useEffect, useCallback } from "react";
import { Mic2, Settings, Database, Cpu, FileText, RefreshCw, Loader2 } from "lucide-react";
import { Card } from "../../components/common";
import type { PortConfig } from "../../services/portConfig";
import { getRetrievalStatus } from "../../services/api/retrieval";
import type { RetrievalStatus } from "../../services/api/types";
import { StatusDot, Badge } from "./adminUI";

export function ConfigTab({ portConfig }: { portConfig: PortConfig | null }) {
  const ports = [
    { service: "FastAPI Backend", port: portConfig?.backend_port ?? 8000, key: "backend_port", protocol: "HTTP + SSE", notes: "Primary API, dynamic via manage-servers.ps1", badge: "port" },
    { service: "Vite Frontend", port: portConfig?.frontend_port ?? 5173, key: "frontend_port", protocol: "HTTP + HMR", notes: "Dev server, proxies /api to backend", badge: "port" },
    { service: "WebSocket Events", port: portConfig?.ws_port ?? portConfig?.backend_port ?? 8000, key: "ws_port", protocol: "WS", notes: "Same as backend (SSE fallback)", badge: "port" },
    { service: "Dashboard Events", port: portConfig?.dashboard_port ?? 3847, key: "dashboard_port", protocol: "HTTP + SSE", notes: "events_url, sse_url", badge: "port" },
    { service: "Atomic Chat", port: portConfig?.atomic_chat_port ?? 1337, key: "atomic_chat_port", protocol: "HTTP", notes: "atomic_chat_url, GGUF fallback", badge: "port" },
    { service: "Ollama", port: portConfig?.ollama_port ?? 11434, key: "ollama_port", protocol: "HTTP", notes: "Local inference, embeddings", badge: "port" },
    { service: "ComfyUI", port: portConfig?.comfyui_port ?? 8188, key: "comfyui_port", protocol: "HTTP", notes: "Optional, workflow execution", badge: "port" },
    { service: "Go Dashboard", port: portConfig?.go_dashboard_port ?? 3847, key: "go_dashboard_port", protocol: "HTTP", notes: "Metrics UI", badge: "port" },
    { service: "Go Media", port: portConfig?.go_media_port ?? 3848, key: "go_media_port", protocol: "HTTP", notes: "Media processing", badge: "port" },
    { service: "Go Worker", port: portConfig?.go_worker_port ?? 3849, key: "go_worker_port", protocol: "HTTP", notes: "Job execution", badge: "port" },
    { service: "Go Gateway", port: portConfig?.go_gateway_port ?? 3850, key: "go_gateway_port", protocol: "HTTP", notes: "API gateway", badge: "port" },
    { service: "Go Ports", port: portConfig?.go_ports_port ?? 3851, key: "go_ports_port", protocol: "HTTP", notes: "Port management", badge: "port" },
  ];

  const models = [
    { model: "nomic-embed-text:v1.5", role: "Primary Embedding", size: "~270 MB", dim: 768, status: "active", useCase: "Retrieval indexing, vector search (always resident)", badge: "embed" },
    { model: "embeddinggemma-2:270m", role: "Fallback Embedding", size: "~290 MB", dim: "768 (MRL)", status: "active", useCase: "Auto-fallback if nomic fails, truncatable", badge: "embed" },
    { model: "BAAI/bge-reranker-v2-m3", role: "Cross-Encoder Rerank", size: "568 MB", dim: "—", status: "lazy", useCase: "HF Transformers, cached at huggingface_cache/", badge: "rerank" },
    { model: "gemma4:e2b-it-qat", role: "Vision + Chat", size: "~4 GB", dim: "—", status: "active", useCase: "Vision analysis, tool calling, chat fallback", badge: "chat" },
    { model: "qwen3.5:4b", role: "Atomic Chat (Qwen)", size: "~2.5 GB", dim: "—", status: "active", useCase: `Atomic Chat on port ${portConfig?.atomic_chat_port ?? 1337}, GGUF Q4_K_M`, badge: "chat" },
  ];

  const pythonEnvs = [
    { env: "nma-studio-cuda", path: "D:\\py-envs\\nma-studio-cuda\\", python: "3.11.9", useCase: "Backend, audio, ML, CUDA (DEFAULT)", status: "active" },
    { env: "comfyui-cuda", path: "D:\\py-envs\\comfyui-cuda\\", python: "3.11.9", useCase: "ComfyUI service ONLY", status: "optional" },
    { env: "repo venv", path: "venv\\", python: "3.11.x", useCase: "Fallback / CPU-only", status: "optional" },
    { env: "music-gen", path: "tools/music-gen/.venv\\", python: "3.11.x", useCase: "Music generation (preferred)", status: "optional" },
  ];

  const configFiles = [
    { file: "config/ports.json", purpose: "Dynamic port assignments", loadedBy: "portConfig.ts, manage-servers.ps1" },
    { file: "config/settings.json", purpose: "Service URLs, model IDs, paths", loadedBy: "Backend config.py, Frontend portConfig.ts" },
    { file: "config/tracks.json", purpose: "Track metadata registry", loadedBy: "Audio library, remix sources" },
    { file: ".kilo/kilo.jsonc", purpose: "Kilo agent config (gitignored)", loadedBy: "Kilo Desktop" },
    { file: "opencode.json", purpose: "OpenCode MCP servers", loadedBy: "OpenCode" },
    { file: "~/.cline/mcp.json", purpose: "Cline MCP servers", loadedBy: "Cline (outside repo)" },
  ];

  const [retrievalStatus, setRetrievalStatus] = useState<RetrievalStatus | null>(null);
  const [retrievalLoading, setRetrievalLoading] = useState(true);
  const [retrievalError, setRetrievalError] = useState<string | null>(null);

  const fetchRetrievalStatus = useCallback(async () => {
    setRetrievalLoading(true);
    setRetrievalError(null);
    try {
      const status = await getRetrievalStatus();
      setRetrievalStatus(status);
    } catch (e) {
      console.error("Failed to load retrieval status:", e);
      setRetrievalError(e instanceof Error ? e.message : "Failed to load retrieval status");
    } finally {
      setRetrievalLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchRetrievalStatus();
  }, [fetchRetrievalStatus]);

  return (
    <div className="space-y-6">
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Settings size={20} /> Port Configuration (config/ports.json)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Service</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Port</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Key</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Protocol</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Notes</th>
              </tr>
            </thead>
            <tbody>
              {ports.map((p) => (
                <tr key={p.service} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant={p.badge}>{p.service}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{p.port}</td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{p.key}</td>
                  <td className="py-2 px-3 text-muted-foreground">{p.protocol}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{p.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground mt-3">Ports assigned dynamically by <code className="bg-muted px-1.5 py-0.5 rounded">scripts/start-services.ps1</code> → written to <code className="bg-muted px-1.5 py-0.5 rounded">config/ports.json</code>. Frontend reads via <code className="bg-muted px-1.5 py-0.5 rounded">portConfig.ts</code>.</p>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Mic2 size={20} /> Ollama Model Registry</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Model</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Role</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Size</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Dim</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Status</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Use Case</th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={m.model} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-mono text-sm">{m.model}</td>
                  <td className="py-2 px-3"><Badge variant={m.badge}>{m.role}</Badge></td>
                  <td className="py-2 px-3 text-muted-foreground">{m.size}</td>
                  <td className="py-2 px-3 text-muted-foreground">{m.dim}</td>
                  <td className="py-2 px-3"><StatusDot status={m.status} /></td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{m.useCase}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold flex items-center gap-2"><Database size={20} /> Retrieval / Embedding Subsystem</h3>
          <button
            onClick={() => void fetchRetrievalStatus()}
            disabled={retrievalLoading}
            className="flex items-center gap-1 px-2 py-1.5 text-xs font-medium border rounded-md hover:bg-muted/50 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {retrievalLoading ? <Loader2 size={14} className="animate-spin mr-1" /> : <RefreshCw size={14} />}
            {retrievalLoading ? "Loading…" : "Refresh"}
          </button>
        </div>
        {retrievalLoading && (
          <div className="flex flex-col items-center justify-center py-8 text-muted-foreground">
            <Loader2 size={20} className="animate-spin mb-2" />
            <span className="text-sm">Loading retrieval status…</span>
          </div>
        )}
        {retrievalError && (
          <div className="p-3 viz-glass-accent-2 border border-[color-mix(in_oklch,var(--color-danger)_30%,_transparent)] rounded-lg text-sm text-[var(--color-danger)]">
            Failed to load retrieval status: {retrievalError}
          </div>
        )}
        {retrievalStatus && (
          <div className="space-y-3">
            {/* Health summary badge */}
            <div className={`
              p-3 rounded-lg border
              ${retrievalStatus.built && retrievalStatus.embedding_model_available
                ? "bg-[color-mix(in_oklch,var(--color-success)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-success)_50%,_transparent)]"
                : retrievalStatus.built
                  ? "bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-warning)_50%,_transparent)]"
                  : "bg-[color-mix(in_oklch,var(--color-danger)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-danger)_50%,_transparent)]"}
            `}>
              <div className="flex items-center gap-2">
                <StatusDot status={
                  retrievalStatus.built && retrievalStatus.embedding_model_available ? "active"
                    : retrievalStatus.built ? "warn"
                    : "stopped"
                } />
                <span className="text-xs font-semibold">
                  {retrievalStatus.built && retrievalStatus.embedding_model_available ? "Healthy"
                    : retrievalStatus.built ? "Degraded (BM25-only)"
                    : "Not indexed"}
                </span>
                <span className="ml-auto text-xs text-muted-foreground font-mono">
                  Updated {new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </span>
              </div>
              {retrievalStatus.built && !retrievalStatus.embedding_model_available && (
                <p className="text-[10px] text-[var(--color-warning)] mt-1">
                  Vector search unavailable — install `{retrievalStatus.embedding_model}` via Ollama for semantic results.
                </p>
              )}
              {!retrievalStatus.built && (
                <p className="text-[10px] text-[var(--color-danger)] mt-1">
                  Index not built. Run <code className="bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)] px-1">POST /api/retrieval/index</code> to index the docs corpus.
                </p>
              )}
            </div>

            {/* System health status dots */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Index built</div>
                <div className="flex items-center gap-1.5 mt-1"><StatusDot status={retrievalStatus.built ? "active" : "stopped"} /><span className="text-xs font-mono">{retrievalStatus.built ? "Yes" : "No"}</span></div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Embedding model available</div>
                <div className="flex items-center gap-1.5 mt-1"><StatusDot status={retrievalStatus.embedding_model_available ? "active" : "stopped"} /><span className="text-xs font-mono">{retrievalStatus.embedding_model_available ? "Yes" : "No"}</span></div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Reranker loaded</div>
                <div className="flex items-center gap-1.5 mt-1"><StatusDot status={retrievalStatus.reranker_loaded ? "active" : "stopped"} /><span className="text-xs font-mono">{retrievalStatus.reranker_loaded ? "Yes" : "No"}</span></div>
              </div>
            </div>

            {/* Index details */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Chunks indexed</div>
                <div className="text-lg font-mono font-bold mt-1">{retrievalStatus.chunk_count}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Documents</div>
                <div className="text-lg font-mono font-bold mt-1">{retrievalStatus.doc_count}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Ollama models</div>
                <div className="text-lg font-mono font-bold mt-1">{retrievalStatus.models_available.length}</div>
              </div>
            </div>

            {/* Model details */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground mb-1">Embedding model</div>
                <div className="text-xs text-muted-foreground font-mono break-all">{retrievalStatus.embedding_model}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground mb-1">Available embedding models</div>
                <div className="text-xs text-muted-foreground font-mono break-all">{retrievalStatus.embedding_models_available.join(", ") || "none"}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground mb-1">Rerank model</div>
                <div className="text-xs text-muted-foreground font-mono break-all">{retrievalStatus.rerank_model}</div>
              </div>
            </div>
          </div>
        )}
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Cpu size={20} /> Python Environments</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Environment</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Path</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Python</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Use Case</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Status</th>
              </tr>
            </thead>
            <tbody>
              {pythonEnvs.map((e) => (
                <tr key={e.env} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-medium">{e.env}</td>
                  <td className="py-2 px-3 font-mono text-xs">{e.path}</td>
                  <td className="py-2 px-3 text-muted-foreground">{e.python}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{e.useCase}</td>
                  <td className="py-2 px-3"><StatusDot status={e.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground mt-3">Selection verified by <code className="bg-muted px-1.5 py-0.5 rounded">tools/run-gates.py</code> probing with real <code className="bg-muted px-1.5 py-0.5 rounded">ruff</code> + <code className="bg-muted px-1.5 py-0.5 rounded">pytest tmp_path</code> runs. Cached in <code className="bg-muted px-1.5 py-0.5 rounded">%TEMP%\\nma-studio-python-choice.json</code> (TTL 15min).</p>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><FileText size={20} /> Key Config Files</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">File</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Purpose</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Loaded By</th>
              </tr>
            </thead>
            <tbody>
              {configFiles.map((c) => (
                <tr key={c.file} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-mono text-sm">{c.file}</td>
                  <td className="py-2 px-3 text-muted-foreground">{c.purpose}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{c.loadedBy}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
