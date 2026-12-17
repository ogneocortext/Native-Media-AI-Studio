"""pascal_sage - DP4A INT8 attention for Pascal (sm_61) GPUs.

Drop-in ``sageattention`` shim for ComfyUI. Pascal has no tensor cores / MMA,
but it does have fast INT8 dot-product (``__dp4a``). This package implements the
SageAttention algorithm (int8 QK^T, fp16 PV) in raw CUDA using DP4A + fp32
accumulate, which the upstream Triton/CUDA kernels cannot reach because they
require sm_80+ MMA.

Public API (matches upstream ``sageattention.sageattn`` so ComfyUI's
``from sageattention import sageattn`` works unchanged when this package is
installed under the name ``sageattention`` OR imported directly):

    sageattn(q, k, v, tensor_layout="NHD", is_causal=False, sm_scale=None,
             smooth_k=False, attn_mask=None, **kwargs) -> Tensor

q/k/v: (b, h, s, d) if tensor_layout=="HND" else (b, s, h, d), fp16/bf16.
Returns out shaped like q.

Any failure (kernel missing, unsupported dtype, mask present) falls back to
``torch.nn.functional.scaled_dot_product_attention`` so a run never breaks.
"""

from __future__ import annotations

import math
import os

import torch
import torch.nn.functional as F

# The compiled DP4A kernel is optional. Until it is built, every call routes to
# SDPA, which is correct (just not accelerated). Set PASCAL_SAGE_DEBUG=1 to log
# the routing decision.
_DP4A_AVAILABLE = False
_DP4A_ERROR = "kernel not built yet"
try:
    from . import _C  # type: ignore

    if getattr(_C, "HAS_DP4A_ATTENTION", False):
        _DP4A_AVAILABLE = True
        _DP4A_ERROR = None
except Exception as e:  # pragma: no cover - build-time optional
    _DP4A_ERROR = str(e)

_DEBUG = os.getenv("PASCAL_SAGE_DEBUG", "").lower() in {"1", "true", "yes", "on"}


def _log(msg: str) -> None:
    if _DEBUG:
        print(f"[pascal_sage] {msg}")


def is_available() -> bool:
    """True if the DP4A INT8 kernel is compiled and loadable."""
    return _DP4A_AVAILABLE


def _sdpa(
    q: torch.Tensor, k: torch.Tensor, v: torch.Tensor, is_causal: bool, sm_scale, attn_mask
) -> torch.Tensor:
    """Reference fallback: PyTorch SDPA in the tensor's native layout.

    q/k/v are in HND or NHD; SDPA wants (b, h, s, d). We normalise to HND,
    run, and return in the SAME layout we received (caller reshapes).
    """
    # Caller passes HND or NHD already as (b, h, s, d) / (b, s, h, d).
    # We detect by comparing to the layout contract handled by the caller;
    # here we assume HND-style 4D (b, h, s, d) which is what the shim receives
    # after normalisation in sageattn().
    out = F.scaled_dot_product_attention(
        q,
        k,
        v,
        attn_mask=attn_mask,
        is_causal=is_causal,
        scale=sm_scale,
    )
    return out


def sageattn(
    q: torch.Tensor,
    k: torch.Tensor,
    v: torch.Tensor,
    tensor_layout: str = "NHD",
    is_causal: bool = False,
    sm_scale=None,
    smooth_k: bool = False,
    attn_mask=None,
    **kwargs,
) -> torch.Tensor:
    """Quantized attention. Falls back to SDPA on any unsupported case.

    Only fp16/bf16 CUDA tensors without an explicit attn_mask take the DP4A
    path; everything else is pure SDPA so correctness is never at risk.
    """
    if sm_scale is None:
        sm_scale = 1.0 / math.sqrt(q.shape[-1])

    # Normalise to HND (b, h, s, d) internally.
    if tensor_layout == "NHD":
        qh, kh, vh = q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2)
    elif tensor_layout == "HND":
        qh, kh, vh = q, k, v
    else:
        raise ValueError(f"tensor_layout must be 'NHD' or 'HND', got {tensor_layout}")

    use_dp4a = (
        _DP4A_AVAILABLE
        and attn_mask is None
        and qh.is_cuda
        and qh.dtype in (torch.float16, torch.bfloat16)
        and qh.shape[-1] in (64, 128)  # kernel head-dim specialisations
    )

    if use_dp4a:
        try:
            out = _C.dp4a_attention(qh, kh, vh, float(sm_scale), bool(is_causal))
            _log("routed to DP4A INT8 kernel")
            return out if tensor_layout == "HND" else out.transpose(1, 2)
        except Exception as e:  # pragma: no cover - runtime safety net
            _log(f"DP4A kernel failed ({e}); falling back to SDPA")

    _log("routed to SDPA fallback")
    out = _sdpa(qh, kh, vh, is_causal, sm_scale, attn_mask)
    return out if tensor_layout == "HND" else out.transpose(1, 2)


__all__ = ["sageattn", "is_available"]
