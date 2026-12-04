/**
 * Call dock -- the compact view of the shared call line, shown in the app
 * shell while a call is ringing or connected and Nate is NOT on the Voice
 * Live page (T-VOICE-09). The session is owned by CallSessionProvider, so
 * the call keeps playing through his speakers while he works elsewhere in
 * the Studio; the dock is his always-visible proof the line is live, plus
 * the mute and hang-up controls, so he never has to navigate back just to
 * end a call.
 *
 * Placement: bottom-right, raised to bottom-16. The floor-level right
 * corner belongs to the DebugPanel floating button (bottom-4 right-4)
 * and the left edge is the Sidebar's full-height strip; both collisions
 * were found by the owner on live passes, not by guessing again.
 */

import { Link, useLocation } from "react-router-dom";
import { Mic, MicOff, Phone, PhoneOff } from "lucide-react";
import { useCallSession } from "./CallSessionContext";

export function CallDock() {
  const { pathname } = useLocation();
  const {
    reconnecting,
    muted,
    mayaSpeaking,
    timerLabel,
    isNate,
    connected,
    ringing,
    canAnswer,
    canEnd,
    statusText,
    answerCall,
    declineCall,
    endCall,
    toggleMute,
  } = useCallSession();

  if (pathname === "/voice-live") return null;
  if (!connected && !ringing) return null;

  return (
    <div className="fixed bottom-16 right-4 z-50 flex items-center gap-3 rounded-lg border border-border bg-background/95 px-3 py-2 shadow-lg backdrop-blur">
      <span className="flex items-center gap-2 text-sm text-foreground">
        <Phone size={15} className={connected ? "text-emerald-400" : "text-warning"} />
        <span>{mayaSpeaking && connected ? "Maya is speaking..." : statusText}</span>
        {timerLabel && <span className="text-xs text-muted tabular-nums">{timerLabel}</span>}
        {reconnecting && <span className="text-xs text-warning">Reconnecting</span>}
      </span>
      {canAnswer && (
        <>
          <button type="button" className="btn btn-primary btn-sm" onClick={answerCall}>
            Answer
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={declineCall}>
            <PhoneOff size={14} /> Decline
          </button>
        </>
      )}
      {connected && isNate && (
        <button
          type="button"
          className={`btn btn-sm ${muted ? "btn-primary" : "btn-ghost"}`}
          onClick={toggleMute}
          title={muted ? "Unmute your microphone" : "Mute your microphone"}
        >
          {muted ? <MicOff size={14} /> : <Mic size={14} />}
          {muted ? "Unmute" : "Mute"}
        </button>
      )}
      {canEnd && !canAnswer && (
        <button type="button" className="btn btn-danger btn-sm" onClick={endCall}>
          <PhoneOff size={14} /> {connected ? "End call" : "Cancel"}
        </button>
      )}
      <Link to="/voice-live" className="text-xs text-sky-300 hover:underline">
        Open
      </Link>
    </div>
  );
}
