package main

// Port 3854 listener — the go-gpu role: fast GPU telemetry via nvidia-smi.
//
// The backend's resource monitor samples NVML on a ~30 s cadence for the
// gpu_telemetry table; this listener polls nvidia-smi every GPU_POLL_MS
// (default 2000) and keeps a ring buffer, giving agents and dashboards a
// ~2 s-fresh view of util/memory/temperature/power without touching NVML
// or the Python event loop. It is a read-only mirror — the DB telemetry
// remains the historical record; nothing here writes to it.
//
// nvidia-smi is used instead of NVML bindings because the official Go
// NVML wrappers target Linux; the CSV query interface is stable on
// Windows and already the fallback path in the backend (T-PLT-95).
// Power fields parse "[N/A]"/"N/A" as null rather than failing.
//
// Routes: GET /api/health, GET /version, GET /api/gpu/latest,
// GET /api/gpu/history?seconds=N&limit=N,
// GET /api/gpu/summary?minutes=N (window avg/max aggregates).
// Config: GO_GPU_PORT (default 3854), GPU_POLL_MS (default 2000),
// GPU_HISTORY_CAP (default 8192 samples ~= 4.5 h at 2 s),
// NVIDIA_SMI (path override).

import (
	"net/http"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"sync"
	"time"
)

const (
	gpuService = "go-gpu"
	gpuVersion = "0.1"
)

// gpuSample is one telemetry tick. Field names mirror the backend's
// gpu_telemetry columns where they overlap so consumers can map directly.
type gpuSample struct {
	TsMs        int64     `json:"ts_ms"`
	Name        string    `json:"name"`
	TempC       *float64  `json:"temp_c"`
	GpuUtil     *float64  `json:"gpu_util"`
	MemCtrlUtil *float64  `json:"mem_ctrl_util"`
	MemUsedMb   *float64  `json:"mem_used_mb"`
	MemTotalMb  *float64  `json:"mem_total_mb"`
	PowerDrawW  *float64  `json:"power_draw_w"`
	PowerLimitW *float64  `json:"power_limit_w"`
	SmClockMhz  *float64  `json:"sm_clock_mhz"`
	MemClockMhz *float64  `json:"mem_clock_mhz"`
	FanUtil     *float64  `json:"fan_util"`
	Processes   []gpuProc `json:"processes"`
}

type gpuProc struct {
	Pid    int     `json:"pid"`
	UsedMb float64 `json:"used_mb"`
}

type gpuState struct {
	mu        sync.RWMutex
	samples   []gpuSample
	cap       int
	latest    *gpuSample
	lastErr   string
	pollCount int64
	startedAt time.Time
	smiPath   string
}

var gpu = &gpuState{}

func gpuPollInterval() time.Duration {
	if ms := os.Getenv("GPU_POLL_MS"); ms != "" {
		if n, err := strconv.Atoi(ms); err == nil && n >= 250 {
			return time.Duration(n) * time.Millisecond
		}
	}
	return 2 * time.Second
}

func gpuHistoryCap() int {
	if n, err := strconv.Atoi(os.Getenv("GPU_HISTORY_CAP")); err == nil && n > 0 {
		return n
	}
	return 8192
}

// gpuNum parses one CSV field; "[N/A]"/"N/A"/empty become nil.
func gpuNum(s string) *float64 {
	s = strings.TrimSpace(s)
	if s == "" || strings.EqualFold(s, "[N/A]") || strings.EqualFold(s, "N/A") {
		return nil
	}
	f, err := strconv.ParseFloat(s, 64)
	if err != nil {
		return nil
	}
	return &f
}

func gpuInt(s string) *int {
	f := gpuNum(s)
	if f == nil {
		return nil
	}
	i := int(*f)
	return &i
}

// smiQuery runs one nvidia-smi CSV query and returns field rows.
func smiQuery(query string) ([][]string, error) {
	out, err := exec.Command(
		gpu.smiPath,
		"--query-gpu="+query,
		"--format=csv,noheader,nounits",
	).Output()
	if err != nil {
		return nil, err
	}
	var rows [][]string
	for _, line := range strings.Split(strings.TrimSpace(string(out)), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		parts := strings.Split(line, ",")
		for i := range parts {
			parts[i] = strings.TrimSpace(parts[i])
		}
		rows = append(rows, parts)
	}
	return rows, nil
}

