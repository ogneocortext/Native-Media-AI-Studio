package main

// Port 3852 listener -- the go-watcher role: output/ directory watcher.
//
// fsnotify watches <PROJECT_ROOT>/output recursively. Writes are debounced
// per path (~1.5 s) and only reported once the file size is stable, so a
// half-written render does not show up in the library. Each settled event
// is POSTed to the backend's /api/outputs/watch-event, which invalidates
// the listing cache and broadcasts an SSE "outputs_changed" nudge -- files
// that appear from outside the backend's own job tracking (external drops,
// long renders finishing on disk) surface without client polling.
//
// Failure posture: if the watch root is missing or fsnotify fails, the
// listener still serves /api/health with status "error" and the backend
// simply never receives events -- the library keeps working exactly as
// before (mtime-cache scans).
//
// Routes: GET /api/health, GET /version, GET /status.
// Config: WATCH_ROOT (default <PROJECT_ROOT>/output),
// BACKEND_URL (default http://127.0.0.1:8004),
// WATCH_DEBOUNCE_MS (default 1500).

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"github.com/fsnotify/fsnotify"
)

const (
	watcherService = "go-watcher"
	watcherVersion = "0.1"
)

// watcherState is the runtime status surface for /api/health and /status.
type watcherState struct {
	mu              sync.Mutex
	root            string
	backendURL      string
	eventsSent      int64
	eventsFail      int64
	eventsRetried   int64
	eventsRecovered int64
	eventsDropped   int64
	lastEvent       string
	lastError       string
	watcherErr      string
	startedAt       time.Time
}

var watchState = &watcherState{}

func watchRoot() string {
	if r := os.Getenv("WATCH_ROOT"); r != "" {
		return r
	}
	return filepath.Join(projectRoot(), "output")
}

func backendBaseURL() string {
	if u := os.Getenv("BACKEND_URL"); u != "" {
		return strings.TrimRight(u, "/")
	}
	return "http://127.0.0.1:8004"
}

func watchDebounce() time.Duration {
	if ms := os.Getenv("WATCH_DEBOUNCE_MS"); ms != "" {
		var n int
		if _, err := fmt.Sscanf(ms, "%d", &n); err == nil && n > 0 {
			return time.Duration(n) * time.Millisecond
		}
	}
	return 1500 * time.Millisecond
}

type pendingWrite struct {
	size    int64
	resched int
}

var (
	watchPending   = make(map[string]*pendingWrite)
	watchPendingMu sync.Mutex
)

// watcherRun is the background goroutine: create the fsnotify watcher,
// add recursive directory watches, and pump events into the debouncer.
func watcherRun() {
	root := watchRoot()
	backend := backendBaseURL()
	debounce := watchDebounce()

	watchState.mu.Lock()
	watchState.root = root
	watchState.backendURL = backend
	watchState.startedAt = time.Now()
	watchState.mu.Unlock()

	if _, err := os.Stat(root); err != nil {
		watchState.mu.Lock()
		watchState.watcherErr = fmt.Sprintf("watch root %s: %v", root, err)
		watchState.mu.Unlock()
		logger.Warn("watcher: root not available", "root", root, "error", err)
		return
	}

	w, err := fsnotify.NewWatcher()
	if err != nil {
		watchState.mu.Lock()
		watchState.watcherErr = fmt.Sprintf("fsnotify: %v", err)
		watchState.mu.Unlock()
		logger.Error("watcher: fsnotify init failed", "error", err)
		return
	}
	defer w.Close()

	// Windows fsnotify is non-recursive: watch every existing directory and
	// add watches for directories created later.
	addDirWatch := func(dir string) {
		if err := w.Add(dir); err != nil {
			logger.Debug("watcher: add dir watch failed", "dir", dir, "error", err)
		}
	}
	err = filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
		if err != nil {
			return nil // skip unreadable entries
		}
		if d.IsDir() {
			addDirWatch(path)
		}
		return nil
	})
	if err != nil {
		watchState.mu.Lock()
		watchState.watcherErr = fmt.Sprintf("walk %s: %v", root, err)
		watchState.mu.Unlock()
		logger.Error("watcher: initial walk failed", "root", root, "error", err)
		return
	}

	logger.Info("watcher: watching", "root", root, "backend", backend)

	for {
		select {
		case event, ok := <-w.Events:
			if !ok {
				return
			}
			if event.Has(fsnotify.Create) {
				if info, err := os.Stat(event.Name); err == nil && info.IsDir() {
					addDirWatch(event.Name)
				}
			}
			if event.Has(fsnotify.Create) || event.Has(fsnotify.Write) || event.Has(fsnotify.Remove) || event.Has(fsnotify.Rename) {
				scheduleWatchEvent(event.Name, debounce)
			}
		case err, ok := <-w.Errors:
			if !ok {
				return
			}
			watchState.mu.Lock()
			watchState.lastError = err.Error()
			watchState.mu.Unlock()
			logger.Warn("watcher: fsnotify error", "error", err)
		}
	}
}

