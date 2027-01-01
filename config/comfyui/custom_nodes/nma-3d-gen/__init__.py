"""NMA 3D generation nodes for backends without an official ComfyUI pack.

Provides the node classes the NMA gen3d backend emits for stable_fast_3d,
point_e, shap_e, plus the shared Save3DModel output node:

- Comfy3DLoadSF3DModel / Comfy3DStableFast3D: Stability AI Stable Fast 3D,
  loaded from local checkpoints (the upstream pack hardcodes the gated HF
  repo, so we load SF3D.from_pretrained on the local dir instead).
- PointETextTo3D / PointECloudToMesh: OpenAI point-e (vendored pip pkg).
- ShapETextTo3D / ShapEMeshExtract: OpenAI shap-e (vendored pip pkg).
- Save3DModel: writes a MESH output to the ComfyUI output dir as obj/glb/ply.

Weights live under models/checkpoints/{stable-fast-3d,point-e,shap-e}.
"""

import os
import sys

import numpy as np
import torch
import trimesh
from folder_paths import get_output_directory, get_save_image_path

CUSTOM_NODES = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMFY_ROOT = os.path.dirname(CUSTOM_NODES)
CHECKPOINTS = os.path.join(COMFY_ROOT, "models", "checkpoints")

_SF3D_DIR = os.path.join(CUSTOM_NODES, "stable-fast-3d")

_MESH_CACHE = {}

_CLIP_CACHE_DIR = os.path.join(CHECKPOINTS, "clip-vit-l14")


def _patch_openai_clip_cache():
    """Point-E/Shap-E download OpenCLIP ViT-L-14 to <cwd>/<lib>_model_cache.
    Redirect both libs at one shared dir so the ~933MB checkpoint isn't
    duplicated per lib and nothing lands in ComfyUI's working dir."""
    os.makedirs(_CLIP_CACHE_DIR, exist_ok=True)
    import importlib

    for mod_name in (
        "point_e.models.download",
        "point_e.models.pretrained_clip",
        "shap_e.models.download",
        "shap_e.models.generation.pretrained_clip",
    ):
        try:
            mod = importlib.import_module(mod_name)
        except ImportError:
            continue
        if hasattr(mod, "default_cache_dir"):
            mod.default_cache_dir = lambda: _CLIP_CACHE_DIR


def _to_trimesh(mesh) -> trimesh.Trimesh:
    """Normalize whatever a node produced into a trimesh.Trimesh."""
    if isinstance(mesh, trimesh.Trimesh):
        return mesh
    if isinstance(mesh, (list, tuple)):
        return _to_trimesh(mesh[0])
    verts = getattr(mesh, "verts", None) or getattr(mesh, "vertices", None)
    faces = getattr(mesh, "faces", None)
    if verts is None or faces is None:
        raise ValueError(f"unsupported mesh type: {type(mesh)}")
    colors = None
    vc = getattr(mesh, "vertex_channels", None) or {}
    if isinstance(vc, dict) and "rgb" in vc:
        colors = np.asarray(vc["rgb"], dtype=np.uint8)
        if colors.ndim == 2 and colors.shape[1] == 3:
            colors = np.concatenate([colors, np.full((len(colors), 1), 255, np.uint8)], axis=1)
    return trimesh.Trimesh(
        vertices=np.asarray(verts, dtype=np.float64),
        faces=np.asarray(faces, dtype=np.int64),
        vertex_colors=colors,
    )


class Comfy3DLoadSF3DModel:
    @classmethod
    def INPUT_TYPES(cls):
        names = [
            d
            for d in os.listdir(CHECKPOINTS)
            if os.path.isfile(os.path.join(CHECKPOINTS, d, "config.yaml"))
            and os.path.isfile(os.path.join(CHECKPOINTS, d, "model.safetensors"))
        ]
        if "stable-fast-3d" not in names:
            names = ["stable-fast-3d"] + names
        return {"required": {"model_name": (names or ["stable-fast-3d"],)}}

    RETURN_TYPES = ("SF3D_MODEL",)
    RETURN_NAMES = ("sf3d_model",)
    FUNCTION = "load"
    CATEGORY = "NMA 3D"

    def load(self, model_name):
        key = ("sf3d", model_name)
        if key in _MESH_CACHE:
            return (_MESH_CACHE[key],)
        if _SF3D_DIR not in sys.path:
            sys.path.insert(0, _SF3D_DIR)
        from sf3d.system import SF3D

        ckpt_dir = os.path.join(CHECKPOINTS, model_name)
        model = SF3D.from_pretrained(ckpt_dir, "config.yaml", "model.safetensors")
        model.eval()
        import comfy.model_management

        model.to(comfy.model_management.get_torch_device())
        _MESH_CACHE[key] = model
        return (model,)


