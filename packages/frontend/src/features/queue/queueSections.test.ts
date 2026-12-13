import { describe, expect, it } from "vitest";
import { splitJobsBySection } from "./QueueList";
import { JobStatus, type Job } from "@shared/types";

function job(status: JobStatus, id: string = status): Job {
  return {
    id,
    status,
    job_type: "image_generation",
    created_at: "2026-12-12T00:00:00Z",
    started_at: null,
    completed_at: null,
    progress: 0,
    message: "",
    error: null,
    result: null,
    params: {},
    output_path: null,
    retry_count: 0,
    max_retries: 3,
    steps: null,
    cutoff_seconds: null,
    cutoff_at: null,
    is_active: false,
    is_terminal: false,
    has_error: false,
    duration_seconds: null,
    seconds_until_cutoff: null,
    is_overdue: false,
    can_retry: false,
    can_cancel: false,
  } as Job;
}

const ALL_STATUSES = Object.values(JobStatus);

describe("splitJobsBySection", () => {
  it("places every status in exactly one section", () => {
    const sections = splitJobsBySection(ALL_STATUSES.map((s) => job(s)));
    const placed = [
      ...(sections.runningJob ? [sections.runningJob] : []),
      ...sections.pendingJobs,
      ...sections.completedJobs,
      ...sections.failedJobs,
      ...sections.deadJobs,
      ...sections.cancelledJobs,
    ];
    expect(placed.map((j) => j.status).sort()).toEqual([...ALL_STATUSES].sort());
  });

  it("rides retrying jobs with the queue, not in a section of their own", () => {
    const sections = splitJobsBySection([job(JobStatus.RETRYING)]);
    expect(sections.pendingJobs.map((j) => j.status)).toEqual([JobStatus.RETRYING]);
  });

  it("gives dead-letter jobs their own bucket", () => {
    const sections = splitJobsBySection([job(JobStatus.DEAD)]);
    expect(sections.deadJobs.map((j) => j.status)).toEqual([JobStatus.DEAD]);
    expect(sections.failedJobs).toEqual([]);
  });

  it("finds the single running job for the hero row", () => {
    const running = job(JobStatus.RUNNING, "run-1");
    const sections = splitJobsBySection([job(JobStatus.PENDING), running]);
    expect(sections.runningJob?.id).toBe("run-1");
  });

  it("returns empty sections for an empty queue", () => {
    const sections = splitJobsBySection([]);
    expect(sections.runningJob).toBeUndefined();
    expect(sections.pendingJobs).toEqual([]);
    expect(sections.deadJobs).toEqual([]);
  });
});
