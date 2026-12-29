#!/usr/bin/env python3
"""
NAVAID - Native Media AI Studio navigation aid.

Quickly find where things live across the codebase: frontend features,
backend APIs, backend services, docs, tools, config, and more.

Usage:
    python tools/navaid.py                           # Show top-level overview
    python tools/navaid.py features                  # List all frontend feature domains
    python tools/navaid.py api                       # List all backend API routes
    python tools/navaid.py services                  # List all backend services
    python tools/navaid.py docs                      # List documentation directories
    python tools/navaid.py tools                     # List tooling directories
    python tools/navaid.py all                       # List everything across all domains
    python tools/navaid.py feature <name>            # Deep-dive into a frontend feature
    python tools/navaid.py api <name>                # Deep-dive into a backend API route
    python tools/navaid.py service <name>            # Deep-dive into a backend service
    python tools/navaid.py doc <name>                # Deep-dive into a docs directory
    python tools/navaid.py tool <name>               # Deep-dive into a tooling directory
    python tools/navaid.py find <keyword>            # Search across frontend/backend/docs
    python tools/navaid.py find <keyword> --category api  # Filter search by category
    python tools/navaid.py related <name>            # Show related frontend/backend pairs
    python tools/navaid.py open <name>               # Open/display a file or directory
    python tools/navaid.py --json                    # JSON output for programmatic use
    python tools/navaid.py --raw                     # Just paths, no descriptions
    python tools/navaid.py --help                    # Show this help

Short aliases:
    f  = features,  a = api,  s = services,  d = docs,  t = tools

Examples:
    python tools/navaid.py feature generate3d
    python tools/navaid.py api comfyui
    python tools/navaid.py find audio --category api
    python tools/navaid.py open generate3d
    python tools/navaid.py --json | jq '.frontend_features["generate3d"]'
"""

from __future__ import annotations

import datetime
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# Domain maps: path -> description
# ---------------------------------------------------------------------------

FRONTEND_FEATURES: dict[str, str] = {
    "about": "About page / studio info",
    "admin": "Admin console (data management, database, health)",
    "agent-chat": "Agent chat interface",
    "ai-tools": "AI tooling integration",
    "animation-studio": "Animation studio / remotion",
    "art-direction": "Art direction controls",
    "audio-analysis": "Audio analysis visualisation",
    "character-sheet": "Character sheet designer",
    "chiptune": "Chiptune music generator",
    "comfyui": "ComfyUI integration UI",
    "dashboard": "Main dashboard",
    "data-management": "Saved data / prompts / visuals dashboard",
    "database": "SQLite database inspector (schema, vacuum, integrity)",
    "docs": "Documentation viewer",
    "generate3d": "3D generation (TripoSR, Stable Fast 3D, Point-E, Shap-E)",
    "gpu": "GPU monitoring and VRAM status",
    "health": "System health dashboard",
    "hyperframes": "Hyperframes composition editor",
    "image-generation": "Image generation UI",
    "image-processing": "Image processing tools",
    "kinetic-typography": "Kinetic typography editor",
    "log-analytics": "Log analytics dashboard",
    "mastering": "Audio mastering controls",
    "media-library": "Media asset library",
    "music-gen": "Music generation controls",
    "music-prompts": "Music prompt builder",
    "music-video": "Music video creation pipeline",
    "not-found": "404 page",
    "notifications": "Notification centre",
    "office": "Office tools integration",
    "onboarding": "Onboarding flow",
    "presence": "Presence / status indicators",
    "preview": "Preview / render preview",
    "queue": "Job queue monitor",
    "remix": "Audio remix / mashup interface",
    "room": "Collaboration room",
    "settings": "Settings / preferences",
    "storyboards": "Storyboard editor",
    "sub-agent": "Sub-agent orchestration UI",
    "three-js-studio": "Three.js 3D studio",
    "unity-control": "Unity control panel",
    "upscale": "Image upscaling UI",
    "video-generation": "Video generation UI",
    "visualizer": "Audio visualiser",
    "voice-call": "Voice call interface",
    "voice-live": "Live voice chat",
    "vst": "VST plugin host",
}

