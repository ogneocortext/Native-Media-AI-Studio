"""
Audio analysis helpers, split out of app/api/audio.py.

Owns: the analysis-result builder (_build_analysis_result), the curve maths it
depends on, the visualization-suggestion heuristics, and section labelling
(heuristic plus the Ollama pass).

No routes live here. These are pure functions over an analysis result; the
endpoints stay in audio.py, which imports them. That is deliberate - unlike the
stem split, there is nothing to re-register in main.py, so the risk is confined
to import errors rather than to the route surface.

Extracted for size, not behaviour. tools/snapshot-audio-routes.py --check is
still the guard for the route surface, and note it cannot see this kind of
change at all: nothing here was a route.
"""

from __future__ import annotations

import json
import logging
import operator
from itertools import starmap
from typing import TYPE_CHECKING

from fastapi import HTTPException

from ..core.config import PROJECT_ROOT

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

# Mirrors audio.py: same value, same derivation. These must not drift, or the
# two modules will disagree about schema versions and where audio lives.
AUDIO_DIR = PROJECT_ROOT / "output" / "audio"

# Moved here from audio.py. It lives with _build_analysis_result, which is its
# only writer, so there is a single definition and a single bump point - audio.py
# imports it back for _analysis_is_stale, which reads it.
#
# Bump when the analysis payload changes shape, so cached results computed by an
# older analyzer are treated as stale instead of being served forever.
#
# Content-addressed uploads (sha256[:8] names) mean a re-upload of the same audio
# now hits the same cache entry every time, which is exactly what makes this
# necessary: without a version stamp, an entry written before a field existed
# would be served indefinitely and the field would never appear. That is the
# state the library was in - key detection was missing from every stored result.
#
# v2: added key detection (estimated_key, key_confidence, key_confidence_r,
#     key_runner_up, key_runner_up_r). Results stamped v1 or lower are stale.
# v3: every analyzer backend (sonara/madmom/librosa) now emits key detection
#     and Tier 2 chroma_frames; v2 sonara results lack them entirely.
# v4: section generation rewritten (T-VID-57) -- tiling, 60% split, relative
#     energy. Results stamped v3 or lower carry the old flat-100% chorus and
#     must be recomputed.
ANALYSIS_SCHEMA_VERSION = 4


def _is_downbeat(index: int, beats_per_bar: int = 4) -> bool:
    """Return True when this beat index is a strong downbeat.

    Meter-aware (beats_per_bar from beat regularity analysis), falling back to
    4/4 when unavailable. The single definition: audio.py used to carry a
    second, never-called copy (its only reader is the timing contract built
    here), which the duplicate-logic audit could not see because the function
    is below its token threshold.
    """
    return index % beats_per_bar == 0


# A phrase is 8 bars (T-VID-60). The beat-transition process treats phrase
# starts as the strongest structural anchors a join can land on.
_PHRASE_BARS = 8


def derive_bars_and_phrases(
    beat_times: list[float],
    downbeat_times: list[float] | None = None,
    beats_per_bar: int = 4,
) -> tuple[list[float], list[float]]:
    """Derive bar starts and phrase starts from the beat grid (T-VID-60).

    A bar starts every ``beats_per_bar`` beats (4/4 unless the analysis says
    otherwise); a phrase starts every ``_PHRASE_BARS`` bars. Bar starts are
    taken from ``downbeat_times`` when supplied (already bar-aligned and more
    reliable than re-slicing the beat list), else by slicing ``beat_times``
    every ``beats_per_bar``. Phrase starts are every ``_PHRASE_BARS``-th bar.

    Returns ``(bar_times, phrase_times)``, both rounded to 3 decimals. Empty
    inputs yield empty lists -- the contract carries no bars/phrases then, and
    consumers fall back to batch-1 behavior.
    """
    beats_per_bar = max(1, int(beats_per_bar))
    down = sorted(float(b) for b in (downbeat_times or []) if b >= 0)
    if down:
        bar_times = down
    else:
        beats = sorted(float(b) for b in (beat_times or []) if b >= 0)
        bar_times = beats[::beats_per_bar]
    phrase_times = bar_times[::_PHRASE_BARS]
    return (
        [round(float(t), 3) for t in bar_times],
        [round(float(t), 3) for t in phrase_times],
    )


def _check_backend_available(backend: str) -> None:
    """Raise 503 if the requested analysis backend is not installed."""
    from ..services.audio_analyzer import (
        LIBROSA_AVAILABLE,
        MADMOM_AVAILABLE,
        SONARA_AVAILABLE,
    )

    backend = (backend or "sonara").lower()
    if backend == "sonara" and not SONARA_AVAILABLE:
        raise HTTPException(status_code=503, detail="sonara not installed. Run: pip install sonara")
    if backend == "madmom" and not MADMOM_AVAILABLE:
        raise HTTPException(
            status_code=503, detail="madmom-infer not installed. Run: pip install madmom-infer"
        )
    if backend == "librosa" and not LIBROSA_AVAILABLE:
        raise HTTPException(
            status_code=503, detail="librosa not installed. Run: pip install librosa soundfile"
        )
    if backend not in ("sonara", "madmom", "librosa"):
        raise HTTPException(
            status_code=400,
            detail=f"Unknown backend: {backend}. Choose sonara, madmom, or librosa.",
        )


