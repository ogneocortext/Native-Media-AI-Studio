/**
 * CommandPalette — global quick-launch panel opened with Ctrl/Cmd+Shift+K.
 *
 * Rendered once by `Layout` so it works from any route, not just the Admin
 * Dashboard (the previous `cmd-palette-open` listener only lived there).
 *
 * Three result classes:
 *   • Navigation — jump to any studio route (matched on label +
 *     description + keywords).
 *   • Media — jump to a track in the Audio Library (typed match on name).
 *   • Actions — one-shot commands (new music video, open queue, settings).
 *
 * Arrow keys navigate, Enter selects, Escape closes, digits 1-9 jump to a
 * result.
 */

import { useState, useCallback, useRef, useMemo, useEffect } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import {
  Search,
  Keyboard,
  Home,
  Settings,
  ListOrdered,
  Wand2,
  Music,
  Box,
  Image,
  Clapperboard,
  Play,
  Film,
  Rocket,
  Zap,
  Monitor,
  BookOpen,
  Activity,
  Database,
  FileText,
  Cpu,
  Type,
  Gamepad2,
  Brain,
  Maximize2,
  ExternalLink,
  BarChart3,
  EyeOff,
} from "lucide-react";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";

interface CommandItem {
  id: string;
  label: string;
  description: string;
  icon: React.ReactNode;
  category: string;
  keywords: string;
  action: () => void;
  shortcut?: string;
}

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
}

const NAV_COMMANDS: Omit<CommandItem, "action">[] = [
  {
    id: "nav-dashboard",
    label: "Dashboard",
    description: "System overview & quick actions",
    icon: <Home size={16} />,
    category: "Navigation",
    keywords: "dashboard home overview",
    shortcut: "G D",
  },
  {
    id: "nav-queue",
    label: "Job Queue",
    description: "Manage generation jobs",
    icon: <ListOrdered size={16} />,
    category: "Navigation",
    keywords: "queue jobs tasks",
    shortcut: "G Q",
  },
  {
    id: "nav-settings",
    label: "Settings",
    description: "App configuration & preferences",
    icon: <Settings size={16} />,
    category: "Navigation",
    keywords: "settings config preferences",
    shortcut: "G S",
  },
  {
    id: "nav-health",
    label: "System Health",
    description: "CPU, memory, disk, GPU, services",
    icon: <Activity size={16} />,
    category: "Navigation",
    keywords: "health status cpu memory gpu",
    shortcut: "G H",
  },
  {
    id: "nav-gpu",
    label: "GPU Monitor",
    description: "VRAM, temperature, CUDA processes",
    icon: <Cpu size={16} />,
    category: "Navigation",
    keywords: "gpu vram temperature cuda",
    shortcut: "G G",
  },
  {
    id: "nav-logs",
    label: "Log Analytics",
    description: "Log counts, search, analytics",
    icon: <FileText size={16} />,
    category: "Navigation",
    keywords: "logs analytics",
    shortcut: "G L",
  },
  {
    id: "nav-database",
    label: "Database",
    description: "SQLite schema, tables, vacuum",
    icon: <Database size={16} />,
    category: "Navigation",
    keywords: "database sqlite tables",
    shortcut: "G B",
  },
  {
    id: "nav-docs",
    label: "Documentation",
    description: "API docs, guides, architecture",
    icon: <BookOpen size={16} />,
    category: "Navigation",
    keywords: "docs documentation help",
    shortcut: "G O",
  },
  {
    id: "nav-onboarding",
    label: "Quick Start",
    description: "5-minute guided path",
    icon: <Rocket size={16} />,
    category: "Navigation",
    keywords: "onboarding quick start guide",
  },
  {
    id: "nav-admin",
    label: "Admin Dashboard",
    description: "Deep-dive: tests, services, audio, config",
    icon: <Monitor size={16} />,
    category: "Navigation",
    keywords: "admin dashboard deep tests",
  },
  {
    id: "nav-office",
    label: "Maya's Office",
    description: "Studio status & featured plate",
    icon: <Zap size={16} />,
    category: "Navigation",
    keywords: "office maya",
  },
  {
    id: "nav-room",
    label: "The Room",
    description: "Shared persistent space",
    icon: <ExternalLink size={16} />,
    category: "Navigation",
    keywords: "room presence",
  },
  {
    id: "nav-library",
    label: "Media Library",
    description: "All outputs & media files",
    icon: <Database size={16} />,
    category: "Library",
    keywords: "library media files outputs",
  },
  {
    id: "nav-library-video",
    label: "Video Library",
    description: "Rendered videos",
    icon: <Film size={16} />,
    category: "Library",
    keywords: "video library",
  },
  {
    id: "nav-library-audio",
    label: "Audio Library",
    description: "Audio tracks & stems",
    icon: <Music size={16} />,
    category: "Library",
    keywords: "audio library stems",
  },
  {
    id: "nav-nsfw",
    label: "NSFW Library",
    description: "Flagged media section",
    icon: <EyeOff size={16} />,
    category: "Library",
    keywords: "nsfw flagged",
  },
];

