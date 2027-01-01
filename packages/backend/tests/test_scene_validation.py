"""Tests for the shared scene-spec/v0 validator (T-VID-05 / T-VID-12)."""

import copy
import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.services.scene_validation import (
    load_budget_config,
    validate_scene_file,
    validate_scene_spec,
)

REGISTRIES = {
    "camera_rigs": {"orbit": {}},
    "lenses": {"lens-35": {"focal_mm": 35}},
    "lighting_rigs": {"lighting-three-point": {"dynamic_lights": 3}},
    "looks": {"look-teal-orange": {}},
    "primitives": {"cylinder": {}, "bars": {}, "sphere": {}},
    "materials": {
        "mat-brushed-steel": {},
        "mat-emissive-strip": {},
        "mat-ceramic": {},
        "mat-glass-frosted": {},
    },
    "characters": {"char-veyra": {"version": "1.2.0", "bones": 64}},
}


def _scene() -> dict:
    return {
        "schema": "scene-spec/v0",
        "id": "scene-monolith-test",
        "version": 1,
        "title": "Monolith test",
        "duration_seconds": 30.0,
        "fps": 24,
        "stage": {
            "bounds": {"radius": 6.0, "floor_y": 0.0},
            "environment": "studio-void",
            "background": "#0a0a12",
        },
        "camera": {"rig": "orbit", "lens": "lens-35"},
        "lighting_rig": "lighting-three-point",
        "look": "look-teal-orange",
        "grade_strength": 0.8,
        "objects": [
            {
                "id": "monolith",
                "type": "cylinder",
                "params": {
                    "radiusTop": 0.7,
                    "radiusBottom": 1.0,
                    "height": 4.2,
                },
                "material": "mat-brushed-steel",
                "transform": {
                    "position": [0, 2.1, 0],
                    "rotation": [0, 0, 0],
                    "scale": [1, 1, 1],
                },
                "relations": [{"rel": "on", "target": "stage-floor"}],
                "bindings": [
                    {
                        "prop": "material.emissive.intensity",
                        "feature": "kick",
                        "curve": "pulse",
                        "amount": 0.4,
                    }
                ],
            },
            {
                "id": "bars-ring",
                "type": "bars",
                "params": {"count": 32},
                "material": "mat-emissive-strip",
                "transform": {
                    "position": [0, 0.5, 0],
                    "rotation": [0, 0, 0],
                    "scale": [1, 1, 1],
                },
                "relations": [{"rel": "aligned", "target": "monolith"}],
            },
            {
                "id": "sat-a",
                "type": "sphere",
                "params": {"radius": 0.5},
                "material": "mat-ceramic",
                "transform": {
                    "position": [-2.5, 0.5, -1.0],
                    "rotation": [0, 0, 0],
                    "scale": [1, 1, 1],
                },
                "relations": [{"rel": "on", "target": "stage-floor"}],
            },
            {
                "id": "sat-b",
                "type": "sphere",
                "params": {"radius": 0.35},
                "material": "mat-glass-frosted",
                "transform": {
                    "position": [2.5, 0.35, 0.8],
                    "rotation": [0, 0, 0],
                    "scale": [1, 1, 1],
                },
                "relations": [{"rel": "on", "target": "stage-floor"}],
            },
        ],
        "characters": [
            {
                "instance_id": "hero-1",
                "asset": {"id": "char-veyra", "version": "1.2.0"},
                "transform": {
                    "position": [0, 0, -2.2],
                    "rotation": [0, 180, 0],
                    "scale": [1, 1, 1],
                },
                "overrides": {"animation": {"clip": "idle_sway"}},
            }
        ],
        "passes": {
            "beauty": True,
            "depth": {"scale": 0.5, "near": 0.5, "far": 10.0},
            "normals": {"scale": 1.0},
            "segmentation": {"granularity": "object"},
            "pose": "auto",
            "camera": True,
        },
        "analysis": {
            "beat_grid": "output/beat_data/test.json",
            "stems": "output/stems/test/",
        },
    }


def _validated(spec: dict, **kwargs):
    return validate_scene_spec(
        spec,
        budgets=load_budget_config(),
        registries=REGISTRIES,
        analysis_features={"kick"},
        **kwargs,
    )


def test_valid_scene_passes_and_declares_features():
    report = _validated(_scene())
    assert report.ok, [v.message for v in report.errors]
    assert "characters" in report.features_used
    assert "relations" in report.features_used
    assert "bindings" in report.features_used
    assert "passes" in report.features_used
    assert "analysis" in report.features_used


def test_over_budget_skinned_meshes_rejected():
    spec = _scene()
    for index in range(8):
        spec["characters"].append(
            {
                "instance_id": f"extra-{index}",
                "asset": {"id": "char-veyra", "version": "1.2.0"},
                "transform": {
                    "position": [0, 0, -2.2 - index],
                    "rotation": [0, 0, 0],
                    "scale": [1, 1, 1],
                },
            }
        )
    report = _validated(spec)
    assert not report.ok
    assert any(v.code == "budget.skinned_meshes" for v in report.errors)


