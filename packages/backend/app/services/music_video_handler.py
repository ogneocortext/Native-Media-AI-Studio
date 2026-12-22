"""Music video generation handler - processes music video jobs with audio analysis and video composition."""

import asyncio
import logging
import shutil
from pathlib import Path
from typing import Any

from ..core.config import PROJECT_ROOT
from ..models.job import Job, JobType
from ..services.audio_analyzer import AudioAnalyzer, extract_amplitude_envelope_simple
from .visual_fallback import select_fallback_preset

OUTPUT_DIR = PROJECT_ROOT / "output" / "video"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PREVIEW_DIR = PROJECT_ROOT / "output" / "previews"
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger(__name__)

# Fallback preset -> FFmpeg visualization style. Kept at module scope so the
# mapping is declared once rather than rebuilt on every degraded render.
_FALLBACK_STYLE_MAP: dict[str, str] = {
    "phonk": "waveform",
    "synthwave": "spectrum",
    "ambient": "spectrum",
    "gfunk": "waveform",
    "grime": "waveform",
    "dubstep": "waveform",
    "lofi": "waveform",
    "cinematic": "spectrum",
    "rb": "waveform",
    "pop": "waveform",
    "indie": "spectrum",
    "trapMetal": "waveform",
    "balanced": "waveform",
}

# Section-aware prompt suffixes -- keeps one visual theme per song section
# and makes the drop more energetic than intro (user advice: Wan 2.1 1.3B guide).
# Used by ComfyUI paths; FFmpeg visualization uses palette logic below.
_SECTION_PROMPT_SUFFIX: dict[str, str] = {
    "intro": "calm, soft lighting, slow motion, atmospheric",
    "verse": "cinematic, subtle motion, storytelling",
    "pre-chorus": "building energy, rising motion, anticipation",
    "chorus": "energetic, vibrant, high detail, dynamic motion",
    "drop": "high energy, intense motion, flashing lights, powerful, explosive",
    "bridge": "dreamy, slow, ethereal, gentle",
    "outro": "calm, fading, soft, peaceful",
}


def _enhance_prompt_for_section(prompt: str, section: str | None) -> str:
    """One clear moving scene per clip: subject + action + setting + mood.

    Appends section energy suffix if not already present, keeping prompt
    focused (avoid multi-scene drift which Wan penalizes).
    """
    if not section:
        return prompt
    sec = section.lower().strip()
    suffix = _SECTION_PROMPT_SUFFIX.get(sec)
    if not suffix:
        return prompt
    # Avoid duplicating if prompt already contains energy words
    if any(w in prompt.lower() for w in suffix.split(", ")):
        return prompt
    return f"{prompt}, {suffix}"