BACKEND_API: dict[str, str] = {
    "ai.py": "AI model management",
    "animationstudio.py": "Animation studio API",
    "ascii.py": "ASCII art generation",
    "assets.py": "Asset management",
    "audio.py": "Audio library core",
    "audio_analysis.py": "Audio analysis routes",
    "audio_analyze_all.py": "Analyze all audio tracks",
    "audio_common.py": "Audio common utilities",
    "audio_dereverb.py": "Audio dereverb",
    "audio_edit.py": "Audio editing (extract, rename, trim)",
    "audio_library.py": "Audio library (list, search, dedup, summary)",
    "audio_mastering.py": "Audio mastering",
    "audio_remix.py": "Audio remix endpoints",
    "audio_state.py": "Audio state management",
    "audio_stems.py": "Audio stem management",
    "audio_upload.py": "Audio upload",
    "audio_vocal.py": "Audio vocal processing",
    "audio_analysis_routes.py": "Audio analysis endpoints",
    "audio_analysis_demo.py": "Audio analysis demo",
    "audio_export.py": "Audio export",
    "audio_fingerprinting.py": "Audio fingerprinting",
    "audio_agent_profile.py": "Audio agent profile",
    "audio_analysis_agent.py": "Audio analysis agent",
    "beat_grid_ab.py": "Beat grid A/B testing",
    "musetalk_run.py": "MuseTalk integration",
    "normalize_audio_filenames.py": "Audio filename normalization",
    "rename-analysis-cache.py": "Analysis cache rename",
    "repair-audio-db.py": "Audio DB repair",
    "structure_analysis.py": "Audio structure analysis",
    "export_spectral_timeline.py": "Spectral timeline export",
    "comfyui.py": "ComfyUI integration",
    "data.py": "Saved data CRUD (prompts, visuals, sessions, tracks)",
    "database_admin.py": "Database admin (inventory, vacuum, integrity)",
    "docs.py": "Documentation serving",
    "gen3d.py": "3D generation endpoints",
    "health.py": "Health check endpoint",
    "hardware.py": "Hardware info",
    "hyperframes.py": "Hyperframes API",
    "image_processing.py": "Image processing API",
    "integrations_audio.py": "Audio integration",
    "integrations_comfyui.py": "ComfyUI integration",
    "integrations_config.py": "Config management",
    "integrations_generation.py": "Generation integration",
    "integrations_misc.py": "Miscellaneous integrations",
    "integrations_music_video.py": "Music video integration",
    "integrations_ollama.py": "Ollama integration",
    "integrations_upscale.py": "Upscale integration",
    "integrations_visualizer.py": "Visualizer integration",
    "integrations_vram.py": "VRAM integration",
    "jobs.py": "Job management",
    "local_models.py": "Local model management",
    "log_analytics.py": "Log analytics",
    "logs.py": "Log serving",
    "lyrics.py": "Lyrics processing",
    "mcp_skills.py": "MCP skills management",
    "mcp_validate.py": "MCP validation",
    "media_library.py": "Media library management",
    "media.py": "Media file serving",
    "music_gen.py": "Music generation",
    "music_prompts.py": "Music prompt generation",
    "native_open.py": "Native file open",
    "notifications.py": "Notifications",
    "office.py": "Office integration",
    "outputs.py": "Outputs management",
    "outputs_scanner.py": "Outputs scanner (NSFW gate)",
    "pocket.py": "Pocket assistant",
    "retrieval.py": "Hybrid BM25 + vector retrieval",
    "room.py": "Collaboration room",
    "storyboards.py": "Storyboards API",
    "sub_agent.py": "Sub-agent orchestration",
    "test_analytics.py": "Test analytics",
    "threestudio.py": "Three.js studio integration",
    "transcription.py": "Transcription",
    "treblo_tags.py": "Treblo tag selection",
    "unity_control.py": "Unity control",
    "video.py": "Video management",
    "vision.py": "Vision analysis",
    "visualizer.py": "Visualizer API",
    "voice_call.py": "Voice call API",
    "voice_live.py": "Live voice API",
    "voice_pocket.py": "Voice pocket",
    "voice.py": "Voice processing",
    "vst.py": "VST integration",
    "zonos.py": "Zonos TTS",
}

