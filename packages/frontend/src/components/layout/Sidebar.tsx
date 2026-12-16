import {
  Activity,
  BookOpen,
  Box,
  ChevronDown,
  ChevronRight,
  ChevronsLeft,
  Clapperboard,
  Database,
  FileText,
  FolderOpen,
  Home,
  Image,
  ListOrdered,
  LayoutGrid,
  Maximize2,
  Menu,
  Music,
  X,
  BarChart3,
  Brain,
  Search,
  Settings,
  Sparkles,
  Zap,
  Wand2,
  Type,
  Thermometer,
  Play,
  Mic,
  Gamepad2,
  Film,
  Rocket,
  Video,
  Monitor,
  Info,
  EyeOff,
  Puzzle,
  Armchair,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

import { useHealthStore } from "../../state/healthStore";
import { useNsfwStore } from "../../state/nsfwStore";
import { useUIStore } from "../../state/uiStore";
import { getVideoEditorUrl } from "../../services/portConfig";
import { preloadRoute } from "../../utils/routePreloader";

interface NavItem {
  path: string;
  label: string;
  icon: React.ReactNode;
  badge?: string;
  keywords?: string;
  external?: boolean;
}

interface NavGroup {
  id: string;
  title: string;
  /** Groups collapsed by default (still one click, but out of the way). */
  collapsedByDefault?: boolean;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    id: "create",
    title: "Create",
    collapsedByDefault: true,
    items: [
      {
        path: "/create/music-video",
        label: "Music Video",
        icon: <Wand2 size={18} />,
        keywords: "wizard song video maker remotion",
      },
      {
        path: "/create/video",
        label: "Video Generation",
        icon: <Clapperboard size={18} />,
        keywords: "video generate motion remotion",
      },
      {
        path: "/create/3d",
        label: "3D Generation",
        icon: <Box size={18} />,
        keywords: "3d model mesh blender unity generate",
      },
      {
        path: "/create/image",
        label: "Image Generation",
        icon: <Image size={18} />,
        keywords: "image picture comfyui generate",
      },
      {
        path: "/create/upscale",
        label: "Upscale",
        icon: <Maximize2 size={18} />,
        keywords: "upscale lanczos comfyui image enlarge 2x 4x",
      },
      {
        path: "/create/typography",
        label: "Kinetic Type",
        icon: <Type size={18} />,
        keywords: "lyrics kinetic typography text remotion",
      },
      {
        path: "/create/music",
        label: "Music Gen",
        icon: <Music size={18} />,
        keywords: "music generation ace-step generate song",
      },
      {
        path: "/create/chiptune",
        label: "Chiptune",
        icon: <Gamepad2 size={18} />,
        keywords: "chiptune chip music tracker nes gameboy c64 synth",
      },
      {
        path: "/create/remix",
        label: "Remix / Mashup",
        icon: <Wand2 size={18} />,
        keywords: "mashup stems remix audio",
      },
      {
        path: "/create/animation",
        label: "Animation Studio",
        icon: <Film size={18} />,
        keywords: "animation studio theatre keyframe remotion hyperframes",
      },
      {
        path: "/voice-live",
        label: "Voice Live",
        icon: <Mic size={18} />,
        keywords: "voice tts speak pocket live",
      },
      {
        path: "/create/character-sheet",
        label: "Character Sheet",
        icon: <LayoutGrid size={18} />,
        keywords: "character sheet turnaround reference lora maya angles",
      },
    ],
  },
  {
    id: "create-extras",
    title: "More Creation Tools",
    collapsedByDefault: true,
    items: [
      {
        path: "/create/unity",
        label: "Unity Control",
        icon: <Gamepad2 size={18} />,
        keywords: "unity editor control remote",
      },
      {
        path: "/create/vst",
        label: "VST Host",
        icon: <Puzzle size={18} />,
        keywords: "vst plugins audio host chain",
      },
      {
        path: "/create/hyperframes",
        label: "HyperFrames",
        icon: <Play size={18} />,
        keywords: "hyperframes animation frames",
      },
    ],
  },
  {
    id: "library",
    title: "Library",
    items: [
      {
        path: "/library",
        label: "Media Library",
        icon: <FolderOpen size={18} />,
        keywords: "library media files audio video image",
      },
      {
        path: "/library/video",
        label: "Video Library",
        icon: <Video size={18} />,
        keywords: "video library movies clips manage",
      },
      {
        path: "/library/audio",
        label: "Audio Library",
        icon: <Music size={18} />,
        keywords: "audio library music tracks manage",
      },
      {
        path: "/library/image",
        label: "Image Library",
        icon: <Image size={18} />,
        keywords: "image library pictures photos covers manage",
      },
      {
        path: "/library/storyboards",
        label: "Storyboards",
        icon: <BookOpen size={18} />,
        keywords: "storyboard plan scenes",
      },
    ],
    collapsedByDefault: true,
  },
  {
    id: "analyze",
    title: "Analyze",
    items: [
      {
        path: "/analyze/audio",
        label: "Audio Analysis",
        icon: <BarChart3 size={18} />,
        keywords: "audio beat bpm analyze",
      },
      {
        path: "/analyze/ai",
        label: "AI Tools",
        icon: <Brain size={18} />,
        keywords: "ai tools models chat",
      },
      {
        path: "/mastering",
        label: "Mastering",
        icon: <Settings size={18} />,
        keywords: "loudness normalize master audio lufs true peak",
      },
    ],
    collapsedByDefault: true,
  },
  {
    id: "render",
    title: "Render",
    items: [
      {
        path: "/render/visualizer",
        label: "Visualizer",
        icon: <Zap size={18} />,
        keywords: "visualizer shader realtime",
      },
      {
        path: "/render/preview",
        label: "Preview",
        icon: <Film size={18} />,
        keywords: "preview clip render output",
      },
      {
        path: "/render/prompts",
        label: "Music Prompts",
        icon: <Mic size={18} />,
        keywords: "music prompts lyrics suno",
      },
    ],
    collapsedByDefault: true,
  },
  {
    id: "admin",
    title: "Admin",
    items: [
      {
        path: "/system/admin",
        label: "Admin Dashboard",
        icon: <Monitor size={18} />,
        keywords: "admin dashboard system test services config overview",
      },
      {
        path: "/system",
        label: "Dashboard",
        icon: <Home size={18} />,
        keywords: "home overview start",
      },
      {
        path: "/system/health",
        label: "Health",
        icon: <Activity size={18} />,
        keywords: "health status diagnostics adapters",
      },
      {
        path: "/system/queue",
        label: "Queue",
        icon: <ListOrdered size={18} />,
        keywords: "queue jobs tasks",
      },
      {
        path: "/system/settings",
        label: "Settings",
        icon: <Settings size={18} />,
        keywords: "settings config preferences",
      },
      {
        path: "/system/data-management",
        label: "Data Management",
        icon: <FileText size={18} />,
        keywords: "data management saved prompts visuals history",
      },
      {
        path: "/system/database",
        label: "Database",
        icon: <Database size={18} />,
        keywords: "database sqlite tables schema vacuum integrity storage",
      },
      {
        path: "/system/gpu",
        label: "GPU",
        icon: <Thermometer size={18} />,
        keywords: "gpu vram cuda temperature",
      },
      {
        path: "/system/log-analytics",
        label: "Log Analytics",
        icon: <BarChart3 size={18} />,
        keywords: "logs analytics charts",
      },
      {
        path: "/system/notifications",
        label: "Notifications",
        icon: <Zap size={18} />,
        keywords: "notifications alerts",
      },
      {
        path: "/system/docs",
        label: "Documentation",
        icon: <FileText size={18} />,
        keywords: "docs documentation help",
      },
      {
        path: "/system/onboarding",
        label: "Quick Start",
        icon: <Rocket size={18} />,
        keywords: "quick start onboarding first clip guided",
      },
      {
        path: "/about",
        label: "About",
        icon: <Info size={18} />,
        keywords: "about goals company version info",
      },
      {
        path: "/office",
        label: "Maya's Office",
        icon: <Info size={18} />,
        keywords: "office config greeting currently featured plate",
      },
      {
        path: "/room",
        label: "The Room",
        icon: <Armchair size={18} />,
        keywords: "room shared space 3d library listening",
      },
    ],
    collapsedByDefault: true,
  },
];