def _downsample_curve(curve, max_points):
    """Downsample a curve to at most `max_points` points via uniform sampling."""
    if not curve:
        return []
    if max_points < 2:
        return [curve[0]]
    if len(curve) <= max_points:
        return list(curve)
    indices = [int(round(i * (len(curve) - 1) / (max_points - 1))) for i in range(max_points)]
    return [curve[i] for i in indices]


def _rms_at_time(rms, sr, hop_length, time):
    if not rms:
        return 0.5
    frame = int(round(time * sr / hop_length))
    frame = max(0, min(frame, len(rms) - 1))
    return rms[frame]


_RESPONSE_SIZE_CONTRACT = """
Response-size contract for analysis payloads.
Historical bug: the full-resolution RMS envelope (~23k points on a 4-min
track) was emitted four times per response (~2.4 MB JSON) even though
``energy_curve`` is documented as "60-100 points for viz". Curves are now
downsampled once and reused; beats are capped at a level that covers long,
high-tempo tracks instead of silently dropping data at 800.
"""
_ENERGY_CURVE_POINTS = 100
_ENVELOPE_POINTS = 1024
_MAX_BEATS = 4000
# Spectral curves for visualization: 512 points keeps the payload small while
# preserving enough resolution for per-frame brightness/rolloff/noisiness lookups.
_SPECTRAL_POINTS = 512


