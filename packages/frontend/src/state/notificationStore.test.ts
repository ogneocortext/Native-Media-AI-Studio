import { describe, expect, it, vi, beforeEach } from "vitest";
import { useNotificationStore, handleIncomingSSE, type NotificationItem } from "./notificationStore";
import { toastForEvent } from "./notificationFormat";

// Mock showToast so we can assert toast calls without touching the DOM.
const mockShowToast = vi.fn();
vi.mock("../utils/toast", () => ({
  showToast: (...args: unknown[]) => {
    mockShowToast(...args);
    return { dismiss: vi.fn(), update: vi.fn(), element: null as unknown as HTMLElement };
  },
}));

const ALL_ON_PREFS = {
  progress: true,
  completed: true,
  failed: true,
  cancelled: true,
  system: true,
  quietHours: { enabled: false, start: "22:00", end: "07:00" },
  push: { enabled: false, subscribed: false },
};

function makeHealthMessage(status: string): Record<string, unknown> {
  return {
    type: "system.health_changed",
    data: { status },
    priority: "medium",
  };
}

function resetStore(lastToastedHealthStatus: string | null = null) {
  useNotificationStore.setState({
    lastToastedHealthStatus,
    items: [],
    readIds: [],
    unreadCount: 0,
    preferences: ALL_ON_PREFS,
    isPanelOpen: false,
  });
}

describe("notificationStore health toast dedupe", () => {
  beforeEach(() => {
    mockShowToast.mockClear();
    resetStore();
  });

  describe("setLastToastedHealthStatus", () => {
    it("stores the given status", () => {
      useNotificationStore.getState().setLastToastedHealthStatus("degraded");
      expect(useNotificationStore.getState().lastToastedHealthStatus).toBe("degraded");
    });

    it("accepts null to clear", () => {
      useNotificationStore.getState().setLastToastedHealthStatus("degraded");
      useNotificationStore.getState().setLastToastedHealthStatus(null);
      expect(useNotificationStore.getState().lastToastedHealthStatus).toBeNull();
    });
  });

  describe("handleIncomingSSE health dedupe", () => {
    it("toasts on first degraded health event", () => {
      handleIncomingSSE(makeHealthMessage("degraded"), useNotificationStore.getState);
      expect(mockShowToast).toHaveBeenCalledTimes(1);
      expect(useNotificationStore.getState().lastToastedHealthStatus).toBe("degraded");
    });

    it("does not re-toast the same health status", () => {
      resetStore("degraded");
      handleIncomingSSE(makeHealthMessage("degraded"), useNotificationStore.getState);
      expect(mockShowToast).toHaveBeenCalledTimes(0);
      expect(useNotificationStore.getState().lastToastedHealthStatus).toBe("degraded");
    });

    it("re-toasts after a recovery→regression cycle", () => {
      resetStore("healthy");
      handleIncomingSSE(makeHealthMessage("degraded"), useNotificationStore.getState);
      expect(mockShowToast).toHaveBeenCalledTimes(1);

      mockShowToast.mockClear();
      resetStore("degraded");
      handleIncomingSSE(makeHealthMessage("healthy"), useNotificationStore.getState);
      expect(mockShowToast).toHaveBeenCalledTimes(0);

      mockShowToast.mockClear();
      resetStore("healthy");
      handleIncomingSSE(makeHealthMessage("degraded"), useNotificationStore.getState);
      expect(mockShowToast).toHaveBeenCalledTimes(1);
      expect(useNotificationStore.getState().lastToastedHealthStatus).toBe("degraded");
    });

    it("updates lastToastedHealthStatus to healthy even though no toast is shown", () => {
      resetStore("degraded");
      handleIncomingSSE(makeHealthMessage("healthy"), useNotificationStore.getState);
      expect(mockShowToast).toHaveBeenCalledTimes(0);
      expect(useNotificationStore.getState().lastToastedHealthStatus).toBe("healthy");
    });

    it("toasts unhealthy status", () => {
      handleIncomingSSE(
        { type: "health_update", data: { status: "unhealthy" }, priority: "high" },
        useNotificationStore.getState,
      );
      expect(mockShowToast).toHaveBeenCalledTimes(1);
      expect(useNotificationStore.getState().lastToastedHealthStatus).toBe("unhealthy");
    });
  });

  describe("toastForEvent health directives", () => {
    it("produces a warning toast for degraded health", () => {
      const directive = toastForEvent(
        { type: "system.health_changed", data: { status: "degraded" }, priority: "medium" },
        ALL_ON_PREFS,
      );
      expect(directive).not.toBeNull();
      expect(directive?.toastType).toBe("warning");
      expect(directive?.message).toBe("System health: degraded");
    });

    it("produces an error toast for unhealthy health", () => {
      const directive = toastForEvent(
        { type: "health_update", data: { status: "unhealthy" }, priority: "high" },
        ALL_ON_PREFS,
      );
      expect(directive).not.toBeNull();
      expect(directive?.toastType).toBe("error");
      expect(directive?.message).toBe("System health: unhealthy");
    });

    it("returns null for healthy health (no toast)", () => {
      const directive = toastForEvent(
        { type: "system.health_changed", data: { status: "healthy" }, priority: "medium" },
        ALL_ON_PREFS,
      );
      expect(directive).toBeNull();
    });
  });
});

describe("notificationStore addItem group refresh", () => {
  beforeEach(() => {
    resetStore();
  });

  const warning = (id: string): NotificationItem => ({
    id,
    type: "system.resource_warning",
    data: { resource_type: "memory", level: "warning" },
    timestamp: "2026-12-16T00:00:00Z",
    priority: "medium",
  });

  it("keeps the notification when its group repeats, under the original id", () => {
    const store = useNotificationStore.getState();
    store.addItem(warning("1"));
    store.addItem(warning("2"));
    const state = useNotificationStore.getState();
    expect(state.items).toHaveLength(1);
    expect(state.items[0].id).toBe("1");
    expect(state.unreadCount).toBe(1);
  });

  it("keeps a read notification read when its group refreshes", () => {
    const store = useNotificationStore.getState();
    store.addItem(warning("1"));
    store.markRead("1");
    expect(useNotificationStore.getState().unreadCount).toBe(0);
    store.addItem(warning("3"));
    const state = useNotificationStore.getState();
    expect(state.items).toHaveLength(1);
    expect(state.unreadCount).toBe(0);
  });

  it("still appends a notification from a different group", () => {
    const store = useNotificationStore.getState();
    store.addItem(warning("1"));
    store.addItem({
      id: "9",
      type: "system.health_changed",
      data: { status: "degraded" },
      timestamp: "2026-12-16T00:00:00Z",
      priority: "medium",
    });
    expect(useNotificationStore.getState().items).toHaveLength(2);
  });
});
