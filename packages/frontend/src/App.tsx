import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ErrorBoundary, PageLoader } from "./components/common";
import { DebugPanel } from "./components/debug/DebugPanel";
import { Layout } from "./components/layout/Layout";
import { FirstRunGate } from "./features/onboarding/FirstRunGate";
import { CallSessionProvider } from "./features/voice-call/CallSessionContext";
import { CallDock } from "./features/voice-call/CallDock";
import { NotFound } from "./features/not-found/NotFound";
import { registerRouteLoader } from "./utils/routePreloader";
import { OfficePage } from "./features/office/OfficePage";

// Helper for lazy loading modules with named exports.
// Retries once on transient network/HMR failures. A rejected import promise is
// permanently rejected, so retries must call the dynamic-import factory again.
const loadNamedModule = async (
  loadModule: () => Promise<Record<string, unknown>>,
  name: string,
  retries = 1,
): Promise<{ default: unknown }> => {
  try {
    const module = await loadModule();
    return { default: module[name] };
  } catch (error) {
    if (retries <= 0) throw error;
    await new Promise((resolve) => setTimeout(resolve, 150));
    return loadNamedModule(loadModule, name, retries - 1);
  }
};

const lazyNamed = (loadModule: () => Promise<Record<string, unknown>>, name: string) =>
  lazy(async () =>
    loadNamedModule(loadModule, name).then((module) => ({
      default: module.default as React.LazyExoticComponent<React.ComponentType<unknown>>,
    })),
  );

// Heavy pages loaded on-demand
const Dashboard = lazyNamed(async () => import("./features/dashboard/Dashboard"), "Dashboard");
const Queue = lazyNamed(async () => import("./features/queue/Queue"), "Queue");
const Settings = lazyNamed(async () => import("./features/settings/Settings"), "Settings");
const AdminDashboard = lazyNamed(
  async () => import("./features/admin/AdminDashboard"),
  "AdminDashboard",
);
const MasteringPage = lazyNamed(
  async () => import("./features/mastering/MasteringPage"),
  "MasteringPage",
);
const HealthPage = lazyNamed(async () => import("./features/health/HealthPage"), "HealthPage");
const DataManagementPage = lazyNamed(
  async () => import("./features/data-management/DataManagementPage"),
  "DataManagementPage",
);
const DatabasePage = lazyNamed(
  async () => import("./features/database/DatabasePage"),
  "DatabasePage",
);
const ImageGeneration = lazyNamed(
  async () => import("./features/image-generation/ImageGeneration"),
  "ImageGeneration",
);
const ImageProcessingPage = lazyNamed(
  async () => import("./features/image-processing/ImageProcessingPage"),
  "ImageProcessingPage",
);
const UpscalePage = lazyNamed(async () => import("./features/upscale/UpscalePage"), "UpscalePage");
const MediaLibrary = lazyNamed(
  async () => import("./features/media-library/MediaLibrary"),
  "MediaLibrary",
);
const VideoLibrary = lazyNamed(
  async () => import("./features/media-library/VideoLibrary"),
  "VideoLibrary",
);
const AudioLibrary = lazyNamed(
  async () => import("./features/media-library/AudioLibrary"),
  "AudioLibrary",
);
const ImageLibrary = lazyNamed(
  async () => import("./features/media-library/ImageLibrary"),
  "ImageLibrary",
);
const MusicVideoWizard = lazyNamed(
  async () => import("./features/music-video/MusicVideoWizard"),
  "MusicVideoWizard",
);
const ThreeJSStudio = lazyNamed(
  async () => import("./features/three-js-studio/ThreeJSStudio"),
  "ThreeJSStudio",
);
const Visualizer = lazyNamed(async () => import("./features/visualizer/Visualizer"), "Visualizer");
const AudioAnalysisPage = lazyNamed(
  async () => import("./features/audio-analysis/AudioAnalysisPage"),
  "AudioAnalysisPage",
);
const AIToolsPage = lazyNamed(async () => import("./features/ai-tools/AIToolsPage"), "AIToolsPage");
const ModelsView = lazyNamed(async () => import("./features/ai-tools/ModelsView"), "ModelsView");
const AgentChat = lazyNamed(async () => import("./features/agent-chat/AgentChat"), "AgentChat");
const SubAgentChat = lazyNamed(
  async () => import("./features/sub-agent/SubAgentChat"),
  "SubAgentChat",
);
const VideoGenerationPage = lazyNamed(
  async () => import("./features/video-generation/VideoGenerationPage"),
  "VideoGenerationPage",
);
const DocsPage = lazyNamed(async () => import("./features/docs/DocsPage"), "DocsPage");
const StoryboardPage = lazyNamed(
  async () => import("./features/storyboards/StoryboardPage"),
  "StoryboardPage",
);
const KineticTypographyPage = lazyNamed(
  async () => import("./features/kinetic-typography/KineticTypographyPage"),
  "KineticTypographyPage",
);
const Preview = lazyNamed(async () => import("./features/preview/Preview"), "Preview");
const GpuMonitorPage = lazyNamed(
  async () => import("./features/gpu/GpuMonitorPage"),
  "GpuMonitorPage",
);
const LogAnalyticsPage = lazyNamed(
  async () => import("./features/log-analytics/LogAnalytics"),
  "LogAnalytics",
);
const HyperFramesPage = lazyNamed(
  async () => import("./features/hyperframes/HyperFramesPage"),
  "HyperFramesPage",
);
const MusicPromptsWorkbench = lazyNamed(
  async () => import("./features/music-prompts/MusicPromptsWorkbench"),
  "MusicPromptsWorkbench",
);
const MusicGenPage = lazyNamed(
  async () => import("./features/music-gen/MusicGenPage"),
  "MusicGenPage",
);
const ChiptunePage = lazyNamed(
  async () => import("./features/chiptune/ChiptunePage"),
  "ChiptunePage",
);
const RemixPage = lazyNamed(async () => import("./features/remix/RemixPage"), "RemixPage");
const UnityControlPage = lazyNamed(
  async () => import("./features/unity-control/UnityControlPage"),
  "UnityControlPage",
);
const NotificationsPage = lazyNamed(
  async () => import("./features/notifications/NotificationsPage"),
  "NotificationsPage",
);
const AnimationStudio = lazyNamed(
  async () => import("./features/animation-studio/AnimationStudio"),
  "AnimationStudio",
);
const OnboardingPage = lazyNamed(
  async () => import("./features/onboarding/OnboardingPage"),
  "OnboardingPage",
);
const AboutPage = lazyNamed(async () => import("./features/about/AboutPage"), "AboutPage");
const NsfwLibrary = lazyNamed(
  async () => import("./features/media-library/NsfwLibrary"),
  "NsfwLibrary",
);
const VoiceLivePage = lazyNamed(
  async () => import("./features/voice-live/VoiceLivePage"),
  "VoiceLivePage",
);
const CharacterSheetPage = lazyNamed(
  async () => import("./features/character-sheet/CharacterSheetPage"),
  "CharacterSheetPage",
);
const VSTPage = lazyNamed(async () => import("./features/vst/VSTPage"), "VSTPage");
const RoomPage = lazyNamed(async () => import("./features/room/RoomPage"), "RoomPage");

