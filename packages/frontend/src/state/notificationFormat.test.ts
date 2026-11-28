import { describe, expect, it } from "vitest";
import {
  describeNotification,
  humanizeJobType,
  isQuietHours,
  matchesNotificationPreferences,
  normalizeJobEvent,
  notificationGroupKey,
  toastForEvent,
} from "./notificationFormat";
import type { NotificationPreferences } from "../services/api/notifications";

const ALL_ON: NotificationPreferences = {
  progress: true,
  completed: true,
  failed: true,
  cancelled: true,
  system: true,
  quietHours: { enabled: false, start: "22:00", end: "07:00" },
  push: { enabled: false, subscribed: false },
};

const FLAT_JOB_DONE = {
  job_id: "job-1",
  job_type: "video_generation",
  status: "completed",
  progress: 1.0,
  message: "Job completed successfully",
  output_path: "output/video/hero.mp4",
};

const WRAPPED_JOB_FAILED = {
  job: {
    id: "job-2",
    job_type: "audio_master",
    status: "failed",
    progress: 0.4,
    message: "Processing...",
    error: "ffmpeg exited 1",
  },
};

describe("normalizeJobEvent", () => {
  it("reads the flat JobEventData shape", () => {
    const job = normalizeJobEvent("job_update", FLAT_JOB_DONE);
    expect(job).toMatchObject({
      jobId: "job-1",
      jobType: "video_generation",
      status: "completed",
      outputPath: "output/video/hero.mp4",
    });
  });

  it("reads the wrapped { job: {...} } shape", () => {
    const job = normalizeJobEvent("job_update", WRAPPED_JOB_FAILED);
    expect(job).toMatchObject({
      jobId: "job-2",
      jobType: "audio_master",
      status: "failed",
      error: "ffmpeg exited 1",
    });
  });

  it("returns null for non-job events", () => {
    expect(normalizeJobEvent("queue_update", { queued: 1 })).toBeNull();
    expect(normalizeJobEvent(null, {})).toBeNull();
  });
});

describe("describeNotification", () => {
  it("titles a completed job with its type and output basename", () => {
    const d = describeNotification({ type: "job_update", data: FLAT_JOB_DONE });
    expect(d.title).toBe("Video generation completed");
    expect(d.detail).toBe("hero.mp4");
    expect(d.tone).toBe("success");
  });

  it("titles a failed job with its error", () => {
    const d = describeNotification({ type: "job_update", data: WRAPPED_JOB_FAILED });
    expect(d.title).toBe("Audio master failed");
    expect(d.detail).toBe("ffmpeg exited 1");
    expect(d.tone).toBe("error");
  });

  it("describes progress ticks with percent detail", () => {
    const d = describeNotification({
      type: "job_progress",
      data: { job_id: "j", stage: "processing", progress: 0.42, message: "Encoding..." },
    });
    expect(d.title).toBe("Encoding...");
    expect(d.detail).toBe("42%");
  });

  it("describes adapter and health events", () => {
    expect(
      describeNotification({
        type: "adapter_status_changed",
        data: { name: "ComfyUI", status: "disconnected" },
      }).title,
    ).toBe("ComfyUI disconnected");
    expect(
      describeNotification({
        type: "system.health_changed",
        data: { status: "degraded", overall: "degraded" },
      }).tone,
    ).toBe("warning");
    expect(
      describeNotification({
        type: "notification",
        data: { title: "Render done", message: "Your export finished", level: "success" },
      }),
    ).toMatchObject({ title: "Render done", detail: "Your export finished", tone: "success" });
  });
});

describe("notificationGroupKey", () => {
  it("collapses all events for one job together across both shapes", () => {
    expect(notificationGroupKey("job_update", FLAT_JOB_DONE)).toBe("job:job-1");
    expect(notificationGroupKey("job_progress", { job_id: "job-1", progress: 0.5 })).toBe(
      "job:job-1",
    );
    const wrapped = normalizeJobEvent("job_update", WRAPPED_JOB_FAILED);
    expect(notificationGroupKey("job_update", WRAPPED_JOB_FAILED)).toBe(`job:${wrapped?.jobId}`);
  });

  it("keeps distinct health statuses and adapters apart", () => {
    expect(notificationGroupKey("system.health_changed", { status: "degraded" })).not.toBe(
      notificationGroupKey("system.health_changed", { status: "healthy" }),
    );
    expect(notificationGroupKey("adapter_status_changed", { name: "ComfyUI" })).not.toBe(
      notificationGroupKey("adapter_status_changed", { name: "Ollama" }),
    );
  });
});

