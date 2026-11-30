// Command go-media is an FFmpeg job runner with an optional HTTP server.
//
// Two modes: CLI (`go-media -op thumbnail -in in.mp4 -out out.jpg`) for
// manual/offline use, and `--server` on :3848 exposing POST /process plus
// job tracking (GET /jobs, GET|DELETE /jobs/:id) and an SSE progress stream
// on /events. Concurrency is capped at 4 simultaneous ffmpeg processes.
//
// Wiring status: the backend's services/go_media_client.py calls this server.
// The synchronous POST /run ops (probe, loudness, waveform, thumbnail) are live
// — ffmpeg_tools.py routes through them with a Python-subprocess fallback, and
// outputs_scanner.py uses them for library poster frames. The async POST
// /process job API (thumbnail/normalize/concat/extract_audio) is still
// reserved capacity with no backend caller yet.
//
// Endpoints (server mode): GET /api/health (includes resolved ffmpeg path),
// GET /version, POST /process {input,output,operation,start,duration},
// GET /jobs, GET|DELETE /jobs/:id, GET /events (SSE job.progress).
// Operations: thumbnail, normalize (loudnorm I=-16), concat (segment cut),
// extract_audio (PCM 16-bit 44.1kHz stereo WAV).
// Config: --port flag or default 3848; ffmpeg resolved from PATH then
// %ProgramFiles%/ffmpeg/bin, Git's usr/bin, C:\ffmpeg\bin.
package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"log/slog"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"syscall"
	"time"

	sse "github.com/r3labs/sse/v2"
)

const (
	serviceName = "go-media"
	version     = "0.3"
	buildTime   = "unknown"
)

var (
	eventBus   = sse.New()
	jobStore   = make(map[string]*MediaJob)
	jobCancels = make(map[string]context.CancelFunc)
	jobMu      sync.Mutex
	jobSlots   = make(chan struct{}, 4)
	logger     = slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{
		Level: slog.LevelInfo,
	}))
)

// MediaJob represents a media processing job.
type MediaJob struct {
	JobID     string `json:"job_id,omitempty"`
	Input     string `json:"input"`
	Output    string `json:"output"`
	Operation string `json:"operation"` // "thumbnail", "concat", "normalize", "extract_audio"
	Start     string `json:"start,omitempty"`
	Duration  string `json:"duration,omitempty"`
}

func lookFFmpeg() (string, error) {
	if p, err := exec.LookPath("ffmpeg"); err == nil {
		return p, nil
	}
	candidates := []string{
		filepath.Join(os.Getenv("ProgramFiles"), "ffmpeg", "bin", "ffmpeg.exe"),
		filepath.Join(os.Getenv("ProgramFiles"), "Git", "usr", "bin", "ffmpeg.exe"),
		"C:\\ffmpeg\\bin\\ffmpeg.exe",
	}
	for _, c := range candidates {
		if _, err := os.Stat(c); err == nil {
			return c, nil
		}
	}
	return "", fmt.Errorf("ffmpeg not found on PATH")
}

func ffmpegPath() string {
	p, err := lookFFmpeg()
	if err != nil {
		logger.Warn("ffmpeg not found", "error", err)
		return "missing"
	}
	return p
}

func newJobID() string {
	var value [8]byte
	if _, err := rand.Read(value[:]); err == nil {
		return hex.EncodeToString(value[:])
	}
	return time.Now().UTC().Format("20060102150405.000000000")
}

func emitProgress(jobID, stage string, pct float64) {
	eventBus.Publish("jobs", &sse.Event{
		Event: []byte("job.progress"),
		Data:  []byte(fmt.Sprintf(`{"job_id":"%s","stage":"%s","progress":%.2f}`, jobID, stage, pct)),
	})
}

