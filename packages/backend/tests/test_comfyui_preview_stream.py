"""
Unit tests for the ComfyUI live preview stream (T-PLT-160).

The Image Generation page has a "Live Preview" card that polls
``/api/integrations/comfyui/preview/{prompt_id}`` while a job runs, but that
endpoint read ComfyUI's history — which is only written after a prompt
finishes — so no frame could ever arrive mid-run and the page showed a
spinner until the final image landed. The fix listens to ComfyUI's
websocket instead: it broadcasts a ``progress`` text message per step and,
with a preview method enabled (the Studio launcher passes
``--preview-method auto``), a binary preview frame per step.

These tests run without ComfyUI; they exercise the pure frame parser and
the attribution cache in ``app.core.comfyui_client``.
"""

from __future__ import annotations

import json
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.comfyui_client import PreviewStreamCache, parse_preview_binary

JPEG_BYTES = b"\xff\xd8\xff\xe0fake-jpeg"
PNG_BYTES = b"\x89PNG\r\n\x1a\nfake-png"


def classic_frame(image_format: int, image: bytes) -> bytes:
    return struct.pack(">II", 1, image_format) + image


def metadata_frame(image_format: int, image: bytes, meta: dict) -> bytes:
    meta_bytes = json.dumps(meta).encode()
    return (
        struct.pack(">II", 4, image_format)
        + struct.pack(">I", len(meta_bytes))
        + meta_bytes
        + image
    )


def progress(prompt_id: str, value: int, max_steps: int) -> dict:
    return {
        "type": "progress",
        "data": {"value": value, "max": max_steps, "prompt_id": prompt_id, "node": "3"},
    }


def progress_no_prompt_id(value: int, max_steps: int) -> dict:
    """ComfyUI's real progress ws messages omit ``prompt_id``; the cache must
    attribute them to the most recently seen prompt (_current_prompt_id)."""
    return {"type": "progress", "data": {"value": value, "max": max_steps, "node": "3"}}


class TestParsePreviewBinary:
    def test_classic_jpeg_frame(self):
        parsed = parse_preview_binary(classic_frame(1, JPEG_BYTES))
        assert parsed == ("image/jpeg", JPEG_BYTES, None)

    def test_classic_png_frame(self):
        parsed = parse_preview_binary(classic_frame(2, PNG_BYTES))
        assert parsed == ("image/png", PNG_BYTES, None)

    def test_metadata_frame_carries_prompt_id(self):
        parsed = parse_preview_binary(
            metadata_frame(1, JPEG_BYTES, {"prompt_id": "p-1", "node_id": "3"})
        )
        assert parsed == ("image/jpeg", JPEG_BYTES, "p-1")

    def test_metadata_frame_with_unreadable_json_still_yields_image(self):
        meta = b"\xff\xfe not json"
        data = struct.pack(">II", 4, 1) + struct.pack(">I", len(meta)) + meta + JPEG_BYTES
        parsed = parse_preview_binary(data)
        assert parsed == ("image/jpeg", JPEG_BYTES, None)

    def test_too_short_is_not_a_frame(self):
        assert parse_preview_binary(b"\x00\x00\x00") is None
        assert parse_preview_binary(struct.pack(">I", 1)) is None

    def test_unknown_event_type_is_not_a_frame(self):
        assert parse_preview_binary(struct.pack(">II", 99, 1) + JPEG_BYTES) is None

    def test_unknown_image_format_is_not_a_frame(self):
        assert parse_preview_binary(struct.pack(">II", 1, 7) + JPEG_BYTES) is None

    def test_truncated_metadata_is_not_a_frame(self):
        data = struct.pack(">II", 4, 1) + struct.pack(">I", 500) + b"{}"
        assert parse_preview_binary(data) is None


class TestPreviewStreamCache:
    def test_frame_attributes_to_the_progressing_prompt(self):
        cache = PreviewStreamCache()
        cache.handle_text(progress("p-1", 3, 25))
        cache.handle_binary(classic_frame(1, JPEG_BYTES))
        frame = cache.get_frame("p-1")
        assert frame is not None
        assert frame["image"] == JPEG_BYTES
        assert frame["content_type"] == "image/jpeg"
        assert frame["seq"] == 1
        assert cache.get_progress("p-1") == (3, 25)

    def test_seq_increments_per_frame(self):
        cache = PreviewStreamCache()
        cache.handle_text(progress("p-1", 1, 25))
        cache.handle_binary(classic_frame(1, JPEG_BYTES))
        cache.handle_binary(classic_frame(1, PNG_BYTES))
        frame = cache.get_frame("p-1")
        assert frame is not None
        assert frame["seq"] == 2
        assert frame["image"] == PNG_BYTES

    def test_metadata_frame_wins_over_current_attribution(self):
        cache = PreviewStreamCache()
        cache.handle_text(progress("p-1", 1, 25))
        cache.handle_binary(metadata_frame(1, JPEG_BYTES, {"prompt_id": "p-2"}))
        assert cache.get_frame("p-1") is None
        assert cache.get_frame("p-2") is not None

    def test_frame_with_no_known_prompt_is_dropped(self):
        cache = PreviewStreamCache()
        cache.handle_binary(classic_frame(1, JPEG_BYTES))
        assert cache.get_frame("p-1") is None

    def test_new_prompt_progress_switches_attribution(self):
        cache = PreviewStreamCache()
        cache.handle_text(progress("p-1", 25, 25))
        cache.handle_text(progress("p-2", 1, 30))
        cache.handle_binary(classic_frame(1, JPEG_BYTES))
        assert cache.get_frame("p-1") is None
        assert cache.get_frame("p-2") is not None

    def test_executing_with_no_node_marks_done_but_keeps_frame(self):
        cache = PreviewStreamCache()
        cache.handle_text(progress("p-1", 25, 25))
        cache.handle_binary(classic_frame(1, JPEG_BYTES))
        cache.handle_text({"type": "executing", "data": {"node": None, "prompt_id": "p-1"}})
        frame = cache.get_frame("p-1")
        assert frame is not None
        assert frame["done"] is True

    def test_progress_without_prompt_id_attributes_to_current_prompt(self):
        """Real ComfyUI progress ws messages omit prompt_id; they must be
        attributed to the prompt set by the preceding execution_start."""
        cache = PreviewStreamCache()
        cache.handle_text({"type": "execution_start", "data": {"prompt_id": "p-1"}})
        cache.handle_text(progress_no_prompt_id(5, 20))
        assert cache.get_progress("p-1") == (5, 20)

    def test_progress_without_steps_is_not_reported(self):
        cache = PreviewStreamCache()
        cache.handle_text(progress("p-1", 0, 0))
        assert cache.get_progress("p-1") is None

    def test_stale_entries_are_evicted_on_next_frame(self):
        cache = PreviewStreamCache(ttl_seconds=60)
        cache.handle_text(progress("old", 1, 10))
        cache.handle_binary(classic_frame(1, JPEG_BYTES))
        stale = cache.get_frame("old")
        assert stale is not None
        stale["updated_at"] = time.monotonic() - 3600
        cache.handle_text(progress("new", 1, 10))
        cache.handle_binary(classic_frame(1, JPEG_BYTES))
        assert cache.get_frame("old") is None
        assert cache.get_frame("new") is not None