def _build_analysis_result(
    result,
    unique_id: str,
    file_path: Path,
    analyzer,
) -> dict:
    """Build the standard analysis response dict from an AudioAnalysisResult."""
    tempo = result.beats.tempo_bpm if result.beats else 120.0
    duration = result.waveform.duration_seconds if result.waveform else 0.0
    beat_times_full = list(result.beats.beat_times) if result.beats else []
    onset_times_full = list(result.beats.onset_times) if result.beats else []
    confidence = result.beats.confidence if result.beats else 0.0
    envelope_full = list(result.waveform.amplitude_envelope) if result.waveform else []
    rms = result.waveform.rms_energy if result.waveform and result.waveform.rms_energy else []
    sr = result.waveform.sample_rate if result.waveform else 22050
    hop = analyzer.hop_length

    # Normalize raw RMS to 0..1 so BeatEvent.energy matches the shared contract
    # (it was previously raw RMS, i.e. ~0.05 instead of a 0-1 level).
    if rms:
        rms_peak = max(max(rms), 1e-10)
        rms_norm = [float(v) / rms_peak for v in rms]
    else:
        rms_norm = []

    sections = _generate_sections_from_analysis(
        duration=duration,
        tempo=tempo,
        beat_times=beat_times_full,
        onset_times=onset_times_full,
        rms_energy=rms,
        hop_length=analyzer.hop_length,
        sample_rate=sr,
    )

    # Downsample each curve exactly once and reuse it everywhere it appears.
    envelope = [round(float(v), 4) for v in _downsample_curve(envelope_full, _ENVELOPE_POINTS)]
    energy_curve = [
        round(float(v), 4) for v in _downsample_curve(envelope_full, _ENERGY_CURVE_POINTS)
    ]

    beat_times = [round(float(t), 3) for t in beat_times_full[:_MAX_BEATS]]
    beats_truncated = len(beat_times_full) > _MAX_BEATS
    downbeat_times = (
        [round(float(t), 3) for t in (result.beats.downbeat_times or [])[:1000]]
        if result.beats
        else []
    )
    from ..services.audio_analyzer import detect_meter

    meter = detect_meter(beat_times_full) if beat_times_full else 4
    bar_times, phrase_times = derive_bars_and_phrases(
        beat_times_full, downbeat_times, beats_per_bar=meter
    )
    spectral_summary = _spectral_summary(result)

    viz_suggestion = _suggest_visualization(
        tempo, duration, sections, envelope_full, spectral_summary
    )
    kinetic_suggestion = _suggest_kinetic_preset(tempo, sections)
    theme_suggestion = _suggest_theme_seed(sections, envelope_full)

    return {
        "tempo_bpm": round(float(tempo), 1),
        "duration_seconds": round(float(duration), 2),
        "beat_count": int(len(beat_times_full)),
        "beats_truncated": beats_truncated,
        "sections": sections,
        "beat_times": beat_times,
        "downbeat_times": downbeat_times,
        "bar_times": bar_times,
        "phrase_times": phrase_times,
        "onset_times": [round(float(t), 3) for t in onset_times_full[:800]],
        "energy_curve": energy_curve,
        "confidence": round(float(confidence), 3),
        "amplitude_envelope": envelope,
        "spectral": spectral_summary,
        # Full spectral curves for visualization (downsampled to keep payload small).
        # Consumers that only need timbre summary should continue using ``spectral``.
        "spectral_centroid": [
            round(float(v), 3)
            for v in _downsample_curve(list(result.waveform.centroid or []), _SPECTRAL_POINTS)
        ],
        "spectral_rolloff": [
            round(float(v), 3)
            for v in _downsample_curve(
                list(result.waveform.spectral_rolloff or []), _SPECTRAL_POINTS
            )
        ],
        "spectral_bandwidth": [
            round(float(v), 3)
            for v in _downsample_curve(
                list(result.waveform.spectral_bandwidth or []), _SPECTRAL_POINTS
            )
        ],
        "zero_crossing_rate": [
            round(float(v), 3)
            for v in _downsample_curve(
                list(result.waveform.zero_crossing_rate or []), _SPECTRAL_POINTS
            )
        ],
        "stored_path": str(file_path),
        "relative_path": _relative_audio_path(file_path),
        "job_id": unique_id,
        "metadata": result.metadata,
        # Key detection + Tier 2 chroma, produced by every analyzer backend
        # (audio_analyzer._key_and_chroma_features). Absent only when that
        # extraction failed; consumers treat missing as "no key data".
        "estimated_key": (result.key_analysis or {}).get("estimated_key"),
        "key_confidence": (result.key_analysis or {}).get("key_confidence"),
        "key_confidence_r": (result.key_analysis or {}).get("key_confidence_r"),
        "key_runner_up": (result.key_analysis or {}).get("key_runner_up"),
        "key_runner_up_r": (result.key_analysis or {}).get("key_runner_up_r"),
        "chroma_frames": (result.key_analysis or {}).get("chroma_frames"),
        # Timing contract for frontend + Remotion + AI agents
        "timing_contract": {
            "filename": file_path.name,
            "duration": round(float(duration), 2),
            "bpm": round(float(tempo), 1),
            "bpmConfidence": round(float(confidence), 3),
            "beats": [
                {
                    "time": bt,
                    "drumType": None,
                    "energy": round(float(_rms_at_time(rms_norm, sr, hop, bt)), 4),
                    # Meter-aware downbeat detection (replaces hardcoded 4/4).
                    "isDownbeat": _is_downbeat(i, meter),
                    "bpm": round(float(tempo), 1),
                }
                for i, bt in enumerate(beat_times)
            ],
            "sections": sections,
            "energyCurve": [
                {"time": round(float(i) * duration / max(len(energy_curve) - 1, 1), 3), "value": v}
                for i, v in enumerate(energy_curve)
            ],
            "amplitudeEnvelope": envelope,
        },
        # Visualization hints for AI/agent-driven preset generation
        "suggested_visualization": viz_suggestion.get("value"),
        "suggested_visualization_confidence": round(viz_suggestion.get("confidence", 0.0), 3),
        "suggested_visualization_candidates": _visualization_candidates(
            tempo, duration, sections, envelope_full, spectral_summary
        ),
        "suggested_kinetic_preset": kinetic_suggestion.get("value"),
        "suggested_kinetic_preset_confidence": round(kinetic_suggestion.get("confidence", 0.0), 3),
        "suggested_theme_seed": theme_suggestion.get("value"),
        "suggested_theme_seed_confidence": round(theme_suggestion.get("confidence", 0.0), 3),
        # Stamped here rather than at each call site so every producer of an
        # analysis (analyze, analyze-cuda, and anything added later) is covered
        # by one change. A cached result is only reusable while this matches
        # ANALYSIS_SCHEMA_VERSION - see _analysis_is_stale.
        "schema_version": ANALYSIS_SCHEMA_VERSION,
    }


def _relative_audio_path(file_path: Path) -> str:
    """Return the AUDIO_DIR-relative POSIX path, tolerating external paths."""
    try:
        return file_path.relative_to(AUDIO_DIR).as_posix()
    except ValueError:
        return file_path.name


def _spectral_summary(result) -> dict:
    """Compact spectral statistics (means), so agents can reason about timbre.

    Only a handful of numbers per track -- the full spectral curves stay in the
    analyzer's own JSON, never in this API payload.
    """
    wf = getattr(result, "waveform", None)
    if wf is None:
        return {}

    def _mean(values):
        vals = [float(v) for v in (values or []) if v is not None]
        if not vals:
            return None
        return round(sum(vals) / len(vals), 3)

    summary = {
        "centroid_mean": _mean(wf.centroid),
        "rolloff_mean": _mean(wf.spectral_rolloff),
        "bandwidth_mean": _mean(wf.spectral_bandwidth),
        "zcr_mean": _mean(wf.zero_crossing_rate),
    }
    return {k: v for k, v in summary.items() if v is not None}


