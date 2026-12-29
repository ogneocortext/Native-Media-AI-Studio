"""Build the pascal_sage DP4A INT8 attention kernel for Pascal (sm_61).

Usage (from this directory, in the comfyui-cuda env):
    set TORCH_CUDA_ARCH_LIST=6.1
    python setup.py build_ext --inplace

Produces pascal_sage/_C*.pyd. Requires VS 2022 BuildTools (cl.exe) + CUDA 12.4
on PATH, torch 2.14.0+cu126.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from setuptools import setup
from torch.utils.cpp_extension import BuildExtension, CUDAExtension

os.environ.setdefault("TORCH_CUDA_ARCH_LIST", "6.1")


def _find_msvc_v143_toolset() -> Path | None:
    """Find the MSVC v143 (14.44) toolchain that CUDA 12.4 nvcc supports.

    CUDA 12.4 nvcc does not accept the default VS 2022 v145 (14.52)
    toolset, so we must pin to v143 (14.44) which ships inside VS 2022
    Community/Professional/Enterprise and Build Tools.

    Search order:
      1. VCToolsInstallDir env var (set by developer command prompts)
      2. VS143COMNTOOLS env var
      3. Common install locations under Program Files
    """
    # 1) VCToolsInstallDir points directly at the toolset bin dir's parent.
    env_dir = os.environ.get("VCToolsInstallDir")
    if env_dir:
        p = Path(env_dir)
        if (p / "bin" / "Hostx64" / "x64" / "cl.exe").exists():
            return p / "bin" / "Hostx64" / "x64"

    # 2) VS143COMNTOOLS points at the Common7/Tools dir; VC is one level up.
    env_common = os.environ.get("VS143COMNTOOLS")
    if env_common:
        p = Path(env_common).parent / "VC" / "Tools" / "MSVC"
        if p.exists():
            # Pick the highest 14.44.x version dir.
            candidates = sorted(
                (d for d in p.iterdir() if d.name.startswith("14.44.")),
                key=lambda d: tuple(int(x) for x in d.name.split(".")[1:]),
                reverse=True,
            )
            for cand in candidates:
                cl = cand / "bin" / "Hostx64" / "x64" / "cl.exe"
                if cl.exists():
                    return cand / "bin" / "Hostx64" / "x64"

    # 3) Common Program Files install locations.
    for base in (
        Path(os.environ.get("ProgramFiles", "C:\\Program Files")),
        Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")),
    ):
        vc_root = base / "Microsoft Visual Studio"
        if not vc_root.exists():
            continue
        for edition in sorted(vc_root.iterdir(), reverse=True):
            for version_dir in (
                sorted((edition / "VC" / "Tools" / "MSVC").iterdir(), reverse=True)
                if (edition / "VC" / "Tools" / "MSVC").exists()
                else []
            ):
                if not version_dir.name.startswith("14.44."):
                    continue
                cl = version_dir / "bin" / "Hostx64" / "x64" / "cl.exe"
                if cl.exists():
                    return version_dir / "bin" / "Hostx64" / "x64"

    return None


def _find_nvcc() -> str | None:
    """Resolve the nvcc executable, preferring CUDA_PATH then PATH."""
    cuda_path = os.environ.get("CUDA_PATH")
    if cuda_path:
        nvcc = Path(cuda_path) / "bin" / "nvcc.exe"
        if nvcc.exists():
            return str(nvcc)
    # Fall back to PATH resolution.
    import shutil

    return shutil.which("nvcc")


def _validate_torch_arch() -> None:
    """Fail fast if torch's wheel doesn't include sm_61 kernels.

    torch 2.8.0+ default PyPI wheels dropped sm_61. Building a CUDA
    extension for sm_61 against such a wheel produces cubins that won't
    run on the GTX 1070 Ti.
    """
    try:
        import torch

        arch_list = torch.cuda.get_arch_list()
        if "sm_61" not in arch_list:
            print(
                "ERROR: torch wheel does not include sm_61 in "
                f"cuda.get_arch_list() = {arch_list}. "
                "Install torch from https://download.pytorch.org/whl/cu126 "
                "(torch 2.14.0+cu126 is Pascal-safe).",
                file=sys.stderr,
            )
            sys.exit(1)
    except Exception as exc:
        print(
            f"WARNING: could not validate torch CUDA arch list: {exc}",
            file=sys.stderr,
        )


def _nvcc_extra_args(nvcc_path: str | None) -> list[str]:
    """Build nvcc extra compile args.

    CUDA 12.4 nvcc rejects the default VS 2022 v145 (14.52) host compiler,
    so we pin to the discovered v143 (14.44) toolset via -ccbin. We do not
    use --allow-unsupported-compiler, which would mask genuine compiler
    incompatibility and produce silently miscompiled kernels.
    """
    args = ["-O3", "--use_fast_math", "-gencode=arch=compute_61,code=sm_61"]
    if nvcc_path:
        # Locate the host compiler relative to the nvcc discovery; nvcc itself
        # needs -ccbin to point at a v143 cl.exe.
        msvc = _find_msvc_v143_toolset()
        if msvc:
            args.append(f"-ccbin={msvc / 'cl.exe'}")
        else:
            print(
                "WARNING: no MSVC v143 (14.44) toolset found; building "
                "without -ccbin, so nvcc will use the default host "
                "compiler, which CUDA 12.4 may reject or miscompile with. "
                "Install the VS 2022 v143 toolset to pin it.",
                file=sys.stderr,
            )
    return args


# Validate torch arch list before attempting the build.
_validate_torch_arch()

nvcc_path = _find_nvcc()

setup(
    name="pascal_sage",
    version="0.1.0",
    packages=["pascal_sage"],
    ext_modules=[
        CUDAExtension(
            name="pascal_sage._C",
            sources=["pascal_sage/csrc/dp4a_attention.cu"],
            extra_compile_args={
                "cxx": ["/O2"],
                "nvcc": _nvcc_extra_args(nvcc_path),
            },
        )
    ],
    cmdclass={"build_ext": BuildExtension},
)
