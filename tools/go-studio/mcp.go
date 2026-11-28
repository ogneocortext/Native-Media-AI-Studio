package main

// Port 3853 listener — the go-mcp role: native MCP server for agents.
//
// Unlike go-gateway (:3850), which proxies MCP traffic *to* the Unity /
// Blender / ComfyUI / Ollama bridges, this listener IS an MCP server:
// agent hosts (Claude Desktop, opencode, Kilo, Devin) connect directly
// over the streamable-HTTP transport and call tools backed by the same
// Go machinery the other listeners use — ffprobe/ffmpeg ops from media.go,
// the port checker from ports.go, the output/ filter rules from
// watcher.go, and loopback health probes for the whole sidecar.
//
// Transport: github.com/modelcontextprotocol/go-sdk v1.8.x,
// StreamableHTTPHandler in Stateless + JSONResponse mode — the
// sessionless direction of the 2026-07-28 spec. No Mcp-Session-Id
// tracking, no abandoned-session goroutines; GET/DELETE return 405.
//
// Routes: POST /mcp (JSON-RPC: initialize, tools/list, tools/call),
// GET /api/health, GET /version, GET /status.
// Config: GO_MCP_PORT (default 3853); media tools honor the same
// ffmpeg/ffprobe discovery as the media listener.

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"sync"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

const (
	mcpService = "go-mcp"
	mcpVersion = "0.1"
)

// ---------------------------------------------------------------------------
// Tool argument structs (json tags drive the auto-generated input schemas)
// ---------------------------------------------------------------------------

type statusArgs struct{}

type listMediaArgs struct {
	Subdir string `json:"subdir,omitempty" jsonschema:"optional subdirectory under output/ to list (e.g. \"audio\")"`
	Limit  int    `json:"limit,omitempty" jsonschema:"max entries to return (default 200, max 1000)"`
}

type mediaPathArgs struct {
	Path string `json:"path" jsonschema:"media file path: absolute, or relative to the output/ root"`
}

type waveformArgs struct {
	Path      string `json:"path" jsonschema:"audio file path: absolute, or relative to the output/ root"`
	MaxPoints int    `json:"max_points,omitempty" jsonschema:"waveform buckets (default 240, max 2000)"`
}

type portCheckArgs struct {
	Ports []int `json:"ports" jsonschema:"TCP ports to check on 127.0.0.1 (max 100)"`
}

// ---------------------------------------------------------------------------
// Result helpers
// ---------------------------------------------------------------------------

func mcpText(s string) *mcp.CallToolResult {
	return &mcp.CallToolResult{
		Content: []mcp.Content{&mcp.TextContent{Text: s}},
	}
}

func mcpJSON(v any) (*mcp.CallToolResult, any, error) {
	b, err := json.MarshalIndent(v, "", "  ")
	if err != nil {
		return nil, nil, err
	}
	return mcpText(string(b)), nil, nil
}

func mcpErr(format string, args ...any) (*mcp.CallToolResult, any, error) {
	return mcpText(fmt.Sprintf("error: "+format, args...)), nil, nil
}

// resolveMediaPath accepts an absolute path anywhere, or a relative path
// resolved under the watch root (output/). Returns "" for empty input.
func resolveMediaPath(raw string) string {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return ""
	}
	if filepath.IsAbs(raw) {
		return filepath.Clean(raw)
	}
	return filepath.Join(watchRoot(), raw)
}

// ---------------------------------------------------------------------------
// studio_status — fleet health in one call
// ---------------------------------------------------------------------------

type healthTarget struct {
	name       string
	portEnv    string
	defPort    string
	healthPath string
}

// Mirrors _GO_SIDECARS in app/api/health.py plus the backend itself.
var mcpHealthTargets = []healthTarget{
	{"dashboard", "GO_DASHBOARD_PORT", "3847", "/api/health"},
	{"media", "GO_MEDIA_PORT", "3848", "/api/health"},
	{"worker", "GO_WORKER_PORT", "3849", "/health"},
	{"gateway", "GO_GATEWAY_PORT", "3850", "/health"},
	{"ports", "GO_PORTS_PORT", "3851", "/api/health"},
	{"watcher", "GO_WATCHER_PORT", "3852", "/api/health"},
}

var mcpProbeClient = &http.Client{Timeout: 3 * time.Second}

func probeHealth(name, base, path string) map[string]any {
	start := time.Now()
	url := strings.TrimRight(base, "/") + path
	resp, err := mcpProbeClient.Get(url)
	latency := time.Since(start).Milliseconds()
	if err != nil {
		return map[string]any{"status": "offline", "latency_ms": latency, "error": err.Error()}
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 32<<10))
	status := "online"
	if resp.StatusCode >= 400 {
		status = "degraded"
	}
	return map[string]any{"status": status, "latency_ms": latency, "http": resp.StatusCode}
}

