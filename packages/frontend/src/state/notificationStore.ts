/**
 * Zustand store for the notification center.
 *
 * Tracks recent SSE-backed notifications, unread counts, preferences,
 * and cross-tab sync state. Persists preferences to localStorage.
 */

import { create } from "zustand";
import { sseService } from "../services/sseService";
import { showToast } from "../utils/toast";
import type { NotificationItem, NotificationPreferences } from "../services/api/notifications";
import {
  fetchNotifications,
  fetchEventsSince,
  getNotificationPreferences,
  saveNotificationPreferences,
} from "../services/api/notifications";
import {
  matchesNotificationPreferences,
  notificationGroupKey,
  toastForEvent,
} from "./notificationFormat";

export type { NotificationItem, NotificationPreferences };

const MAX_HISTORY = 100;

  // Grouping/prefs/toast routing lives in notificationFormat.ts, which knows
  // the real backend event types and both job_update payload shapes.
  function groupKeyFor(name: string, data: Record<string, unknown> | null): string | null {
    return name ? notificationGroupKey(name, data) : null;
  }

  interface NotificationState {
    items: NotificationItem[];
    /** Ids the user has read. Note: countUnread recomputes on every mutation,
     * so "mark all read" survives subsequent SSE items. */
    readIds: string[];
    unreadCount: number;
    preferences: NotificationPreferences;
    isPanelOpen: boolean;

    /** Last backend health status that was surfaced as a toast, so repeated
     * SSE health events (health_update + system.health_changed fire together
     * on every health tick) don't re-toast the same status. */
    lastToastedHealthStatus: string | null;

    // Actions
    addItem: (item: NotificationItem) => void;
  addItems: (items: NotificationItem[]) => void;
  markAllRead: () => void;
  markRead: (id: string) => void;
  clearAll: () => void;
  setPreferences: (prefs: NotificationPreferences) => void;
  setPanelOpen: (open: boolean) => void;
  setLastToastedHealthStatus: (status: string | null) => void;
  loadHistory: () => Promise<void>;
  syncSinceLastId: () => Promise<void>;
  flushOfflineQueue: () => void;
}

function countUnread(items: NotificationItem[], readIds: string[]): number {
  const read = new Set(readIds);
  return items.reduce((count, item) => count + (item.id && !read.has(item.id) ? 1 : 0), 0);
}

/** Trim readIds so it never outgrows the items it refers to. */
function pruneReadIds(readIds: string[], items: NotificationItem[]): string[] {
  const present = new Set(items.map((item) => item.id).filter(Boolean));
  return readIds.filter((id) => present.has(id));
}