BACKEND_SERVICES: dict[str, str] = {
    "audio_analysis_agent.py": "Audio analysis agent",
    "audio_analysis_demo.py": "Audio analysis demo",
    "audio_analysis_handler.py": "Audio analysis handler",
    "audio_analyzer.py": "Audio analyzer",
    "audio_export.py": "Audio export",
    "audio_fingerprinting.py": "Audio fingerprinting",
    "beat_assembler.py": "Beat assembler",
    "blender_service.py": "Blender service",
    "comfy_jobs.py": "ComfyUI job management",
    "comfyui_bridge.py": "ComfyUI bridge",
    "comfyui_env.py": "ComfyUI environment",
    "comfyui_manager.py": "ComfyUI manager",
    "comfyui_performance.py": "ComfyUI performance",
    "comfyui_workflow_handler.py": "ComfyUI workflow handler",
    "craft_translation.py": "Craft translation",
    "cuda_kernels.py": "CUDA kernels",
    "dereverb.py": "Dereverb",
    "doc_search_index.py": "Document search index",
    "edit_analysis.py": "Edit analysis",
    "essentia_bridge.py": "Essentia bridge",
    "essentia_tempo_store.py": "Essentia tempo store",
    "export_matrix.py": "Export matrix",
    "face_reframe.py": "Face reframe",
    "ffmpeg_tools.py": "FFmpeg tools",
    "gen3d/": "3D generation services",
    "generate_thumbnail.py": "Thumbnail generation",
    "generation_estimator.py": "Generation estimator",
    "go_gateway_client.py": "Go gateway client",
    "go_media_client.py": "Go media client",
    "go_worker_client.py": "Go worker client",
    "hardware_benchmark.py": "Hardware benchmark",
    "image_generator.py": "Image generator",
    "image_processor.py": "Image processor",
    "lipsync_handler.py": "Lipsync handler",
    "lipsync/": "Lipsync services",
    "llm_loop.py": "LLM loop",
    "lyric_safety.py": "Lyric safety",
    "lyrics_parser.py": "Lyrics parser",
    "mastering.py": "Audio mastering service",
    "mcp_validator.py": "MCP validator",
    "media_covers.py": "Media covers",
    "model_inventory.py": "Model inventory",
    "music_generation_history.py": "Music generation history",
    "music_prompt_generator.py": "Music prompt generator",
    "music_video_handler.py": "Music video handler",
    "platform_specs.py": "Platform specs",
    "pocket_manager.py": "Pocket manager",
    "provenance.py": "Provenance tracking",
    "push_notifier.py": "Push notifications",
    "reference_match.py": "Reference matching",
    "remix_analysis.py": "Remix analysis",
    "remix_constants.py": "Remix constants",
    "remix_dsp.py": "Remix DSP",
    "remix_health.py": "Remix health",
    "remix_jobs.py": "Remix jobs",
    "remix_library.py": "Remix library",
    "remix_preview.py": "Remix preview",
    "remix_prompt_constants.py": "Remix prompt constants",
    "remix_prompt_drafting.py": "Remix prompt drafting",
    "remix_prompt_parsing.py": "Remix prompt parsing",
    "remix_prompt.py": "Remix prompt",
    "remix_recipe_heuristics.py": "Remix recipe heuristics",
    "remix_recipe_revision.py": "Remix recipe revision",
    "remix_recipe.py": "Remix recipe",
    "remix_render.py": "Remix render",
    "remix_source_cache.py": "Remix source cache",
    "remix_source.py": "Remix source",
    "remotion_cli.py": "Remotion CLI",
    "retrieval_service.py": "Retrieval service",
    "source_separation.py": "Source separation",
    "spectral_bands.py": "Spectral bands",
    "stem_analysis.py": "Stem analysis",
    "stem_curves.py": "Stem curves",
    "stem_remixer.py": "Stem remixer",
    "stem_visualization.py": "Stem visualization",
    "storyboard_boards.py": "Storyboard boards",
    "storyboard_conformance.py": "Storyboard conformance",
    "storyboard_generator.py": "Storyboard generator",
    "storyboard_hyperframes.py": "Storyboard hyperframes",
    "storyboard_panels.py": "Storyboard panels",
    "storyboard_strips.py": "Storyboard strips",
    "storyboard_sung_diff.py": "Storyboard sung diff",
    "subprocess_runner.py": "Subprocess runner",
    "suno_crossref.py": "Suno cross-reference",
    "suno_enhancer.py": "Suno enhancer",
    "tempo_agreement.py": "Tempo agreement",
    "transcription.py": "Transcription",
    "treblo_tag_picker.py": "Treblo tag picker",
    "unity_service.py": "Unity service",
    "upscale_service.py": "Upscale service",
    "video_import.py": "Video import",
    "video_model_bench.py": "Video model benchmark",
    "video/": "Video services",
    "visual_fallback.py": "Visual fallback",
    "vocal_treatment.py": "Vocal treatment",
    "voice_handler.py": "Voice handler",
    "voice/": "Voice services",
    "vram_3d_lifecycle.py": "VRAM 3D lifecycle",
    "vram_adapters.py": "VRAM adapters",
    "vram_audio_lifecycle.py": "VRAM audio lifecycle",
    "vram_config.py": "VRAM config",
    "vram_lipsync_voice.py": "VRAM lipsync voice",
    "vram_manager.py": "VRAM manager",
    "vram_model_switch.py": "VRAM model switch",
    "vram_monitor.py": "VRAM monitor",
    "vram_music_lifecycle.py": "VRAM music lifecycle",
    "vram_providers.py": "VRAM providers",
    "vram_test_utils.py": "VRAM test utils",
    "vram_types.py": "VRAM types",
    "vst_host.py": "VST host",
    "zonos_manager.py": "Zonos manager",
}