func studioStatus(ctx context.Context, req *mcp.CallToolRequest, args statusArgs) (*mcp.CallToolResult, any, error) {
	targets := make([]healthTarget, 0, len(mcpHealthTargets)+1)
	targets = append(targets, mcpHealthTargets...)

	type result struct {
		name   string
		fields map[string]any
	}
	results := make([]result, len(targets)+1)
	var wg sync.WaitGroup
	for i, t := range targets {
		wg.Add(1)
		go func(idx int, t healthTarget) {
			defer wg.Done()
			base := "http://127.0.0.1:" + envPort(t.portEnv, t.defPort)
			results[idx] = result{t.name, probeHealth(t.name, base, t.healthPath)}
		}(i, t)
	}
	// Backend liveness — reuse the watcher's BACKEND_URL resolution.
	wg.Add(1)
	go func() {
		defer wg.Done()
		results[len(targets)] = result{"backend", probeHealth("backend", backendBaseURL(), "/api/health/ping")}
	}()
	wg.Wait()

	out := map[string]any{"service": mcpService, "version": mcpVersion, "listeners": map[string]any{}}
	listeners := out["listeners"].(map[string]any)
	listeners["go-mcp"] = map[string]any{"status": "online", "port": envPort("GO_MCP_PORT", "3853")}
	for _, r := range results {
		listeners[r.name] = r.fields
	}
	return mcpJSON(out)
}

// ---------------------------------------------------------------------------
// list_media — library-shaped files under output/
// ---------------------------------------------------------------------------

type mediaEntry struct {
	Path     string `json:"path"`
	Size     int64  `json:"size_bytes"`
	Modified string `json:"modified"`
}

func listMedia(ctx context.Context, req *mcp.CallToolRequest, args listMediaArgs) (*mcp.CallToolResult, any, error) {
	root := watchRoot()
	sub := strings.TrimSpace(args.Subdir)
	base := root
	if sub != "" {
		base = filepath.Join(root, filepath.FromSlash(sub))
		// Containment: a subdir arg must stay under the watch root.
		rel, err := filepath.Rel(root, base)
		if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			return mcpErr("subdir escapes output root: %s", sub)
		}
	}
	limit := args.Limit
	if limit <= 0 {
		limit = 200
	}
	if limit > 1000 {
		limit = 1000
	}

	entries := make([]mediaEntry, 0, limit)
	var mu sync.Mutex
	var wg sync.WaitGroup
	// Walk top-level scannable dirs in parallel — same exclusion rules as
	// the watcher filter and the backend scanner.
	dirs := make([]string, 0, 8)
	rootEntries, err := os.ReadDir(base)
	if err != nil {
		return mcpErr("cannot read %s: %v", base, err)
	}
	for _, e := range rootEntries {
		if e.IsDir() && !watchExcludedDirs[strings.ToLower(e.Name())] && !strings.HasPrefix(e.Name(), "quarantine") && !strings.HasPrefix(e.Name(), ".") {
			dirs = append(dirs, filepath.Join(base, e.Name()))
		}
	}
	if len(dirs) == 0 {
		dirs = append(dirs, base) // base itself may hold root-level files
	}
	sem := make(chan struct{}, 8)
	for _, dir := range dirs {
		wg.Add(1)
		go func(dir string) {
			defer wg.Done()
			sem <- struct{}{}
			defer func() { <-sem }()
			_ = filepath.WalkDir(dir, func(path string, d os.DirEntry, err error) error {
				if err != nil {
					return nil
				}
				if d.IsDir() {
					name := d.Name()
					if path != dir && (watchExcludedDirs[strings.ToLower(name)] || strings.HasPrefix(name, "quarantine") || strings.HasPrefix(name, ".")) {
						return filepath.SkipDir
					}
					return nil
				}
				if shouldIgnoreWatchPath(path) {
					return nil
				}
				info, err := d.Info()
				if err != nil {
					return nil
				}
				rel, err := filepath.Rel(root, path)
				if err != nil {
					return nil
				}
				mu.Lock()
				if len(entries) < limit*4 { // collect extra, sort+trim below
					entries = append(entries, mediaEntry{
						Path:     filepath.ToSlash(rel),
						Size:     info.Size(),
						Modified: info.ModTime().UTC().Format(time.RFC3339),
					})
				}
				mu.Unlock()
				return nil
			})
		}(dir)
	}
	wg.Wait()

	sort.Slice(entries, func(i, j int) bool { return entries[i].Modified > entries[j].Modified })
	if len(entries) > limit {
		entries = entries[:limit]
	}
	return mcpJSON(map[string]any{
		"root":    filepath.ToSlash(root),
		"count":   len(entries),
		"entries": entries,
	})
}

