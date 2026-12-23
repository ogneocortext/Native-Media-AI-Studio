/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { Card } from "../../components/common";
import { Server, Zap, Cpu, Network } from "lucide-react";
import type { PortConfig } from "../../services/portConfig";
import { StatusDot, Badge } from "./adminUI";

export function ServicesTab({ portConfig }: { portConfig: PortConfig | null }) {
  const coreServices = [
    { name: "FastAPI Backend", port: portConfig?.backend_port ?? 8000, type: "REST + SSE", status: "running", health: "GET /api/health", badge: "service" },
    { name: "Vite + React Frontend", port: portConfig?.frontend_port ?? 5173, type: "SPA + HMR", status: "running", health: "GET /", badge: "ui" },
    { name: "Queue Worker", port: "—", type: "Background", status: "running", health: "Internal", badge: "worker" },
    { name: "Ollama LLM Server", port: portConfig?.ollama_port ?? 11434, type: "Local Inference", status: "running", health: "GET /api/tags", badge: "ai" },
    { name: "Atomic Chat (Qwen GGUF)", port: portConfig?.atomic_chat_port ?? 1337, type: "Chat Fallback", status: "running", health: "GET /health", badge: "ai" },
    { name: "ComfyUI", port: portConfig?.comfyui_port ?? 8188, type: "Optional", status: "optional", health: "GET /system_stats", badge: "ext" },
    { name: "Blender", port: "—", type: "MCP Bridge", status: "optional", health: "MCP stdio", badge: "ext" },
    { name: "Unity Visualizer", port: "—", type: "MCP Bridge", status: "optional", health: "MCP stdio", badge: "ext" },
  ];

  const goSidecars = [
    { name: "Go Dashboard", port: portConfig?.go_dashboard_port ?? 3847, purpose: "SSE + service health", endpoints: ["/metrics", "/health"] },
    { name: "Go Media", port: portConfig?.go_media_port ?? 3848, purpose: "FFmpeg media processing", endpoints: ["/api/media/*", "/health"] },
    { name: "Go Worker", port: portConfig?.go_worker_port ?? 3849, purpose: "Async job + sidecar I/O", endpoints: ["/api/worker/*", "/health"] },
  ];

  const apiRouters = [
    { name: "Audio", prefix: "/api/audio", ops: "~40", endpoints: "upload, list, stems, enhance, remix, files", badge: "api" },
    { name: "Queue", prefix: "/api/jobs", ops: "~25", endpoints: "create, list, stats, cancel, retry, SSE", badge: "api" },
    { name: "Health", prefix: "/api/health", ops: "~15", endpoints: "system, GPU, services, diagnostics", badge: "api" },
    { name: "Remix", prefix: "/api/audio/remix", ops: "~12", endpoints: "sources, probe, preview, build, enhance", badge: "api" },
    { name: "Integrations", prefix: "/api/integrations", ops: "~30", endpoints: "ollama, atomic-chat, ComfyUI, VRAM", badge: "api" },
    { name: "Retrieval", prefix: "/api/retrieval", ops: "3", endpoints: "index, search, status", badge: "api" },
    { name: "Media Library", prefix: "/api/library", ops: "~10", endpoints: "files, collections, tags, favorites", badge: "api" },
    { name: "3D Generation", prefix: "/api/generate-3d", ops: "~8", endpoints: "models, scenes, assets", badge: "api" },
    { name: "Video", prefix: "/api/video", ops: "~12", endpoints: "generation, lipsync, status", badge: "api" },
  ];

  const mcpBridges = [
    { name: "ComfyUI", type: `Port ${portConfig?.comfyui_port ?? 8188} (REST)`, detail: "Workflows: txt2img, wan2.1, LTX, AnimateDiff, LatentSync (lip-sync)", badge: "ext" },
    { name: "Blender", type: "MCP stdio bridge", detail: "bpy scripts: mesh, material, rig, scene", badge: "ext" },
    { name: "Unity", type: "MCP stdio bridge", detail: "Scene creation, GameObject, animation", badge: "ext" },
    { name: "Remotion", type: "MCP stdio bridge", detail: "Composition, render, preview", badge: "ext" },
    { name: "Context Store", type: "Library (not server)", detail: "4 functions: get/set/del/list", badge: "ext" },
  ];

  return (
    <div className="space-y-6">
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Server size={20} /> Core Services (Managed by manage-servers.ps1)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Service</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Port</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Type</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Status</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Health Endpoint</th>
              </tr>
            </thead>
            <tbody>
              {coreServices.map((s) => (
                <tr key={s.name} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant={s.badge}>{s.name}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{s.port}</td>
                  <td className="py-2 px-3 text-muted-foreground">{s.type}</td>
                  <td className="py-2 px-3"><StatusDot status={s.status} /></td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{s.health}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Cpu size={20} /> Go Sidecars (ports from config)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Service</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Port</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Purpose</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Endpoints</th>
              </tr>
            </thead>
            <tbody>
              {goSidecars.map((s) => (
                <tr key={s.name} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant="worker">{s.name}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{s.port}</td>
                  <td className="py-2 px-3 text-muted-foreground">{s.purpose}</td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{s.endpoints.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Network size={20} /> API Surface — 286 Operations</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Router</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Prefix</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Ops</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Key Endpoints</th>
              </tr>
            </thead>
            <tbody>
              {apiRouters.map((r) => (
                <tr key={r.name} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant={r.badge}>{r.name}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{r.prefix}</td>
                  <td className="py-2 px-3 text-muted-foreground">{r.ops}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{r.endpoints}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Zap size={20} /> MCP Bridges (stdio/REST)</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {mcpBridges.map((m) => (
            <Card key={m.name} className="p-4">
              <div className="flex items-center gap-2 mb-2"><Badge variant={m.badge}>{m.name}</Badge></div>
              <div className="text-sm text-muted-foreground mb-1">{m.type}</div>
              <div className="text-xs text-muted-foreground/80">{m.detail}</div>
            </Card>
          ))}
        </div>
      </Card>
    </div>
  );
}
