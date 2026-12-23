/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { useState, useMemo, useCallback } from "react";
import { RefreshCw, Loader2 } from "lucide-react";
import {
  fetchLocalModels,
  fetchLocalModelSummary,
  scanLocalModels,
  type LocalModel,
  type LocalModelSummaryResponse,
} from "../../services/api/localModels";

export function ModelsTab() {
  const [summary, setSummary] = useState<LocalModelSummaryResponse | null>(null);
  const [models, setModels] = useState<LocalModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCategory, setSelectedCategory] = useState<string | undefined>(undefined);

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB", "TB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  };

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, modelsRes] = await Promise.all([
        fetchLocalModelSummary(),
        fetchLocalModels(selectedCategory),
      ]);
      setSummary(sumRes);
      setModels(modelsRes);
    } catch (e) {
      console.error("Failed to load model inventory:", e);
      setError(e instanceof Error ? e.message : "Failed to load model inventory");
    } finally {
      setLoading(false);
    }
  }, [selectedCategory]);

  const categories = useMemo(() => {
    const cats = [...new Set(models.map((m) => m.category))].sort();
    return ["all", ...cats];
  }, [models]);

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold">Local Model Inventory</h2>
          <p className="text-sm text-muted-foreground">
            ComfyUI model files tracked on disk — checkpoints, LoRAs, VAEs,
            embeddings, and other model assets.
          </p>
        </div>
        <div className="flex gap-2">
        <button
          onClick={() => {
            setLoading(true);
            scanLocalModels()
              .then(async () => await fetchData())
              .catch((e) => {
                console.error("Failed to scan models:", e);
                setError(e instanceof Error ? e.message : "Failed to scan models");
              })
              .finally(() => setLoading(false));
          }}
            disabled={loading}
            className="flex items-center gap-2 px-3 py-2 bg-primary text-primary-foreground rounded-md disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium"
          >
            <RefreshCw size={16} />
            <span className="hidden sm:inline">Scan Models</span>
          </button>
          <button
            onClick={() => setSelectedCategory(undefined)}
            className={`px-3 py-2 rounded-md text-sm font-medium border border-transparent ${
              selectedCategory === undefined
                ? "bg-primary text-primary-foreground"
                : "bg-muted text-muted-foreground hover:bg-muted/50"
            }`}
          >
            All Categories
          </button>
          {categories.slice(1).map((cat: string) => (
            <button
              key={cat}
              onClick={() => setSelectedCategory(cat)}
              className={`px-3 py-2 rounded-md text-sm font-medium border border-transparent ${
                selectedCategory === cat
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground hover:bg-muted/50"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {loading && (
        <div className="flex items-center justify-center py-8">
          <Loader2 className="w-6 h-6 animate-spin text-primary" />
          <span className="ml-2 text-sm text-muted-foreground">Scanning model directories…</span>
        </div>
      )}

      {!loading && error && (
        <div className="p-4 viz-glass-accent-2 border border-[color-mix(in_oklch,var(--color-danger)_30%,_transparent)] rounded-lg text-sm text-[var(--color-danger)]">
          {error}
        </div>
      )}

      {!loading && summary && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {summary.categories.map((cat) => (
            <div key={cat.category} className="p-4 bg-muted/50 border border-border/50 rounded-lg">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-medium">{cat.category}</div>
                  <div className="text-xs text-muted-foreground">{cat.count} model{cat.count === 1 ? "" : "s"}</div>
                </div>
                <div className="text-right">
                  <div className="font-mono text-sm font-bold">{formatBytes(cat.size_bytes)}</div>
                  <div className="text-xs text-muted-foreground">{cat.size_mb} MB</div>
                </div>
              </div>
            </div>
          ))}
          <div className="p-4 bg-primary/10 border border-primary/30 rounded-lg">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-sm font-medium">Total</div>
                <div className="text-xs text-muted-foreground">{summary.categories.reduce((a: number, b: { count: number }) => a + b.count, 0)} models</div>
              </div>
              <div className="text-right">
                <div className="font-mono text-sm font-bold">{formatBytes(summary.total_bytes)}</div>
                <div className="text-xs text-muted-foreground">{summary.total_mb} MB ({summary.total_gb} GB)</div>
              </div>
            </div>
          </div>
        </div>
      )}

      {!loading && summary && models.length > 0 && (
        <div className="mt-6">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Category</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Name</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Filename</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">LoRA Type</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Trigger Cat.</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Purpose</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Tags</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Trigger Words</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Size</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Format</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Base Model</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id} className="border-b border-border/50 hover:bg-muted/50 group">
                    <td className="py-2 px-3 text-sm text-muted-foreground">{m.category}</td>
                    <td className="py-2 px-3 text-sm font-medium">{m.name}</td>
                    <td className="py-2 px-3 text-xs font-mono text-muted-foreground truncate max-w-[200px]">{m.filename}</td>
                    <td className="py-2 px-3 text-xs font-mono text-muted-foreground">{m.lora_type}</td>
                    <td className="py-2 px-3 text-xs font-mono text-muted-foreground">{m.trigger_category}</td>
                    <td className="py-2 px-3 text-sm">{m.purpose}</td>
                    <td className="py-2 px-3">
                      {m.tags.map((tag: string) => (
                        <span key={tag} className="px-2 py-0.5 rounded text-xs font-mono text-muted-foreground bg-muted/40 border border-muted/30">
                          {tag}
                        </span>
                      ))}
                    </td>
                    <td className="py-2 px-3 text-sm">
                      {m.trigger_words.map((tw: string) => (
                        <span key={tw} className="px-2 py-0.5 rounded text-xs font-mono bg-[color-mix(in_oklch,var(--color-primary)_40%,_transparent)] border border-[color-mix(in_oklch,var(--color-primary)_30%,_transparent)] text-[var(--color-primary)]">
                          {tw}
                        </span>
                      ))}
                    </td>
                    <td className="py-2 px-3 text-sm font-mono">{formatBytes(m.size_bytes)}</td>
                    <td className="py-2 px-3 text-xs text-muted-foreground">{m.format}</td>
                    <td className="py-2 px-3 text-xs text-muted-foreground">{m.base_model}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {models.length === 0 && (
            <div className="p-4 bg-muted/30 border border-border/50 rounded-lg text-center">
              <p className="text-sm text-muted-foreground">No models found. Click "Scan Models" to populate the inventory.</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