// scheduleWatchEvent debounces writes per path, then verifies the file size
// is stable before reporting -- ffmpeg and other writers touch a file many
// times while it grows.
func scheduleWatchEvent(path string, debounce time.Duration) {
	if shouldIgnoreWatchPath(path) {
		return
	}
	watchPendingMu.Lock()
	if _, exists := watchPending[path]; exists {
		watchPendingMu.Unlock()
		return // already scheduled; the pending check re-stats at fire time
	}
	info, err := os.Stat(path)
	var size int64 = -1
	if err == nil {
		size = info.Size()
	}
	watchPending[path] = &pendingWrite{size: size}
	watchPendingMu.Unlock()

	go func() {
		time.Sleep(debounce)
		settleWatchEvent(path, debounce)
	}()
}

// settleWatchEvent re-stats after the debounce window. If the size changed
// since scheduling the file is still being written -- reschedule (bounded)
// instead of reporting a partial file. Missing file => "deleted".
func settleWatchEvent(path string, debounce time.Duration) {
	watchPendingMu.Lock()
	pw, ok := watchPending[path]
	if !ok {
		watchPendingMu.Unlock()
		return
	}
	delete(watchPending, path)
	watchPendingMu.Unlock()

	info, err := os.Stat(path)
	if err != nil {
		reportWatchEvent(path, "deleted")
		return
	}
	if info.IsDir() {
		return // directory create/delete never changes the file listing
	}
	if pw.size >= 0 && info.Size() != pw.size {
		watchPendingMu.Lock()
		pw.resched++
		resched := pw.resched
		watchPending[path] = pw
		watchPendingMu.Unlock()
		if resched <= 20 { // ~30 s ceiling for very large renders
			go func() {
				time.Sleep(debounce)
				settleWatchEvent(path, debounce)
			}()
			return
		}
	}
	reportWatchEvent(path, "created")
}

// shouldIgnoreWatchPath drops everything the Media Library scanner would
// never list, mirroring _SCAN_EXCLUDE_DIRS / get_file_type /
// _FRAME_SEQ_RE in packages/backend/app/api/outputs_scanner.py +
// outputs_models.py -- keep the two in sync. Without this filter the
// watcher would refetch the library for every log line in output/logs.
var watchExcludedDirs = map[string]bool{
	"agent-state": true, "anime-tests": true, "audio_analysis": true,
	"beat_data": true, "benchmarks": true, "cache": true,
	"fingerprints": true, "image-tests": true, "interaction-audit": true,
	"kb-context-cache": true, "kb-embed-cache": true, "logs": true,
	"metadata": true, "qa": true, "runtime": true, "scratch": true,
	"screenshots": true, "setup-env": true, "structure": true,
	"tests": true, "thumbnails": true, "uploads": true, "workflows": true,
}

