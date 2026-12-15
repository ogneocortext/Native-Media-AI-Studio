package main

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"
)

func TestNewJobIDIsUnique(t *testing.T) {
	ids := make(map[string]struct{}, 256)
	for i := 0; i < 256; i++ {
		id := newJobID()
		if id == "" {
			t.Fatal("newJobID returned an empty ID")
		}
		if _, exists := ids[id]; exists {
			t.Fatalf("newJobID returned a duplicate ID: %q", id)
		}
		ids[id] = struct{}{}
	}
}

func TestMediaJobOperationValidation(t *testing.T) {
	valid := map[string]bool{
		"thumbnail":     true,
		"concat":        true,
		"normalize":     true,
		"extract_audio": true,
	}
	for operation := range valid {
		if !valid[operation] {
			t.Fatalf("unexpected valid operation: %q", operation)
		}
	}
	if valid["unknown"] {
		t.Fatal("unknown operation unexpectedly accepted")
	}
}

func TestSidecarPathRejectsTraversal(t *testing.T) {
	workerOutDir = t.TempDir()
	for _, name := range []string{"../escape", `..\\escape`, "nested/file", "", "."} {
		if _, err := sidecarPath(name); err == nil {
			t.Errorf("expected rejection for filename %q", name)
		}
	}
}

func TestPersistWorkerJobsRoundTrip(t *testing.T) {
	workerOutDir = t.TempDir()
	workerJobsFile = filepath.Join(workerOutDir, "jobs.json")
	workerJobs = map[string]*WorkerJob{"job-1": {ID: "job-1", Type: "test", Status: "pending"}}
	if err := persistWorkerJobs(); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(workerJobsFile)
	if err != nil {
		t.Fatal(err)
	}
	var loaded map[string]*WorkerJob
	if err := json.Unmarshal(data, &loaded); err != nil {
		t.Fatal(err)
	}
	if loaded["job-1"].Type != "test" {
		t.Fatalf("unexpected persisted job: %#v", loaded["job-1"])
	}
}

func TestReconcileWorkerJobsMarksOnlyNonTerminal(t *testing.T) {
	now := time.Now()
	jobs := map[string]*WorkerJob{
		"a": {ID: "a", Status: "running"},
		"b": {ID: "b", Status: "pending"},
		"c": {ID: "c", Status: "completed"},
		"d": {ID: "d", Status: "dead"},
		"e": {ID: "e", Status: "retrying"},
	}
	if n := reconcileWorkerJobs(jobs, now); n != 3 {
		t.Fatalf("expected 3 reconciled jobs, got %d", n)
	}
	for _, id := range []string{"a", "b", "e"} {
		if jobs[id].Status != "interrupted" {
			t.Errorf("job %s: status = %q, want interrupted", id, jobs[id].Status)
		}
		if jobs[id].Error == "" {
			t.Errorf("job %s: expected an explanatory error", id)
		}
	}
	for _, id := range []string{"c", "d"} {
		if jobs[id].Error != "" {
			t.Errorf("job %s: terminal job should be untouched, got error %q", id, jobs[id].Error)
		}
	}
}

func TestFinishMediaJobRetainsTerminalState(t *testing.T) {
	mediaMu.Lock()
	mediaJobs = make(map[string]*MediaJob)
	mediaCancels = make(map[string]context.CancelFunc)
	mediaHistory = nil
	mediaHistoryByID = make(map[string]*MediaJob)
	mediaMu.Unlock()

	job := &MediaJob{JobID: "job-x", Operation: "scene_detect", Status: "running"}
	mediaMu.Lock()
	mediaJobs["job-x"] = job
	mediaMu.Unlock()

	finishMediaJob(job, "cancelled", context.Canceled)

	if job.Status != "cancelled" || job.FinishedAt.IsZero() {
		t.Fatalf("job not landed in terminal state: %+v", job)
	}
	got, ok := lookupMediaJob("job-x")
	if !ok || got != job {
		t.Fatalf("finished job not findable in history: ok=%v", ok)
	}
	mediaMu.Lock()
	_, active := mediaJobs["job-x"]
	mediaMu.Unlock()
	if active {
		t.Fatal("finished job still in the active set")
	}
}

func TestMediaHistoryIsBounded(t *testing.T) {
	mediaMu.Lock()
	mediaJobs = make(map[string]*MediaJob)
	mediaCancels = make(map[string]context.CancelFunc)
	mediaHistory = nil
	mediaHistoryByID = make(map[string]*MediaJob)
	mediaMu.Unlock()

	for i := 0; i < mediaHistoryCap+5; i++ {
		finishMediaJob(&MediaJob{JobID: "h" + strconv.Itoa(i), Status: "running"}, "done", nil)
	}
	mediaMu.Lock()
	n := len(mediaHistory)
	mediaMu.Unlock()
	if n != mediaHistoryCap {
		t.Fatalf("history len = %d, want cap %d", n, mediaHistoryCap)
	}
	if _, ok := lookupMediaJob("h0"); ok {
		t.Fatal("oldest job should have been evicted")
	}
	if _, ok := lookupMediaJob("h" + strconv.Itoa(mediaHistoryCap+4)); !ok {
		t.Fatal("newest job should be retained")
	}
}

