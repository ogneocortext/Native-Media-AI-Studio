/**
 * Live Traffic — real-time HTTP request stream for the Admin console.
 *
 * Polls GET /api/logs/traffic incrementally (since=<last_seq>) every ~1.5s and
 * renders every request the backend handled -- fast ones included, regardless
 * of the console log level. This is the "see all the requests as they happen"
 * view; health/SSE/this-polling-own-endpoint are excluded server-side so the
 * feed is signal, not noise. A digest strip under the header charts the
 * same entries per 5-second bucket (stacked by status class) with req/min,
 * error share and p95 latency, so the panel answers "how is the Studio
 * doing" before a single row is read. Client-side only; no new endpoint.
 */

import { useState, useEffect, useRef, useCallback } from "react";
import { Radio, Pause, Play, Trash2, X } from "lucide-react";
import { Card } from "../../components/common";
import { getLogTraffic, type LogTrafficEntry } from "../../services/api";

const MAX_ROWS = 200;
const POLL_MS = 1500;

function statusClass(status: number): string {
  if (status >= 500) return "text-error-text";
  if (status >= 400) return "text-warning";
  if (status >= 300) return "text-info";
  return "text-emerald-400";
}

function methodClass(method: string): string {
  switch (method.toUpperCase()) {
    case "GET":
      return "text-info";
    case "POST":
      return "text-emerald-400";
    case "PUT":
    case "PATCH":
      return "text-warning";
    case "DELETE":
      return "text-error-text";
    default:
      return "text-muted";
  }
}

const BUCKET_MS = 5000;
const MAX_BUCKETS = 60;

interface TrafficBucket {
  start: number;
  ok: number;
  warn: number;
  err: number;
}

function bucketize(list: LogTrafficEntry[]): TrafficBucket[] {
  if (list.length === 0) return [];
  const newest = Math.max(...list.map((e) => e.ts_ms));
  const lastStart = Math.floor(newest / BUCKET_MS) * BUCKET_MS;
  const firstStart = lastStart - (MAX_BUCKETS - 1) * BUCKET_MS;
  const byStart = new Map<number, TrafficBucket>();
  for (const e of list) {
    const start = Math.floor(e.ts_ms / BUCKET_MS) * BUCKET_MS;
    if (start < firstStart) continue;
    let b = byStart.get(start);
    if (!b) {
      b = { start, ok: 0, warn: 0, err: 0 };
      byStart.set(start, b);
    }
    if (e.status >= 500) b.err += 1;
    else if (e.status >= 400) b.warn += 1;
    else b.ok += 1;
  }
  const out: TrafficBucket[] = [];
  for (let s = firstStart; s <= lastStart; s += BUCKET_MS) {
    out.push(byStart.get(s) ?? { start: s, ok: 0, warn: 0, err: 0 });
  }
  // Trim leading empty buckets so the strip starts at the first traffic.
  while (out.length > 1 && out[0].ok + out[0].warn + out[0].err === 0) out.shift();
  return out;
}

function p95(values: number[]): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.ceil(0.95 * sorted.length) - 1)];
}