class Comfy3DStableFast3D:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "sf3d_model": ("SF3D_MODEL",),
                "image": ("IMAGE",),
                "resolution": ("INT", {"default": 512, "min": 128, "max": 2048, "step": 256}),
                "mesh_format": (["glb", "obj"],),
            }
        }

    RETURN_TYPES = ("MESH",)
    RETURN_NAMES = ("mesh",)
    FUNCTION = "run"
    CATEGORY = "NMA 3D"

    def run(self, sf3d_model, image, resolution, mesh_format):
        from PIL import Image as PILImage

        if image.shape[0] != 1:
            raise ValueError("Comfy3DStableFast3D processes one image at a time")
        arr = (np.clip(image[0].cpu().numpy(), 0, 1) * 255).astype(np.uint8)
        pil = PILImage.fromarray(arr).convert("RGBA")
        with torch.no_grad():
            mesh, _ = sf3d_model.run_image(pil, bake_resolution=resolution)
        return (_to_trimesh(mesh),)


class Save3DModel:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "mesh": ("MESH",),
                "filename_prefix": ("STRING", {"default": "3d/model"}),
                "format": (["glb", "obj", "ply"],),
            }
        }

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "save"
    CATEGORY = "NMA 3D"

    def save(self, mesh, filename_prefix, format):
        full_output_folder, filename, counter, subfolder, _ = get_save_image_path(
            filename_prefix, get_output_directory()
        )
        meshes = mesh if isinstance(mesh, (list, tuple)) else [mesh]
        saved = []
        for i, single in enumerate(meshes):
            m = _to_trimesh(single)
            file = f"{filename}_{counter + i:05}_.{format}"
            path = os.path.join(full_output_folder, file)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if format == "glb":
                m.export(path, file_type="glb")
            elif format == "ply":
                m.export(path, file_type="ply")
            else:
                m.export(path, file_type="obj")
            saved.append({"filename": file, "type": "output", "subfolder": subfolder})
        return {"ui": {format: saved}}


# ---------------------------------------------------------------- Point-E --

_PE_DIR = os.path.join(CHECKPOINTS, "point-e", "base-40M")
_PE_CACHE = {}


def _point_e_device():
    import comfy.model_management

    return comfy.model_management.get_torch_device()


def _load_point_e(name):
    if name in _PE_CACHE:
        return _PE_CACHE[name]
    from point_e.models.configs import MODEL_CONFIGS, model_from_config
    from point_e.diffusion.configs import DIFFUSION_CONFIGS, diffusion_from_config

    device = _point_e_device()
    model = model_from_config(MODEL_CONFIGS[name], device)
    model.eval()
    fname = _PE_FILES[name]
    model.load_state_dict(torch.load(os.path.join(_PE_DIR, fname), map_location=device))
    entry = (model, diffusion_from_config(DIFFUSION_CONFIGS[name]))
    _PE_CACHE[name] = entry
    return entry


def _load_point_e_sdf():
    name = "sdf"
    if name in _PE_CACHE:
        return _PE_CACHE[name]
    from point_e.models.configs import MODEL_CONFIGS, model_from_config

    device = _point_e_device()
    model = model_from_config(MODEL_CONFIGS[name], device)
    model.eval()
    model.load_state_dict(torch.load(os.path.join(_PE_DIR, "sdf.pt"), map_location=device))
    _PE_CACHE[name] = model
    return model


class PointETextTo3D:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"multiline": True}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF}),
                "guidance_scale": ("FLOAT", {"default": 3.0, "min": 0.0, "max": 10.0, "step": 0.1}),
                "num_inference_steps": ("INT", {"default": 64, "min": 1, "max": 256}),
            }
        }

    RETURN_TYPES = ("POINT_E_PC",)
    RETURN_NAMES = ("point_cloud",)
    FUNCTION = "sample"
    CATEGORY = "NMA 3D"

    def sample(self, text, seed, guidance_scale, num_inference_steps):
        from point_e.diffusion.sampler import PointCloudSampler

        _patch_openai_clip_cache()
        device = _point_e_device()
        torch.manual_seed(seed)

        base_model, base_diff = _load_point_e("base40M-textvec")
        up_model, up_diff = _load_point_e("upsample")

        sampler = PointCloudSampler(
            device=device,
            models=[base_model, up_model],
            diffusions=[base_diff, up_diff],
            num_points=[1024, 4096 - 1024],
            aux_channels=["R", "G", "B"],
            guidance_scale=[guidance_scale, 0.0],
            model_kwargs_key_filter=("texts", ""),
            karras_steps=[num_inference_steps, num_inference_steps],
        )
        samples = None
        for x in sampler.sample_batch_progressive(batch_size=1, model_kwargs=dict(texts=[text])):
            samples = x
        pc = sampler.output_to_point_clouds(samples)[0]
        return (pc,)


_PE_FILES = {
    "base40M-textvec": "base_40m_textvec.pt",
    "upsample": "upsample_40m.pt",
}