// Extensions the library lists: media types from get_file_type plus the
// subtitle sidecars (_EXTRA_LISTED_EXTS) and .json metadata sidecars --
// a sidecar write means a sibling media file's prompt/seed changed, which
// the library displays.
var watchListedExts = map[string]bool{
	".png": true, ".jpg": true, ".jpeg": true, ".gif": true, ".webp": true,
	".bmp": true, ".svg": true, ".tiff": true, ".tif": true, ".avif": true,
	".heic": true, ".heif": true,
	".mp4": true, ".webm": true, ".avi": true, ".mov": true, ".mkv": true,
	".m4v": true, ".ogv": true,
	".mp3": true, ".wav": true, ".flac": true, ".ogg": true, ".oga": true,
	".opus": true, ".m4a": true, ".aac": true, ".wma": true,
	".aiff": true, ".aif": true, ".alac": true, ".amr": true,
	".glb": true, ".gltf": true, ".obj": true, ".fbx": true,
	".ply": true, ".stl": true,
	".lrc": true, ".srt": true, ".vtt": true, ".json": true,
}

func shouldIgnoreWatchPath(path string) bool {
	base := filepath.Base(path)
	if strings.HasPrefix(base, ".") || strings.HasPrefix(base, "_") {
		return true
	}
	for _, suf := range []string{".tmp", ".part", ".partial", ".crdownload", ".download"} {
		if strings.HasSuffix(strings.ToLower(base), suf) {
			return true
		}
	}
	ext := strings.ToLower(filepath.Ext(base))
	if !watchListedExts[ext] {
		return true
	}
	// Any path segment in an excluded dir (or quarantine* pen) is skipped,
	// matching the scanner's `part in _SCAN_EXCLUDE_DIRS` rule.
	rel, err := filepath.Rel(watchRoot(), path)
	if err == nil && !strings.HasPrefix(rel, "..") {
		for _, part := range strings.FieldsFunc(rel, func(r rune) bool {
			return r == '\\' || r == '/'
		}) {
			if watchExcludedDirs[strings.ToLower(part)] || strings.HasPrefix(part, "quarantine") {
				return true
			}
		}
	}
	// Frame-sequence intermediates (frame_0001.png, f000123.png) are pipeline
	// artifacts, not library items -- mirrors _FRAME_SEQ_RE.
	if isFrameSeqName(strings.TrimSuffix(base, ext)) {
		return true
	}
	return false
}

// isFrameSeqName reports whether a file stem is a frame-sequence dump name:
// "frame" or "f" followed by 3-6 digits, with at most one _/- separator
// after "frame". Mirrors _FRAME_SEQ_RE = ^(?:frame[_-]?|f)\d{3,6}$.
func isFrameSeqName(stem string) bool {
	s := strings.ToLower(stem)
	var rest string
	switch {
	case strings.HasPrefix(s, "frame"):
		rest = s[len("frame"):]
		rest = strings.TrimPrefix(rest, "_")
		rest = strings.TrimPrefix(rest, "-")
	case strings.HasPrefix(s, "f"):
		rest = s[1:]
	default:
		return false
	}
	if len(rest) < 3 || len(rest) > 6 {
		return false
	}
	for _, r := range rest {
		if r < '0' || r > '9' {
			return false
		}
	}
	return true
}

// watchRetryDelays is the backoff schedule for re-delivering a report
// the backend did not accept (usually because it is mid-restart). Total
// coverage is about two minutes -- long enough to ride out a restart,
// short enough that a truly dead backend stops costing attempts.
var watchRetryDelays = []time.Duration{
	2 * time.Second, 5 * time.Second, 15 * time.Second,
	30 * time.Second, 60 * time.Second,
}

// postWatchEvent makes one delivery attempt; success is a response with
// no transport error and a status below 400.
func postWatchEvent(path, event string) bool {
	payload, err := json.Marshal(map[string]string{
		"path":  path,
		"event": event,
	})
	if err != nil {
		return false
	}
	resp, err := watchHTTPClient.Post(
		backendBaseURL()+"/api/outputs/watch-event",
		"application/json",
		bytes.NewReader(payload),
	)
	if err != nil {
		watchState.mu.Lock()
		watchState.lastError = err.Error()
		watchState.mu.Unlock()
		return false
	}
	resp.Body.Close()
	return resp.StatusCode < 400
}

