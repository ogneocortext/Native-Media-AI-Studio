/**
 * MusicPromptGenerator — generate music prompts for generation workflows.
 *
 * Purpose: help the user write prompts for music/audio generation (ACE Step,
 * Stable Audio, etc.). Takes a rough idea and expands it into a structured
 * prompt with style, mood, instrumentation, and section hints, then can send it
 * to a music-generation backend.
 *
 * Backend endpoint used: getApiBase + music-generation endpoints (services/api).
 * The request/response shape mirrors the backend models exactly, so a field
 * rename on either side shows up as a type error rather than undefined at
 * runtime.
 *
 * Ollama note: text drafting may route through the local Ollama stack
 * (gemma4/qwen3.5). The VRAM budget is 8 GB (GTX 1070 Ti, decision-log D7) —
 * only one model task at a time; do not assume a GPU model is resident.
 */
import { useEffect, useId, useState } from "react";
import { Loader2, Music4, Copy, Check, Sparkles } from "lucide-react";
import { Card } from "../../components/common";
import { getApiBase } from "../../services/api";
import { savePromptResult } from "./SavedPromptsPanel";
import {
  buildCraftRequest,
  CRAFT_FAMILIES,
  CRAFT_VOCALS,
  craftTempoHint,
  generateCraftPrompt,
  safetyFindings,
  type CraftFamily,
  type CraftSubstyle,
  type CraftVocal,
} from "./craftPrompt";

type PlatformId = "suno_v6" | "minimax_30" | "happyshrimp_20" | "lyria_35";

interface PlatformSpec {
  label: string;
  engine: string;
  formula?: string;
  rules?: string[];
}

interface LyricWarning {
  kind: string;
  line?: number;
  text: string;
  suggestion: string;
  message: string;
}

interface GenResult {
  title?: string;
  style?: string;
  prompt?: string;
  exclude?: string;
  lyrics?: string;
  settings?: Record<string, unknown>;
  notes?: string[];
  warnings?: (string | LyricWarning)[];
  platform?: string;
  model_used?: string;
  title_chars?: number;
  title_limit?: number | null;
  style_chars?: number;
  style_limit?: number | null;
  exclude_chars?: number;
  prompt_chars?: number;
  prompt_limit?: number | null;
  lyrics_chars?: number;
  lyrics_limit?: number | null;
}

interface PresetEntry {
  id: string;
  name: string;
  description: string;
  tags: string[];
  form_values: Record<string, string | boolean | number | undefined>;
}

interface PresetsResponse {
  presets: Record<string, PresetEntry[]>;
  meta: {
    count: number;
    platforms: string[];
  };
}

interface LyricTechniqueEntry {
  techniques?: string[];
  vocal_delivery?: string;
}

interface CreditNoteEntry {
  label?: string;
  balance_visible?: boolean;
  strategy: string;
  daily_credits?: number | null;
  rollover?: boolean;
}

interface TemplatesResponse {
  default_model?: string;
  platforms?: Record<string, PlatformSpec>;
  lyric_techniques?: Record<string, LyricTechniqueEntry>;
  credit_notes?: Record<string, CreditNoteEntry>;
}

const PLATFORM_FALLBACK: Record<PlatformId, string> = {
  suno_v6: "Tags: Genre+Era, Mood, 2-3 instruments, vocal, production. 5-8 descriptors.",
  minimax_30: "Labelled lines (Genre / Mood / Tempo / Key / Instruments / Vocals / Production) at full density, 1,750-2,000 chars.",
  happyshrimp_20: "Layered scene: subject + genre + mood + tempo/energy + instruments + vocal arc + structure.",
  lyria_35:
    "Lyria 3.5 (lyria-3.5): singer profile + duration + Lyrics: block. Clip=30s, full=~2-3min.",
};

const LABELS: Record<PlatformId, string> = {
  suno_v6: "Suno v6",
  minimax_30: "MiniMax 3.0",
  happyshrimp_20: "HappyShrimp 2.0",
  lyria_35: "Lyria 3.5 Pro",
};

function orFallback(value: string | undefined, fallback: string): string {
  return value !== undefined && value !== "" ? value : fallback;
}

function Count({ value, limit }: { value: number; limit?: number | null }) {
  if (!limit) return <span className="text-xs text-white/40">{value} chars</span>;
  const over = value > limit;
  return (
    <span className={`text-xs ${over ? "text-amber-300 font-semibold" : "text-white/40"}`}>
      {value}/{limit} chars{over ? " — over limit, trim before pasting" : ""}
    </span>
  );
}

interface MusicPromptGeneratorProps {
  initialTheme?: string;
  initialGenre?: string;
  initialMood?: string;
  initialTempo?: string;
  onClose?: () => void;
}

