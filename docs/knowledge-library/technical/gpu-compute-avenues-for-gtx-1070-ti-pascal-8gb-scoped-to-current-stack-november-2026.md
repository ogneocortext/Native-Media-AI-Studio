---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - cuda
  - platform-comfyui
aliases:
  - GPU compute avenues Pascal 8GB
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> GPU compute avenues on a GTX 1070 Ti / 8 GB VRAM / Pascal sm_61 system, scoped to this repo's actual stack (FastAPI backend, ComfyUI, Ollama, FFmpeg via the go-media sidecar, React + Vite frontend), dated November 2026. Every avenue below is a lane the stack already runs or a fixed-function path the card already exposes; the avenues not taken are listed with the hardware fact that closes them.

---

## Framing: one card, five lanes, one arbiter

The 1070 Ti is shared by everything in this studio, so "GPU compute" here is not a menu of independent options. It is five lanes competing for the card's effective VRAM (see [[gtx-1070-ti-pascal-hardware-reference-2026]] for the ~6.6 GB effective budget after WDDM reservation and the no-iGPU display overhead), arbitrated by the backend's `vram_manager`, which evicts and offloads between Ollama and ComfyUI so generation does not OOM. A new GPU workload joins an existing lane and inherits its caps; it does not get its own budget.

## The lanes

| Lane | What runs on the GPU | Owner / entry point | Notes |
|------|----------------------|---------------------|-------|
| Backend torch | Demucs stem separation; faster-whisper transcription; cross-encoder reranking (FP16, CUDA batch); audio analysis (spectral features, viz FFT, GPU resample); embeddings | FastAPI services: `source_separation.py`, `transcription.py`, `retrieval_service.py`, `services/cuda/processor.py` | Each service carries its own CPU path; the analysis path self-dispatches CUDA/CPU with identical result shape |
| ComfyUI generation | Image, video, and 3D generation (GGUF Q4/Q8_0, tiled VAE decode) | ComfyUI process, managed by `comfyui_manager.py` | The VRAM-heaviest lane; dtype discipline is the difference between output and black frames (see the Pascal cluster below) |
| Ollama inference | Local LLM chat, skill routing, vision fallback, embeddings for retrieval | Ollama server on 127.0.0.1:11434 | One heavy model at a time; `OLLAMA_KEEP_ALIVE=5m`; embeddings are cheap (<1 GB) and safe alongside other work, vision and 8B chat are not |
| FFmpeg via go-media | Video/audio transcode and media jobs, offloaded from the backend to the Go sidecar (T-PLT-68) | `tools/go-media` sidecar on :3848 | GP104 also exposes fixed-function NVENC (H.264 / HEVC encode) and NVDEC decode: encode/decode silicon does not consume CUDA cores, so a transcode can overlap inference in a way a second model cannot. Whether a given job uses NVENC depends on the installed ffmpeg build's encoders |
| Frontend rendering | The visualizer and UI render in WebGL2 (WebGPU where the browser offers it) | React + Vite app in the browser | Runs on the *viewer's* GPU, not the 1070 Ti, unless the browser itself is on the rig. A presentation lane, never a backend compute lane |

## Avenues not taken, and the fact that closes each

| Avenue | Why not |
|--------|---------|
| Triton kernels | Requires sm_70+; unavailable on Pascal, full stop |
| `torch.compile` Inductor | Fails on Pascal (`GPUTooOldForTriton`); eager modes trace without fusing, no speed lever |
| BF16 / FP8 / TF32 anything | No hardware support on sm_61; BF16 is storage-only through FP32 compute, FP8 absent |
| CUDA 13 toolkits | Dropped Pascal; the build/run ceiling is the CUDA 12.x line (torch 2.14.0+cu126, toolkit v12.4 for extensions) |
| Custom CUDA kernels | Possible (see [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]]) but gated: no studio-authored hotspot has been measured that a library call cannot cover |
| A second GPU / multi-GPU split | Single-card rig; lanes arbitrate in time, not across devices |

## Where each lane's settings live

- Pascal-wide torch settings and budgets: [[pascal-gpu-optimization-2026]]
- ComfyUI launch config and dtype rules: [[comfyui-pascal-gpu-performance-guide-november-2026]] and [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]]
- The as-built backend map, service by service: [[backend-gpu-compute-layer-2026]]
- Local model inventory and VRAM budgets: `docs/agents/local-model-inventory.md`

## The decision rule

Before adding GPU work, answer in order: which lane does it join, what does it evict, and what is its CPU fallback's result shape? If the third answer is "a degraded version of the GPU result," the design is wrong; this stack already paid for that defect once, in the audio analysis fallback, and merged it away.

## Related
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026]] :see-also — Custom CUDA GPU-accelerated waveform peaks for audio DSP (November 2026)

- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026|loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026|custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also
- [[backend-gpu-compute-layer-2026|backend-gpu-compute-layer-2026]] :see-also
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — FP32 precision and model sizing for GTX 1070 Ti Pascal 8GB (November 2026)
