// Command go-studio is the consolidated local sidecar for Native Media AI
// Studio — one process hosting the loopback listeners that used to run
// as separate binaries (go-dashboard :3847, go-media :3848, go-worker :3849,
// go-gateway :3850, go-ports :3851) plus two added later: go-watcher :3852
// and go-mcp :3853.
//
// Consolidation rationale (decision-log D70): the five services were tiny,
// loopback-only HTTP servers that duplicated the same CORS/health/version/
// graceful-shutdown boilerplate. They are merged into one binary with one
// listener per legacy port so every existing caller — backend clients,
// ports.json URLs, port_manager, sse/handler.py broadcasts, and the
// frontend GoServicesCard — keeps working with zero contract changes.
// Each port keeps its legacy route surface and service name in health
// payloads; only the process boundary changed.
//
// Per-listener roles (see each file's doc comment for the full contract):
//
//	dashboard :3847  SSE publish/events mirror (optional; frontend uses
//	                the backend's canonical /api/events)
//	media     :3848  FFmpeg job runner (live: /run ops + scene_detect)
//	worker    :3849  JSON sidecar writer for output/ (live: 4 callers)
//	gateway   :3850  Bridge proxy to unity/blender/comfyui/ollama
//	                (all four configured; unity is the exercised caller)
//	ports     :3851  TCP port-in-use checker (optional accelerator)
//	watcher   :3852  output/ dir watcher -> /api/outputs/watch-event
//	mcp       :3853  native MCP server (streamable HTTP, stateless)
//	gpu       :3854  nvidia-smi telemetry poller (read-only mirror)
//
// Config: per-listener port env vars (GO_DASHBOARD_PORT, GO_MEDIA_PORT,
// GO_WORKER_PORT, GO_GATEWAY_PORT, GO_PORTS_PORT, GO_WATCHER_PORT,
// GO_MCP_PORT, GO_GPU_PORT) override the defaults; PROJECT_ROOT locates
// the worker's output dir; MCP_BRIDGE_* override the gateway's bridge
// table; GPU_POLL_MS / GPU_HISTORY_CAP tune the gpu poller.
package main

import (
	"context"
	"net/http"
	"os"
	"os/signal"
	"runtime"
	"syscall"
	"time"
)

// listener pairs a legacy port env override with its mux.
type listener struct {
	name    string
	port    string
	mux     func() *http.ServeMux
	onStart func() // optional background goroutine (heartbeats)
}

func listeners() []listener {
	return []listener{
		{
			name:    "dashboard",
			port:    envPort("GO_DASHBOARD_PORT", "3847"),
			mux:     dashboardMux,
			onStart: func() { go dashboardHeartbeat() },
		},
		{
			name:    "media",
			port:    envPort("GO_MEDIA_PORT", "3848"),
			mux:     mediaMux,
			onStart: func() { go mediaHeartbeat() },
		},
		{
			name: "worker",
			port: envPort("GO_WORKER_PORT", "3849"),
			mux:  workerMux,
		},
		{
			name: "gateway",
			port: envPort("GO_GATEWAY_PORT", "3850"),
			mux:  gatewayMux,
		},
		{
			name: "ports",
			port: envPort("GO_PORTS_PORT", "3851"),
			mux:  portsMux,
		},
		{
			name:    "watcher",
			port:    envPort("GO_WATCHER_PORT", "3852"),
			mux:     watcherMux,
			onStart: func() { go watcherRun() },
		},
		{
			name: "mcp",
			port: envPort("GO_MCP_PORT", "3853"),
			mux:  mcpMux,
		},
		{
			name:    "gpu",
			port:    envPort("GO_GPU_PORT", "3854"),
			mux:     gpuMux,
			onStart: func() { go gpuRun() },
		},
	}
}

func main() {
	logPath := initLogFile()
	initWorker()

	// Startup banner: one structured line that answers "what started,
	// where, and with what" when a log file is all that survives a crash.
	ports := make([]string, 0, 8)
	for _, l := range listeners() {
		ports = append(ports, l.name+":"+l.port)
	}
	logger.Info("go-studio starting",
		"pid", os.Getpid(),
		"goVersion", runtime.Version(),
		"projectRoot", projectRoot(),
		"logFile", logPath,
		"ffmpeg", ffmpegPath(),
		"listeners", ports,
	)

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	servers := make([]*http.Server, 0, 8)
	for _, l := range listeners() {
		srv := &http.Server{
			// Loopback-only: every consumer is on this machine. The old
			// gateway/media binaries bound all interfaces; tightening to
			// 127.0.0.1 matches the sidecar contract (D70).
			Addr:              "127.0.0.1:" + l.port,
			Handler:           l.mux(),
			ReadHeaderTimeout: 5 * time.Second,
			ReadTimeout:       15 * time.Second,
			WriteTimeout:      30 * time.Second,
			MaxHeaderBytes:    1 << 20,
		}
		servers = append(servers, srv)
		if l.onStart != nil {
			l.onStart()
		}
		go func(name, addr string, s *http.Server) {
			logger.Info("listener up", "role", name, "addr", addr)
			if err := s.ListenAndServe(); err != nil && err != http.ErrServerClosed {
				logger.Error("listener failed", "role", name, "error", err)
				os.Exit(1)
			}
		}(l.name, srv.Addr, srv)
	}

	// Wait for shutdown signal
	<-ctx.Done()
	logger.Info("shutdown signal received, draining listeners...")

	stop() // restore default signal behavior so a second Ctrl+C force-kills

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	for i, srv := range servers {
		if err := srv.Shutdown(shutdownCtx); err != nil {
			logger.Error("listener shutdown failed", "role", listeners()[i].name, "error", err)
		}
	}
	logger.Info("go-studio stopped", "pid", os.Getpid())
}