export function MusicPromptGenerator({
  initialTheme,
  initialGenre,
  initialMood,
  initialTempo,
  onClose,
}: MusicPromptGeneratorProps = {}) {
  const formId = useId();
  const themeId = `${formId}-theme`;
  const genreId = `${formId}-genre`;
  const moodId = `${formId}-mood`;
  const tempoId = `${formId}-tempo`;
  const keySigId = `${formId}-keySig`;
  const vocalId = `${formId}-vocal`;
  const instrumentsId = `${formId}-instruments`;
  const languageId = `${formId}-language`;
  const dialectId = `${formId}-dialect`;
  const lyricStyleId = `${formId}-lyricStyle`;
  const trickyWordsId = `${formId}-trickyWords`;
  const durationId = `${formId}-duration`;
  const excludeId = `${formId}-exclude`;
  const useCaseId = `${formId}-useCase`;
  const modelId = `${formId}-model`;
  const errorId = `${formId}-error`;
  const helperId = `${formId}-helper`;

  const [platform, setPlatform] = useState<PlatformId>("suno_v6");
  const [specs, setSpecs] = useState<Record<string, PlatformSpec> | null>(null);
  const [creditNotes, setCreditNotes] = useState<Record<string, CreditNoteEntry> | null>(null);
  const [lyricTechniques, setLyricTechniques] = useState<Record<string, LyricTechniqueEntry> | null>(null);
  const [presets, setPresets] = useState<PresetsResponse | null>(null);
  const [selectedPresetId, setSelectedPresetId] = useState<string>("");
  const [theme, setTheme] = useState(initialTheme ?? "");
  const [genre, setGenre] = useState(initialGenre ?? "");
  const [mood, setMood] = useState(initialMood ?? "");
  const [tempo, setTempo] = useState(initialTempo ?? "");
  const [vocal, setVocal] = useState("");
  const [instruments, setInstruments] = useState("");
  const [language, setLanguage] = useState("English");
  const [dialect, setDialect] = useState("General American");
  const [trickyWords, setTrickyWords] = useState("");
  const [duration, setDuration] = useState("");
  const [exclude, setExclude] = useState("");
  const [useCase, setUseCase] = useState("");
  const [keySig, setKeySig] = useState("");
  const [lyricStyle, setLyricStyle] = useState("");
  const [instrumental, setInstrumental] = useState(false);
  const [timeline, setTimeline] = useState(false);
  const [model, setModel] = useState("llama3.1:8b");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<GenResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [showTechniqueModal, setShowTechniqueModal] = useState(false);

  // Craft mode: deterministic assembly from house songwriting craft instead
  // of an LLM draft. Defaults land on the owner's current production family.
  const [mode, setMode] = useState<"llm" | "craft">("llm");
  const [craftFamily, setCraftFamily] = useState<CraftFamily>("synthwave");
  const [craftSubstyle, setCraftSubstyle] = useState<CraftSubstyle>("outrun");
  const [craftTempo, setCraftTempo] = useState("");
  const [craftVocal, setCraftVocal] = useState<CraftVocal>("female");
  const [craftTheme, setCraftTheme] = useState("");

  const reset = () => {
    setTheme("");
    setGenre("");
    setMood("");
    setTempo("");
    setVocal("");
    setInstruments("");
    setLanguage("English");
    setDialect("General American");
    setTrickyWords("");
    setDuration("");
    setExclude("");
    setUseCase("");
    setKeySig("");
    setLyricStyle("");
    setInstrumental(false);
    setTimeline(false);
    setResult(null);
    setError(null);
    setCopied(null);
    setShowTechniqueModal(false);
    setSelectedPresetId("");
  };

  const applyPreset = (preset: PresetEntry) => {
    const v = preset.form_values;
    if (v.theme !== undefined) setTheme(String(v.theme));
    if (v.genre !== undefined) setGenre(String(v.genre));
    if (v.mood !== undefined) setMood(String(v.mood));
    if (v.tempo !== undefined) setTempo(String(v.tempo));
    if (v.vocal !== undefined) setVocal(String(v.vocal));
    if (v.instruments !== undefined) setInstruments(String(v.instruments));
    if (v.language !== undefined) setLanguage(String(v.language));
    if (v.dialect !== undefined) setDialect(String(v.dialect));
    if (v.tricky_words !== undefined) setTrickyWords(String(v.tricky_words));
    if (v.duration !== undefined) setDuration(String(v.duration));
    if (v.exclude !== undefined) setExclude(String(v.exclude));
    if (v.use_case !== undefined) setUseCase(String(v.use_case));
    if (v.key !== undefined) setKeySig(String(v.key));
    if (v.lyric_style !== undefined) setLyricStyle(String(v.lyric_style));
    if (v.instrumental !== undefined) setInstrumental(Boolean(v.instrumental));
    if (v.timeline !== undefined) setTimeline(Boolean(v.timeline));
    setSelectedPresetId(preset.id);
    setResult(null);
    setError(null);
  };

  useEffect(() => {
    fetch(`${getApiBase()}/api/music-prompts/templates`)
      .then(async (r) => (r.ok ? ((await r.json()) as TemplatesResponse | null) : null))
      .then((d) => {
        if (d?.default_model) setModel(d.default_model);
        if (d?.platforms) setSpecs(d.platforms);
        if (d?.lyric_techniques) setLyricTechniques(d.lyric_techniques);
        if (d?.credit_notes) setCreditNotes(d.credit_notes);
      })
      .catch(() => {
        void 0;
      });
    fetch(`${getApiBase()}/api/music-prompts/presets`)
      .then(async (r) => (r.ok ? ((await r.json()) as PresetsResponse | null) : null))
      .then((d) => {
        if (d?.presets) setPresets(d);
      })
      .catch(() => {
        void 0;
      });
  }, []);

  const generate = async () => {
    if (!theme.trim() || loading) return;
    setLoading(true);
    setError(null);
    setResult(null);
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 120_000);
    try {
      const res = await fetch(`${getApiBase()}/api/music-prompts/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({
          platform,
          model,
          brief: {
            theme,
            genre,
            mood,
            tempo,
            key: keySig,
            vocal,
            instruments,
            language,
            dialect,
            tricky_words: trickyWords,
            duration,
            exclude,
            use_case: useCase,
            instrumental,
            timeline,
            lyric_style: lyricStyle,
          },
        }),
      });
      if (!res.ok) {
        const err = (await res
          .json()
          .catch(() => ({ detail: res.statusText }))) as { detail?: string };
        throw new Error(err.detail ?? "Generation failed");
      }
      const data = (await res.json()) as GenResult;
      setResult(data);
      void savePromptResult({
        platform,
        model,
        title: data.title ?? "",
        style: data.style ?? data.prompt ?? "",
        exclude: data.exclude ?? "",
        lyrics: data.lyrics ?? "",
        settings: data.settings ?? {},
      });
    } catch (e) {
      setError(
        e instanceof DOMException && e.name === "AbortError"
          ? "Timed out after 120s — is Ollama running?"
          : e instanceof Error
            ? e.message
            : "Generation failed",
      );
    } finally {
      clearTimeout(timer);
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void generate();
  };

  const switchMode = (next: "llm" | "craft") => {
    setMode(next);
    // A result belongs to the mode that produced it: its labels and model
    // line would misread under the other form, so switching starts clean.
    setResult(null);
    setError(null);
    setCopied(null);
  };

  const generateCraft = async () => {
    if (loading) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await generateCraftPrompt(
        buildCraftRequest({
          family: craftFamily,
          substyle: craftSubstyle,
          tempo: craftTempo,
          vocal: craftVocal,
          theme: craftTheme,
        }),
        { apiBase: getApiBase() },
      );
      // Craft output is always Suno v6; pinning the platform makes the
      // shared result cards label their paste targets correctly.
      setPlatform("suno_v6");
      setResult({
        title: data.title,
        style: data.style,
        exclude: data.exclude,
        lyrics: data.lyrics,
        platform: data.platform,
        model_used: "Craft translation (deterministic, no LLM)",
        warnings: safetyFindings(data.safety),
      });
      void savePromptResult({
        platform: "suno_v6",
        model: "craft",
        title: data.title,
        style: data.style,
        exclude: data.exclude,
        lyrics: data.lyrics,
        settings: {},
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Craft generation failed");
    } finally {
      setLoading(false);
    }
  };

  const handleCraftSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void generateCraft();
  };

  const resetCraft = () => {
    setCraftFamily("synthwave");
    setCraftSubstyle("outrun");
    setCraftTempo("");
    setCraftVocal("female");
    setCraftTheme("");
    setResult(null);
    setError(null);
    setCopied(null);
  };

  const copy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(key);
      setTimeout(() => setCopied(null), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };

  const spec = specs?.[platform];
  const hint = spec?.formula ?? PLATFORM_FALLBACK[platform];

  const inputCls =
    "w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm text-white placeholder:text-white/30 focus:outline-none focus:border-violet-500";

  return (
    <div className="p-4 sm:p-6 max-w-5xl mx-auto w-full min-w-0">
      {onClose && (
        <div className="flex justify-end mb-2">
          <button
            type="button"
            onClick={onClose}
            className="text-xs text-white/60 hover:text-white border border-white/10 rounded-lg px-3 py-1.5"
          >
            Close
          </button>
        </div>
      )}
      <div className="flex items-center gap-3 mb-1">
        <Music4 size={24} className="text-violet-400" />
        <h1 className="text-2xl font-bold">Music Prompt Generator</h1>
      </div>
      {mode === "llm" ? (
        <>
          <p className="text-sm text-muted mb-1">
            Local <span className="text-white/80">{model || "qwen3.5:4b"}</span> writes copy-paste
            prompts + lyrics tuned per engine. {hint}
          </p>
          {spec?.engine && <p className="text-xs text-white/40 mb-4">{spec.engine}</p>}
        </>
      ) : (
        <p className="text-sm text-muted mb-4">
          House songwriting craft, translated deterministically into a Suno v6 prompt — no LLM
          draft. Pick the family; the style string, exclude styles and section-tagged lyrics
          scaffold come from the genre craft library and pass the lyric-safety preflight.
        </p>
      )}
      <div className="flex gap-2 mb-4" role="group" aria-label="Prompt mode">
        {(
          [
            { id: "llm", label: "LLM draft" },
            { id: "craft", label: "Craft" },
          ] as const
        ).map((m) => (
          <button
            key={m.id}
            type="button"
            onClick={() => switchMode(m.id)}
            aria-pressed={mode === m.id}
            className={`px-3 py-2 rounded-lg text-sm font-medium border transition ${
              mode === m.id
                ? "bg-violet-600 border-violet-500 text-white ring-2 ring-violet-400"
                : "bg-white/5 border-white/10 text-white/70 hover:border-white/25"
            }`}
          >
            {m.label}
          </button>
        ))}
      </div>

      {mode === "llm" && (
      <form id={formId} onSubmit={handleSubmit} noValidate className="contents">
        <Card className="p-4 mb-4">
          <fieldset className="border-0 p-0 m-0">
            <legend className="text-sm font-medium text-white/70 mb-3">Engine</legend>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mb-4">
              {(Object.keys(LABELS) as PlatformId[]).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPlatform(p)}
                  className={`px-3 py-2 rounded-lg text-sm font-medium border transition ${
                    platform === p
                      ? "bg-violet-600 border-violet-500 text-white ring-2 ring-violet-400"
                      : "bg-white/5 border-white/10 text-white/70 hover:border-white/25"
                  }`}
                  aria-pressed={platform === p}
                >
                  {LABELS[p]}
                </button>
              ))}
            </div>
          </fieldset>
          {creditNotes?.[platform] && (
            <div className="mb-4 rounded-lg border border-violet-500/30 bg-violet-500/5 p-3">
              <div className="flex items-start gap-2 mb-1">
                <span className="text-xs font-bold text-violet-400">
                  Credit notes — {creditNotes[platform].label ?? platform}
                </span>
                {creditNotes[platform].balance_visible !== undefined && (
                  <span
                    className={`ml-auto text-[10px] ${creditNotes[platform].balance_visible ? "text-emerald-400" : "text-gray-500"}`}
                  >
                    {creditNotes[platform].balance_visible
                      ? "Balance visible"
                      : "No balance display"}
                  </span>
                )}
              </div>
              <p className="text-xs text-white/80 leading-relaxed">
                {creditNotes[platform].strategy}
              </p>
              {creditNotes[platform].daily_credits !== null &&
                creditNotes[platform].daily_credits !== undefined && (
                  <p className="text-[10px] text-white/50 mt-1">
                    Daily credits: {creditNotes[platform].daily_credits}{" "}
                    {creditNotes[platform].rollover ? "• Rollover" : "• No rollover"}
                  </p>
                )}
            </div>
          )}
          {presets && (
            <div className="mb-4">
              <label htmlFor={`${formId}-preset`} className="block text-xs text-white/50 mb-1">
                Preset formula — pre-fills the form below
              </label>
              <select
                id={`${formId}-preset`}
                value={selectedPresetId}
                onChange={(e) => {
                  const pid = e.target.value;
                  if (!pid) return;
                  const all = Object.values(presets.presets).flat();
                  const found = all.find((pr) => pr.id === pid);
                  if (found) applyPreset(found);
                }}
                className={`${inputCls} max-w-full`}
              >
                <option value="">— select a preset —</option>
                {Object.entries(presets.presets).map(([plat, list]) => (
                  <optgroup key={plat} label={(LABELS as Record<string, string>)[plat] ?? plat}>
                    {list.map((pr) => (
                      <option key={pr.id} value={pr.id}>
                        {pr.name} — {pr.description}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
              <p className="text-[11px] text-white/35 mt-1">
                Compiled from community formulas + official docs (Suno v6, MiniMax 3.0, HappyShrimp
                1.1, Lyria 3.5).
              </p>
            </div>
          )}
          {spec?.rules && (
            <ul className="mb-4 space-y-1">
              {spec.rules.slice(0, 3).map((r, i) => (
                <li key={i} className="text-xs text-white/50">
                  • {r}
                </li>
              ))}
            </ul>
          )}
          <div className="grid md:grid-cols-2 gap-3">
            <div className="md:col-span-2">
              <label htmlFor={themeId} className="sr-only">
                Theme / story / scene
              </label>
              <textarea
                id={themeId}
                className={`${inputCls} min-h-20`}
                placeholder="Theme / story / scene *"
                value={theme}
                onChange={(e) => setTheme(e.target.value)}
                aria-required="true"
                aria-invalid={error ? true : undefined}
                aria-describedby={
                  [helperId, error ? errorId : undefined].filter(Boolean).join(" ") || undefined
                }
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={genreId} className="sr-only">
                Genre
              </label>
              <input
                id={genreId}
                className={inputCls}
                placeholder="Genre (e.g. melodic techno, alt R&B)"
                value={genre}
                onChange={(e) => setGenre(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={moodId} className="sr-only">
                Mood
              </label>
              <input
                id={moodId}
                className={inputCls}
                placeholder="Mood (e.g. melancholic yet defiant)"
                value={mood}
                onChange={(e) => setMood(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={tempoId} className="sr-only">
                Tempo
              </label>
              <input
                id={tempoId}
                className={inputCls}
                placeholder="Tempo (e.g. 124 BPM, driving)"
                value={tempo}
                onChange={(e) => setTempo(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={keySigId} className="sr-only">
                Key
              </label>
              <input
                id={keySigId}
                className={inputCls}
                placeholder="Key (e.g. G major, D minor)"
                value={keySig}
                onChange={(e) => setKeySig(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div className="md:col-span-2">
              <label htmlFor={vocalId} className="sr-only">
                Vocal
              </label>
              <input
                id={vocalId}
                className={inputCls}
                placeholder="Vocal (e.g. breathy female soprano)"
                value={vocal}
                onChange={(e) => setVocal(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div className="md:col-span-2">
              <label htmlFor={instrumentsId} className="sr-only">
                Instruments
              </label>
              <input
                id={instrumentsId}
                className={inputCls}
                placeholder="Instruments (e.g. analog bass, brushed drums)"
                value={instruments}
                onChange={(e) => setInstruments(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={languageId} className="sr-only">
                Language
              </label>
              <input
                id={languageId}
                className={inputCls}
                placeholder="Language"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={dialectId} className="sr-only">
                Sung dialect
              </label>
              <input
                id={dialectId}
                className={inputCls}
                placeholder="Sung dialect"
                value={dialect}
                onChange={(e) => setDialect(e.target.value)}
                list="music-prompt-dialects"
                autoComplete="off"
              />
              <datalist id="music-prompt-dialects">
                <option value="General American" />
                <option value="Southern American" />
                <option value="AAVE" />
                <option value="Midwestern American" />
                <option value="New York American" />
              </datalist>
            </div>
            <div className="md:col-span-2">
              <label htmlFor={lyricStyleId} className="sr-only">
                Lyric style / technique
              </label>
              <div className="flex items-center gap-2">
                <input
                  id={lyricStyleId}
                  className={inputCls}
                  placeholder="Lyric style (e.g. melodic dubstep, electro-pop, indie electronic, uk grime, future bass, deep dubstep)"
                  value={lyricStyle}
                  onChange={(e) => setLyricStyle(e.target.value)}
                  list="music-prompt-lyric-styles"
                  autoComplete="off"
                />
                <button
                  type="button"
                  onClick={() => setShowTechniqueModal(true)}
                  className="text-xs text-violet-300 hover:text-violet-200 border border-violet-500/30 rounded-lg px-2 py-1.5 shrink-0"
                >
                  Techniques
                </button>
              </div>
              <datalist id="music-prompt-lyric-styles">
                <option value="melodic dubstep" />
                <option value="psychedelic bass" />
                <option value="electro-pop" />
                <option value="cinematic bass" />
                <option value="indie electronic" />
                <option value="future bass" />
                <option value="deep dubstep" />
                <option value="noir trip-hop" />
                <option value="uk grime" />
                <option value="future garage" />
                <option value="melodic rap" />
                <option value="alt R&B" />
                <option value="phonk" />
                <option value="pop" />
                <option value="drill" />
                <option value="afrobeat" />
                <option value="country" />
                <option value="latin" />
                <option value="indie folk" />
                <option value="edm" />
                <option value="poetic" />
                <option value="conversational" />
                <option value="storytelling" />
                <option value="minimal" />
                <option value="fragmented" />
                <option value="narrative" />
              </datalist>
            </div>
            <div className="md:col-span-2">
              <label htmlFor={trickyWordsId} className="sr-only">
                Words that stumbled before
              </label>
              <textarea
                id={trickyWordsId}
                className={`${inputCls} min-h-[4rem]`}
                placeholder="Words that stumbled before (comma-separated — model respells or replaces them)"
                value={trickyWords}
                onChange={(e) => setTrickyWords(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={durationId} className="sr-only">
                Duration
              </label>
              <input
                id={durationId}
                className={inputCls}
                placeholder="Duration (e.g. 2-minute song)"
                value={duration}
                onChange={(e) => setDuration(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor={excludeId} className="sr-only">
                Exclude
              </label>
              <textarea
                id={excludeId}
                className={`${inputCls} min-h-[4rem]`}
                placeholder="Exclude (Suno: no autotune, no EDM drop)"
                value={exclude}
                onChange={(e) => setExclude(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div className="md:col-span-2">
              <label htmlFor={useCaseId} className="sr-only">
                Use case
              </label>
              <textarea
                id={useCaseId}
                className={`${inputCls} min-h-[4rem]`}
                placeholder="Use case (e.g. steady loop for study video, no big drops)"
                value={useCase}
                onChange={(e) => setUseCase(e.target.value)}
                autoComplete="off"
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-4 mt-3">
            <label className="flex items-center gap-2 text-sm text-white/70 cursor-pointer">
              <input
                type="checkbox"
                checked={instrumental}
                onChange={(e) => setInstrumental(e.target.checked)}
                className="accent-violet-500"
              />
              Instrumental (no vocals)
            </label>
            {platform === "lyria_35" && (
              <label className="flex items-center gap-2 text-sm text-white/70 cursor-pointer">
                <input
                  type="checkbox"
                  checked={timeline}
                  onChange={(e) => setTimeline(e.target.checked)}
                  className="accent-violet-500"
                />
                Timestamp timeline (for video scoring)
              </label>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3 mt-4">
            <div className="flex items-center gap-2">
              <label htmlFor={modelId} className="sr-only">
                Ollama model
              </label>
              <input
                id={modelId}
                className={`${inputCls} max-w-48`}
                placeholder="Ollama model"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                list="music-prompt-models"
                autoComplete="off"
              />
              <datalist id="music-prompt-models">
                <option value="llama3.1:8b" />
                <option value="qwen3.5:4b" />
                <option value="llama3.2:3b" />
              </datalist>
            </div>
            <button
              type="submit"
              disabled={!theme.trim() || loading}
              className="flex items-center gap-2 px-5 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-sm font-medium"
            >
              {loading ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
              {loading ? "Generating…" : "Generate"}
            </button>
            {!theme.trim() && !loading && (
              <span id={helperId} className="text-xs text-white/40">
                Enter a theme to enable generation
              </span>
            )}
            <div className="flex-1" />
            <button
              type="button"
              onClick={reset}
              className="text-xs text-white/50 hover:text-white border border-white/10 rounded-lg px-3 py-2"
            >
              Reset
            </button>
          </div>
          {error && (
            <div id={errorId} role="alert" className="mt-3 flex items-center gap-3">
              <p className="text-sm text-red-400">{error}</p>
              <button
                type="button"
                onClick={() => {
                  void generate();
                }}
                className="text-xs text-violet-300 hover:text-violet-200 border border-violet-500/30 rounded-lg px-3 py-1.5"
              >
                Retry
              </button>
            </div>
          )}
        </Card>
      </form>
      )}

      {mode === "craft" && (
        <form onSubmit={handleCraftSubmit} noValidate className="contents">
          <Card className="p-4 mb-4">
            <div className="grid md:grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor={`${formId}-craftFamily`}
                  className="block text-xs text-white/50 mb-1"
                >
                  Family
                </label>
                <select
                  id={`${formId}-craftFamily`}
                  className={inputCls}
                  value={craftFamily}
                  onChange={(e) => setCraftFamily(e.target.value as CraftFamily)}
                >
                  {CRAFT_FAMILIES.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.label}
                    </option>
                  ))}
                </select>
              </div>
              {craftFamily === "synthwave" && (
                <div>
                  <label
                    htmlFor={`${formId}-craftSubstyle`}
                    className="block text-xs text-white/50 mb-1"
                  >
                    Substyle
                  </label>
                  <select
                    id={`${formId}-craftSubstyle`}
                    className={inputCls}
                    value={craftSubstyle}
                    onChange={(e) => setCraftSubstyle(e.target.value as CraftSubstyle)}
                  >
                    {(CRAFT_FAMILIES.find((f) => f.id === "synthwave")?.substyles ?? []).map(
                      (s) => (
                        <option key={s.id} value={s.id}>
                          {s.label}
                        </option>
                      ),
                    )}
                  </select>
                </div>
              )}
              <div>
                <label
                  htmlFor={`${formId}-craftTempo`}
                  className="block text-xs text-white/50 mb-1"
                >
                  Tempo
                </label>
                <input
                  id={`${formId}-craftTempo`}
                  type="number"
                  min={20}
                  max={300}
                  className={inputCls}
                  placeholder={`BPM (optional — family band ${craftTempoHint({ family: craftFamily, substyle: craftSubstyle })} applies)`}
                  value={craftTempo}
                  onChange={(e) => setCraftTempo(e.target.value)}
                  autoComplete="off"
                />
              </div>
              <div>
                <label
                  htmlFor={`${formId}-craftVocal`}
                  className="block text-xs text-white/50 mb-1"
                >
                  Vocal
                </label>
                <select
                  id={`${formId}-craftVocal`}
                  className={inputCls}
                  value={craftVocal}
                  onChange={(e) => setCraftVocal(e.target.value as CraftVocal)}
                >
                  {CRAFT_VOCALS.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="md:col-span-2">
                <label
                  htmlFor={`${formId}-craftTheme`}
                  className="block text-xs text-white/50 mb-1"
                >
                  Theme
                </label>
                <input
                  id={`${formId}-craftTheme`}
                  className={inputCls}
                  placeholder="Theme (optional — e.g. driving home at dawn)"
                  value={craftTheme}
                  onChange={(e) => setCraftTheme(e.target.value)}
                  autoComplete="off"
                />
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3 mt-4">
              <button
                type="submit"
                disabled={loading}
                className="flex items-center gap-2 px-5 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-sm font-medium"
              >
                {loading ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
                {loading ? "Assembling…" : "Generate"}
              </button>
              <div className="flex-1" />
              <button
                type="button"
                onClick={resetCraft}
                className="text-xs text-white/50 hover:text-white border border-white/10 rounded-lg px-3 py-2"
              >
                Reset
              </button>
            </div>
            {error && (
              <div role="alert" className="mt-3 flex items-center gap-3">
                <p className="text-sm text-red-400">{error}</p>
                <button
                  type="button"
                  onClick={() => {
                    void generateCraft();
                  }}
                  className="text-xs text-violet-300 hover:text-violet-200 border border-violet-500/30 rounded-lg px-3 py-1.5"
                >
                  Retry
                </button>
              </div>
            )}
          </Card>
        </form>
      )}

      {result && (
        <div className="grid md:grid-cols-2 gap-4">
          <Card className="p-4 md:col-span-2">
            <div className="flex items-center justify-between mb-2">
              <h2 className="font-semibold text-sm">Title</h2>
              <button
                type="button"
                onClick={() => {
                  void copy("title", result.title ?? "");
                }}
                className="text-white/60 hover:text-white"
                aria-label="Copy title"
              >
                {copied === "title" ? <Check size={16} /> : <Copy size={16} />}
              </button>
            </div>
            <p className="text-sm text-white/85">{orFallback(result.title, "(empty)")}</p>
            <div className="mt-2">
              <Count
                value={result.title_chars ?? (result.title ?? "").length}
                limit={result.title_limit}
              />
            </div>
          </Card>
          <Card className="p-4">
            <div className="flex items-center justify-between mb-2">
              <h2 className="font-semibold text-sm">Style — paste into {LABELS[platform]}</h2>
              <button
                type="button"
                onClick={() => {
                  void copy("style", result.style ?? result.prompt ?? "");
                }}
                className="text-white/60 hover:text-white"
                aria-label="Copy style"
              >
                {copied === "style" ? <Check size={16} /> : <Copy size={16} />}
              </button>
            </div>
            <pre className="whitespace-pre-wrap text-sm text-white/85 max-h-96 overflow-auto">
              {orFallback(result.style ?? result.prompt, "(empty)")}
            </pre>
            <div className="mt-2">
              <Count
                value={
                  result.style_chars ??
                  result.prompt_chars ??
                  (result.style ?? result.prompt ?? "").length
                }
                limit={result.style_limit ?? result.prompt_limit}
              />
            </div>
          </Card>
          {platform !== "lyria_35" && platform !== "happyshrimp_20" && (
            <Card className="p-4">
              <div className="flex items-center justify-between mb-2">
                <h2 className="font-semibold text-sm">
                  Exclude — {platform === "suno_v6" ? "Suno Exclude Styles" : "things to avoid"}
                </h2>
                <button
                  type="button"
                  onClick={() => {
                  void copy("exclude", result.exclude ?? "");
                }}
                  className="text-white/60 hover:text-white"
                  aria-label="Copy exclude"
                >
                  {copied === "exclude" ? <Check size={16} /> : <Copy size={16} />}
                </button>
              </div>
              <pre className="whitespace-pre-wrap text-sm text-white/85 max-h-96 overflow-auto">
                {orFallback(result.exclude, "(empty — nothing to avoid)")}
              </pre>
            </Card>
          )}
          <Card className="p-4 md:col-span-2">
            <div className="flex items-center justify-between mb-2">
              <h2 className="font-semibold text-sm">Lyrics — with section tags</h2>
              <button
                type="button"
                onClick={() => {
                  void copy("lyrics", result.lyrics ?? "");
                }}
                className="text-white/60 hover:text-white"
                aria-label="Copy lyrics"
              >
                {copied === "lyrics" ? <Check size={16} /> : <Copy size={16} />}
              </button>
            </div>
            <pre className="whitespace-pre-wrap text-sm text-white/85 max-h-96 overflow-auto">
              {orFallback(result.lyrics, "(empty)")}
            </pre>
            <div className="mt-2">
              <Count
                value={result.lyrics_chars ?? (result.lyrics ?? "").length}
                limit={result.lyrics_limit}
              />
            </div>
          </Card>
          <Card className="p-4 md:col-span-2">
            <div className="flex items-center justify-between mb-2">
              <h2 className="font-semibold text-sm">
                Settings —{" "}
                {platform === "suno_v6"
                  ? "sliders + model pick (set in Suno Advanced Options)"
                  : platform === "minimax_30"
                    ? "API flags (lyrics_optimizer, is_instrumental, audio_setting)"
                    : platform === "lyria_35"
                      ? "model + format"
                      : "mode"}
              </h2>
              <button
                type="button"
                onClick={() => {
                  void copy("settings", JSON.stringify(result.settings ?? {}, null, 2));
                }}
                className="text-white/60 hover:text-white"
                aria-label="Copy settings"
              >
                {copied === "settings" ? <Check size={16} /> : <Copy size={16} />}
              </button>
            </div>
            {result.settings && Object.keys(result.settings).length > 0 ? (
              <dl className="grid md:grid-cols-2 gap-x-6 gap-y-1">
                {Object.entries(result.settings).map(([k, v]) => (
                  <div key={k} className="flex gap-2 text-sm">
                    <dt className="text-white/40 shrink-0">{k}:</dt>
                    <dd className="text-white/85">
                      {typeof v === "object" ? JSON.stringify(v) : String(v as string | number | boolean)}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="text-sm text-white/40">(no settings returned)</p>
            )}
          </Card>
          <Card className="p-4 md:col-span-2">
            <button
              type="button"
              onClick={() => {
                void copy(
                  "all",
                  [result.title, result.style ?? result.prompt, result.exclude, result.lyrics]
                    .filter(Boolean)
                    .join("\n\n"),
                );
              }}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 hover:border-white/25 text-xs mb-2"
            >
              {copied === "all" ? <Check size={14} /> : <Copy size={14} />} Copy all sections
            </button>
            {(result.warnings ?? []).map((w, i) => {
              const isObj = typeof w === "object";
              const kind = isObj ? w.kind : "generic";
              const kindColor: Record<string, string> = {
                instruction_text: "bg-red-500/20 text-red-400 border-red-500/40",
                production_direction: "bg-amber-500/20 text-amber-400 border-amber-500/40",
                caps_chant: "bg-orange-500/20 text-orange-400 border-orange-500/40",
                abbreviation_periods: "bg-yellow-500/20 text-yellow-400 border-yellow-500/40",
                dense_vocals: "bg-pink-500/20 text-pink-400 border-pink-500/40",
                generic: "bg-amber-500/20 text-amber-400 border-amber-500/40",
              };
              const kindLabel: Record<string, string> = {
                instruction_text: "Instruction text",
                production_direction: "Production note",
                caps_chant: "ALL-CAPS line",
                abbreviation_periods: "Abbreviation with periods",
                dense_vocals: "Dense vocals",
                generic: "Warning",
              };
              return (
                <div
                  key={`w${i}`}
                  className={`mt-2 rounded-lg border p-2 ${
                    kindColor[kind] ?? "bg-amber-500/20 text-amber-400 border-amber-500/40"
                  }`}
                >
                  <div className="flex items-start gap-1.5 mb-1">
                    <span className={`text-xs font-bold ${kindColor[kind] ?? "text-amber-400"}`}>
                      {kindLabel[kind] ?? "Warning"}
                    </span>
                    {isObj && w.line && (
                      <span className="ml-auto text-[10px] text-white/40">Line {w.line}</span>
                    )}
                  </div>
                  <p className="text-xs text-white/85 mb-1">
                    {isObj && w.text ? (
                      <>
                        <span className="font-bold">{`{`}</span>
                        {w.text}
                        <span className="font-bold">{`}`}</span>
                        <br />
                      </>
                    ) : (
                      <>
                        {w}
                        <br />
                      </>
                    )}
                    {isObj && w.suggestion ? (
                      <span className="text-sm text-white/60">{w.suggestion}</span>
                    ) : null}
                  </p>
                </div>
              );
            })}
            {(result.notes ?? []).map((n, i) => (
              <p key={`n${i}`} className="text-xs text-white/60">
                • {n}
              </p>
            ))}
            <p className="text-xs text-white/40 mt-2">Model: {result.model_used}</p>
          </Card>
        </div>
      )}
      {showTechniqueModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
          onClick={() => setShowTechniqueModal(false)}
        >
          <div
            className="bg-neutral-900 border border-white/10 rounded-xl max-w-2xl w-full max-h-[80vh] overflow-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between p-4 border-b border-white/10">
              <h3 className="text-sm font-semibold">2026 Lyric Writing Techniques</h3>
              <button
                type="button"
                onClick={() => setShowTechniqueModal(false)}
                className="text-white/60 hover:text-white text-xs"
              >
                Close
              </button>
            </div>
            <div className="p-4 space-y-4">
              {lyricTechniques ? (
                Object.entries(lyricTechniques).map(([key, entry]) => (
                  <div key={key} className="text-sm">
                    <h4 className="font-medium text-white/90 mb-1">{key}</h4>
                    <ul className="space-y-1 text-white/70 mb-1">
                      {(entry.techniques ?? []).map((t, i) => (
                        <li key={i} className="list-disc ml-4">
                          • {t}
                        </li>
                      ))}
                    </ul>
                    {entry.vocal_delivery && (
                      <p className="text-white/50 italic">Vocal delivery: {entry.vocal_delivery}</p>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-sm text-white/50">
                  Technique reference not loaded. Check backend connectivity.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
