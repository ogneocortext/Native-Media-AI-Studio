package main

// Windows process control for media jobs: ffmpeg is a single process, but
// a cancel must be true for the whole tree in case a future operation
// wraps a helper, so cancellation goes through taskkill /T /F (the same
// tree kill the fleet's task work uses) with a plain Kill fallback.

import (
	"os"
	"os/exec"
	"strconv"
)

func prepareCommand(cmd *exec.Cmd) {
	// No process-group setup exists (or is needed) on Windows; the tree
	// kill in killProcessTree does the work.
}

func killProcessTree(p *os.Process) error {
	if p == nil {
		return nil
	}
	out, err := exec.Command("taskkill", "/PID", strconv.Itoa(p.Pid), "/T", "/F").CombinedOutput()
	if err == nil {
		_ = out
		return nil
	}
	// taskkill missing or the process already gone: fall back to the
	// direct kill so a cancel never silently does nothing.
	return p.Kill()
}