func run(ctx context.Context, job MediaJob) error {
	ffmpeg, err := lookFFmpeg()
	if err != nil {
		return err
	}

	var args []string
	switch job.Operation {
	case "thumbnail":
		args = []string{
			"-ss", job.Start,
			"-i", job.Input,
			"-vframes", "1",
			"-q:v", "2",
			job.Output,
		}
	case "normalize":
		args = []string{
			"-i", job.Input,
			"-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
			"-ar", "48000",
			"-c:v", "copy",
			job.Output,
		}
	case "concat":
		args = []string{
			"-ss", job.Start,
			"-i", job.Input,
			"-t", job.Duration,
			"-c", "copy",
			job.Output,
		}
	case "extract_audio":
		args = []string{
			"-i", job.Input,
			"-vn",
			"-acodec", "pcm_s16le",
			"-ar", "44100",
			"-ac", "2",
			job.Output,
		}
	default:
		return fmt.Errorf("unknown operation: %s", job.Operation)
	}

	cmd := exec.CommandContext(ctx, ffmpeg, args...)
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	return cmd.Run()
}

func printStatusJSON() {
	status := map[string]string{
		"status":  "ok",
		"ffmpeg":  ffmpegPath(),
		"version": version,
	}
	b, _ := json.MarshalIndent(status, "", "  ")
	fmt.Println(string(b))
}

func main() {
	serverMode := flag.Bool("server", false, "Run as HTTP server on :3848")
	port := flag.String("port", "3848", "HTTP server port (used with --server)")
	op := flag.String("op", "thumbnail", "Operation: thumbnail, concat, normalize, extract_audio")
	in := flag.String("in", "", "Input file path")
	out := flag.String("out", "", "Output file path")
	start := flag.String("start", "00:00:01.000", "Start time for thumbnail")
	duration := flag.Duration("duration", 5*time.Second, "Duration for concat/normalize")
	flag.Parse()

	if *serverMode {
		runMediaServer(*port)
		return
	}

	if *in == "" || *out == "" {
		fmt.Fprintln(os.Stderr, "usage: go-media -op <op> -in <input> -out <output> [--start --duration]")
		fmt.Fprintln(os.Stderr, "   or: go-media --server [--port 3848]")
		os.Exit(2)
	}

	job := MediaJob{
		Input:     *in,
		Output:    *out,
		Operation: *op,
		Start:     *start,
		Duration:  fmt.Sprintf("%.3f", duration.Seconds()),
	}

	if err := run(context.Background(), job); err != nil {
		fmt.Fprintf(os.Stderr, "error: %v\n", err)
		os.Exit(1)
	}
}