// Register all lazy routes for preloading on hover
registerRouteLoader(
  "/create/music-video",
  async () => import("./features/music-video/MusicVideoWizard"),
);
registerRouteLoader(
  "/create/video",
  async () => import("./features/video-generation/VideoGenerationPage"),
);
registerRouteLoader("/create/3d", async () => import("./features/three-js-studio/ThreeJSStudio"));
registerRouteLoader(
  "/create/image",
  async () => import("./features/image-generation/ImageGeneration"),
);
registerRouteLoader(
  "/create/typography",
  async () => import("./features/kinetic-typography/KineticTypographyPage"),
);
registerRouteLoader("/create/music", async () => import("./features/music-gen/MusicGenPage"));
registerRouteLoader("/create/chiptune", async () => import("./features/chiptune/ChiptunePage"));
registerRouteLoader("/create/remix", async () => import("./features/remix/RemixPage"));
registerRouteLoader(
  "/create/animation",
  async () => import("./features/animation-studio/AnimationStudio"),
);
registerRouteLoader(
  "/create/unity",
  async () => import("./features/unity-control/UnityControlPage"),
);
registerRouteLoader(
  "/create/hyperframes",
  async () => import("./features/hyperframes/HyperFramesPage"),
);
registerRouteLoader("/create/vst", async () => import("./features/vst/VSTPage"));
registerRouteLoader("/library", async () => import("./features/media-library/MediaLibrary"));
registerRouteLoader("/nsfw", async () => import("./features/media-library/NsfwLibrary"));
registerRouteLoader("/voice-live", async () => import("./features/voice-live/VoiceLivePage"));
registerRouteLoader(
  "/create/character-sheet",
  async () => import("./features/character-sheet/CharacterSheetPage"),
);
registerRouteLoader("/library/video", async () => import("./features/media-library/VideoLibrary"));
registerRouteLoader("/library/audio", async () => import("./features/media-library/AudioLibrary"));
registerRouteLoader("/library/image", async () => import("./features/media-library/ImageLibrary"));
registerRouteLoader(
  "/library/storyboards",
  async () => import("./features/storyboards/StoryboardPage"),
);
registerRouteLoader("/mastering", async () => import("./features/mastering/MasteringPage"));
registerRouteLoader(
  "/analyze/audio",
  async () => import("./features/audio-analysis/AudioAnalysisPage"),
);
registerRouteLoader("/analyze/ai", async () => import("./features/ai-tools/AIToolsPage"));
registerRouteLoader(
  "/analyze/ai/models",
  async () => import("./features/ai-tools/ModelsView"),
);
registerRouteLoader("/analyze/agent-chat", async () => import("./features/agent-chat/AgentChat"));
registerRouteLoader("/render/visualizer", async () => import("./features/visualizer/Visualizer"));
registerRouteLoader("/render/preview", async () => import("./features/preview/Preview"));
registerRouteLoader(
  "/render/prompts",
  async () => import("./features/music-prompts/MusicPromptsWorkbench"),
);
registerRouteLoader("/system", async () => import("./features/dashboard/Dashboard"));
registerRouteLoader("/system/queue", async () => import("./features/queue/Queue"));
registerRouteLoader("/system/settings", async () => import("./features/settings/Settings"));
registerRouteLoader("/system/health", async () => import("./features/health/HealthPage"));
registerRouteLoader(
  "/system/data-management",
  async () => import("./features/data-management/DataManagementPage"),
);
registerRouteLoader("/system/database", async () => import("./features/database/DatabasePage"));
registerRouteLoader("/system/gpu", async () => import("./features/gpu/GpuMonitorPage"));
registerRouteLoader(
  "/system/log-analytics",
  async () => import("./features/log-analytics/LogAnalytics"),
);
registerRouteLoader(
  "/system/notifications",
  async () => import("./features/notifications/NotificationsPage"),
);
registerRouteLoader("/system/docs", async () => import("./features/docs/DocsPage"));
registerRouteLoader(
  "/system/onboarding",
  async () => import("./features/onboarding/OnboardingPage"),
);
registerRouteLoader("/room", async () => import("./features/room/RoomPage"));

