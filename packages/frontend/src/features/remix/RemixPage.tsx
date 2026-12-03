/**
 * RemixPage - standalone page for building mashups from stems of different songs.
 *
 * RemixPanel was previously only reachable from inside the Visualizer ("Stem
 * Mixer"), so it was effectively hidden from anyone who didn't already know to
 * look there. This page exposes it as a first-class destination so home-server
 * users can discover and use the mashup feature directly.
 *
 * The panel itself is unchanged; this page only adds a header, a back-to-library
 * breadcrumb, and a full-width layout.
 *
 * Track handoff: Media Library's LineagePanel and the Visualizer's Remix
 * Studio links both arrive here via `setPendingTrack` + `setPendingRemixOpen`
 * (utils/pendingTrack). The pending filename becomes the panel's
 * `currentTrack` so recipe reopens match their source track, and the
 * "Open in Visualizer" link carries the same track back for preview.
 */
import { RemixPanel } from "./RemixPanel";
import { ArrowLeft, Wand2 } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { clearPendingTrack, peekPendingTrack, setPendingTrack } from "../../utils/pendingTrack";

export function RemixPage() {
  const navigate = useNavigate();
  // The pending filename is the track the user was working on when they
  // followed a mashup link here. It lives in sessionStorage (no change
  // events), so read it into state on mount — dismissing below clears
  // both the state and the stored value.
  const [pendingTrack, setPendingTrackName] = useState<string | null>(null);
  useEffect(() => {
    setPendingTrackName(peekPendingTrack());
  }, []);

  const dismissPendingTrack = () => {
    clearPendingTrack();
    setPendingTrackName(null);
  };

  const openInVisualizer = () => {
    if (pendingTrack) setPendingTrack(pendingTrack);
    void navigate("/visualizer");
  };

  return (
    <div className="page">
      <div className="page-header">
        <Link to="/library" className="breadcrumb">
          <ArrowLeft size={16} />
          <span>Media Library</span>
        </Link>
        <div className="page-title">
          <Wand2 size={20} />
          <span>Remix / Mashup</span>
        </div>
        <p className="page-subtitle">
          Build a mashup from stems of different songs - drums from one track, vocals from another.
          Key shifts are explicit; detected keys are shown as unreliable advisories only.
        </p>
        {pendingTrack && (
          <div className="mt-2 flex items-center gap-3">
            <button
              type="button"
              onClick={openInVisualizer}
              className="text-xs text-violet-300/80 hover:text-violet-200 underline underline-offset-2"
              title={`Preview "${pendingTrack}" in the Visualizer`}
            >
              Open in Visualizer →
            </button>
            <button
              type="button"
              onClick={dismissPendingTrack}
              className="text-xs text-gray-400 hover:text-gray-200 underline underline-offset-2"
              title={`Dismiss pending track "${pendingTrack}"`}
            >
              Dismiss
            </button>
          </div>
        )}
      </div>
      <div className="page-body">
        {/* The panel defaults collapsed for the Visualizer's inspector
            stack; on this page it IS the content, so it gets its own
            collapse key and starts open. */}
        <RemixPanel currentTrack={pendingTrack} panelId="remix-page" defaultOpen />
      </div>
    </div>
  );
}