export const useNotificationStore = create<NotificationState>((set, get) => ({
  items: [],
  readIds: [],
  unreadCount: 0,
  preferences: getNotificationPreferences(),
  isPanelOpen: false,
  lastToastedHealthStatus: null,

  addItem: (item) => {
    set((state) => {
      const gkey = groupKeyFor(item.type ?? "", item.data);
      let items = state.items;

      // Precompute each existing item's group key once so the regex tests run
      // once per item instead of once per map/filter pass.
      const existingKeys = items.map((existing) => groupKeyFor(existing.type ?? "", existing.data));

      if (gkey) {
        // Replace the most recent item of the same group in place (keeping
        // its id, so an already-read notification stays read), drop any
        // older ones of the same group, and keep nothing pre-existing
        // matching the incoming id.
        const replacedIdx = existingKeys.findIndex((k) => k === gkey);
        if (replacedIdx >= 0) {
          // Immutable update at index (ES2023 .with()) — no splice/mutation.
          items = items
            .map((existing, index) =>
              index === replacedIdx ? { ...item, id: items[replacedIdx].id } : existing,
            )
            .filter((_existing, index) => existingKeys[index] !== gkey || index === replacedIdx);
        } else {
          // Same id arriving again (reconnect replay, history reload) must
          // update the existing row, never append a duplicate key.
          const idx = items.findIndex((existing) => existing.id === item.id);
          if (idx >= 0) {
            const updated = { ...item, id: items[idx].id };
            items = [updated, ...items.filter((_, i) => i !== idx)];
          } else {
            items = [item, ...items];
          }
        }
      }
      items = items.slice(0, MAX_HISTORY);
      const readIds = pruneReadIds(state.readIds, items);
      return { items, readIds, unreadCount: countUnread(items, readIds) };
    });
  },

  addItems: (incoming) => {
    set((state) => {
      const merged = [...incoming, ...state.items];
      // Exact-id dedupe first (history + live SSE races produce copies).
      const seenIds = new Set<string>();
      const byId = merged.filter((item) => {
        if (item.id && seenIds.has(item.id)) return false;
        if (item.id) seenIds.add(item.id);
        return true;
      });
      // Then group-collapse: newest wins, only the first per group survives.
      const seenGroups = new Set<string>();
      const items = byId
        .filter((item) => {
          const gkey = groupKeyFor(item.type ?? "", item.data);
          if (!gkey) return true;
          if (seenGroups.has(gkey)) return false;
          seenGroups.add(gkey);
          return true;
        })
        .slice(0, MAX_HISTORY);
      const readIds = pruneReadIds(state.readIds, items);
      return { items, readIds, unreadCount: countUnread(items, readIds) };
    });
  },

  markAllRead: () =>
    set((state) => ({
      readIds: state.items.map((item) => item.id).filter(Boolean),
      unreadCount: 0,
    })),

  markRead: (id) =>
    set((state) => {
      if (!state.items.some((item) => item.id === id)) return state;
      const readIds = [...new Set([...state.readIds, id])];
      return { readIds, unreadCount: countUnread(state.items, readIds) };
    }),

  clearAll: () => set({ items: [], readIds: [], unreadCount: 0 }),

  setPreferences: (prefs) => {
    saveNotificationPreferences(prefs);
    set({ preferences: prefs });
  },

  setPanelOpen: (open) => set({ isPanelOpen: open }),

  setLastToastedHealthStatus: (status: string | null) =>
    set({ lastToastedHealthStatus: status }),

  loadHistory: async () => {
    try {
      const items = await fetchNotifications();
      get().addItems(items);
      get().markAllRead();
    } catch (error) {
      console.warn("[notifications] loadHistory failed", error);
    }
  },

  syncSinceLastId: async () => {
    try {
      // Items carry the numeric SSE sequence in `seq` (live) or a numeric
      // string `id` (history). Catch up from the newest one we hold.
      const lastSeq = Math.max(0, ...get().items.map((item) => item.seq ?? (Number(item.id) || 0)));
      if (!lastSeq) return;
      const events = await fetchEventsSince(lastSeq);
      const mapped: NotificationItem[] = [];
      for (const ev of events) {
        if (!ev.id || ev.data == null) continue;
        // The endpoint returns the SSE payload as a JSON-encoded string.
        let inner: Record<string, unknown> | null = null;
        if (typeof ev.data === "string") {
          try {
            inner = JSON.parse(ev.data) as Record<string, unknown>;
          } catch {
            continue;
          }
        } else if (typeof ev.data === "object") {
          inner = ev.data as Record<string, unknown>;
        }
        if (!inner) continue;
        const seq = Number(ev.id);
        mapped.push({
          id: ev.id,
          seq: Number.isNaN(seq) ? undefined : seq,
          type: (inner.type as string | null) ?? null,
          data: (inner.data as Record<string, unknown> | null) ?? null,
          timestamp: (inner.timestamp as string | null) ?? null,
          priority: ((inner.priority as string | undefined) ??
            "medium") as NotificationItem["priority"],
        });
      }
      get().addItems(mapped);
    } catch (error) {
      console.warn("[notifications] syncSinceLastId failed", error);
    }
  },

  flushOfflineQueue: () => {
    const queued = sseService.drainOfflineQueue();
    for (const message of queued) {
      handleIncomingSSE(message, useNotificationStore.getState);
    }
  },
}));

let subscriptions: { unsubMessage: () => void; unsubState: () => void } | null = null;