const withErrorBoundary = (element: React.ReactNode) => <ErrorBoundary>{element}</ErrorBoundary>;

const ROUTE_TITLES: Record<string, string> = {
  // "/" redirects to /system; carry its title so the tab never flashes
  // "Not Found" during the redirect (T-PLT-126).
  "/": "Dashboard",
  "/system": "Dashboard",
  "/system/onboarding": "Quick Start",
  "/system/queue": "Queue",
  "/system/settings": "Settings",
  "/system/health": "Health",
  "/system/admin": "Admin Dashboard",
  "/system/data-management": "Data Management",
  "/system/database": "Database",
  "/system/log-analytics": "Log Analytics",
  "/system/gpu": "GPU Monitor",
  "/system/notifications": "Notifications",
  "/system/docs": "Documentation",
  "/create/music-video": "Music Video Wizard",
  "/create/3d": "Three.js Studio",
  "/create/video": "Video Generation",
  "/create/image": "Image Generation",
  "/create/image-processing": "Image Processing",
  "/create/upscale": "Upscale",
  "/create/typography": "Kinetic Typography",
  "/create/music": "Music Gen",
  "/create/chiptune": "Chiptune",
  "/create/remix": "Remix / Mashup",
  "/create/animation": "Animation Studio",
  "/create/unity": "Unity Control",
  "/create/hyperframes": "HyperFrames",
  "/create/vst": "VST Host",
  "/library": "Media Library",
  "/library/video": "Video Library",
  "/library/audio": "Audio Library",
  "/library/image": "Image Library",
  "/library/storyboards": "Storyboards",
  "/nsfw": "NSFW",
  "/voice-live": "Voice Live",
  "/create/character-sheet": "Character Sheet",
  "/analyze/audio": "Audio Analysis",
  "/analyze/ai": "AI Tools",
  "/analyze/agent": "Local Sub-Agent",
  "/analyze/agent-chat": "Agent Chat",
  "/mastering": "Mastering",
  "/render/visualizer": "Visualizer",
  "/render/preview": "Preview",
  "/render/prompts": "Music Prompts",
  "/about": "About",
  "/office": "Maya's Office",
  "/room": "The Room",
};