def test_over_budget_dynamic_lights_rejected():
    registries = copy.deepcopy(REGISTRIES)
    registries["lighting_rigs"]["lighting-three-point"]["dynamic_lights"] = 4
    report = validate_scene_spec(
        _scene(),
        budgets=load_budget_config(),
        registries=registries,
        analysis_features={"kick"},
    )
    assert not report.ok
    assert any(v.code == "budget.dynamic_lights" for v in report.errors)


def test_over_budget_unique_materials_rejected():
    spec = _scene()
    spec["objects"] = [
        {
            "id": f"mat-{index}",
            "type": "sphere",
            "params": {"radius": 0.25},
            "material": {"baseColorFactor": [1.0, 1.0, 1.0, 1.0]},
            "transform": {
                "position": [index * 1.5, 0.5, 0],
                "rotation": [0, 0, 0],
                "scale": [1, 1, 1],
            },
        }
        for index in range(41)
    ]
    report = _validated(spec)
    assert not report.ok
    assert any(v.code == "budget.unique_materials" for v in report.errors)


def test_relation_cycle_rejected():
    spec = _scene()
    spec["objects"][0]["relations"] = [{"rel": "on", "target": "sat-a"}]
    spec["objects"][2]["relations"] = [{"rel": "on", "target": "monolith"}]
    report = _validated(spec)
    assert not report.ok
    assert any(v.code == "relation.cycle" for v in report.errors)


def test_binding_prop_curve_and_amount_rejected():
    spec = _scene()
    spec["objects"][0]["bindings"] = [
        {
            "prop": "position.z",
            "feature": "kick",
            "curve": "bounce",
            "amount": 0.9,
        }
    ]
    report = _validated(spec)
    codes = {v.code for v in report.errors}
    assert "binding.curve" in codes
    assert "binding.amount" in codes


def test_binding_feature_not_in_analysis_rejected():
    spec = _scene()
    spec["objects"][0]["bindings"][0]["feature"] = "section.drums"
    report = _validated(spec)
    assert not report.ok
    assert any(v.code == "binding.feature_unverified" for v in report.errors)


def test_identity_override_rejected():
    spec = _scene()
    spec["characters"][0]["overrides"] = {
        "mesh": "other-asset",
        "transform": {"scale": [1, 2, 1]},
    }
    report = _validated(spec)
    codes = {v.code for v in report.errors}
    assert "identity.override" in codes


def test_schema_missing_field_rejected():
    spec = _scene()
    spec.pop("passes")
    report = _validated(spec)
    assert not report.ok
    assert any(v.code == "schema.missing_field" for v in report.errors)


def test_pass_depth_range_rejected():
    spec = _scene()
    spec["passes"]["depth"]["far"] = 0.1
    report = _validated(spec)
    assert not report.ok
    assert any(v.code == "pass.range" for v in report.errors)


def test_validate_scene_file(tmp_path: Path):
    path = tmp_path / "scene.json"
    path.write_text(json.dumps(_scene()), encoding="utf-8")
    report = validate_scene_file(
        path,
        budgets=load_budget_config(),
        registries=REGISTRIES,
        analysis_features={"kick"},
    )
    assert report.ok


def test_validate_scene_endpoint_accepts_valid_scene():
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        "/api/3d/validate-scene",
        json={
            "spec": _scene(),
            "registries": REGISTRIES,
            "analysis_features": ["kick"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert "characters" in body["features_used"]


def test_validate_scene_endpoint_rejects_over_budget_scene():
    spec = _scene()
    spec["characters"].extend(
        {
            "instance_id": f"extra-{index}",
            "asset": {"id": "char-veyra", "version": "1.2.0"},
            "transform": {
                "position": [0, 0, -2.2 - index],
                "rotation": [0, 0, 0],
                "scale": [1, 1, 1],
            },
        }
        for index in range(8)
    )
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        "/api/3d/validate-scene",
        json={"spec": spec, "registries": REGISTRIES, "analysis_features": ["kick"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert any(v["code"] == "budget.skinned_meshes" for v in body["errors"])


def test_cli_accepts_valid_scene(tmp_path: Path):
    scene = tmp_path / "scene.json"
    scene.write_text(json.dumps(_scene()), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[3] / "tools" / "validation" / "validate-scene.py"),
            str(scene),
            "--json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["ok"] is True


def test_cli_rejects_over_budget_scene(tmp_path: Path):
    spec = _scene()
    spec["characters"].extend(
        {
            "instance_id": f"extra-{index}",
            "asset": {"id": "char-veyra", "version": "1.2.0"},
            "transform": {
                "position": [0, 0, -2.2 - index],
                "rotation": [0, 0, 0],
                "scale": [1, 1, 1],
            },
        }
        for index in range(8)
    )
    scene = tmp_path / "scene.json"
    scene.write_text(json.dumps(spec), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[3] / "tools" / "validation" / "validate-scene.py"),
            str(scene),
            "--json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 1
    assert any(v["code"] == "budget.skinned_meshes" for v in json.loads(result.stdout)["errors"])
