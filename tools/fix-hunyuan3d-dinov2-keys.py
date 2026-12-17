"""Fix Hunyuan3D DiT safetensors saved with pre-v5 transformers key names.

The tencent/Hunyuan3D-2mini merged checkpoints store the DINOv2 conditioner
in old naming (attention.attention.{query,key,value}, attention.output.dense,
fused mlp.weights_in/weights_out). transformers 5.x renamed these to
attention.{q,k,v}_proj / o_proj and mlp.{gate,up,down}_proj. The
ComfyUI-Hunyuan3DWrapper loads weights via named_parameters() and bypasses
transformers' conversion mapping, so unconverted files die on KeyError.

Applies the same renames/splits as transformers' Dinov2Model
conversion_mapping. Keeps the original as <file>.orig beside the output.

Usage: python fix-hunyuan3d-dinov2-keys.py <model.fp16.safetensors> [...]
"""

import os
import sys

from safetensors.torch import load_file, save_file

ATTN = [
    (".attention.attention.query.", ".attention.q_proj."),
    (".attention.attention.key.", ".attention.k_proj."),
    (".attention.attention.value.", ".attention.v_proj."),
    (".attention.output.dense.", ".attention.o_proj."),
]


def fix(path: str) -> None:
    orig = path + ".orig"
    src = orig if os.path.exists(orig) else path
    sd = load_file(src)

    out = {}
    attn_fixed = mlp_split = 0
    for k, v in sd.items():
        nk = k
        if k.startswith("conditioner."):
            for old, new in ATTN:
                if old in nk:
                    nk = nk.replace(old, new)
                    attn_fixed += 1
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

    stale = [
        k for k in out if ".attention.attention." in k or "weights_in" in k or "weights_out" in k
    ]
    assert not stale, f"unconverted keys remain: {stale[:5]}"
    save_file(out, path, metadata={"format": "pt"})
    print(
        f"{path}: {len(sd)} -> {len(out)} tensors, attn renames={attn_fixed}, mlp splits={mlp_split}"
    )


if __name__ == "__main__":
    for p in sys.argv[1:]:
        fix(p)