class MusicVideoHandler:
    """
    Handler for music video generation jobs.

    Processes music video jobs by:
    1. Analyzing audio for beat markers and features
    2. Generating visualization frames based on style config
    3. Compositing frames with audio into final video (via FFmpeg)
    """

    def __init__(self, analyzer: AudioAnalyzer | None = None):
        self.analyzer = analyzer or AudioAnalyzer()

    async def process_job(self, job: Job) -> dict[str, Any]:
        """Process a music video generation job."""
        import traceback as tb_module

        try:
            return await self._process_job_inner(job)
        except Exception as e:
            logger.error(
                "process_job failed for %s: %s\n%s", job.id, repr(e), tb_module.format_exc()
            )
            raise

    async def _process_job_inner(self, job: Job) -> dict[str, Any]:
        """Inner implementation of job processing."""

        params = job.params
        # Check if this is a preview job (handle both string and enum comparison)
        is_preview = (
            job.job_type == "music_video_preview" or job.job_type == JobType.MUSIC_VIDEO_PREVIEW
        )
        logger.info(
            "Processing job %s: is_preview=%s, job_type=%s", job.id, is_preview, job.job_type
        )

        audio_path = params.get("audio_path")
        logger.info("audio_path: '%s', is_preview: %s", audio_path, is_preview)

        # Preview jobs don't require audio -- they generate from text prompt only
        if not is_preview and not audio_path:
            raise ValueError("audio_path is required")

        if audio_path and not Path(audio_path).exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        method = params.get("method", "visualization")
        model = params.get("model", "")
        # Auto-switch using the shared classifier so routing can't drift from the
        # /video-models endpoint tagging and the comfy adapter routing.
        from ..core.model_tiers import is_wan_8gb_model

        model_lower = model.lower()
        if method == "visualization" and is_wan_8gb_model(model):
            method = "comfyui_wan_gguf"
        elif method == "visualization" and any(
            kw in model_lower
            for kw in ["mm_sd", "mm-stabilized", "motion", "animate", "ltx", "kandinsky"]
        ):
            method = "comfyui"

        # Update progress
        await self._update_progress(job, 0.1, "Analyzing audio features...")

        # Analyze audio (skip for preview jobs without audio)
        if audio_path:
            try:
                analysis = extract_amplitude_envelope_simple(audio_path)
            except Exception:
                analysis = {
                    "audio_file": audio_path,
                    "duration_seconds": params.get("duration_seconds", 60),
                    "tempo_bpm": 120,
                    "amplitude_envelope": [0.5] * 60,
                    "beat_times": [],
                    "num_beats": 0,
                }
        else:
            # Preview job without audio -- use defaults
            analysis = {
                "audio_file": "",
                "duration_seconds": params.get("duration", 5),
                "tempo_bpm": 120,
                "amplitude_envelope": [0.5] * 60,
                "beat_times": [],
                "num_beats": 0,
            }

        await self._update_progress(job, 0.3, "Generating visualization frames...")

        # Determine output settings
        viz_config = params.get("visualization", {})
        resolution = viz_config.get("resolution", "1080p")
        fps = viz_config.get("fps", 30)
        duration_str = viz_config.get("duration", "60s")

        # Parse duration
        if duration_str == "full":
            duration_seconds = analysis.get("duration_seconds", 60)
        else:
            duration_seconds = int(duration_str.replace("s", ""))

        # Cap preview duration to 5s (overnight batch still via full MUSIC_VIDEO jobs)
        # For preview, respect the advanced UI's resolution/FPS if the caller set them
        # via job params (new path) -- otherwise fall back to viz_config (legacy).
        if is_preview:
            duration_seconds = min(int(params.get("duration", duration_seconds)), 5)
            if "width" in params and "height" in params:
                width, height = int(params["width"]), int(params["height"])
                fps = int(params.get("fps", fps))
            else:
                duration_seconds = min(duration_seconds, 5)
                resolution = "480p"  # Lower res for faster preview
                fps = 12
                res_map = {
                    "480p": (832, 480),
                    "720p": (1280, 720),
                    "1080p": (1920, 1080),
                    "4k": (3840, 2160),
                }
                width, height = res_map.get(resolution, (832, 480))
        else:
            # Resolution to dimensions (full jobs)
            res_map = {
                "480p": (832, 480),
                "720p": (1280, 720),
                "1080p": (1920, 1080),
                "4k": (3840, 2160),
            }
            width, height = res_map.get(resolution, (832, 480))

        await self._update_progress(job, 0.5, "Rendering video frames...")

        # Generate video using FFmpeg with visualization
        output_filename = f"{job.id[:8]}_{'preview' if is_preview else 'music_video'}.mp4"
        output_path = (PREVIEW_DIR if is_preview else OUTPUT_DIR) / output_filename

        # Check if ffmpeg is available
        ffmpeg_cmd = self._find_ffmpeg()
        if not ffmpeg_cmd:
            raise RuntimeError(
                "FFmpeg not found in PATH. Install FFmpeg (https://ffmpeg.org/download.html) and ensure 'ffmpeg' is in PATH. "
            )

        try:
            fallback_info = await self._render_with_ffmpeg(
                job,
                ffmpeg_cmd,
                audio_path,
                output_path,
                width,
                height,
                fps,
                duration_seconds,
                analysis,
                viz_config,
                method,
            )
        except Exception as e:
            logger.error("FFmpeg rendering failed for job %s: %s", job.id, str(e))
            raise RuntimeError(f"Video rendering failed: {str(e)[:500]}") from e

        await self._update_progress(job, 1.0, "Music video complete")

        result: dict[str, Any] = {
            "output_path": str(output_path),
            "output_filename": output_filename,
            "duration_seconds": duration_seconds,
            "resolution": f"{width}x{height}",
            "fps": fps,
            "tempo_bpm": analysis.get("tempo_bpm", 0),
            "num_beats": analysis.get("num_beats", 0),
            "style": viz_config.get("style", "abstract"),
        }
        if fallback_info.get("degraded"):
            result["degraded"] = True
            result["visual_source_used"] = fallback_info.get("visual_source_used", "ffmpeg")
            result["fallback_reason"] = fallback_info.get("fallback_reason")
        else:
            result["degraded"] = False
            result["visual_source_used"] = fallback_info.get("visual_source_used", method)
            result["fallback_reason"] = None
        return result

    async def _update_progress(self, job: Job, progress: float, message: str):
        """Update job progress via the queue manager."""
        from ..queue.manager import queue_manager

        await queue_manager.update_job(job.id, progress=progress, message=message)

    def _find_ffmpeg(self) -> str | None:
        """Find ffmpeg executable."""
        for name in ["ffmpeg", "ffmpeg.exe"]:
            cmd = shutil.which(name)
            if cmd:
                try:
                    pp = Path(cmd)
                    if pp.is_symlink():
                        try:
                            target = pp.readlink()
                            if not target.is_absolute():
                                target = pp.parent / target
                            if target.exists():
                                cleaned = str(target)
                                cleaned = cleaned.removeprefix("\\\\?\\")
                                return cleaned
                        except Exception:
                            pass
                        try:
                            resolved = pp.resolve(strict=True)
                            if resolved.exists() and resolved.stat().st_size > 10000:
                                # Strip \\?\ long-path prefix for asyncio compatibility
                                cleaned = str(resolved)
                                cleaned = cleaned.removeprefix("\\\\?\\")
                                return cleaned
                        except Exception:
                            pass
                    if pp.exists() and pp.stat().st_size == 0:
                        try:
                            gyan = list(
                                (
                                    Path.home()
                                    / "AppData"
                                    / "Local"
                                    / "Microsoft"
                                    / "WinGet"
                                    / "Packages"
                                ).glob("Gyan.FFmpeg.Essentials*/ffmpeg-*/bin/ffmpeg.exe")
                            )
                            if gyan and gyan[0].exists():
                                return str(gyan[0])
                        except Exception:
                            pass
                except Exception:
                    pass
                # Clean any \\?\ prefix
                cleaned_cmd = cmd
                if isinstance(cleaned_cmd, str) and cleaned_cmd.startswith("\\\\?\\"):
                    cleaned_cmd = cleaned_cmd[4:]
                return cleaned_cmd
        try:
            gyan = list(
                (Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages").glob(
                    "Gyan.FFmpeg.Essentials*/ffmpeg-*/bin/ffmpeg.exe"
                )
            )
            if gyan and gyan[0].exists():
                cleaned = str(gyan[0])
                cleaned = cleaned.removeprefix("\\\\?\\")
                return cleaned
        except Exception:
            pass
        return None

    @staticmethod
    def _file_is_gif(path: Path) -> bool:
        """True when the file header is GIF, whatever its extension says."""
        try:
            with open(path, "rb") as fh:
                return fh.read(6) in (b"GIF87a", b"GIF89a")
        except OSError:
            return False

    @staticmethod
    def _transcode_gif_to_mp4_sync(ffmpeg_cmd: str, src: Path, dst: Path) -> bool:
        """Re-encode a GIF file as a real MP4 (silent, yuv420p, faststart)."""
        import subprocess as _sp

        result = _sp.run(
            [
                ffmpeg_cmd,
                "-y",
                "-i",
                str(src),
                "-movflags",
                "+faststart",
                "-pix_fmt",
                "yuv420p",
                "-vf",
                "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                str(dst),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return result.returncode == 0 and dst.exists() and dst.stat().st_size > 0

    async def _ensure_mp4_output(self, ffmpeg_cmd: str, output_path: Path) -> None:
        """Stop a GIF wearing an .mp4 name from reaching the library.

        AnimateDiff-style ComfyUI workflows hand back GIF files; the caller
        moves whatever it gets to a .mp4 path unchecked, so the library
        served GIF bytes as video/mp4 (measured live 2026-11-28: two of the
        three files in output/previews are GIF89a under .mp4 names, which is
        why they would not play and showed blank thumbnails). Transcode a
        GIF result to a real MP4 in place; on failure raise, so the job
        degrades to the FFmpeg path instead of shipping a mislabeled file.
        """
        if not output_path.exists() or not self._file_is_gif(output_path):
            return
        tmp_path = output_path.with_suffix(".gifsrc.mp4")
        ok = await asyncio.to_thread(
            self._transcode_gif_to_mp4_sync, ffmpeg_cmd, output_path, tmp_path
        )
        if not ok:
            tmp_path.unlink(missing_ok=True)
            raise RuntimeError(
                "ComfyUI returned a GIF for an .mp4 output and transcoding it failed"
            )
        tmp_path.replace(output_path)
        logger.info("Transcoded GIF result to real MP4: %s", output_path.name)

    async def _build_abstract_ffmpeg_cmd(
        self,
        ffmpeg_cmd: str,
        audio_path: str,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        duration: float,
        viz_config: dict,
        vcodec_args: list[str],
        acodec_args: list[str],
        duration_args: list[str],
        job: Job,
        analysis: dict,
    ) -> list[str]:
        """Build FFmpeg command list for the abstract visualization style.

        Palette selection based on style/section/energy; contrast/sat driven
        by analysis energy.
        """
        palettes = {
            "waveform": "#8b5cf6|#06b6d4",
            "spectrum": "#ff00ff|#00ffff",
            "abstract": "#ff00ff|#00ffff|#ffaa00|#ff0000",
            "particles": "#ff3366|#33ff99|#3366ff",
            "geometric": "#ffaa00|#ff00aa|#00aaff",
            "chorus": "#ff0055|#ffaa00|#ffff00",
            "verse": "#6d28d9|#0ea5e9|#14b8a6",
            "bridge": "#1e3a8a|#3b82f6|#93c5fd",
        }
        # Pick palette by explicit style, else by section energy
        section = (
            str(job.params.get("section", "")).lower()
            if isinstance(job.params.get("section"), str)
            else ""
        )
        if viz_config.get("style") in palettes:
            palette = palettes[viz_config["style"]]
        elif section in palettes:
            palette = palettes[section]
        else:
            # Fallback by energy: high->chorus, mid->verse, low->bridge
            energy_peek = (
                float(analysis.get("energy_curve", [0.5])[0])
                if isinstance(analysis.get("energy_curve"), list) and analysis.get("energy_curve")
                else 0.5
            )
            if energy_peek > 0.65:
                palette = palettes["chorus"]
            elif energy_peek < 0.35:
                palette = palettes["bridge"]
            else:
                palette = palettes["abstract"]

        energy = (
            float(analysis.get("energy_curve", [0.5])[0])
            if isinstance(analysis.get("energy_curve"), list) and analysis.get("energy_curve")
            else 0.5
        )
        # Map 0-1 energy -> 1.2-1.6 contrast, 1.4-1.9 saturation
        contrast = 1.2 + energy * 0.4
        saturation = 1.4 + energy * 0.5
        # Use p2p for full-screen, beat-reactive via energy-driven eq
        vf_filter = f"[0:a]showwaves=s={width}x{height}:mode=p2p:rate={fps}:colors={palette}:scale=sqrt,format=yuv420p,eq=contrast={contrast:.2f}:saturation={saturation:.2f}:brightness=0.03[vid]"
        input_args = ["-i", audio_path]
        return [
            ffmpeg_cmd,
            "-y",
            *input_args,
            "-filter_complex",
            vf_filter,
            "-map",
            "[vid]",
            "-map",
            "0:a",
            *vcodec_args,
            *acodec_args,
            *duration_args,
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_path),
        ]

    async def _apply_ai_render_fallback(
        self,
        job: Job,
        audio_path: str,
        analysis: dict,
        viz_config: dict,
        fallback_info: dict[str, str | bool | None],
        method: str,
        ai_exc: Exception,
    ) -> dict[str, str | bool | None]:
        """Apply deterministic FFmpeg fallback when AI render fails.

        Selects a preset matching genre/energy/bpm/track_name, updates viz_config
        style accordingly, and returns updated fallback_info.
        """
        genre = str(job.params.get("genre", "")).strip() or None
        track_name = str(job.params.get("track_name", "")).strip() or None
        energy = analysis.get("energy_mean")
        if energy is None:
            envelope = analysis.get("amplitude_envelope") or []
            try:
                energy = sum(envelope) / len(envelope) if envelope else None
            except TypeError:
                energy = None
        bpm = analysis.get("tempo_bpm")
        preset = select_fallback_preset(genre=genre, energy=energy, bpm=bpm, track_name=track_name)
        logger.warning(
            "AI render failed for job %s (%s) -- falling back to preset '%s' via FFmpeg: %s",
            job.id,
            method,
            preset,
            repr(ai_exc),
        )
        await self._update_progress(
            job,
            0.5,
            f"ComfyUI unavailable -- using {preset} fallback",
        )
        # Override viz_config so the FFmpeg path picks a style that matches
        # the selected preset (waveform / spectrum / abstract).
        viz_config = dict(viz_config)
        viz_config["style"] = _FALLBACK_STYLE_MAP.get(preset, "waveform")
        return {
            "degraded": True,
            "visual_source_used": f"ffmpeg:{preset}",
            "fallback_reason": str(ai_exc)[:500],
        }

    async def _render_with_ffmpeg(
        self,
        job: Job,
        ffmpeg_cmd: str,
        audio_path: str,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        duration: float,
        analysis: dict,
        viz_config: dict,
        method: str = "visualization",
    ):
        """Render video using FFmpeg with visualization filters.

        Returns a dict with optional fallback metadata when the AI render
        degraded to the deterministic FFmpeg path.
        """
        fallback_info: dict[str, str | bool | None] = {
            "degraded": False,
            "visual_source_used": method,
            "fallback_reason": None,
        }

        if method in ("comfyui", "comfyui_wan_gguf"):
            try:
                if method == "comfyui":
                    await self._render_with_comfyui(
                        job, audio_path, output_path, width, height, duration, analysis
                    )
                else:
                    await self._render_with_comfyui_wan_gguf(
                        job, audio_path, output_path, width, height, duration, analysis
                    )
                fallback_info["visual_source_used"] = method
                await self._ensure_mp4_output(ffmpeg_cmd, output_path)
                return fallback_info
            except Exception as ai_exc:
                # AI render failed -- degrade to deterministic FFmpeg visualization
                # so the job completes instead of erroring out.
                return self._apply_ai_render_fallback(
                    job, audio_path, analysis, viz_config, fallback_info, method, ai_exc
                )

        return fallback_info

        # Encoding: use CRF for size/quality (was ultrafast -> 772MB for 4:24)
        # Add -t to respect requested duration (was rendering full 4:24 for every 5s request -> timeout)
        vcodec_args = [
            "-c:v",
            "libx264",
            "-crf",
            "23",
            "-preset",
            "fast",
            "-pix_fmt",
            "yuv420p",
            "-maxrate",
            "8M",
            "-bufsize",
            "16M",
        ]
        acodec_args = ["-c:a", "aac", "-b:a", "192k"]
        # Use -t to limit to requested duration (avoid 4:24 full render for 5s preview).
        # Applies at every length: without it a 90s request renders the whole song,
        # since "full" already resolves to the analysis duration upstream.
        duration_args = ["-t", str(duration)] if duration else []

        style = viz_config.get("style", "abstract")

        # For preview jobs without audio, generate a test pattern video
        if not audio_path:
            cmd = [
                ffmpeg_cmd,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"testsrc=duration={duration}:size={width}x{height}:rate={fps}",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:duration={duration}",
                *vcodec_args,
                *acodec_args,
                *duration_args,
                "-shortest",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        elif style == "waveform":
            vf_filter = f"[0:a]showwaves=s={width}x{height}:mode=cline:rate={fps}:colors=#8b5cf6|#06b6d4:scale=sqrt[vid]"
            input_args = ["-i", audio_path]
            cmd = [
                ffmpeg_cmd,
                "-y",
                *input_args,
                "-filter_complex",
                vf_filter,
                "-map",
                "[vid]",
                "-map",
                "0:a",
                *vcodec_args,
                *acodec_args,
                *duration_args,
                "-shortest",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        elif style == "spectrum":
            vf_filter = (
                f"[0:a]showspectrum=s={width}x{height}:mode=combined:color=intensity:scale=log[vid]"
            )
            input_args = ["-i", audio_path]
            cmd = [
                ffmpeg_cmd,
                "-y",
                *input_args,
                "-filter_complex",
                vf_filter,
                "-map",
                "[vid]",
                "-map",
                "0:a",
                *vcodec_args,
                *acodec_args,
                *duration_args,
                "-shortest",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        else:
            # abstract -- now energy/beat-reactive + genre-aware + efficient
            cmd = self._build_abstract_ffmpeg_cmd(
                ffmpeg_cmd=ffmpeg_cmd,
                audio_path=audio_path,
                width=width,
                height=height,
                fps=fps,
                duration=duration,
                viz_config=viz_config,
                vcodec_args=vcodec_args,
                acodec_args=acodec_args,
                duration_args=duration_args,
                job=job,
                analysis=analysis,
                output_path=output_path,
            )

        try:
            # Stream FFmpeg stderr to parse frame progress and update job
            import re

            total_frames = int(duration * fps) if duration and fps else 0
            # Windows: ensure Proactor for subprocess, fallback to to_thread if Selector is active
            # Use -progress pipe:1 for machine-readable, but we parse frame= lines from stderr
            try:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
            except NotImplementedError as _ne:
                # Fallback for SelectorEventLoop on Windows (uvicorn --reload) -> run in thread
                import subprocess as _sp

                def _run_ffmpeg():
                    result = _sp.run(
                        cmd, encoding="utf-8", errors="replace", capture_output=True, text=True
                    )
                    return result.returncode, result.stdout, result.stderr

                returncode, stdout_text, stderr_text = await asyncio.to_thread(_run_ffmpeg)
                # Mimic streaming progress: single update
                await self._update_progress(job, 0.9, "FFmpeg finished (thread fallback)")
                if returncode != 0:
                    tail = stderr_text[-1500:] if len(stderr_text) > 1500 else stderr_text
                    logger.error("FFmpeg full stderr (thread fallback):\n%s", stderr_text)
                    raise RuntimeError(f"FFmpeg failed: {tail}") from _ne
                # Ensure output exists
                if not Path(output_path).exists():
                    raise RuntimeError(
                        f"FFmpeg failed: output not created at {output_path}"
                    ) from _ne
                # Skip the rest of streaming logic - jump to completion
                await self._update_progress(job, 1.0, "Music video complete (thread fallback)")
                return fallback_info

            # Read stderr streaming (FFmpeg uses \r for progress, not \n) while process runs, update progress 0.5->1.0
            stderr_chunks = []
            frame_re = re.compile(r"frame=\s*(\d+)")
            time_re = re.compile(r"time=\s*(\d+):(\d+):(\d+\.\d+)")

            # Use mutable containers for closure state (avoids function attribute storage)
            last_prog = [0.5]
            last_prog_t = [0.5]

            async def _read_stderr():
                buffer = ""
                while True:
                    chunk = await process.stderr.read(1024)
                    if not chunk:
                        break
                    text = chunk.decode(errors="replace")
                    stderr_chunks.append(text)
                    buffer += text
                    # FFmpeg progress uses \r to overwrite line, so split on both \r and \n
                    parts = re.split(r"[\r\n]+", buffer)
                    # Keep last incomplete part in buffer
                    buffer = parts[-1]
                    for line in parts[:-1]:
                        if not line.strip():
                            continue
                        # Parse frame for progress
                        m = frame_re.search(line)
                        if m and total_frames > 0:
                            try:
                                frame = int(m.group(1))
                                frac = max(0.0, min(1.0, frame / max(1, total_frames)))
                                prog = 0.5 + 0.5 * frac
                                # Throttle updates: only every ~2% or 30 frames
                                if prog - last_prog[0] >= 0.02 or frame % 30 == 0:
                                    last_prog[0] = prog
                                    await self._update_progress(
                                        job,
                                        prog,
                                        f"Rendering frame {frame}/{total_frames} ({int(frac * 100)}%)",
                                    )
                            except Exception:
                                pass
                        else:
                            # Fallback: parse time=
                            tm = time_re.search(line)
                            if tm and duration:
                                try:
                                    h, mm, ss = tm.groups()
                                    secs = int(h) * 3600 + int(mm) * 60 + float(ss)
                                    frac = max(0.0, min(1.0, secs / max(1.0, duration)))
                                    prog = 0.5 + 0.5 * frac
                                    if prog - last_prog_t[0] >= 0.02:
                                        last_prog_t[0] = prog
                                        await self._update_progress(
                                            job,
                                            prog,
                                            f"Rendering {int(secs)}s / {int(duration)}s ({int(frac * 100)}%)",
                                        )
                                except Exception:
                                    pass

            async def _drain_stdout():
                # stdout is piped but unused; drain it concurrently or a
                # chatty child fills the pipe buffer and blocks on write,
                # deadlocking process.wait() inside the timeout gather.
                while await process.stdout.read(65536):
                    pass

            # Wait for process with timeout, concurrently reading stderr
            try:
                await asyncio.wait_for(
                    asyncio.gather(_read_stderr(), _drain_stdout(), process.wait()),
                    timeout=max(duration * 3, 90),
                )
            except TimeoutError:
                try:
                    process.kill()
                except Exception:
                    pass
                raise RuntimeError(
                    f"FFmpeg rendering timed out after {max(duration * 3, 90)}s"
                ) from None

            # Collect remaining stderr
            try:
                # Ensure process terminated
                await process.wait()
            except Exception:
                pass
            # Also collect stdout (not needed)
            try:
                await process.stdout.read() if process.stdout else b""
            except Exception:
                pass
            stderr_text = "".join(stderr_chunks)
            if process.returncode != 0:
                tail = stderr_text[-1500:] if len(stderr_text) > 1500 else stderr_text
                logger.error("FFmpeg full stderr:\n%s", stderr_text)
                raise RuntimeError(f"FFmpeg failed: {tail}")
        except TimeoutError:
            raise
        except Exception as e:
            # Surface any other error from streaming
            if "FFmpeg failed" in str(e) or "timed out" in str(e):
                raise
            raise RuntimeError(f"FFmpeg failed: {e}") from e

        return fallback_info

    async def _render_with_comfyui(
        self,
        job: Job,
        audio_path: str,
        output_path: Path,
        width: int,
        height: int,
        duration: float,
        analysis: dict,
    ) -> None:
        """Render video using ComfyUI AnimateDiff for AI-generated content."""
        await self._update_progress(job, 0.5, "Generating video with ComfyUI AnimateDiff...")

        try:
            from ..adapters.registry import adapter_registry

            adapter = adapter_registry.get("comfyui")
            if not adapter:
                raise RuntimeError("ComfyUI adapter not available")

            prompt = _enhance_prompt_for_section(
                job.params.get("prompt", "Music video visualization"),
                str(job.params.get("section", "")).strip() or None,
            )
            negative_prompt = job.params.get(
                "negative_prompt", "blurry, bad quality, distorted, static"
            )
            steps = int(job.params.get("steps", 10))
            cfg_scale = float(job.params.get("cfg_scale", 7.0))
            fps = int(job.params.get("fps", 8))
            # Cap at 32 for AnimateDiff single-pass (verified live) -- handler caps,
            # adapter also warns, but don't let a 240-frame preview request OOM-fail.
            num_frames = min(
                32, max(8, int(job.params.get("num_frames", max(8, int(duration * fps)))))
            )
            seed = int(job.params.get("seed", -1))
            motion_lora = str(job.params.get("motion_lora", "")).strip()
            motion_lora_strength = float(job.params.get("motion_lora_strength", 0.8))
            # Motion module: if selected model itself is a motion module, use it; else auto
            raw_model = str(job.params.get("model", "")).lower()
            motion_module = ""
            if any(kw in raw_model for kw in ["mm_sd", "mm-stabilized", "motion"]):
                motion_module = str(
                    job.params.get("ckpt_name", job.params.get("model", ""))
                ).strip()

            # Progress heartbeat -- ComfyUI sampling is opaque (no per-step callback),
            # so tick from 0.5->0.95 over the estimated time to avoid a frozen 14m bar.
            import time as _time

            _start = _time.time()
            _est = float(job.params.get("estimated_seconds", 300) or 300)

            async def _beat():
                while True:
                    await asyncio.sleep(5)
                    elapsed = _time.time() - _start
                    frac = min(0.95, 0.5 + 0.45 * (elapsed / max(1, _est)))
                    est_steps = int(job.params.get("steps", 8) or 8)
                    est_frames = int(job.params.get("num_frames", 80) or 80)
                    cur_step = (
                        min(est_steps, max(0, int(est_steps * (frac - 0.5) / 0.45)))
                        if frac > 0.5
                        else 0
                    )
                    cur_frame = (
                        min(est_frames, max(0, int(est_frames * (frac - 0.5) / 0.45)))
                        if frac > 0.5
                        else 0
                    )
                    job.params["current_step"] = cur_step
                    job.params["current_frame"] = cur_frame
                    await self._update_progress(
                        job, frac, f"Sampling... {int(elapsed)}s / ~{int(_est)}s"
                    )

            _beat_task = asyncio.create_task(_beat())
            try:
                result = await adapter.generate(
                    {
                        "prompt": prompt,
                        "negative_prompt": negative_prompt,
                        "steps": steps,
                        "cfg_scale": cfg_scale,
                        "width": width,
                        "height": height,
                        "seed": seed,
                        "sampler_name": "euler_ancestral",
                        "video": True,
                        "num_frames": num_frames,
                        "fps": fps,
                        "motion_module": motion_module,
                        "motion_lora": motion_lora,
                        "motion_lora_strength": motion_lora_strength,
                    }
                )

                video_path = result.get("video_path")
                if video_path and Path(video_path).exists():
                    import shutil

                    shutil.move(str(video_path), str(output_path))
                else:
                    raise RuntimeError("ComfyUI generation failed: no video path returned")
            finally:
                _beat_task.cancel()
                try:
                    await _beat_task
                except asyncio.CancelledError:
                    pass
        except ImportError:
            raise RuntimeError("ComfyUI adapter not available") from None
        except Exception as e:
            raise RuntimeError(f"ComfyUI generation failed: {e}") from e

    async def _render_with_comfyui_wan_gguf(
        self,
        job: Job,
        audio_path: str,
        output_path: Path,
        width: int,
        height: int,
        duration: float,
        analysis: dict,
    ) -> None:
        """Render video using ComfyUI Wan 2.2 TI2V-5B GGUF for 8GB VRAM."""
        await self._update_progress(job, 0.5, "Generating video with Wan 2.2 TI2V-5B GGUF...")

        import time as _time_wan

        _start_wan = _time_wan.time()
        _est_wan = float(job.params.get("estimated_seconds", 300) or 300)

        async def _beat_wan():
            while True:
                await asyncio.sleep(5)
                elapsed = _time_wan.time() - _start_wan
                frac = min(0.95, 0.5 + 0.45 * (elapsed / max(1, _est_wan)))
                est_steps = int(job.params.get("steps", 8) or 8)
                est_frames = int(job.params.get("num_frames", 80) or 80)
                cur_step = (
                    min(est_steps, max(0, int(est_steps * (frac - 0.5) / 0.45)))
                    if frac > 0.5
                    else 0
                )
                cur_frame = (
                    min(est_frames, max(0, int(est_frames * (frac - 0.5) / 0.45)))
                    if frac > 0.5
                    else 0
                )
                job.params["current_step"] = cur_step
                job.params["current_frame"] = cur_frame
                await self._update_progress(
                    job, frac, f"Sampling Wan... {int(elapsed)}s / ~{int(_est_wan)}s"
                )

        _beat_wan_task = asyncio.create_task(_beat_wan())

        try:
            from ..adapters.registry import adapter_registry
            from ..models.generation import VideoGenerationRequest

            adapter = adapter_registry.get("comfyui")
            if not adapter:
                raise RuntimeError("ComfyUI adapter not available")

            fps = min(60, max(1, int(job.params.get("fps", 8))))
            # Cap frames at the adapter contract (256) -- longer requests
            # OOM even GGUF on 8GB; the mux loop repeats the clip to duration.
            num_frames = min(
                256, max(8, int(job.params.get("num_frames", max(8, int(duration * fps)))))
            )
            raw_variant = str(job.params.get("model_variant", "gguf_q4")).lower()
            model_variant = (
                raw_variant
                if raw_variant in ("fp16", "gguf_q4", "gguf_q5", "standard")
                else "standard"
            )

            vreq = VideoGenerationRequest(
                prompt=_enhance_prompt_for_section(
                    job.params.get("prompt", "Music video visualization"),
                    str(job.params.get("section", "")).strip() or None,
                ),
                negative_prompt=job.params.get(
                    "negative_prompt", "blurry, bad quality, distorted, static"
                ),
                steps=int(job.params.get("steps", 10)),
                cfg_scale=float(job.params.get("cfg_scale", 7.0)),
                width=width,
                height=height,
                seed=int(job.params.get("seed", -1)),
                sampler="euler_ancestral",
                num_frames=num_frames,
                fps=fps,
                model_variant=model_variant,  # type: ignore[arg-type]
                ckpt_name=job.params.get("ckpt_name", ""),
            )
            result = await adapter.generate(vreq.to_adapter_params())

            video_path = result.get("video_path")
            if video_path and Path(video_path).exists():
                import shutil

                shutil.move(str(video_path), str(output_path))
            else:
                raise RuntimeError("Wan GGUF generation failed: no video path returned")
        except ImportError:
            raise RuntimeError("ComfyUI adapter not available") from None
        except Exception as e:
            raise RuntimeError(f"Wan GGUF generation failed: {e}") from e
        finally:
            _beat_wan_task.cancel()
            try:
                await _beat_wan_task
            except asyncio.CancelledError:
                pass


class MusicVideoPreviewHandler(MusicVideoHandler):
    """Handler for music video preview jobs (shorter, lower quality)."""

    async def process_job(self, job: Job) -> dict[str, Any]:
        """Process a preview job (5-second low-res draft)."""
        return await super().process_job(job)


# Handler instances
music_video_handler = MusicVideoHandler()
music_video_preview_handler = MusicVideoPreviewHandler()