def _suggest_visualization(
    tempo: float,
    duration: float,
    sections: list[dict],
    energy_curve: list[float],
    spectral: dict | None = None,
) -> dict:
    """Suggest a visualization style based on track characteristics.

    Returns ``{"value": str, "confidence": float}`` so callers can weight the
    suggestion instead of blindly applying it.
    """
    avg_energy = sum(energy_curve) / len(energy_curve) if energy_curve else 0.5
    has_chorus = any(s.get("type") == "chorus" for s in sections)
    spectral = spectral or {}

    # Spectral brightness: high centroid + rolloff -> bright/aggressive styles
    centroid_mean = spectral.get("centroid_mean")
    rolloff_mean = spectral.get("rolloff_mean")
    is_bright = (centroid_mean is not None and centroid_mean > 3000) or (
        rolloff_mean is not None and rolloff_mean > 8000
    )
    is_dark = (centroid_mean is not None and centroid_mean < 1500) and (
        rolloff_mean is not None and rolloff_mean < 5000
    )

    if avg_energy > 0.65 and tempo > 135:
        return {"value": "geometric", "confidence": 0.85}
    if avg_energy > 0.65 and tempo <= 135:
        return {"value": "pulse", "confidence": 0.8}
    if avg_energy > 0.45 and tempo > 120:
        return {"value": "particles", "confidence": 0.75}
    if avg_energy < 0.4 and tempo < 100:
        return {"value": "aurora", "confidence": 0.8}
    if has_chorus and avg_energy > 0.5:
        return {"value": "synthwave", "confidence": 0.7}
    if avg_energy < 0.35:
        return {"value": "cosmic", "confidence": 0.75}
    if tempo > 140:
        return {"value": "pulse", "confidence": 0.6}
    if tempo < 90:
        return {"value": "aurora", "confidence": 0.6}
    # Spectral tie-breaker for mid-energy tracks
    if is_bright:
        return {"value": "geometric", "confidence": 0.55}
    if is_dark:
        return {"value": "cosmic", "confidence": 0.55}
    return {"value": "geometric", "confidence": 0.5}


def _suggest_kinetic_preset(tempo: float, sections: list[dict]) -> dict:
    """Suggest a kinetic typography preset based on track characteristics.

    Returns ``{"value": str, "confidence": float}``.
    """
    has_chorus = any(s.get("type") == "chorus" for s in sections)
    if tempo > 140 and has_chorus:
        return {"value": "dubstep", "confidence": 0.85}
    if tempo > 130:
        return {"value": "cinematic", "confidence": 0.75}
    if tempo < 100:
        return {"value": "ambient", "confidence": 0.8}
    return {"value": "synthwave", "confidence": 0.6}


def _suggest_theme_seed(sections: list[dict], energy_curve: list[float]) -> dict:
    """Suggest a theme seed string for AI-driven color generation.

    Returns ``{"value": str, "confidence": float}``.
    """
    avg_energy = sum(energy_curve) / len(energy_curve) if energy_curve else 0.5
    if avg_energy > 0.7:
        return {"value": "neon", "confidence": 0.85}
    if avg_energy < 0.35:
        return {"value": "ethereal", "confidence": 0.8}
    return {"value": "balanced", "confidence": 0.6}


def _visualization_candidates(
    tempo: float,
    duration: float,
    sections: list[dict],
    energy_curve: list[float],
    spectral: dict | None = None,
) -> list[dict]:
    """Return a ranked shortlist of visualization candidates with confidence scores.

    The primary suggestion is always first; candidates let the frontend show
    alternatives or fall back gracefully when the top pick is missing from the
    preset catalog.
    """
    primary = _suggest_visualization(tempo, duration, sections, energy_curve, spectral)
    seen = {primary["value"]}
    candidates = [{"value": primary["value"], "confidence": primary["confidence"]}]

    # Add 1-2 fallback candidates from the same heuristic space.
    avg_energy = sum(energy_curve) / len(energy_curve) if energy_curve else 0.5
    has_chorus = any(s.get("type") == "chorus" for s in sections)
    fallbacks: list[tuple[str, float]] = []
    if avg_energy > 0.5 and tempo > 120:
        fallbacks.append(("pulse", 0.5))
    if has_chorus:
        fallbacks.append(("synthwave", 0.45))
    if avg_energy < 0.4:
        fallbacks.append(("aurora", 0.45))
    if tempo > 130:
        fallbacks.append(("geometric", 0.4))
    if avg_energy > 0.6:
        fallbacks.append(("particles", 0.4))

    for value, confidence in fallbacks:
        if value not in seen:
            candidates.append({"value": value, "confidence": confidence})
            seen.add(value)
        if len(candidates) >= 3:
            break

    return candidates


