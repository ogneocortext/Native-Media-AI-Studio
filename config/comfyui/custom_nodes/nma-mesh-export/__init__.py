"""Export a ComfyUI MESH output to GLB on disk.

The Flowty TripoSR pack's viewer only writes .obj with a hardcoded
"meshsave" prefix. This node takes any MESH output (a trimesh.Trimesh),
exports GLB with vertex colors preserved, and honors a caller-chosen
filename_prefix including a "subfolder/name" layout, matching the
Hy3DExportMesh convention used by the NMA 3D backend.

Also carries the transformers>=5 compatibility shim for TripoSR: the
released checkpoint uses pre-v5 ViT parameter names, so checkpoint keys
are remapped at load_state_dict time. Kept here (not in the vendored
pack) so `git pull` on ComfyUI-Flowty-TripoSR can't wipe it.
"""

import os
import sys

import numpy as np
import trimesh
from folder_paths import get_output_directory, get_save_image_path

# transformers>=5 renamed ViT parameters (encoder.layer -> layers,
# attention.attention.query -> attention.q_proj, etc). The released
# TripoSR checkpoint still uses the old names.
_VIT_V5_KEYMAP = (
    (".encoder.layer.", ".layers."),
    (".attention.attention.query", ".attention.q_proj"),
    (".attention.attention.key", ".attention.k_proj"),
    (".attention.attention.value", ".attention.v_proj"),
    (".attention.output.dense", ".attention.o_proj"),
    (".intermediate.dense", ".mlp.fc1"),
    (".output.dense", ".mlp.fc2"),
)


def _transformers_v5_plus() -> bool:
    try:
        import transformers

        return int(transformers.__version__.split(".")[0]) >= 5
    except Exception:
        return False


def _remap_legacy_vit_keys(state_dict):
    out = {}
    for key, value in state_dict.items():
        if key.startswith("image_tokenizer."):
            for old, new in _VIT_V5_KEYMAP:
                key = key.replace(old, new)
        out[key] = value
    return out


def _patch_triposr_vit_keys() -> None:
    """Wrap TSR.load_state_dict so legacy ViT checkpoint keys load on
    transformers>=5. No-op when the Flowty pack or transformers v5 is absent.
    """
    if not _transformers_v5_plus():
        return
    custom_nodes = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for entry in os.listdir(custom_nodes):
        tsr_pkg = os.path.join(custom_nodes, entry, "tsr")
        if os.path.isfile(os.path.join(tsr_pkg, "system.py")):
            if tsr_pkg not in sys.path:
                sys.path.insert(0, os.path.dirname(tsr_pkg))
            try:
                from tsr.system import TSR
            except Exception:
                return
            if getattr(TSR.load_state_dict, "_nma_vit_remap", False):
                return
            original = TSR.load_state_dict

            def _patched(self, state_dict, *args, **kwargs):
                if isinstance(state_dict, dict):
                    state_dict = _remap_legacy_vit_keys(state_dict)
                return original(self, state_dict, *args, **kwargs)

            _patched._nma_vit_remap = True
            TSR.load_state_dict = _patched
            return


_patch_triposr_vit_keys()


class ExportMeshGLB:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "mesh": ("MESH",),
                "filename_prefix": ("STRING", {"default": "3d/mesh"}),
            }
        }

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "export"
    CATEGORY = "NMA 3D"

    def export(self, mesh, filename_prefix):
        full_output_folder, filename, counter, subfolder, _ = get_save_image_path(
            filename_prefix, get_output_directory()
        )
        saved = []
        meshes = mesh if isinstance(mesh, (list, tuple)) else [mesh]
        for i, single_mesh in enumerate(meshes):
            file = f"{filename}_{counter + i:05}_.glb"
            path = os.path.join(full_output_folder, file)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if isinstance(single_mesh, trimesh.Trimesh):
                single_mesh.export(path, file_type="glb")
            else:
                trimesh.Trimesh(
                    vertices=np.asarray(single_mesh.vertices),
                    faces=np.asarray(single_mesh.faces),
                    vertex_colors=(
                        np.asarray(single_mesh.visual.vertex_colors)
                        if hasattr(single_mesh.visual, "vertex_colors")
                        else None
                    ),
                ).export(path, file_type="glb")
            saved.append({"filename": file, "type": "output", "subfolder": subfolder})
        return {"ui": {"glb": saved}}


NODE_CLASS_MAPPINGS = {"ExportMeshGLB": ExportMeshGLB}
NODE_DISPLAY_NAME_MAPPINGS = {"ExportMeshGLB": "Export Mesh GLB"}