/**
 * The /nsfw destination. Offered only while `show_nsfw` is on — when the gate
 * is off the entry does not exist in the nav at all, so there is nothing to
 * click through to an empty page.
 */
const NSFW_NAV_ITEM: NavItem = {
  path: "/nsfw",
  label: "NSFW",
  icon: <EyeOff size={18} />,
  keywords: "nsfw explicit adult flagged private hidden",
};

function isPathActive(current: string, target: string) {
  if (target === "/") return current === "/";
  // "/system" is a real page (Dashboard) AND the prefix of every admin
  // sibling (/system/admin, /system/health, ...). Prefix-matching it
  // lights Dashboard on every admin page, so it matches exactly only;
  // the siblings carry their own entries. "/library" has the same shape
  // (Media Library plus /library/video, /library/audio, ...).
  if (target === "/system" || target === "/library") return current === target;
  return current === target || current.startsWith(target + "/");
}

function NavEntry({
  item,
  active,
  collapsed,
  onNavigate,
}: {
  item: NavItem;
  active: boolean;
  collapsed: boolean;
  onNavigate: () => void;
}) {
  const className = `nav-item${collapsed ? " collapsed" : ""}${active ? " active" : ""}`;
  const label = collapsed ? item.label : undefined;
  const body = (
    <>
      <span className={`nav-item-icon ${active ? "active" : "inactive"}`}>{item.icon}</span>
      {!collapsed && <span className="nav-item-text">{item.label}</span>}
      {!collapsed && item.badge && (
        <span className={`nav-badge ${active ? "active" : "inactive"}`}>{item.badge}</span>
      )}
      {!collapsed && item.external && (
        <span className="nav-external-hint" aria-hidden>
          ↗
        </span>
      )}
    </>
  );
  if (item.external) {
    return (
      <li>
        <a
          href={item.path}
          target="_blank"
          rel="noopener noreferrer"
          title={label}
          className={className}
          onMouseEnter={() => void preloadRoute(item.path)}
        >
          {body}
        </a>
      </li>
    );
  }
  return (
    <li>
      <NavLink
        to={item.path}
        title={label}
        className={className}
        onClick={onNavigate}
        onMouseEnter={() => void preloadRoute(item.path)}
        // NavLink appends its own "active" class using prefix matching,
        // which would light "/system" (Dashboard) on every admin sibling
        // page even though isPathActive exact-matches it. Keep NavLink's
        // matcher as narrow as isPathActive for the exact-only paths.
        end={item.path === "/" || item.path === "/system" || item.path === "/library"}
      >
        {body}
      </NavLink>
    </li>
  );
}

