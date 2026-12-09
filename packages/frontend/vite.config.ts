import { defineConfig, loadEnv } from "vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import rolldownBabel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import path from "path";
import fs from "fs";
import { fileURLToPath } from "url";
import { visualizer } from "rollup-plugin-visualizer";

// Derive __dirname for ES modules
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

interface PortConfig {
  backend_url: string;
  backend_port: number;
  frontend_port: number;
  frontend_host?: string;
  ws_port: number;
  events_url?: string;
  sse_url?: string;
}

/**
 * Shared proxy targets used by both `server` and `preview`.
 * Kept in one place so a backend URL change only needs one edit.
 */
const PROXY_TARGETS = {
  // ws:true so /api/voice/live (duplex voice WebSocket) upgrades through the
  // dev proxy; plain HTTP /api calls are unaffected.
  "/api": { target: "", changeOrigin: true, ws: true, xfwd: true },
  "/output": { target: "", changeOrigin: true, xfwd: true },
  "/ws": { target: "", changeOrigin: true, ws: true, xfwd: true },
} as const;

/**
 * Tailnet hosts from config/local.json (machine-local, gitignored) so no
 * tailnet IP/hostname is ever committed. On a fresh clone the file is
 * absent and this contributes nothing. Shape: config/local.example.json.
 */
function loadTailnetHosts(): string[] {
  try {
    const localPath = path.resolve(__dirname, "../../config/local.json");
    if (!fs.existsSync(localPath)) return [];
    const cfg = JSON.parse(fs.readFileSync(localPath, "utf-8"));
    const tailnet = cfg?.tailscale ?? {};
    const hosts: string[] = [];
    if (typeof tailnet.hostname === "string" && tailnet.hostname) {
      hosts.push(tailnet.hostname);
      const suffix = tailnet.hostname.split(".").slice(1).join(".");
      if (suffix) hosts.push("." + suffix);
    }
    if (typeof tailnet.ipv4 === "string" && tailnet.ipv4) hosts.push(tailnet.ipv4);
    return hosts;
  } catch {
    return [];
  }
}

// Hosts allowed to reach the dev/preview server. Public tunnel provider
// hostnames (randomized per start) are suffix-matched.
const ALLOWED_HOSTS = [
  "localhost",
  ".localhost",
  ".loca.lt",
  ".ngrok-free.app",
  ".ngrok-free.dev",
  ".ngrok.app",
  ".ngrok.io",
  ".trycloudflare.com",
  ".serveo.net",
  // Tailnet (Tailscale) -- lets remote agents on the owner's tailnet reach
  // the dev server WITHOUT exposing it to the public internet. Access is
  // still gated by Tailscale ACLs + no Funnel; this only stops Vite from
  // rejecting the tailnet Host header with 403. Keep in sync with backend
  // TrustedHostMiddleware (app/main.py), which reads the same local.json.
  ...loadTailnetHosts(),
];
function getPortConfig(mode: string): PortConfig {
  const env = loadEnv(mode, process.cwd(), "VITE_");

  const publicBackend = (env.VITE_PUBLIC_BACKEND_URL || "").trim();
  const publicFrontend = (env.VITE_PUBLIC_FRONTEND_URL || "").trim();

  const configPath = path.resolve(__dirname, "../../config/ports.json");
  let config: PortConfig = {
    backend_url: publicBackend || env.VITE_BACKEND_URL || "http://127.0.0.1:8000",
    backend_port: parseInt(env.VITE_BACKEND_PORT || "8000", 10),
    frontend_port: publicFrontend ? parseInt(publicFrontend.split(":")[2] || "5173", 10) : parseInt(env.VITE_FRONTEND_PORT || "5173", 10),
    frontend_host: "127.0.0.1",
    ws_port: parseInt(env.VITE_WS_PORT || "8000", 10),
  };

  try {
    if (fs.existsSync(configPath)) {
      const fileConfig = JSON.parse(fs.readFileSync(configPath, "utf-8"));
      // Only override from file if we are NOT in tunnel mode.
      if (!publicBackend) {
        config = {
          backend_url: fileConfig.backend_url || config.backend_url,
          backend_port: fileConfig.backend_port || config.backend_port,
          frontend_port: fileConfig.frontend_port || config.frontend_port,
          frontend_host: fileConfig.frontend_host || config.frontend_host,
          ws_port: fileConfig.ws_port || config.ws_port,
        };
      }
    }
  } catch (e) {
    console.warn("[Vite] Failed to load config/ports.json, using defaults/env vars:", e);
  }

  return config;
}

