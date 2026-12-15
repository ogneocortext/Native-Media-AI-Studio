package main

// Shared helpers used by every listener: CORS, JSON responses, the standard
// health/version payloads, and the crypto-random job ID generator.

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"sync"
	"time"
)

// The logger writes structured JSON lines to stdout and, once
// initLogFile runs (first thing in main), also to a rotating file under
// output/logs -- so a sidecar that dies silently still leaves its last
// words on disk (the T-PLT-170 lesson, applied to the sidecar itself).
var logger = slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
	Level: slog.LevelInfo,
}))

const logFileMaxBytes = 5 << 20 // 5 MiB, one .1 backup kept

// rotatingFileWriter appends to a file, renaming it to <name>.1 (replacing
// any previous backup) once a write would push it past maxBytes.
type rotatingFileWriter struct {
	mu       sync.Mutex
	path     string
	maxBytes int64
	size     int64
	file     *os.File
}

func newRotatingFileWriter(path string, maxBytes int64) (*rotatingFileWriter, error) {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return nil, err
	}
	w := &rotatingFileWriter{path: path, maxBytes: maxBytes}
	if info, err := os.Stat(path); err == nil {
		w.size = info.Size()
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return nil, err
	}
	w.file = f
	return w, nil
}

func (w *rotatingFileWriter) Write(p []byte) (int, error) {
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.size+int64(len(p)) > w.maxBytes && w.size > 0 {
		if err := w.rotate(); err != nil {
			return 0, err
		}
	}
	n, err := w.file.Write(p)
	w.size += int64(n)
	return n, err
}

func (w *rotatingFileWriter) rotate() error {
	if err := w.file.Close(); err != nil {
		return err
	}
	backup := w.path + ".1"
	_ = os.Remove(backup)
	if err := os.Rename(w.path, backup); err != nil {
		return err
	}
	f, err := os.OpenFile(w.path, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	w.file = f
	w.size = 0
	return nil
}

// initLogFile points the logger at stdout + the rotating file and returns
// the file's path. Failure is non-fatal: stdout logging continues and the
// error is reported there.
func initLogFile() string {
	path := filepath.Join(projectRoot(), "output", "logs", "go-studio.jsonl")
	fw, err := newRotatingFileWriter(path, logFileMaxBytes)
	if err != nil {
		logger.Error("log file unavailable, stdout only", "path", path, "error", err)
		return ""
	}
	logger = slog.New(slog.NewJSONHandler(io.MultiWriter(os.Stdout, fw), &slog.HandlerOptions{
		Level: slog.LevelInfo,
	}))
	return path
}

const buildTime = "unknown"

// cors wraps a handler with the permissive local-dev CORS policy every
// listener historically used. OPTIONS preflights short-circuit.
func cors(next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
		w.Header().Set("Access-Control-Allow-Headers", "Accept, Content-Type")
		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		next(w, r)
	}
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeErr(w http.ResponseWriter, status int, msg string) {
	http.Error(w, msg, status)
}

// healthHandler returns the standard liveness payload. serviceName keeps the
// legacy per-listener identity ("go-dashboard", "go-media", ...) so existing
// health checks and the frontend GoServicesCard see unchanged responses.
func healthHandler(serviceName, version string, extra map[string]any) http.HandlerFunc {
	return cors(func(w http.ResponseWriter, r *http.Request) {
		payload := map[string]any{
			"status":  "ok",
			"service": serviceName,
			"version": version,
		}
		for k, v := range extra {
			payload[k] = v
		}
		writeJSON(w, http.StatusOK, payload)
	})
}

func versionHandler(serviceName, version string) http.HandlerFunc {
	return cors(func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, map[string]any{
			"service":   serviceName,
			"version":   version,
			"buildTime": buildTime,
			"goVersion": runtime.Version(),
		})
	})
}

// newJobID returns a random 64-bit hex ID, falling back to a nanosecond
// timestamp if the crypto source fails.
func newJobID() string {
	var value [8]byte
	if _, err := rand.Read(value[:]); err == nil {
		return hex.EncodeToString(value[:])
	}
	return time.Now().UTC().Format("20060102150405.000000000")
}

func envPort(name, fallback string) string {
	if p := os.Getenv(name); p != "" {
		return p
	}
	return fallback
}

// projectRoot resolves PROJECT_ROOT (default ".") -- the studio checkout the
// listeners treat as their working directory.
func projectRoot() string {
	if root := os.Getenv("PROJECT_ROOT"); root != "" {
		return root
	}
	return "."
}
