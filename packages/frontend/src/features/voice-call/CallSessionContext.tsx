/**
 * Call session owner -- Maya <-> Nate through the Studio, on his rig,
 * tailnet-only. The session (WebSocket, mic capture, playback) lives here,
 * mounted once in the app shell, NOT inside the Voice Live page: a call used
 * to die whenever Nate navigated away from /voice-live because the page
 * unmounted the panel that owned the socket (T-VOICE-09). Refresh survived
 * only because the remount landed inside the backend's ~4 s disconnect
 * grace. Owning the session at shell level makes the line follow him
 * through the whole app; CallPanel is just the full-size view of this
 * state, and CallDock is the compact view shown on other pages.
 *
 * Flow: idle -> (either side places) ringing -> (callee answers) connected ->
 * (either ends, or callee declines) ended -> idle.
 *
 * Audio:
 *  - Maya's voice: she types a line, the backend speaks it through the
 *    selected TTS voice and streams PCM16 mono 24 kHz to Nate's speakers.
 *  - Nate's mic: PCM16 mono 16 kHz to the backend, faster-whisper STT, the
 *    transcript is delivered to Maya as text (existing STT wired; no new
 *    STT dependency).
 *
 * Maya's agent can also drive the line without a browser: POST
 * /api/voice/call/place|end|speak and GET /api/voice/call/transcripts.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  connectCallSession,
  floatToPcm16,
  getCallState,
  type CallSession,
  type CallSnapshot,
} from "../../services/api/voice_call";

const ROLE_STORAGE_KEY = "voice-call-role";
const RECONNECT_MS = 2000;
const RECONNECT_ERROR = "Call connection lost -- reconnecting...";

// Nate's mic is captured at 16 kHz (backend VAD/whisper expect that rate).
const MIC_SAMPLE_RATE = 16000;

export type CallRole = "maya" | "nate" | null;

function storedRole(): CallRole {
  try {
    const raw = window.localStorage.getItem(ROLE_STORAGE_KEY);
    if (raw === "maya" || raw === "nate") return raw;
  } catch {
    /* localStorage unavailable */
  }
  return null;
}

export interface CallSessionValue {
  role: CallRole;
  state: CallSnapshot;
  error: string | null;
  reconnecting: boolean;
  transcripts: string[];
  speakBusy: boolean;
  muted: boolean;
  nateSpeaking: boolean;
  mayaSpeaking: boolean;
  timerLabel: string | null;
  isMaya: boolean;
  isNate: boolean;
  connected: boolean;
  ringing: boolean;
  iAmCallee: boolean;
  iAmCaller: boolean;
  canPlace: boolean;
  canAnswer: boolean;
  canEnd: boolean;
  other: string;
  stateLabel: string;
  statusText: string;
  setRoleAndPersist: (next: CallRole) => void;
  placeCall: () => void;
  answerCall: () => void;
  declineCall: () => void;
  endCall: () => void;
  toggleMute: () => void;
  speak: (text: string, voice: string) => void;
}

const CallSessionContext = createContext<CallSessionValue | null>(null);

export function useCallSession(): CallSessionValue {
  const value = useContext(CallSessionContext);
  if (!value) throw new Error("useCallSession must be used inside CallSessionProvider");
  return value;
}

