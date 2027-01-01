"""
GLB post-processing (Gen3DService mixin): validate, ingest,
decimate, chrome material.

Extracted from gen3d_service.py (T-PLT-120), verbatim.
"""

from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any

from ...core.config import config as app_config
from ..vram_manager import vram_manager
from .gen3d_backends import (
    _REPO_ROOT,
    _VALID_ROLES,
    COMFYUI_OUTPUT_DIR,
    HY3D_BACKENDS,
    OUTPUT_DIR,
    _extract_marker_json,
    _role_budget,
    _run_tool,
)

logger = logging.getLogger(__name__)


class Gen3DPostprocessMixin:
    def _postprocess_glb(
        self,
        dst: Path,
        role: str | None,
        prompt_id: str,
        *,
        apply_chrome: bool,
        concept_path: str | None = None,
    ) -> dict[str, Any]:
        """Decimate + texture-ingest + budget-check a finished GLB in place.

        Shared by the generation path (_upload_image) and the ingest path
        (ingest_existing_glb) so every GLB that reaches the preview canvas
        has passed the same cleanup stages.
        """
        if not self._is_valid_glb(dst):
            return {
                "success": False,
                "error": f"source asset missing or not a GLB: {dst}",
                "model_path": str(dst),
            }
        # Post-process: decimate if mesh is too large. When the request
        # carries an asset-budget role, the role's max_triangles cap is
        # the ceiling instead of the flat per-backend target (T-VID-12).
        budget = _role_budget(role)
        target_faces = (
            int(budget["max_triangles"])
            if budget and budget.get("max_triangles")
            else self.target_faces
        )
        decimate_result = self._decimate_if_needed(dst, target_faces)
        # Apply chrome PBR if prompt looks metallic. Only for Hy3D backends —
        # their meshes are untextured gray, while TripoSR already carries
        # vertex colors that a chrome override would destroy.
        if apply_chrome:
            try:
                if self.backend in HY3D_BACKENDS and (
                    any(k in dst.name.lower() for k in ("chrome", "robot", "metal"))
                    or decimate_result.get("decimated")
                ):
                    chrome_res = self._apply_chrome_material(dst)
                    if chrome_res.get("success"):
                        logger.info("Applied chrome material to %s", dst.name)
            except Exception as e:
                logger.debug("Chrome apply skipped: %s", e)

        # T0/T1 texture stage (spec: docs/knowledge-library/
        # texture-generation-stage-for-ai-generated-3d-assets-2026.md).
        # Runs AFTER decimate (UV/bake work on final polycount) and BEFORE
        # KTX2 ingest (which compresses whatever textures this stage emits).
        # Non-fatal by contract — failures are reported, never raised.
        ingest_role = role if role in _VALID_ROLES else "mid"
        texture_argv = ["glb", str(dst), "--role", ingest_role]
        if concept_path:
            texture_argv += ["--concept", str(concept_path)]
        tex = _run_tool("gen3d-texture.py", texture_argv, timeout=360)
        texture_stage: dict[str, Any] = {"ran": True, "ok": tex["ok"]}
        tex_payload = _extract_marker_json(tex["stdout"], "TEXTURE_RESULT")
        if tex_payload:
            texture_stage.update(tex_payload)
        if not tex["ok"] and "error" not in texture_stage:
            texture_stage["error"] = (tex["stderr"] or tex["stdout"])[-400:]
            logger.warning("Texture stage failed for %s: %s", dst.name, texture_stage["error"])

        # T-VID-12 ingest post-step: downscale textures to the role cap
        # and convert to KTX2 in place. Failures are reported, never fatal
        # — the mesh is still usable uncompressed.
        ingest = _run_tool(
            "ingest-texture.py",
            ["glb", str(dst), "--role", ingest_role, "--codec", "etc1s", "--out", str(dst)],
            timeout=900,
        )
        ingest_result: dict[str, Any] = {"ran": True, "ok": ingest["ok"]}
        if not ingest["ok"]:
            ingest_result["error"] = (ingest["stderr"] or ingest["stdout"])[-400:]
            logger.warning("Texture ingest failed for %s: %s", dst.name, ingest_result["error"])

        # Budget report: re-validate the final asset so generation results
        # carry PASS/FAIL evidence instead of a silent hard-coded target.
        check = _run_tool(
            "validation/check-asset-budget.py",
            [str(dst), "--role", ingest_role, "--json"],
            timeout=120,
        )
        budget_report: dict[str, Any]
        try:
            budget_report = json.loads(check["stdout"])
        except json.JSONDecodeError:
            budget_report = {
                "verdict": "error" if not check["ok"] else "unknown",
                "detail": (check["stderr"] or check["stdout"])[-400:],
            }

        # Final integrity gate: every stage above is allowed to fail
        # non-fatally, but the returned model_path must point at a real GLB.
        # If an external process ate the file mid-pipeline (observed once on
        # the generated_3d share), recover from the decimate leftovers rather
        # than reporting a phantom success.
        recovered_from: str | None = None
        if not self._is_valid_glb(dst):
            for candidate in (
                dst.with_suffix(".decimated.glb"),
                dst.with_suffix(".original.glb"),
            ):
                if self._is_valid_glb(candidate):
                    shutil.copy2(candidate, dst)
                    recovered_from = candidate.name
                    logger.warning(
                        "Recovered %s from leftover %s after postprocess", dst.name, candidate.name
                    )
                    break
        if not self._is_valid_glb(dst):
            return {
                "success": False,
                "error": "postprocess produced no valid GLB "
                f"(decimate={decimate_result}, texture={texture_stage.get('method', 'n/a')})",
                "model_path": str(dst),
                "decimate": decimate_result,
                "texture_stage": texture_stage,
                "texture_ingest": ingest_result,
                "budget": budget_report,
                "role": role,
            }

        # Keep generated_3d clean: _decimate_if_needed leaves a .original.glb
        # backup, but the media scanner treats every GLB as a model. The final
        # asset is valid and the backup is no longer needed.
        for backup in (dst.with_suffix(".original.glb"), dst.with_suffix(".decimated.glb")):
            try:
                backup.unlink(missing_ok=True)
            except OSError:
                logger.debug("Could not remove postprocess backup %s", backup)

        result: dict[str, Any] = {
            "success": True,
            "model_path": str(dst),
            "prompt_id": prompt_id,
            "decimate": decimate_result,
            "budget": budget_report,
            "budget_ok": budget_report.get("verdict") in ("PASS", "WARN"),
            "texture_stage": texture_stage,
            "texture_ingest": ingest_result,
            "role": role,
        }
        if recovered_from:
            result["recovered_from"] = recovered_from
            result["warning"] = (
                f"final GLB was missing after postprocess; restored from {recovered_from}"
            )

        # Asset registry (schema v25): record the finished GLB so track↔asset
        # queries can find it. Best-effort — register_asset never raises.
        try:
            from ..asset_registry import register_asset

            register_asset(
                "model_3d",
                str(dst),
                name=dst.name,
                source="gen3d",
                meta={
                    "prompt_id": prompt_id,
                    "role": role,
                    "budget_verdict": budget_report.get("verdict"),
                    "texture_stage": texture_stage.get("method"),
                    "recovered_from": recovered_from,
                },
            )
        except Exception as e:  # noqa: BLE001 - bookkeeping must not fail generation
            logger.debug("asset registry skipped for %s: %s", dst.name, e)
        return result

    @staticmethod
    def _is_valid_glb(path: Path) -> bool:
        """True when path exists, is non-trivial, and carries the glTF magic."""
        try:
            if not path.is_file() or path.stat().st_size < 20:
                return False
            with path.open("rb") as fh:
                return fh.read(4) == b"glTF"
        except OSError:
            return False

    # Roots an ingest source path may resolve under. Anything else is rejected
    # so the endpoint can't be used to decimate arbitrary files on disk.
    _INGEST_ROOTS = ("packages/frontend/public",)

    async def ingest_existing_glb(self, src: str, role: str | None = None) -> dict[str, Any]:
        """Run the generation cleanup pipeline on an existing GLB/GLTF.

        Covers assets produced outside the generate flow (experiments,
        downloads, hand-built meshes). The source is copied into
        OUTPUT_DIR under a sanitized ``ingest_`` name so the original is
        never modified; the copy then goes through decimate -> KTX2 texture
        ingest -> asset-budget validation, same as a fresh generation.

        Texture generation runs under VRAM management (begin/end 3D
        generation) so Blender + toktx don't compete with resident Ollama
        models on the 8 GB card.
        """
        src_path = Path(src)
        if not src_path.is_absolute():
            src_path = _REPO_ROOT / src_path
        try:
            resolved = src_path.resolve()
        except OSError:
            return {"success": False, "error": "path could not be resolved"}

        allowed_roots = [(_REPO_ROOT / rel).resolve() for rel in self._INGEST_ROOTS] + [
            app_config.output_dir.resolve(),
            COMFYUI_OUTPUT_DIR.resolve(),
        ]
        if not any(resolved.is_relative_to(root) for root in allowed_roots):
            return {
                "success": False,
                "error": "path is outside the allowed asset roots "
                f"({', '.join(str(r) for r in allowed_roots)})",
            }
        if resolved.suffix.lower() not in {".glb", ".gltf"} or not resolved.is_file():
            return {"success": False, "error": "source is not a .glb/.gltf file"}

        import subprocess

        # Sketchfab-style imports all share the stem "scene" — disambiguate
        # with the parent directory so ingested assets stay identifiable.
        stem = resolved.stem
        if stem.lower() in {"scene", "asset", "model", "mesh"}:
            stem = f"{resolved.parent.name}_{stem}"
        dst = OUTPUT_DIR / f"ingest_{self._sanitize_name(stem)}_{int(time.time())}.glb"
        if resolved.suffix.lower() == ".gltf":
            # A .gltf is JSON referencing external .bin/texture files — copying
            # just it produces a broken GLB. gltf-transform `copy` resolves
            # the external resources and writes a self-contained .glb.
            pnpm = shutil.which("pnpm") or shutil.which("pnpm.cmd")
            if not pnpm:
                return {"success": False, "error": "pnpm not found; cannot convert .gltf to .glb"}
            conv = subprocess.run(
                [pnpm, "dlx", "@gltf-transform/cli@4.5.1", "copy", str(resolved), str(dst)],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
            if conv.returncode != 0 or not dst.is_file():
                return {
                    "success": False,
                    "error": "gltf->glb conversion failed: "
                    + (conv.stderr or conv.stdout or "unknown")[-300:],
                }
        else:
            try:
                shutil.copy2(resolved, dst)
            except OSError as e:
                return {"success": False, "error": f"could not stage source: {e}"}

        # Chrome auto-apply is name-triggered only for ingested assets — the
        # generation path's blanket 'any decimated mesh' rule would repaint
        # vertex-colored imports.
        apply_chrome = any(k in dst.name.lower() for k in ("chrome", "robot", "metal"))

        # System RAM preflight: Blender decimate + T0/T1 bake/project and
        # toktx KTX2 encoding all consume system RAM. If physical RAM is
        # critically low, warn so the operator knows texture ingest may
        # thrash the pagefile. Thresholds match tools/resource-watchdog.py.
        import psutil

        vm = psutil.virtual_memory()
        avail_gb = vm.available / (1024 * 1024 * 1024)
        ram_level = "OK"
        if avail_gb < 1.0:
            ram_level = "CRITICAL"
            logger.warning(
                "Texture ingest starting with critically low system RAM: %.1fGB available",
                avail_gb,
            )
        elif avail_gb < 2.0:
            ram_level = "WARN"
            logger.warning(
                "Texture ingest starting with low system RAM: %.1fGB available", avail_gb
            )

        # Texture generation runs Blender (decimate + T0/T1 bake/project) and
        # toktx KTX2 encoding — CPU-bound but VRAM-adjacent. Coordinate with
        # the VRAM manager so Ollama is offloaded during this work and
        # reloaded after, preventing OOM on the 8 GB card.
        vram_result = await vram_manager.begin_3d_generation()
        if not vram_result.get("success"):
            logger.warning(
                "Texture ingest proceeding without VRAM management: %s",
                vram_result.get("error", "insufficient VRAM"),
            )
        try:
            result = self._postprocess_glb(
                dst, role=role, prompt_id="ingest", apply_chrome=apply_chrome
            )
        finally:
            if vram_result.get("success"):
                await vram_manager.end_3d_generation()
        result["source"] = str(resolved)
        result["system_ram"] = {
            "level": ram_level,
            "available_gb": round(avail_gb, 2),
            "percent_used": vm.percent,
        }
        return result

    def _decimate_if_needed(self, glb_path: Path, target_faces: int = 50000) -> dict:
        """Decimate a GLB mesh if it exceeds the target face count.
        Uses Blender's Python API to reduce polygon count for manageable file sizes.
        """
        try:
            import subprocess

            blender_exe = app_config.blender_exe
            script_path = Path(__file__).parent / "decimate_glb.py"

            if not blender_exe:
                return {"decimated": False, "reason": "blender_not_found"}
            if not script_path.exists():
                logger.warning("Decimation script not found: %s", script_path)
                return {"decimated": False, "reason": "script_not_found"}

            # Create temp output path
            temp_output = glb_path.with_suffix(".decimated.glb")

            result = subprocess.run(
                [
                    blender_exe,
                    "--background",
                    "--python",
                    str(script_path),
                    "--",
                    str(glb_path),
                    str(temp_output),
                    str(target_faces),
                ],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=180,  # 3 minutes max for large meshes
            )

            if result.returncode == 0 and temp_output.exists():
                # Replace original with decimated version
                original_size = glb_path.stat().st_size
                temp_size = temp_output.stat().st_size

                if temp_size < original_size:
                    # Backup original and replace
                    backup_path = glb_path.with_suffix(".original.glb")
                    if not backup_path.exists():
                        glb_path.rename(backup_path)
                    temp_output.rename(glb_path)

                    logger.info(
                        "Decimated %s: %.1fMB -> %.1fMB",
                        glb_path.name,
                        original_size / 1024 / 1024,
                        glb_path.stat().st_size / 1024 / 1024,
                    )
                    return {
                        "decimated": True,
                        "original_size_mb": round(original_size / 1024 / 1024, 1),
                        "final_size_mb": round(glb_path.stat().st_size / 1024 / 1024, 1),
                    }
                else:
                    # Decimated version is larger (shouldn't happen often)
                    temp_output.unlink(missing_ok=True)
                    return {"decimated": False, "reason": "decimated_larger"}
            else:
                logger.warning(
                    "Decimation failed: %s", result.stderr[:500] if result.stderr else "unknown"
                )
                return {"decimated": False, "reason": "blender_error"}

        except subprocess.TimeoutExpired:
            logger.warning("Decimation timed out for %s", glb_path.name)
            return {"decimated": False, "reason": "timeout"}
        except Exception as e:
            logger.warning("Decimation error for %s: %s", glb_path.name, e)
            return {"decimated": False, "reason": str(e)}

    def _apply_chrome_material(self, glb_path: Path) -> dict:
        """Apply chrome PBR material to an untextured GLB (fast variant is always gray)."""
        try:
            import subprocess

            blender_exe = app_config.blender_exe
            script_path = Path(__file__).parent / "apply_chrome.py"
            if not blender_exe or not script_path.exists():
                return {"success": False, "reason": "blender_or_script_not_found"}
            tmp = glb_path.with_suffix(".chrome.glb")
            result = subprocess.run(
                [
                    blender_exe,
                    "--background",
                    "--python",
                    str(script_path),
                    "--",
                    str(glb_path),
                    str(tmp),
                ],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0 and tmp.exists():
                # replace original with chromed version
                tmp.replace(glb_path)
                return {"success": True}
            return {"success": False, "reason": result.stderr[:500] if result.stderr else "unknown"}
        except Exception as e:
            return {"success": False, "reason": str(e)}