function RouteTitle() {
  const { pathname } = useLocation();
  const pageTitle =
    ROUTE_TITLES[pathname] ?? (pathname.startsWith("/preview/") ? "Preview" : "Not Found");
  useEffect(() => {
    document.title = `${pageTitle} — Native Media AI Studio`;
  }, [pageTitle]);
  return null;
}

function App() {
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && e.key === "D") {
        e.preventDefault();
        window.dispatchEvent(new CustomEvent("debug-panel-toggle"));
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  return (
    <>
      <BrowserRouter>
        <RouteTitle />
        <CallSessionProvider>
        <Layout>
          <Suspense fallback={<PageLoader />}>
            <Routes>
              {/* System — dashboard root */}
              <Route
                path="/system"
                element={withErrorBoundary(
                  <FirstRunGate>
                    <Dashboard />
                  </FirstRunGate>,
                )}
              />
              <Route path="/system/onboarding" element={withErrorBoundary(<OnboardingPage />)} />
              <Route path="/system/queue" element={withErrorBoundary(<Queue />)} />
              <Route path="/system/settings" element={withErrorBoundary(<Settings />)} />
              <Route path="/system/health" element={withErrorBoundary(<HealthPage />)} />
              <Route path="/system/admin" element={withErrorBoundary(<AdminDashboard />)} />
              <Route
                path="/system/data-management"
                element={withErrorBoundary(<DataManagementPage />)}
              />
              <Route path="/system/database" element={withErrorBoundary(<DatabasePage />)} />
              <Route
                path="/system/log-analytics"
                element={withErrorBoundary(<LogAnalyticsPage />)}
              />
              <Route path="/system/gpu" element={withErrorBoundary(<GpuMonitorPage />)} />
              <Route
                path="/system/notifications"
                element={withErrorBoundary(<NotificationsPage />)}
              />
              <Route path="/system/docs" element={withErrorBoundary(<DocsPage />)} />

              {/* About */}
              <Route path="/about" element={withErrorBoundary(<AboutPage />)} />

              {/* Office */}
              <Route path="/office" element={withErrorBoundary(<OfficePage />)} />

              {/* The Room — shared persistent space */}
              <Route path="/room" element={withErrorBoundary(<RoomPage />)} />

              {/* Create */}
              <Route path="/create/music-video" element={withErrorBoundary(<MusicVideoWizard />)} />
              <Route path="/create/3d" element={withErrorBoundary(<ThreeJSStudio />)} />
              <Route path="/create/video" element={withErrorBoundary(<VideoGenerationPage />)} />
              <Route path="/create/image" element={withErrorBoundary(<ImageGeneration />)} />
              <Route
                path="/create/image-processing"
                element={withErrorBoundary(<ImageProcessingPage />)}
              />
              <Route path="/create/upscale" element={withErrorBoundary(<UpscalePage />)} />
              <Route
                path="/create/typography"
                element={withErrorBoundary(<KineticTypographyPage />)}
              />
              <Route path="/create/music" element={withErrorBoundary(<MusicGenPage />)} />
              <Route path="/create/chiptune" element={withErrorBoundary(<ChiptunePage />)} />
              <Route path="/create/remix" element={withErrorBoundary(<RemixPage />)} />
              <Route path="/create/animation" element={withErrorBoundary(<AnimationStudio />)} />
              <Route path="/create/unity" element={withErrorBoundary(<UnityControlPage />)} />
              <Route path="/create/hyperframes" element={withErrorBoundary(<HyperFramesPage />)} />
              <Route path="/create/vst" element={withErrorBoundary(<VSTPage />)} />
              <Route path="/voice-live" element={withErrorBoundary(<VoiceLivePage />)} />
              <Route
                path="/create/character-sheet"
                element={withErrorBoundary(<CharacterSheetPage />)}
              />

              {/* Library */}
              <Route path="/library" element={withErrorBoundary(<MediaLibrary />)} />
              <Route path="/library/video" element={withErrorBoundary(<VideoLibrary />)} />
              <Route path="/library/audio" element={withErrorBoundary(<AudioLibrary />)} />
              <Route path="/library/image" element={withErrorBoundary(<ImageLibrary />)} />
              <Route path="/library/storyboards" element={withErrorBoundary(<StoryboardPage />)} />

              {/* Gated NSFW section. The route exists regardless of the
                  setting; the page itself renders the standard empty state
                  while show_nsfw is off, and the server returns no items. */}
              <Route path="/nsfw" element={withErrorBoundary(<NsfwLibrary />)} />

              {/* Analyze */}
              <Route path="/mastering" element={withErrorBoundary(<MasteringPage />)} />
              <Route path="/analyze/audio" element={withErrorBoundary(<AudioAnalysisPage />)} />
              <Route path="/analyze/ai" element={withErrorBoundary(<AIToolsPage />)} />
              <Route
                path="/analyze/ai/models"
                element={withErrorBoundary(<ModelsView />)}
              />
              <Route path="/analyze/agent-chat" element={withErrorBoundary(<AgentChat />)} />
              <Route path="/analyze/agent" element={withErrorBoundary(<SubAgentChat />)} />

              {/* Render */}
              <Route path="/render/visualizer" element={withErrorBoundary(<Visualizer />)} />
              <Route path="/render/preview" element={withErrorBoundary(<Preview />)} />
              <Route path="/render/preview/:clipId" element={withErrorBoundary(<Preview />)} />
              <Route
                path="/render/prompts"
                element={withErrorBoundary(<MusicPromptsWorkbench />)}
              />

              {/* Root redirect */}
              <Route path="/" element={<Navigate to="/system" replace />} />

              {/* Backward-compatible redirects (old → new) */}
              <Route path="/onboarding" element={<Navigate to="/system/onboarding" replace />} />
              <Route path="/queue" element={<Navigate to="/system/queue" replace />} />
              <Route
                path="/music-video-wizard"
                element={<Navigate to="/create/music-video" replace />}
              />
              <Route path="/three-js-studio" element={<Navigate to="/create/3d" replace />} />
              <Route path="/audio-analysis" element={<Navigate to="/analyze/audio" replace />} />
              <Route path="/video-generation" element={<Navigate to="/create/video" replace />} />
              <Route path="/generate-3d" element={<Navigate to="/create/3d" replace />} />
              <Route path="/ai-tools" element={<Navigate to="/analyze/ai" replace />} />
              <Route path="/ollama-chat" element={<Navigate to="/analyze/ai" replace />} />
              <Route path="/analyze/chat" element={<Navigate to="/analyze/ai" replace />} />
              <Route path="/docs" element={<Navigate to="/system/docs" replace />} />
              <Route path="/storyboards" element={<Navigate to="/library/storyboards" replace />} />
              <Route path="/image-generation" element={<Navigate to="/create/image" replace />} />
              <Route path="/visualizer" element={<Navigate to="/render/visualizer" replace />} />
              <Route path="/hyperframes" element={<Navigate to="/create/hyperframes" replace />} />
              <Route path="/music-prompts" element={<Navigate to="/render/prompts" replace />} />
              <Route path="/music-gen" element={<Navigate to="/create/music" replace />} />
              <Route path="/settings" element={<Navigate to="/system/settings" replace />} />
              <Route path="/logs" element={<Navigate to="/system/log-analytics" replace />} />
              <Route
                path="/log-analytics"
                element={<Navigate to="/system/log-analytics" replace />}
              />
              <Route path="/health" element={<Navigate to="/system/health" replace />} />
              <Route
                path="/data-management"
                element={<Navigate to="/system/data-management" replace />}
              />
              <Route path="/database" element={<Navigate to="/system/database" replace />} />
              <Route
                path="/kinetic-typography"
                element={<Navigate to="/create/typography" replace />}
              />
              <Route path="/gpu" element={<Navigate to="/system/gpu" replace />} />
              <Route path="/unity" element={<Navigate to="/create/unity" replace />} />
              <Route path="/preview" element={<Navigate to="/render/preview" replace />} />
              <Route
                path="/notifications"
                element={<Navigate to="/system/notifications" replace />}
              />
              <Route
                path="/animation-studio"
                element={<Navigate to="/create/animation" replace />}
              />

              {/* Redirects for removed/merged routes */}
              <Route path="/music-video" element={<Navigate to="/create/music-video" replace />} />
              <Route path="/studio-3d" element={<Navigate to="/create/3d" replace />} />
              <Route path="/video-editor" element={<Navigate to="/create/video" replace />} />
              <Route path="/diagnostics" element={<Navigate to="/system/health" replace />} />
              <Route path="/media-library" element={<Navigate to="/library" replace />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
          <CallDock />
        </Layout>
        </CallSessionProvider>
      </BrowserRouter>
      <DebugPanel />
    </>
  );
}

export default App;