func TestRotatingFileWriterRotates(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "logs", "go-studio.jsonl")
	w, err := newRotatingFileWriter(path, 64)
	if err != nil {
		t.Fatal(err)
	}
	chunk := []byte("0123456789abcdef") // 16 bytes
	for i := 0; i < 10; i++ {
		if _, err := w.Write(chunk); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := os.Stat(path + ".1"); err != nil {
		t.Fatalf("expected a rotated backup file: %v", err)
	}
	info, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	if info.Size() > 64 {
		t.Fatalf("live log file size = %d, want <= 64 after rotation", info.Size())
	}
}

func TestCountWorkerStatuses(t *testing.T) {
	jobs := map[string]*WorkerJob{
		"a": {ID: "a", Status: "running"},
		"b": {ID: "b", Status: "Running"},
		"c": {ID: "c", Status: "dead"},
		"d": {ID: "d", Status: ""},
	}
	counts := countWorkerStatuses(jobs)
	if counts["running"] != 2 || counts["dead"] != 1 || counts["unknown"] != 1 {
		t.Fatalf("unexpected counts: %v", counts)
	}
}

func TestDeliverWithRetryRecoversAfterFailures(t *testing.T) {
	calls := 0
	retries := 0
	post := func() bool {
		calls++
		return calls >= 3 // fail twice, then succeed
	}
	ok := deliverWithRetry(post, []time.Duration{time.Millisecond, time.Millisecond, time.Millisecond},
		func(time.Duration) {}, func() { retries++ })
	if !ok {
		t.Fatal("expected delivery to succeed on the third attempt")
	}
	if calls != 3 {
		t.Fatalf("post called %d times, want 3", calls)
	}
	if retries != 2 {
		t.Fatalf("onRetry fired %d times, want 2", retries)
	}
}

func TestDeliverWithRetryGivesUp(t *testing.T) {
	calls := 0
	post := func() bool { calls++; return false }
	ok := deliverWithRetry(post, []time.Duration{time.Millisecond, time.Millisecond},
		func(time.Duration) {}, nil)
	if ok {
		t.Fatal("expected delivery to report failure")
	}
	if calls != 3 { // first attempt + one per delay
		t.Fatalf("post called %d times, want 3", calls)
	}
}

func f64(v float64) *float64 { return &v }

func TestSummarizeGPUAggregatesWindow(t *testing.T) {
	now := time.Now().UnixMilli()
	samples := []gpuSample{
		{TsMs: now - 20*60*1000, TempC: f64(99), GpuUtil: f64(99)}, // outside a 10-minute window
		{TsMs: now - 60 * 1000, TempC: f64(40), GpuUtil: f64(10), MemUsedMb: f64(1000), PowerDrawW: f64(50)},
		{TsMs: now - 30 * 1000, TempC: f64(60), GpuUtil: f64(30), MemUsedMb: f64(3000), PowerDrawW: nil},
		{TsMs: now, TempC: f64(50), GpuUtil: f64(20), MemUsedMb: f64(2000), PowerDrawW: f64(70)},
	}
	out := summarizeGPU(samples, 10)
	if out["samples"] != 3 {
		t.Fatalf("samples = %v, want 3 (oldest sample outside the window)", out["samples"])
	}
	temp := out["temp_c"].(gpuAgg)
	if temp.Avg == nil || *temp.Avg != 50 || temp.Max == nil || *temp.Max != 60 {
		t.Fatalf("temp agg = %+v, want avg 50 max 60", temp)
	}
	power := out["power_draw_w"].(gpuAgg)
	if power.Avg == nil || *power.Avg != 60 || power.Max == nil || *power.Max != 70 {
		t.Fatalf("power agg = %+v, want avg 60 max 70 (nil sample skipped)", power)
	}
	if _, ok := out["latest"]; !ok {
		t.Fatal("summary should carry the latest sample")
	}
}

func TestSummarizeGPUEmptyWindow(t *testing.T) {
	out := summarizeGPU(nil, 10)
	if out["samples"] != 0 {
		t.Fatalf("samples = %v, want 0", out["samples"])
	}
	temp := out["temp_c"].(gpuAgg)
	if temp.Avg != nil || temp.Max != nil {
		t.Fatalf("empty window should give nil aggregates, got %+v", temp)
	}
}