DOCS_DIRS: dict[str, str] = {
    "agents/": "Agent documentation",
    "architecture/": "Architecture decisions and diagrams",
    "guides/": "User and agent guides",
    "knowledge-library/": "Knowledge base articles",
    "knowledge/": "Knowledge base",
    "plans/tasks/": "Task planning and ledgers",
    "setup/": "Setup documentation",
    "ux/": "UX documentation",
    "visual-storytelling/": "Visual storytelling guides",
}

TOOLS_DIRS: dict[str, str] = {
    "audio/": "Audio analysis tools",
    "audio-analysis/": "Audio analysis probes",
    "blender/": "Blender tooling",
    "blender-rig/": "Blender rigging",
    "blender-tools/": "Blender tools",
    "comfyui/": "ComfyUI integration",
    "gates/": "Gate check scripts",
    "hooks/": "Git hooks",
    "lib/": "Shared Python utilities",
    "mcp/": "MCP bridges",
    "mcp/skills/": "MCP skill definitions",
    "model-reliability/": "Model reliability tracking",
    "orchestration/": "Orchestration tools",
    "probes/": "Probe tools",
    "reports/": "Report generators",
    "tests/": "Tool tests",
    "util/": "Utility scripts",
    "validation/": "Validation gate scripts",
    "vendor/": "Vendor code",
    "vision/": "Vision tools",
}

# ---------------------------------------------------------------------------
# Known frontend <-> backend relationships
# ---------------------------------------------------------------------------

RELATED_PAIRS: dict[str, str] = {
    "generate3d": "packages/backend/app/api/gen3d.py + packages/backend/app/services/gen3d/",
    "comfyui": "packages/backend/app/api/comfyui.py + packages/backend/app/services/comfyui_bridge.py",
    "database": "packages/backend/app/api/database_admin.py + packages/backend/app/services/vram_manager.py",
    "health": "packages/backend/app/api/health.py + packages/backend/app/services/vram_manager.py",
    "audio-analysis": "packages/backend/app/api/audio_analysis_routes.py + packages/backend/app/services/audio_analysis_handler.py",
    "music-gen": "packages/backend/app/api/music_gen.py + packages/backend/app/services/music_generation_history.py",
    "visualizer": "packages/backend/app/api/visualizer.py + packages/backend/app/services/visual_fallback.py",
    "remix": "packages/backend/app/api/audio_remix.py + packages/backend/app/services/remix_*/",
    "image-generation": "packages/backend/app/api/gen3d.py + packages/backend/app/services/image_generator.py",
    "video-generation": "packages/backend/app/api/video.py + packages/backend/app/services/video/",
    "voice-live": "packages/backend/app/api/voice_live.py + packages/backend/app/services/voice_handler.py",
    "voice-call": "packages/backend/app/api/voice_call.py + packages/backend/app/services/voice_handler.py",
    "retrieval": "packages/backend/app/api/retrieval.py + packages/backend/app/services/retrieval_service.py",
    "blender": "packages/backend/app/services/blender_service.py",
    "unity-control": "packages/backend/app/api/unity_control.py + packages/backend/app/services/unity_service.py",
    "upscale": "packages/backend/app/api/upscale.py + packages/backend/app/services/upscale_service.py",
    "threestudio": "packages/backend/app/api/threestudio.py + packages/backend/app/services/gen3d/",
}

