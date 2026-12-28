#!/usr/bin/env python3
"""
model-dedupe-scan.py

Scan a ComfyUI models directory for duplicate model files.

Strategy:
  1. Group files by size (instant, no hashing).
  2. Only hash files that share the same size with another file.
  3. Compare hashes within same-size groups to find exact duplicates.

Prints a safe report — no files are deleted, moved, or modified.

Usage:
    python model-dedupe-scan.py "D:/path/to/ComfyUI/models"
"""

from __future__ import annotations

import hashlib
import sys
from collections import defaultdict
from pathlib import Path

MODEL_EXTENSIONS = {".safetensors", ".ckpt", ".pt", ".pth", ".gguf", ".bin"}

MODEL_CATEGORIES = {
    "checkpoints": "checkpoint",
    "unet_gguf": "unet_gguf",
    "unet": "unet",
    "loras": "lora",
    "animatediff_models": "animatediff",
    "animatediff_motion_lora": "motion_lora",
    "vae": "vae",
    "embeddings": "embedding",
    "clip": "clip",
    "clip_vision": "clip_vision",
    "controlnet": "controlnet",
    "upscale_models": "upscale",
    "faceid": "faceid",
    "gligen": "gligen",
    "ipadapter": "ipadapter",
    "style_models": "style_model",
    "photomakeup": "photomakeup",
    "text_encoders": "text_encoder",
}


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def categorize(path: Path, models_root: Path) -> str:
    try:
        rel = path.relative_to(models_root)
        first_part = rel.parts[0] if rel.parts else ""
        return MODEL_CATEGORIES.get(first_part, first_part)
    except ValueError:
        return "unknown"


def scan_models(models_dir: Path) -> list[dict]:
    results = []
    for model_file in models_dir.rglob("*"):
        if not model_file.is_file():
            continue
        if model_file.suffix.lower() not in MODEL_EXTENSIONS:
            continue
        size = model_file.stat().st_size
        category = categorize(model_file, models_dir)
        rel_path = model_file.relative_to(models_dir).as_posix()
        results.append(
            {
                "path": str(model_file),
                "relative_path": rel_path,
                "filename": model_file.name,
                "category": category,
                "size_bytes": size,
            }
        )
    return results


def format_size(size_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <comfyui_models_dir>", file=sys.stderr)
        return 1

    models_dir = Path(sys.argv[1])
    if not models_dir.is_dir():
        print(f"Error: not a directory: {models_dir}", file=sys.stderr)
        return 1

    models = scan_models(models_dir)
    print(f"Scanned {len(models)} model files under {models_dir}\n")

    by_size: dict[int, list[dict]] = defaultdict(list)
    for m in models:
        by_size[m["size_bytes"]].append(m)

    same_size_groups = [g for g in by_size.values() if len(g) > 1]
    unique_size_groups = [g for g in by_size.values() if len(g) == 1]

    print(
        f"{len(unique_size_groups)} unique sizes, {len(same_size_groups)} size groups with duplicates"
    )

    if not same_size_groups:
        print("\nNo two files share the same size — no exact duplicates possible.")
        print("\nCategory summary:")
        by_category: dict[str, list[dict]] = defaultdict(list)
        for m in models:
            by_category[m["category"]].append(m)
        for cat in sorted(by_category, key=lambda c: -sum(m["size_bytes"] for m in by_category[c])):
            files = by_category[cat]
            total_size = sum(m["size_bytes"] for m in files)
            print(f"  {cat:20} {len(files):3} models  {format_size(total_size)}")
        total_size = sum(m["size_bytes"] for m in models)
        print(f"{'TOTAL':20} {len(models):3} models  {format_size(total_size)}")
        return 0

    print("\nHashing files that share a size (this may take a moment for large files)...")
    exact_dupes: list[list[dict]] = []
    same_size_diff_hash: list[list[dict]] = []

    for group in same_size_groups:
        by_hash: dict[str, list[dict]] = defaultdict(list)
        for m in group:
            m["sha256"] = sha256_file(Path(m["path"]))
            by_hash[m["sha256"]].append(m)
        hash_groups = list(by_hash.values())
        for hg in hash_groups:
            if len(hg) > 1:
                exact_dupes.append(hg)
            else:
                same_size_diff_hash.append(hg)

    if exact_dupes:
        print("\n" + "=" * 70)
        print("EXACT DUPLICATES (same SHA-256 hash)")
        print("=" * 70)
        total_wasted = 0
        for i, group in enumerate(exact_dupes, 1):
            size = group[0]["size_bytes"]
            total_wasted += size * (len(group) - 1)
            print(f"\n#{i} — {format_size(size)} × {len(group)} copies:")
            for m in group:
                print(f"    {m['relative_path']}")
        print(f"\nTotal wasted space: {format_size(total_wasted)}")
    else:
        print("\n" + "=" * 70)
        print("EXACT DUPLICATES: none found")
        print("=" * 70)

    if same_size_diff_hash:
        print("\n" + "=" * 70)
        print("SAME SIZE, DIFFERENT CONTENT (not duplicates)")
        print("=" * 70)
        for i, group in enumerate(same_size_diff_hash, 1):
            size = group[0]["size_bytes"]
            print(f"\n#{i} — {format_size(size)} ({len(group)} files):")
            for m in group:
                print(f"    {m['relative_path']}")
    else:
        print("\n" + "=" * 70)
        print("SAME SIZE, DIFFERENT CONTENT: none found")
        print("=" * 70)

    by_name: dict[str, list[dict]] = defaultdict(list)
    for m in models:
        by_name[m["filename"]].append(m)
    same_name_groups = [g for g in by_name.values() if len({m["size_bytes"] for m in g}) > 1]

    if same_name_groups:
        print("\n" + "=" * 70)
        print("SAME FILENAME, DIFFERENT SIZE (different variants)")
        print("=" * 70)
        for i, group in enumerate(same_name_groups, 1):
            print(f"\n#{i} — {group[0]['filename']} ({len(group)} variants):")
            for m in group:
                print(f"    {format_size(m['size_bytes']):>10}  {m['relative_path']}")
    else:
        print("\n" + "=" * 70)
        print("SAME FILENAME, DIFFERENT SIZE: none found")
        print("=" * 70)

    print("\n" + "=" * 70)
    print("CATEGORY SUMMARY")
    print("=" * 70)
    by_category: dict[str, list[dict]] = defaultdict(list)
    for m in models:
        by_category[m["category"]].append(m)
    for cat in sorted(by_category, key=lambda c: -sum(m["size_bytes"] for m in by_category[c])):
        files = by_category[cat]
        total_size = sum(m["size_bytes"] for m in files)
        print(f"  {cat:20} {len(files):3} models  {format_size(total_size)}")
    total_size = sum(m["size_bytes"] for m in models)
    print(f"{'TOTAL':20} {len(models):3} models  {format_size(total_size)}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
