"""T-PLT-178: image dimensions ride the scanner payload.

Dimensions come from the image header in the scanner (cached by
path/mtime/size), never from an on-demand ffprobe. Non-images and
unreadable headers report None instead of failing the scan.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from PIL import Image

from app.api.outputs_scanner import _image_dimensions, _scan_file


def _make_png(path: Path, size: tuple[int, int]) -> Path:
    Image.new("RGB", size, (20, 10, 40)).save(path)
    return path


def test_dimensions_from_header(tmp_path):
    png = _make_png(tmp_path / "NativeMediaAI_00016_.png", (832, 1216))
    stat = png.stat()
    assert _image_dimensions(png, stat.st_mtime_ns, stat.st_size) == (832, 1216)


def test_unreadable_header_is_none_not_an_error(tmp_path):
    bogus = tmp_path / "broken.png"
    bogus.write_bytes(b"not a png at all" * 200)
    stat = bogus.stat()
    assert _image_dimensions(bogus, stat.st_mtime_ns, stat.st_size) == (None, None)


def test_scan_file_carries_dimensions_for_images_only(tmp_path):
    png = _make_png(tmp_path / "shot.png", (640, 480))
    # Pad past the scanner's tiny-file skip for images.
    with png.open("ab") as fh:
        fh.write(b"\0" * 2048)
    scanned = _scan_file(png, "images", {}, tmp_path)
    assert scanned is not None
    assert (scanned.width, scanned.height) == (640, 480)

    audio = tmp_path / "track.mp3"
    audio.write_bytes(b"\0" * 4096)
    scanned_audio = _scan_file(audio, "audio", {}, tmp_path)
    assert scanned_audio is not None
    assert scanned_audio.width is None
    assert scanned_audio.height is None