const CREATE_COMMANDS: Omit<CommandItem, "action">[] = [
  {
    id: "create-music-video",
    label: "Music Video Wizard",
    description: "Create a music video from audio (beats, sections, generate)",
    icon: <Wand2 size={16} />,
    category: "Create",
    keywords: "music video wizard create song",
    shortcut: "C M",
  },
  {
    id: "create-video",
    label: "Video Generation",
    description: "Generate AI videos",
    icon: <Clapperboard size={16} />,
    category: "Create",
    keywords: "video generate ai motion",
    shortcut: "C V",
  },
  {
    id: "create-3d",
    label: "3D Generation",
    description: "Generate 3D models & scenes",
    icon: <Box size={16} />,
    category: "Create",
    keywords: "3d model mesh scene",
    shortcut: "C 3",
  },
  {
    id: "create-image",
    label: "Image Generation",
    description: "Generate AI images",
    icon: <Image size={16} />,
    category: "Create",
    keywords: "image picture generate",
    shortcut: "C I",
  },
  {
    id: "create-typography",
    label: "Kinetic Typography",
    description: "Lyrics & kinetic type video",
    icon: <Type size={16} />,
    category: "Create",
    keywords: "lyrics typography text",
  },
  {
    id: "create-music",
    label: "Music Gen",
    description: "Generate music tracks",
    icon: <Music size={16} />,
    category: "Create",
    keywords: "music generate audio song",
    shortcut: "C N",
  },
  {
    id: "create-chiptune",
    label: "Chiptune",
    description: "8-bit chiptune tracker",
    icon: <Gamepad2 size={16} />,
    category: "Create",
    keywords: "chiptune 8-bit tracker nes",
  },
  {
    id: "create-remix",
    label: "Remix / Mashup",
    description: "Create remixes from stems",
    icon: <Wand2 size={16} />,
    category: "Create",
    keywords: "remix mashup stems",
    shortcut: "C R",
  },
  {
    id: "create-animation",
    label: "Animation Studio",
    description: "Create animations",
    icon: <Film size={16} />,
    category: "Create",
    keywords: "animation studio",
    shortcut: "C A",
  },
  {
    id: "create-unity",
    label: "Unity Control",
    description: "Control Unity scenes",
    icon: <Gamepad2 size={16} />,
    category: "Create",
    keywords: "unity control",
    shortcut: "C U",
  },
  {
    id: "create-hyperframes",
    label: "HyperFrames",
    description: "Create video compositions",
    icon: <Play size={16} />,
    category: "Create",
    keywords: "hyperframes video composition",
    shortcut: "C H",
  },
];

const ACTION_COMMANDS: Omit<CommandItem, "action">[] = [
  {
    id: "act-visualizer",
    label: "Visualizer",
    description: "Audio-reactive 2D / 3D stage",
    icon: <Maximize2 size={16} />,
    category: "Actions",
    keywords: "visualizer stage audio reactive",
  },
  {
    id: "act-audio-analysis",
    label: "Audio Analysis",
    description: "BPM, beats, sections, key",
    icon: <BarChart3 size={16} />,
    category: "Actions",
    keywords: "audio analysis bpm beats key",
  },
  {
    id: "act-ai-tools",
    label: "AI Tools",
    description: "AI-powered tools & models",
    icon: <Brain size={16} />,
    category: "Actions",
    keywords: "ai tools models ollama",
  },
  {
    id: "act-mastering",
    label: "Mastering",
    description: "Audio mastering chain",
    icon: <Zap size={16} />,
    category: "Actions",
    keywords: "mastering audio chain",
  },
  {
    id: "act-prompts",
    label: "Music Prompts",
    description: "Prompt workbench & versions",
    icon: <BookOpen size={16} />,
    category: "Actions",
    keywords: "prompts versions workbench",
  },
];

