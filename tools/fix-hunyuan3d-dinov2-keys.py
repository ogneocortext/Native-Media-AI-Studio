import os, torch
from safetensors.torch import load_file, save_file

orig = r"D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI\models\diffusion_models\hunyuan3d-2mini\hunyuan3d-dit-v2-mini\model.fp16.safetensors.orig"
dst  = orig[:-5]  # strip .orig -> model.fp16.safetensors

sd = load_file(orig)
print("loaded", len(sd))

ATTN = [
    (".attention.attention.query.", ".attention.q_proj."),
    (".attention.attention.key.",   ".attention.k_proj."),
    (".attention.attention.value.", ".attention.v_proj."),
    (".attention.output.dense.",    ".attention.o_proj."),
]

out = {}
mlp_split = 0
for k, v in sd.items():
    nk = k
    if k.startswith("conditioner."):
        for old, new in ATTN:
            nk = nk.replace(old, new)
        # fused SwiGLU: weights_in [2N,h] -> gate_proj[N,h] + up_proj[N,h]
        if ".mlp.weights_in.weight" in nk:
            half = v.shape[0] // 2
            base = nk.replace(".mlp.weights_in.weight", ".mlp.gate_proj.weight")
            out[base] = v[:half].contiguous()
            out[base.replace("gate_proj", "up_proj")] = v[half:].contiguous()
            mlp_split += 1
            continue
        if ".mlp.weights_in.bias" in nk:
            half = v.shape[0] // 2
            base = nk.replace(".mlp.weights_in.bias", ".mlp.gate_proj.bias")
            out[base] = v[:half].contiguous()
            out[base.replace("gate_proj", "up_proj")] = v[half:].contiguous()
            continue
        nk = nk.replace(".mlp.weights_out.", ".mlp.down_proj.")
    out[nk] = v

assert len(out) > len(sd)
save_file(out, dst, metadata={"format": "pt"})
print("saved", len(out), "tensors (mlp splits:", mlp_split, ") ->", dst)