def _classify_section(
    i: int,
    num_sections: int,
    norm: float,
    mean_e: float,
    od: float,
    p33: float,
    p66: float,
) -> tuple[str, float]:
    """Classify a section's type and confidence from energy/position features.

    Mirrors the rules in _generate_sections_from_analysis:
    - First section: intro (high confidence)
    - Last section: outro (high confidence)
    - High energy/norm: chorus
    - Low energy/norm: bridge (mid + low onset density), pre-chorus (high OD),
      interlude/verse (low OD)
    - Mid energy: pre-chorus (high OD + interior), verse (otherwise)
    """
    if i == 0:
        return "intro", 0.9
    if i == num_sections - 1:
        return "outro", 0.9
    if norm >= 0.66 or mean_e >= p66:
        return "chorus", 0.8 + norm * 0.15
    if norm <= 0.33 or mean_e <= p33:
        mid_pos = i >= num_sections // 3 and i <= 2 * num_sections // 3
        if mid_pos and od < 0.4:
            return "bridge", 0.75
        if od > 0.6:
            return "pre-chorus", 0.7
        return "interlude" if mid_pos else "verse", 0.65
    if od > 0.65 and 0 < i < num_sections - 1:
        return "pre-chorus", 0.7
    return "verse", 0.75


def _generate_sections_from_analysis(
    duration: float,
    tempo: float,
    beat_times: list[float],
    onset_times: list[float],
    rms_energy: list[float],
    hop_length: int,
    sample_rate: int,
) -> list[dict]:
    """Energy-aware section generation from real librosa features.

    Guarantees on ANY input (T-VID-57):

    1. Sections tile ``[0, duration]`` exactly -- contiguous, no gaps, no
       overlaps, no zero-length entries.
    2. No single section spans more than ~60% of the track unless the RMS
       envelope genuinely supports it; ambiguous energy is split at
       phrase-scale boundaries (multiples of 8 bars from the beat grid) and
       the resulting sections carry low confidence rather than asserting one
       flat chorus.
    3. Section energy is relative to the track's own envelope
       (percentile-based), never a flat 100% plateau.
    4. Boundaries snap to beats (the positional priors may stay, but they do
       not override rules 1-3).

    The section dict shape is FROZEN: ``{type, start, end, energy, confidence}``.
    """
    if duration <= 0:
        return [{"type": "full", "start": 0.0, "end": 10.0, "energy": 0.5, "confidence": 0.5}]

    # Tempo-proportional beat-snap tolerance: half a beat, capped at 0.6 s.
    beat_tolerance = min(0.6, (60.0 / max(tempo, 1.0)) * 0.5) if tempo > 0 else 0.6

    def _snap_to_beat(t: float) -> float:
        if not beat_times:
            return t
        nearest = min(beat_times, key=lambda b: abs(b - t))
        return nearest if abs(nearest - t) < beat_tolerance else t

    def _rms_mean(t_start: float, t_end: float) -> float:
        if not rms_energy or duration <= 0:
            return 0.0
        idx_s = max(0, min(int((t_start / duration) * len(rms_energy)), len(rms_energy) - 1))
        idx_e = max(idx_s + 1, min(int((t_end / duration) * len(rms_energy)), len(rms_energy)))
        window = rms_energy[idx_s:idx_e]
        return float(sum(window) / len(window)) if window else 0.0

    def _onset_density(t_start: float, t_end: float) -> int:
        if not onset_times:
            return 0
        return sum(1 for ot in onset_times if t_start <= ot <= t_end)

    # Phrase length for splitting an over-long section: 8 bars of 4 beats.
    beat_dur = (60.0 / tempo) if tempo > 0 else 0.5
    phrase_len = beat_dur * 32.0  # 8 bars * 4 beats

    # --- Step 1: candidate boundaries from onset density + energy change. ---
    candidate_bounds = [0.0]
    if onset_times and rms_energy and len(rms_energy) >= 10:
        num_bins = max(4, min(32, int(duration / 5)))
        bin_dur = duration / num_bins
        onset_counts = [_onset_density(i * bin_dur, (i + 1) * bin_dur) for i in range(num_bins)]
        max_onset = max(onset_counts) if onset_counts else 1

        energy_deltas = [0.0]
        for i in range(1, len(rms_energy)):
            energy_deltas.append(abs(rms_energy[i] - rms_energy[i - 1]))

        for i in range(1, num_bins - 1):
            t_mid = (i + 0.5) * bin_dur
            od_score = onset_counts[i] / max_onset if max_onset > 0 else 0.0
            ed_score = 0.0
            idx_start = max(0, int((i * bin_dur / duration) * len(rms_energy)))
            idx_end = min(len(energy_deltas), int(((i + 1) * bin_dur / duration) * len(rms_energy)))
            if idx_end > idx_start:
                ed_score = sum(energy_deltas[idx_start:idx_end]) / (idx_end - idx_start)
                ed_score = min(1.0, ed_score * 10.0)
            score = 0.6 * od_score + 0.4 * ed_score
            if score > 0.25:
                candidate_bounds.append(_snap_to_beat(t_mid))

    candidate_bounds.append(duration)
    candidate_bounds = sorted({round(b, 2) for b in candidate_bounds if 0.0 <= b <= duration})

    # --- Step 2: enforce a minimum section duration by merging. ---
    min_sec_dur = max(4.0, 60.0 / max(tempo, 1.0) * 4) if tempo > 0 else 8.0
    merged = [candidate_bounds[0]]
    for b in candidate_bounds[1:]:
        if b - merged[-1] >= min_sec_dur:
            merged.append(b)
        else:
            merged[-1] = round(b, 2)
    if merged[-1] < duration:
        merged.append(duration)
    if len(merged) < 2:
        merged = [0.0, float(duration)] if duration > 0 else [0.0, 0.0]

    # --- Step 3: split any section longer than 60% of the track. ---
    # A single section spanning most of the track is the reported failure (a
    # flat 89% "chorus"). Split it at phrase boundaries from the beat grid so
    # the pieces are musically meaningful. The pieces are marked low
    # confidence downstream because the split is a fallback, not evidence.
    max_section_len = duration * 0.6
    split_bounds: list[float] = [merged[0]]
    forced_split = False
    for i in range(len(merged) - 1):
        seg_start, seg_end = merged[i], merged[i + 1]
        if seg_end - seg_start > max_section_len and phrase_len > 0:
            forced_split = True
            t = seg_start + phrase_len
            while t < seg_end - 1e-6:
                snapped = _snap_to_beat(t)
                if seg_start < snapped < seg_end:
                    split_bounds.append(round(snapped, 2))
                t += phrase_len
        split_bounds.append(seg_end)
    merged = sorted({round(b, 2) for b in split_bounds if 0.0 <= b <= duration})
    if len(merged) < 2:
        merged = [0.0, float(duration)]

    all_energies = list(starmap(_rms_mean, zip(merged, merged[1:], strict=False)))

    # --- Step 4: cap the section count for the wizard UI (8 max). ---
    if len(merged) > 9:
        keep = [0.0, duration]
        interior = list(range(1, len(merged) - 1))

        def _boundary_score(idx: int) -> float:
            prev = abs(all_energies[idx] - all_energies[idx - 1]) if idx > 0 else 0.0
            nxt = (
                abs(all_energies[idx] - all_energies[idx + 1])
                if idx < len(all_energies) - 1
                else 0.0
            )
            return prev + nxt

        interior.sort(key=_boundary_score, reverse=True)
        for idx in interior[:6]:
            keep.append(merged[idx])
        keep = sorted(set(keep))
        merged = keep
        all_energies = list(starmap(_rms_mean, zip(merged, merged[1:], strict=False)))

    # --- Step 4b: re-split any section the cap re-created over 60%. ---
    # Capping keeps the highest-contrast interior boundaries, which can
    # leave a long low-contrast tail; split it at phrase boundaries too so
    # rule 2 holds after the cap, not just before it.
    max_section_len = duration * 0.6
    resplit: list[float] = [merged[0]]
    for i in range(len(merged) - 1):
        seg_start, seg_end = merged[i], merged[i + 1]
        if seg_end - seg_start > max_section_len and phrase_len > 0:
            forced_split = True
            t = seg_start + phrase_len
            while t < seg_end - 1e-6:
                snapped = _snap_to_beat(t)
                if seg_start < snapped < seg_end:
                    resplit.append(round(snapped, 2))
                t += phrase_len
        resplit.append(seg_end)
    merged = sorted({round(b, 2) for b in resplit if 0.0 <= b <= duration})
    if len(merged) < 2:
        merged = [0.0, float(duration)]
    all_energies = list(starmap(_rms_mean, zip(merged, merged[1:], strict=False)))

    # --- Step 5: classify each section against the track's own envelope. ---
    sections: list[dict] = []
    emin, emax = (min(all_energies), max(all_energies)) if all_energies else (0.0, 0.0)
    erange = (emax - emin) or 1.0
    sorted_e = sorted(all_energies)
    p33 = sorted_e[len(sorted_e) // 3] if sorted_e else 0
    p66 = sorted_e[(len(sorted_e) * 2) // 3] if sorted_e else 0
    onset_densities = list(starmap(_onset_density, zip(merged, merged[1:], strict=False)))
    max_onset = max(onset_densities) if onset_densities else 1
    num_sections = len(merged) - 1
    # A flat envelope (no meaningful energy contrast) makes every confidence
    # low -- the boundaries are positional, not evidence.
    flat_envelope = (emax - emin) < 0.05

    for i in range(num_sections):
        s, e = merged[i], merged[i + 1]
        mean_e = all_energies[i]
        od = onset_densities[i] / max_onset if max_onset > 0 else 0
        norm = (mean_e - emin) / erange  # 0..1 relative to THIS track
        typ, confidence = _classify_section(i, num_sections, norm, mean_e, od, p33, p66)

        # Relative energy, capped below 1.0 so a loud track is not a flat
        # 100% plateau (rule 3). Chorus/drop read a touch hotter.
        ui_energy = round(
            min(
                0.95,
                max(0.05, (norm * 0.7 + 0.3) if typ in ("chorus", "drop") else norm * 0.6 + 0.2),
            ),
            3,
        )
        if flat_envelope or forced_split:
            confidence = min(confidence, 0.55)

        sections.append(
            {
                "type": typ,
                "start": round(float(s), 2),
                "end": round(float(e), 2),
                "energy": ui_energy,
                "confidence": round(min(1.0, confidence), 2),
            }
        )

    # --- Step 6: guarantee exact tiling (rule 1), last write wins. ---
    # Rebuild boundaries from scratch so no gap/overlap/zero-length survives.
    edges = [0.0]
    for sec in sections:
        edges.append(max(edges[-1], min(float(duration), float(sec["end"]))))
    edges[-1] = float(duration)
    for i, sec in enumerate(sections):
        sec["start"] = round(edges[i], 2)
        sec["end"] = round(edges[i + 1], 2)
    # Drop any zero-length section that rounding produced.
    sections = [sec for sec in sections if sec["end"] > sec["start"]]
    if not sections:
        sections = [
            {
                "type": "full",
                "start": 0.0,
                "end": round(float(duration), 2),
                "energy": 0.5,
                "confidence": 0.5,
            }
        ]
    # Close any residual gap at the tail after a drop.
    if sections[-1]["end"] < round(float(duration), 2):
        sections[-1]["end"] = round(float(duration), 2)

    return sections


# Seconds allowed per model in the section-refinement chain.
#
# Sections are a semantic refinement over a heuristic that already works, so
# the LLM must never dominate the request. Measured on a GTX 1070 Ti: the
# configured default answers in 16s warm and ~89s cold; deepseek-r1:7b ran
# 89s and qwen3.5:4b exceeded 120s. A 12s budget means a cold model is dropped
# and the heuristic stands, instead of holding the request open.
_SECTION_LLM_TIMEOUT = 12


def _section_models(default_model: str) -> list[str]:
    """Models to try for section labelling, cheapest first.

    The configured default leads, then small fast fallbacks that are actually
    installed on this workstation (queried from ``/api/tags``). Models that
    report only ``decision`` capability (Ollama 0.35+ decision models) are
    excluded -- they are poor fits for fixed-schema JSON tasks. deepseek-r1:7b
    is not in the chain: it is a reasoning model, measured 89s cold, and a poor
    fit for fixed-schema JSON.

    The caller (``_generate_sections_llm``) filters further at runtime by
    checking each model's capabilities via ``/api/show``.
    """
    ordered = [
        default_model,
        "gemma4:e2b-it-qat",
        "llama3.2:3b",
        "bonsai-2:4b",
        "qwen3.5:4b",
    ]
    # De-duplicate, preserving order - default_model may already be one of these.
    seen: set[str] = set()
    return [m for m in ordered if m and not (m in seen or seen.add(m))]


async def _section_models_installed(default_model: str) -> list[str]:
    """Like ``_section_models`` but filters to models actually installed.

    Queries ``/api/tags`` for the installed model list and only returns
    candidates that are present, de-duplicating and preserving the preferred
    order. Falls back to the static list if the tag query fails.
    """
    from ..core import ollama_client as _oc

    try:
        installed = await _oc.list_models(timeout=5)
        if installed is None:
            return _section_models(default_model)
        installed_names = {m.get("name", "") for m in installed if isinstance(m, dict)}
        static = _section_models(default_model)
        return [m for m in static if m in installed_names] or _section_models(default_model)
    except Exception:
        return _section_models(default_model)


def _validate_llm_sections(secs: list[dict], duration: float) -> list[dict] | None:
    """Validate and normalize LLM section output.

    Returns a cleaned list of section dicts, or None if validation fails.
    """
    valid_types = (
        "intro",
        "verse",
        "chorus",
        "bridge",
        "outro",
        "pre-chorus",
        "drop",
    )
    out: list[dict] = []
    for s in secs:
        if not isinstance(s, dict):
            continue
        typ = str(s.get("type", "verse")).lower()
        if typ not in valid_types:
            typ = "verse"
        out.append(
            {
                "type": typ,
                "start": round(float(s.get("start", 0)), 2),
                "end": round(float(s.get("end", duration)), 2),
                "energy": round(max(0.05, min(1.0, float(s.get("energy", 0.5)))), 3),
            }
        )
    if not out:
        return None
    out.sort(key=operator.itemgetter("start"))
    out[0]["start"] = 0.0
    out[-1]["end"] = round(duration, 2)
    return out


async def _generate_sections_llm(
    duration: float,
    tempo: float,
    beat_times: list[float],
    rms_energy: list[float],
    lyrics_hint: str = "",
) -> list[dict] | None:
    """Try LLM (deepseek-r1:7b -> qwen3.5:4b fallback) to label sections semantically.
    Returns None on failure so caller can fall back to heuristic."""
    from ..core.config import config as app_config

    # Summarize energy curve (downsample to ~20 points for prompt)
    if rms_energy and len(rms_energy) > 20:
        step = len(rms_energy) / 20
        sampled = [rms_energy[int(i * step)] for i in range(20)]
    else:
        sampled = rms_energy or []
    energy_str = ", ".join(f"{v:.2f}" for v in sampled[:20])
    beat_count = len(beat_times)
    sys = (
        "You are a music structure analyzer. Given tempo, beat count, duration and "
        "normalized RMS energy curve (0-1, 20 samples over track), output ONLY JSON: "
        '{"sections":[{"type":"intro|verse|chorus|bridge|outro","start":0.0,"end":12.5,"energy":0.7}]} '
        "Rules: 4-8 sections, chronological, non-overlapping, cover 0..duration, "
        "energy 0-1 correlates with loudness. Use chorus for peaks, intro/outro for edges."
    )
    user = f"tempo: {tempo:.1f} BPM, beats: {beat_count}, duration: {duration:.1f}s, energy: [{energy_str}]{' lyrics: ' + lyrics_hint[:200] if lyrics_hint else ''}"
    from ..core import ollama_client as _oc
    from ..core.text import strip_code_fences

    for model in await _section_models_installed(app_config.default_model):
        try:
            # think=false is the single biggest win in this call. Measured on
            # Ollama 0.35.0 with gemma4:e2b-it-qat on a GTX 1070 Ti: the
            # identical request took 39.5s and returned content_len=0 with
            # thinking=1738 chars, and 0.6s with think=false and content
            # length 67. The model spends the whole budget reasoning about a
            # task that needs no reasoning, then answers.
            #
            # /api/chat honors think; /api/generate does not reliably.
            # See docs/knowledge-library/ai/ollama-thinking-structured-outputs.md.
            content = await _oc.chat_content(
                [{"role": "system", "content": sys}, {"role": "user", "content": user}],
                model=model,
                # Kept short deliberately: a cold model load measured ~89s, and
                # sections are a nice-to-have refinement over a solid heuristic,
                # so a slow model must degrade to the fallback quickly rather
                # than hold the request open.
                timeout=_SECTION_LLM_TIMEOUT,
                think=False,
                extra={
                    "format": "json",
                    "options": {"temperature": 0.2, "num_ctx": 4096},
                },
            )
            if not content:
                continue
            parsed = json.loads(strip_code_fences(content))
            secs = parsed.get("sections") if isinstance(parsed, dict) else parsed
            if isinstance(secs, list) and 2 <= len(secs) <= 8:
                out = _validate_llm_sections(secs, duration)
                if out:
                    return out
        except Exception:
            continue
    return None


async def _apply_llm_sections(analysis_result: dict, result, rms_energy: list[float]) -> None:
    """Best-effort LLM section refinement. Mutates `analysis_result["sections"]` on success."""
    try:
        llm_secs = await _generate_sections_llm(
            analysis_result["duration_seconds"],
            analysis_result["tempo_bpm"],
            result.beats.beat_times,
            rms_energy,
        )
        if llm_secs:
            analysis_result["sections"] = llm_secs
    except Exception as e:
        # Best-effort: keep the fallback sections on any failure, but surface
        # the reason so silent LLM degradations remain debuggable.
        logger.debug("LLM section refinement failed, using fallback sections: %s", e, exc_info=True)


def _fmt_chapter_time(seconds: float) -> str:
    """YouTube chapter timestamp: ``H:MM:SS`` (or ``M:SS`` under an hour)."""
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _sections_to_chapters(sections: list[dict], duration: float | None) -> tuple[list[dict], int]:
    """Fold analysis sections into YouTube-rule chapters.

    Returns ``(chapters, raw_section_count)`` where each chapter is
    ``{time, start, end, label, line}``. Chapters need >= 10 s each; the
    first must sit at 0:00 and there must be >= 3 for YouTube to render
    them -- callers check ``meets_youtube_rules`` on the count.
    """
    secs = sorted(
        (
            {
                "type": s.get("type") or "section",
                "start": float(s.get("start") or 0),
                "end": float(s.get("end") or 0),
            }
            for s in sections
            if s.get("end") is not None and float(s.get("end")) > float(s.get("start") or 0)
        ),
        key=operator.itemgetter("start"),
    )
    chapters = []
    for s in secs:
        if chapters and s["end"] - s["start"] < 10:
            chapters[-1]["end"] = s["end"]
            continue
        chapters.append(dict(s))

    # YouTube requires the first chapter at 0:00 and >= 3 chapters total.
    if chapters and chapters[0]["start"] > 0.01:
        chapters.insert(0, {"type": "intro", "start": 0.0, "end": chapters[0]["start"]})
    if duration and chapters[-1]["end"] < duration - 0.5:
        chapters.append({"type": "outro", "start": chapters[-1]["end"], "end": duration})

    usable = [c for c in chapters if c["end"] - c["start"] >= 10]
    result = []
    if len(usable) >= 3:
        for i, c in enumerate(usable):
            label = (c["type"] or "section").replace("_", " ").title()
            if i == 0 and c["start"] <= 0.01:
                label = "Intro"
            result.append(
                {
                    "time": _fmt_chapter_time(c["start"]),
                    "start": round(c["start"], 2),
                    "end": round(c["end"], 2),
                    "label": label,
                    "line": f"{_fmt_chapter_time(c['start'])} {label}",
                }
            )
    return result, len(secs)
