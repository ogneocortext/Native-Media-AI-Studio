package main

// Port 3848 listener — the go-media role: an FFmpeg job runner.
//
// POST /process accepts {input, output, operation, start, duration} and runs
// ffmpeg asynchronously (max 4 concurrent jobs), reporting progress on the
// /events SSE stream as job.progress events. Job state lives in memory only —
// completed jobs are removed from the store.
//
// Wiring status: services/go_media_client.py calls this listener. The
// synchronous POST /run ops (probe, loudness, waveform, thumbnail) are live —
// ffmpeg_tools.py routes through them with a Python-subprocess fallback, and
// outputs_scanner.py uses them for library poster frames. The async POST
// /process job API is live for scene_detect (edit-analysis cut/silence
// detection). The remaining async operations (thumbnail, normalize, concat,
// extract_audio) are AVAILABLE-BUT-UNUSED: no caller exists, and per
// T-PLT-190 (2026-12-15) they are formally shelved rather than quietly
// rotting -- wiring a first caller (proxy transcodes for playback is the
// named candidate) is a product decision, not a cleanup task.
//
// Operations (async /process): thumbnail, normalize (loudnorm I=-16),
// concat (segment cut), extract_audio (PCM 16-bit 44.1kHz stereo WAV),
// scene_detect (scdet + silencedetect -> JSON at output).
//
// Synchronous ops (POST /run) mirror the backend's ffmpeg_tools.py calls so
// probe/loudness/waveform/thumbnail work runs here (4-way concurrency,
// off the Python event loop) with the Python side falling back to its own
// subprocess path when this listener is down:
//
//	probe      -> ffprobe JSON on stdout, returned as {"stdout": ...}
//	loudness   -> ebur128 verbose on stderr, returned as {"stderr": <tail>}
//	             (the backend parses the EBU R128 summary itself)
//	waveform   -> decode to f32le 22050Hz stereo, bucketed to max_points
//	             peaks in Go, returned as {"peaks": [...], "count": n}
//	thumbnail  -> single frame at start, scaled to width, q:v 3 jpg
//
// Routes: GET /api/health, GET /version, POST /process, GET /jobs,
// GET|DELETE /jobs/{id}, POST /run, GET /events.

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	sse "github.com/r3labs/sse/v2"
)

const (
	mediaService = "go-media"
	mediaVersion = "0.5"
)

var (
	mediaBus     = sse.New()
	mediaJobs    = make(map[string]*MediaJob)
	mediaCancels = make(map[string]context.CancelFunc)
	mediaMu      sync.Mutex
	mediaSlots   = make(chan struct{}, 4)
	// Terminal jobs stay readable for a while: a poller asking about a job
	// that just finished gets its terminal state, not a 404. Bounded so a
	// long-lived sidecar does not accumulate history forever.
	mediaHistory     []*MediaJob
	mediaHistoryByID = make(map[string]*MediaJob)
)

const mediaHistoryCap = 100

// MediaJob is one ffmpeg invocation plus its lifecycle state. Status moves
// queued -> running -> done | error | cancelled; UpdatedAt refreshes on any
// ffmpeg output, so a stale UpdatedAt on a running job means it is wedged.
type MediaJob struct {
	JobID     string  `json:"job_id,omitempty"`
	Input     string  `json:"input"`
	Output    string  `json:"output"`
	Operation string  `json:"operation"` // "thumbnail", "concat", "normalize", "extract_audio", "scene_detect"
	Start     string  `json:"start,omitempty"`
	Duration  string  `json:"duration,omitempty"`
	Threshold float64 `json:"threshold,omitempty"` // scene_detect: scdet threshold (default 10)
	LUFS      float64 `json:"lufs,omitempty"`      // normalize: integrated loudness target (default -16)
	TP        float64 `json:"tp,omitempty"`        // normalize: true-peak ceiling dBTP (default -1.5)

	Status     string    `json:"status,omitempty"` // queued | running | done | error | cancelled
	Error      string    `json:"error,omitempty"`
	QueuedAt   time.Time `json:"queued_at,omitempty"`
	StartedAt  time.Time `json:"started_at,omitempty"`
	UpdatedAt  time.Time `json:"updated_at,omitempty"`
	FinishedAt time.Time `json:"finished_at,omitempty"`
}

