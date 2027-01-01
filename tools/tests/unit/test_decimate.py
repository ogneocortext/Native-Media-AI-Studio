"""Tests for tools/characters/decimate.py pure helpers."""

import importlib.util
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
_spec = importlib.util.spec_from_file_location("decimate", TOOLS / "characters" / "decimate.py")
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)


def _make_glb(meshes, images=None, extensions_used=None):
    # Minimal GLB with given mesh triangle counts.
    # Each mesh entry is a list of primitive dicts: {"mode":4, "indices":N, ...}
    # We build a simplified glTF JSON where accessors store counts.
    accessors = []
    gltf_meshes = []
    for mesh_prims in meshes:
        prims = []
        for prim in mesh_prims:
            mode = prim.get("mode", 4)
            if "indices" in prim:
                idx_acc = len(accessors)
                accessors.append({"count": prim["indices"]})
                acc = {"indices": idx_acc}
            else:
                acc = {}
            if "positions" in prim:
                pos_acc = len(accessors)
                accessors.append({"count": prim["positions"]})
                acc["attributes"] = {"POSITION": pos_acc}
            if mode != 4:
                acc["mode"] = mode
            prims.append(acc)
        gltf_meshes.append({"primitives": prims})
    gltf = {"meshes": gltf_meshes, "accessors": accessors}
    if images is not None:
        gltf["images"] = images
    if extensions_used is not None:
        gltf["extensionsUsed"] = extensions_used
    return gltf


def test_count_triangles_single_mesh():
    gltf = _make_glb([[{"indices": 30, "positions": 12}]])
    assert mod.count_triangles(gltf) == 10


def test_count_triangles_no_indices():
    gltf = _make_glb([[{"positions": 12}]])
    assert mod.count_triangles(gltf) == 4


def test_count_triangles_non_tri_mode_skipped():
    gltf = _make_glb([[{"mode": 0, "indices": 30, "positions": 12}]])
    assert mod.count_triangles(gltf) == 0


def test_count_triangles_empty():
    assert mod.count_triangles({}) == 0


def test_has_ktx2_texture_extension():
    gltf = _make_glb([], extensions_used=["KHR_texture_basisu"])
    assert mod.has_ktx2_texture(gltf) is True


def test_has_ktx2_texture_mime():
    gltf = _make_glb([], images=[{"mimeType": "image/ktx2"}])
    assert mod.has_ktx2_texture(gltf) is True


def test_has_ktx2_texture_none():
    gltf = _make_glb([], images=[{"mimeType": "image/png"}])
    assert mod.has_ktx2_texture(gltf) is False


def test_read_gltf_json_roundtrip(tmp_path):
    # Write a minimal valid GLB with known JSON.
    payload = b'{"meshes":[],"accessors":[]}'
    # Pad to 4-byte boundary
    while len(payload) % 4:
        payload += b" "
    clen = len(payload)
    header = struct.pack("<III", 0x46546C67, 2, 12 + 8 + clen)
    chunk = struct.pack("<II", clen, 0x4E4F534A) + payload
    path = tmp_path / "test.glb"
    path.write_bytes(header + chunk)
    result = mod.read_gltf_json(path)
    assert result == {"meshes": [], "accessors": []}


def test_read_gltf_json_rejects_non_glb(tmp_path):
    path = tmp_path / "not.glb"
    path.write_bytes(b"not a glb")
    try:
        mod.read_gltf_json(path)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")
