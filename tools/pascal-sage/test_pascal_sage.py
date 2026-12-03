"""Correctness + benchmark for pascal_sage DP4A attention vs SDPA on Pascal.

Run in the comfyui-cuda env:
    python test_pascal_sage.py

Checks max abs error vs SDPA (fp32 reference upcast) and reports latency for
both paths across DiT-like shapes (B=1, H=16, S=1024/4096, D=64/128).
"""

import math
import time

import pascal_sage
import torch
import torch.nn.functional as F
from pascal_sage import sageattn


def sdpa_ref(q, k, v, sm_scale, is_causal=False):
    # fp32 reference for a trustworthy error bound
    qf, kf, vf = q.float(), k.float(), v.float()
    return F.scaled_dot_product_attention(qf, kf, vf, is_causal=is_causal, scale=sm_scale).to(q.dtype)


def bench(fn, iters=20, warmup=5):
    for _ in range(warmup):
        fn()
    torch.cuda.synchronize()
    t = time.perf_counter()
    for _ in range(iters):
        fn()
    torch.cuda.synchronize()
    return (time.perf_counter() - t) / iters * 1000.0


def main():
    assert torch.cuda.is_available(), "CUDA required"
    cap = torch.cuda.get_device_capability()
    print(f"GPU cap sm_{cap[0]}{cap[1]}  torch {torch.__version__}  "
          f"pascal_sage DP4A available={pascal_sage.is_available()}")

    for (b, h, s, d) in [(1, 16, 1024, 64), (1, 16, 4096, 64), (1, 16, 1024, 128)]:
        for dt in (torch.float16, torch.bfloat16):
            q = torch.randn(b, h, s, d, device="cuda", dtype=dt)
            k = torch.randn(b, h, s, d, device="cuda", dtype=dt)
            v = torch.randn(b, h, s, d, device="cuda", dtype=dt)
            sm = 1.0 / math.sqrt(d)

            ref = sdpa_ref(q, k, v, sm)
            out = sageattn(q, k, v, tensor_layout="HND", is_causal=False, sm_scale=sm)
            err = (out.float() - ref.float()).abs().max().item()

            ms_sdpa = bench(
                lambda q=q, k=k, v=v, sm=sm: F.scaled_dot_product_attention(
                    q, k, v, scale=sm
                )
            )
            ms_sage = bench(
                lambda q=q, k=k, v=v, sm=sm: sageattn(
                    q, k, v, tensor_layout="HND", sm_scale=sm
                )
            )
            tag = "DP4A" if pascal_sage.is_available() else "SDPA-fallback"
            print(f"B{b} H{h} S{s} D{d} {str(dt):16} maxerr={err:.4e} "
                  f"sdpa={ms_sdpa:.3f}ms sage[{tag}]={ms_sage:.3f}ms "
                  f"speedup={ms_sdpa / ms_sage:.2f}x")


if __name__ == "__main__":
    main()