// smiAppsQuery runs the compute-apps query (different nvidia-smi family).
func smiAppsQuery() ([][]string, error) {
	out, err := exec.Command(
		gpu.smiPath,
		"--query-compute-apps=pid,used_memory",
		"--format=csv,noheader,nounits",
	).Output()
	if err != nil {
		return nil, err
	}
	var rows [][]string
	for _, line := range strings.Split(strings.TrimSpace(string(out)), "\n") {
		parts := strings.Split(line, ",")
		if len(parts) >= 2 {
			rows = append(rows, []string{strings.TrimSpace(parts[0]), strings.TrimSpace(parts[1])})
		}
	}
	return rows, nil
}

func pollGPU() {
	rows, err := smiQuery(
		"name,temperature.gpu,utilization.gpu,utilization.memory," +
			"memory.used,memory.total,power.draw,power.limit," +
			"clocks.sm,clocks.mem,fan.speed",
	)
	if err != nil {
		gpu.mu.Lock()
		gpu.lastErr = err.Error()
		gpu.mu.Unlock()
		logger.Warn("gpu poll failed", "error", err)
		return
	}
	if len(rows) == 0 || len(rows[0]) < 11 {
		gpu.mu.Lock()
		gpu.lastErr = "unexpected nvidia-smi output"
		gpu.mu.Unlock()
		return
	}
	f := rows[0]
	s := gpuSample{
		TsMs:        time.Now().UnixMilli(),
		Name:        f[0],
		TempC:       gpuNum(f[1]),
		GpuUtil:     gpuNum(f[2]),
		MemCtrlUtil: gpuNum(f[3]),
		MemUsedMb:   gpuNum(f[4]),
		MemTotalMb:  gpuNum(f[5]),
		PowerDrawW:  gpuNum(f[6]),
		PowerLimitW: gpuNum(f[7]),
		SmClockMhz:  gpuNum(f[8]),
		MemClockMhz: gpuNum(f[9]),
		FanUtil:     gpuNum(f[10]),
		Processes:   []gpuProc{},
	}
	// Per-process compute apps; failure is non-fatal — the aggregate row
	// is still useful without attribution.
	if appRows, err := smiAppsQuery(); err == nil {
		for _, p := range appRows {
			pid := gpuInt(p[0])
			mb := gpuNum(p[1])
			if pid != nil && mb != nil {
				s.Processes = append(s.Processes, gpuProc{Pid: *pid, UsedMb: *mb})
			}
		}
	}
	gpu.mu.Lock()
	gpu.samples = append(gpu.samples, s)
	if len(gpu.samples) > gpu.cap {
		gpu.samples = gpu.samples[len(gpu.samples)-gpu.cap:]
	}
	latest := s
	gpu.latest = &latest
	gpu.pollCount++
	gpu.lastErr = ""
	gpu.mu.Unlock()
}

func gpuRun() {
	gpu.mu.Lock()
	gpu.cap = gpuHistoryCap()
	gpu.startedAt = time.Now()
	gpu.smiPath = "nvidia-smi"
	if p := os.Getenv("NVIDIA_SMI"); p != "" {
		gpu.smiPath = p
	}
	gpu.mu.Unlock()

	interval := gpuPollInterval()
	logger.Info("gpu poller starting", "interval", interval, "cap", gpu.cap)
	for {
		pollGPU()
		time.Sleep(interval)
	}
}

func gpuPayload() map[string]any {
	gpu.mu.RLock()
	defer gpu.mu.RUnlock()
	payload := map[string]any{
		"polls":       gpu.pollCount,
		"buffered":    len(gpu.samples),
		"capacity":    gpu.cap,
		"uptime_secs": time.Since(gpu.startedAt).Seconds(),
		"poll_ms":     gpuPollInterval().Milliseconds(),
	}
	if gpu.lastErr != "" {
		payload["last_error"] = gpu.lastErr
	}
	if gpu.latest != nil {
		payload["latest"] = gpu.latest
	}
	return payload
}

// gpuAgg is one field's average/maximum over a summary window. Nil
// fields mean no sample in the window carried that reading.
type gpuAgg struct {
	Avg *float64 `json:"avg"`
	Max *float64 `json:"max"`
}