describe("matchesNotificationPreferences", () => {
  it("routes job statuses to their preference buckets", () => {
    expect(
      matchesNotificationPreferences("job_update", FLAT_JOB_DONE, {
        ...ALL_ON,
        completed: false,
      }),
    ).toBe(false);
    expect(
      matchesNotificationPreferences("job_update", WRAPPED_JOB_FAILED, {
        ...ALL_ON,
        failed: false,
      }),
    ).toBe(false);
    expect(
      matchesNotificationPreferences(
        "job_progress",
        { job_id: "j", progress: 0.5 },
        {
          ...ALL_ON,
          progress: false,
        },
      ),
    ).toBe(false);
  });

  it("never drops explicit notification events", () => {
    expect(
      matchesNotificationPreferences(
        "notification",
        { title: "x", level: "info" },
        { ...ALL_ON, system: false },
      ),
    ).toBe(true);
  });
});

describe("isQuietHours", () => {
  const quiet = {
    ...ALL_ON,
    quietHours: { enabled: true, start: "22:00", end: "07:00" },
  };

  it("handles same-day and overnight windows", () => {
    expect(isQuietHours(quiet, new Date(2026, 0, 1, 23, 30))).toBe(true);
    expect(isQuietHours(quiet, new Date(2026, 0, 1, 3, 0))).toBe(true);
    expect(isQuietHours(quiet, new Date(2026, 0, 1, 12, 0))).toBe(false);
    expect(
      isQuietHours(
        { ...ALL_ON, quietHours: { enabled: true, start: "12:00", end: "14:00" } },
        new Date(2026, 0, 1, 13, 0),
      ),
    ).toBe(true);
    expect(isQuietHours(ALL_ON, new Date(2026, 0, 1, 23, 30))).toBe(false);
  });
});

describe("toastForEvent", () => {
  it("toasts adapter drops and resource criticals, not job/queue noise", () => {
    expect(
      toastForEvent(
        {
          type: "adapter_status_changed",
          data: { name: "ComfyUI", status: "disconnected" },
          priority: "high",
        },
        ALL_ON,
      ),
    ).toMatchObject({ toastType: "warning" });
    expect(
      toastForEvent(
        {
          type: "system.resource_warning",
          data: { resource_type: "vram", level: "critical", message: "VRAM critical" },
          priority: "urgent",
        },
        ALL_ON,
      ),
    ).toMatchObject({ toastType: "error" });
    expect(
      toastForEvent({ type: "job_update", data: FLAT_JOB_DONE, priority: "high" }, ALL_ON),
    ).toBeNull();
    expect(
      toastForEvent({ type: "queue_update", data: { queued: 1 }, priority: "low" }, ALL_ON),
    ).toBeNull();
    // Adapter reconnects are not worth a toast.
    expect(
      toastForEvent(
        {
          type: "adapter_status_changed",
          data: { name: "ComfyUI", status: "connected" },
          priority: "high",
        },
        ALL_ON,
      ),
    ).toBeNull();
  });

  it("suppresses non-error toasts during quiet hours but lets errors through", () => {
    const quiet: NotificationPreferences = {
      ...ALL_ON,
      quietHours: { enabled: true, start: "00:00", end: "23:59" },
    };
    const night = new Date(2026, 0, 1, 2, 0);
    expect(
      toastForEvent(
        {
          type: "adapter_status_changed",
          data: { name: "X", status: "disconnected" },
          priority: "high",
        },
        quiet,
        night,
      ),
    ).toBeNull();
    expect(
      toastForEvent(
        {
          type: "system.resource_warning",
          data: { resource_type: "vram", level: "critical", message: "VRAM critical" },
          priority: "urgent",
        },
        quiet,
        night,
      ),
    ).not.toBeNull();
  });
});

describe("humanizeJobType", () => {
  it("humanizes snake_case job types", () => {
    expect(humanizeJobType("video_generation")).toBe("Video generation");
    expect(humanizeJobType(null)).toBe("Job");
  });
});