function SidebarGroup({
  group,
  location,
  collapsed,
  onNavigate,
  forceOpen,
}: {
  group: NavGroup;
  location: ReturnType<typeof useLocation>;
  collapsed: boolean;
  onNavigate: () => void;
  forceOpen: boolean;
}) {
  const groupActive = group.items.some(
    (i) => !i.external && isPathActive(location.pathname, i.path),
  );
  const [userToggled, setUserToggled] = useState<boolean | null>(null);
  // Default: everything visible. Only groups flagged collapsedByDefault
  // (System) start folded; the active group always opens itself.
  const open = forceOpen || (userToggled ?? !group.collapsedByDefault) || groupActive;
  const toggle = () => setUserToggled((v) => !(v ?? !group.collapsedByDefault));

  if (collapsed) {
    // Slim icon rail: no headers, every destination one click away.
    return (
      <div className="nav-section nav-section-rail">
        <ul>
          {group.items.map((item) => (
            <NavEntry
              key={item.path + item.label}
              item={item}
              active={!item.external && isPathActive(location.pathname, item.path)}
              collapsed
              onNavigate={onNavigate}
            />
          ))}
        </ul>
      </div>
    );
  }

  return (
    <div className={`nav-section${groupActive ? " nav-section-active" : ""}`}>
      <button
        onClick={toggle}
        className="nav-section-title nav-section-toggle w-full flex items-center justify-between hover:text-white transition-colors"
        aria-expanded={open}
        aria-controls={`nav-group-${group.id}`}
        title={open ? `Collapse ${group.title}` : `Expand ${group.title}`}
      >
        <span>{group.title}</span>
        <span className="nav-section-toggle-icon">
          {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        </span>
      </button>
      {open && (
        <ul id={`nav-group-${group.id}`}>
          {group.items.map((item) => (
            <NavEntry
              key={item.path + item.label}
              item={item}
              active={!item.external && isPathActive(location.pathname, item.path)}
              collapsed={false}
              onNavigate={onNavigate}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

export function Sidebar() {
  const location = useLocation();
  const { overall, adapters, isLoading, fetchHealth } = useHealthStore();
  const { focusMode } = useUIStore();
  // Visibility gate: drives whether the NSFW destination is offered at all.
  const showNsfw = useNsfwStore((s) => s.showNsfw);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const [filter, setFilter] = useState("");
  const searchRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    void fetchHealth();
  }, [fetchHealth]);

  useEffect(() => {
    // Single source of truth for the mobile drawer breakpoint — must match
    // the `@media (max-width: 900px)` rules in sidebar.css. Width-only: an
    // aspect-ratio check here would disagree with CSS on tall/narrow desktop
    // windows and hide the sidebar with no visible hamburger to reopen it.
    const mq = window.matchMedia("(max-width: 900px)");
    const check = () => {
      const mobile = mq.matches;
      setIsMobile(mobile);
      if (mobile) setCollapsed(false);
    };
    check();
    mq.addEventListener("change", check);
    return () => mq.removeEventListener("change", check);
  }, []);

  useEffect(() => {
    if (isMobile) setMobileOpen(false);
  }, [location.pathname, isMobile]);

  // Bring the active destination into view: the Create group alone can
  // exceed the nav's scroll height on short viewports, leaving the
  // current page clipped at the bottom edge.
  useEffect(() => {
    const nav = document.querySelector<HTMLElement>(".sidebar-nav");
    const active = nav?.querySelector<HTMLElement>(".nav-item.active");
    if (nav && active) {
      nav.scrollTo({ top: active.offsetTop - nav.clientHeight / 2 });
    }
  }, [location.pathname]);

  const [systemFooterOpen, setSystemFooterOpen] = useState(false);

  const getOverallStatus = (): "online" | "offline" | "unknown" => {
    if (isLoading && Object.keys(adapters).length === 0) return "unknown";
    switch (overall) {
      case "healthy":
        return "online";
      case "degraded":
        return "online";
      case "unhealthy":
        return "offline";
      default:
        return "unknown";
    }
  };
  const getStatusLabel = (): string => {
    const status = getOverallStatus();
    if (isLoading && Object.keys(adapters).length === 0) return "Checking...";
    switch (status) {
      case "online":
        return overall === "degraded" ? "Degraded" : "Online";
      case "offline":
        return "Offline";
      case "unknown": {
        throw new Error('Not implemented yet: "unknown" case');
      }
      default:
        return "Unknown";
    }
  };

  const formatAdapterName = (key: string, fallbackName: string | undefined): string => {
    if (fallbackName) return fallbackName;
    // Handle known proper nouns
    const properNouns: Record<string, string> = { comfyui: "ComfyUI", ollama: "Ollama" };
    if (properNouns[key]) return properNouns[key];
    return key.replace(/_/g, " ").replace(/\b\w/g, (l) => l.toUpperCase());
  };

  const adapterList = Object.entries(adapters).map(([key, adapter]) => ({
    name: formatAdapterName(key, adapter.name),
    status: adapter.status,
  }));
  const hasBackend = adapterList.some((a) => a.name.toLowerCase() === "backend");
  if (!hasBackend) {
    const backendStatus =
      isLoading && Object.keys(adapters).length === 0
        ? "unknown"
        : overall !== "unhealthy"
          ? ("online" as const)
          : ("offline" as const);
    adapterList.unshift({ name: "Backend", status: backendStatus });
  }
  const overallStatus = getOverallStatus();
  // Keep "degraded" distinct (amber) instead of letting it collapse into "online".
  const dotStatus = overall === "degraded" ? "degraded" : overallStatus;
  const showText = !collapsed || isMobile;
  const rail = collapsed && !isMobile;
  const closeMobile = () => setMobileOpen(false);

  // "/" keyboard shortcut focuses the nav filter (unless typing elsewhere).
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      const typing =
        !!el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable);
      if (e.key === "/" && !typing && !rail) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [rail]);

  const q = filter.trim().toLowerCase();
  // Remotion Studio URL is dynamic (ports.json) so it can't be a static const.
  const remotionItem: NavItem = useMemo(
    () => ({
      path: getVideoEditorUrl(),
      label: "Remotion Studio",
      icon: <Clapperboard size={18} />,
      keywords: "remotion studio editor render external",
      external: true,
    }),
    [],
  );
  const visibleGroups = useMemo(() => {
    const withExternal = NAV_GROUPS.map((g) => {
      if (g.id === "create") return { ...g, items: [...g.items, remotionItem] };
      // The NSFW destination is appended to Library only while the owner has
      // enabled it; with the gate off the nav has no entry for it.
      if (g.id === "library" && showNsfw) return { ...g, items: [...g.items, NSFW_NAV_ITEM] };
      return g;
    });
    if (!q) return withExternal;
    const terms = q.split(/\s+/).filter(Boolean);
    const matches = (i: NavItem) => {
      const hay = `${i.label} ${i.keywords ?? ""}`.toLowerCase();
      return terms.every((t) => hay.includes(t));
    };
    return withExternal
      .map((g) => ({ ...g, items: g.items.filter(matches) }))
      .filter((g) => g.items.length > 0);
  }, [q, remotionItem, showNsfw]);

  return (
    <>
      {isMobile && (
        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          aria-label="Toggle navigation"
          className="sidebar-hamburger"
        >
          {mobileOpen ? <X size={16} /> : <Menu size={16} />}
        </button>
      )}

      {/* Backdrop for mobile drawer */}
      {isMobile && mobileOpen && (
        <div
          className="sidebar-backdrop"
          role="button"
          tabIndex={0}
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") setMobileOpen(false);
          }}
        />
      )}

      <aside
        aria-hidden={isMobile && !mobileOpen}
        className={`sidebar-container ${collapsed && !isMobile ? "collapsed" : "expanded"} ${isMobile ? "sidebar-mobile" : ""} ${isMobile && mobileOpen ? "open" : ""} ${focusMode ? "focus-mode-hidden" : ""}`}
      >
        {/* Brand header */}
        <div className="sidebar-header">
          <div className="sidebar-header-inner">
            <Link
              to="/system"
              className={`sidebar-brand${collapsed && !isMobile ? " sidebar-brand-centered" : ""}`}
              title="Native Media AI Studio — home"
            >
              <span className="sidebar-logo" aria-hidden>
                <img
                  src="/brand/logo-signal-mark-gradient.png"
                  alt=""
                  className="sidebar-logo-img"
                />
              </span>
              {showText && (
                <span className="sidebar-brand-text">
                  <span className="sidebar-title">Native Media AI Studio</span>
                </span>
              )}
            </Link>
            {!isMobile && (
              <button
                onClick={() => setCollapsed(!collapsed)}
                className="sidebar-toggle"
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              >
                {collapsed ? <Menu size={12} /> : <ChevronsLeft size={12} />}
              </button>
            )}
            {isMobile && (
              <button
                onClick={() => setMobileOpen(false)}
                className="sidebar-toggle"
                aria-label="Close navigation"
              >
                <X size={14} />
              </button>
            )}
          </div>
          {showText && (
            <Link to="/create/music-video" className="sidebar-cta">
              <Sparkles size={14} /> New Music Video
            </Link>
          )}
        </div>

        {/* Navigation — all groups visible; only System starts folded. */}
        <nav className="sidebar-nav" aria-label="Primary">
          {showText && (
            <div className="sidebar-search">
              <Search size={14} className="sidebar-search-icon" aria-hidden />
              <input
                ref={searchRef}
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") setFilter("");
                }}
                placeholder="Filter…  ( / )"
                aria-label="Filter navigation"
                className="sidebar-search-input"
                autoComplete="off"
                spellCheck={false}
              />
              {filter && (
                <button
                  onClick={() => setFilter("")}
                  className="sidebar-search-clear"
                  aria-label="Clear filter"
                >
                  <X size={12} />
                </button>
              )}
            </div>
          )}
          {visibleGroups.map((group) => (
            <SidebarGroup
              key={group.id}
              group={group}
              location={location}
              collapsed={rail}
              onNavigate={closeMobile}
              forceOpen={q.length > 0}
            />
          ))}
          {visibleGroups.length === 0 && (
            <p className="sidebar-no-results">No matches for “{filter.trim()}”.</p>
          )}
        </nav>

        {/* Health / System */}
        <div className="sidebar-footer">
          {showText ? (
            <>
              <button
                onClick={() => setSystemFooterOpen((v) => !v)}
                className="sidebar-footer-toggle"
                aria-expanded={systemFooterOpen}
                aria-label="Toggle system status"
              >
                <span className="health-label">System</span>
                <span className="sidebar-footer-toggle-indicator">
                  <span
                    className={`system-status-indicator ${dotStatus}`}
                    title={`System status: ${getStatusLabel()}`}
                  />
                  {systemFooterOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                </span>
              </button>
              {systemFooterOpen && (
                <>
                  <div className="system-status-summary">
                    <div className={`system-status-indicator ${dotStatus}`} />
                    <div className="system-status-text">
                      <div className={`system-status-label ${dotStatus}`}>{getStatusLabel()}</div>
                      <div className="system-status-count">
                        {adapterList.length} adapter{adapterList.length === 1 ? "" : "s"}
                      </div>
                    </div>
                  </div>
                  <div className="adapter-list">
                    {adapterList.map((adapter) => (
                      <div key={adapter.name} className="adapter-item">
                        <div className="adapter-name">
                          <span className={`adapter-status-dot ${adapter.status}`} />
                          <span className="adapter-name-text">{adapter.name}</span>
                        </div>
                        <span className={`adapter-status-text ${adapter.status}`}>
                          {adapter.status}
                        </span>
                      </div>
                    ))}
                  </div>
                  <Link to="/system/health" className="sidebar-diagnostics-link">
                    <Activity size={14} />
                    <span>View Diagnostics</span>
                  </Link>
                </>
              )}
            </>
          ) : (
            <div className="sidebar-footer-collapsed">
              <div className={`system-status-indicator ${dotStatus}`} title={getStatusLabel()} />
              <Link to="/health" className="sidebar-footer-collapsed-inner">
                <Activity size={14} />
              </Link>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