// touchMediaJob refreshes a job's UpdatedAt (throttled by the caller where
// the write rate is high, e.g. the stderr tap).
func touchMediaJob(job *MediaJob) {
	mediaMu.Lock()
	job.UpdatedAt = time.Now()
	mediaMu.Unlock()
}

// finishMediaJob moves a job to its terminal state and into the bounded
// history, so its outcome stays queryable after it leaves the active set.
func finishMediaJob(job *MediaJob, status string, runErr error) {
	mediaMu.Lock()
	defer mediaMu.Unlock()
	job.Status = status
	job.FinishedAt = time.Now()
	job.UpdatedAt = job.FinishedAt
	if runErr != nil {
		job.Error = runErr.Error()
	}
	delete(mediaJobs, job.JobID)
	delete(mediaCancels, job.JobID)
	mediaHistory = append(mediaHistory, job)
	mediaHistoryByID[job.JobID] = job
	for len(mediaHistory) > mediaHistoryCap {
		oldest := mediaHistory[0]
		mediaHistory = mediaHistory[1:]
		delete(mediaHistoryByID, oldest.JobID)
	}
}

// lookupMediaJob finds a job in the active set first, then in the terminal
// history.
func lookupMediaJob(id string) (*MediaJob, bool) {
	mediaMu.Lock()
	defer mediaMu.Unlock()
	if job, ok := mediaJobs[id]; ok {
		return job, true
	}
	job, ok := mediaHistoryByID[id]
	return job, ok
}

// progressTapWriter counts any ffmpeg output as job progress: it forwards
// to the real destination and refreshes the job's UpdatedAt at most every
// 250 ms so a chatty encode cannot churn the mutex.
type progressTapWriter struct {
	dst  io.Writer
	job  *MediaJob
	last time.Time
	mu   sync.Mutex
}

func (w *progressTapWriter) Write(p []byte) (int, error) {
	w.mu.Lock()
	if time.Since(w.last) > 250*time.Millisecond {
		w.last = time.Now()
		job := w.job
		w.mu.Unlock()
		touchMediaJob(job)
	} else {
		w.mu.Unlock()
	}
	return w.dst.Write(p)
}

