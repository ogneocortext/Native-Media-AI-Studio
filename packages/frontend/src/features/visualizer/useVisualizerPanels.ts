/**
 * useVisualizerPanels — stage chrome, inspector drawer and overlay state.
 *
 * Owns the panel-adjacent UI state that used to live inline in Visualizer.tsx:
 * the chrome auto-hide timer (playback idles the overlays out so the visuals
 * get the full frame), the tabbed inspector drawer, the postfx governor flag,
 * and the mutually-exclusive floating overlays (shortcuts / more / fx) with
 * their click-away dismissal.
 *
 * `openOverlay`/`setOpenOverlay` stay owned by useVisualizerState — this hook
 * only derives the per-overlay booleans and the toggle/dismiss behavior.
 */
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";
import type { VizInspectorTab } from "./components/VizInspector";
import type { OverlayId } from "./useVisualizerState";

interface UseVisualizerPanelsArgs {
  isPlaying: boolean;
  openOverlay: OverlayId;
  setOpenOverlay: Dispatch<SetStateAction<OverlayId>>;
}

export function useVisualizerPanels({
  isPlaying,
  openOverlay,
  setOpenOverlay,
}: UseVisualizerPanelsArgs) {
  // --- Stage chrome auto-hide ---
  // During playback the stage overlays (preset bar, latency card, style
  // picker, spectrum footer) fade out after a short idle so the visuals get
  // the full frame. Any pointer movement over the canvas reveals them again;
  // the pin button in the toolbar keeps them visible permanently.
  const [chromePinned, setChromePinned] = useState(false);
  const [chromeVisible, setChromeVisible] = useState(true);
  const chromeIdleTimer = useRef<number | undefined>(undefined);
  // --- Tabbed inspector drawer ---
  // Replaces the old always-on settings aside, AI prompt panel and the
  // bottom-bar mixer/EQ/remix stack: one docked drawer, one tab at a time.
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [inspectorTab, setInspectorTab] = useState<VizInspectorTab>("scene");
  // T-VIZ-18 — governor-driven quality: DPR ladder + postfx gate.
  const [postfxEnabled, setPostfxEnabled] = useState(true);

  // Stage-chrome auto-hide: arm the idle timer whenever playback state or
  // the pin changes; pointer movement over the canvas re-arms it via
  // revealStageChrome below.
  useEffect(() => {
    window.clearTimeout(chromeIdleTimer.current);
    if (!isPlaying || chromePinned) {
      setChromeVisible(true);
      return;
    }
    chromeIdleTimer.current = window.setTimeout(() => setChromeVisible(false), 2600);
    return () => window.clearTimeout(chromeIdleTimer.current);
  }, [isPlaying, chromePinned]);

  const revealStageChrome = useCallback(() => {
    setChromeVisible(true);
    window.clearTimeout(chromeIdleTimer.current);
    if (isPlaying && !chromePinned) {
      chromeIdleTimer.current = window.setTimeout(() => setChromeVisible(false), 2600);
    }
  }, [isPlaying, chromePinned]);

  // Plan 1.3 — one floating overlay at a time. The shortcuts popover, the
  // More-controls menu and the FX panel are mutually exclusive: opening one
  // closes the others, a scrim dims the canvas, and Esc dismisses. The 3D
  // preset column hides while an overlay is open (Visualizer.tsx render).
  const showShortcuts = openOverlay === "shortcuts";
  const showMoreMenu = openOverlay === "more";
  const toggleOverlay = useCallback(
    (id: "shortcuts" | "more" | "fx") => {
      setOpenOverlay((o) => (o === id ? null : id));
    },
    [setOpenOverlay],
  );

  // Plan 1.3 — click-away dismissal: tapping the scrim or anywhere outside an
  // open overlay closes it. Without this the more menu stays open and its
  // z-200 layer intercepts clicks on panel controls (the Playwright
  // interception failure). The menu container itself is excluded so clicking
  // a menu item doesn't immediately re-close the overlay.
  useEffect(() => {
    const onDocumentClick = (e: MouseEvent) => {
      if (openOverlay === null) return;
      const target = e.target as HTMLElement;
      // Clicking the scrim itself always dismisses.
      if (target.closest(".viz-overlay-scrim")) {
        setOpenOverlay(null);
        return;
      }
      // If we're inside any overlay container, leave it open.
      if (
        target.closest(".viz-more-menu") ||
        target.closest(".viz-shortcuts-menu") ||
        target.closest(".viz-fx-panel") ||
        target.closest("[data-viz-overlay-toggle]")
      ) {
        return;
      }
      setOpenOverlay(null);
    };
    document.addEventListener("mousedown", onDocumentClick);
    return () => document.removeEventListener("mousedown", onDocumentClick);
  }, [openOverlay, setOpenOverlay]);

  return {
    chromePinned,
    setChromePinned,
    chromeVisible,
    revealStageChrome,
    inspectorOpen,
    setInspectorOpen,
    inspectorTab,
    setInspectorTab,
    postfxEnabled,
    setPostfxEnabled,
    toggleOverlay,
    showShortcuts,
    showMoreMenu,
  };
}