// deliverWithRetry calls post until it succeeds or the delays run out,
// sleeping between attempts. Sleep and post are parameters so tests can
// drive the schedule without real time or a real backend.
func deliverWithRetry(post func() bool, delays []time.Duration, sleep func(time.Duration), onRetry func()) bool {
	if post() {
		return true
	}
	for _, d := range delays {
		sleep(d)
		if onRetry != nil {
			onRetry()
		}
		if post() {
			return true
		}
	}
	return false
}

func reportWatchEvent(path, event string) {
	// The backend resolves the path against ITS cwd, which is not
	// necessarily the go-studio working dir -- always send absolute paths.
	if abs, err := filepath.Abs(path); err == nil {
		path = abs
	}
	watchState.mu.Lock()
	watchState.lastEvent = fmt.Sprintf("%s %s", event, path)
	watchState.mu.Unlock()

	if postWatchEvent(path, event) {
		watchState.mu.Lock()
		watchState.eventsSent++
		watchState.mu.Unlock()
		return
	}
	watchState.mu.Lock()
	watchState.eventsFail++
	watchState.mu.Unlock()
	logger.Debug("watcher: report failed, scheduling retries", "path", path, "event", event)

	// A failed report used to be the end of the story, so a backend
	// restart silently ate library events. Retry in the background with
	// backoff; the outcome lands in the retry/recovered/dropped counters.
	go func() {
		ok := deliverWithRetry(
			func() bool { return postWatchEvent(path, event) },
			watchRetryDelays,
			time.Sleep,
			func() {
				watchState.mu.Lock()
				watchState.eventsRetried++
				watchState.mu.Unlock()
			},
		)
		watchState.mu.Lock()
		if ok {
			watchState.eventsSent++
			watchState.eventsRecovered++
		} else {
			watchState.eventsDropped++
		}
		watchState.mu.Unlock()
		if !ok {
			logger.Warn("watcher: report dropped after retries", "path", path, "event", event)
		}
	}()
}

var watchHTTPClient = &http.Client{Timeout: 5 * time.Second}

func watcherPayload() map[string]any {
	watchState.mu.Lock()
	defer watchState.mu.Unlock()
	watchPendingMu.Lock()
	pending := len(watchPending)
	watchPendingMu.Unlock()
	payload := map[string]any{
		"watch_root":       watchState.root,
		"backend_url":      watchState.backendURL,
		"pending":          pending,
		"events_sent":      watchState.eventsSent,
		"events_failed":    watchState.eventsFail,
		"events_retried":   watchState.eventsRetried,
		"events_recovered": watchState.eventsRecovered,
		"events_dropped":   watchState.eventsDropped,
		"last_event":       watchState.lastEvent,
		"uptime_seconds":   time.Since(watchState.startedAt).Seconds(),
	}
	if watchState.lastError != "" {
		payload["last_error"] = watchState.lastError
	}
	if watchState.watcherErr != "" {
		payload["watcher_error"] = watchState.watcherErr
	}
	return payload
}

func watcherMux() *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/health", cors(func(w http.ResponseWriter, r *http.Request) {
		payload := map[string]any{
			"status":  "ok",
			"service": watcherService,
			"version": watcherVersion,
		}
		for k, v := range watcherPayload() {
			payload[k] = v
		}
		writeJSON(w, http.StatusOK, payload)
	}))
	mux.HandleFunc("GET /version", versionHandler(watcherService, watcherVersion))
	mux.HandleFunc("GET /status", cors(func(w http.ResponseWriter, r *http.Request) {
		payload := watcherPayload()
		payload["service"] = watcherService
		payload["version"] = watcherVersion
		writeJSON(w, http.StatusOK, payload)
	}))
	return mux
}