func runMediaServer(port string) {
	r := http.NewServeMux()
	eventBus.CreateStream("jobs")

	cors := func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
		w.Header().Set("Access-Control-Allow-Headers", "Accept, Content-Type")
		if r.Method == "OPTIONS" {
			w.WriteHeader(http.StatusNoContent)
			return
		}
	}

	r.HandleFunc("/api/health", func(w http.ResponseWriter, r *http.Request) {
		cors(w, r)
		if r.Method == "OPTIONS" {
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]string{
			"status":  "ok",
			"service": serviceName,
			"version": version,
			"ffmpeg":  ffmpegPath(),
		})
	})

	r.HandleFunc("/version", func(w http.ResponseWriter, r *http.Request) {
		cors(w, r)
		if r.Method == "OPTIONS" {
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]interface{}{
			"service":   serviceName,
			"version":   version,
			"buildTime": buildTime,
			"goVersion": runtime.Version(),
		})
	})

	r.HandleFunc("/process", func(w http.ResponseWriter, r *http.Request) {
		cors(w, r)
		if r.Method == "OPTIONS" {
			return
		}
		if r.Method != http.MethodPost {
			http.Error(w, "POST only", http.StatusMethodNotAllowed)
			return
		}
		var job MediaJob
		if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20)).Decode(&job); err != nil {
			logger.Warn("invalid process payload", "error", err)
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		if job.Input == "" || job.Output == "" {
			http.Error(w, "input and output required", http.StatusBadRequest)
			return
		}
		if job.Operation == "" {
			job.Operation = "thumbnail"
		}
		if job.Start == "" {
			job.Start = "00:00:01.000"
		}
		if job.Duration == "" {
			job.Duration = "00:00:05.000"
		}

		jobID := newJobID()
		job.JobID = jobID
		ctx, cancel := context.WithCancel(context.Background())

		jobMu.Lock()
		jobStore[jobID] = &job
		jobCancels[jobID] = cancel
		jobMu.Unlock()

		emitProgress(jobID, "started", 0.0)
		logger.Info("media job started", "jobID", jobID, "operation", job.Operation)

		select {
		case jobSlots <- struct{}{}:
			go func() {
				defer func() { <-jobSlots }()
				err := run(ctx, job)
				cancel()
				jobMu.Lock()
				delete(jobStore, jobID)
				delete(jobCancels, jobID)
				jobMu.Unlock()
				if err != nil {
					emitProgress(jobID, "error", 0.0)
					logger.Error("media job failed", "jobID", jobID, "error", err)
					return
				}
				emitProgress(jobID, "done", 1.0)
				logger.Info("media job completed", "jobID", jobID)
			}()
		default:
			jobMu.Lock()
			delete(jobStore, jobID)
			delete(jobCancels, jobID)
			jobMu.Unlock()
			http.Error(w, "media job capacity reached", http.StatusServiceUnavailable)
			return
		}

		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusAccepted)
		_ = json.NewEncoder(w).Encode(map[string]string{"status": "accepted", "job_id": jobID})
	})

	r.HandleFunc("/jobs", func(w http.ResponseWriter, r *http.Request) {
		cors(w, r)
		if r.Method == "OPTIONS" {
			return
		}
		jobMu.Lock()
		defer jobMu.Unlock()
		list := make([]*MediaJob, 0, len(jobStore))
		for _, j := range jobStore {
			list = append(list, j)
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(list)
	})

	r.HandleFunc("/jobs/", func(w http.ResponseWriter, r *http.Request) {
		cors(w, r)
		if r.Method == "OPTIONS" {
			return
		}
		jobID := strings.TrimPrefix(r.URL.Path, "/jobs/")
		if jobID == "" || strings.Contains(jobID, "/") {
			http.NotFound(w, r)
			return
		}
		jobMu.Lock()
		job, ok := jobStore[jobID]
		cancel, cancelOK := jobCancels[jobID]
		jobMu.Unlock()
		if !ok {
			http.NotFound(w, r)
			return
		}
		if r.Method == http.MethodGet {
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(job)
			return
		}
		if r.Method == http.MethodDelete && cancelOK {
			cancel()
			w.WriteHeader(http.StatusAccepted)
			return
		}
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
	})

	r.HandleFunc("/events", func(w http.ResponseWriter, r *http.Request) {
		cors(w, r)
		if r.Method == "OPTIONS" {
			return
		}
		eventBus.ServeHTTP(w, r)
	})

	// Heartbeat to keep SSE connections alive
	go func() {
		ticker := time.NewTicker(15 * time.Second)
		defer ticker.Stop()
		for range ticker.C {
			eventBus.Publish("jobs", &sse.Event{
				Event:   []byte("heartbeat"),
				Data:    []byte(`{"alive":true}`),
				Comment: []byte("keep-alive"),
			})
		}
	}()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	log.Printf("go-media listening on :%s", port)
	server := &http.Server{
		Addr:              ":" + port,
		Handler:           r,
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      30 * time.Second,
		MaxHeaderBytes:    1 << 20,
	}

	go func() {
		if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			logger.Error("server failed", "error", err)
			os.Exit(1)
		}
	}()

	// Wait for shutdown signal
	<-ctx.Done()
	logger.Info("shutdown signal received, draining...")

	stop() // restore default signal behavior so a second Ctrl+C force-kills

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := server.Shutdown(shutdownCtx); err != nil {
		logger.Error("server shutdown failed", "error", err)
		os.Exit(1)
	}
	logger.Info("server stopped gracefully")
}