// ---------------------------------------------------------------------------
// media_probe — ffprobe summary via the media listener's runOp
// ---------------------------------------------------------------------------

type probeStream struct {
	Index      int    `json:"index"`
	Type       string `json:"type"`
	Codec      string `json:"codec"`
	Width      int    `json:"width,omitempty"`
	Height     int    `json:"height,omitempty"`
	SampleRate string `json:"sample_rate,omitempty"`
	Channels   int    `json:"channels,omitempty"`
}

type probeSummary struct {
	Format   string        `json:"format"`
	Duration string        `json:"duration,omitempty"`
	Size     string        `json:"size_bytes,omitempty"`
	BitRate  string        `json:"bit_rate,omitempty"`
	Streams  []probeStream `json:"streams"`
}

func mediaProbe(ctx context.Context, req *mcp.CallToolRequest, args mediaPathArgs) (*mcp.CallToolResult, any, error) {
	input := resolveMediaPath(args.Path)
	if input == "" {
		return mcpErr("path required")
	}
	res, err := runOp(ctx, RunRequest{Operation: "probe", Input: input})
	if err != nil {
		return mcpErr("probe failed: %v", err)
	}
	var raw struct {
		Format struct {
			FormatName string `json:"format_name"`
			Duration   string `json:"duration"`
			Size       string `json:"size"`
			BitRate    string `json:"bit_rate"`
		} `json:"format"`
		Streams []struct {
			Index      int    `json:"index"`
			CodecType  string `json:"codec_type"`
			CodecName  string `json:"codec_name"`
			Width      int    `json:"width"`
			Height     int    `json:"height"`
			SampleRate string `json:"sample_rate"`
			Channels   int    `json:"channels"`
		} `json:"streams"`
	}
	stdout, _ := res["stdout"].(string)
	if err := json.Unmarshal([]byte(stdout), &raw); err != nil {
		return mcpErr("ffprobe output unparsable: %v", err)
	}
	summary := probeSummary{
		Format:   raw.Format.FormatName,
		Duration: raw.Format.Duration,
		Size:     raw.Format.Size,
		BitRate:  raw.Format.BitRate,
		Streams:  make([]probeStream, 0, len(raw.Streams)),
	}
	for _, s := range raw.Streams {
		summary.Streams = append(summary.Streams, probeStream{
			Index: s.Index, Type: s.CodecType, Codec: s.CodecName,
			Width: s.Width, Height: s.Height,
			SampleRate: s.SampleRate, Channels: s.Channels,
		})
	}
	return mcpJSON(summary)
}

// ---------------------------------------------------------------------------
// media_waveform / media_loudness — analysis ops via runOp
// ---------------------------------------------------------------------------

func mediaWaveform(ctx context.Context, req *mcp.CallToolRequest, args waveformArgs) (*mcp.CallToolResult, any, error) {
	input := resolveMediaPath(args.Path)
	if input == "" {
		return mcpErr("path required")
	}
	maxPoints := args.MaxPoints
	if maxPoints <= 0 {
		maxPoints = 240
	}
	if maxPoints > 2000 {
		maxPoints = 2000
	}
	res, err := runOp(ctx, RunRequest{Operation: "waveform", Input: input, MaxPoints: maxPoints})
	if err != nil {
		return mcpErr("waveform failed: %v", err)
	}
	return mcpJSON(map[string]any{
		"path":  filepath.ToSlash(input),
		"count": res["count"],
		"peaks": res["peaks"],
	})
}

var (
	eburIRe    = regexp.MustCompile(`I:\s*(-?[\d.]+)\s*LUFS`)
	eburLraRe  = regexp.MustCompile(`LRA:\s*([\d.]+)\s*LU`)
	eburPeakRe = regexp.MustCompile(`Peak:\s*(-?[\d.]+)\s*dBFS`)
)