DOMAIN_MAP: dict[str, tuple[dict[str, str], Path]] = {
    "features": (FRONTEND_FEATURES, ROOT / "packages/frontend/src/features"),
    "api": (BACKEND_API, ROOT / "packages/backend/app/api"),
    "services": (BACKEND_SERVICES, ROOT / "packages/backend/app/services"),
    "docs": (DOCS_DIRS, ROOT / "docs"),
    "tools": (TOOLS_DIRS, ROOT / "tools"),
}

SHORT_ALIASES: dict[str, str] = {
    "f": "features",
    "a": "api",
    "s": "services",
    "d": "docs",
    "t": "tools",
}


# ---------------------------------------------------------------------------
# In-memory TTL cache for directory scans (avoids repeated filesystem walks)
# ---------------------------------------------------------------------------

_CACHE_TTL_SECONDS = 30
_cache: dict[str, tuple[float, dict[str, str] | list[tuple[str, str]]]] = {}


def _cached_dir_listing(domain: str, fetch_fn) -> dict[str, str] | list[tuple[str, str]]:
    """Return cached directory listing if still fresh, otherwise re-scan.

    The directory scan is the most expensive part of navaid (stat'ing every
    file in features/, api/, services/, docs/, tools/). Caching with a short
    TTL avoids repeated filesystem walks when the user runs multiple navaid
    commands in quick succession.
    """
    now = time.time()
    cached = _cache.get(domain)
    if cached is not None:
        timestamp, data = cached
        if now - timestamp < _CACHE_TTL_SECONDS:
            return data

    result = fetch_fn()
    _cache[domain] = (now, result)
    return result


def _clear_cache() -> None:
    """Clear the in-memory cache (useful for testing or when files change)."""
    _cache.clear()


def header() -> None:
    print("=" * 70)
    print("  NATIVE MEDIA AI STUDIO — Navigation Aid")
    print("=" * 70)
    print()
    print(f"Root: {ROOT}")
    print()
    print("Top-level domains:")
    print("  features/   — Frontend feature pages (React)")
    print("  api/        — Backend API routes (FastAPI)")
    print("  services/   — Backend services (business logic)")
    print("  docs/       — Documentation")
    print("  tools/      — Tooling and scripts")
    print()
    print("Usage: navaid.py <domain> [sub-name]")
    print("       navaid.py find <keyword> [--category <domain>]")
    print("       navaid.py related <name>")
    print("       navaid.py open <name>")
    print("       navaid.py --json [--raw]")
    print()
    print("Short aliases: f=features, a=api, s=services, d=docs, t=tools")


def list_domain(title: str, items: dict[str, str], *, raw: bool = False) -> None:
    print(f"## {title}")
    for name, desc in sorted(items.items()):
        if raw:
            print(name)
        else:
            print(f"  {name:<40} {desc}")
    print()


def deep_dive(
    domain: str, name: str, items: dict[str, str], base: Path, *, raw: bool = False
) -> None:
    key = name.lower()
    if key not in items:
        print(f"Unknown {domain}: '{name}'")
        print(f"Available {domain}s:")
        for k in sorted(items):
            print(f"  {k}")
        return

    desc = items[key]
    full_path = base / name
    print(f"## {domain.capitalize()}: {name}")
    print(f"  Description: {desc}")
    print(f"  Path: {full_path}")
    print(f"  Exists: {full_path.exists()}")

    if full_path.exists():
        if full_path.is_dir():
            children = sorted(
                [
                    p
                    for p in _cached_dir_listing(
                        str(full_path), lambda: list(full_path.iterdir())
                    )
                    if not p.name.startswith("__")
                ]
            )
            print(f"  Contents ({len(children)}):")
            for child in children[:30]:
                size = ""
                if child.is_file():
                    try:
                        size = f" ({child.stat().st_size:,} bytes)"
                    except OSError:
                        size = ""
                    print(f"    - {child.name}{size}")
            if len(children) > 30:
                print(f"    ... and {len(children) - 30} more")
        elif full_path.is_file():
            try:
                size = full_path.stat().st_size
                mtime = full_path.stat().st_mtime
                mtime_str = datetime.datetime.fromtimestamp(mtime).strftime(
                    "%Y-%m-%d %H:%M"
                )
                print(f"  Size: {size:,} bytes")
                print(f"  Modified: {mtime_str}")
            except OSError:
                pass
    print()