export function CallSessionProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<CallRole>(storedRole());
  const [state, setState] = useState<CallSnapshot>({
    state: "idle",
    caller: null,
    callee: null,
    version: 0,
    started_at: null,
    answered_at: null,
    ended_at: null,
  });
  const [error, setError] = useState<string | null>(null);
  const [reconnecting, setReconnecting] = useState(false);
  const [transcripts, setTranscripts] = useState<string[]>([]);
  const [speakBusy, setSpeakBusy] = useState(false);
  const [muted, setMuted] = useState(false);
  const [nateSpeaking, setNateSpeaking] = useState(false);
  const [mayaSpeaking, setMayaSpeaking] = useState(false);
  const [nowSec, setNowSec] = useState(() => Date.now() / 1000);

  const sessionRef = useRef<CallSession | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const micCtxRef = useRef<AudioContext | null>(null);
  const procRef = useRef<ScriptProcessorNode | null>(null);
  const playCtxRef = useRef<AudioContext | null>(null);
  const playNextRef = useRef(0);
  const playSourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());
  const speakCooldownRef = useRef<number | null>(null);
  const mayaSpeechTimerRef = useRef<number | null>(null);
  const mutedRef = useRef(false);
  mutedRef.current = muted;
  const wantSessionRef = useRef(false);
  const reconnectTimerRef = useRef<number | null>(null);
  const openSessionRef = useRef<(() => void) | null>(null);
  const ringCtxRef = useRef<AudioContext | null>(null);
  const ringGainRef = useRef<GainNode | null>(null);
  const ringTimerRef = useRef<number | null>(null);
  const baseTitleRef = useRef<string | null>(null);

  // Sync with the shared state on mount, then keep the WebSocket in sync.
  useEffect(() => {
    let cancelled = false;
    getCallState()
      .then((s) => {
        if (!cancelled) setState(s);
      })
      .catch(() => {
        /* initial fetch best-effort; WS state will correct it */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const clearPlayback = useCallback(() => {
    playNextRef.current = 0;
    for (const src of playSourcesRef.current) {
      try {
        src.stop();
      } catch {
        /* already stopped */
      }
    }
    playSourcesRef.current.clear();
  }, []);

  const ensurePlayCtx = useCallback((): AudioContext | null => {
    try {
      const ctx = playCtxRef.current ?? new AudioContext();
      playCtxRef.current = ctx;
      if (ctx.state === "suspended") void ctx.resume();
      return ctx;
    } catch {
      return null;
    }
  }, []);

  const teardownAudio = useCallback(() => {
    clearPlayback();
    const playCtx = playCtxRef.current;
    playCtxRef.current = null;
    if (playCtx) void playCtx.close().catch(() => undefined);
    playNextRef.current = 0;
    procRef.current?.disconnect();
    procRef.current = null;
    const micCtx = micCtxRef.current;
    micCtxRef.current = null;
    if (micCtx) void micCtx.close().catch(() => undefined);
    micStreamRef.current?.getTracks().forEach((t) => t.stop());
    micStreamRef.current = null;
  }, [clearPlayback]);

  // Nate's microphone: capture -> 16 kHz PCM16 -> backend STT.
  const startMic = useCallback(() => {
    if (procRef.current) return;
    void (async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        micStreamRef.current = stream;
        const ctx = new AudioContext({ sampleRate: MIC_SAMPLE_RATE });
        micCtxRef.current = ctx;
        const source = ctx.createMediaStreamSource(stream);
        const proc = ctx.createScriptProcessor(4096, 1, 1);
        procRef.current = proc;
        proc.onaudioprocess = (e) => {
          const session = sessionRef.current;
          if (!session) return;
          const input = e.inputBuffer.getChannelData(0);
          // Muted still sends silence so the backend VAD can endpoint any
          // utterance in progress instead of leaving it hanging.
          session.sendPcm(
            mutedRef.current ? new Int16Array(input.length).buffer : floatToPcm16(input),
          );
        };
        const mute = ctx.createGain();
        mute.gain.value = 0; // Nate hears Maya through the speakers, not his own mic back
        source.connect(proc);
        proc.connect(mute);
        mute.connect(ctx.destination);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Microphone access failed.");
      }
    })();
  }, []);

  const stopMic = useCallback(() => {
    teardownAudio();
  }, [teardownAudio]);

  // -- session lifecycle ---------------------------------------------------

  const openSession = useCallback(() => {
    if (sessionRef.current || !role) return;
    wantSessionRef.current = true;
    const session = connectCallSession({
      onEvent: (event) => {
        if (event.type === "state" && event.state) {
          const nextState = event.state;
          // Any state frame means the socket is live again.
          setReconnecting(false);
          setError((prev) => (prev === RECONNECT_ERROR ? null : prev));
          if (nextState !== "connected") setNateSpeaking(false);
          setState((prev) => ({
            ...prev,
            state: nextState,
            version: event.version ?? prev.version,
            caller: event.caller ?? null,
            callee: event.callee ?? null,
            started_at: event.started_at ?? null,
            answered_at: event.answered_at ?? null,
            ended_at: event.ended_at ?? null,
          }));
        } else if (event.type === "transcript") {
          const text = event.text;
          if (text) {
            setTranscripts((prev) => [...prev, text].slice(-50));
          }
        } else if (event.type === "speech") {
          setNateSpeaking(Boolean(event.speaking));
        } else if (event.type === "error") {
          const message = event.message;
          if (message) setError(message);
        }
      },
      onAudio: (samples, sampleRate) => {
        // Maya's voice -> Nate's speakers.
        setMayaSpeaking(true);
        if (mayaSpeechTimerRef.current !== null) {
          window.clearTimeout(mayaSpeechTimerRef.current);
        }
        mayaSpeechTimerRef.current = window.setTimeout(() => setMayaSpeaking(false), 400);
        const chan = new Float32Array(samples.length);
        chan.set(samples);
        const ctx = ensurePlayCtx();
        if (!ctx) return;
        const buf = ctx.createBuffer(1, chan.length, sampleRate);
        buf.copyToChannel(chan, 0);
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.connect(ctx.destination);
        const startAt = Math.max(ctx.currentTime + 0.05, playNextRef.current);
        src.start(startAt);
        playNextRef.current = startAt + buf.duration;
        playSourcesRef.current.add(src);
        src.onended = () => {
          playSourcesRef.current.delete(src);
        };
      },
      onClose: () => {
        sessionRef.current = null;
        // Deliberate closes (provider unmount, role change) set
        // wantSessionRef false first; only unexpected drops reconnect. The
        // backend's disconnect grace (~4 s) keeps the call alive across a
        // quick reconnect.
        if (!wantSessionRef.current) return;
        setReconnecting(true);
        setError(RECONNECT_ERROR);
        reconnectTimerRef.current = window.setTimeout(() => {
          reconnectTimerRef.current = null;
          openSessionRef.current?.();
        }, RECONNECT_MS);
      },
    });
    sessionRef.current = session;
    session.hello(role);
  }, [role, ensurePlayCtx]);

  openSessionRef.current = openSession;

  const closeSession = useCallback(() => {
    wantSessionRef.current = false;
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    sessionRef.current?.close();
    sessionRef.current = null;
    stopMic();
    if (speakCooldownRef.current !== null) {
      window.clearTimeout(speakCooldownRef.current);
      speakCooldownRef.current = null;
    }
    setSpeakBusy(false);
    setReconnecting(false);
    setNateSpeaking(false);
    setMayaSpeaking(false);
    setError(null);
  }, [stopMic]);

  // The provider mounts once with the app shell, so this effect now spans
  // the whole app session instead of one page visit.
  useEffect(() => {
    openSession();
    return () => closeSession();
  }, [openSession, closeSession]);

  useEffect(() => {
    if (!role || !sessionRef.current) return;
    sessionRef.current.hello(role);
  }, [role, sessionRef.current]);

  // Nate's mic only runs while connected; Maya never needs a mic.
  useEffect(() => {
    if (role === "nate" && state.state === "connected") {
      void startMic();
    } else if (role === "nate" && state.state !== "connected") {
      stopMic();
      setMuted(false);
    }
  }, [role, state.state, startMic, stopMic]);

  // -- call timer ----------------------------------------------------------

  useEffect(() => {
    if (state.state !== "connected" && state.state !== "ringing") return;
    const id = window.setInterval(() => setNowSec(Date.now() / 1000), 1000);
    return () => window.clearInterval(id);
  }, [state.state]);

  const timerBase =
    state.state === "connected"
      ? state.answered_at
      : state.state === "ringing"
        ? state.started_at
        : null;
  const elapsedSec = timerBase === null ? null : Math.max(0, Math.floor(nowSec - timerBase));
  const timerLabel =
    elapsedSec === null
      ? null
      : `${Math.floor(elapsedSec / 60)}:${String(elapsedSec % 60).padStart(2, "0")}`;

  // -- ring tone + title flash (Nate's side, incoming call) -----------------

  const stopRingTone = useCallback(() => {
    if (ringTimerRef.current !== null) {
      window.clearInterval(ringTimerRef.current);
      ringTimerRef.current = null;
    }
    const gain = ringGainRef.current;
    const ctx = ringCtxRef.current;
    if (gain && ctx) {
      try {
        gain.gain.setTargetAtTime(0, ctx.currentTime, 0.02);
      } catch {
        /* context closed */
      }
    }
  }, []);

  useEffect(() => {
    if (role !== "nate" || state.state !== "ringing") {
      stopRingTone();
      return;
    }
    try {
      const ctx = ringCtxRef.current ?? new AudioContext();
      ringCtxRef.current = ctx;
      void ctx.resume().catch(() => undefined);
      // A context created without a user gesture stays suspended; the ring
      // simply stays silent until the next click anywhere in the app.
      if (ctx.state === "suspended") return;
      if (!ringGainRef.current) {
        const gain = ctx.createGain();
        gain.gain.value = 0;
        gain.connect(ctx.destination);
        const mix = ctx.createGain();
        mix.gain.value = 0.5;
        for (const freq of [440, 480]) {
          const osc = ctx.createOscillator();
          osc.type = "sine";
          osc.frequency.value = freq;
          osc.connect(mix);
          osc.start();
        }
        mix.connect(gain);
        ringGainRef.current = gain;
      }
      let on = false;
      ringTimerRef.current = window.setInterval(() => {
        on = !on;
        const g = ringGainRef.current;
        const c = ringCtxRef.current;
        if (!g || !c) return;
        try {
          g.gain.setTargetAtTime(on ? 0.12 : 0, c.currentTime, 0.02);
        } catch {
          /* context closed */
        }
      }, 1000);
    } catch {
      /* audio unavailable -- the visual state still shows the incoming call */
    }
    return stopRingTone;
  }, [role, state.state, stopRingTone]);

  useEffect(() => {
    return () => {
      stopRingTone();
      const ctx = ringCtxRef.current;
      ringCtxRef.current = null;
      ringGainRef.current = null;
      if (ctx) void ctx.close().catch(() => undefined);
    };
  }, [stopRingTone]);

  useEffect(() => {
    const incoming = role === "nate" && state.state === "ringing";
    baseTitleRef.current ??= document.title;
    const base = baseTitleRef.current;
    document.title = incoming ? `(Incoming call) ${base}` : base;
    return () => {
      if (baseTitleRef.current !== null) document.title = baseTitleRef.current;
    };
  }, [role, state.state]);

  // -- actions -------------------------------------------------------------

  const setRoleAndPersist = useCallback((next: CallRole) => {
    setRole(next);
    try {
      if (next) window.localStorage.setItem(ROLE_STORAGE_KEY, next);
      else window.localStorage.removeItem(ROLE_STORAGE_KEY);
    } catch {
      /* localStorage unavailable */
    }
  }, []);

  const placeCall = useCallback(() => {
    setError(null);
    sessionRef.current?.place();
  }, []);

  const answerCall = useCallback(() => {
    setError(null);
    sessionRef.current?.answer();
  }, []);

  const declineCall = useCallback(() => {
    setError(null);
    sessionRef.current?.decline();
  }, []);

  const endCall = useCallback(() => {
    setError(null);
    sessionRef.current?.end();
  }, []);

  const toggleMute = useCallback(() => {
    setMuted((m) => !m);
  }, []);

  const speak = useCallback(
    (text: string, voice: string) => {
      const trimmed = text.trim();
      if (!trimmed || speakBusy) return;
      setSpeakBusy(true);
      setError(null);
      try {
        sessionRef.current?.speak(trimmed, voice);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Speak failed.");
      }
      // The backend streams TTS with no completion event, so concurrent
      // speaks would interleave PCM chunks into garbled audio. Hold for a
      // cooldown instead of the old AbortController, which could never abort.
      speakCooldownRef.current = window.setTimeout(() => setSpeakBusy(false), 2000);
    },
    [speakBusy],
  );

  // -- derived UI ----------------------------------------------------------

  const isMaya = role === "maya";
  const isNate = role === "nate";
  const connected = state.state === "connected";
  const ringing = state.state === "ringing";
  const iAmCallee = ringing && state.callee === role;
  const iAmCaller = ringing && state.caller === role;
  const canPlace = role !== null && state.state === "idle";
  const canAnswer = iAmCallee;
  const canEnd = connected || iAmCaller;
  const other = isMaya ? "Nate" : "Maya";

  const stateLabel = {
    idle: "Idle",
    ringing: iAmCaller ? "Calling..." : "Incoming call",
    connected: "Connected",
    ended: "Ended",
  }[state.state];

  const statusText = !role
    ? "Pick a side to join the line."
    : state.state === "idle"
      ? isMaya
        ? "Idle -- ready to call Nate's rig."
        : "Idle -- Nate's rig is on the line, waiting for a call."
      : state.state === "ringing"
        ? iAmCaller
          ? `Calling ${other}...`
          : `Incoming call from ${other}`
        : state.state === "connected"
          ? `On a call with ${other}`
          : "Call ended.";

  const value: CallSessionValue = {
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
    ringing,
    iAmCallee,
    iAmCaller,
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
  };

  return <CallSessionContext.Provider value={value}>{children}</CallSessionContext.Provider>;
}
