"""Build the pascal_sage DP4A INT8 attention kernel for Pascal (sm_61).

Usage (from this directory, in the comfyui-cuda env):
    set TORCH_CUDA_ARCH_LIST=6.1
    python setup.py build_ext --inplace

Produces pascal_sage/_C*.pyd. Requires VS 2026 BuildTools (cl.exe) + CUDA 12.4
on PATH, torch 2.14.0+cu126.
"""

import os

from setuptools import setup
from torch.utils.cpp_extension import BuildExtension, CUDAExtension

os.environ.setdefault("TORCH_CUDA_ARCH_LIST", "6.1")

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
                "nvcc": [
                    "-O3",
                    "--use_fast_math",
                    "-allow-unsupported-compiler",
                    # Pin the host compiler to the v143 (14.44) toolset that
                    # ships inside VS 2026 Community. CUDA 12.4 nvcc cannot
                    # use the default v145 (14.52) toolset, and without
                    # -ccbin it finds no supported cl.exe at all.
                    "-ccbin=D:\\Microsoft Visual Studio\\18\\Community\\VC\\Tools\\MSVC\\14.44.35207\\bin\\Hostx64\\x64",
                    "-gencode=arch=compute_61,code=sm_61",
                ],
            },
        )
    ],
    cmdclass={"build_ext": BuildExtension},
)