def find(
    keyword: str, category: str | None = None, *, raw: bool = False
) -> None:
    kw = keyword.lower()
    matches: list[tuple[str, str, str]] = []

    domains_to_search: dict[str, dict[str, str]] = {
        "frontend feature": FRONTEND_FEATURES,
        "backend API": BACKEND_API,
        "backend service": BACKEND_SERVICES,
        "docs dir": DOCS_DIRS,
        "tools dir": TOOLS_DIRS,
    }

    if category:
        cat_map = {
            "frontend feature": "frontend feature",
            "frontend": "frontend feature",
            "backend api": "backend API",
            "api": "backend API",
            "backend service": "backend service",
            "service": "backend service",
            "docs dir": "docs dir",
            "docs": "docs dir",
            "tools dir": "tools dir",
            "tools": "tools dir",
        }
        cat = cat_map.get(category.lower(), category.lower())
        if cat not in domains_to_search:
            print(f"Unknown category: '{category}'")
            print(
                f"Available categories: {', '.join(sorted(domains_to_search))}"
            )
            return
        domains_to_search = {cat: domains_to_search[cat]}

    for cat_name, items in domains_to_search.items():
        for name, desc in items.items():
            if kw in name.lower() or kw in desc.lower():
                matches.append((cat_name, name, desc))

    if not matches:
        print(f"No matches for '{keyword}'")
        return

    print(f"## Matches for '{keyword}' ({len(matches)})")
    for category, name, desc in matches:
        if raw:
            print(name)
        else:
            print(f"  [{category}] {name:<35} {desc}")
    print()


def related(name: str) -> None:
    key = name.lower()
    if key not in RELATED_PAIRS:
        print(f"Unknown entity: '{name}'")
        print(f"Available related pairs: {', '.join(sorted(RELATED_PAIRS))}")
        return

    print(f"## Related: {name}")
    print(f"  {RELATED_PAIRS[key]}")
    print()


def json_output() -> None:
    data = {
        "root": str(ROOT),
        "frontend_features": FRONTEND_FEATURES,
        "backend_api": BACKEND_API,
        "backend_services": BACKEND_SERVICES,
        "docs_dirs": DOCS_DIRS,
        "tools_dirs": TOOLS_DIRS,
        "related_pairs": RELATED_PAIRS,
    }
    print(json.dumps(data, indent=2))


def open_file(name: str) -> None:
    """Display the contents of a file or directory listing for an agent to read."""
    found_paths: list[Path] = []

    for name_key, _desc in FRONTEND_FEATURES.items():
        if name_key == name.lower():
            found_paths.append(ROOT / "packages/frontend/src/features" / name_key)

    for name_key, _desc in BACKEND_API.items():
        if name_key.lower() == name.lower():
            found_paths.append(ROOT / "packages/backend/app/api" / name_key)

    for name_key, _desc in BACKEND_SERVICES.items():
        if name_key.lower() == name.lower():
            found_paths.append(ROOT / "packages/backend/app/services" / name_key)

    for name_key, _desc in DOCS_DIRS.items():
        if name_key.lower() == name.lower():
            found_paths.append(ROOT / "docs" / name_key)

    for name_key, _desc in TOOLS_DIRS.items():
        if name_key.lower() == name.lower():
            found_paths.append(ROOT / "tools" / name_key)

    if not found_paths:
        for root_dir in [
            ROOT / "packages/backend/app/api",
            ROOT / "packages/backend/app/services",
            ROOT / "packages/frontend/src/features",
        ]:
            candidate = root_dir / f"{name}.py"
            if candidate.exists():
                found_paths.append(candidate)

    if not found_paths:
        features_dir = ROOT / "packages/frontend/src/features"
        if features_dir.exists():
            for subdir in features_dir.iterdir():
                if subdir.is_dir():
                    name_stem = Path(name).stem
                    for ext in [".tsx", ".ts", ".py"]:
                        candidate = subdir / f"{name_stem}{ext}"
                        if candidate.exists():
                            found_paths.append(candidate)
                        for existing in subdir.iterdir():
                            if existing.name.lower() == f"{name_stem.lower()}{ext}":
                                found_paths.append(existing)

    if not found_paths:
        print(f"Could not find '{name}' in any domain")
        return

    for path in found_paths:
        if path.exists():
            print(f"## {path}")
            print(f"  Path: {path}")
            print(f"  Exists: {path.exists()}")
            print()

            if path.is_dir():
                children = sorted(
                    [
                        p
                        for p in path.iterdir()
                        if not p.name.startswith("__")
                    ]
                )
                print(f"  Contents ({len(children)}):")
                for child in children[:50]:
                    size = ""
                    if child.is_file():
                        try:
                            size = f" ({child.stat().st_size:,} bytes)"
                        except OSError:
                            size = ""
                        print(f"    - {child.name}{size}")
                if len(children) > 50:
                    print(f"    ... and {len(children) - 50} more")
            elif path.is_file():
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")
                    print(f"  Size: {path.stat().st_size:,} bytes")
                    print("  Content:")
                    print()
                    print(content)
                except Exception as exc:
                    print(f"  Could not read {path}: {exc}")
            return

    print(f"No existing file found for '{name}'")


