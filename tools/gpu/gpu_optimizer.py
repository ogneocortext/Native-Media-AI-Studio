"""
GPU optimizer — Pascal (sm_61) detection and optimization for the GTX 1070 Ti.

Applies the October 2026 Pascal best practices from
docs/knowledge-library/performance/pascal-gpu-optimization-2026.md:

- Detect Pascal compute capability (sm_61)
- Check NVIDIA driver against the Pascal ceiling (580.x last supported)
- Apply PyTorch Pascal runtime settings (no TF32, no BF16, FP16 dtype, math SDPA)
- Report VRAM and optimization recommendations
- Safe to import without torch installed (torch is imported lazily)

Usage:

    from tools.gpu.gpu_optimizer import optimize_for_pascal, report_gpu_status
    optimize_for_pascal()
    print(report_gpu_status())

Or from the CLI:

    python tools/gpu/gpu_optimizer.py
"""

from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Pascal driver ceiling — 590.x drops Pascal, Maxwell, Volta support.
# 580.x is the last *documented* Pascal branch; 581-589 is an unverified gap
# (this rig runs 582.78 with working CUDA), 590+ is the confirmed drop.
PASCAL_DRIVER_LAST_BRANCH = 580
PASCAL_DRIVER_DROP_MAJOR = 590
PASCAL_COMPUTE_CAPABILITY = (6, 1)

# Recommended PyTorch version for Pascal — see
# packages/backend/requirements-torch.txt (default PyPI wheels dropped
# sm_61 starting with torch 2.8.0; the cu126 index is the supported path).
RECOMMENDED_TORCH_VERSION = "2.14.0"
RECOMMENDED_TORCH_CUDA = "cu126"

# Name-based Pascal fallback for hosts whose default python has a CPU-only
# torch (compute capability is then undetectable via torch.cuda).
_PASCAL_NAME_RE = re.compile(r"GTX\s*10\d\d|Quadro\s*P|Tesla\s*P\d", re.IGNORECASE)


@dataclass
class GpuInfo:
    """Discovered GPU information."""

    name: str = ""
    compute_capability: tuple[int, int] | None = None
    vram_total_mb: int = 0
    vram_used_mb: int = 0
    driver_version: str = ""
    is_pascal: bool = False
    driver_exceeds_ceiling: bool = False
    driver_above_last_branch: bool = False
    torch_available: bool = False
    torch_version: str = ""
    torch_cuda: str = ""


@dataclass
class OptimizationReport:
    """Results of applying Pascal optimizations."""

    applied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------


def _run_nvidia_smi(query: str) -> str | None:
    """Run nvidia-smi and return stdout, or None if unavailable."""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=" + query, "--format=csv,noheader,nounits"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if result.returncode != 0:
            return None
        return result.stdout.strip().splitlines()[0] if result.stdout.strip() else None
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def detect_gpu() -> GpuInfo:
    """Detect GPU via nvidia-smi and torch (lazily)."""
    info = GpuInfo()

    name = _run_nvidia_smi("name")
    if name:
        info.name = name

    driver = _run_nvidia_smi("driver_version")
    if driver:
        info.driver_version = driver
        # Driver ceiling check: 590.x drops Pascal. 581-589 is above the last
        # documented Pascal branch (580.x) but below the confirmed drop.
        major = int(driver.split(".")[0])
        info.driver_exceeds_ceiling = major >= PASCAL_DRIVER_DROP_MAJOR
        info.driver_above_last_branch = PASCAL_DRIVER_LAST_BRANCH < major < PASCAL_DRIVER_DROP_MAJOR

    vram_total = _run_nvidia_smi("memory.total")
    if vram_total:
        try:
            info.vram_total_mb = int(vram_total)
        except ValueError:
            pass

    vram_used = _run_nvidia_smi("memory.used")
    if vram_used:
        try:
            info.vram_used_mb = int(vram_used)
        except ValueError:
            pass

    # Torch detection (lazy, import-safe).
    try:
        import torch  # type: ignore

        info.torch_available = True
        info.torch_version = torch.__version__
        info.torch_cuda = getattr(torch.version, "cuda", "") or ""
        if torch.cuda.is_available():
            cap = torch.cuda.get_device_capability(0)
            info.compute_capability = (cap[0], cap[1])
            info.is_pascal = info.compute_capability == PASCAL_COMPUTE_CAPABILITY
    except ImportError:
        pass

    # Fallback: the default `python` on this machine ships a CPU-only torch,
    # so compute capability is undetectable. Match the card name instead and
    # leave compute_capability unset (it stays "unknown", not fabricated).
    if not info.is_pascal and info.name and _PASCAL_NAME_RE.search(info.name):
        info.is_pascal = True

    return info


# ---------------------------------------------------------------------------
# Optimization
# ---------------------------------------------------------------------------


def _set_torch_pascal_settings() -> tuple[list[str], list[str]]:
    """Apply Pascal-appropriate PyTorch runtime settings.

    Returns:
        (applied, recommendations): settings actually changed, and
        dtype/architecture advice that cannot be applied programmatically.
    """
    import torch  # type: ignore

    applied: list[str] = []

    # TF32 is a no-op on Pascal — disable explicitly.
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    applied.append("disabled TF32 (matmul + cuDNN)")

    # cuDNN autotuner for fixed input sizes.
    torch.backends.cudnn.benchmark = True
    applied.append("enabled cuDNN benchmark autotuner")

    # These cannot be applied programmatically — report as recommendations.
    recommendations = [
        "recommended dtype: torch.float16 (2x FP32 elementwise on Pascal cores; "
        "FP16 matmul has NO tensor-core speedup on sm_61)",
        "avoid BF16 (bitwise-emulated, ~10x slower than FP16)",
        "disable torch.compile (Triton requires sm_70+)",
        "use SDPA backend: MATH only (no FlashAttention)",
    ]

    return applied, recommendations


