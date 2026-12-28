"""Chiptune API — tracker-pattern chip-music renderer (T-MUS-06).

Wraps packages/backend/app/api/chiptune.py: .chip pattern in, WAV + piano-roll preview out
under output/audio/ (Media Library contract). PREVIEW-FIRST is enforced
by offering a roll-only mode before the full render.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..core.chiptune_hardware import get_system_spec
from ..core.config import OUTPUT_DIR, PROJECT_ROOT

# Ensure tools module is importable
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if TYPE_CHECKING:
    from pathlib import Path

router = APIRouter(prefix="/api/chiptune", tags=["Chiptune"])

PATTERNS_DIR = PROJECT_ROOT / "assets" / "chiptune"

_chip = None


def _load():
    """Lazy-import tools.chiptune.chiptune (tools/chiptune/ module, numpy/scipy deps)."""
    global _chip
    if _chip is not None:
        return _chip
    try:
        import tools.chiptune.chiptune as chip
    except ImportError as e:
        raise HTTPException(
            status_code=503,
            detail=f"chiptune engine unavailable: {e}",
        ) from e
    _chip = chip
    return chip


def _out_rel(path: Path) -> str:
    """Path relative to the /output mount so UI URLs resolve."""
    try:
        return str(path.relative_to(OUTPUT_DIR))
    except ValueError:
        return str(path.relative_to(PROJECT_ROOT))


def _clean_name(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")
    return stem or "chiptune"


def _jsonable(obj: Any) -> Any:
    """Metrics dicts carry numpy scalars — coerce for JSON encoding."""
    import numpy as np

    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


class RenderRequest(BaseModel):
    pattern: str | None = Field(
        default=None, description=".chip pattern text; omit to use the demo"
    )
    demo: bool = Field(default=False, description="use the built-in demo pattern")
    name: str = Field(default="chiptune", description="output file stem")
    system: str = Field(default="file", description="preset name, or 'all' for every system")
    core: str | None = Field(
        default=None, description="render core: 'behavioral' (default), 'nuked-opn2' (experimental)"
    )
    transpose: int = Field(default=0, description="semitone shift")
    tempo: float | None = Field(default=None, description="BPM override")
    preview: bool = Field(
        default=False,
        description="roll-only mode: piano-roll PNG + pattern metrics, no WAV",
    )
    loudness: float = Field(default=-20.0, description="integrated LUFS target")


@router.get("/systems")
async def list_systems() -> dict[str, Any]:
    chip = _load()
    return {
        "systems": [
            {"name": k, "label": v["label"], "voices": len(v["channels"])}
            for k, v in chip.SYSTEMS.items()
        ]
    }


@router.get("/demo")
async def get_demo() -> dict[str, Any]:
    chip = _load()
    return {"pattern": chip.DEMO}


@router.post("/import-midi")
async def import_midi_endpoint(file: UploadFile) -> dict[str, Any]:
    """MIDI upload -> .chip text (v1: top note per cell, constant tempo)."""
    chip = _load()
    if not (file.filename or "").lower().endswith((".mid", ".midi")):
        raise HTTPException(status_code=400, detail="expected a .mid/.midi file")
    # Sanitize filename to prevent path traversal
    safe_name = _clean_name(file.filename or "import.mid")
    tmp = PROJECT_ROOT / "output" / "tmp" / f"chiptune-import-{safe_name}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(await file.read())
    try:
        return {"pattern": chip.import_midi(tmp), "source": file.filename}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"midi import failed: {e}") from e
    finally:
        tmp.unlink(missing_ok=True)


@router.post("/render")
async def render_pattern(req: RenderRequest) -> dict[str, Any]:
    chip = _load()
    if req.pattern is not None:
        text = req.pattern
    elif req.demo or not req.pattern:
        text = chip.DEMO
    else:
        raise HTTPException(status_code=400, detail="provide pattern or demo=true")

    try:
        pat = chip.parse_chip(text)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if req.transpose:
        chip.transpose_pattern(pat, req.transpose)
    if req.tempo:
        pat.tempo = req.tempo

    # "file" (the UI default) means the pattern's own system; the raw
    # value is not a SYSTEMS key and must be translated, not rejected.
    if req.system == "all":
        systems = list(chip.SYSTEMS)
    elif req.system in (None, "", "file"):
        systems = [pat.system]
    else:
        # Resolve alias to canonical system name
        try:
            resolved = get_system_spec(req.system).name
        except ValueError:
            resolved = req.system
        systems = [resolved]
    bad = [s for s in systems if s not in chip.SYSTEMS]
    if bad:
        raise HTTPException(
            status_code=400,
            detail=f"unknown system(s): {bad}; see GET /api/chiptune/systems",
        )

    name = _clean_name(req.name)
    out_dir = chip.OUT_DIR
    results = []
    errors = []
    for sysname in systems:
        try:
            if req.preview:
                # PREVIEW-FIRST: roll + pattern metrics only, no audio.
                roll_path = out_dir / f"{name}-{sysname}.roll.png"
                chip.render_roll(pat, sysname, roll_path)
                metrics = chip.pattern_report(pat, sysname)
                results.append(
                    {
                        "system": sysname,
                        "roll": _out_rel(roll_path),
                        "metrics": _jsonable(metrics),
                    }
                )
                continue

            pcm, sr = chip.render(pat, system_name=sysname, core=req.core)
            pcm, loud_info = chip.normalize_loudness(pcm, sr, req.loudness)
            suffix = "" if sysname == pat.system and req.system != "all" else f"-{sysname}"
            wav_path = out_dir / f"{name}{suffix}.wav"
            chip.write_wav(wav_path, pcm, sr)
            roll_path = wav_path.with_suffix(".roll.png")
            chip.render_roll(pat, sysname, roll_path)
            # Render record: reproducibility sidecar next to the WAV.
            record = {
                "tool": "chiptune",
                "version": 1,
                "created_at": datetime.now(UTC).isoformat(),
                "name": name,
                "system": sysname,
                "song": {
                    "order": pat.order or None,
                    "patterns": sorted(pat.patterns) or None,
                    "tempo": pat.tempo,
                    "swing": pat.swing,
                    "transpose": req.transpose,
                    "tempo_override": req.tempo,
                    "vibrato": pat.vibrato or None,
                    "filter": pat.filter,
                    "ringmod": pat.ringmod or None,
                    "waves": pat.waves or None,
                },
                "output": {
                    "wav": _out_rel(wav_path),
                    "roll": _out_rel(roll_path),
                    "duration_s": round(len(pcm) / sr, 3),
                    "sample_rate": sr,
                },
                "loudnorm": loud_info,
            }
            wav_path.with_suffix(".render.json").write_text(
                json.dumps(_jsonable(record), indent=2), encoding="utf-8"
            )
            results.append(
                {
                    "system": sysname,
                    "wav": _out_rel(wav_path),
                    "roll": _out_rel(roll_path),
                    "record": _out_rel(wav_path.with_suffix(".render.json")),
                    "loudnorm": _jsonable(loud_info),
                    "metrics": _jsonable(chip.pattern_report(pat, sysname)),
                    "signal": _jsonable(chip.signal_report(pcm, sr)),
                }
            )
        except Exception as e:  # noqa: BLE001 — per-system isolation
            errors.append({"system": sysname, "error": str(e)})

    return {"name": name, "preview": req.preview, "results": results, "errors": errors}


# --- Pattern library: .chip sources as project data (T-MUS-06 seam) -------


def _pattern_path(name: str) -> Path:
    stem = _clean_name(name)
    path = (PATTERNS_DIR / f"{stem}.chip").resolve()
    try:
        path.relative_to(PATTERNS_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid pattern name") from None
    return path


@router.get("/patterns")
async def list_patterns() -> dict[str, Any]:
    if not PATTERNS_DIR.exists():
        return {"patterns": []}
    return {
        "patterns": [
            {"name": p.stem, "size": p.stat().st_size, "modified": p.stat().st_mtime}
            for p in sorted(PATTERNS_DIR.glob("*.chip"))
        ]
    }


@router.get("/patterns/{name}")
async def get_pattern(name: str) -> dict[str, Any]:
    path = _pattern_path(name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="pattern not found")
    return {"name": path.stem, "pattern": path.read_text(encoding="utf-8")}


class SavePatternRequest(BaseModel):
    pattern: str = Field(min_length=1)


@router.put("/patterns/{name}")
async def save_pattern(name: str, req: SavePatternRequest) -> dict[str, Any]:
    chip = _load()
    try:
        chip.parse_chip(req.pattern)  # reject unparseable sources
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"invalid .chip: {e}") from e
    path = _pattern_path(name)
    PATTERNS_DIR.mkdir(parents=True, exist_ok=True)
    # Atomic write: write to temp file then rename
    tmp_path = path.with_suffix(".chip.tmp")
    tmp_path.write_text(req.pattern, encoding="utf-8")
    tmp_path.replace(path)
    return {"name": path.stem, "saved": _out_rel(path)}


@router.delete("/patterns/{name}")
async def delete_pattern(name: str) -> dict[str, Any]:
    path = _pattern_path(name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="pattern not found")
    path.unlink()
    return {"name": path.stem, "deleted": True}