func aggGPUField(samples []gpuSample, get func(*gpuSample) *float64) gpuAgg {
	var sum, max float64
	n := 0
	for i := range samples {
		v := get(&samples[i])
		if v == nil {
			continue
		}
		if n == 0 || *v > max {
			max = *v
		}
		sum += *v
		n++
	}
	if n == 0 {
		return gpuAgg{}
	}
	avg := sum / float64(n)
	return gpuAgg{Avg: &avg, Max: &max}
}

// summarizeGPU reduces the ring buffer to window aggregates so a
// consumer asking "how hot / how loaded was the last N minutes" does
// not re-derive it from raw samples. The backend's gpu_telemetry table
// remains the persisted history; this is a live read model only.
func summarizeGPU(samples []gpuSample, minutes int) map[string]any {
	cutoff := time.Now().Add(-time.Duration(minutes) * time.Minute).UnixMilli()
	window := make([]gpuSample, 0, len(samples))
	for _, s := range samples {
		if s.TsMs >= cutoff {
			window = append(window, s)
		}
	}
	out := map[string]any{
		"minutes": minutes,
		"samples": len(window),
		"temp_c": aggGPUField(window, func(s *gpuSample) *float64 { return s.TempC }),
		"gpu_util": aggGPUField(window, func(s *gpuSample) *float64 { return s.GpuUtil }),
		"mem_used_mb": aggGPUField(window, func(s *gpuSample) *float64 { return s.MemUsedMb }),
		"power_draw_w": aggGPUField(window, func(s *gpuSample) *float64 { return s.PowerDrawW }),
	}
	if len(window) > 0 {
		latest := window[len(window)-1]
		out["latest"] = &latest
	}
	return out
}

func gpuMux() *http.ServeMux {
	mux := http.NewServeMux()

	mux.HandleFunc("GET /api/health", cors(func(w http.ResponseWriter, r *http.Request) {
		payload := gpuPayload()
		payload["status"] = "ok"
		payload["service"] = gpuService
		payload["version"] = gpuVersion
		if gpu.latest == nil && gpu.lastErr != "" {
			payload["status"] = "error"
		}
		writeJSON(w, http.StatusOK, payload)
	}))

	mux.HandleFunc("GET /version", versionHandler(gpuService, gpuVersion))

	mux.HandleFunc("GET /api/gpu/latest", cors(func(w http.ResponseWriter, r *http.Request) {
		gpu.mu.RLock()
		latest := gpu.latest
		gpu.mu.RUnlock()
		if latest == nil {
			writeJSON(w, http.StatusServiceUnavailable, map[string]string{
				"error": "no sample yet",
			})
			return
		}
		writeJSON(w, http.StatusOK, latest)
	}))

	mux.HandleFunc("GET /api/gpu/history", cors(func(w http.ResponseWriter, r *http.Request) {
		seconds := 300
		if v := r.URL.Query().Get("seconds"); v != "" {
			if n, err := strconv.Atoi(v); err == nil && n > 0 {
				seconds = n
			}
		}
		limit := 0
		if v := r.URL.Query().Get("limit"); v != "" {
			if n, err := strconv.Atoi(v); err == nil && n > 0 {
				limit = n
			}
		}
		cutoff := time.Now().Add(-time.Duration(seconds) * time.Second).UnixMilli()
		gpu.mu.RLock()
		out := make([]gpuSample, 0, len(gpu.samples))
		for _, s := range gpu.samples {
			if s.TsMs >= cutoff {
				out = append(out, s)
			}
		}
		gpu.mu.RUnlock()
		if limit > 0 && len(out) > limit {
			out = out[len(out)-limit:]
		}
		writeJSON(w, http.StatusOK, map[string]any{
			"samples": out,
			"count":   len(out),
			"seconds": seconds,
		})
	}))

	mux.HandleFunc("GET /api/gpu/summary", cors(func(w http.ResponseWriter, r *http.Request) {
		minutes := 10
		if v := r.URL.Query().Get("minutes"); v != "" {
			if n, err := strconv.Atoi(v); err == nil && n > 0 {
				minutes = n
			}
		}
		if minutes > 240 {
			minutes = 240
		}
		gpu.mu.RLock()
		samples := make([]gpuSample, len(gpu.samples))
		copy(samples, gpu.samples)
		gpu.mu.RUnlock()
		writeJSON(w, http.StatusOK, summarizeGPU(samples, minutes))
	}))

	return mux
}