def optimize_for_pascal(info: GpuInfo | None = None) -> OptimizationReport:
    """Apply Pascal GPU optimizations.

    Detects the GPU (or reuses a provided :class:`GpuInfo`), checks the
    driver ceiling, and applies PyTorch runtime settings if torch is
    available. Safe to call even without torch installed.
    """
    if info is None:
        info = detect_gpu()

    report = OptimizationReport()

    if not info.name:
        report.errors.append("nvidia-smi unavailable - no NVIDIA GPU detected or driver missing")
        return report

    report.warnings.append(f"Detected GPU: {info.name}")
    report.warnings.append(
        f"Driver: {info.driver_version} (Pascal last branch: 580.x, drop at 590+)"
    )

    if info.driver_exceeds_ceiling:
        report.errors.append(
            f"Driver {info.driver_version} is 590+ - Pascal support is dropped. "
            "Roll back to a 580.x-branch Studio Driver or CUDA will fail."
        )
    elif info.driver_above_last_branch:
        report.warnings.append(
            f"Driver {info.driver_version} is above the last documented Pascal "
            "branch (580.x) but below the 590+ drop - CUDA works today, do not "
            "upgrade further."
        )

    if info.compute_capability:
        report.warnings.append(
            f"Compute capability: {info.compute_capability[0]}.{info.compute_capability[1]}"
        )

    if info.is_pascal:
        report.warnings.append("Pascal (sm_61) detected - applying Pascal-specific optimizations")

        if info.torch_available and "+cpu" not in info.torch_version:
            try:
                applied, recommendations = _set_torch_pascal_settings()
                report.applied.extend(applied)
                report.recommendations.extend(recommendations)
            except Exception as exc:  # noqa: BLE001 — optimize should not crash
                report.errors.append(f"Failed to apply torch settings: {exc}")
        elif info.torch_available:
            report.skipped.append(
                f"torch {info.torch_version} is CPU-only - CUDA settings not applied "
                "(use D:\\py-envs\\nma-studio-cuda for GPU work)"
            )
        else:
            report.skipped.append("torch not installed - runtime settings not applied")

        if info.vram_total_mb:
            report.warnings.append(
                f"VRAM: {info.vram_total_mb} MB total, {info.vram_used_mb} MB used"
            )
            if info.vram_total_mb < 8000:
                report.warnings.append("VRAM < 8GB - enable CPU offload and INT8 quantization")
    else:
        report.warnings.append(
            "Non-Pascal GPU detected - Pascal-specific optimizations not applicable"
        )

    return report


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def report_gpu_status(info: GpuInfo | None = None) -> str:
    """Return a human-readable GPU status report.

    If ``info`` is not provided, runs detection internally.
    """
    if info is None:
        info = detect_gpu()
    lines: list[str] = []

    lines.extend(
        (
            "=" * 60,
            "GPU Status Report",
            "=" * 60,
            f"GPU:           {info.name or 'unknown'}",
            f"Driver:        {info.driver_version or 'unknown'}",
        )
    )
    if info.driver_exceeds_ceiling:
        lines.append("               WARNING: Exceeds Pascal ceiling (580.x) - CUDA may fail")
    cc = (
        f"{info.compute_capability[0]}.{info.compute_capability[1]}"
        if info.compute_capability
        else "unknown"
    )
    lines.extend(
        (
            f"Compute cap:   {cc}",
            f"Is Pascal:     {info.is_pascal}",
            f"VRAM:          {info.vram_used_mb} / {info.vram_total_mb} MB",
            f"Torch:         {info.torch_version or 'not installed'} ({info.torch_cuda or 'N/A'})",
            "=" * 60,
        )
    )

    if info.is_pascal and info.torch_available:
        if "+cpu" in info.torch_version:
            lines.append(
                "  NOTE: this interpreter's torch is CPU-only "
                f"({info.torch_version}) - CUDA settings not applied. "
                "Use D:\\py-envs\\nma-studio-cuda for GPU work."
            )
        lines.extend(
            (
                "",
                "Recommended settings for Pascal:",
                "  - dtype: torch.float16 (2x FP32 elementwise on regular cores;",
                "    FP16 matmul has NO tensor-core speedup on sm_61)",
                "  - allow_tf32: False (no TF32 units on Pascal)",
                "  - torch.compile: disabled (Triton requires sm_70+)",
                "  - SDPA backend: MATH only (no FlashAttention)",
                "  - quantization: INT8 (TorchAO weight-only or dynamic)",
                "  - VRAM: no iGPU on this rig - desktop burns ~1.4 GB VRAM",
                "    permanently; use ComfyUI --vram-headroom 2 instead",
            )
        )

    return "\n".join(lines)


def cli_main() -> int:
    """CLI entry point: detect GPU, apply optimizations, print report."""
    info = detect_gpu()
    if not info.name:
        print("No NVIDIA GPU detected (nvidia-smi unavailable).")
        return 1

    print(report_gpu_status(info))

    if info.is_pascal:
        print("\nApplying Pascal optimizations...")
        report = optimize_for_pascal(info)
        if report.applied:
            print("Applied:")
            for item in report.applied:
                print(f"  OK {item}")
        if report.recommendations:
            print("Recommendations:")
            for item in report.recommendations:
                print(f"  -> {item}")
        if report.skipped:
            print("Skipped:")
            for item in report.skipped:
                print(f"  - {item}")
        if report.warnings:
            print("Warnings:")
            for item in report.warnings:
                print(f"  WARN {item}")
        if report.errors:
            print("Errors:")
            for item in report.errors:
                print(f"  ERROR {item}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(cli_main())
