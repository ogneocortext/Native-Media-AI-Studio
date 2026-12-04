/**
 * Call panel -- the full-size view of the shared call line on the Voice
 * Live surface. The session itself (socket, mic, playback) is owned by
 * CallSessionProvider in the app shell (T-VOICE-09) so a call survives
 * in-app navigation; this component only renders that state and forwards
 * actions. CallDock shows the same state compactly on other pages.
 */

import { useState } from "react";
import { Mic, MicOff, Phone, PhoneOff, Send, AlertTriangle, Volume2 } from "lucide-react";
import { Card } from "../../components/common";
import { useCallSession } from "./CallSessionContext";

const DEFAULT_VOICE = "maya-blend65";

export function CallPanel({ voice }: { voice?: string }) {
  // Maya speaks with whatever voice is selected on the Voice Live page;
  // the hardcoded default only covers the moment before voices load.
  const trimmedVoice = voice?.trim() ?? "";
  const callVoice = trimmedVoice.length > 0 ? trimmedVoice : DEFAULT_VOICE;

  const {
    role,
    state,
    error,
    reconnecting,
    transcripts,
    speakBusy,
    muted,
    nateSpeaking,
    mayaSpeaking,
    timerLabel,
    isMaya,
    isNate,
    connected,
    canPlace,
    canAnswer,
    canEnd,
    other,
    stateLabel,
    statusText,
    setRoleAndPersist,
    placeCall,
    answerCall,
    declineCall,
    endCall,
    toggleMute,
    speak,
  } = useCallSession();

  const [speakText, setSpeakText] = useState("");

  const submitSpeak = () => {
    if (!speakText.trim() || speakBusy) return;
    speak(speakText, callVoice);
    setSpeakText("");
  };

  return (
    <Card className="p-4 space-y-3 border border-border/60">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Phone size={18} className="text-sky-300" />
          <span className="font-semibold text-foreground">Call</span>
        </div>
        <div className="flex items-center gap-2">
          {timerLabel && <span className="text-xs text-muted tabular-nums">{timerLabel}</span>}
          {reconnecting && (
            <span className="inline-flex items-center gap-1 rounded-full border border-warning px-2 py-0.5 text-xs text-warning">
              Reconnecting
            </span>
          )}
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs ${
              state.state === "idle"
                ? "border-border text-muted"
                : state.state === "ringing"
                  ? "border-warning text-warning"
                  : state.state === "connected"
                    ? "border-emerald-400 text-emerald-400"
                    : "border-border text-muted"
            }`}
          >
            {stateLabel}
          </span>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <span className="text-xs text-muted">You are:</span>
        <div className="inline-flex rounded-md border border-border overflow-hidden">
          {(["maya", "nate"] as const).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRoleAndPersist(role === r ? null : r)}
              className={`px-2.5 py-1 text-xs font-medium ${
                role === r ? "bg-sky-500/20 text-sky-300" : "text-muted hover:text-foreground"
              }`}
            >
              {r === "maya" ? "Maya" : "Nate"}
            </button>
          ))}
        </div>
      </div>

      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted">{statusText}</span>
        {error && (
          <span className="inline-flex items-center gap-1 text-xs text-error-text">
            <AlertTriangle size={12} /> {error}
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {canPlace && (
          <button type="button" className="btn btn-primary btn-sm" onClick={placeCall}>
            <Phone size={14} /> Call {other}
          </button>
        )}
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
        {canEnd && !canAnswer && (
          <button type="button" className="btn btn-danger btn-sm" onClick={endCall}>
            <PhoneOff size={14} /> {connected ? "End call" : "Cancel"}
          </button>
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
        {role !== null && !canPlace && !canAnswer && !canEnd && (
          <span className="text-xs text-muted">
            {reconnecting ? "Reconnecting..." : "Waiting..."}
          </span>
        )}
      </div>

      {connected && isMaya && (
        <div className="space-y-2 pt-2 border-t border-border/40">
          <label className="text-xs font-medium text-muted block">
            Say to {other} <span className="text-muted/70">({callVoice})</span>
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-sm"
              placeholder={`Type what ${other} should hear...`}
              value={speakText}
              onChange={(e) => setSpeakText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") submitSpeak();
              }}
              disabled={speakBusy}
              maxLength={400}
            />
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={submitSpeak}
              disabled={speakBusy || !speakText.trim()}
            >
              <Send size={14} /> Speak
            </button>
            {speakBusy && <span className="text-xs text-muted">speaking...</span>}
          </div>
        </div>
      )}

      {connected && isNate && (
        <div className="space-y-1 pt-2 border-t border-border/40">
          <span className="text-xs font-medium text-muted flex items-center gap-1">
            <Volume2 size={14} />
            {mayaSpeaking
              ? "Maya is speaking..."
              : muted
                ? "Microphone muted"
                : "Microphone open -- your voice is transcribed to Maya"}
          </span>
        </div>
      )}

      {transcripts.length > 0 && (
        <div className="space-y-1 pt-2 border-t border-border/40">
          <span className="text-xs font-medium text-muted flex items-center gap-2">
            {isMaya ? "Nate's replies" : "What Maya heard"}
            {isMaya && nateSpeaking && (
              <span className="text-sky-300 animate-pulse">Nate is speaking...</span>
            )}
          </span>
          <div className="max-h-48 overflow-y-auto rounded-md border border-border bg-background/50 p-2 space-y-1 text-sm">
            {transcripts.map((t, i) => (
              <div key={i} className="text-sky-300">
                {t}
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
