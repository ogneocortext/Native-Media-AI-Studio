/**
 * StoryboardPage — storyboard creation from audio sections.
 *
 * Purpose: build a storyboard for a music video. Picks a track from the shared
 * media library, loads its analysis (sections, beats, energy curve), and lays
 * out section cards the user can edit, reorder, and export as a storyboard JSON
 * consumed by the Unity/Blender render steps.
 *
 * Audio-library rule (AGENTS.md D16): this page reads the track list from
 * useAudioLibrary() only. Do NOT call listAudioFiles() from this component —
 * that function has exactly one caller (the store). Six pages used to each call
 * listAudioFiles() with their own hash-stripping regex; two regexes leaked a
 * raw sha256[:8] prefix into 12 of 58 rows, so names rendered with a visible
 * hash. Render optionLabel and never re-derive a track name with a local regex.
 *
 * Backend endpoints used (see services/api): audio file listing, analysis
 * lookup (GET /api/audio/analysis/by-filename and the summary endpoint), and
 * the video/estimate-cost endpoint for render cost preview.
 */
import type React from "react";
import { useState, useEffect, useCallback } from "react";
import {
  BookOpen,
  FileText,
  Search,
  Box,
  Sparkles,
  Music,
  Clock,
  Zap,
  Layers,
  Quote,
  Palette,
  Crown,
  Film,
  Clapperboard,
  Drum,
  Video,
  Headphones,
  Eye,
  BarChart3,
  FileMusic,
  Upload,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { fetchUniqueTracksFromAPI, type TrackLyricsData } from "../../services/trackLyrics";
import {
  getAnalysis,
  compileStoryboard,
  getHyperFramesAudioPayload,
  type CompileStoryboardResponse,
} from "../../services/api";
import {
  buildBoardCompilePayload,
  formatBoardDuration,
  formatBoardTimecode,
  type BoardCharacter,
  type BoardLocks,
  type BoardProduction,
  type BoardScene,
  type StoryboardBoard,
} from "./boardTypes";
import { SceneEditor } from "./SceneEditor";
import { BoardLocksEditor } from "./BoardLocksEditor";
import { BoardCharactersEditor } from "./BoardCharactersEditor";
import { BoardTimelineStrip } from "./BoardTimelineStrip";
import { ProductionPanel } from "./ProductionPanel";
import { FilmingRoom } from "./FilmingRoom";
import { FrameStripPanel } from "./FrameStripPanel";
import { useStoryboardBoard } from "./useStoryboardBoard";
import { getStoryboardBoard } from "../../services/api/storyboards";
import {
  boardProductionSummary,
  type BoardProductionSummary,
  type SectionKind,
} from "./productionLogic";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import { EmptySection } from "../../components/common";

interface StoryboardFile {
  name: string;
  path: string;
  title: string;
  trackName: string; // used to match against media library filenames
}

interface AudioAnalysisResponse {
  tempo_bpm?: number;
  duration_seconds?: number;
}

const STORYBOARDS: StoryboardFile[] = [
  {
    name: "take-the-crown",
    path: "/docs/STORYBOARD_TakeTheCrown.md",
    title: "Take the Crown",
    trackName: "Take the Crown",
  },
  {
    name: "still-i-rise",
    path: "/docs/STORYBOARD_StillIRise.md",
    title: "Still I Rise",
    trackName: "Still I Rise",
  },
];

interface TrackMetadata {
  filename: string;
  bpm?: number;
  duration?: number;
}

interface SceneData {
  seq: string;
  section: string;
  timecode: string;
  duration: string;
  lyric: string;
  visual: string;
  technique: string;
}

export function StoryboardPage() {
  const navigate = useNavigate();
  const [selected, setSelected] = useState<StoryboardFile | null>(null);
  const [content, setContent] = useState<string>("");
  const [query, setQuery] = useState("");
  const [scenes, setScenes] = useState<SceneData[]>([]);
  const [activeScene, setActiveScene] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<"storyboards" | "tracks">("storyboards");
  const [selectedTrack, setSelectedTrack] = useState<TrackLyricsData | null>(null);
  const [trackLyricsData, setTrackLyricsData] = useState<TrackLyricsData[]>([]);
  const [tracksLoading, setTracksLoading] = useState(true);
  const { entries: libraryTracks, isLoading: libraryLoading } = useAudioLibrary();
  // Values are undefined for storyboards whose track never matched a
  // library entry - the record only contains keys for matched boards.
  const [trackMetadata, setTrackMetadata] = useState<
    Record<string, TrackMetadata | undefined>
  >({});
  // Production state per board for the list cards (T-VID-66): a key
  // exists only for boards the store actually has; a failed fetch just
  // leaves the card without its status row.
  const [boardSummaries, setBoardSummaries] = useState<
    Record<string, BoardProductionSummary | undefined>
  >({});
  const [compileResult, setCompileResult] = useState<CompileStoryboardResponse | null>(null);
  const [compiling, setCompiling] = useState(false);
  const [compileError, setCompileError] = useState<string | null>(null);
  // Canonical board (T-VID-35): when the backend store has this board, it
  // is the directing surface and the Markdown render is the treatment doc.
  const {
    board,
    boardDirty,
    savingBoard,
    boardError,
    boardSaved,
    handleSceneEdit,
    handleLocksEdit,
    handleCharactersEdit,
    handleProductionEdit,
    handleScenesEdit,
    handleSaveBoard,
  } = useStoryboardBoard(selected?.name ?? null);

  useEffect(() => {
    fetchUniqueTracksFromAPI()
      .then(setTrackLyricsData)
      .catch(() => setTrackLyricsData([]))
      .finally(() => setTracksLoading(false));
  }, []);

  useEffect(() => {
    let cancelled = false;
    STORYBOARDS.forEach((s) => {
      getStoryboardBoard(s.name)
        .then((data) => {
          if (!cancelled) {
            setBoardSummaries((prev) => ({ ...prev, [s.name]: boardProductionSummary(data) }));
          }
        })
        .catch(() => {
          void 0;
        });
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Match storyboards to library tracks and fetch their metadata
  useEffect(() => {
    if (libraryTracks.length === 0) return;
    const metadata: Record<string, TrackMetadata> = {};
    libraryTracks.forEach((t) => {
      // displayName comes from the shared naming rules, so matching here agrees
      // with every other selector. The old local regex required exactly two
      // prefixes, so 1- and 3-prefix names were compared with a hash attached.
      const cleanName = t.displayName;
      // Match if the filename contains the track name (handles variations like "Still I Rise (variation)")
      const match = STORYBOARDS.find((s) => {
        const nameLower = s.trackName.toLowerCase();
        const cleanLower = cleanName.toLowerCase();
        if (cleanLower.includes(nameLower) || nameLower.includes(cleanLower)) {
          return true;
        }
        // Filenames often drop spaces/punctuation ("TakeTheCrown_v2.mp3"
        // vs track "Take the Crown") - compare alphanumeric-normalized forms.
        const norm = (v: string) => v.toLowerCase().replace(/[^a-z0-9]+/g, "");
        const nameNorm = norm(s.trackName);
        const cleanNorm = norm(cleanName);
        return (
          nameNorm.length > 0 &&
          cleanNorm.length > 0 &&
          (cleanNorm.includes(nameNorm) || nameNorm.includes(cleanNorm))
        );
      });
      if (match) {
        metadata[match.name] = { filename: t.filename };
      }
    });
    setTrackMetadata(metadata);
  }, [libraryTracks]);

  // Fetch BPM/duration from analysis for matched tracks
  useEffect(() => {
    Object.entries(trackMetadata).forEach(([storyboardName, meta]) => {
      if (!meta?.filename || meta.bpm) return; // unmatched or already fetched
      getAnalysis(meta.filename)
        .then((data: AudioAnalysisResponse) => {
          if (data.tempo_bpm) {
            setTrackMetadata((prev) => ({
              ...prev,
              [storyboardName]: {
                filename: meta.filename,
                bpm: data.tempo_bpm ? Math.round(data.tempo_bpm) : undefined,
                duration: data.duration_seconds
                  ? Math.round(data.duration_seconds)
                  : undefined,
              },
            }));
          }
        })
        .catch(() => {
          void 0;
        });
    });
  }, [trackMetadata]);

  useEffect(() => {
    if (!selected) return;
    fetch(selected.path)
      .then(async (r) => r.text())
      .then((text) => {
        setContent(text);
        setScenes(parseScenes(text));
      })
      .catch(() => setContent("# Error\nFailed to load storyboard."));
  }, [selected]);

  const parseScenes = (md: string): SceneData[] => {
    const lines = md.split("\n");
    const result: SceneData[] = [];
    let inOverview = false;
    for (const line of lines) {
      if (line.includes("## Overview Map")) {
        inOverview = true;
        continue;
      }
      if (inOverview && line.startsWith("#")) {
        inOverview = false;
        continue;
      }
      if (!inOverview || !line.startsWith("|")) continue;
      if (line.includes("SEQ") || line.includes("---")) continue;
      const cells = line
        .split("|")
        .map((c) => c.trim())
        .filter(Boolean);
      if (cells.length >= 7) {
        result.push({
          seq: cells[0],
          section: cells[1],
          timecode: cells[2],
          duration: cells[3],
          lyric: cells[4],
          visual: cells[5],
          technique: cells[6],
        });
      }
    }
    return result;
  };

  const parseTimecode = (value: string): number => {
    const [minutes, seconds] = value.split(":").map(Number);
    return Number.isFinite(minutes * 60 + seconds)
      ? minutes * 60 + seconds
      : parseFloat(value) || 0;
  };

  const buildCompilePayload = useCallback(
    (board: StoryboardFile, boardScenes: SceneData[]) => ({
      track: board.trackName || board.title,
      title: board.title,
      duration: boardScenes.reduce((max, scene) => max + parseTimecode(scene.duration), 0),
      scenes: boardScenes.map((scene, index) => ({
        id: scene.seq || `scene-${index + 1}`,
        title: scene.section,
        description: scene.visual,
        start: boardScenes
          .slice(0, index)
          .reduce((sum, item) => sum + parseTimecode(item.duration), 0),
        end: boardScenes
          .slice(0, index + 1)
          .reduce((sum, item) => sum + parseTimecode(item.duration), 0),
      })),
    }),
    [],
  );

  // The sidebar list shows the canonical board's scenes when one is
  // loaded, converted to the display shape StoryboardDetail renders.
  const displayScenes: SceneData[] = board
    ? board.scenes.map((scene) => ({
        seq: scene.id,
        section: scene.section,
        timecode: `${formatBoardTimecode(scene.start)}-${formatBoardTimecode(scene.end)}`,
        duration: formatBoardDuration(scene.start, scene.end),
        lyric: scene.lyric_lines.join(" / "),
        visual: scene.visual.length > 0 ? scene.visual : (scene.description ?? ""),
        technique: scene.camera_text ?? scene.technique ?? "",
      }))
    : scenes;

  const handleCompile = useCallback(async () => {
    if (!selected || (scenes.length === 0 && !board)) return;
    setCompiling(true);
    setCompileError(null);
    try {
      const audioFilename = trackMetadata[selected.name]?.filename;
      const audioData = audioFilename
        ? await getHyperFramesAudioPayload(audioFilename).catch(() => undefined)
        : undefined;
      const result = await compileStoryboard({
        name: selected.name,
        title: selected.title,
        storyboard: board ? buildBoardCompilePayload(board) : buildCompilePayload(selected, scenes),
        audio_path: audioFilename,
        audio_data: audioData,
      });
      setCompileResult(result);
    } catch (error) {
      setCompileError(error instanceof Error ? error.message : String(error));
    } finally {
      setCompiling(false);
    }
  }, [board, buildCompilePayload, scenes, selected, trackMetadata]);

  const handleOpenIn3DStudio = useCallback(
    (storyboard: StoryboardFile) => {
      const params = new URLSearchParams();
      const meta = trackMetadata[storyboard.name];
      if (meta?.filename) params.set("track", meta.filename);
      params.set("storyboard", storyboard.name);
      void navigate(`/three-js-studio?${params.toString()}`);
    },
    [navigate, trackMetadata],
  );

  const handleGenerateScene = useCallback(
    (storyboard: StoryboardFile, sceneIdx: number) => {
      const params = new URLSearchParams();
      const meta = trackMetadata[storyboard.name];
      if (meta?.filename) params.set("track", meta.filename);
      params.set("storyboard", storyboard.name);
      params.set("scene", String(sceneIdx));
      params.set("autogenerate", "true");
      void navigate(`/three-js-studio?${params.toString()}`);
    },
    [navigate, trackMetadata],
  );

  const renderInline = (text: string): React.ReactNode[] => {
    const parts: React.ReactNode[] = [];
    const regex = /(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g;
    let lastIndex = 0;
    let match: RegExpExecArray | null;
    let key = 0;

    while ((match = regex.exec(text)) !== null) {
      if (match.index > lastIndex) {
        parts.push(text.slice(lastIndex, match.index));
      }
      const token = match[0];
      if (token.startsWith("`")) {
        parts.push(
          <code
            key={key++}
            className="px-1.5 py-0.5 bg-gray-800 text-amber-300 rounded text-xs font-mono"
          >
            {token.slice(1, -1)}
          </code>,
        );
      } else if (token.startsWith("**")) {
        parts.push(
          <strong key={key++} className="font-semibold text-white">
            {token.slice(2, -2)}
          </strong>,
        );
      } else {
        parts.push(
          <em key={key++} className="text-gray-400 italic">
            {token.slice(1, -1)}
          </em>,
        );
      }
      lastIndex = match.index + token.length;
    }
    if (lastIndex < text.length) {
      parts.push(text.slice(lastIndex));
    }
    return parts;
  };

  const renderMarkdown = (md: string) => {
    const lines = md.split("\n");
    const elements: React.ReactElement[] = [];
    let inTable = false;
    let tableRows: string[][] = [];
    let tableHeaders: string[] = [];

    const flushTable = () => {
      if (tableHeaders.length === 0) return;
      elements.push(
        <div
          key={`table-${elements.length}`}
          className="overflow-x-auto rounded-xl border border-gray-700/60 mb-2 shadow-lg shadow-black/20"
        >
          <table className="w-full text-sm min-w-[640px]">
            <thead className="sticky top-0 z-10">
              <tr className="bg-gray-800">
                {tableHeaders.map((h, i) => (
                  <th
                    key={i}
                    className="px-3 py-2.5 text-left text-[11px] font-bold text-purple-300 uppercase tracking-wider whitespace-nowrap bg-gray-800"
                  >
                    {h.trim()}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((row, ri) => (
                <tr
                  key={ri}
                  className={`border-t border-gray-700/40 transition-colors ${ri % 2 === 0 ? "bg-gray-900/20" : "bg-gray-900/5"} hover:bg-purple-900/15`}
                >
                  {row.map((cell, ci) => (
                    <td
                      key={ci}
                      className="px-3 py-2 text-gray-300 text-xs leading-relaxed max-w-[280px]"
                    >
                      <div className="line-clamp-3">{renderInline(cell.trim())}</div>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      tableRows = [];
      tableHeaders = [];
      inTable = false;
    };

    // Detect production notes section for card-based rendering
    let inProductionNotes = false;
    const noteIcons: Record<
      string,
      { icon: React.ComponentType<{ size?: number; className?: string }>; color: string }
    > = {
      Palette: { icon: Palette, color: "text-amber-400" },
      "Three.js crown": { icon: Crown, color: "text-yellow-400" },
      "Three.js": { icon: Crown, color: "text-yellow-400" },
      "Motion budget": { icon: Film, color: "text-blue-400" },
      BPM: { icon: Drum, color: "text-red-400" },
      Render: { icon: Video, color: "text-emerald-400" },
      Remaster: { icon: Headphones, color: "text-purple-400" },
      Preview: { icon: Eye, color: "text-cyan-400" },
      Analysis: { icon: BarChart3, color: "text-pink-400" },
    };
    const defaultNoteIcon = { icon: FileMusic, color: "text-gray-400" };

    const getNoteStyle = (label: string) => {
      for (const [key, val] of Object.entries(noteIcons)) {
        if (label.startsWith(key)) return val;
      }
      return defaultNoteIcon;
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (line.startsWith("|")) {
        const cells = line.split("|").filter((c) => c.trim() !== "");
        if (line.includes("---")) {
          inTable = true;
          tableHeaders = cells;
          continue;
        }
        if (inTable) {
          tableRows.push(cells);
          continue;
        }
      } else if (inTable) {
        flushTable();
      }

      // Detect Production Notes section
      if (line.startsWith("## ") && line.includes("Production Notes")) {
        inProductionNotes = true;
        elements.push(
          <h2
            key={i}
            className="text-xl font-semibold text-purple-300 mt-8 mb-4 flex items-center gap-2 pb-2 border-b border-gray-800"
          >
            <Layers size={18} />
            {renderInline(line.slice(3))}
          </h2>,
        );
        continue;
      }

      // Render production notes as cards
      if (inProductionNotes && (line.startsWith("- ") || line.startsWith("* "))) {
        const content = line.slice(2);
        const match = /^\*\*([^*]+):\*\*\s*(.*)$/.exec(content);
        if (match) {
          const label = match[1];
          const value = match[2];
          const { icon: Icon, color } = getNoteStyle(label);
          elements.push(
            <div
              key={i}
              className="bg-[#0d0d15] border border-gray-800/60 rounded-xl p-4 mb-3 hover:border-gray-700/80 transition-colors"
            >
              <div className="flex items-center gap-2 mb-2">
                <Icon size={16} className={color} />
                <span className={`text-xs font-bold uppercase tracking-wider ${color}`}>
                  {label}
                </span>
              </div>
              <div className="text-sm text-gray-300 leading-relaxed pl-6">
                {renderInline(value)}
              </div>
            </div>,
          );
          continue;
        }
      }

      if (line.startsWith("# "))
        elements.push(
          <h1 key={i} className="text-2xl font-bold text-foreground mt-6 mb-3">
            {renderInline(line.slice(2))}
          </h1>,
        );
      else if (line.startsWith("## "))
        elements.push(
          <h2
            key={i}
            className="text-xl font-semibold text-purple-300 mt-8 mb-3 flex items-center gap-2 pb-2 border-b border-gray-800"
          >
            <Layers size={18} />
            {renderInline(line.slice(3))}
          </h2>,
        );
      else if (line.startsWith("### "))
        elements.push(
          <h3 key={i} className="text-lg font-medium text-gray-200 mt-5 mb-2">
            {renderInline(line.slice(4))}
          </h3>,
        );
      else if (line.startsWith("> "))
        elements.push(
          <blockquote
            key={i}
            className="border-l-4 border-purple-500/70 pl-4 py-3 my-4 text-gray-400 italic bg-purple-900/10 rounded-r-lg shadow-sm"
          >
            <span className="text-purple-400 mr-1">"</span>
            {renderInline(line.slice(2))}
            <span className="text-purple-400 ml-1">"</span>
          </blockquote>,
        );
      else if (line.startsWith("- ") || line.startsWith("* "))
        elements.push(
          <li key={i} className="ml-4 text-gray-300 list-disc leading-relaxed">
            {renderInline(line.slice(2))}
          </li>,
        );
      else if (line.trim() === "---") {
        inProductionNotes = false;
        elements.push(<hr key={i} className="border-gray-700/50 my-5" />);
      } else if (line.trim() === "") elements.push(<div key={i} className="h-2" />);
      else
        elements.push(
          <p key={i} className="text-gray-300 leading-relaxed">
            {renderInline(line)}
          </p>,
        );
    }
    flushTable();
    return elements;
  };

  const filtered = STORYBOARDS.filter(
    (s) =>
      s.title.toLowerCase().includes(query.toLowerCase()) ||
      s.trackName.toLowerCase().includes(query.toLowerCase()),
  );

  return (
    <div className="h-full flex flex-col bg-[#0a0a0f] text-white overflow-hidden">
      {/* Header */}
      <div className="px-6 py-4 bg-[#12121a] border-b border-gray-800 shrink-0">
        <div className="flex items-center gap-3">
          <BookOpen size={24} className="text-purple-400" />
          <h1 className="text-xl font-bold">Storyboards</h1>
          <span className="text-xs text-gray-500 bg-gray-800 px-2 py-0.5 rounded">
            {STORYBOARDS.length} board{STORYBOARDS.length === 1 ? "" : "s"}
          </span>
          <span className="text-xs text-purple-400 bg-purple-900/30 px-2 py-0.5 rounded">
            {trackLyricsData.length} track{trackLyricsData.length === 1 ? "" : "s"}
          </span>
        </div>
        {/* Tabs */}
        <div className="flex items-center gap-1 mt-3">
          <button
            onClick={() => setActiveTab("storyboards")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${activeTab === "storyboards" ? "bg-purple-600 text-white" : "bg-gray-800 text-gray-400 hover:bg-gray-700"}`}
          >
            <span className="flex items-center gap-1.5">
              <BookOpen size={12} /> Storyboards
            </span>
          </button>
          <button
            onClick={() => setActiveTab("tracks")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${activeTab === "tracks" ? "bg-purple-600 text-white" : "bg-gray-800 text-gray-400 hover:bg-gray-700"}`}
          >
            <span className="flex items-center gap-1.5">
              <Music size={12} /> Track Prompts & Lyrics
            </span>
          </button>
        </div>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-hidden">
        {activeTab === "tracks" ? (
          <TracksTab
            tracks={trackLyricsData}
            loading={tracksLoading}
            selectedTrack={selectedTrack}
            onSelectTrack={setSelectedTrack}
            onGenerateScene={(track) => {
              const params = new URLSearchParams();
              params.set("track", track.trackName);
              params.set("autogenerate", "true");
              void navigate(`/three-js-studio?${params.toString()}`);
            }}
          />
        ) : selected ? (
          <StoryboardDetail
            storyboard={selected}
            trackMetadata={trackMetadata[selected.name]}
            content={content}
            scenes={displayScenes}
            board={board}
            onSceneEdit={handleSceneEdit}
            onLocksEdit={handleLocksEdit}
            onCharactersEdit={handleCharactersEdit}
            onProductionEdit={handleProductionEdit}
            onScenesEdit={handleScenesEdit}
            onSaveBoard={() => void handleSaveBoard()}
            savingBoard={savingBoard}
            boardDirty={boardDirty}
            boardError={boardError}
            boardSaved={boardSaved}
            activeScene={activeScene}
            onSelectScene={setActiveScene}
            onBack={() => {
              setSelected(null);
              setContent("");
              setScenes([]);
              setActiveScene(null);
            }}
            onOpen3D={() => handleOpenIn3DStudio(selected)}
            onGenerateScene={(idx) => handleGenerateScene(selected, idx)}
            onCompile={() => void handleCompile()}
            compiling={compiling}
            compileResult={compileResult}
            compileError={compileError}
            renderMarkdown={renderMarkdown}
          />
        ) : (
          <StoryboardGrid
            storyboards={filtered}
            trackMetadata={trackMetadata}
            boardSummaries={boardSummaries}
            libraryLoading={libraryLoading}
            query={query}
            onSearch={setQuery}
            onSelect={setSelected}
            onOpen3D={handleOpenIn3DStudio}
            onGenerate={handleGenerateScene}
          />
        )}
      </div>
    </div>
  );
}

/* ============ Sub-components ============ */

function TracksTab({
  tracks,
  loading,
  selectedTrack,
  onSelectTrack,
  onGenerateScene,
}: {
  tracks: TrackLyricsData[];
  loading: boolean;
  selectedTrack: TrackLyricsData | null;
  onSelectTrack: (t: TrackLyricsData) => void;
  onGenerateScene: (t: TrackLyricsData) => void;
}) {
  const navigate = useNavigate();
  const [copied, setCopied] = useState(false);

  const handleCopy = useCallback((track: TrackLyricsData) => {
    const text = `${track.prompt}\n\n${track.lyrics}`;
    setCopied(true);
    setTimeout(() => setCopied(false), 3000);
    navigator.clipboard.writeText(text).catch(() => {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
    });
  }, []);
  return (
    <div className="flex h-full overflow-hidden">
      <div className="w-80 bg-[#0e0e16] border-r border-gray-800 overflow-y-auto shrink-0">
        <div className="p-3 border-b border-gray-800">
          <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
            Tracks ({tracks.length})
          </h3>
        </div>
        {loading ? (
          <div className="p-4 text-center text-gray-500 text-sm">Loading tracks...</div>
        ) : tracks.length === 0 ? (
          <EmptySection
            icon={<Music size={24} />}
            title="No tracks found"
            size="sm"
            action={{
              label: "Upload track",
              onClick: () => void navigate("/audio-analysis"),
              icon: <Upload size={14} />,
            }}
          />
        ) : (
          tracks.map((track) => (
            <button
              key={track.id}
              onClick={() => onSelectTrack(track)}
              className={`w-full text-left px-3 py-3 border-b border-gray-800/50 transition-colors ${
                selectedTrack?.id === track.id
                  ? "bg-purple-900/20 border-l-2 border-l-purple-500"
                  : "hover:bg-gray-800/40"
              }`}
            >
              <div className="text-sm font-medium text-gray-200 truncate">{track.trackName}</div>
              <div className="text-[10px] text-gray-500 truncate mt-0.5">
                {track.prompt.slice(0, 60)}...
              </div>
            </button>
          ))
        )}
      </div>
      <div className="flex-1 overflow-y-auto">
        {selectedTrack ? (
          <div className="p-6 max-w-3xl">
            <h2 className="text-xl font-bold text-white mb-4">{selectedTrack.trackName}</h2>
            <div className="mb-6">
              <h3 className="text-sm font-semibold text-purple-300 mb-2 flex items-center gap-2">
                <Sparkles size={14} /> Generation Prompt
              </h3>
              <div className="bg-[#12121a] border border-gray-800 rounded-lg p-4">
                <p className="text-sm text-gray-300 leading-relaxed">{selectedTrack.prompt}</p>
              </div>
            </div>
            <div className="mb-6">
              <h3 className="text-sm font-semibold text-purple-300 mb-2 flex items-center gap-2">
                <Quote size={14} /> Lyrics / Theme
              </h3>
              <div className="bg-[#12121a] border border-gray-800 rounded-lg p-4">
                <p className="text-sm text-gray-300 leading-relaxed whitespace-pre-wrap">
                  {selectedTrack.lyrics}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => onGenerateScene(selectedTrack)}
                className="px-4 py-2 bg-purple-600 hover:bg-purple-700 rounded-lg text-xs font-medium flex items-center gap-1.5"
              >
                <Box size={14} /> Generate 3D Scene
              </button>
              <button
                onClick={() => handleCopy(selectedTrack)}
                className={`px-4 py-2 rounded-lg text-xs font-medium transition-colors ${copied ? "bg-emerald-600 text-white" : "bg-gray-800 hover:bg-gray-700"}`}
              >
                {copied ? "✓ Copied!" : "Copy Prompt + Lyrics"}
              </button>
            </div>
          </div>
        ) : (
          <div className="flex items-center justify-center h-full text-gray-500 text-sm">
            Select a track to view its prompt and lyrics
          </div>
        )}
      </div>
    </div>
  );
}

/** Pacing strip colors by section kind (T-VID-67): choruses carry the
 * board's purple, verses sit back in indigo, bridges warm up in amber. */
const STRIP_KIND_CLASSES: Record<SectionKind, string> = {
  chorus: "bg-purple-500/80",
  verse: "bg-indigo-500/50",
  bridge: "bg-amber-500/60",
  other: "bg-gray-600/60",
};

function formatRuntime(totalSeconds: number): string {
  const total = Math.max(0, Math.round(totalSeconds));
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

function StoryboardGrid({
  storyboards,
  trackMetadata,
  boardSummaries,
  libraryLoading,
  query,
  onSearch,
  onSelect,
  onOpen3D,
  onGenerate,
}: {
  storyboards: StoryboardFile[];
  trackMetadata: Record<string, TrackMetadata | undefined>;
  boardSummaries: Record<string, BoardProductionSummary | undefined>;
  libraryLoading?: boolean;
  query: string;
  onSearch: (q: string) => void;
  onSelect: (s: StoryboardFile) => void;
  onOpen3D: (s: StoryboardFile) => void;
  onGenerate: (s: StoryboardFile, idx: number) => void;
}) {
  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mb-4 relative">
        <input
          type="text"
          value={query}
          onChange={(e) => onSearch(e.target.value)}
          placeholder="Search by title or track..."
          className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 pl-9 text-sm text-white placeholder-gray-500 w-64 focus:outline-none focus:border-purple-500"
        />
        <Search size={16} className="absolute left-3 top-2 text-gray-500" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {storyboards.map((s) => {
          // Metadata only exists for storyboards whose track matched a
          // library entry - unmatched boards have no key at all.
          const meta = trackMetadata[s.name];
          const summary = boardSummaries[s.name];
          const showMeta =
            meta?.bpm !== undefined ||
            meta?.duration !== undefined ||
            (!meta?.filename && !libraryLoading);
          return (
            <div
              key={s.name}
              className="bg-[#12121a] border border-gray-800 rounded-xl p-5 hover:border-purple-500/50 transition-all group flex flex-col gap-3"
            >
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg bg-purple-900/30 flex items-center justify-center shrink-0">
                  <FileText size={20} className="text-purple-400" />
                </div>
                <div className="min-w-0">
                  <h3 className="text-base font-semibold text-white group-hover:text-purple-300 transition-colors truncate">
                    {s.title}
                  </h3>
                  {s.trackName &&
                    s.trackName.trim().toLowerCase() !== s.title.trim().toLowerCase() && (
                      <p className="text-xs text-gray-500 flex items-center gap-1">
                        <Music size={10} />
                        {s.trackName}
                      </p>
                    )}
                </div>
              </div>
              {summary?.logline && (
                <p className="text-sm text-gray-400 truncate" title={summary.logline}>
                  {summary.logline}
                </p>
              )}
              {summary && summary.strip.length > 0 && (
                <div>
                  <div className="flex gap-1 h-9" aria-hidden="true">
                    {summary.strip.map((segment) => (
                      <div
                        key={segment.id}
                        title={`${segment.section} - ${Math.round(segment.seconds)}s${
                          segment.stillApproved ? " - still approved" : ""
                        }${segment.hasKeeper ? " - keeper selected" : ""}`}
                        className={`rounded-sm ${STRIP_KIND_CLASSES[segment.kind]} ${
                          segment.hasKeeper ? "" : "opacity-50"
                        }`}
                        style={{ flexGrow: Math.max(segment.seconds, 1), flexBasis: 0 }}
                      />
                    ))}
                  </div>
                  <div className="flex items-center justify-between mt-1.5 text-[11px] text-gray-500">
                    <span>
                      {summary.scenes} scene{summary.scenes === 1 ? "" : "s"}
                    </span>
                    <span>{formatRuntime(summary.totalSeconds)}</span>
                  </div>
                </div>
              )}
              {showMeta && (
                <div className="flex items-center gap-4 text-xs text-gray-400">
                  {meta?.bpm && (
                    <span className="flex items-center gap-1">
                      <Zap size={10} className="text-amber-400" />
                      {meta.bpm} BPM
                    </span>
                  )}
                  {meta?.duration && (
                    <span className="flex items-center gap-1">
                      <Clock size={10} />
                      {meta.duration}s
                    </span>
                  )}
                  {!meta?.filename && !libraryLoading && (
                    <span className="text-gray-600 italic">Track not in library</span>
                  )}
                </div>
              )}
              {summary && (
                <div className="flex flex-col gap-2">
                  <div className="h-1.5 rounded bg-gray-800 overflow-hidden">
                    <div
                      className="h-full bg-purple-500 rounded"
                      style={{
                        width: `${
                          summary.gatesTotal === 0
                            ? 0
                            : (summary.gatesDone / summary.gatesTotal) * 100
                        }%`,
                      }}
                    />
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="bg-gray-800 text-gray-300 px-2 py-0.5 rounded">
                      Gates {summary.gatesDone}/{summary.gatesTotal} closed
                    </span>
                    <span className="bg-gray-800 text-gray-300 px-2 py-0.5 rounded">
                      Stills {summary.stillsApproved}/{summary.scenes}
                    </span>
                    <span className="bg-gray-800 text-gray-300 px-2 py-0.5 rounded">
                      Keepers {summary.scenesWithKeepers}/{summary.scenes}
                    </span>
                    {summary.nextGate ? (
                      <span className="text-purple-300">Next: {summary.nextGate}</span>
                    ) : (
                      <span className="text-emerald-300">All gates closed</span>
                    )}
                  </div>
                </div>
              )}
              <div className="flex items-center gap-2 mt-auto">
                <button
                  onClick={() => onSelect(s)}
                  className="flex-1 px-3 py-2 bg-gray-800 hover:bg-gray-700 rounded-lg text-xs font-medium flex items-center justify-center gap-1.5"
                >
                  <BookOpen size={12} /> View Board
                </button>
                <button
                  onClick={() => onOpen3D(s)}
                  className="flex-1 px-3 py-2 bg-purple-900/30 hover:bg-purple-900/50 text-purple-300 rounded-lg text-xs font-medium flex items-center justify-center gap-1.5"
                >
                  <Box size={12} /> 3D Studio
                </button>
                <button
                  onClick={() => onGenerate(s, 0)}
                  className="flex-1 px-3 py-2 bg-emerald-900/30 hover:bg-emerald-900/50 text-emerald-300 rounded-lg text-xs font-medium flex items-center justify-center gap-1.5"
                >
                  <Sparkles size={12} /> Generate
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function StoryboardDetail({
  storyboard,
  trackMetadata,
  content,
  scenes,
  activeScene,
  onSelectScene,
  onBack,
  onOpen3D,
  onGenerateScene,
  onCompile,
  compiling,
  compileResult,
  compileError,
  renderMarkdown,
  board,
  onSceneEdit,
  onLocksEdit,
  onCharactersEdit,
  onProductionEdit,
  onScenesEdit,
  onSaveBoard,
  savingBoard,
  boardDirty,
  boardError,
  boardSaved,
}: {
  storyboard: StoryboardFile;
  trackMetadata?: TrackMetadata;
  content: string;
  scenes: SceneData[];
  board: StoryboardBoard | null;
  onSceneEdit: (idx: number, patch: Partial<BoardScene>) => void;
  onLocksEdit: (patch: Partial<BoardLocks>) => void;
  onCharactersEdit: (characters: BoardCharacter[]) => void;
  onProductionEdit: (patch: Partial<BoardProduction>) => void;
  onScenesEdit: (scenes: BoardScene[]) => void;
  onSaveBoard: () => void;
  savingBoard: boolean;
  boardDirty: boolean;
  boardError: string | null;
  boardSaved: boolean;
  activeScene: number | null;
  onSelectScene: (idx: number | null) => void;
  onBack: () => void;
  onOpen3D: () => void;
  onGenerateScene: (idx: number) => void;
  onCompile: () => void;
  compiling: boolean;
  compileResult: CompileStoryboardResponse | null;
  compileError: string | null;
  renderMarkdown: (md: string) => React.ReactElement[];
}) {
  const [filmingIdx, setFilmingIdx] = useState<number | null>(null);
  const visualPreview = (visual: string) =>
    visual.length <= 60 ? visual : visual.slice(0, 57) + "...";

  // The expanded scene row is the only place the editor renders, and it
  // only renders for the active scene, so one lookup covers it.
  const activeBoardScene =
    board && activeScene !== null ? board.scenes[activeScene] : undefined;

  // Scene management (T-VID-65): a new scene starts where the board
  // currently ends, so the store's no-overlap rule holds by construction.
  // Deleting leaves a timing gap, which the store allows; the owner
  // re-times neighbours in the scene editor.
  const handleAddScene = () => {
    if (!board) return;
    const lastEnd = board.scenes.reduce((max, scene) => Math.max(max, scene.end), 0);
    const ids = new Set(board.scenes.map((scene) => scene.id));
    let n = board.scenes.length + 1;
    while (ids.has(`scene-${n}`)) n += 1;
    const next: BoardScene = {
      id: `scene-${n}`,
      section: "Verse",
      start: lastEnd,
      end: lastEnd + 4,
      lyric_lines: [],
      visual: "",
    };
    onScenesEdit([...board.scenes, next]);
    onSelectScene(board.scenes.length);
  };

  const handleDeleteScene = (idx: number) => {
    if (!board) return;
    onScenesEdit(board.scenes.filter((_, i) => i !== idx));
    onSelectScene(null);
  };

  return (
    <div className="flex h-full overflow-hidden">
      {scenes.length > 0 && (
        <div className="w-72 bg-[#0e0e16] border-r border-gray-800 overflow-y-auto shrink-0">
          <div className="p-3 border-b border-gray-800 flex items-center justify-between">
            <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Scenes</h3>
            {board && (
              <button
                onClick={handleAddScene}
                className="px-2 py-1 bg-purple-900/30 hover:bg-purple-900/50 text-purple-300 rounded text-[10px] font-medium"
              >
                Add scene
              </button>
            )}
          </div>
          {scenes.map((scene, idx) => (
            <div
              key={idx}
              role="button"
              tabIndex={0}
              onClick={() => onSelectScene(activeScene === idx ? null : idx)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ")
                  onSelectScene(activeScene === idx ? null : idx);
              }}
              className={`w-full text-left px-3 py-2.5 border-b border-gray-800/50 transition-colors cursor-pointer ${
                activeScene === idx
                  ? "bg-purple-900/20 border-l-2 border-l-purple-500"
                  : "hover:bg-gray-800/40"
              }`}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-mono text-purple-400">{scene.seq}</span>
                <span className="text-[10px] text-gray-500">{scene.duration}</span>
              </div>
              <div className="text-xs font-medium text-gray-200 truncate">{scene.section}</div>
              <div className="text-[10px] text-gray-500 truncate mt-0.5">
                {visualPreview(scene.visual)}
              </div>
              {activeScene === idx && (
                <div className="mt-2 pt-2 border-t border-gray-700/50">
                  <p className="text-[10px] text-gray-400 mb-2 line-clamp-2">{scene.visual}</p>
                  <div className="flex gap-1">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onGenerateScene(idx);
                      }}
                      className="flex-1 px-2 py-1 bg-emerald-900/30 hover:bg-emerald-900/50 text-emerald-300 rounded text-[10px] font-medium flex items-center justify-center gap-1"
                    >
                      <Sparkles size={9} /> Gen Scene
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpen3D();
                      }}
                      className="flex-1 px-2 py-1 bg-purple-900/30 hover:bg-purple-900/50 text-purple-300 rounded text-[10px] font-medium flex items-center justify-center gap-1"
                    >
                      <Box size={9} /> 3D
                    </button>
                    {board && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setFilmingIdx(idx);
                        }}
                        className="flex-1 px-2 py-1 bg-indigo-900/30 hover:bg-indigo-900/50 text-indigo-300 rounded text-[10px] font-medium flex items-center justify-center gap-1"
                      >
                        <Clapperboard size={9} /> Film
                      </button>
                    )}
                  </div>
                  {activeBoardScene && (
                    <SceneEditor
                      scene={activeBoardScene}
                      locks={board?.locks}
                      characters={board?.characters}
                      references={board?.production?.references}
                      onChange={(patch) => onSceneEdit(idx, patch)}
                    />
                  )}
                  {activeBoardScene && (
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteScene(idx);
                      }}
                      className="mt-2 px-2 py-1 text-[10px] text-red-300 bg-red-900/30 hover:bg-red-900/50 rounded"
                    >
                      Delete scene
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <div className="flex-1 overflow-y-auto">
        <div className="sticky top-0 z-10 bg-[#0a0a0f]/95 backdrop-blur border-b border-gray-800 px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={onBack}
              className="text-gray-400 hover:text-white transition-colors text-sm"
            >
              ← Back
            </button>
            <div>
              <h2 className="font-semibold text-white">{storyboard.title}</h2>
              {storyboard.trackName && (
                <p className="text-xs text-gray-500">
                  {storyboard.trackName}
                  {trackMetadata?.bpm && <span> • {trackMetadata.bpm} BPM</span>}
                  {trackMetadata?.duration && <span> • {trackMetadata.duration}s</span>}
                  {!trackMetadata?.filename && <span className="italic"> (not in library)</span>}
                </p>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            {board && (
              <>
                {boardError && <span className="text-[10px] text-red-400 max-w-56 truncate" title={boardError}>{boardError}</span>}
                {!boardError && boardDirty && <span className="text-[10px] text-amber-400">Unsaved changes</span>}
                {!boardError && !boardDirty && boardSaved && <span className="text-[10px] text-emerald-400">Board saved</span>}
                <button
                  onClick={onSaveBoard}
                  disabled={!boardDirty || savingBoard}
                  className="px-3 py-1.5 bg-amber-600 hover:bg-amber-700 disabled:bg-gray-700 rounded-lg text-xs font-medium flex items-center gap-1.5"
                >
                  {savingBoard ? "Saving..." : "Save Board"}
                </button>
              </>
            )}
            <button
              onClick={onCompile}
              disabled={compiling || scenes.length === 0}
              className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 disabled:bg-gray-700 rounded-lg text-xs font-medium flex items-center gap-1.5"
            >
              <Film size={12} /> {compiling ? "Compiling…" : "Compile HyperFrames"}
            </button>
            <button
              onClick={onOpen3D}
              className="px-3 py-1.5 bg-purple-600 hover:bg-purple-700 rounded-lg text-xs font-medium flex items-center gap-1.5"
            >
              <Box size={12} /> Open in 3D Studio
            </button>
            <button
              onClick={() => onGenerateScene(activeScene ?? 0)}
              className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 rounded-lg text-xs font-medium flex items-center gap-1.5"
            >
              <Sparkles size={12} /> Generate Scene
            </button>
          </div>
        </div>
        {board && <BoardLocksEditor locks={board.locks} onChange={onLocksEdit} />}
        {board && (
          <BoardCharactersEditor characters={board.characters} onChange={onCharactersEdit} />
        )}
        {board && <ProductionPanel board={board} onChange={onProductionEdit} />}
        {board && (
          <BoardTimelineStrip board={board} activeScene={activeScene} onSelectScene={onSelectScene} />
        )}
        {compileError && <p className="mt-3 text-xs text-red-400">{compileError}</p>}
        {compileResult && (
          <p className="mt-3 text-xs text-emerald-400">
            Compiled {compileResult.scene_count} scenes · {compileResult.duration_seconds}s. Use
            HyperFrames render to produce the final video.
            {typeof compileResult.bpm === "number" && (
              <span className="ml-2 text-gray-300">
                · {Math.round(compileResult.bpm)} BPM measured
              </span>
            )}
            {compileResult.bpm_conflict && (
              <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                BPM conflict - grid wins
              </span>
            )}
            {compileResult.panel_states && (
              <span className="ml-2 text-gray-400">
                ·{" "}
                {(["accepted", "generated", "rejected", "planned"] as const)
                  .filter((state) => (compileResult.panel_states?.[state] ?? 0) > 0)
                  .map(
                    (state) =>
                      `${compileResult.panel_states?.[state] ?? 0} ${state}`,
                  )
                  .join(" · ")}
              </span>
            )}
          </p>
        )}
        <div className="p-6 max-w-4xl">
          <div className="bg-[#0d0d15] rounded-2xl border border-gray-800/60 p-6 shadow-xl shadow-black/20">
            {renderMarkdown(content)}
          </div>
        </div>
        <div className="px-6 pb-6 max-w-4xl">
          <FrameStripPanel boardSlug={board?.slug ?? null} boardTitle={storyboard.title} />
        </div>
      </div>
      {board && filmingIdx !== null && board.scenes[filmingIdx] && (
        <FilmingRoom
          scene={board.scenes[filmingIdx]}
          locks={board.locks}
          character={(board.characters ?? []).find(
            (entry) => entry.name !== "" && entry.name === board.scenes[filmingIdx].character_ref,
          )}
          beatTimes={board.beat_times}
          bpm={board.bpm}
          onSaveCamera={(patch) => onSceneEdit(filmingIdx, patch)}
          onSaveMotion={(patch) => onSceneEdit(filmingIdx, patch)}
          onClose={() => setFilmingIdx(null)}
        />
      )}
    </div>
  );
}