function routeFor(id: string): string {
  const map: Record<string, string> = {
    "nav-dashboard": "/system",
    "nav-queue": "/system/queue",
    "nav-settings": "/system/settings",
    "nav-health": "/system/health",
    "nav-gpu": "/system/gpu",
    "nav-logs": "/system/log-analytics",
    "nav-database": "/system/database",
    "nav-docs": "/system/docs",
    "nav-onboarding": "/system/onboarding",
    "nav-admin": "/system/admin",
    "nav-office": "/office",
    "nav-room": "/room",
    "nav-library": "/library",
    "nav-library-video": "/library/video",
    "nav-library-audio": "/library/audio",
    "nav-nsfw": "/nsfw",
    "create-music-video": "/create/music-video",
    "create-video": "/create/video",
    "create-3d": "/create/3d",
    "create-image": "/create/image",
    "create-typography": "/create/typography",
    "create-music": "/create/music",
    "create-chiptune": "/create/chiptune",
    "create-remix": "/create/remix",
    "create-animation": "/create/animation",
    "create-unity": "/create/unity",
    "create-hyperframes": "/create/hyperframes",
    "act-visualizer": "/render/visualizer",
    "act-audio-analysis": "/analyze/audio",
    "act-ai-tools": "/analyze/ai",
    "act-mastering": "/mastering",
    "act-prompts": "/render/prompts",
  };
  return map[id] ?? "/system";
}

