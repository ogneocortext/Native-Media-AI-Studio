"""Shared validator for scene-spec/v0 (T-VID-05, budget gate T-VID-12).

The scene spec is data, not a builder script. This module checks a spec before
any engine starts: schema shape, registry references, scene budgets, pass
sanity, spatial relations, audio bindings, and character identity overrides.

Registry shape (all optional; missing registries produce warnings and skip the
corresponding reference checks):

    {
      "camera_rigs": {"orbit": {}},
      "lenses": {"lens-35": {"focal_mm": 35}},
      "lighting_rigs": {"lighting-three-point": {"dynamic_lights": 3}},
      "looks": {"look-teal-orange": {}},
      "primitives": {
        "cylinder": {"params": {"radiusTop": {"min": 0.05, "max": 5.0}}}
      },
      "materials": {"mat-brushed-steel": {}},
      "characters": {"char-veyra": {"version": "1.2.0", "bones": 80}}
    }

A missing primitive/material registry means the spec may use any vocabulary
until T-VID-18 lands; pass `registries` to enforce the real vocabularies.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_BUDGET_CONFIG = REPO_ROOT / "config" / "asset-budgets.json"

RELATIONS = frozenset(
    {
        "on",
        "above",
        "below",
        "left-of",
        "right-of",
        "in-front-of",
        "behind",
        "aligned",
        "facing",
        "near",
    }
)
BINDING_PROP_RE = re.compile(
    r"^(?:scale\.[xyz]|position\.[xyz]|rotation\.[xyz]"
    r"|material\.(?:emissive\.intensity|baseColorFactor|roughness|metallic))$"
)
BINDING_FEATURE_RE = re.compile(
    r"^(?:kick|snare|beat|bar|loudness"
    r"|section\.[A-Za-z0-9_.-]+"
    r"|stem_energy\.[A-Za-z0-9_.-]+)$"
)
BINDING_CURVES = frozenset({"pulse", "swell", "hold", "ramp"})
GRANULARITIES = frozenset({"object", "part", "pixel"})
IDENTIFIER_OVERRIDES = frozenset({"transform", "materials", "animation", "visibility", "lod_bias"})


@dataclass(frozen=True)
class Violation:
    code: str
    path: str
    message: str


@dataclass
class ValidationReport:
    ok: bool
    errors: list[Violation] = field(default_factory=list)
    warnings: list[Violation] = field(default_factory=list)
    features_used: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "errors": [v.__dict__ for v in self.errors],
            "warnings": [v.__dict__ for v in self.warnings],
            "features_used": self.features_used,
        }


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_object(value: Any) -> bool:
    return isinstance(value, dict)


def _array3(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 3 and all(_is_number(item) for item in value)


def _number(value: Any) -> float | None:
    return float(value) if _is_number(value) else None


def _load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not _is_object(data):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def load_budget_config(path: Path | str | None = None) -> dict[str, Any]:
    """Load machine-readable asset/scene budgets from config/asset-budgets.json."""
    return _load_json(Path(path) if path else DEFAULT_BUDGET_CONFIG)


class _Validator:
    def __init__(
        self,
        spec: Any,
        budgets: dict[str, Any],
        registries: dict[str, Any] | None,
        analysis_features: set[str] | None,
    ) -> None:
        self.spec = spec
        self.budgets = budgets
        self.registries = registries or {}
        self.analysis_features = analysis_features
        self.errors: list[Violation] = []
        self.warnings: list[Violation] = []

    def error(self, code: str, path: str, message: str) -> None:
        self.errors.append(Violation(code, path, message))

    def warn(self, code: str, path: str, message: str) -> None:
        self.warnings.append(Violation(code, path, message))

    def run(self) -> ValidationReport:
        if not _is_object(self.spec):
            self.error("schema.root", "$", "scene spec must be a JSON object")
            return self._report()

        self._validate_schema()
        self._validate_references()
        self._validate_budget()
        self._validate_passes()
        self._validate_relations()
        self._validate_bindings()
        self._validate_identity()
        return self._report()

    def _report(self) -> ValidationReport:
        features: list[str] = []
        if self._characters():
            features.append("characters")
        if self._relations():
            features.append("relations")
        if self._bindings():
            features.append("bindings")
        if _is_object(self.spec.get("passes")):
            features.append("passes")
        if _is_object(self.spec.get("analysis")):
            features.append("analysis")
        return ValidationReport(
            ok=not self.errors,
            errors=list(self.errors),
            warnings=list(self.warnings),
            features_used=features,
        )

    def _objects(self) -> list[dict[str, Any]]:
        objects = self.spec.get("objects") if _is_object(self.spec) else None
        return [item for item in objects if _is_object(item)] if isinstance(objects, list) else []

    def _characters(self) -> list[dict[str, Any]]:
        characters = self.spec.get("characters") if _is_object(self.spec) else None
        return (
            [item for item in characters if _is_object(item)]
            if isinstance(characters, list)
            else []
        )

    def _relations(self) -> list[dict[str, Any]]:
        relations: list[dict[str, Any]] = []
        for obj in self._objects():
            values = obj.get("relations")
            if isinstance(values, list):
                relations.extend(item for item in values if _is_object(item))
        return relations

    def _bindings(self) -> list[dict[str, Any]]:
        bindings: list[dict[str, Any]] = []
        for obj in self._objects():
            values = obj.get("bindings")
            if isinstance(values, list):
                bindings.extend(item for item in values if _is_object(item))
        return bindings

    def _validate_schema(self) -> None:
        spec = self.spec
        required = (
            "schema",
            "id",
            "version",
            "title",
            "duration_seconds",
            "fps",
            "stage",
            "camera",
            "lighting_rig",
            "look",
            "grade_strength",
            "objects",
            "characters",
            "passes",
            "analysis",
        )
        for key in required:
            if key not in spec:
                self.error("schema.missing_field", f"$.{key}", f"missing required field {key!r}")

        if spec.get("schema") != "scene-spec/v0":
            self.error("schema.enum", "$.schema", "schema must be 'scene-spec/v0'")
        if spec.get("version") != 1:
            self.error("schema.type", "$.version", "version must be 1")
        if not _is_text(spec.get("id")):
            self.error("schema.type", "$.id", "id must be a non-empty string")
        if not _is_text(spec.get("title")):
            self.error("schema.type", "$.title", "title must be a non-empty string")

        duration = _number(spec.get("duration_seconds"))
        if duration is None or duration <= 0:
            self.error("schema.type", "$.duration_seconds", "duration_seconds must be > 0")
        fps = spec.get("fps")
        if not isinstance(fps, int) or isinstance(fps, bool) or fps <= 0:
            self.error("schema.type", "$.fps", "fps must be a positive integer")

        stage = spec.get("stage")
        if not _is_object(stage):
            self.error("schema.type", "$.stage", "stage must be an object")
        else:
            bounds = stage.get("bounds")
            if not _is_object(bounds):
                self.error("schema.type", "$.stage.bounds", "stage.bounds must be an object")
            else:
                radius = _number(bounds.get("radius"))
                if radius is None or radius <= 0:
                    self.error(
                        "schema.type",
                        "$.stage.bounds.radius",
                        "radius must be > 0",
                    )
                floor_y = _number(bounds.get("floor_y"))
                if floor_y is None:
                    self.error(
                        "schema.type",
                        "$.stage.bounds.floor_y",
                        "floor_y must be a number",
                    )
            if not _is_text(stage.get("environment")):
                self.error(
                    "schema.type",
                    "$.stage.environment",
                    "environment must be a non-empty string",
                )
            if not _is_text(stage.get("background")):
                self.error(
                    "schema.type",
                    "$.stage.background",
                    "background must be a non-empty string",
                )

        camera = spec.get("camera")
        if not _is_object(camera):
            self.error("schema.type", "$.camera", "camera must be an object")
        else:
            if camera.get("rig") is not None and not _is_text(camera.get("rig")):
                self.error("schema.type", "$.camera.rig", "camera.rig must be a string or null")
            lens = camera.get("lens")
            if not (_is_text(lens) or _is_object(lens)):
                self.error("schema.type", "$.camera.lens", "camera.lens must be a string or object")

        if not _is_text(spec.get("lighting_rig")):
            self.error(
                "schema.type",
                "$.lighting_rig",
                "lighting_rig must be a non-empty string",
            )
        if not _is_text(spec.get("look")):
            self.error("schema.type", "$.look", "look must be a non-empty string")
        grade = _number(spec.get("grade_strength"))
        if grade is None or not 0.0 <= grade <= 1.0:
            self.error(
                "schema.type",
                "$.grade_strength",
                "grade_strength must be between 0 and 1",
            )

        if not isinstance(spec.get("objects"), list):
            self.error("schema.type", "$.objects", "objects must be an array")
        if not isinstance(spec.get("characters"), list):
            self.error("schema.type", "$.characters", "characters must be an array")
        if not _is_object(spec.get("passes")):
            self.error("schema.type", "$.passes", "passes must be an object")

        analysis = spec.get("analysis")
        if not _is_object(analysis):
            self.error("schema.type", "$.analysis", "analysis must be an object")
        else:
            if not _is_text(analysis.get("beat_grid")):
                self.error(
                    "schema.type",
                    "$.analysis.beat_grid",
                    "analysis.beat_grid must be a non-empty string",
                )
            if not _is_text(analysis.get("stems")):
                self.error(
                    "schema.type",
                    "$.analysis.stems",
                    "analysis.stems must be a non-empty string",
                )

        for index, obj in enumerate(self._objects()):
            path = f"$.objects[{index}]"
            if not _is_text(obj.get("id")):
                self.error("schema.type", f"{path}.id", "object id must be a non-empty string")
            if obj.get("asset") is None and not _is_text(obj.get("type")):
                self.error(
                    "schema.type",
                    f"{path}.type",
                    "object.type must be a non-empty string unless object.asset is set",
                )
            if obj.get("material") is None and not _is_object(obj.get("material")):
                self.error(
                    "schema.type",
                    f"{path}.material",
                    "object.material must be a material id or inline object",
                )
            transform = obj.get("transform")
            if not _is_object(transform):
                self.error("schema.type", f"{path}.transform", "object.transform must be an object")
            else:
                for key in ("position", "rotation", "scale"):
                    if not _array3(transform.get(key)):
                        self.error(
                            "schema.type",
                            f"{path}.transform.{key}",
                            f"transform.{key} must be a 3-number array",
                        )
            relations = obj.get("relations", [])
            if not isinstance(relations, list):
                self.error("schema.type", f"{path}.relations", "relations must be an array")
            bindings = obj.get("bindings", [])
            if not isinstance(bindings, list):
                self.error("schema.type", f"{path}.bindings", "bindings must be an array")

        seen_object_ids: set[str] = set()
        for index, obj in enumerate(self._objects()):
            obj_id = obj.get("id")
            if not _is_text(obj_id):
                continue
            if obj_id in seen_object_ids:
                self.error(
                    "schema.duplicate_id",
                    f"$.objects[{index}].id",
                    f"duplicate object id {obj_id!r}",
                )
            seen_object_ids.add(obj_id)

        seen_instance_ids: set[str] = set()
        for index, char in enumerate(self._characters()):
            instance_id = char.get("instance_id")
            if not _is_text(instance_id):
                continue
            if instance_id in seen_instance_ids:
                self.error(
                    "schema.duplicate_id",
                    f"$.characters[{index}].instance_id",
                    f"duplicate character instance_id {instance_id!r}",
                )
            seen_instance_ids.add(instance_id)

        for index, char in enumerate(self._characters()):
            path = f"$.characters[{index}]"
            if not _is_text(char.get("instance_id")):
                self.error(
                    "schema.type",
                    f"{path}.instance_id",
                    "character instance_id must be a non-empty string",
                )
            asset = char.get("asset")
            if not _is_object(asset):
                self.error("schema.type", f"{path}.asset", "character.asset must be an object")
            else:
                if not _is_text(asset.get("id")) or not _is_text(asset.get("version")):
                    self.error(
                        "schema.type",
                        f"{path}.asset",
                        "character.asset needs non-empty id and version",
                    )
            if not _is_object(char.get("transform")):
                self.error(
                    "schema.type", f"{path}.transform", "character.transform must be an object"
                )
            overrides = char.get("overrides")
            if overrides is not None and not _is_object(overrides):
                self.error(
                    "schema.type",
                    f"{path}.overrides",
                    "character.overrides must be an object",
                )

    def _validate_references(self) -> None:
        if not self.registries:
            self.warn(
                "ref.registries_missing",
                "$.registries",
                "no registries supplied; reference membership and primitive bounds are not checked",
            )
            return

        for registry_name in (
            "camera_rigs",
            "lenses",
            "lighting_rigs",
            "looks",
            "primitives",
            "materials",
            "characters",
        ):
            if registry_name not in self.registries:
                self.warn(
                    "ref.registry_missing",
                    f"$.registries.{registry_name}",
                    f"{registry_name} registry not supplied",
                )

        camera = self.spec.get("camera")
        if _is_object(camera):
            rig = camera.get("rig")
            if _is_text(rig) and "camera_rigs" in self.registries:
                if rig not in self.registries["camera_rigs"]:
                    self.error("ref.unknown", "$.camera.rig", f"unknown camera rig {rig!r}")
            lens = camera.get("lens")
            if _is_text(lens) and "lenses" in self.registries:
                if lens not in self.registries["lenses"]:
                    self.error("ref.unknown", "$.camera.lens", f"unknown lens {lens!r}")
            elif _is_object(lens):
                focal = _number(lens.get("focal_mm"))
                if focal is None or focal <= 0:
                    self.error(
                        "schema.type",
                        "$.camera.lens.focal_mm",
                        "inline lens focal_mm must be > 0",
                    )

        lighting_rig = self.spec.get("lighting_rig")
        if _is_text(lighting_rig) and "lighting_rigs" in self.registries:
            if lighting_rig not in self.registries["lighting_rigs"]:
                self.error(
                    "ref.unknown",
                    "$.lighting_rig",
                    f"unknown lighting rig {lighting_rig!r}",
                )
        look = self.spec.get("look")
        if _is_text(look) and "looks" in self.registries:
            if look not in self.registries["looks"]:
                self.error("ref.unknown", "$.look", f"unknown look {look!r}")

        primitives = self.registries.get("primitives")
        materials = self.registries.get("materials")
        characters = self.registries.get("characters")

        for index, obj in enumerate(self._objects()):
            path = f"$.objects[{index}]"
            asset = obj.get("asset")
            if _is_object(asset):
                asset_id = asset.get("id")
                if "characters" in self.registries and asset_id in characters:
                    entry = characters[asset_id]
                    if not _is_text(asset.get("version")) or asset.get("version") != entry.get(
                        "version"
                    ):
                        self.error(
                            "ref.version_mismatch",
                            f"{path}.asset.version",
                            f"asset {asset_id!r} is version {entry.get('version')!r}, "
                            f"spec says {asset.get('version')!r}",
                        )
                elif "characters" in self.registries:
                    self.error(
                        "ref.unknown",
                        f"{path}.asset.id",
                        f"unknown character asset {asset_id!r}",
                    )
            else:
                primitive_type = obj.get("type")
                if isinstance(primitives, dict) and primitive_type not in primitives:
                    self.error(
                        "ref.unknown",
                        f"{path}.type",
                        f"unknown primitive type {primitive_type!r}",
                    )
                if isinstance(materials, dict) and _is_text(obj.get("material")):
                    if obj["material"] not in materials:
                        self.error(
                            "ref.unknown",
                            f"{path}.material",
                            f"unknown material {obj['material']!r}",
                        )
                params = obj.get("params")
                if isinstance(primitives, dict) and isinstance(params, dict):
                    bounds = primitives.get(primitive_type, {}).get("params", {})
                    if not _is_object(bounds):
                        continue
                    for key, limit in bounds.items():
                        if key not in params:
                            continue
                        value = _number(params[key])
                        if value is None:
                            self.error(
                                "schema.type",
                                f"{path}.params.{key}",
                                "primitive parameter must be a number",
                            )
                            continue
                        if isinstance(limit, dict):
                            low = _number(limit.get("min"))
                            high = _number(limit.get("max"))
                            if low is not None and value < low:
                                self.error(
                                    "budget.primitive_param",
                                    f"{path}.params.{key}",
                                    f"{key}={value} is below min {low}",
                                )
                            if high is not None and value > high:
                                self.error(
                                    "budget.primitive_param",
                                    f"{path}.params.{key}",
                                    f"{key}={value} is above max {high}",
                                )

        for index, char in enumerate(self._characters()):
            path = f"$.characters[{index}]"
            asset = char.get("asset")
            if not _is_object(asset) or "characters" not in self.registries:
                continue
            asset_id = asset.get("id")
            if asset_id not in characters:
                self.error(
                    "ref.unknown",
                    f"{path}.asset.id",
                    f"unknown character asset {asset_id!r}",
                )
                continue
            entry = characters[asset_id]
            if asset.get("version") != entry.get("version"):
                self.error(
                    "ref.version_mismatch",
                    f"{path}.asset.version",
                    f"asset {asset_id!r} is version {entry.get('version')!r}, "
                    f"spec says {asset.get('version')!r}",
                )

    def _validate_budget(self) -> None:
        caps = self.budgets.get("scene_caps")
        if not _is_object(caps):
            self.error(
                "budget.config_missing", "$.scene_caps", "scene_caps missing from budget config"
            )
            return

        objects = self._objects()
        characters = self._characters()
        draw_calls = len(objects) + len(characters)
        draw = caps.get("draw_calls")
        if _is_object(draw):
            hard = _number(draw.get("hard"))
            target = _number(draw.get("target"))
            if hard is not None and draw_calls > hard:
                self.error(
                    "budget.object_count",
                    "$",
                    f"{draw_calls} draw calls exceeds hard cap {hard:g}",
                )
            elif target is not None and draw_calls > target:
                self.warn(
                    "budget.object_count",
                    "$",
                    f"{draw_calls} draw calls exceeds target {target:g} (hard cap {hard:g})",
                )

        materials: set[str] = set()
        for index, obj in enumerate(objects):
            material = obj.get("material")
            if _is_text(material):
                materials.add(material)
            elif _is_object(material):
                materials.add(f"inline:objects[{index}]")
        material_cap = _number(caps.get("unique_materials"))
        if material_cap is not None and len(materials) > material_cap:
            self.error(
                "budget.unique_materials",
                "$.objects",
                f"{len(materials)} unique materials exceeds cap {material_cap:g}",
            )

        skinned_cap = _number(caps.get("max_skinned_meshes"))
        if skinned_cap is not None and len(characters) > skinned_cap:
            self.error(
                "budget.skinned_meshes",
                "$.characters",
                f"{len(characters)} skinned meshes exceeds cap {skinned_cap:g}",
            )

        bones_cap = _number(caps.get("bones_per_skinned_mesh"))
        character_registry = self.registries.get("characters")
        if bones_cap is not None and isinstance(character_registry, dict):
            for index, char in enumerate(characters):
                asset = char.get("asset")
                if not _is_object(asset):
                    continue
                entry = character_registry.get(asset.get("id"))
                if not _is_object(entry):
                    continue
                bones = _number(entry.get("bones"))
                if bones is not None and bones > bones_cap:
                    self.error(
                        "budget.bones_per_skin",
                        f"$.characters[{index}].asset.id",
                        f"bones={bones:g} exceeds cap {bones_cap:g}",
                    )

        lighting_registry = self.registries.get("lighting_rigs")
        lighting_rig = self.spec.get("lighting_rig")
        if isinstance(lighting_registry, dict) and _is_text(lighting_rig):
            entry = lighting_registry.get(lighting_rig)
            if _is_object(entry):
                lights = _number(entry.get("dynamic_lights"))
                light_cap = _number(caps.get("dynamic_lights"))
                if lights is not None and light_cap is not None and lights > light_cap:
                    self.error(
                        "budget.dynamic_lights",
                        "$.lighting_rig",
                        f"{lights:g} dynamic lights exceeds cap {light_cap:g}",
                    )

        self.warn(
            "budget.triangle_total_unchecked",
            "$.objects",
            "primitive triangle totals are not in the scene spec; "
            "visible_triangles_per_frame is not checked",
        )
        self.warn(
            "budget.scene_texture_unchecked",
            "$.objects",
            "the scene spec has no texture inventory; scene_texture_mb is not checked",
        )

    def _validate_passes(self) -> None:
        passes = self.spec.get("passes")
        if not _is_object(passes):
            return
        if "beauty" in passes and not isinstance(passes["beauty"], bool):
            self.error("schema.type", "$.passes.beauty", "passes.beauty must be a boolean")
        if "camera" in passes and not isinstance(passes["camera"], bool):
            self.error("schema.type", "$.passes.camera", "passes.camera must be a boolean")

        depth = passes.get("depth")
        if depth is not None:
            if not _is_object(depth):
                self.error("schema.type", "$.passes.depth", "passes.depth must be an object")
            else:
                scale = _number(depth.get("scale"))
                near = _number(depth.get("near"))
                far = _number(depth.get("far"))
                if scale is None or scale <= 0:
                    self.error("pass.scale", "$.passes.depth.scale", "depth.scale must be > 0")
                if near is None or near <= 0:
                    self.error("pass.range", "$.passes.depth.near", "depth.near must be > 0")
                if far is None or far <= 0:
                    self.error("pass.range", "$.passes.depth.far", "depth.far must be > 0")
                if near is not None and far is not None and far <= near:
                    self.error(
                        "pass.range",
                        "$.passes.depth",
                        "depth.far must be greater than depth.near",
                    )

        normals = passes.get("normals")
        if normals is not None:
            if not _is_object(normals):
                self.error("schema.type", "$.passes.normals", "passes.normals must be an object")
            else:
                scale = _number(normals.get("scale"))
                if scale is None or scale <= 0:
                    self.error(
                        "pass.scale",
                        "$.passes.normals.scale",
                        "normals.scale must be > 0",
                    )

        segmentation = passes.get("segmentation")
        if segmentation is not None:
            if not _is_object(segmentation):
                self.error(
                    "schema.type",
                    "$.passes.segmentation",
                    "passes.segmentation must be an object",
                )
            elif segmentation.get("granularity") not in GRANULARITIES:
                self.error(
                    "pass.granularity",
                    "$.passes.segmentation.granularity",
                    f"granularity must be one of {sorted(GRANULARITIES)}",
                )

        pose = passes.get("pose")
        if pose is not None and not _is_text(pose):
            self.error("schema.type", "$.passes.pose", "passes.pose must be a string")

    def _validate_relations(self) -> None:
        object_ids = {obj["id"] for obj in self._objects() if _is_text(obj.get("id"))}
        targets = object_ids | {"stage-floor"}
        graph: dict[str, set[str]] = {obj_id: set() for obj_id in object_ids}

        for index, obj in enumerate(self._objects()):
            obj_id = obj.get("id")
            if not _is_text(obj_id):
                continue
            relations = obj.get("relations", [])
            if not isinstance(relations, list):
                continue
            for rel_index, relation in enumerate(relations):
                path = f"$.objects[{index}].relations[{rel_index}]"
                if not _is_object(relation):
                    self.error("schema.type", path, "relation must be an object")
                    continue
                rel = relation.get("rel")
                if rel not in RELATIONS:
                    self.error(
                        "relation.type",
                        path,
                        f"rel must be one of {sorted(RELATIONS)}",
                    )
                target = relation.get("target")
                if not _is_text(target):
                    self.error("schema.type", f"{path}.target", "relation.target must be a string")
                    continue
                if target not in targets:
                    self.error(
                        "relation.target",
                        path,
                        f"relation target {target!r} does not exist",
                    )
                    continue
                if target in object_ids and _is_text(obj_id):
                    graph[obj_id].add(target)

        # Cycle check: object -> target, with virtual stage-floor ignored.
        color = dict.fromkeys(graph, 0)

        def visit(node: str, stack: list[str]) -> None:
            color[node] = 1
            stack.append(node)
            for neighbor in graph.get(node, ()):
                if color.get(neighbor) == 1:
                    cycle = " -> ".join(stack[stack.index(neighbor) :] + [neighbor])
                    self.error(
                        "relation.cycle",
                        "$.objects",
                        f"relation cycle: {cycle}",
                    )
                elif color.get(neighbor) == 0:
                    visit(neighbor, stack)
            stack.pop()
            color[node] = 2

        for node in graph:
            if color[node] == 0:
                visit(node, [])

    def _validate_bindings(self) -> None:
        for index, obj in enumerate(self._objects()):
            bindings = obj.get("bindings", [])
            if not isinstance(bindings, list):
                continue
            for binding_index, binding in enumerate(bindings):
                path = f"$.objects[{index}].bindings[{binding_index}]"
                if not _is_object(binding):
                    self.error("schema.type", path, "binding must be an object")
                    continue
                prop = binding.get("prop")
                if not _is_text(prop) or not BINDING_PROP_RE.fullmatch(prop):
                    self.error(
                        "binding.prop",
                        path,
                        f"prop {prop!r} is not a whitelisted transform/material property",
                    )
                feature = binding.get("feature")
                if not _is_text(feature) or not BINDING_FEATURE_RE.fullmatch(feature):
                    self.error(
                        "binding.feature",
                        path,
                        f"feature {feature!r} is not in the v0 measured-feature vocabulary",
                    )
                elif self.analysis_features is not None and feature not in self.analysis_features:
                    self.error(
                        "binding.feature_unverified",
                        path,
                        f"feature {feature!r} is not present in the supplied measured analysis",
                    )
                elif self.analysis_features is None:
                    self.warn(
                        "binding.feature_unverified",
                        path,
                        "analysis features were not supplied; feature existence is unchecked",
                    )
                curve = binding.get("curve")
                if curve not in BINDING_CURVES:
                    self.error(
                        "binding.curve",
                        path,
                        f"curve must be one of {sorted(BINDING_CURVES)}",
                    )
                amount = _number(binding.get("amount"))
                if amount is None or not -0.5 <= amount <= 0.5:
                    self.error(
                        "binding.amount",
                        path,
                        "amount must be a number within [-0.5, 0.5]",
                    )
                stems = binding.get("stems")
                if stems is not None:
                    if not isinstance(stems, list) or not all(_is_text(item) for item in stems):
                        self.error(
                            "schema.type",
                            f"{path}.stems",
                            "binding.stems must be an array of strings when present",
                        )

    def _validate_identity(self) -> None:
        for index, char in enumerate(self._characters()):
            path = f"$.characters[{index}]"
            overrides = char.get("overrides")
            if not _is_object(overrides):
                continue
            for key, value in overrides.items():
                override_path = f"{path}.overrides.{key}"
                if key not in IDENTIFIER_OVERRIDES:
                    self.error(
                        "identity.override",
                        override_path,
                        f"override field {key!r} is not on the T-VID-16 identity whitelist",
                    )
                    continue
                if key == "transform":
                    if not _is_object(value):
                        self.error(
                            "identity.override",
                            override_path,
                            "transform override must be an object",
                        )
                        continue
                    for sub_key, sub_value in value.items():
                        if sub_key not in ("position", "rotation", "scale"):
                            self.error(
                                "identity.override",
                                f"{override_path}.{sub_key}",
                                f"transform override field {sub_key!r} is not allowed",
                            )
                        if sub_key == "scale" and _array3(sub_value):
                            if len({round(float(item), 9) for item in sub_value}) != 1:
                                self.error(
                                    "identity.override",
                                    f"{override_path}.scale",
                                    "non-uniform transform.scale would change character identity",
                                )
                        elif sub_key in ("position", "rotation") and not _array3(sub_value):
                            self.error(
                                "schema.type",
                                f"{override_path}.{sub_key}",
                                f"transform.{sub_key} must be a 3-number array",
                            )
                elif key == "materials":
                    if not _is_object(value):
                        self.error(
                            "identity.override",
                            override_path,
                            "materials override must be an object",
                        )
                        continue
                    for sub_key in value:
                        if sub_key != "palette_tint":
                            self.error(
                                "identity.override",
                                f"{override_path}.{sub_key}",
                                "materials override may only contain palette_tint",
                            )
                    if "palette_tint" in value and not _is_text(value["palette_tint"]):
                        self.error(
                            "identity.override",
                            f"{override_path}.palette_tint",
                            "palette_tint must be a color string",
                        )
                elif key == "animation":
                    if not _is_object(value):
                        self.error(
                            "identity.override",
                            override_path,
                            "animation override must be an object",
                        )
                        continue
                    for sub_key in value:
                        if sub_key != "clip":
                            self.error(
                                "identity.override",
                                f"{override_path}.{sub_key}",
                                "animation override may only contain clip",
                            )
                    if "clip" in value and not _is_text(value["clip"]):
                        self.error(
                            "identity.override",
                            f"{override_path}.clip",
                            "clip must be a non-empty string",
                        )
                elif key == "visibility":
                    if not isinstance(value, bool):
                        self.error(
                            "identity.override",
                            override_path,
                            "visibility override must be a boolean",
                        )
                elif key == "lod_bias":
                    if _number(value) is None:
                        self.error(
                            "identity.override",
                            override_path,
                            "lod_bias must be a number",
                        )


def validate_scene_spec(
    spec: Any,
    *,
    budgets: dict[str, Any] | None = None,
    registries: dict[str, Any] | None = None,
    analysis_features: set[str] | None = None,
) -> ValidationReport:
    """Validate a scene-spec/v0 document.

    Budgets default to config/asset-budgets.json. Registries and
    `analysis_features` are optional: pass them to enforce T-VID-11/15/18/16
    vocabulary and measured feature names respectively.
    """
    if budgets is None:
        budgets = load_budget_config()
    return _Validator(spec, budgets, registries, analysis_features).run()


def validate_scene_file(
    path: Path | str,
    *,
    budgets: dict[str, Any] | None = None,
    registries: dict[str, Any] | None = None,
    analysis_features: set[str] | None = None,
) -> ValidationReport:
    """Load and validate a JSON scene spec file."""
    return validate_scene_spec(
        _load_json(Path(path)),
        budgets=budgets,
        registries=registries,
        analysis_features=analysis_features,
    )
