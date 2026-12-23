/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { Card } from "../../components/common";
import { Settings, Zap } from "lucide-react";
import { Badge } from "./adminUI";

export function AudioTab() {
  const stages = [
    { num: 1, badge: "analysis", title: "Analysis", detail: "Essentia (WSL) extracts BPM, beats, sections, loudness. Results cached in SQLite (output/audio/{id}/analysis.json). Tempo probed from drums stem when available." },
    { num: 2, badge: "stems", title: "Stems (Demucs)", detail: "4 stems: vocals, drums, bass, other. HTDemucs 6s model. Output: output/audio/{id}/stems/{stem}.wav. Partial stem sets supported." },
    { num: 3, badge: "remix", title: "Remix / Mashup", detail: "Layer stems from DIFFERENT tracks with per-layer: gain (dB), key shift (semitones), source start bar, lowpass, brightness. Time-stretches to target BPM (drums-probed). Output: output/remixes/{name}/" },
    { num: 4, badge: "enhance", title: "Enhance (Suno Chain)", detail: "Highpass → EQ → Vocal balance → Limiter. POST /api/audio/remix/{name}/enhance (NOT /api/audio/enhance-stems). Target peak -1 dBFS, ceiling -1 dBFS." },
    { num: 5, badge: "visual", title: "Visualize", detail: "Unity MCP / Three.js Studio / LRC Visualizer. Section-aware storyboard from beats. AutoCapture: 360 frames @ 24fps = 15s." },
    { num: 6, badge: "output", title: "Output (Remotion)", detail: "Frame sequence + mastered audio → MP4. output/video/{id}.mp4. GPU encoding optional (NVENC)." },
  ];

  const modules = [
    { name: "audio.py (Core)", badge: "analysis", endpoints: ["POST /api/audio/upload", "GET /api/audio/library", "GET /api/audio/files", "GET /api/audio/analyze/{id}", "GET /api/audio/file/{path}", "GET /api/audio/analysis/{id}"], detail: "Upload, listing, file serving, analysis cache, JSON index" },
    { name: "audio_stems.py (Separation)", badge: "stems", endpoints: ["POST /api/audio/stems/separate", "GET /api/audio/stems/status/{job_id}", "GET /api/audio/stems/download/{job_id}/{stem}"], detail: "Demucs separation job management" },
    { name: "audio_edit.py (Edit/Serve)", badge: "stems", endpoints: ["POST /api/audio/extract", "POST /api/audio/rename", "POST /api/audio/trim", "GET /api/audio/stem-file/{id}/{stem}"], detail: "Extract/rename/trim, stem file serving" },
    { name: "audio_remix.py (Remix)", badge: "remix", endpoints: ["GET /api/audio/remix/sources", "GET /api/audio/remix/probe/{track}", "POST /api/audio/remix/preview", "POST /api/audio/remix/build", "POST /api/audio/remix/{name}/enhance", "GET /api/audio/remix/{name}/file/{which}", "GET /api/audio/remix/list"], detail: "Sources, probe, preview, build, enhance, file serving, listing" },
    { name: "audio_analysis.py (No Routes)", badge: "analysis", endpoints: ["build_analysis_result()", "suggest_remix_layers()", "label_sections()"], detail: "Result builder, suggestions, section labeling — used by other modules" },
  ];

  const behaviors = [
    { behavior: "Tempo detection", detail: "Probed from drums stem when present (not vocals)", implementation: "_pick_analysis_stem() in remix_prompt.py" },
    { behavior: "Key detection", detail: "Chroma flatness 0.978-0.998 → unreliable, must use explicit key_shift_semitones", implementation: "Advisory only in /api/audio/remix/probe" },
    { behavior: "Silent intro handling", detail: "Ad-Nauseam vocals silent 7.06s → preview_recipe warns < −50 dBFS", implementation: "Layer source_start_bar hint in warnings" },
    { behavior: "Remix enhance", detail: "Use POST /api/audio/remix/{name}/enhance — /api/audio/enhance-stems 404s on remixes", implementation: "Different path resolution" },
    { behavior: "Probe caching", detail: "Tempo probes cached in output/remixes/.probes/ (not beside stems)", implementation: "Survives stem regeneration" },
    { behavior: "Stem serving", detail: "GET /api/audio/remix/{name}/file/{which} where which = vocals|drums|bass|other|master", implementation: "Only route serving output/remixes/" },
  ];

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        {stages.map((s) => (
          <Card key={s.num} className="p-4">
            <div className="flex items-start gap-4">
              <div className="w-10 h-10 rounded-full bg-primary/20 flex items-center justify-center text-primary font-bold text-lg flex-shrink-0">{s.num}</div>
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1"><Badge variant={s.badge}>{s.title}</Badge></div>
                <p className="text-sm text-muted-foreground">{s.detail}</p>
              </div>
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Settings size={20} /> Audio API Endpoints (4 Modules)</h3>
        <div className="space-y-4">
          {modules.map((m) => (
            <div key={m.name} className="p-4 bg-muted/30 border border-border/50 rounded-lg">
              <div className="flex items-center gap-2 mb-2"><Badge variant={m.badge}>{m.name}</Badge></div>
              <div className="flex flex-wrap gap-1.5 mb-2">
                {m.endpoints.map((e) => <code key={e} className="px-2 py-0.5 bg-muted border border-border rounded text-xs font-mono">{e}</code>)}
              </div>
              <p className="text-xs text-muted-foreground">{m.detail}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Zap size={20} /> Critical Pipeline Behaviors</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Behavior</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Detail</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Implementation</th>
              </tr>
            </thead>
            <tbody>
              {behaviors.map((b) => (
                <tr key={b.behavior} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-medium">{b.behavior}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{b.detail}</td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{b.implementation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