func lookFFmpeg() (string, error) {
	if p, err := exec.LookPath("ffmpeg"); err == nil {
		return p, nil
	}
	candidates := []string{
		filepath.Join(os.Getenv("ProgramFiles"), "ffmpeg", "bin", "ffmpeg.exe"),
		filepath.Join(os.Getenv("ProgramFiles"), "Git", "usr", "bin", "ffmpeg.exe"),
		`C:\ffmpeg\bin\ffmpeg.exe`,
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

func emitMediaProgress(jobID, stage string, pct float64) {
	mediaBus.Publish("jobs", &sse.Event{
		Event: []byte("job.progress"),
		Data:  []byte(fmt.Sprintf(`{"job_id":"%s","stage":"%s","progress":%.2f}`, jobID, stage, pct)),
	})
}

func runMediaJob(ctx context.Context, job *MediaJob) error {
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
		lufs := job.LUFS
		if lufs == 0 {
			lufs = -16
		}
		tp := job.TP
		if tp == 0 {
			tp = -1.5
		}
		args = []string{
			"-i", job.Input,
			"-af", fmt.Sprintf("loudnorm=I=%.1f:TP=%.1f:LRA=11", lufs, tp),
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
	case "scene_detect":
		return runSceneDetect(ctx, job)
	default:
		return fmt.Errorf("unknown operation: %s", job.Operation)
	}

	cmd := exec.CommandContext(ctx, ffmpeg, args...)
	prepareCommand(cmd)
	cmd.Cancel = func() error { return killProcessTree(cmd.Process) }
	cmd.WaitDelay = 5 * time.Second
	cmd.Stdout = os.Stdout
	cmd.Stderr = &progressTapWriter{dst: os.Stderr, job: job}
	return cmd.Run()
}

// ---------------------------------------------------------------------------
// scene_detect -- one ffmpeg pass running scdet (visual cuts) + silencedetect
// (dead air), parsed from stderr into a JSON result file at job.Output.
// ---------------------------------------------------------------------------

var (
	scdLineRe  = regexp.MustCompile(`lavfi\.scd\.score:\s*([0-9.]+),\s*lavfi\.scd\.time:\s*([0-9.]+)`)
	silStartRe = regexp.MustCompile(`silence_start:\s*(-?[0-9.]+)`)
	silEndRe   = regexp.MustCompile(`silence_end:\s*(-?[0-9.]+)`)
)

type sceneHit struct {
	Time  float64 `json:"time"`
	Score float64 `json:"score"`
}

type silenceSpan struct {
	Start float64 `json:"start"`
	End   float64 `json:"end"`
}

func runSceneDetect(ctx context.Context, job *MediaJob) error {
	ffmpeg, err := lookFFmpeg()
	if err != nil {
		return err
	}
	threshold := job.Threshold
	if threshold <= 0 {
		threshold = 10
	}

	baseArgs := []string{
		"-hide_banner", "-nostats",
		"-i", job.Input,
		"-vf", fmt.Sprintf("scdet=threshold=%s", strconv.FormatFloat(threshold, 'f', -1, 64)),
	}
	// silencedetect needs an audio stream; inputs without one make -af fail,
	// so retry video-only when the combined pass errors out.
	args := append(append([]string{}, baseArgs...),
		"-af", "silencedetect=n=-50dB:d=0.5",
		"-f", "null", "-")

	var stderr bytes.Buffer
	newDetectCmd := func(cmdArgs []string) *exec.Cmd {
		c := exec.CommandContext(ctx, ffmpeg, cmdArgs...)
		prepareCommand(c)
		c.Cancel = func() error { return killProcessTree(c.Process) }
		c.WaitDelay = 5 * time.Second
		c.Stdout = os.Stdout
		c.Stderr = io.MultiWriter(&stderr, &progressTapWriter{dst: io.Discard, job: job})
		return c
	}
	cmd := newDetectCmd(args)
	runErr := cmd.Run()
	if runErr != nil && !strings.Contains(stderr.String(), "silence") {
		videoOnly := append(append([]string{}, baseArgs...), "-f", "null", "-")
		stderr.Reset()
		cmd = newDetectCmd(videoOnly)
		runErr = cmd.Run()
	}
	if runErr != nil {
		return fmt.Errorf("scene_detect ffmpeg failed: %v", runErr)
	}

	scenes, silences := parseDetectLog(stderr.String(), threshold)
	result := map[string]any{
		"input":         job.Input,
		"threshold":     threshold,
		"scenes":        scenes,
		"silences":      silences,
		"scene_count":   len(scenes),
		"silence_count": len(silences),
	}
	data, err := json.MarshalIndent(result, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(job.Output, data, 0o644)
}

// parseDetectLog extracts scdet scene hits and silencedetect spans from
// ffmpeg stderr. Scene hits closer than 0.5 s are merged (a cut often fires
// twice, one frame apart) keeping the higher score.
func parseDetectLog(logText string, threshold float64) ([]sceneHit, []silenceSpan) {
	var raw []sceneHit
	var pendingSilenceStart *float64
	var silences []silenceSpan

	for _, line := range strings.Split(logText, "\n") {
		if m := scdLineRe.FindStringSubmatch(line); m != nil {
			score, _ := strconv.ParseFloat(m[1], 64)
			t, _ := strconv.ParseFloat(m[2], 64)
			raw = append(raw, sceneHit{Time: t, Score: score})
			continue
		}
		if m := silStartRe.FindStringSubmatch(line); m != nil {
			v, _ := strconv.ParseFloat(m[1], 64)
			pendingSilenceStart = &v
			continue
		}
		if m := silEndRe.FindStringSubmatch(line); m != nil && pendingSilenceStart != nil {
			end, _ := strconv.ParseFloat(m[1], 64)
			if end > *pendingSilenceStart {
				silences = append(silences, silenceSpan{Start: *pendingSilenceStart, End: end})
			}
			pendingSilenceStart = nil
		}
	}

	sort.Slice(raw, func(i, j int) bool { return raw[i].Time < raw[j].Time })
	scenes := make([]sceneHit, 0, len(raw))
	for _, h := range raw {
		if n := len(scenes); n > 0 && h.Time-scenes[n-1].Time < 0.5 {
			if h.Score > scenes[n-1].Score {
				scenes[n-1] = h
			}
			continue
		}
		scenes = append(scenes, h)
	}
	return scenes, silences
}

// ---------------------------------------------------------------------------
// Synchronous ops (POST /run) -- the ffmpeg_tools.py offload seam.
// ---------------------------------------------------------------------------

// RunRequest is the POST /run payload. Which fields are used depends on
// Operation; unknown fields are ignored.
type RunRequest struct {
	Operation string `json:"operation"` // probe | loudness | waveform | thumbnail
	Input     string `json:"input"`
	Output    string `json:"output,omitempty"`
	Start     string `json:"start,omitempty"`      // thumbnail: "00:00:01.000" or seconds
	Width     int    `json:"width,omitempty"`      // thumbnail: pixel width (default 480)
	MaxPoints int    `json:"max_points,omitempty"` // waveform: buckets (default 240)
}

// runTimeouts mirrors the timeouts ffmpeg_tools.py used for its own
// subprocess calls, so Go-side behaviour is a drop-in replacement.
var runTimeouts = map[string]time.Duration{
	"probe":     30 * time.Second,
	"loudness":  120 * time.Second,
	"waveform":  180 * time.Second,
	"thumbnail": 30 * time.Second,
}

func lookFFprobe() (string, error) {
	if p, err := exec.LookPath("ffprobe"); err == nil {
		return p, nil
	}
	candidates := []string{
		filepath.Join(os.Getenv("ProgramFiles"), "ffmpeg", "bin", "ffprobe.exe"),
		filepath.Join(os.Getenv("ProgramFiles"), "Git", "usr", "bin", "ffprobe.exe"),
		`C:\ffmpeg\bin\ffprobe.exe`,
	}
	for _, c := range candidates {
		if _, err := os.Stat(c); err == nil {
			return c, nil
		}
	}
	return "", fmt.Errorf("ffprobe not found on PATH")
}

// runOp executes one synchronous media op and returns its JSON result.
// stdout/stderr are captured (bounded); waveform peaks are computed here so
// the multi-MB PCM decode never crosses the HTTP boundary.
func runOp(ctx context.Context, req RunRequest) (map[string]any, error) {
	switch req.Operation {
	case "probe":
		return runProbe(ctx, req.Input)
	case "loudness":
		return runLoudness(ctx, req.Input)
	case "waveform":
		return runWaveform(ctx, req.Input, req.MaxPoints)
	case "thumbnail":
		return runThumbnail(ctx, req)
	default:
		return nil, fmt.Errorf("unknown operation: %s", req.Operation)
	}
}

func runProbe(ctx context.Context, input string) (map[string]any, error) {
	ffprobe, err := lookFFprobe()
	if err != nil {
		return nil, err
	}
	cmd := exec.CommandContext(ctx, ffprobe,
		"-hide_banner", "-loglevel", "error",
		"-print_format", "json", "-show_format", "-show_streams", input)
	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	if err := cmd.Run(); err != nil {
		return nil, fmt.Errorf("ffprobe failed: %v", err)
	}
	return map[string]any{"stdout": stdout.String()}, nil
}

// stderrTail keeps the end of ffmpeg's log -- the ebur128 Summary block the
// backend parses lives there, and framelog=verbose makes the full stream huge.
const stderrTailBytes = 128 * 1024

func runLoudness(ctx context.Context, input string) (map[string]any, error) {
	ffmpeg, err := lookFFmpeg()
	if err != nil {
		return nil, err
	}
	cmd := exec.CommandContext(ctx, ffmpeg,
		"-hide_banner", "-loglevel", "info",
		"-i", input,
		"-af", "ebur128=framelog=verbose:peak=true",
		"-f", "null", "-")
	tail := &tailWriter{limit: stderrTailBytes}
	cmd.Stderr = tail
	if err := cmd.Run(); err != nil {
		// ebur128 analysis can exit non-zero on odd inputs; the summary may
		// still be parseable, so return what we captured and let the caller
		// decide -- matching ffmpeg_tools.py, which ignores returncode here.
		logger.Debug("loudness ffmpeg exited non-zero", "error", err)
	}
	return map[string]any{"stderr": string(tail.buf)}, nil
}

// tailWriter keeps only the last `limit` bytes written -- framelog=verbose
// output is unbounded, the EBU summary is at the end.
type tailWriter struct {
	buf   []byte
	limit int
}

func (w *tailWriter) Write(p []byte) (int, error) {
	w.buf = append(w.buf, p...)
	if len(w.buf) > w.limit {
		w.buf = w.buf[len(w.buf)-w.limit:]
	}
	return len(p), nil
}

func stderrTail(b []byte) string {
	if len(b) > stderrTailBytes {
		b = b[len(b)-stderrTailBytes:]
	}
	return string(b)
}

// waveformBuckets mirrors extract_waveform in ffmpeg_tools.py exactly:
// decode to stereo f32le @ 22050 Hz, bucket by frame count, peak = max abs
// across both channels, then normalize each peak to (p/global)*2-1 in
// [-1, 1].
func waveformBuckets(pcm []byte, maxPoints int) []float64 {
	if maxPoints <= 0 {
		maxPoints = 240
	}
	const bytesPerFrame = 4 * 2 // float32 x 2 channels
	totalFrames := len(pcm) / bytesPerFrame
	if totalFrames == 0 {
		return nil
	}
	chunk := totalFrames / maxPoints
	if chunk < 1 {
		chunk = 1
	}
	peaks := make([]float64, 0, maxPoints)
	for off := 0; off < len(pcm) && len(peaks) < maxPoints; off += chunk * bytesPerFrame {
		end := off + chunk*bytesPerFrame
		if end > len(pcm) {
			end = len(pcm)
		}
		if end <= off {
			break
		}
		var peak float64
		for i := off; i < end; i += 4 {
			v := math.Abs(float64(math.Float32frombits(binary.LittleEndian.Uint32(pcm[i:]))))
			if v > peak {
				peak = v
			}
		}
		peaks = append(peaks, peak)
	}
	if len(peaks) == 0 {
		return nil
	}
	globalPeak := 0.0
	for _, p := range peaks {
		if p > globalPeak {
			globalPeak = p
		}
	}
	if globalPeak == 0 {
		globalPeak = 1
	}
	normalized := make([]float64, len(peaks))
	for i, p := range peaks {
		v := p/globalPeak*2 - 1
		if v < -1 {
			v = -1
		} else if v > 1 {
			v = 1
		}
		normalized[i] = v
	}
	return normalized
}

func runWaveform(ctx context.Context, input string, maxPoints int) (map[string]any, error) {
	ffmpeg, err := lookFFmpeg()
	if err != nil {
		return nil, err
	}
	cmd := exec.CommandContext(ctx, ffmpeg,
		"-hide_banner", "-loglevel", "error",
		"-i", input,
		"-ac", "2", "-ar", "22050",
		"-f", "f32le", "-")
	var stdout bytes.Buffer
	cmd.Stdout = &stdout
	if err := cmd.Run(); err != nil {
		return nil, fmt.Errorf("ffmpeg failed to decode audio: %v", err)
	}
	peaks := waveformBuckets(stdout.Bytes(), maxPoints)
	return map[string]any{"peaks": peaks, "count": len(peaks)}, nil
}

func runThumbnail(ctx context.Context, req RunRequest) (map[string]any, error) {
	ffmpeg, err := lookFFmpeg()
	if err != nil {
		return nil, err
	}
	if req.Output == "" {
		return nil, fmt.Errorf("thumbnail requires output")
	}
	width := req.Width
	if width <= 0 {
		width = 480
	}
	start := req.Start
	if start == "" {
		start = "1.000"
	}
	cmd := exec.CommandContext(ctx, ffmpeg,
		"-y", "-hide_banner", "-loglevel", "error",
		"-ss", start,
		"-i", req.Input,
		"-frames:v", "1",
		"-q:v", "3",
		"-vf", fmt.Sprintf("scale=%d:-2", width),
		req.Output)
	if err := cmd.Run(); err != nil {
		return nil, fmt.Errorf("thumbnail failed: %v", err)
	}
	return map[string]any{"output": req.Output}, nil
}

func mediaMux() *http.ServeMux {
	mediaBus.CreateStream("jobs")

	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/health", cors(func(w http.ResponseWriter, r *http.Request) {
		mediaMu.Lock()
		active := len(mediaJobs)
		finished := len(mediaHistory)
		mediaMu.Unlock()
		writeJSON(w, http.StatusOK, map[string]any{
			"status":        "ok",
			"service":       mediaService,
			"version":       mediaVersion,
			"ffmpeg":        ffmpegPath(),
			"active_jobs":   active,
			"finished_jobs": finished,
			"slots_in_use":  len(mediaSlots),
			"slots_total":   cap(mediaSlots),
		})
	}))
	mux.HandleFunc("GET /version", versionHandler(mediaService, mediaVersion))

	mux.HandleFunc("POST /process", cors(func(w http.ResponseWriter, r *http.Request) {
		var job MediaJob
		if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20)).Decode(&job); err != nil {
			logger.Warn("invalid process payload", "error", err)
			writeErr(w, http.StatusBadRequest, err.Error())
			return
		}
		if job.Input == "" || job.Output == "" {
			writeErr(w, http.StatusBadRequest, "input and output required")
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
		job.Status = "queued"
		job.QueuedAt = time.Now()
		job.UpdatedAt = job.QueuedAt
		ctx, cancel := context.WithCancel(context.Background())

		mediaMu.Lock()
		mediaJobs[jobID] = &job
		mediaCancels[jobID] = cancel
		mediaMu.Unlock()

		emitMediaProgress(jobID, "started", 0.0)
		logger.Info("media job started", "jobID", jobID, "operation", job.Operation)

		select {
		case mediaSlots <- struct{}{}:
			go func() {
				defer func() { <-mediaSlots }()
				mediaMu.Lock()
				job.Status = "running"
				job.StartedAt = time.Now()
				job.UpdatedAt = job.StartedAt
				mediaMu.Unlock()
				err := runMediaJob(ctx, &job)
				cancelled := ctx.Err() != nil
				cancel()
				status := "done"
				if err != nil {
					status = "error"
					if cancelled {
						status = "cancelled"
					}
				}
				finishMediaJob(&job, status, err)
				if err != nil {
					emitMediaProgress(jobID, status, 0.0)
					logger.Error("media job ended", "jobID", jobID, "status", status, "error", err)
					return
				}
				emitMediaProgress(jobID, "done", 1.0)
				logger.Info("media job completed", "jobID", jobID)
			}()
		default:
			mediaMu.Lock()
			delete(mediaJobs, jobID)
			delete(mediaCancels, jobID)
			mediaMu.Unlock()
			writeErr(w, http.StatusServiceUnavailable, "media job capacity reached")
			return
		}

		writeJSON(w, http.StatusAccepted, map[string]string{"status": "accepted", "job_id": jobID})
	}))

	// Synchronous ops for the backend's ffmpeg_tools offload. Bounded by the
	// same 4-slot semaphore as async jobs; per-op timeouts mirror the Python
	// subprocess timeouts they replace.
	mux.HandleFunc("POST /run", cors(func(w http.ResponseWriter, r *http.Request) {
		var req RunRequest
		if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20)).Decode(&req); err != nil {
			writeErr(w, http.StatusBadRequest, err.Error())
			return
		}
		if req.Input == "" {
			writeErr(w, http.StatusBadRequest, "input required")
			return
		}
		timeout, ok := runTimeouts[req.Operation]
		if !ok {
			writeErr(w, http.StatusBadRequest, fmt.Sprintf("unknown operation: %s", req.Operation))
			return
		}
		select {
		case mediaSlots <- struct{}{}:
		default:
			writeErr(w, http.StatusServiceUnavailable, "media job capacity reached")
			return
		}
		defer func() { <-mediaSlots }()

		ctx, cancel := context.WithTimeout(r.Context(), timeout)
		defer cancel()
		result, err := runOp(ctx, req)
		if err != nil {
			writeErr(w, http.StatusUnprocessableEntity, err.Error())
			return
		}
		writeJSON(w, http.StatusOK, result)
	}))

	mux.HandleFunc("GET /jobs", cors(func(w http.ResponseWriter, r *http.Request) {
		mediaMu.Lock()
		list := make([]*MediaJob, 0, len(mediaJobs))
		for _, j := range mediaJobs {
			list = append(list, j)
		}
		mediaMu.Unlock()
		writeJSON(w, http.StatusOK, list)
	}))

	mux.HandleFunc("GET /jobs/{id}", cors(func(w http.ResponseWriter, r *http.Request) {
		job, ok := lookupMediaJob(r.PathValue("id"))
		if !ok {
			writeErr(w, http.StatusNotFound, "job not found")
			return
		}
		writeJSON(w, http.StatusOK, job)
	}))

	mux.HandleFunc("DELETE /jobs/{id}", cors(func(w http.ResponseWriter, r *http.Request) {
		id := r.PathValue("id")
		mediaMu.Lock()
		cancel, active := mediaCancels[id]
		mediaMu.Unlock()
		if active {
			// The job's goroutine observes the context, kills the ffmpeg
			// process tree, and lands the job in history as "cancelled".
			cancel()
			w.WriteHeader(http.StatusAccepted)
			return
		}
		if job, ok := lookupMediaJob(id); ok {
			// Already terminal: report the state instead of pretending a
			// cancel happened.
			writeJSON(w, http.StatusOK, job)
			return
		}
		writeErr(w, http.StatusNotFound, "job not found")
	}))

	mux.HandleFunc("GET /events", cors(func(w http.ResponseWriter, r *http.Request) {
		mediaBus.ServeHTTP(w, r)
	}))

	return mux
}

// mediaHeartbeat mirrors the dashboard keep-alive on the jobs stream.
func mediaHeartbeat() {
	ticker := time.NewTicker(15 * time.Second)
	defer ticker.Stop()
	for range ticker.C {
		mediaBus.Publish("jobs", &sse.Event{
			Event:   []byte("heartbeat"),
			Data:    []byte(`{"alive":true}`),
			Comment: []byte("keep-alive"),
		})
	}
}