func mediaLoudness(ctx context.Context, req *mcp.CallToolRequest, args mediaPathArgs) (*mcp.CallToolResult, any, error) {
	input := resolveMediaPath(args.Path)
	if input == "" {
		return mcpErr("path required")
	}
	res, err := runOp(ctx, RunRequest{Operation: "loudness", Input: input})
	if err != nil {
		return mcpErr("loudness failed: %v", err)
	}
	stderrTail, _ := res["stderr"].(string)
	out := map[string]any{"path": filepath.ToSlash(input)}
	if m := eburIRe.FindStringSubmatch(stderrTail); m != nil {
		out["integrated_lufs"] = m[1]
	}
	if m := eburLraRe.FindStringSubmatch(stderrTail); m != nil {
		out["loudness_range_lu"] = m[1]
	}
	if m := eburPeakRe.FindStringSubmatch(stderrTail); m != nil {
		out["true_peak_dbfs"] = m[1]
	}
	if len(out) == 1 {
		// No EBU summary found — surface the tail so the caller can see why.
		out["stderr_tail"] = stderrTail[max(0, len(stderrTail)-2000):]
	}
	return mcpJSON(out)
}

// ---------------------------------------------------------------------------
// port_check — TCP probe via ports.go's isPortInUse
// ---------------------------------------------------------------------------

func portCheck(ctx context.Context, req *mcp.CallToolRequest, args portCheckArgs) (*mcp.CallToolResult, any, error) {
	if len(args.Ports) == 0 {
		return mcpErr("ports required")
	}
	if len(args.Ports) > 100 {
		return mcpErr("at most 100 ports per call")
	}
	seen := make(map[int]struct{}, len(args.Ports))
	ports := make([]int, 0, len(args.Ports))
	for _, p := range args.Ports {
		if p < 1 || p > 65535 {
			return mcpErr("invalid port %d", p)
		}
		if _, ok := seen[p]; !ok {
			seen[p] = struct{}{}
			ports = append(ports, p)
		}
	}
	results := make([]map[string]any, len(ports))
	var wg sync.WaitGroup
	for i, p := range ports {
		wg.Add(1)
		go func(idx, port int) {
			defer wg.Done()
			results[idx] = map[string]any{"port": port, "in_use": isPortInUse(port)}
		}(i, p)
	}
	wg.Wait()
	return mcpJSON(map[string]any{"ports": results, "total": len(results)})
}

// ---------------------------------------------------------------------------
// Listener
// ---------------------------------------------------------------------------

func mcpMux() *http.ServeMux {
	server := mcp.NewServer(&mcp.Implementation{
		Name:    mcpService,
		Version: mcpVersion,
	}, &mcp.ServerOptions{
		Instructions: "Native Media AI Studio sidecar tools: studio fleet status, output/ media listing, ffprobe/ffmpeg analysis (probe, waveform, loudness), and TCP port checks. All local, loopback-only.",
	})

	mcp.AddTool(server, &mcp.Tool{
		Name:        "studio_status",
		Description: "Health of every go-studio listener plus the backend: status, latency, HTTP code per service.",
	}, studioStatus)

	mcp.AddTool(server, &mcp.Tool{
		Name:        "list_media",
		Description: "List library-eligible files under output/ (media + subtitle + sidecar extensions, scanner exclusions applied), newest first.",
	}, listMedia)

	mcp.AddTool(server, &mcp.Tool{
		Name:        "media_probe",
		Description: "ffprobe a media file: container format, duration, size, bit rate, and per-stream codec/type/dimensions.",
	}, mediaProbe)

	mcp.AddTool(server, &mcp.Tool{
		Name:        "media_waveform",
		Description: "Compute normalized waveform peaks [-1,1] for an audio file (default 240 buckets).",
	}, mediaWaveform)

	mcp.AddTool(server, &mcp.Tool{
		Name:        "media_loudness",
		Description: "Measure EBU R128 loudness: integrated LUFS, loudness range, true peak.",
	}, mediaLoudness)

	mcp.AddTool(server, &mcp.Tool{
		Name:        "port_check",
		Description: "Check whether TCP ports are in use on 127.0.0.1 (max 100 per call).",
	}, portCheck)

	handler := mcp.NewStreamableHTTPHandler(
		func(*http.Request) *mcp.Server { return server },
		&mcp.StreamableHTTPOptions{Stateless: true, JSONResponse: true},
	)

	mux := http.NewServeMux()
	mux.Handle("/mcp", handler)
	mux.HandleFunc("GET /api/health", healthHandler(mcpService, mcpVersion, nil))
	mux.HandleFunc("GET /version", versionHandler(mcpService, mcpVersion))
	mux.HandleFunc("GET /status", cors(func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, map[string]any{
			"service": mcpService,
			"version": mcpVersion,
			"tools":   []string{"studio_status", "list_media", "media_probe", "media_waveform", "media_loudness", "port_check"},
		})
	}))
	return mux
}