export function CommandPalette({ isOpen, onClose }: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [scope, setScope] = useState<"all" | "media" | "actions">("all");
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);

  const { entries: libraryEntries } = useAudioLibrary();

  const navigateTo = useCallback(
    (path: string) => {
      void navigate(path);
      onClose();
    },
    [navigate, onClose],
  );

  const allCommands = useMemo<CommandItem[]>(() => {
    const base: CommandItem[] = [
      ...NAV_COMMANDS.map((c) => ({ ...c, action: () => navigateTo(routeFor(c.id)) })),
      ...CREATE_COMMANDS.map((c) => ({ ...c, action: () => navigateTo(routeFor(c.id)) })),
      ...ACTION_COMMANDS.map((c) => ({ ...c, action: () => navigateTo(routeFor(c.id)) })),
      ...libraryEntries.map((entry) => ({
        id: `media-${entry.ref}`,
        label: entry.filename,
        description: `Open "${entry.filename}" in the Audio Library`,
        icon: <Music size={16} />,
        category: "Media",
        keywords: entry.filename,
        action: () => {
          void navigate("/library/audio");
          onClose();
        },
      })),
    ];
    return base;
  }, [libraryEntries, navigateTo, onClose, navigate]);

  const filteredCommands = useMemo(() => {
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
    if (terms.length === 0) return allCommands.slice(0, 40);
    return allCommands.filter((cmd) => {
      if (scope === "media" && cmd.category !== "Media") return false;
      if (scope === "actions" && cmd.category !== "Actions") return false;
      return terms.every((term) =>
        cmd.label.toLowerCase().includes(term) ||
        cmd.description.toLowerCase().includes(term) ||
        cmd.keywords.toLowerCase().includes(term) ||
        cmd.category.toLowerCase().includes(term),
      );
    });
  }, [query, scope, allCommands]);

  useEffect(() => {
    if (selectedIndex >= filteredCommands.length) {
      setSelectedIndex(Math.max(0, filteredCommands.length - 1));
    }
  }, [filteredCommands.length, selectedIndex]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        return;
      }
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex((i) => Math.min(i + 1, filteredCommands.length - 1));
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex((i) => Math.max(i - 1, 0));
        return;
      }
      if (e.key === "Enter") {
        e.preventDefault();
        if (selectedIndex < filteredCommands.length) {
          filteredCommands[selectedIndex].action();
        }
        return;
      }
      const digit = Number(e.key);
      if (!isNaN(digit) && digit >= 1 && digit <= 9) {
        e.preventDefault();
        const idx = digit - 1;
        if (filteredCommands[idx]) {
          filteredCommands[idx].action();
        }
      }
    },
    [filteredCommands, selectedIndex, onClose],
  );

  useEffect(() => {
    if (isOpen && inputRef.current) {
      inputRef.current.focus();
      setQuery("");
      setScope("all");
      setSelectedIndex(0);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const showMediaScope = libraryEntries.length > 0;

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-16 overflow-hidden">
      <div className="absolute inset-0 bg-black/55 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-4xl mx-4 bg-card border border-border rounded-2xl shadow-2xl overflow-hidden">
        <div className="flex items-center gap-3 p-4 border-b border-border">
          <div className="flex items-center gap-2 text-muted-foreground">
            <Keyboard size={18} />
            <span className="font-medium">Command Palette</span>
            <span className="px-2 py-0.5 text-xs bg-muted rounded">Cmd+Shift+K</span>
          </div>
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Go to a route, find a track, or run a command…"
            className="flex-1 bg-muted border border-border rounded-lg px-4 py-2.5 text-sm outline-none focus:ring-2 focus:ring-primary"
            autoFocus
          />
          <Keyboard className="text-muted-foreground" size={18} onClick={onClose} />
        </div>

        <div className="flex gap-1 px-4 py-2 border-b border-border">
          <button
            onClick={() => setScope("all")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
              scope === "all" ? "bg-primary text-primary-foreground" : "text-muted hover:bg-muted"
            }`}
          >
            All
          </button>
          <button
            onClick={() => setScope("actions")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
              scope === "actions" ? "bg-primary text-primary-foreground" : "text-muted hover:bg-muted"
            }`}
          >
            Actions
          </button>
          {showMediaScope && (
            <button
              onClick={() => setScope("media")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                scope === "media" ? "bg-primary text-primary-foreground" : "text-muted hover:bg-muted"
              }`}
            >
              Media
            </button>
          )}
        </div>

        <div className="max-h-[56vh] overflow-y-auto">
          {filteredCommands.length === 0 ? (
            <div className="p-10 text-center text-muted">
              <Search className="mx-auto mb-2 text-muted-foreground" size={32} />
              <p className="text-sm">
                No matches for <strong className="text-muted-foreground">{query}</strong>
              </p>
            </div>
          ) : (
            <div className="divide-y divide-border">
              {filteredCommands.map((cmd, index) => {
                const isSelected = index === selectedIndex;
                const media = cmd.category === "Media";
                return (
                  <button
                    key={cmd.id}
                    onClick={() => cmd.action()}
                    className={`w-full flex items-center gap-3 px-4 py-3 text-left transition-colors ${
                      isSelected
                        ? "bg-primary/10 text-primary"
                        : "hover:bg-muted/50 text-foreground"
                    }`}
                  >
                    <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-muted/50 text-muted-foreground shrink-0">
                      {cmd.icon}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium truncate">{cmd.label}</span>
                        {cmd.shortcut && (
                          <span className="px-1.5 py-0.5 text-[10px] bg-muted rounded text-muted-foreground font-mono">
                            {cmd.shortcut}
                          </span>
                        )}
                        {media && (
                          <span className="px-1.5 py-0.5 text-[10px] border border-primary/30 rounded text-primary font-mono">
                            media
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-muted-foreground truncate">{cmd.description}</p>
                    </div>
                    <span className="text-xs text-muted-foreground/50 uppercase tracking-wide w-16 text-right">
                      {cmd.category}
                    </span>
                    {isSelected && <span className="text-xs font-mono text-primary">{index + 1}</span>}
                  </button>
                );
              })}
            </div>
          )}

          <div className="p-3 border-t border-border text-xs text-muted-foreground flex flex-wrap items-center justify-between gap-2">
            <span>Navigate &#8593;&#8595; &#8226; Enter Select &#8226; 1-9 Jump &#8226; Esc Close</span>
            <span>Cmd+Shift+K to open anywhere</span>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