/**
 * Files to warm up on dev server startup to prevent transform waterfalls.
 * Run `vite --debug transform` to identify slow transforms.
 */
const WARMUP_CLIENT_FILES = [
  "./src/main.tsx",
  "./src/App.tsx",
  "./src/components/layout/Sidebar.tsx",
  "./src/features/vst/VSTPage.tsx",
  "./src/features/vst/components/VSTPluginCard.tsx",
  "./src/features/vst/components/VSTChainBuilder.tsx",
  "./src/styles/designSystem.ts",
  "./src/styles/globals.css",
];

const WARMUP_SSR_FILES: string[] = [];

export default defineConfig(({ mode }) => {
  const portConfig = getPortConfig(mode);
  const backendUrl = portConfig.backend_url;
  const backendUrlWithProtocol = backendUrl.startsWith("http") ? backendUrl : `http://${backendUrl}`;
  const backendTarget = new URL(backendUrlWithProtocol);
  const proxyTarget = backendTarget.origin;
  const isProd = mode === "production";
  const isAnalyze = mode === "analyze";

  // Apply proxyTarget after we know the backend URL.
  const proxy = {
    "/api": { ...PROXY_TARGETS["/api"], target: proxyTarget },
    "/output": { ...PROXY_TARGETS["/output"], target: proxyTarget },
    "/ws": { ...PROXY_TARGETS["/ws"], target: proxyTarget },
  };

  return {
    // Use the project tsconfig.json for path resolution (Vite 8 feature)
    tsconfig: "tsconfig.json",
    // Vite 8 built-in devtools integration. clientAuth:false skips the
    // authorization dialog (which blocks the UI) while keeping all DevTools
    // data-extraction features functional.
    devtools: { apply: "serve", clientAuth: false },
    plugins: [
      rolldownBabel({
        include: /\.[jt]sx?$/,
        presets: [reactCompilerPreset()],
      }),
      react(),
      tailwindcss(),
      isAnalyze &&
        visualizer({
          open: true,
          gzipSize: true,
          brotliSize: true,
          filename: "dist/stats.html",
        }),
    ].filter(Boolean),
    resolve: {
      alias: {
        // tsconfig.json already defines @/* and @shared/*; tsconfigPaths:true
        // picks them up automatically. The manual aliases below are kept only
        // for entries that aren't in tsconfig (e.g. bare three/addons).
        "three/addons": path.resolve(__dirname, "./node_modules/three/examples/jsm"),
      },
      dedupe: ["three", "three-stdlib"],
      // Use tsconfig.json paths for alias resolution (Vite 8 feature)
      tsconfigPaths: true,
    },
    server: {
      // Loopback-only by default (ports.json -> frontend_host). External access
      // is provided tailnet-only via `tailscale serve` (see config/local.json
      // for this machine's tailnet name), never by binding 0.0.0.0 or a LAN
      // interface. See config/tailscale-acl-muse.example.json.
      host: portConfig.frontend_host || "127.0.0.1",
      port: portConfig.frontend_port,
      strictPort: true,
      // Vite 8 no longer treats the string "all" as a wildcard: allowedHosts is
      // a list of hostnames, so "all" matched nothing and every public tunnel
      // host was rejected with 403 "Blocked request. This host is not allowed".
      // Entries may be a bare hostname or a leading-dot suffix match
      // (".loca.lt" matches any subdomain). The dev server is only reachable
      // via the tunnel or the LAN, so this is tighter than "all" on purpose.
      allowedHosts: ALLOWED_HOSTS,
      proxy,
      // Stable file watching on Windows (usePolling only needed on Windows
      // where native file-system events are unreliable in WSL/Docker).
      watch: {
        usePolling: process.platform === "win32",
        interval: process.platform === "win32" ? 1000 : undefined,
        ignored: [
          "**/node_modules/**",
          "**/dist/**",
          "**/.git/**",
          "**/.vite/**",
          "**/.turbo/**",
          "**/public/docs/**",
          "**/public/stems/**",
          "**/public/renders/**",
        ],
      },
      hmr: {
        overlay: true,
        // Ensure HMR uses the same port for WebSocket
        port: portConfig.frontend_port,
      },
      // Warm up frequently used files to prevent transform waterfalls
      // (Vite 8: server.warmup option)
      warmup: {
        clientFiles: WARMUP_CLIENT_FILES,
        ssrFiles: WARMUP_SSR_FILES,
      },
      // Never auto-open the browser on dev startup. Set NMA_OPEN_BROWSER=true
      // to restore the old behavior.
      open: process.env.NMA_OPEN_BROWSER === 'true',
      // Forward browser runtime errors and warnings to the dev server terminal
      // so coding agents can see client-side exceptions without opening the
      // browser console. Vite 8 enables this automatically when an agent is
      // detected; we set it explicitly for reliability.
      forwardConsole: {
        unhandledErrors: true,
        logLevels: ["warn", "error"],
      },
      // Restrict filesystem access for the dev server.
      fs: {
        allow: [__dirname, path.resolve(__dirname, "../../shared")],
        deny: [
          "**/.env",
          "**/.env.*",
          "**/*.key",
          "**/*.pem",
          "**/*.{crt,p12,pfx,cer,der}",
          "**/.npmrc",
          "**/.yarnrc.yml",
        ],
      },
    },
    // Pre-bundle common dependencies for faster dev startup.
    // Heavy optional deps (@theatre/studio, @react-three/drei) are intentionally
    // omitted so the optimizer doesn't spend minutes scanning their large trees.
    optimizeDeps: {
      include: [
        "react",
        "react-dom",
        "react-dom/client",
        "three",
        "@react-three/fiber",
        "animejs",
        "lucide-react",
        "zustand",
      ],
    },
    // Replace __DEV__ so dev-only code paths can be tree-shaken in production.
    define: {
      __DEV__: !isProd,
    },
    build: {
      outDir: "dist",
      sourcemap: !isProd,
      cssMinify: "esbuild",
      chunkSizeWarningLimit: 1200,
      // Target modern browsers for smaller bundles
      target: "es2022",
      modulePreload: true,
      // Always minify production builds regardless of Vite mode.
      minify: "esbuild",
      // Reduce console noise in production
      reportCompressedSize: false,
      // Vite 8.1: keep chunk hashes stable when only one source file changes,
      // improving browser cache efficiency across deploys.
      chunkImportMap: true,
      rollupOptions: {
        output: {
          // Enable code splitting for smaller chunks (Rolldown/Vite 8)
          codeSplitting: true,
          // Manual chunk splitting for better caching
          // Rolldown/Vite 8 requires a function for manualChunks
          manualChunks(id: string) {
            if (id.includes("node_modules")) {
              if (id.includes("@react-three/drei")) {
                return "react-three-drei";
              }
              if (id.includes("@react-three/fiber")) {
                return "react-three-fiber";
              }
              if (id.includes("three/examples") || (id.includes("three") && id.includes("examples"))) {
                return "three-examples";
              }
              if (id.includes("three") && !id.includes("@react-three")) {
                return "three-core";
              }
              if (id.includes("@theatre/studio")) {
                return "theatre-studio";
              }
              if (id.includes("@theatre/core") || id.includes("@theatre/r3f")) {
                return "theatre-core";
              }
              if (id.includes("react") || id.includes("react-dom")) {
                return "react-vendor";
              }
              if (id.includes("animejs")) {
                return "animejs-vendor";
              }
              if (id.includes("lucide-react") || id.includes("zustand")) {
                return "ui-vendor";
              }
              if (id.includes("recharts") || id.includes("d3-")) {
                return "charts-vendor";
              }
              if (id.includes("theatre")) {
                return "theatre-vendor";
              }
            }
            return undefined;
          },
        },
      },
    },
    preview: {
      // Same loopback-only host policy as `server`.
      host: portConfig.frontend_host || "127.0.0.1",
      port: portConfig.frontend_port + 1, // Avoid colliding with dev server port
      // Same host policy as `server`: `vite preview` is also reachable through
      // the tunnel when an agent is pointed at a built bundle.
      allowedHosts: ALLOWED_HOSTS,
      proxy,
    },
  };
});