export function LiveTrafficPanel() {
  const [entries, setEntries] = useState<LogTrafficEntry[]>([]);
  const [paused, setPaused] = useState(false);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [clientFilter, setClientFilter] = useState<string | null>(null);
  const lastSeqRef = useRef(0);
  const inFlightRef = useRef(false);

  const poll = useCallback(async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    try {
      const res = await getLogTraffic(lastSeqRef.current, MAX_ROWS);
      lastSeqRef.current = res.latest_seq;
      if (res.entries.length > 0) {
        setEntries((prev) => {
          const bySeq = new Map<number, LogTrafficEntry>();
          for (const e of prev) bySeq.set(e.seq, e);
          for (const e of res.entries) bySeq.set(e.seq, e);
          return Array.from(bySeq.values())
            .sort((a, b) => a.seq - b.seq)
            .slice(-MAX_ROWS);
        });
      }
      setConnected(true);
      setError(null);
    } catch (e) {
      setConnected(false);
      setError(e instanceof Error ? e.message : String(e));
      // Reset the cursor on failure so a reconnect cannot skip unseen entries.
      lastSeqRef.current = 0;
    } finally {
      inFlightRef.current = false;
    }
  }, []);

  useEffect(() => {
    void poll();
    if (paused) return;
    const id = window.setInterval(() => void poll(), POLL_MS);
    return () => window.clearInterval(id);
  }, [poll, paused]);

  // Read ?client= from the URL on load (Maya's chip links here to filter her traffic).
  useEffect(() => {
    const c = new URLSearchParams(window.location.search).get("client");
    if (c) setClientFilter(c);
  }, []);

  const clear = () => {
    setEntries([]);
    lastSeqRef.current = 0;
  };

  // Newest first for display, optionally narrowed to one client (from ?client=).
  const rows = [...entries]
    .reverse()
    .filter((e) => !clientFilter || e.client_label === clientFilter || e.client_ip === clientFilter);

  // Digest strip data: the same filtered rows, bucketed. Stats cover the
  // bucketed window so the numbers and the bars always agree.
  const buckets = bucketize(rows);
  const maxBucket = Math.max(1, ...buckets.map((b) => b.ok + b.warn + b.err));
  const inWindow = buckets.length ? rows.filter((e) => e.ts_ms >= buckets[0].start) : rows;
  const reqPerMin = buckets.length ? inWindow.length / ((buckets.length * BUCKET_MS) / 60000) : 0;
  const errShare = inWindow.length
    ? (inWindow.filter((e) => e.status >= 400).length / inWindow.length) * 100
    : 0;
  const latencyP95 = p95(inWindow.map((e) => e.duration_ms));

  return (
    <Card className="mb-4 flex flex-col shrink-0">
      <div className="flex items-center justify-between px-3 py-2 border-b border-border">
        <div className="flex items-center gap-2">
          <Radio size={14} className={connected ? "text-emerald-400" : "text-muted"} />
          <span className="text-sm font-semibold">Live Traffic</span>
          <span className="text-[10px] text-muted tabular-nums">
            {entries.length} req{entries.length === 1 ? "" : "s"}
          </span>
          {clientFilter && (
            <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-[10px] text-primary">
              client {clientFilter}
              <button
                type="button"
                onClick={() => setClientFilter(null)}
                title="Clear client filter"
                className="inline-flex"
              >
                <X size={10} />
              </button>
            </span>
          )}
          <span className="flex items-center gap-1 text-[10px]">
            <span
              className={`inline-block w-1.5 h-1.5 rounded-full ${
                connected ? "bg-emerald-400" : error ? "bg-error-text" : "bg-muted"
              }`}
            />
            <span className="text-muted">
              {paused ? "paused" : connected ? "live" : error ? "disconnected" : "connecting"}
            </span>
          </span>
        </div>
        <div className="flex items-center gap-1">
          <button
            className="btn btn-sm btn-ghost"
            onClick={() => setPaused((p) => !p)}
            title={paused ? "Resume live updates" : "Pause live updates"}
          >
            {paused ? <Play size={14} /> : <Pause size={14} />}
          </button>
          <button className="btn btn-sm btn-ghost" onClick={clear} title="Clear view">
            <Trash2 size={14} />
          </button>
        </div>
      </div>

      {error && (
        <div className="px-3 py-1.5 text-[10px] text-error-text bg-error-text/10">
          {error}
        </div>
      )}

      {rows.length > 0 && (
        <div className="px-3 py-2 border-b border-border">
          <div className="flex items-end gap-3">
          <div
            className="flex-1 h-[50px] flex items-end gap-[2px]"
            role="img"
            aria-label="Requests per 5 seconds, stacked by status class"
          >
            {buckets.map((b) => {
              const total = b.ok + b.warn + b.err;
              const pct = (v: number) => `${(v / maxBucket) * 100}%`;
              const label = `${new Date(b.start).toLocaleTimeString()} - ${total} req (${b.ok} ok, ${b.warn} 4xx, ${b.err} 5xx)`;
              return (
                <div
                  key={b.start}
                  className="flex-1 min-w-[2px] h-full flex flex-col justify-end"
                  title={label}
                >
                  {b.err > 0 && <div className="bg-error-text w-full" style={{ height: pct(b.err) }} />}
                  {b.warn > 0 && <div className="bg-amber-400 w-full" style={{ height: pct(b.warn) }} />}
                  {b.ok > 0 && <div className="bg-emerald-400 w-full" style={{ height: pct(b.ok) }} />}
                  {total === 0 && <div className="bg-white/10 w-full" style={{ height: 2 }} />}
                </div>
              );
            })}
          </div>
          <div className="flex gap-3 shrink-0">
            <div>
              <div className="text-sm font-semibold tabular-nums">{reqPerMin.toFixed(0)}</div>
              <div className="text-[9px] text-muted uppercase tracking-wide">req/min</div>
            </div>
            <div>
              <div
                className={`text-sm font-semibold tabular-nums ${errShare > 0 ? "text-warning" : ""}`}
              >
                {errShare.toFixed(0)}%
              </div>
              <div className="text-[9px] text-muted uppercase tracking-wide">errors</div>
            </div>
            <div>
              <div className="text-sm font-semibold tabular-nums">{latencyP95.toFixed(0)}</div>
              <div className="text-[9px] text-muted uppercase tracking-wide">p95 ms</div>
            </div>
          </div>
          </div>
          <div className="flex items-center justify-between mt-1.5 text-[10px] text-muted">
            <span>
              each bar = 5s of requests, height = count, peak {maxBucket}
              {" \u00b7 "}
              {new Date(buckets[0].start).toLocaleTimeString()} to{" "}
              {new Date(buckets[buckets.length - 1].start + BUCKET_MS).toLocaleTimeString()}
            </span>
            <span className="flex items-center gap-2.5 shrink-0">
              <span className="flex items-center gap-1">
                <span className="inline-block w-2 h-2 bg-emerald-400" /> ok
              </span>
              <span className="flex items-center gap-1">
                <span className="inline-block w-2 h-2 bg-amber-400" /> 4xx client error
              </span>
              <span className="flex items-center gap-1">
                <span className="inline-block w-2 h-2 bg-error-text" /> 5xx server error
              </span>
            </span>
          </div>
        </div>
      )}

      {/* shrink-0 is load-bearing: the Log Analytics page root is an h-full
          flex column, and an overflow child is the one element flex layout
          may crush to 0px. Measured 2026-11-29 (T-PLT-75): rows were in
          the DOM and none were visible until this was pinned. */}
      <div className="overflow-auto shrink-0" style={{ maxHeight: 320 }}>
        <table className="w-full text-[11px] tabular-nums">
          <thead className="sticky top-0 bg-background/80 backdrop-blur">
            <tr className="text-muted text-left">
              <th className="px-3 py-1 font-medium">Time</th>
              <th className="px-2 py-1 font-medium">Method</th>
              <th className="px-2 py-1 font-medium">Path</th>
              <th className="px-2 py-1 font-medium">Status</th>
              <th className="px-2 py-1 font-medium text-right">ms</th>
              <th className="px-3 py-1 font-medium">Client</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-6 text-center text-muted">
                  {paused ? "Paused." : "Waiting for requests..."}
                </td>
              </tr>
            )}
            {rows.map((e) => (
              <tr key={e.seq} className="border-t border-border/40 hover:bg-white/5">
                <td className="px-3 py-0.5 text-muted whitespace-nowrap">
                  {e.ts.slice(11, 23)}
                </td>
                <td className={`px-2 py-0.5 font-semibold ${methodClass(e.method)}`}>
                  {e.method}
                </td>
                <td className="px-2 py-0.5 break-all" title={e.query ? `${e.path}?${e.query}` : e.path}>
                  {e.path}
                  {e.query ? <span className="text-muted">?{e.query}</span> : null}
                </td>
                <td className={`px-2 py-0.5 font-semibold ${statusClass(e.status)}`}>{e.status}</td>
                <td className="px-2 py-0.5 text-right text-muted">{e.duration_ms.toFixed(0)}</td>
                <td className="px-3 py-0.5 text-muted font-mono text-[10px]">{e.client_label || e.client_ip}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}