export function connectNotificationSSE(): void {
  if (subscriptions) return;
  const unsubMessage = sseService.subscribe((message) => {
    handleIncomingSSE(message, useNotificationStore.getState);
  });
  const unsubState = sseService.onStateChange((connected) => {
    if (connected) {
      useNotificationStore.getState().flushOfflineQueue();
    }
  });
  subscriptions = { unsubMessage, unsubState };
  sseService.connect();
}

export function disconnectNotificationSSE(): void {
  subscriptions?.unsubMessage();
  subscriptions?.unsubState();
  subscriptions = null;
  sseService.disconnect();
}

export function handleIncomingSSE(message: Record<string, unknown>, get: () => NotificationState) {
  const data = message.data as Record<string, unknown> | undefined;
  if (!data) return;

  const type = message.type as string | undefined;
  const eventType = data.type as string | undefined;
  const name = type ?? eventType;
  if (!name) return;

  const isNotification = isNotificationEvent(name);
  if (!isNotification) return;

  const prefs = get().preferences;
  if (!matchesNotificationPreferences(name, data, prefs)) return;

  // The SSE envelope id (stamped by sseService as __sseId) is the same
  // numeric sequence /api/notifications and /api/events/since use, so it is
  // the canonical dedupe/catch-up key. Fall back to the event's own id.
  const rawSeq = message.__sseId;
  const seq =
    typeof rawSeq === "number" || typeof rawSeq === "string" ? Number(rawSeq) : Number.NaN;
  const hasSeq = !Number.isNaN(seq);
  const idValue = hasSeq
    ? String(seq)
    : ((data.id ?? message.id ?? `${Date.now()}-${Math.random()}`) as string);
  const id = String(idValue);
  const priority = (message.priority ?? data.priority ?? "medium") as NotificationItem["priority"];
  const item: NotificationItem = {
    id,
    seq: hasSeq ? seq : undefined,
    type: name,
    data,
    timestamp:
      (data.timestamp as string | null) ??
      (message.timestamp as string | null) ??
      new Date().toISOString(),
    priority,
  };

  get().addItem(item);

  // Interruptive surfacing: toasts for events the user should see even when
  // the panel is closed. Job lifecycle toasts stay with jobStore.
  //
  // Dedupe health toasts: the backend publishes both health_update and
  // system.health_changed on every health tick, so the same status would
  // re-toast forever. Only surface a health toast when the status actually
  // changes. Always remember the last status seen so a recovery→regression
  // cycle re-toasts.
  let healthStatus: string | null = null;
  if (name === "system.health_changed" || name === "health_update") {
    healthStatus =
      typeof data.status === "string"
        ? data.status
        : typeof data.overall === "string"
          ? data.overall
          : null;
  }

  const directive = toastForEvent({ type: name, data, priority }, prefs);
  const toastKey = `notif-${groupKeyFor(name, data) ?? id}`;
  if (directive) {
    if (healthStatus) {
      // Compare against the last status we toasted before updating it, so
      // the first occurrence of a new status always toasts.
      const lastToasted = get().lastToastedHealthStatus;
      if (healthStatus !== lastToasted) {
        showToast(directive.message, {
          type: directive.toastType,
          detail: directive.detail,
          duration: directive.duration,
          priority: priority === "urgent" ? "urgent" : priority === "high" ? "high" : "medium",
          key: toastKey,
        });
      }
    } else {
      showToast(directive.message, {
        type: directive.toastType,
        detail: directive.detail,
        duration: directive.duration,
        priority: priority === "urgent" ? "urgent" : priority === "high" ? "high" : "medium",
        key: toastKey,
      });
    }
  }
  // Remember the last health status seen, even when the current status
  // doesn't warrant a toast (e.g. "healthy"). This way a recovery followed
  // by re-degradation re-toasts correctly.
  if (healthStatus) {
    get().setLastToastedHealthStatus(healthStatus);
  }
}

/** Real event types the backend publishes (see app/core/event_bus.py). */
function isNotificationEvent(name: string): boolean {
  switch (name) {
    case "job_update":
    case "job_progress":
    case "queue_update":
    case "system.health_changed":
    case "system.resource_warning":
    case "adapter_status_changed":
    case "notification":
    case "health_update":
      return true;
    default:
      return false;
  }
}