def main() -> None:
    args = sys.argv[1:]

    if not args or args[0] in ("-h", "--help", "help"):
        header()
        return

    raw = False
    json_output_flag = False
    filtered_args: list[str] = []

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--json":
            json_output_flag = True
        elif arg == "--raw":
            raw = True
        else:
            filtered_args.append(arg)
        i += 1

    args = filtered_args

    if json_output_flag:
        json_output()
        return

    domain = args[0].lower() if args else None
    sub = args[1] if len(args) > 1 else None

    if domain and domain in SHORT_ALIASES:
        domain = SHORT_ALIASES[domain]

    if domain == "features":
        list_domain("Frontend Features", FRONTEND_FEATURES, raw=raw)
    elif domain == "api":
        list_domain("Backend API Routes", BACKEND_API, raw=raw)
    elif domain == "services":
        list_domain("Backend Services", BACKEND_SERVICES, raw=raw)
    elif domain == "docs":
        list_domain("Documentation Directories", DOCS_DIRS, raw=raw)
    elif domain == "tools":
        list_domain("Tools Directories", TOOLS_DIRS, raw=raw)
    elif domain == "all":
        list_domain("Frontend Features", FRONTEND_FEATURES, raw=raw)
        list_domain("Backend API Routes", BACKEND_API, raw=raw)
        list_domain("Backend Services", BACKEND_SERVICES, raw=raw)
        list_domain("Documentation Directories", DOCS_DIRS, raw=raw)
        list_domain("Tools Directories", TOOLS_DIRS, raw=raw)
    elif domain == "feature":
        if not sub:
            print("Usage: navaid.py feature <name>")
            return
        deep_dive(
            "feature", sub, FRONTEND_FEATURES, ROOT / "packages/frontend/src/features", raw=raw
        )
    elif domain == "api":
        if not sub:
            print("Usage: navaid.py api <name>")
            return
        deep_dive(
            "API", sub, BACKEND_API, ROOT / "packages/backend/app/api", raw=raw
        )
    elif domain == "service":
        if not sub:
            print("Usage: navaid.py service <name>")
            return
        deep_dive(
            "service",
            sub,
            BACKEND_SERVICES,
            ROOT / "packages/backend/app/services",
            raw=raw,
        )
    elif domain == "doc":
        if not sub:
            print("Usage: navaid.py doc <name>")
            return
        deep_dive("doc", sub, DOCS_DIRS, ROOT / "docs", raw=raw)
    elif domain == "tool":
        if not sub:
            print("Usage: navaid.py tool <name>")
            return
        deep_dive("tool", sub, TOOLS_DIRS, ROOT / "tools", raw=raw)
    elif domain == "find":
        if not sub:
            print("Usage: navaid.py find <keyword> [--category <domain>]")
            return
        category = None
        if len(args) > 2 and args[2] == "--category" and len(args) > 3:
            category = args[3]
        find(sub, category, raw=raw)
    elif domain == "related":
        if not sub:
            print("Usage: navaid.py related <name>")
            return
        related(sub)
    elif domain == "open":
        if not sub:
            print("Usage: navaid.py open <name>")
            return
        open_file(sub)
    else:
        print(f"Unknown domain: {domain}")
        print(
            "Available domains: features, api, services, docs, tools, find, related, open, all"
        )
        print("Use 'navaid.py --help' for full usage.")


if __name__ == "__main__":
    main()