class PointECloudToMesh:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "point_cloud": ("POINT_E_PC",),
                "smoothing": ("BOOLEAN", {"default": True}),
            }
        }

    RETURN_TYPES = ("MESH",)
    RETURN_NAMES = ("mesh",)
    FUNCTION = "convert"
    CATEGORY = "NMA 3D"

    def convert(self, point_cloud, smoothing):
        from point_e.util.pc_to_mesh import marching_cubes_mesh

        model = _load_point_e_sdf()
        mesh = marching_cubes_mesh(
            pc=point_cloud,
            model=model,
            batch_size=4096,
            grid_size=64,
            progress=False,
        )
        colors = None
        if getattr(mesh, "vertex_channels", None):
            ch = mesh.vertex_channels
            if "rgb" in ch or "colors" in ch:
                colors = np.asarray(ch.get("rgb", ch.get("colors")), dtype=np.uint8)
        out = trimesh.Trimesh(
            vertices=np.asarray(mesh.verts, dtype=np.float64),
            faces=np.asarray(mesh.faces, dtype=np.int64),
            vertex_colors=colors,
        )
        if smoothing:
            trimesh.smoothing.filter_laplacian(out, lamb=0.5, iterations=10)
        return (out,)


# ----------------------------------------------------------------- Shap-E --

_SE_DIR = os.path.join(CHECKPOINTS, "shap-e")
_SE_CACHE_DIR = _SE_DIR  # load_model cache_dir: files already live here
_SE_CACHE = None


def _load_shap_e_models():
    global _SE_CACHE
    if _SE_CACHE is not None:
        return _SE_CACHE
    from shap_e.models.download import load_model, load_config
    from shap_e.diffusion.gaussian_diffusion import diffusion_from_config

    _patch_openai_clip_cache()
    device = _point_e_device()
    xm = load_model("transmitter", device=device, cache_dir=_SE_CACHE_DIR)
    model = load_model("text300M", device=device, cache_dir=_SE_CACHE_DIR)
    diffusion = diffusion_from_config(load_config("diffusion", cache_dir=_SE_CACHE_DIR))
    _SE_CACHE = (xm, model, diffusion)
    return _SE_CACHE


class ShapETextTo3D:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"multiline": True}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF}),
                "guidance_scale": (
                    "FLOAT",
                    {"default": 15.0, "min": 0.0, "max": 30.0, "step": 0.5},
                ),
                "num_inference_steps": ("INT", {"default": 64, "min": 1, "max": 200}),
            }
        }

    RETURN_TYPES = ("SHAP_E_LATENT",)
    RETURN_NAMES = ("implicit",)
    FUNCTION = "sample"
    CATEGORY = "NMA 3D"

    def sample(self, text, seed, guidance_scale, num_inference_steps):
        from shap_e.diffusion.sample import sample_latents

        xm, model, diffusion = _load_shap_e_models()
        device = _point_e_device()
        torch.manual_seed(seed)

        latents = sample_latents(
            batch_size=1,
            model=model,
            diffusion=diffusion,
            guidance_scale=guidance_scale,
            model_kwargs=dict(texts=[text]),
            progress=False,
            clip_denoised=True,
            use_fp16=device.type == "cuda",
            use_karras=True,
            karras_steps=num_inference_steps,
            sigma_min=1e-3,
            sigma_max=160,
            s_churn=0,
            device=device,
        )
        return ((latents[0], xm),)


class ShapEMeshExtract:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "implicit": ("SHAP_E_LATENT",),
                "resolution": ("INT", {"default": 256, "min": 64, "max": 512}),
                "threshold": ("FLOAT", {"default": 0.0, "min": -1.0, "max": 1.0}),
            }
        }

    RETURN_TYPES = ("MESH",)
    RETURN_NAMES = ("mesh",)
    FUNCTION = "extract"
    CATEGORY = "NMA 3D"

    def extract(self, implicit, resolution, threshold):
        from shap_e.util.notebooks import decode_latent_mesh

        latent, xm = implicit
        decoded = decode_latent_mesh(xm, latent)
        tri = decoded.tri_mesh()
        verts = np.asarray(tri.verts, dtype=np.float64)
        faces = np.asarray(tri.faces, dtype=np.int64)
        colors = None
        vc = getattr(tri, "vertex_channels", None) or {}
        if isinstance(vc, dict):
            for key in ("rgb", "colors", "albedo"):
                if key in vc:
                    colors = np.asarray(vc[key])
                    break
        return (trimesh.Trimesh(vertices=verts, faces=faces, vertex_colors=colors),)


NODE_CLASS_MAPPINGS = {
    "Comfy3DLoadSF3DModel": Comfy3DLoadSF3DModel,
    "Comfy3DStableFast3D": Comfy3DStableFast3D,
    "Save3DModel": Save3DModel,
    "PointETextTo3D": PointETextTo3D,
    "PointECloudToMesh": PointECloudToMesh,
    "ShapETextTo3D": ShapETextTo3D,
    "ShapEMeshExtract": ShapEMeshExtract,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "Comfy3DLoadSF3DModel": "Load SF3D Model (local)",
    "Comfy3DStableFast3D": "Stable Fast 3D",
    "Save3DModel": "Save 3D Model",
    "PointETextTo3D": "Point-E Text to 3D",
    "PointECloudToMesh": "Point-E Cloud to Mesh",
    "ShapETextTo3D": "Shap-E Text to 3D",
    "ShapEMeshExtract": "Shap-E Mesh Extract",
}
