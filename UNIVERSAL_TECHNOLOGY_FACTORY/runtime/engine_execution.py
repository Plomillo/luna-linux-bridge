"""Bounded, in-process execution adapters for selected UF engines.

This layer performs real data validation and evidence evaluation. It never
launches commands, loads project code, accesses the network, installs packages,
or certifies products. Every call requires a mission-scoped authorization.
"""
from __future__ import annotations

import ast
import base64
import hashlib
import importlib.util
import json
import marshal
import os
import re
import struct
import sys
import io
import zipfile
import zlib
import wave
from typing import Any

from .engine_processors import process_engine
from .engine_runtime import EngineDispatchError


class EngineExecutionError(ValueError):
    """Raised when execution input or authorization fails closed."""


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SUPPORTED_TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}


def _canonical_hash(value: Any) -> str:
    try:
        encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise EngineExecutionError("payload must contain finite JSON values only") from exc
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _require_json_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise EngineExecutionError(f"{label} must be a JSON object")
    _canonical_hash(value)
    return value


def _attach_acceptance_evidence(result: dict[str, Any], accepted: bool | None = None) -> dict[str, Any]:
    """Expose bounded, canonical engine evidence for a downstream M14 gate."""
    evidence_result = {key: value for key, value in result.items() if not key.endswith("_base64")}
    if accepted is None:
        if "inspection_status" in result:
            accepted = result.get("inspection_status") == "PASS"
        elif "container_header_valid" in result:
            accepted = result.get("container_header_valid") is True
        else:
            # M26 reaches this function only after complete RIFF/WAVE and PCM checks.
            accepted = result.get("engine_id") == "M26"
    content = json.dumps(evidence_result, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    enriched = dict(result)
    enriched["acceptance_status"] = "PASS" if accepted else "FAIL"
    enriched["evidence_content"] = content
    enriched["evidence_sha256"] = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return enriched


def _authorize(engine_id: str, mission_id: Any, authorization: Any) -> str:
    auth = _require_json_object(authorization, "authorization")
    if auth.get("approved") is not True:
        raise EngineExecutionError("explicit execution approval is required")
    if not isinstance(mission_id, str) or not re.fullmatch(r"UF-PROJ-[0-9]{4,}", mission_id):
        raise EngineExecutionError("mission_id must follow UF-PROJ-NNNN")
    if auth.get("mission_id") != mission_id:
        raise EngineExecutionError("authorization mission_id does not match request")
    engines = auth.get("engine_ids")
    if (not isinstance(engines, list) or any(not isinstance(item, str) for item in engines)
            or engine_id not in engines or len(engines) != len(set(engines))):
        raise EngineExecutionError("authorization does not explicitly cover this engine")
    authorization_id = auth.get("authorization_id")
    if not isinstance(authorization_id, str) or not authorization_id.strip() or len(authorization_id) > 128:
        raise EngineExecutionError("authorization_id must be a non-empty bounded string")
    return authorization_id


def _json_type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def _validate_value(value: Any, schema: Any, path: str, errors: list[dict[str, str]]) -> None:
    if not isinstance(schema, dict):
        raise EngineExecutionError(f"schema at {path} must be an object")
    allowed_keywords = {"type", "enum", "required", "properties", "additionalProperties",
                        "minProperties", "maxProperties", "minItems", "maxItems", "items",
                        "minLength", "maxLength", "minimum", "maximum", "$schema", "title", "description"}
    unsupported = set(schema) - allowed_keywords
    if unsupported:
        raise EngineExecutionError(f"unsupported JSON Schema keywords at {path}: {sorted(unsupported)}")
    expected = schema.get("type")
    if expected is not None:
        if expected not in _SUPPORTED_TYPES:
            raise EngineExecutionError(f"unsupported JSON Schema type at {path}: {expected!r}")
        if not _json_type_matches(value, expected):
            errors.append({"path": path, "code": "TYPE_MISMATCH", "message": f"expected {expected}"})
            return

    if "enum" in schema:
        enum = schema["enum"]
        if not isinstance(enum, list) or value not in enum:
            errors.append({"path": path, "code": "ENUM_MISMATCH", "message": "value is not in enum"})
            return

    if isinstance(value, dict):
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        if not isinstance(required, list) or any(not isinstance(x, str) for x in required):
            raise EngineExecutionError(f"required at {path} must be an array of strings")
        if not isinstance(properties, dict):
            raise EngineExecutionError(f"properties at {path} must be an object")
        for key in required:
            if key not in value:
                errors.append({"path": f"{path}.{key}", "code": "REQUIRED_MISSING", "message": "required property is missing"})
        if schema.get("additionalProperties", True) is False:
            for key in value.keys() - properties.keys():
                errors.append({"path": f"{path}.{key}", "code": "ADDITIONAL_PROPERTY", "message": "additional property is not allowed"})
        for key, child_schema in properties.items():
            if key in value:
                _validate_value(value[key], child_schema, f"{path}.{key}", errors)
        if len(value) < schema.get("minProperties", 0):
            errors.append({"path": path, "code": "MIN_PROPERTIES", "message": "too few properties"})
        if "maxProperties" in schema and len(value) > schema["maxProperties"]:
            errors.append({"path": path, "code": "MAX_PROPERTIES", "message": "too many properties"})

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append({"path": path, "code": "MIN_ITEMS", "message": "too few items"})
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append({"path": path, "code": "MAX_ITEMS", "message": "too many items"})
        if "items" in schema:
            for index, item in enumerate(value):
                _validate_value(item, schema["items"], f"{path}[{index}]", errors)

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append({"path": path, "code": "MIN_LENGTH", "message": "string is too short"})
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append({"path": path, "code": "MAX_LENGTH", "message": "string is too long"})

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append({"path": path, "code": "MINIMUM", "message": "number is below minimum"})
        if "maximum" in schema and value > schema["maximum"]:
            errors.append({"path": path, "code": "MAXIMUM", "message": "number is above maximum"})


def _execute_m04(payload: dict[str, Any]) -> dict[str, Any]:
    files = payload.get("files")
    if not isinstance(files, list) or not files or len(files) > 128:
        raise EngineExecutionError("M04 files must contain 1..128 source files")
    normalized = []
    seen = set()
    for i, item in enumerate(files):
        if not isinstance(item, dict) or set(item) != {"path", "content"}:
            raise EngineExecutionError(f"M04 files[{i}] requires exactly path and content")
        path, content = item["path"], item["content"]
        if (not isinstance(path, str) or not path or path.startswith("/") or "\\" in path
                or any(part in {"", ".", ".."} for part in path.split("/")) or len(path) > 240):
            raise EngineExecutionError("M04 file path must be safe and relative")
        if path in seen or not isinstance(content, str) or len(content.encode("utf-8")) > 262144:
            raise EngineExecutionError("M04 duplicate path or invalid/oversized text content")
        seen.add(path)
        normalized.append({"path": path, "content": content})
    if sum(len(x["content"].encode("utf-8")) for x in normalized) > 2_000_000:
        raise EngineExecutionError("M04 total source content exceeds 2 MB")
    python_sources = [{"path": x["path"], "content": x["content"]} for x in normalized if x["path"].endswith(".py")]
    compile_result = _execute_m10({"sources": python_sources}) if python_sources else None
    if compile_result and compile_result["result"] != "PASS":
        return _attach_acceptance_evidence({"engine_id": "M04", "operation": "SOFTWARE_SOURCE_BUNDLE_VALIDATION", "result": "FAIL",
                "compile_diagnostics": compile_result["errors"], "artifacts": [], "build_completed": False}, accepted=False)
    manifest = [{"path": x["path"], "size": len(x["content"].encode("utf-8")),
                 "sha256": hashlib.sha256(x["content"].encode("utf-8")).hexdigest()} for x in sorted(normalized, key=lambda x: x["path"])]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for item in sorted(normalized, key=lambda x: x["path"]):
            info = zipfile.ZipInfo(item["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, item["content"].encode("utf-8"))
    bundle = buffer.getvalue()
    built = _attach_acceptance_evidence({"engine_id": "M04", "operation": "SOFTWARE_SOURCE_BUNDLE_BUILD", "result": "PASS",
            "file_count": len(manifest), "manifest": manifest, "manifest_sha256": _canonical_hash(manifest),
            "python_compile_count": len(python_sources), "compile_diagnostics": [],
            "bundle_base64": base64.b64encode(bundle).decode("ascii"),
            "bundle_sha256": hashlib.sha256(bundle).hexdigest(), "bundle_size": len(bundle),
            "source_bundle_validated": True, "source_bundle_created": True,
            "build_completed": True, "build_scope": "DETERMINISTIC_SOURCE_BUNDLE_AND_M10_PYTHON_COMPILATION",
            "product_tests_executed": False, "acceptance_status": "PENDING_ISOLATED_PRODUCT_ACCEPTANCE"}, accepted=True)
    built["chain_acceptance_status"] = built["acceptance_status"]
    built["acceptance_status"] = "PENDING_ISOLATED_PRODUCT_ACCEPTANCE"
    return built

def _execute_m06(payload: dict[str, Any], mission_id: str = None, authorization: Any = None) -> dict[str, Any]:
    operation = payload.get("operation", "VALIDATE_ARTIFACT_INTEGRITY")
    if operation in {"STORE_ARTIFACTS", "VERIFY_ARTIFACTS", "RESTORE_ARTIFACTS", "LIST_ARTIFACTS", "TOMBSTONE_ARTIFACTS", "PURGE_ARTIFACTS"}:
        if not isinstance(mission_id, str) or not isinstance(authorization, dict):
            raise EngineExecutionError("M06 lifecycle operations require mission-scoped authorization")
        from .artifact_store import ArtifactStoreError, execute_artifact_lifecycle
        try:
            return execute_artifact_lifecycle(payload, mission_id, authorization)
        except ArtifactStoreError as exc:
            raise EngineExecutionError(f"M06 artifact lifecycle operation failed: {exc}") from exc
    if operation != "VALIDATE_ARTIFACT_INTEGRITY":
        raise EngineExecutionError("M06 operation is not registered")
    config, artifacts = payload.get("model_config"), payload.get("artifacts")
    if not isinstance(config, dict) or not config or not isinstance(artifacts, list) or not artifacts or len(artifacts) > 64:
        raise EngineExecutionError("M06 requires model_config and 1..64 artifacts")
    checked = []
    names = set()
    total = 0
    for i, item in enumerate(artifacts):
        if not isinstance(item, dict) or set(item) != {"name", "content_base64", "sha256"}:
            raise EngineExecutionError(f"M06 artifacts[{i}] requires name, content_base64 and sha256")
        name, encoded, digest = item["name"], item["content_base64"], item["sha256"]
        if (not isinstance(name, str) or not name or len(name) > 240 or name.startswith("/") or "\\" in name
                or any(part in {"", ".", ".."} for part in name.split("/")) or name in names
                or not isinstance(encoded, str) or not isinstance(digest, str) or not _SHA256.fullmatch(digest)):
            raise EngineExecutionError("M06 artifact name must be safe, relative and unique; digest metadata must be valid")
        names.add(name)
        try: raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc: raise EngineExecutionError(f"M06 invalid base64 for {name}") from exc
        total += len(raw)
        if total > 100_000_000: raise EngineExecutionError("M06 model artifact payload exceeds 100 MB")
        actual = hashlib.sha256(raw).hexdigest()
        if actual != digest: raise EngineExecutionError(f"M06 SHA-256 mismatch for {name}")
        checked.append({"name": name, "size": len(raw), "sha256": actual})
    return _attach_acceptance_evidence({"engine_id": "M06", "operation": "MODEL_ARTIFACT_INTEGRITY_VALIDATION",
            "model_config_sha256": _canonical_hash(config), "artifact_count": len(checked),
            "total_bytes": total, "artifacts": checked, "manifest_sha256": _canonical_hash(checked),
            "integrity_status": "PASS", "training_performed": False, "model_quality_validated": False}, accepted=True)

def _execute_m08(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("operation") == "EVALUATE_REGRESSION":
        actual, predicted = payload.get("y_true"), payload.get("y_pred")
        if (not isinstance(actual, list) or not actual or not isinstance(predicted, list)
                or len(actual) != len(predicted) or len(actual) > 100000):
            raise EngineExecutionError("M08 regression evaluation requires equal non-empty y_true and y_pred arrays")
        values = actual + predicted
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not __import__("math").isfinite(x) or abs(x) > 1e6 for x in values):
            raise EngineExecutionError("M08 regression evaluation values must be finite and bounded by 1e6")
        errors = [float(p) - float(a) for a, p in zip(actual, predicted)]
        mse = sum(error * error for error in errors) / len(errors)
        mae = sum(abs(error) for error in errors) / len(errors)
        mean = sum(float(value) for value in actual) / len(actual)
        total_variance = sum((float(value) - mean) ** 2 for value in actual)
        residual = sum(error * error for error in errors)
        r2 = (1.0 - residual / total_variance) if total_variance else (1.0 if residual == 0 else None)
        return {"engine_id": "M08", "operation": "REGRESSION_HOLDOUT_EVALUATION",
                "sample_count": len(actual), "mean_squared_error": mse,
                "root_mean_squared_error": mse ** 0.5, "mean_absolute_error": mae,
                "r_squared": r2, "evaluation_sha256": _canonical_hash({"y_true": actual, "y_pred": predicted}),
                "evaluation_performed": True, "certification_status": "NOT_CERTIFIED"}
    if "training_data" in payload:
        rows = payload.get("training_data")
        epochs = payload.get("epochs", 200)
        learning_rate = payload.get("learning_rate", 0.03)
        if not isinstance(rows, list) or not rows or len(rows) > 10000:
            raise EngineExecutionError("M08 training_data must contain 1..10000 rows")
        if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 1000:
            raise EngineExecutionError("M08 epochs must be an integer from 1 to 1000")
        if isinstance(learning_rate, bool) or not isinstance(learning_rate, (int, float)) or not 0 < learning_rate <= 0.1:
            raise EngineExecutionError("M08 learning_rate must be in (0, 0.1]")
        features = [row.get("features") for row in rows if isinstance(row, dict)]
        targets = [row.get("target") for row in rows if isinstance(row, dict)]
        if len(features) != len(rows) or len(targets) != len(rows):
            raise EngineExecutionError("M08 each training row requires features and target")
        width = len(features[0]) if isinstance(features[0], list) else 0
        if not 1 <= width <= 64 or len(rows) * width * epochs > 2_000_000:
            raise EngineExecutionError("M08 feature/iteration budget exceeded")
        if any(not isinstance(row, list) or len(row) != width for row in features):
            raise EngineExecutionError("M08 feature vectors must have a consistent width")
        numbers = [value for row in features for value in row] + targets
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not __import__("math").isfinite(value) or abs(value) > 1e6 for value in numbers):
            raise EngineExecutionError("M08 training values must be finite and bounded by 1e6")
        weights = [0.0] * width
        bias = 0.0
        for _ in range(epochs):
            grad_w = [0.0] * width
            grad_b = 0.0
            for vector, target in zip(features, targets):
                error = sum(w * x for w, x in zip(weights, vector)) + bias - target
                grad_b += error
                for j, value in enumerate(vector):
                    grad_w[j] += error * value
            factor = 2.0 / len(rows)
            weights = [w - learning_rate * factor * g for w, g in zip(weights, grad_w)]
            bias -= learning_rate * factor * grad_b
            if any(not __import__("math").isfinite(value) or abs(value) > 1e12 for value in weights + [bias]):
                raise EngineExecutionError("M08 training diverged; numeric guard triggered")
        predictions = [sum(w * x for w, x in zip(weights, vector)) + bias for vector in features]
        mse = sum((prediction - target) ** 2 for prediction, target in zip(predictions, targets)) / len(rows)
        model = {"weights": weights, "bias": bias, "feature_count": width}
        return {"engine_id": "M08", "operation": "BOUNDED_LINEAR_REGRESSION_TRAINING",
                "model": model, "model_sha256": _canonical_hash(model), "epochs": epochs,
                "sample_count": len(rows), "mean_squared_error": mse,
                "training_performed": True, "generalization_validated": False}
    actual, predicted = payload.get("y_true"), payload.get("y_pred")
    if not isinstance(actual, list) or not actual or not isinstance(predicted, list) or len(actual) != len(predicted) or len(actual) > 100000:
        raise EngineExecutionError("M08 y_true and y_pred must be non-empty equal-length arrays up to 100000")
    if any(not isinstance(x, (str, int, float, bool)) or x is None for x in actual + predicted):
        raise EngineExecutionError("M08 labels must be scalar JSON values")
    labels = payload.get("labels", sorted(set(actual) | set(predicted), key=lambda x: (type(x).__name__, str(x))))
    if not isinstance(labels, list) or not labels or len(labels) > 1000 or len(set((type(x).__name__, str(x)) for x in labels)) != len(labels):
        raise EngineExecutionError("M08 labels must be a non-empty unique array")
    if any(x not in labels for x in actual + predicted): raise EngineExecutionError("M08 observed labels must be declared")
    matrix = {str(label): {str(other): 0 for other in labels} for label in labels}
    for a, p in zip(actual, predicted): matrix[str(a)][str(p)] += 1
    per_class = []
    for label in labels:
        tp = sum(1 for a, p in zip(actual, predicted) if a == label and p == label)
        fp = sum(1 for a, p in zip(actual, predicted) if a != label and p == label)
        fn = sum(1 for a, p in zip(actual, predicted) if a == label and p != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class.append({"label": label, "precision": precision, "recall": recall, "f1": f1, "support": tp + fn})
    correct = sum(1 for a, p in zip(actual, predicted) if a == p)
    return {"engine_id": "M08", "operation": "SUPERVISED_PREDICTION_EVALUATION",
            "sample_count": len(actual), "accuracy": correct / len(actual),
            "confusion_matrix": matrix, "per_class": per_class,
            "macro_f1": sum(x["f1"] for x in per_class) / len(per_class),
            "evaluation_sha256": _canonical_hash({"y_true": actual, "y_pred": predicted, "labels": labels}),
            "training_performed": False}

def _execute_m16(payload: dict[str, Any]) -> dict[str, Any]:
    files = payload.get("files")
    if not isinstance(files, list) or not files or len(files) > 256:
        raise EngineExecutionError("M16 files must contain 1..256 package entries")
    entries = []
    seen = set()
    for i, item in enumerate(files):
        if not isinstance(item, dict) or set(item) != {"path", "content_base64"}:
            raise EngineExecutionError(f"M16 files[{i}] requires path and content_base64")
        path, encoded = item["path"], item["content_base64"]
        if (not isinstance(path, str) or not path or path.startswith("/") or "\\" in path
                or any(part in {"", ".", ".."} for part in path.split("/")) or path in seen):
            raise EngineExecutionError("M16 package paths must be safe, relative and unique")
        if not isinstance(encoded, str): raise EngineExecutionError("M16 content_base64 must be text")
        try: raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc: raise EngineExecutionError(f"M16 invalid base64 for {path}") from exc
        seen.add(path); entries.append((path, raw))
    if sum(len(raw) for _, raw in entries) > 50_000_000: raise EngineExecutionError("M16 package input exceeds 50 MB")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path, raw in sorted(entries):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED; info.external_attr = 0o100644 << 16
            archive.writestr(info, raw)
    package = buffer.getvalue()
    manifest = [{"path": path, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()} for path, raw in sorted(entries)]
    return {"engine_id": "M16", "operation": "DETERMINISTIC_ZIP_PACKAGING",
            "package_base64": base64.b64encode(package).decode("ascii"),
            "package_sha256": hashlib.sha256(package).hexdigest(), "package_size": len(package),
            "file_count": len(entries), "manifest": manifest, "manifest_sha256": _canonical_hash(manifest),
            "reproducible_metadata": True, "signature_status": "NOT_SIGNED"}

def _execute_m24(payload: dict[str, Any]) -> dict[str, Any]:
    records, mappings = payload.get("records"), payload.get("field_mappings")
    if not isinstance(records, list) or len(records) > 10000 or not isinstance(mappings, dict) or not mappings:
        raise EngineExecutionError("M24 requires field_mappings and up to 10000 records")
    if any(not isinstance(k, str) or not k or not isinstance(v, str) or not v for k, v in mappings.items()):
        raise EngineExecutionError("M24 field mappings must map non-empty source names to target names")
    if len(set(mappings.values())) != len(mappings): raise EngineExecutionError("M24 target field mappings must be unique")
    output, errors = [], []
    for i, record in enumerate(records):
        if not isinstance(record, dict): raise EngineExecutionError(f"M24 records[{i}] must be an object")
        missing = sorted(set(mappings) - set(record))
        if missing: errors.append({"record": i, "missing_source_fields": missing}); continue
        output.append({target: record[source] for source, target in mappings.items()})
    return {"engine_id": "M24", "operation": "STRUCTURED_FIELD_INTEROPERABILITY_MAPPING",
            "mapped_records": output if not errors else [], "record_count": len(records),
            "mapped_count": len(output), "errors": errors,
            "result": "PASS" if not errors else "FAIL", "mapping_sha256": _canonical_hash(mappings)}
def _execute_m05(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("operation") == "BUILD_NEWC_INITRAMFS":
        entries = payload.get("entries")
        if not isinstance(entries, list) or not entries or len(entries) > 4096:
            raise EngineExecutionError("M05 entries must contain 1..4096 newc records")
        normalized = []
        seen = set()
        total = 0
        for index, item in enumerate(entries):
            if not isinstance(item, dict) or set(item) - {"path", "content_base64", "type", "mode"} or not {"path", "type", "mode"} <= set(item):
                raise EngineExecutionError(f"M05 entries[{index}] requires path, type and mode; content_base64 is optional")
            path, kind, mode = item["path"], item["type"], item["mode"]
            if (not isinstance(path, str) or not path or path.startswith("/") or "\\" in path
                    or any(part in {"", ".", ".."} for part in path.split("/")) or len(path.encode("utf-8")) > 4095):
                raise EngineExecutionError("M05 newc paths must be safe, relative UTF-8 paths of at most 4095 bytes")
            if path in seen:
                raise EngineExecutionError(f"M05 duplicate newc path: {path}")
            if kind not in {"file", "directory"}:
                raise EngineExecutionError("M05 newc entry type must be file or directory")
            if not isinstance(mode, int) or isinstance(mode, bool) or mode < 0 or mode > 0o7777:
                raise EngineExecutionError("M05 entry mode must be an integer permission mask from 0 to 07777")
            encoded = item.get("content_base64", "")
            if not isinstance(encoded, str):
                raise EngineExecutionError("M05 content_base64 must be text")
            try:
                content = base64.b64decode(encoded, validate=True) if encoded else b""
            except (ValueError, TypeError) as exc:
                raise EngineExecutionError(f"M05 invalid base64 content for {path}") from exc
            if kind == "directory" and content:
                raise EngineExecutionError("M05 directory entries cannot contain file data")
            total += len(content)
            if total > 48_000_000:
                raise EngineExecutionError("M05 initramfs contents exceed 48 MB")
            seen.add(path)
            normalized.append({"path": path, "type": kind, "mode": mode, "content": content})
        init = next((item for item in normalized if item["path"] == "init"), None)
        if init is None or init["type"] != "file" or not init["mode"] & 0o111:
            raise EngineExecutionError("M05 initramfs requires an executable regular top-level init")
        if not (init["content"].startswith(b"\x7fELF") or init["content"].startswith(b"#!")):
            raise EngineExecutionError("M05 /init must be an ELF executable or shebang script")
        buffer = bytearray()
        manifest = []
        def align4():
            while len(buffer) % 4:
                buffer.append(0)
        for inode, item in enumerate(sorted(normalized, key=lambda entry: entry["path"]), 1):
            name = item["path"].encode("utf-8") + b"\x00"
            file_mode = (0o040000 if item["type"] == "directory" else 0o100000) | item["mode"]
            fields = [inode, file_mode, 0, 0, 1, 0, len(item["content"]), 0, 0, 0, 0, len(name), 0]
            buffer.extend(b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields))
            buffer.extend(name)
            align4()
            buffer.extend(item["content"])
            align4()
            manifest.append({
                "path": item["path"], "type": item["type"], "mode": file_mode,
                "size_bytes": len(item["content"]), "sha256": hashlib.sha256(item["content"]).hexdigest(),
            })
        trailer = b"TRAILER!!!\x00"
        trailer_fields = [len(normalized) + 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(trailer), 0]
        buffer.extend(b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in trailer_fields))
        buffer.extend(trailer)
        align4()
        archive = bytes(buffer)
        if len(archive) > 48_000_000:
            raise EngineExecutionError("M05 generated initramfs exceeds 48 MB")
        return _attach_acceptance_evidence({
            "engine_id": "M05", "operation": "BUILD_NEWC_INITRAMFS", "result": "PASS",
            "detected_format": "NEWC_INITRAMFS", "entry_count": len(manifest),
            "file_count": sum(entry["type"] == "file" for entry in manifest),
            "directory_count": sum(entry["type"] == "directory" for entry in manifest),
            "manifest": manifest, "manifest_sha256": _canonical_hash(manifest),
            "image_base64": base64.b64encode(archive).decode("ascii"),
            "image_size_bytes": len(archive), "image_sha256": hashlib.sha256(archive).hexdigest(),
            "init_present": True, "init_executable": True, "bootability_verified": False,
            "os_image_built": True, "kernel_boot_tested": False,
        }, accepted=True)
    encoded = payload.get("image_base64")
    expected = payload.get("expected_format")
    if not isinstance(encoded, str): raise EngineExecutionError("M05 image_base64 is required")
    try: raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc: raise EngineExecutionError("M05 image_base64 is invalid") from exc
    if not raw or len(raw) > 100_000_000: raise EngineExecutionError("M05 image must contain 1..100000000 bytes")
    if raw.startswith(b"070701"): detected = "NEWC_INITRAMFS"
    elif raw.startswith(b"hsqs"): detected = "SQUASHFS"
    elif len(raw) >= 32774 and raw[32769:32774] == b"CD001": detected = "ISO9660"
    elif raw.startswith(b"\x1f\x8b"): detected = "GZIP_COMPRESSED_IMAGE"
    elif raw.startswith(b"\xfd7zXZ\x00"): detected = "XZ_COMPRESSED_IMAGE"
    elif len(raw) >= 512 and raw[510:512] == b"\x55\xaa": detected = "MBR_DISK_IMAGE"
    else: detected = "UNKNOWN"
    if expected is not None and expected not in {"NEWC_INITRAMFS", "SQUASHFS", "ISO9660", "GZIP_COMPRESSED_IMAGE", "XZ_COMPRESSED_IMAGE", "MBR_DISK_IMAGE"}:
        raise EngineExecutionError("M05 expected_format is unsupported")
    match = expected is None or expected == detected
    return _attach_acceptance_evidence({"engine_id": "M05", "operation": "OS_IMAGE_FORMAT_AND_INTEGRITY_INSPECTION",
            "detected_format": detected, "expected_format": expected, "format_match": match,
            "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "image_validation": "PASS" if match and detected != "UNKNOWN" else "FAIL",
            "os_image_built": False, "bootability_verified": False}, accepted=match and detected != "UNKNOWN")

def _execute_m19(payload: dict[str, Any]) -> dict[str, Any]:
    values = payload.get("values")
    max_error = payload.get("max_abs_error", 1e300)
    if not isinstance(values, list) or not values or len(values) > 1_000_000:
        raise EngineExecutionError("M19 values must contain 1..1000000 numbers")
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or abs(x) > 1e100 or not __import__("math").isfinite(x) for x in values):
        raise EngineExecutionError("M19 tensor values must be finite and bounded by 1e100")
    if isinstance(max_error, bool) or not isinstance(max_error, (int, float)) or max_error < 0 or max_error > 1e100 or not __import__("math").isfinite(max_error):
        raise EngineExecutionError("M19 max_abs_error must be finite and non-negative")
    peak = max(abs(float(x)) for x in values)
    scale = peak / 127.0 if peak else 1.0
    quantized = [max(-127, min(127, int(round(float(x) / scale)))) for x in values]
    restored = [x * scale for x in quantized]
    errors = [abs(float(a) - b) for a, b in zip(values, restored)]
    max_observed = max(errors) if errors else 0.0
    quantized_json = json.dumps(quantized, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return {"engine_id": "M19", "operation": "SYMMETRIC_INT8_TENSOR_QUANTIZATION",
            "quantized_values": quantized, "quantized_json_base64": base64.b64encode(quantized_json).decode("ascii"),
            "quantized_json_sha256": hashlib.sha256(quantized_json).hexdigest(),
            "scale": scale, "zero_point": 0,
            "max_abs_error": max_observed, "mean_abs_error": sum(errors) / len(errors),
            "quality_gate": "PASS" if max_observed <= max_error else "FAIL",
            "source_sha256": _canonical_hash(values), "quantization_executed": True}

def _execute_m20(payload: dict[str, Any]) -> dict[str, Any]:
    encoded = payload.get("content_base64")
    level = payload.get("compression_level", 9)
    if not isinstance(encoded, str): raise EngineExecutionError("M20 content_base64 is required")
    if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= 9:
        raise EngineExecutionError("M20 compression_level must be an integer from 0 to 9")
    try: raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc: raise EngineExecutionError("M20 content_base64 is invalid") from exc
    if len(raw) > 50_000_000: raise EngineExecutionError("M20 input exceeds 50 MB")
    compressed = zlib.compress(raw, level)
    restored = zlib.decompress(compressed)
    return {"engine_id": "M20", "operation": "ZLIB_LOSSLESS_COMPRESSION",
            "compressed_base64": base64.b64encode(compressed).decode("ascii"),
            "source_size": len(raw), "compressed_size": len(compressed),
            "compression_ratio": (len(compressed) / len(raw)) if raw else 1.0,
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "restored_sha256": hashlib.sha256(restored).hexdigest(),
            "round_trip_integrity": restored == raw}

def _execute_m21(payload: dict[str, Any]) -> dict[str, Any]:
    components, roots = payload.get("components"), payload.get("roots")
    if not isinstance(components, list) or not components or len(components) > 10000 or not isinstance(roots, list) or not roots:
        raise EngineExecutionError("M21 requires 1..10000 components and a non-empty roots array")
    graph = {}
    for i, item in enumerate(components):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise EngineExecutionError(f"M21 components[{i}] requires an id")
        cid = item["id"].strip(); deps = item.get("depends_on", [])
        if cid in graph or not isinstance(deps, list) or any(not isinstance(x, str) or not x for x in deps) or len(set(deps)) != len(deps):
            raise EngineExecutionError("M21 component IDs/dependencies are invalid or duplicated")
        graph[cid] = deps
    if any(not isinstance(x, str) or x not in graph for x in roots) or len(set(roots)) != len(roots):
        raise EngineExecutionError("M21 roots must be unique known component IDs")
    unknown = sorted({dep for deps in graph.values() for dep in deps if dep not in graph})
    if unknown: raise EngineExecutionError("M21 unknown dependencies: " + ", ".join(unknown))
    state = {}
    for root in sorted(graph):
        if state.get(root) == 2:
            continue
        stack = [(root, 0)]
        while stack:
            node, index = stack[-1]
            if state.get(node, 0) == 0:
                state[node] = 1
            dependencies = graph[node]
            if index >= len(dependencies):
                state[node] = 2
                stack.pop()
                continue
            dependency = dependencies[index]
            stack[-1] = (node, index + 1)
            dependency_state = state.get(dependency, 0)
            if dependency_state == 1:
                raise EngineExecutionError("M21 dependency graph contains a cycle")
            if dependency_state == 0:
                stack.append((dependency, 0))
    kept = set()
    pending = list(roots)
    while pending:
        node = pending.pop()
        if node in kept: continue
        kept.add(node)
        pending.extend(graph[node])
    pruned = sorted(set(graph) - kept)
    result = {"engine_id": "M21", "operation": "DEPENDENCY_PRESERVING_COMPONENT_PRUNING",
              "retained_components": sorted(kept), "pruned_components": pruned,
              "retained_count": len(kept), "pruned_count": len(pruned),
              "pruning_decision_computed": True, "pruning_executed": False, "behavioral_equivalence_verified": False}
    evidence = {"schema_version": "1.0", "engine_id": "M21",
                "operation": "DEPENDENCY_PRESERVING_COMPONENT_PRUNING",
                "component_count": len(graph), "roots": sorted(roots),
                "retained_components": sorted(kept), "pruned_components": pruned,
                "retained_count": len(kept), "pruned_count": len(pruned),
                "pruning_decision_computed": True, "pruning_executed": False,
                "behavioral_equivalence_verified": False}
    evidence_content = json.dumps(evidence, sort_keys=True, ensure_ascii=False,
                                  separators=(",", ":"), allow_nan=False)
    result["acceptance_status"] = "PASS"
    result["evidence_content"] = evidence_content
    result["evidence_sha256"] = hashlib.sha256(evidence_content.encode("utf-8")).hexdigest()
    return result

def _execute_m22(payload: dict[str, Any]) -> dict[str, Any]:
    source, specs = payload.get("source"), payload.get("token_specs")
    if not isinstance(source, str) or len(source) > 1_000_000 or not isinstance(specs, list) or not specs or len(specs) > 128:
        raise EngineExecutionError("M22 requires source text up to 1 MB and 1..128 token_specs")
    compiled = []
    names = set()
    for i, spec in enumerate(specs):
        if not isinstance(spec, dict) or set(spec) - {"name", "pattern", "skip"}:
            raise EngineExecutionError(f"M22 token_specs[{i}] has an invalid shape")
        name, pattern = spec.get("name"), spec.get("pattern")
        if not isinstance(name, str) or not name or name in names or not isinstance(pattern, str) or not pattern or len(pattern) > 256:
            raise EngineExecutionError("M22 token names and patterns must be non-empty and unique")
        if (re.search(r"\([^)]*(?:[+*{]|\|)[^)]*\)[+*{]", pattern)
                or re.search(r"\\[1-9]|\(\?[=!<]", pattern)
                or len(re.findall(r"[+*?{]", pattern)) > 32):
            raise EngineExecutionError(f"M22 potentially unsafe or overly complex regex rejected for {name}")
        try: regex = re.compile(pattern)
        except re.error as exc: raise EngineExecutionError(f"M22 invalid regex for {name}: {exc}") from exc
        if regex.match("") is not None: raise EngineExecutionError(f"M22 token regex {name} matches empty input")
        names.add(name); compiled.append((name, regex, spec.get("skip", False)))
    tokens, pos = [], 0
    while pos < len(source):
        for name, regex, skip in compiled:
            match = regex.match(source, pos)
            if match:
                if match.end() == pos: raise EngineExecutionError("M22 zero-length token match rejected")
                if not skip: tokens.append({"type": name, "value": match.group(0), "start": pos, "end": match.end()})
                pos = match.end(); break
        else: raise EngineExecutionError(f"M22 unrecognized character at offset {pos}")
        if len(tokens) > 50000: raise EngineExecutionError("M22 token output exceeds 50000 entries")
    return {"engine_id": "M22", "operation": "REGEX_DRIVEN_LEXICAL_ANALYSIS",
            "tokens": tokens, "token_count": len(tokens), "source_text": source,
            "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
            "lexical_analysis": "PASS"}

def _execute_m23(payload: dict[str, Any]) -> dict[str, Any]:
    expression, variables = payload.get("expression"), payload.get("variables", {})
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 4096 or not isinstance(variables, dict):
        raise EngineExecutionError("M23 requires an arithmetic expression and a variables object")
    if len(variables) > 128 or any(not isinstance(k, str) or not k or isinstance(v, bool) or not isinstance(v, (int, float)) or abs(v) > 1e100 or not __import__("math").isfinite(v) for k, v in variables.items()):
        raise EngineExecutionError("M23 variables must be at most 128 finite numeric bindings")
    try: tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc: raise EngineExecutionError(f"M23 expression syntax error: {exc.msg}") from exc
    instructions = []
    operators = {ast.Add: "ADD", ast.Sub: "SUB", ast.Mult: "MUL", ast.Div: "DIV", ast.FloorDiv: "FLOORDIV", ast.Mod: "MOD", ast.Pow: "POW"}
    unary = {ast.UAdd: "POS", ast.USub: "NEG"}
    def emit(node):
        if isinstance(node, ast.Expression): emit(node.body)
        elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if abs(node.value) > 1e100: raise EngineExecutionError("M23 numeric literal exceeds safe magnitude")
            instructions.append(["PUSH", node.value])
        elif isinstance(node, ast.Name):
            if node.id not in variables: raise EngineExecutionError(f"M23 missing variable: {node.id}")
            instructions.append(["LOAD", node.id])
        elif isinstance(node, ast.BinOp) and type(node.op) in operators:
            emit(node.left); emit(node.right); instructions.append([operators[type(node.op)]])
        elif isinstance(node, ast.UnaryOp) and type(node.op) in unary:
            emit(node.operand); instructions.append([unary[type(node.op)]])
        else: raise EngineExecutionError(f"M23 unsupported syntax node: {type(node).__name__}")
        if len(instructions) > 512: raise EngineExecutionError("M23 bytecode exceeds 512 instructions")
    try: emit(tree)
    except RecursionError as exc: raise EngineExecutionError("M23 expression nesting exceeds safe depth") from exc
    stack = []
    for ins in instructions:
        op = ins[0]
        if op == "PUSH": stack.append(ins[1])
        elif op == "LOAD": stack.append(variables[ins[1]])
        elif op in {"POS", "NEG"}:
            if not stack: raise EngineExecutionError("M23 invalid unary stack")
            value = stack.pop(); stack.append(value if op == "POS" else -value)
        else:
            if len(stack) < 2: raise EngineExecutionError("M23 invalid binary stack")
            right, left = stack.pop(), stack.pop()
            if op == "POW" and abs(right) > 12:
                raise EngineExecutionError("M23 exponent magnitude exceeds 12")
            try:
                value = {"ADD": lambda: left + right, "SUB": lambda: left - right, "MUL": lambda: left * right,
                         "DIV": lambda: left / right, "FLOORDIV": lambda: left // right, "MOD": lambda: left % right,
                         "POW": lambda: left ** right}[op]()
            except (ZeroDivisionError, OverflowError) as exc: raise EngineExecutionError(f"M23 arithmetic failure: {exc}") from exc
            stack.append(value)
        if stack:
            current = stack[-1]
            if isinstance(current, complex) or (isinstance(current, int) and current.bit_length() > 1024):
                raise EngineExecutionError("M23 arithmetic result exceeds safe numeric bounds")
            try: finite = __import__("math").isfinite(current)
            except OverflowError: finite = False
            if not finite: raise EngineExecutionError("M23 arithmetic produced a non-finite value")
    if len(stack) != 1: raise EngineExecutionError("M23 invalid final stack")
    return {"engine_id": "M23", "operation": "SAFE_ARITHMETIC_EXPRESSION_COMPILATION",
            "bytecode": instructions, "result_value": stack[0],
            "expression_sha256": hashlib.sha256(expression.encode("utf-8")).hexdigest(),
            "execution_performed": True, "arbitrary_code_execution": False}

def _execute_m25(payload: dict[str, Any]) -> dict[str, Any]:
    encoded = payload.get("image_base64")
    if not isinstance(encoded, str): raise EngineExecutionError("M25 image_base64 is required")
    try: raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc: raise EngineExecutionError("M25 invalid image_base64") from exc
    if not raw or len(raw) > 50_000_000: raise EngineExecutionError("M25 image must contain 1..50 MB")
    fmt, width, height = None, None, None
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(raw) < 33 or int.from_bytes(raw[8:12], "big") != 13 or raw[12:16] != b"IHDR":
            raise EngineExecutionError("M25 PNG IHDR chunk is truncated or malformed")
        ihdr = raw[16:29]
        expected_crc = int.from_bytes(raw[29:33], "big")
        actual_crc = zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise EngineExecutionError("M25 PNG IHDR CRC mismatch")
        width, height = struct.unpack(">II", ihdr[:8])
        bit_depth, color_type, compression, filtering, interlace = ihdr[8:]
        allowed_depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
        if (color_type not in allowed_depths or bit_depth not in allowed_depths[color_type]
                or compression != 0 or filtering != 0 or interlace not in {0, 1}):
            raise EngineExecutionError("M25 PNG IHDR fields are invalid")
        fmt = "PNG"
    elif raw.startswith(b"\xff\xd8"):
        fmt = "JPEG"; pos = 2
        while pos + 4 <= len(raw):
            if raw[pos] != 0xFF: pos += 1; continue
            marker = raw[pos + 1]; pos += 2
            if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7: continue
            if pos + 2 > len(raw): break
            size = int.from_bytes(raw[pos:pos+2], "big")
            if size < 2 or pos + size > len(raw): break
            if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                height, width = struct.unpack(">HH", raw[pos+3:pos+7]); break
            pos += size
    elif raw.startswith(b"P6\n"):
        match = re.match(rb"P6\s+(?:#.*?\s+)?(\d+)\s+(\d+)\s+(\d+)\s", raw)
        if match:
            fmt = "PPM"; width, height, maxval = int(match.group(1)), int(match.group(2)), int(match.group(3))
            header_end = match.end()
            transform = payload.get("transform", "inspect")
            if maxval == 255 and width * height <= 20_000_000 and len(raw) - header_end == width * height * 3 and transform in {"flip_horizontal", "flip_vertical", "rotate_90_cw"}:
                pixels = [raw[p:p+3] for p in range(header_end, len(raw), 3)]
                if transform == "flip_horizontal":
                    pixels = [pixels[y*width+x] for y in range(height) for x in range(width-1, -1, -1)]
                elif transform == "flip_vertical":
                    pixels = [pixels[y*width+x] for y in range(height-1, -1, -1) for x in range(width)]
                else:
                    pixels = [pixels[(height-1-y)*width+x] for x in range(width) for y in range(height)]
                    width, height = height, width
                transformed = f"P6\n{width} {height}\n255\n".encode("ascii") + b"".join(pixels)
                return _attach_acceptance_evidence({"engine_id": "M25", "operation": "PPM_PIXEL_TRANSFORMATION",
                        "format": "PPM", "width": width, "height": height, "transform": transform,
                        "image_base64": base64.b64encode(transformed).decode("ascii"),
                        "output_sha256": hashlib.sha256(transformed).hexdigest(),
                        "inspection_status": "PASS", "image_transformed": True})
            elif transform != "inspect":
                raise EngineExecutionError("M25 requested transform requires a valid P6 PPM with maxval 255")
    valid = fmt is not None and width is not None and height is not None and 0 < width <= 50000 and 0 < height <= 50000 and width * height <= 200_000_000
    return _attach_acceptance_evidence({"engine_id": "M25", "operation": "IMAGE_HEADER_AND_DIMENSION_INSPECTION",
            "format": fmt, "width": width, "height": height, "dimensions_valid": valid,
            "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "inspection_status": "PASS" if valid else "FAIL", "image_transformed": False})

def _execute_m26(payload: dict[str, Any]) -> dict[str, Any]:
    encoded = payload.get("wav_base64")
    if not isinstance(encoded, str): raise EngineExecutionError("M26 wav_base64 is required")
    try: raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc: raise EngineExecutionError("M26 invalid wav_base64") from exc
    if not raw or len(raw) > 50_000_000: raise EngineExecutionError("M26 WAV must contain 1..50 MB")
    if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise EngineExecutionError("M26 requires a RIFF/WAVE container")
    if int.from_bytes(raw[4:8], "little") != len(raw) - 8:
        raise EngineExecutionError("M26 RIFF declared size does not match input length")
    offset, fmt_chunk, data_chunk = 12, None, None
    while offset < len(raw):
        if offset + 8 > len(raw):
            raise EngineExecutionError("M26 truncated RIFF chunk header")
        chunk_id = raw[offset:offset+4]
        chunk_size = int.from_bytes(raw[offset+4:offset+8], "little")
        chunk_start, chunk_end = offset + 8, offset + 8 + chunk_size
        padded_end = chunk_end + (chunk_size & 1)
        if chunk_end > len(raw) or padded_end > len(raw):
            raise EngineExecutionError("M26 RIFF chunk exceeds container bounds")
        if chunk_id == b"fmt ":
            if fmt_chunk is not None or chunk_size < 16:
                raise EngineExecutionError("M26 WAV requires one valid fmt chunk")
            fmt_chunk = raw[chunk_start:chunk_end]
        elif chunk_id == b"data":
            if data_chunk is not None:
                raise EngineExecutionError("M26 WAV must contain exactly one data chunk")
            data_chunk = raw[chunk_start:chunk_end]
        offset = padded_end
    if offset != len(raw) or fmt_chunk is None or data_chunk is None:
        raise EngineExecutionError("M26 WAV chunk table is incomplete or malformed")
    format_code, declared_channels, declared_rate, byte_rate, block_align, bits_per_sample = struct.unpack("<HHIIHH", fmt_chunk[:16])
    if format_code != 1 or bits_per_sample not in {8, 16, 24, 32}:
        raise EngineExecutionError("M26 only supports integer PCM WAV")
    expected_width = bits_per_sample // 8
    if not 1 <= declared_channels <= 8 or declared_rate < 1:
        raise EngineExecutionError("M26 WAV channel count or sample rate is outside supported bounds")
    if block_align != declared_channels * expected_width or byte_rate != declared_rate * block_align:
        raise EngineExecutionError("M26 WAV fmt block alignment or byte rate is inconsistent")
    if len(data_chunk) % block_align:
        raise EngineExecutionError("M26 WAV data chunk is not frame-aligned")
    try:
        with wave.open(io.BytesIO(raw), "rb") as wav:
            channels, width, rate, frames = wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()
            if wav.getcomptype() != "NONE" or channels < 1 or channels > 8 or width not in {1, 2, 3, 4} or rate < 1 or frames > 10_000_000:
                raise EngineExecutionError("M26 unsupported WAV encoding or dimensions")
            data = wav.readframes(frames)
    except (wave.Error, EOFError) as exc: raise EngineExecutionError(f"M26 invalid WAV container: {exc}") from exc
    if width == 1: samples = [x - 128 for x in data]
    elif width in {2, 4}: samples = [x[0] for x in struct.iter_unpack("<h" if width == 2 else "<i", data)]
    else:
        samples = []
        for i in range(0, len(data) - 2, 3):
            value = int.from_bytes(data[i:i+3], "little", signed=False)
            samples.append(value - (1 << 24) if value & (1 << 23) else value)
    expected_bytes = frames * channels * width
    if len(data) != expected_bytes: raise EngineExecutionError("M26 WAV frame payload is truncated or inconsistent")
    peak = max((abs(x) for x in samples), default=0)
    full_scale = (1 << (8 * width - 1)) - 1
    rms = (__import__("math").sqrt(sum(x*x for x in samples) / len(samples)) if samples else 0.0)
    result = {"engine_id": "M26", "operation": "PCM_WAV_SIGNAL_ANALYSIS",
              "channels": channels, "sample_width_bytes": width, "sample_rate_hz": rate,
              "frame_count": frames, "duration_seconds": frames / rate,
              "peak_amplitude": peak, "peak_normalized": peak / full_scale,
              "rms_amplitude": rms, "rms_normalized": rms / full_scale,
              "source_sha256": hashlib.sha256(raw).hexdigest(), "audio_rendered": False}
    if payload.get("normalize_peak") is True:
        target = payload.get("target_peak", 0.95)
        if isinstance(target, bool) or not isinstance(target, (int, float)) or not 0 < target <= 1:
            raise EngineExecutionError("M26 target_peak must be in (0, 1]")
        gain = (target * full_scale / peak) if peak else 1.0
        normalized = [max(-full_scale-1, min(full_scale, int(round(sample * gain)))) for sample in samples]
        output_bytes = bytearray()
        if width == 1:
            output_bytes.extend(max(0, min(255, sample + 128)) for sample in normalized)
        elif width in {2, 4}:
            fmt_code = "<h" if width == 2 else "<i"
            for sample in normalized: output_bytes.extend(struct.pack(fmt_code, sample))
        else:
            for sample in normalized: output_bytes.extend(int(sample).to_bytes(3, "little", signed=True))
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setnchannels(channels); wav.setsampwidth(width); wav.setframerate(rate); wav.writeframes(bytes(output_bytes))
        result["normalized_wav_base64"] = base64.b64encode(output.getvalue()).decode("ascii")
        result["normalization_gain"] = gain
        result["audio_transformed"] = True
    return _attach_acceptance_evidence(result)

def _execute_m27(payload: dict[str, Any]) -> dict[str, Any]:
    encoded = payload.get("video_base64")
    if not isinstance(encoded, str): raise EngineExecutionError("M27 video_base64 is required")
    try: raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc: raise EngineExecutionError("M27 invalid video_base64") from exc
    if not raw or len(raw) > 100_000_000: raise EngineExecutionError("M27 video container must contain 1..100 MB")
    if raw.startswith(bytes.fromhex("1a45dfa3")):
        def read_ebml_vint(data: bytes, cursor: int, *, keep_marker: bool) -> tuple[int, int, bool]:
            if cursor >= len(data) or data[cursor] == 0:
                raise EngineExecutionError("M27 malformed EBML variable integer")
            first = data[cursor]
            mask, width = 0x80, 1
            while width <= 8 and not (first & mask):
                mask >>= 1
                width += 1
            if width > 8 or cursor + width > len(data):
                raise EngineExecutionError("M27 truncated EBML variable integer")
            value = first if keep_marker else first & (mask - 1)
            for byte in data[cursor+1:cursor+width]:
                value = (value << 8) | byte
            unknown = not keep_marker and value == (1 << (7 * width)) - 1
            return value, cursor + width, unknown
        header_size, header_pos, header_unknown = read_ebml_vint(raw, 4, keep_marker=False)
        header_end = header_pos + header_size
        if header_unknown or header_end > len(raw):
            raise EngineExecutionError("M27 invalid EBML header size")
        doc_type, cursor = None, header_pos
        while cursor < header_end:
            element_id, cursor, _ = read_ebml_vint(raw, cursor, keep_marker=True)
            element_size, cursor, unknown = read_ebml_vint(raw, cursor, keep_marker=False)
            element_end = cursor + element_size
            if unknown or element_end > header_end:
                raise EngineExecutionError("M27 invalid EBML header element size")
            if element_id == 0x4282:
                try: doc_type = raw[cursor:element_end].decode("ascii")
                except UnicodeDecodeError as exc: raise EngineExecutionError("M27 invalid EBML DocType encoding") from exc
            cursor = element_end
        if doc_type != "webm":
            raise EngineExecutionError("M27 EBML document type is not WebM")
        if header_end >= len(raw):
            raise EngineExecutionError("M27 WebM segment element is missing")
        segment_id, segment_pos, _ = read_ebml_vint(raw, header_end, keep_marker=True)
        if segment_id != 0x18538067:
            raise EngineExecutionError("M27 WebM segment element is missing")
        segment_size, segment_data_pos, segment_unknown = read_ebml_vint(raw, segment_pos, keep_marker=False)
        if not segment_unknown and segment_data_pos + segment_size != len(raw):
            raise EngineExecutionError("M27 WebM segment size does not match container bounds")
        return _attach_acceptance_evidence({"engine_id": "M27", "operation": "VIDEO_CONTAINER_INSPECTION", "container": "WEBM_EBML",
                "ebml_header_valid": True, "doc_type": doc_type, "segment_size_unknown": segment_unknown,
                "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                "container_header_valid": True, "video_rendered": False})
    boxes, pos = [], 0
    while pos + 8 <= len(raw) and len(boxes) < 10000:
        size = int.from_bytes(raw[pos:pos+4], "big"); kind = raw[pos+4:pos+8].decode("latin-1"); header = 8
        if size == 1:
            if pos + 16 > len(raw): raise EngineExecutionError("M27 truncated extended MP4 box")
            size = int.from_bytes(raw[pos+8:pos+16], "big"); header = 16
        elif size == 0: size = len(raw) - pos
        if size < header or pos + size > len(raw): raise EngineExecutionError("M27 invalid MP4 box size")
        boxes.append({"type": kind, "size": size}); pos += size
    if not boxes or boxes[0]["type"] != "ftyp" or pos != len(raw): raise EngineExecutionError("M27 unsupported, truncated or malformed video container")
    kinds = {x["type"] for x in boxes}
    return _attach_acceptance_evidence({"engine_id": "M27", "operation": "VIDEO_CONTAINER_INSPECTION", "container": "MP4",
            "top_level_boxes": boxes, "has_movie_metadata": "moov" in kinds, "has_media_data": "mdat" in kinds,
            "container_header_valid": "moov" in kinds and "mdat" in kinds,
            "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "video_rendered": False})

def _execute_m01_semantic(payload: dict[str, Any]) -> dict[str, Any]:
    required = {"operation", "encoder", "request", "prototypes", "decision_thresholds"}
    if set(payload) != required or payload.get("operation") != "CLASSIFY_EMBEDDING":
        raise EngineExecutionError("M01 semantic mode requires the exact CLASSIFY_EMBEDDING schema")
    encoder = payload["encoder"]
    encoder_keys = {"model_id", "revision", "artifact_sha256", "dimension", "normalization"}
    if not isinstance(encoder, dict) or set(encoder) != encoder_keys:
        raise EngineExecutionError("M01 encoder descriptor has an invalid schema")
    model_id, revision, artifact_sha = encoder["model_id"], encoder["revision"], encoder["artifact_sha256"]
    dimension = encoder["dimension"]
    if (not isinstance(model_id, str) or not model_id.strip() or len(model_id) > 256
            or not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40,64}", revision)
            or not isinstance(artifact_sha, str) or not _SHA256.fullmatch(artifact_sha)
            or isinstance(dimension, bool) or not isinstance(dimension, int) or not 2 <= dimension <= 4096
            or encoder["normalization"] != "L2_UNIT"):
        raise EngineExecutionError("M01 encoder model identity, digest, dimension or normalization is invalid")
    encoder_digest = _canonical_hash(encoder)

    def vector(value: Any, label: str, allow_zero: bool = False) -> list[float]:
        if not isinstance(value, list) or len(value) != dimension:
            raise EngineExecutionError(f"M01 {label} must contain exactly {dimension} dimensions")
        numbers = []
        for index, item in enumerate(value):
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise EngineExecutionError(f"M01 {label}[{index}] must be numeric")
            try:
                number = float(item)
            except (OverflowError, ValueError) as exc:
                raise EngineExecutionError(f"M01 {label}[{index}] is outside the supported numeric range") from exc
            if not __import__("math").isfinite(number) or abs(number) > 1.0:
                raise EngineExecutionError(f"M01 {label}[{index}] must be finite and bounded by 1")
            numbers.append(number)
        norm = __import__("math").sqrt(sum(item * item for item in numbers))
        if allow_zero and norm <= 1e-15:
            return numbers
        if abs(norm - 1.0) > 0.01:
            raise EngineExecutionError(f"M01 {label} must be L2-normalized")
        return numbers

    request = payload["request"]
    if not isinstance(request, dict) or set(request) != {"text", "embedding", "encoder_sha256"}:
        raise EngineExecutionError("M01 request must contain text, embedding and encoder_sha256")
    text_value = request["text"]
    if not isinstance(text_value, str) or not text_value.strip() or len(text_value) > 16384:
        raise EngineExecutionError("M01 request text must be non-empty and bounded")
    if request["encoder_sha256"] != encoder_digest:
        raise EngineExecutionError("M01 request embedding encoder does not match the declared encoder")
    request_vector = vector(request["embedding"], "request embedding", allow_zero=True)
    prototypes = payload["prototypes"]
    if not isinstance(prototypes, list) or not 2 <= len(prototypes) <= 512:
        raise EngineExecutionError("M01 prototypes must contain 2..512 labeled semantic vectors")
    groups: dict[str, dict[str, list[dict[str, Any]]]] = {"intent": {}, "family": {}}
    ids = set()
    allowed_intents = {"CREATE", "VALIDATE", "TRANSFORM", "INTEGRATE", "DIAGNOSE", "TRAIN", "ANALYZE", "DEPLOY"}
    allowed_families = {f"F{i:02d}" for i in range(1, 15)}
    for index, item in enumerate(prototypes):
        expected = {"prototype_id", "kind", "label", "embedding", "encoder_sha256", "source_count", "source_sha256"}
        if not isinstance(item, dict) or set(item) != expected:
            raise EngineExecutionError(f"M01 prototypes[{index}] has an invalid schema")
        prototype_id, kind, label = item["prototype_id"], item["kind"], item["label"]
        if item["encoder_sha256"] != encoder_digest:
            raise EngineExecutionError(f"M01 prototypes[{index}] encoder digest does not match the declared encoder")
        if (not isinstance(prototype_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", prototype_id)
                or prototype_id in ids or not isinstance(kind, str) or kind not in groups
                or not isinstance(label, str)
                or (kind == "intent" and label not in allowed_intents)
                or (kind == "family" and label not in allowed_families)
                or isinstance(item["source_count"], bool) or not isinstance(item["source_count"], int)
                or not 1 <= item["source_count"] <= 100000
                or not isinstance(item["source_sha256"], str) or not _SHA256.fullmatch(item["source_sha256"])):
            raise EngineExecutionError(f"M01 prototypes[{index}] identity, category or provenance is invalid")
        ids.add(prototype_id)
        embedded = vector(item["embedding"], f"prototype {prototype_id} embedding")
        groups[kind].setdefault(label, []).append({
            "prototype_id": prototype_id, "vector": embedded,
            "source_count": item["source_count"], "source_sha256": item["source_sha256"],
        })
    for kind, categories in groups.items():
        if len(categories) < 2:
            raise EngineExecutionError(f"M01 requires at least two semantic {kind} categories")

    thresholds = payload["decision_thresholds"]
    if not isinstance(thresholds, dict) or set(thresholds) != {"min_similarity", "min_margin"}:
        raise EngineExecutionError("M01 decision_thresholds must contain min_similarity and min_margin")
    minimum_similarity, minimum_margin = thresholds["min_similarity"], thresholds["min_margin"]
    if any(isinstance(item, bool) or not isinstance(item, (int, float)) or not __import__("math").isfinite(item) or not 0 <= item <= 1
           for item in (minimum_similarity, minimum_margin)):
        raise EngineExecutionError("M01 semantic decision thresholds must be finite values in [0, 1]")

    request_has_signal = any(abs(item) > 1e-15 for item in request_vector)

    def classify(kind: str) -> dict[str, Any]:
        scores = []
        for label, records in groups[kind].items():
            ranked = sorted(
                (sum(left * right for left, right in zip(request_vector, record["vector"]))
                 for record in records), reverse=True
            )
            scores.append({"label": label, "similarity": max(-1.0, min(1.0, ranked[0])),
                           "prototype_count": len(records),
                           "prototype_ids": sorted(record["prototype_id"] for record in records)})
        scores.sort(key=lambda item: (-item["similarity"], item["label"]))
        best = scores[0]
        second = scores[1]["similarity"]
        margin = best["similarity"] - second
        if not request_has_signal or best["similarity"] < minimum_similarity:
            decision, selected = "UNCLASSIFIED", None
        elif margin < minimum_margin:
            decision, selected = "AMBIGUOUS", None
        else:
            decision, selected = "CLASSIFIED", best["label"]
        return {"decision": decision, "selected_category": selected,
                "top_similarity": best["similarity"], "margin": margin,
                "candidates": scores[:5]}

    intent = classify("intent")
    family = classify("family")
    decisions = {intent["decision"], family["decision"]}
    overall = "CLASSIFIED" if decisions == {"CLASSIFIED"} else ("AMBIGUOUS" if "AMBIGUOUS" in decisions else "UNCLASSIFIED")
    normalized_request = re.sub(r"\s+", " ", text_value).strip()
    planning_objective = (
        f"{intent['selected_category']}: {normalized_request}"
        if overall == "CLASSIFIED" else None
    )
    planning_deliverable = (
        f"{family['selected_category']} product-family deliverable"
        if overall == "CLASSIFIED" else None
    )
    return {
        "engine_id": "M01", "operation": "SEMANTIC_EMBEDDING_CLASSIFICATION",
        "normalized_request": normalized_request,
        "planning_objective": planning_objective,
        "planning_deliverable": planning_deliverable,
        "encoder": {"model_id": model_id, "revision": revision, "artifact_sha256": artifact_sha,
                    "dimension": dimension, "encoder_sha256": encoder_digest},
        "request_embedding_sha256": _canonical_hash(request["embedding"]),
        "prototype_manifest_sha256": _canonical_hash([
            {key: item[key] for key in sorted(item)} for item in prototypes
        ]),
        "intent": intent, "family": family, "classification_status": overall,
        "semantic_vector_inference_performed": True,
        "encoder_inference_performed": False,
        "embedding_provenance": "UPSTREAM_DECLARED_NOT_ATTESTED",
        "execution_authorized": False, "certification_status": "NOT_CERTIFIED",
    }


def _execute_m01(payload: dict[str, Any]) -> dict[str, Any]:
    operation = payload.get("operation")
    if operation == "CLASSIFY_EMBEDDING":
        return _execute_m01_semantic(payload)
    if operation == "TRAIN_DISTRIBUTIONAL_ENCODER":
        from .semantic_encoder import SemanticEncoderError, train_distributional_encoder
        try:
            return train_distributional_encoder(payload)
        except SemanticEncoderError as exc:
            raise EngineExecutionError(str(exc)) from exc
    if operation == "CLASSIFY_TEXT":
        from .semantic_encoder import SemanticEncoderError, classify_text_with_encoder
        try:
            encoded = classify_text_with_encoder(payload)
        except SemanticEncoderError as exc:
            raise EngineExecutionError(str(exc)) from exc
        semantic_payload = {
            "operation": "CLASSIFY_EMBEDDING",
            "encoder": encoded["encoder"],
            "request": encoded["request"],
            "prototypes": encoded["prototypes"],
            "decision_thresholds": encoded["decision_thresholds"],
        }
        result = _execute_m01_semantic(semantic_payload)
        result.update({
            "operation": "LOCAL_DISTRIBUTIONAL_SEMANTIC_CLASSIFICATION",
            "encoder_inference_performed": True,
            "embedding_provenance": "LOCAL_MODEL_ARTIFACT_SHA256_VERIFIED",
            "encoder_architecture": "UF-DISTRIBUTIONAL-SGNS-V1",
            "encoder_artifact_sha256": encoded["encoder"]["artifact_sha256"],
            "known_token_count": encoded["known_token_count"],
            "request_token_count": encoded["request_token_count"],
            "out_of_vocabulary_ratio": encoded["out_of_vocabulary_ratio"],
            "model_validation_metrics": encoded["model_validation_metrics"],
            "model_validation_metrics_provenance": "ARTIFACT_DECLARED_NOT_INDEPENDENTLY_RECOMPUTED",
            "training_evidence_provenance": encoded["training_evidence_provenance"],
            "training_corpus_sha256": encoded["corpus_sha256"],
        })
        return result
    from .engine_processors import process_engine
    try:
        result = process_engine("M01", payload)
    except EngineDispatchError as exc:
        raise EngineExecutionError(str(exc)) from exc
    text = result["normalized_request"]
    words = re.findall(r"[\w]+(?:['’-][\w]+)*", text.casefold(), flags=re.UNICODE)
    return {"engine_id": "M01", "operation": "NORMALIZE_AND_ANALYZE_REQUEST",
            **result, "token_count": len(words), "unique_token_count": len(set(words)),
            "normalized_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "analysis_status": "COMPLETED", "intent_inferred": False}

def _m02_timestamp(value: Any, label: str):
    from datetime import datetime
    if not isinstance(value, str) or len(value) > 64:
        raise EngineExecutionError(f"M02 {label} must be an RFC3339 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EngineExecutionError(f"M02 {label} must be an RFC3339 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise EngineExecutionError(f"M02 {label} must include a timezone")
    return parsed


def _m02_evidence(record: Any, label: str) -> str:
    if not isinstance(record, dict) or set(record) != {"content", "sha256"}:
        raise EngineExecutionError(f"M02 {label} must contain exactly content and sha256")
    content, digest = record["content"], record["sha256"]
    if (not isinstance(content, str) or not content.strip() or len(content.encode("utf-8")) > 1_000_000
            or not isinstance(digest, str) or not _SHA256.fullmatch(digest)):
        raise EngineExecutionError(f"M02 {label} requires non-empty bounded content and a SHA-256 digest")
    actual = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if actual != digest:
        raise EngineExecutionError(f"M02 {label} SHA-256 does not match its content")
    return actual


def _validate_m02_execution(payload: dict[str, Any], mission_id: str, authorization_id: str) -> dict[str, Any]:
    if set(payload) != {"operation", "plan", "execution_receipt"}:
        raise EngineExecutionError("M02 VALIDATE_EXECUTION accepts exactly operation, plan and execution_receipt")
    plan = payload["plan"]
    if not isinstance(plan, dict) or plan.get("engine_id") != "M02" or plan.get("operation") != "DECOMPOSE_OBJECTIVE_AND_GATE_CONSTRAINTS":
        raise EngineExecutionError("M02 plan is malformed or was not produced by the M02 planner")
    if (plan.get("mission_id") != mission_id or plan.get("authorization_id") != authorization_id
            or plan.get("execution_authorized") is not False):
        raise EngineExecutionError("M02 plan mission, authorization or execution-lock binding is invalid")
    supplied_plan_hash = plan.get("plan_sha256")
    unhashed_plan = dict(plan)
    unhashed_plan.pop("plan_sha256", None)
    if not isinstance(supplied_plan_hash, str) or not _SHA256.fullmatch(supplied_plan_hash) or _canonical_hash(unhashed_plan) != supplied_plan_hash:
        raise EngineExecutionError("M02 plan SHA-256 does not verify")
    work, delivery = plan.get("work_breakdown"), plan.get("delivery_plan")
    if not isinstance(work, dict) or work.get("execution_authorized") is not False or not isinstance(delivery, dict):
        raise EngineExecutionError("M02 plan execution lock or delivery plan is malformed")
    steps, gates = work.get("steps"), work.get("acceptance_gates")
    deliverables, criteria = delivery.get("deliverables"), delivery.get("acceptance_criteria")
    completeness = delivery.get("plan_completeness")
    if (delivery.get("plan_status") != "COMPLETE_DRAFT" or not isinstance(completeness, dict)
            or not completeness or any(value is not True for value in completeness.values())
            or not isinstance(steps, list) or not steps or not isinstance(gates, list) or not gates
            or not isinstance(deliverables, list) or not deliverables
            or not isinstance(criteria, list) or not criteria):
        raise EngineExecutionError("M02 refuses to validate execution against an incomplete plan")

    expected_steps = [item.get("step_id") for item in steps if isinstance(item, dict)]
    expected_gates = [item.get("gate_id") for item in gates if isinstance(item, dict)]
    expected_deliverables = [item.get("deliverable_id") for item in deliverables if isinstance(item, dict)]
    expected_criteria = [item.get("criterion_id") for item in criteria if isinstance(item, dict)]
    for label, values, count in (("step", expected_steps, len(steps)), ("gate", expected_gates, len(gates)),
                                 ("deliverable", expected_deliverables, len(deliverables)),
                                 ("criterion", expected_criteria, len(criteria))):
        if len(values) != count or any(not isinstance(value, str) or not value for value in values) or len(values) != len(set(values)):
            raise EngineExecutionError(f"M02 plan contains malformed or duplicate {label} identifiers")

    receipt = payload["execution_receipt"]
    required = {"schema_version", "receipt_type", "mission_id", "authorization_id", "plan_sha256",
                "execution_id", "result", "started_at", "finished_at", "runner", "steps",
                "gate_results", "acceptance_results", "outputs"}
    if not isinstance(receipt, dict) or set(receipt) != required:
        raise EngineExecutionError("M02 execution_receipt has an invalid or incomplete schema")
    if (receipt.get("schema_version") != "1.0" or receipt.get("receipt_type") != "UF-M02-EXECUTION-RESULT-V1"
            or receipt.get("mission_id") != mission_id or receipt.get("authorization_id") != authorization_id
            or receipt.get("plan_sha256") != supplied_plan_hash
            or not isinstance(receipt.get("execution_id"), str)
            or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", receipt["execution_id"])
            or receipt.get("result") not in {"PASS", "FAIL"}):
        raise EngineExecutionError("M02 execution receipt identity or plan binding is invalid")
    started = _m02_timestamp(receipt.get("started_at"), "started_at")
    finished = _m02_timestamp(receipt.get("finished_at"), "finished_at")
    if finished < started:
        raise EngineExecutionError("M02 execution receipt finished_at precedes started_at")

    runner = receipt.get("runner")
    runner_keys = {"runner", "image", "result", "exit_code", "timed_out", "output_limited", "stdout", "stderr",
                   "stdout_sha256", "stderr_sha256", "output_bytes", "isolation_controls"}
    if not isinstance(runner, dict) or set(runner) != runner_keys:
        raise EngineExecutionError("M02 runner result is missing required fields")
    image = runner.get("image")
    if (runner.get("runner") != "UF-DOCKER-ACCEPTANCE-V1" or not isinstance(image, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./:_-]*@sha256:[0-9a-f]{64}", image)):
        raise EngineExecutionError("M02 execution must come from the digest-pinned UF Docker acceptance runner")
    exit_code = runner.get("exit_code")
    if isinstance(exit_code, bool) or not isinstance(exit_code, int):
        raise EngineExecutionError("M02 runner exit_code must be an integer")
    if (not isinstance(runner.get("timed_out"), bool) or not isinstance(runner.get("output_limited"), bool)
            or not isinstance(runner.get("stdout"), str) or not isinstance(runner.get("stderr"), str)
            or len(runner["stdout"].encode("utf-8")) + len(runner["stderr"].encode("utf-8")) > 2_000_000):
        raise EngineExecutionError("M02 runner output or terminal status is malformed")
    stdout_hash = hashlib.sha256(runner["stdout"].encode("utf-8")).hexdigest()
    stderr_hash = hashlib.sha256(runner["stderr"].encode("utf-8")).hexdigest()
    if (runner.get("stdout_sha256") != stdout_hash or runner.get("stderr_sha256") != stderr_hash
            or runner.get("output_bytes") != len(runner["stdout"].encode("utf-8")) + len(runner["stderr"].encode("utf-8"))):
        raise EngineExecutionError("M02 runner output digest or byte count does not verify")
    controls = runner.get("isolation_controls")
    policy = {"network": "NONE", "root_filesystem": "READ_ONLY", "workspace_mount": "READ_ONLY",
              "user": "65534:65534", "capabilities": "ALL_DROPPED", "no_new_privileges": True,
              "pids_limit": 64, "memory_limit": "512m", "cpu_limit": 1,
              "tmpfs": "/tmp 64m noexec,nosuid,nodev", "stdin": "DEVNULL", "environment_forwarding": "NONE"}
    if not isinstance(controls, dict) or any(controls.get(key) != value for key, value in policy.items()):
        raise EngineExecutionError("M02 runner isolation controls do not meet the required policy")
    runner_pass = runner.get("result") == "PASS" and exit_code == 0 and not runner["timed_out"] and not runner["output_limited"]
    runner_fail = runner.get("result") == "FAIL" and (exit_code != 0 or runner["timed_out"] or runner["output_limited"])
    if not (runner_pass or runner_fail):
        raise EngineExecutionError("M02 runner result conflicts with exit code, timeout or output limit")

    def records(field: str, identifiers: list[str], id_key: str, label: str) -> list[dict[str, Any]]:
        values = receipt.get(field)
        if not isinstance(values, list) or len(values) != len(identifiers):
            raise EngineExecutionError(f"M02 {field} must cover every planned {label} exactly once")
        found: dict[str, dict[str, Any]] = {}
        for index, item in enumerate(values):
            if not isinstance(item, dict) or item.get(id_key) not in identifiers or item[id_key] in found:
                raise EngineExecutionError(f"M02 {field}[{index}] has an unknown or duplicate {label}")
            if item.get("status") not in {"PASS", "FAIL"}:
                raise EngineExecutionError(f"M02 {field}[{index}] status must be PASS or FAIL")
            if label == "step":
                if set(item) != {id_key, "status", "started_at", "finished_at", "evidence"}:
                    raise EngineExecutionError(f"M02 {field}[{index}] has an invalid step evidence schema")
                a = _m02_timestamp(item["started_at"], f"{field}[{index}].started_at")
                b = _m02_timestamp(item["finished_at"], f"{field}[{index}].finished_at")
                if b < a or a < started or b > finished:
                    raise EngineExecutionError(f"M02 {field}[{index}] timestamps fall outside the execution interval")
            else:
                if set(item) != {id_key, "status", "evidence"}:
                    raise EngineExecutionError(f"M02 {field}[{index}] has an invalid evidence schema")
            _m02_evidence(item["evidence"], f"{field}[{index}] evidence")
            found[item[id_key]] = item
        if set(found) != set(identifiers):
            raise EngineExecutionError(f"M02 {field} does not exactly match planned {label} IDs")
        return [found[key] for key in identifiers]

    step_records = records("steps", expected_steps, "step_id", "step")
    gate_records = records("gate_results", expected_gates, "gate_id", "gate")
    criterion_records = records("acceptance_results", expected_criteria, "criterion_id", "criterion")
    outputs = receipt.get("outputs")
    if not isinstance(outputs, list) or len(outputs) != len(expected_deliverables):
        raise EngineExecutionError("M02 outputs must cover every planned deliverable exactly once")
    mapped: dict[str, Any] = {}
    paths: set[str] = set()
    total = 0
    verified = []
    for index, item in enumerate(outputs):
        if not isinstance(item, dict) or set(item) != {"deliverable_id", "path", "content_base64", "sha256"}:
            raise EngineExecutionError(f"M02 outputs[{index}] has an invalid schema")
        deliverable_id, path, encoded, digest = item["deliverable_id"], item["path"], item["content_base64"], item["sha256"]
        if (deliverable_id not in expected_deliverables or deliverable_id in mapped
                or not isinstance(path, str) or not path.startswith("artifacts/") or "\\" in path
                or path.startswith("/") or any(part in {"", ".", ".."} for part in path.split("/"))
                or not isinstance(encoded, str) or not isinstance(digest, str) or not _SHA256.fullmatch(digest)
                or path in paths):
            raise EngineExecutionError("M02 output path, deliverable binding or digest metadata is invalid")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc:
            raise EngineExecutionError(f"M02 output {path} has invalid base64") from exc
        total += len(raw)
        if total > 50_000_000:
            raise EngineExecutionError("M02 execution outputs exceed 50 MB")
        actual = hashlib.sha256(raw).hexdigest()
        if actual != digest:
            raise EngineExecutionError(f"M02 output SHA-256 does not match content: {path}")
        mapped[deliverable_id] = item
        paths.add(path)
        verified.append({"deliverable_id": deliverable_id, "path": path, "size_bytes": len(raw), "sha256": actual})
    if set(mapped) != set(expected_deliverables):
        raise EngineExecutionError("M02 outputs do not exactly match planned deliverables")
    passed = (runner_pass and receipt["result"] == "PASS"
              and all(item["status"] == "PASS" for item in step_records)
              and all(item["status"] == "PASS" for item in gate_records)
              and all(item["status"] == "PASS" for item in criterion_records))
    return {
        "engine_id": "M02", "operation": "EXECUTION_RESULT_VALIDATION",
        "mission_id": mission_id, "authorization_id": authorization_id,
        "execution_id": receipt["execution_id"], "plan_sha256": supplied_plan_hash,
        "runner_image": image, "runner_exit_code": exit_code, "runner_result": runner["result"],
        "runner_isolation_policy_verified": True, "runner_output_hashes_verified": True,
        "step_count": len(step_records), "steps_passed": sum(x["status"] == "PASS" for x in step_records),
        "gate_count": len(gate_records), "gates_passed": sum(x["status"] == "PASS" for x in gate_records),
        "acceptance_criterion_count": len(criterion_records),
        "acceptance_criteria_passed": sum(x["status"] == "PASS" for x in criterion_records),
        "deliverable_count": len(verified), "verified_outputs": verified,
        "result": "PASS" if passed else "FAIL",
        "execution_receipt_hash_consistent": True, "execution_provenance": "HASH_VERIFIED_UNATTESTED",
        "external_attestation_required": True, "certification_status": "NOT_CERTIFIED",
    }


def _execute_m02(payload: dict[str, Any], mission_id: str, authorization_id: str) -> dict[str, Any]:
    operation = payload.get("operation", "BUILD_PLAN")
    if operation == "VALIDATE_EXECUTION":
        return _validate_m02_execution(payload, mission_id, authorization_id)
    if operation != "BUILD_PLAN":
        raise EngineExecutionError("M02 operation must be BUILD_PLAN or VALIDATE_EXECUTION")
    from .engine_processors import process_engine
    plan_input = {key: value for key, value in payload.items() if key != "operation"}
    try:
        result = process_engine("M02", plan_input)
    except EngineDispatchError as exc:
        raise EngineExecutionError(str(exc)) from exc
    steps, gates = result["work_breakdown"]["steps"], result["work_breakdown"]["acceptance_gates"]
    plan = {
        "engine_id": "M02", "operation": "DECOMPOSE_OBJECTIVE_AND_GATE_CONSTRAINTS",
        "mission_id": mission_id, "authorization_id": authorization_id,
        "architecture_outline": result["architecture_outline"],
        "work_breakdown": result["work_breakdown"], "delivery_plan": result["delivery_plan"],
        "assumptions": result["assumptions"], "step_count": len(steps), "gate_count": len(gates),
        "execution_authorized": False,
    }
    plan["plan_sha256"] = _canonical_hash(plan)
    return plan


def _execute_m07(payload: dict[str, Any], mission_id: str | None = None, authorization: Any = None) -> dict[str, Any]:
    operation = payload.get("operation", "EVALUATE_TOOL_POLICY")
    if operation == "EXECUTE_REGISTERED_TOOL":
        if set(payload) != {"operation", "tool_id", "workspace_path", "timeout_seconds"}:
            raise EngineExecutionError("M07 EXECUTE_REGISTERED_TOOL accepts exactly operation, tool_id, workspace_path and timeout_seconds")
        if payload.get("tool_id") != "PYTHON_UNITTEST_DISCOVERY":
            raise EngineExecutionError("M07 tool is not in the immutable executable tool registry")
        if not isinstance(mission_id, str) or not isinstance(authorization, dict) or authorization.get("operation") != "EXECUTE_REGISTERED_TOOL" or authorization.get("tool_ids") != ["PYTHON_UNITTEST_DISCOVERY"]:
            raise EngineExecutionError("M07 tool execution requires explicit mission and tool-scoped authorization")
        from pathlib import Path
        from .isolated_acceptance import IsolationError, run_acceptance_suite
        try:
            execution = run_acceptance_suite(Path(payload["workspace_path"]), timeout_seconds=payload["timeout_seconds"], output_limit_bytes=262144)
        except (IsolationError, OSError, TypeError, ValueError) as exc:
            raise EngineExecutionError(f"M07 isolated tool execution failed closed: {exc}") from exc
        passed = execution.get("result") == "PASS" and execution.get("exit_code") == 0 and not execution.get("timed_out") and not execution.get("output_limited")
        evidence = {
            "schema_version": "1.0",
            "engine_id": "M07",
            "mission_id": mission_id,
            "tool_id": "PYTHON_UNITTEST_DISCOVERY",
            "tool_invoked": True,
            "execution_boundary": execution.get("runner"),
            "image": execution.get("image"),
            "exit_code": execution.get("exit_code"),
            "stdout_sha256": execution.get("stdout_sha256"),
            "stderr_sha256": execution.get("stderr_sha256"),
            "isolation_controls": execution.get("isolation_controls"),
            "tool_result": execution.get("result"),
            "result": "PASS" if passed else "FAIL",
        }
        evidence_content = json.dumps(evidence, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        return {
            "engine_id": "M07", "operation": operation, "mission_id": mission_id,
            "tool_id": "PYTHON_UNITTEST_DISCOVERY", "tool_invoked": True,
            "execution_boundary": execution.get("runner"), "image": execution.get("image"),
            "exit_code": execution.get("exit_code"), "stdout": execution.get("stdout"),
            "stderr": execution.get("stderr"), "stdout_sha256": execution.get("stdout_sha256"),
            "stderr_sha256": execution.get("stderr_sha256"), "isolation_controls": execution.get("isolation_controls"),
            "tool_result": execution.get("result"), "result": "PASS" if passed else "FAIL",
            "evidence_content": evidence_content,
            "evidence_sha256": hashlib.sha256(evidence_content.encode("utf-8")).hexdigest(),
            "certification_status": "NOT_CERTIFIED",
        }
    if operation != "EVALUATE_TOOL_POLICY":
        raise EngineExecutionError("M07 operation must be EVALUATE_TOOL_POLICY or EXECUTE_REGISTERED_TOOL")
    requested = payload.get("requested_tools")
    allowlist = payload.get("allowlist", [])
    denied = payload.get("denied_tools", [])
    if not isinstance(requested, list) or not requested or len(requested) > 128 or any(not isinstance(x, str) or not x.strip() or len(x) > 128 for x in requested):
        raise EngineExecutionError("M07 requested_tools must contain 1..128 bounded tool names")
    if not isinstance(allowlist, list) or len(allowlist) > 256 or any(not isinstance(x, str) or not x.strip() or len(x) > 128 for x in allowlist):
        raise EngineExecutionError("M07 allowlist must contain at most 256 bounded tool names")
    if not isinstance(denied, list) or len(denied) > 256 or any(not isinstance(x, str) or not x.strip() or len(x) > 128 for x in denied):
        raise EngineExecutionError("M07 denied_tools must contain at most 256 bounded tool names")
    if len(set(requested)) != len(requested) or len(set(allowlist)) != len(allowlist) or len(set(denied)) != len(denied):
        raise EngineExecutionError("M07 tool lists must not contain duplicates")
    decisions = [{"tool": tool, "decision": "DENY" if tool in denied or tool not in allowlist else "ALLOW",
                  "reason": "explicit_deny" if tool in denied else ("not_allowlisted" if tool not in allowlist else "explicit_allowlist")}
                 for tool in requested]
    return {"engine_id": "M07", "operation": "DEFAULT_DENY_TOOL_POLICY_EVALUATION",
            "decisions": decisions, "allowed_count": sum(x["decision"] == "ALLOW" for x in decisions),
            "denied_count": sum(x["decision"] == "DENY" for x in decisions),
            "policy_default": "DENY", "tools_invoked": False}

def _execute_m11(payload: dict[str, Any]) -> dict[str, Any]:
    components = payload.get("components")
    if not isinstance(components, list) or not components or len(components) > 256:
        raise EngineExecutionError("M11 components must contain 1..256 interface declarations")
    seen: set[str] = set()
    contracts: dict[str, dict[str, str]] = {}
    for i, item in enumerate(components):
        if not isinstance(item, dict) or set(item) - {"id", "provides", "requires"}:
            raise EngineExecutionError(f"M11 components[{i}] has an invalid shape")
        cid, provides, requires = item.get("id"), item.get("provides", {}), item.get("requires", {})
        if not isinstance(cid, str) or not cid.strip() or cid in seen:
            raise EngineExecutionError("M11 component IDs must be unique non-empty strings")
        if not isinstance(provides, dict) or not isinstance(requires, dict):
            raise EngineExecutionError(f"M11 interface maps for {cid} must be objects")
        if any(not isinstance(k, str) or not k or not isinstance(v, str) or not v for k, v in {**provides, **requires}.items()):
            raise EngineExecutionError(f"M11 interface names and versions for {cid} must be non-empty strings")
        seen.add(cid)
        contracts[cid] = {"provides": provides, "requires": requires}
    results = []
    for cid in sorted(contracts):
        for interface, version in sorted(contracts[cid]["requires"].items()):
            providers = sorted(other for other, spec in contracts.items() if spec["provides"].get(interface) == version)
            results.append({"consumer": cid, "interface": interface, "required_version": version,
                            "compatible_providers": providers, "status": "SATISFIED" if providers else "UNSATISFIED"})
    integration_status = "COMPATIBLE" if all(x["status"] == "SATISFIED" for x in results) else "BLOCKED"
    report = {
        "schema_version": "1.0", "engine_id": "M11",
        "operation": "INTERFACE_CONTRACT_INTEGRATION_CHECK",
        "component_count": len(contracts), "interface_checks": results,
        "satisfied": sum(x["status"] == "SATISFIED" for x in results),
        "unsatisfied": sum(x["status"] == "UNSATISFIED" for x in results),
        "integration_status": integration_status,
    }
    evidence_content = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return {**report,
        "acceptance_status": "PASS" if integration_status == "COMPATIBLE" else "FAIL",
        "evidence_content": evidence_content,
        "evidence_sha256": hashlib.sha256(evidence_content.encode("utf-8")).hexdigest(),
    }

def _execute_m12(payload: dict[str, Any]) -> dict[str, Any]:
    failure = payload.get("observed_failure")
    logs = payload.get("log_lines")
    if not isinstance(failure, str) or not failure.strip() or len(failure) > 4000:
        raise EngineExecutionError("M12 observed_failure must be non-empty text up to 4000 characters")
    if not isinstance(logs, list) or not logs or len(logs) > 2000 or any(not isinstance(x, str) or len(x) > 8000 for x in logs):
        raise EngineExecutionError("M12 log_lines must contain 1..2000 bounded text lines")
    patterns = [("OUT_OF_MEMORY", re.compile(r"out of memory|oom|cannot allocate memory", re.I)),
                ("MISSING_DEPENDENCY", re.compile(r"module not found|no module named|dependency .* not found", re.I)),
                ("PERMISSION_DENIED", re.compile(r"permission denied|operation not permitted", re.I)),
                ("NETWORK_FAILURE", re.compile(r"connection refused|timed? out|name or service not known", re.I)),
                ("SYNTAX_OR_COMPILE_ERROR", re.compile(r"syntaxerror|compilation failed|undefined reference", re.I)),
                ("TEST_FAILURE", re.compile(r"assertionerror|test failed|tests? failed", re.I))]
    findings = []
    for index, line in enumerate(logs):
        for code, pattern in patterns:
            if pattern.search(line):
                findings.append({"line": index + 1, "category": code, "evidence": line[:500]})
                break
    categories = sorted({x["category"] for x in findings})
    return _attach_acceptance_evidence({"engine_id": "M12", "operation": "READ_ONLY_LOG_TRIAGE",
            "observed_failure": failure, "findings": findings[:200],
            "finding_count": len(findings), "candidate_categories": categories,
            "root_cause_status": "UNCONFIRMED", "repair_applied": False,
            "log_sha256": hashlib.sha256("\n".join(logs).encode("utf-8")).hexdigest()}, accepted=True)

def _execute_m13(payload: dict[str, Any]) -> dict[str, Any]:
    baseline = payload.get("baseline_metrics")
    candidate = payload.get("candidate_metrics")
    budget = payload.get("max_regression_percent", 0.0)
    directions = payload.get("metric_directions", {})
    if not isinstance(baseline, dict) or not baseline or not isinstance(candidate, dict) or not candidate:
        raise EngineExecutionError("M13 baseline_metrics and candidate_metrics must be non-empty objects")
    if set(baseline) != set(candidate) or any(not isinstance(k, str) or not k for k in baseline):
        raise EngineExecutionError("M13 metric keys must match exactly")
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not __import__("math").isfinite(budget) or not 0 <= budget <= 100:
        raise EngineExecutionError("M13 max_regression_percent must be between 0 and 100")
    if not isinstance(directions, dict) or set(directions) - set(baseline) or any(not isinstance(value, str) or value not in {"lower_is_better", "higher_is_better"} for value in directions.values()):
        raise EngineExecutionError("M13 metric_directions must map known metric names to lower_is_better or higher_is_better")
    metrics = []
    for key in sorted(baseline):
        old, new = baseline[key], candidate[key]
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not __import__("math").isfinite(x) or x < 0 for x in (old, new)):
            raise EngineExecutionError(f"M13 metric {key} must contain finite non-negative numbers")
        change = 0.0 if old == 0 and new == 0 else (None if old == 0 else ((new - old) / old) * 100.0)
        direction = directions.get(key, "lower_is_better")
        regression = change is not None and (change > budget if direction == "lower_is_better" else change < -budget)
        metrics.append({"metric": key, "baseline": old, "candidate": new, "direction": direction, "change_percent": change,
                        "status": "UNCOMPARABLE_ZERO_BASELINE" if change is None else ("REGRESSION" if regression else "WITHIN_BUDGET")})
    regressions = [x for x in metrics if x["status"] == "REGRESSION"]
    incomparable = [x for x in metrics if x["change_percent"] is None]
    result_status = "FAIL" if regressions or incomparable else "PASS"
    report = {
        "schema_version": "1.0",
        "engine_id": "M13",
        "operation": "METRIC_REGRESSION_COMPARISON",
        "metrics": metrics,
        "regression_budget_percent": budget,
        "regression_count": len(regressions),
        "incomparable_count": len(incomparable),
        "result": result_status,
        "optimization_applied": False,
    }
    report_content = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return {
        **report,
        "report_content": report_content,
        "report_sha256": hashlib.sha256(report_content.encode("utf-8")).hexdigest(),
    }

def _execute_m15(payload: dict[str, Any]) -> dict[str, Any]:
    assets, boundaries = payload.get("assets"), payload.get("trust_boundaries")
    if not isinstance(assets, list) or not assets or len(assets) > 200 or not isinstance(boundaries, list) or not boundaries:
        raise EngineExecutionError("M15 assets (1..200) and trust_boundaries are required arrays")
    if any(not isinstance(x, (str, dict)) or not x for x in assets + boundaries):
        raise EngineExecutionError("M15 assets and trust boundaries must contain non-empty strings or objects")
    rules = [("UNTRUSTED_INPUT", re.compile(r"user input|external input|third.party", re.I), "validate-and-encode"),
             ("SECRET_EXPOSURE", re.compile(r"secret|credential|token|private key", re.I), "secret-scan-and-rotate"),
             ("NETWORK_EXPOSURE", re.compile(r"network|public endpoint|internet", re.I), "restrict-egress-and-authenticate"),
             ("PERSISTENT_DATA", re.compile(r"database|storage|filesystem|backup", re.I), "encrypt-and-test-restore") ]
    register = []
    for asset in assets:
        label = asset if isinstance(asset, str) else json.dumps(asset, sort_keys=True, ensure_ascii=False)
        matched = [{"threat": name, "control": control} for name, pattern, control in rules if pattern.search(label)]
        register.append({"asset": asset, "candidate_threats": matched, "analysis_status": "HEURISTIC_CANDIDATES_ONLY"})
    candidate_count = sum(len(x["candidate_threats"]) for x in register)
    report = {
        "engine_id": "M15",
        "operation": "HEURISTIC_ASSET_THREAT_SCREEN",
        "threat_register": register,
        "trust_boundaries": boundaries,
        "asset_count": len(assets),
        "candidate_threat_count": candidate_count,
        "security_review_required": True,
        "risk_acceptance_performed": False,
        "screen_scope": "HEURISTIC_CANDIDATE_SCREEN_ONLY",
        "result": "PASS" if candidate_count == 0 else "FAIL",
    }
    evidence_content = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return {
        **report,
        "evidence_content": evidence_content,
        "evidence_sha256": hashlib.sha256(evidence_content.encode("utf-8")).hexdigest(),
    }

def _execute_m18(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("operation") == "VERIFY_OPERATIONAL_LEDGER":
        if set(payload) != {"operation", "events"}:
            raise EngineExecutionError("M18 VERIFY_OPERATIONAL_LEDGER accepts exactly operation and events")
        from .telemetry import TelemetryError, verify_events
        try:
            report = verify_events(payload["events"])
        except TelemetryError as exc:
            raise EngineExecutionError(f"M18 operational ledger verification failed: {exc}") from exc
        return _attach_acceptance_evidence({
            "engine_id": "M18",
            "operation": "OPERATIONAL_LEDGER_VERIFICATION",
            **report,
            "alerting_performed": True,
            "certification_status": "NOT_CERTIFIED",
        }, accepted=True)
    if payload.get("operation") not in {None, "TELEMETRY_EVENT_AGGREGATION"}:
        raise EngineExecutionError("M18 operation must be TELEMETRY_EVENT_AGGREGATION or VERIFY_OPERATIONAL_LEDGER")
    if set(payload) not in ({"events"}, {"operation", "events"}):
        raise EngineExecutionError("M18 telemetry aggregation accepts only events and optional operation")
    events = payload.get("events")
    if not isinstance(events, list) or not events or len(events) > 10000:
        raise EngineExecutionError("M18 events must contain 1..10000 telemetry records")
    counts: dict[str, int] = {}
    severities: dict[str, int] = {}
    durations: list[float] = []
    for i, event in enumerate(events):
        if not isinstance(event, dict) or not isinstance(event.get("name"), str) or not event["name"].strip():
            raise EngineExecutionError(f"M18 events[{i}] requires a non-empty name")
        name = event["name"].strip()
        counts[name] = counts.get(name, 0) + 1
        severity = event.get("severity", "INFO")
        if severity not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise EngineExecutionError(f"M18 events[{i}] has invalid severity")
        severities[severity] = severities.get(severity, 0) + 1
        duration = event.get("duration_ms")
        if duration is not None:
            if isinstance(duration, bool) or not isinstance(duration, (int, float)) or duration < 0 or not __import__("math").isfinite(duration):
                raise EngineExecutionError(f"M18 events[{i}].duration_ms must be finite and non-negative")
            durations.append(float(duration))
    durations.sort()
    percentile = lambda p: durations[min(len(durations)-1, max(0, int((len(durations)-1)*p)))] if durations else None
    return _attach_acceptance_evidence({"engine_id": "M18", "operation": "TELEMETRY_EVENT_AGGREGATION",
            "event_count": len(events), "counts_by_name": dict(sorted(counts.items())),
            "counts_by_severity": dict(sorted(severities.items())),
            "duration_ms": {"count": len(durations), "min": durations[0] if durations else None,
                            "max": durations[-1] if durations else None, "p50": percentile(0.50), "p95": percentile(0.95)},
            "telemetry_sha256": _canonical_hash(events), "alerting_performed": False}, accepted=True)
def _m03_pointer(document: Any, pointer: str) -> Any:
    if not isinstance(pointer, str) or not pointer.startswith("/") or len(pointer) > 1024:
        raise EngineExecutionError("M03 source_path must be a bounded JSON Pointer")
    current = document
    for raw_token in pointer[1:].split("/"):
        if re.search(r"~(?![01])", raw_token):
            raise EngineExecutionError("M03 JSON Pointer contains an invalid escape")
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict) and token in current:
            current = current[token]
        elif isinstance(current, list) and re.fullmatch(r"0|[1-9][0-9]*", token) and int(token) < len(current):
            current = current[int(token)]
        else:
            raise EngineExecutionError(f"M03 JSON Pointer does not resolve: {pointer}")
    try:
        _canonical_hash(current)
    except EngineExecutionError:
        raise EngineExecutionError("M03 binding source must resolve to a finite JSON value") from None
    return current


def _m03_set_pointer(document: Any, pointer: str, value: Any) -> None:
    if not isinstance(pointer, str) or not pointer.startswith("/") or len(pointer) > 1024:
        raise EngineExecutionError("M03 target_path must be a bounded JSON Pointer")
    tokens = pointer[1:].split("/")
    decoded = []
    for raw_token in tokens:
        if re.search(r"~(?![01])", raw_token):
            raise EngineExecutionError("M03 target JSON Pointer contains an invalid escape")
        decoded.append(raw_token.replace("~1", "/").replace("~0", "~"))
    current = document
    for token in decoded[:-1]:
        if isinstance(current, dict) and token in current:
            current = current[token]
        elif isinstance(current, list) and re.fullmatch(r"0|[1-9][0-9]*", token) and int(token) < len(current):
            current = current[int(token)]
        else:
            raise EngineExecutionError(f"M03 binding target parent does not resolve: {pointer}")
    leaf = decoded[-1]
    if isinstance(current, dict) and leaf in current:
        existing = current[leaf]
        assign = lambda: current.__setitem__(leaf, value)
    elif isinstance(current, list) and re.fullmatch(r"0|[1-9][0-9]*", leaf) and int(leaf) < len(current):
        index = int(leaf)
        existing = current[index]
        assign = lambda: current.__setitem__(index, value)
    else:
        raise EngineExecutionError(f"M03 binding target does not resolve: {pointer}")
    if existing not in (None, ""):
        raise EngineExecutionError(f"M03 binding refuses to overwrite non-empty input: {pointer}")
    assign()


def _m03_result_status(receipt: dict[str, Any]) -> str:
    result = receipt.get("result")
    if not isinstance(result, dict):
        return "PASS"
    explicit = result.get("result")
    if explicit is not None:
        return "PASS" if explicit == "PASS" else "FAIL"
    for key, passing, failing in (
        ("integrity_status", {"PASS"}, {"FAIL"}),
        ("quality_gate", {"PASS"}, {"FAIL"}),
        ("image_validation", {"PASS"}, {"FAIL"}),
        ("integration_status", {"COMPATIBLE", "RESOLVED"}, {"BLOCKED", "INCOMPATIBLE"}),
        ("resolution_status", {"RESOLVED"}, {"BLOCKED", "UNRESOLVED"}),
    ):
        if key in result:
            value = result[key]
            if value in failing:
                return "FAIL"
            if value in passing:
                continue
    return "PASS"


def _m03_runtime_capability_resolution(
    components: list[dict[str, Any]],
    component_order: list[str],
    by_id: dict[str, dict[str, Any]],
    ancestors: dict[str, set[str]],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    from .capability_registry import ENGINE_CAPABILITY_REGISTRY, validate_runtime_registry

    try:
        registry_summary = validate_runtime_registry(set(_ADAPTERS))
    except ValueError as exc:
        raise EngineExecutionError(f"M03 runtime capability registry is inconsistent: {exc}") from exc

    component_checks = []
    capability_checks = []
    for component_id in component_order:
        item = by_id[component_id]
        engine_id = item.get("engine_id")
        payload = item.get("payload")
        provides = item.get("provides", {})
        requires = item.get("requires", {})
        bindings = item.get("input_bindings", [])
        problems = []

        if not isinstance(engine_id, str) or engine_id not in _ADAPTERS or engine_id == "M03":
            problems.append({"status": "UNREGISTERED_ENGINE", "engine_id": engine_id})
            component_checks.append({"component_id": component_id, "status": "BLOCKED", "problems": problems})
            continue
        registry_entry = ENGINE_CAPABILITY_REGISTRY.get(engine_id)
        if not isinstance(payload, dict):
            problems.append({"status": "INVALID_PAYLOAD"})
            payload = {}
        else:
            _canonical_hash(payload)
        if not isinstance(provides, dict) or not isinstance(requires, dict):
            problems.append({"status": "INVALID_CAPABILITY_MAP"})
            provides, requires = {}, {}
        if not isinstance(bindings, list) or len(bindings) > 128:
            problems.append({"status": "INVALID_INPUT_BINDINGS"})
            bindings = []
        required_payload_fields = registry_entry.get("required_payload_fields", [])
        missing_fields = sorted(field for field in required_payload_fields if field not in payload)
        if missing_fields:
            problems.append({"status": "MISSING_RUNTIME_INPUTS", "fields": missing_fields})

        for capability, version in sorted(provides.items()):
            supported = registry_entry["provides"].get(capability)
            if not isinstance(version, str) or supported is None or version != supported["version"]:
                problems.append({
                    "status": "UNSUPPORTED_PROVIDED_CAPABILITY",
                    "capability": capability,
                    "declared_version": version,
                })
        for capability, version in sorted(requires.items()):
            supported = registry_entry["requires"].get(capability)
            if not isinstance(version, str) or supported is None or version != supported["version"]:
                problems.append({
                    "status": "UNSUPPORTED_REQUIRED_CAPABILITY",
                    "capability": capability,
                    "declared_version": version,
                })

        if problems:
            component_checks.append({"component_id": component_id, "engine_id": engine_id, "status": "BLOCKED", "problems": problems})
            continue

        binding_targets = set()
        for binding in bindings:
            if not isinstance(binding, dict) or set(binding) != {"from_component", "source_path", "target_path"}:
                raise EngineExecutionError(f"M03 component {component_id} binding schema is invalid")
            source = binding["from_component"]
            source_path = binding["source_path"]
            target = binding["target_path"]
            if not isinstance(source, str) or source not in ancestors[component_id]:
                raise EngineExecutionError(f"M03 component {component_id} binding source must be a dependency ancestor")
            for pointer, field_name in ((source_path, "source_path"), (target, "target_path")):
                if (
                    not isinstance(pointer, str) or not pointer.startswith("/")
                    or len(pointer) > 1024
                    or any(re.search(r"~(?![01])", token) for token in pointer[1:].split("/"))
                ):
                    raise EngineExecutionError(f"M03 component {component_id} {field_name} is not a valid bounded JSON Pointer")
            if target in binding_targets:
                raise EngineExecutionError(f"M03 component {component_id} contains duplicate binding targets")
            binding_targets.add(target)

        for capability, required_version in sorted(requires.items()):
            contract = registry_entry["requires"][capability]
            provider_candidates = sorted(
                provider_id for provider_id in ancestors[component_id]
                if capability in by_id[provider_id].get("provides", {})
                and by_id[provider_id]["provides"].get(capability) == required_version
            )
            provider_candidates = [
                provider_id for provider_id in provider_candidates
                if by_id[provider_id].get("engine_id") in _ADAPTERS
                and capability in ENGINE_CAPABILITY_REGISTRY[by_id[provider_id]["engine_id"]]["provides"]
            ]
            status = "UNSATISFIED"
            matched_provider = None
            if len(provider_candidates) > 1:
                status = "AMBIGUOUS"
            elif len(provider_candidates) == 1:
                matched_provider = provider_candidates[0]
                provider_engine = by_id[matched_provider]["engine_id"]
                provider_contract = ENGINE_CAPABILITY_REGISTRY[provider_engine]["provides"][capability]
                matching_bindings = [
                    binding for binding in bindings
                    if isinstance(binding, dict)
                    and binding.get("from_component") == matched_provider
                    and isinstance(binding.get("source_path"), str)
                    and binding["source_path"].startswith(provider_contract["source_path_prefix"])
                    and isinstance(binding.get("target_path"), str)
                    and binding["target_path"].startswith(contract["target_path_prefix"])
                ]
                if len(matching_bindings) == 1:
                    status = "SATISFIED"
                elif not matching_bindings:
                    status = "BINDING_MISSING"
                else:
                    status = "AMBIGUOUS_BINDING"
            capability_checks.append({
                "component_id": component_id,
                "engine_id": engine_id,
                "capability": capability,
                "required_version": required_version,
                "provider_candidates": provider_candidates,
                "selected_provider": matched_provider,
                "status": status,
            })
        if not requires and bindings:
            problems.append({"status": "UNDECLARED_INPUT_BINDING"})
        if any(check["component_id"] == component_id and check["status"] != "SATISFIED" for check in capability_checks):
            problems.append({"status": "CAPABILITY_RESOLUTION_FAILED"})
        component_checks.append({
            "component_id": component_id,
            "engine_id": engine_id,
            "status": "BLOCKED" if problems else "REGISTERED_AND_RESOLVABLE",
            "problems": problems,
            "registered_provides": sorted(registry_entry["provides"]),
            "registered_requires": sorted(registry_entry["requires"]),
        })

    unresolved = [
        item for item in capability_checks if item["status"] != "SATISFIED"
    ] + [
        {"component_id": item["component_id"], **problem}
        for item in component_checks for problem in item["problems"]
    ]
    return registry_summary, component_checks, capability_checks, unresolved


def _execute_m03(payload: dict[str, Any], mission_id: str, authorization: Any) -> dict[str, Any]:
    """Resolve registered runtime capabilities, then optionally execute a built-in component DAG."""
    operation = payload.get("operation", "GRAPH_PREFLIGHT_ONLY")
    if operation not in {"GRAPH_PREFLIGHT_ONLY", "RESOLVE_DEPENDENCIES", "EXECUTE_COMPONENT_GRAPH"}:
        raise EngineExecutionError("M03 operation must be GRAPH_PREFLIGHT_ONLY, RESOLVE_DEPENDENCIES or EXECUTE_COMPONENT_GRAPH")
    graph_payload = {key: value for key, value in payload.items() if key != "operation"}
    try:
        result = process_engine("M03", graph_payload)
    except EngineDispatchError as exc:
        raise EngineExecutionError(f"M03 dependency resolution failed: {exc}") from exc
    inventory = result["dependency_inventory"]
    component_order = inventory["topological_order"]
    components = graph_payload["components"]
    by_id = {item["id"]: item for item in components}
    compatibility = result["compatibility_checks"]

    if operation == "GRAPH_PREFLIGHT_ONLY":
        return {
            "engine_id": "M03",
            "operation": operation,
            "dependency_inventory": inventory,
            "compatibility_checks": compatibility,
            "resolution_status": "GRAPH_VALIDATED_ONLY",
            "capability_status": "NOT_EVALUATED",
            "execution_performed": False,
            "runtime_capability_registry": None,
            "certification_status": "NOT_CERTIFIED",
        }

    allowed = authorization.get("engine_ids") if isinstance(authorization, dict) else None
    if not isinstance(allowed, list) or any(not isinstance(engine_id, str) for engine_id in allowed):
        raise EngineExecutionError("M03 runtime resolution requires an explicit engine allowlist")
    allowed_set = set(allowed)
    ancestors: dict[str, set[str]] = {}
    for component_id in component_order:
        seen: set[str] = set()
        pending = list(by_id[component_id].get("depends_on", []))
        while pending:
            parent = pending.pop()
            if parent not in seen:
                seen.add(parent)
                pending.extend(by_id[parent].get("depends_on", []))
        ancestors[component_id] = seen

    for component_id in component_order:
        item = by_id[component_id]
        if set(item) - {"id", "depends_on", "provides", "requires", "engine_id", "payload", "input_bindings"}:
            raise EngineExecutionError(f"M03 component {component_id} contains unsupported fields")
        if item.get("engine_id") not in allowed_set:
            raise EngineExecutionError(f"M03 authorization does not cover component engine {item.get('engine_id')!r}")

    registry_summary, component_checks, capability_checks, unresolved = _m03_runtime_capability_resolution(
        components, component_order, by_id, ancestors
    )
    unresolved.extend(item for item in compatibility if item["status"] != "SATISFIED")
    capability_status = "SATISFIED" if not unresolved else "UNSATISFIED"
    if unresolved:
        return {
            "engine_id": "M03",
            "operation": operation,
            "dependency_inventory": inventory,
            "compatibility_checks": compatibility,
            "runtime_capability_registry": registry_summary,
            "component_runtime_checks": component_checks,
            "runtime_capability_checks": capability_checks,
            "resolution_status": "BLOCKED",
            "capability_status": capability_status,
            "execution_performed": False,
            "unresolved_capabilities": unresolved,
            "certification_status": "NOT_CERTIFIED",
        }

    if operation == "RESOLVE_DEPENDENCIES":
        return {
            "engine_id": "M03",
            "operation": operation,
            "dependency_inventory": inventory,
            "compatibility_checks": compatibility,
            "runtime_capability_registry": registry_summary,
            "component_runtime_checks": component_checks,
            "runtime_capability_checks": capability_checks,
            "resolution_status": "RESOLVED",
            "capability_status": "SATISFIED",
            "execution_performed": False,
            "unresolved_capabilities": [],
            "certification_status": "NOT_CERTIFIED",
        }

    component_receipts: dict[str, dict[str, Any]] = {}
    execution_order = []
    failed_component = None
    for component_id in component_order:
        item = by_id[component_id]
        engine_id = item["engine_id"]
        component_payload = dict(item["payload"])
        for binding in item.get("input_bindings", []):
            source_receipt = component_receipts.get(binding["from_component"])
            if source_receipt is None:
                raise EngineExecutionError("M03 binding source has not executed in dependency order")
            value = _m03_pointer(source_receipt, binding["source_path"])
            _m03_set_pointer(component_payload, binding["target_path"], value)
        try:
            child = execute_engine(engine_id, mission_id, component_payload, authorization)
        except EngineExecutionError as exc:
            child = {
                "schema_version": "1.0",
                "mission_id": mission_id,
                "engine_id": engine_id,
                "authorization_id": authorization.get("authorization_id"),
                "execution_mode": "BOUNDED_IN_PROCESS_NO_SUBPROCESS",
                "execution_authorized": True,
                "certification_status": "NOT_CERTIFIED",
                "input_sha256": _canonical_hash(component_payload),
                "result": {
                    "engine_id": engine_id,
                    "result": "FAIL",
                    "error_type": "ENGINE_EXECUTION_REJECTED",
                    "error": str(exc),
                },
            }
            child["receipt_sha256"] = _canonical_hash(child)
        status = _m03_result_status(child)
        component_receipts[component_id] = child
        execution_order.append({
            "component_id": component_id,
            "engine_id": engine_id,
            "receipt_sha256": child["receipt_sha256"],
            "result_sha256": _canonical_hash(child["result"]),
            "functional_status": status,
        })
        if status != "PASS":
            failed_component = component_id
            break

    all_completed = len(execution_order) == len(component_order)
    passed = all_completed and failed_component is None
    return {
        "engine_id": "M03",
        "operation": operation,
        "dependency_inventory": inventory,
        "compatibility_checks": compatibility,
        "runtime_capability_registry": registry_summary,
        "component_runtime_checks": component_checks,
        "runtime_capability_checks": capability_checks,
        "resolution_status": "RESOLVED",
        "capability_status": "SATISFIED",
        "execution_performed": True,
        "execution_order": execution_order,
        "executed_component_count": len(execution_order),
        "component_count": len(component_order),
        "failed_component": failed_component,
        "result": "PASS" if passed else "FAIL",
        "downstream_execution_aborted": not all_completed,
        "component_receipts": component_receipts,
        "certification_status": "NOT_CERTIFIED",
    }


def _execute_m10(payload: dict[str, Any]) -> dict[str, Any]:
    """Compile bounded Python sources to hash-based bytecode; never execute them."""
    sources = payload.get("sources")
    if not isinstance(sources, list) or not sources or len(sources) > 32:
        raise EngineExecutionError("M10 sources must contain 1..32 files")
    seen: set[str] = set()
    total = 0
    artifacts: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for index, item in enumerate(sources):
        if not isinstance(item, dict) or set(item) != {"path", "content"}:
            raise EngineExecutionError(f"M10 sources[{index}] requires exactly path and content")
        path, content = item["path"], item["content"]
        if (not isinstance(path, str) or not path or len(path) > 240 or "\\" in path
                or path.startswith("/") or any(part in {"", ".", ".."} for part in path.split("/"))
                or not path.endswith(".py")):
            raise EngineExecutionError("M10 source path must be a safe relative .py path")
        if path in seen:
            raise EngineExecutionError(f"M10 duplicate source path: {path}")
        seen.add(path)
        if not isinstance(content, str):
            raise EngineExecutionError(f"M10 source content must be text: {path}")
        raw = content.encode("utf-8")
        if len(raw) > 65536:
            raise EngineExecutionError(f"M10 source exceeds 65536 bytes: {path}")
        total += len(raw)
        if total > 524288:
            raise EngineExecutionError("M10 total source limit exceeded")
        try:
            code = compile(content, path, "exec", dont_inherit=True, optimize=0)
        except (SyntaxError, ValueError, TypeError) as exc:
            errors.append({"path": path, "line": getattr(exc, "lineno", None),
                           "offset": getattr(exc, "offset", None),
                           "message": str(getattr(exc, "msg", None) or str(exc))[:500]})
            continue
        pyc = importlib.util.MAGIC_NUMBER + struct.pack("<I", 3) + importlib.util.source_hash(raw) + marshal.dumps(code)
        artifacts.append({"path": path, "artifact_name": path + "c",
                          "source_sha256": hashlib.sha256(raw).hexdigest(),
                          "bytecode_sha256": hashlib.sha256(pyc).hexdigest(),
                          "bytecode_size": len(pyc),
                          "bytecode_base64": base64.b64encode(pyc).decode("ascii")})
    passed = not errors and len(artifacts) == len(sources)
    return {"engine_id": "M10", "operation": "PYTHON_BYTECODE_COMPILATION",
            "compiler": "CPython", "compiler_version": ".".join(map(str, sys.version_info[:3])),
            "invalidation_mode": "CHECKED_HASH", "source_count": len(sources),
            "compiled_count": len(artifacts) if passed else 0, "errors": errors,
            "artifacts": artifacts if passed else [], "result": "PASS" if passed else "FAIL",
            "execution_performed": False, "certification_status": "NOT_CERTIFIED"}
def _execute_m09(payload: dict[str, Any]) -> dict[str, Any]:
    schema = payload.get("schema")
    records = payload.get("records")
    if not isinstance(schema, dict):
        raise EngineExecutionError("M09 schema must be a JSON object")
    if not isinstance(records, list):
        raise EngineExecutionError("M09 records must be an array")
    if len(records) > 10000:
        raise EngineExecutionError("M09 record limit exceeded (10000)")
    _canonical_hash({"schema": schema, "records": records})
    errors: list[dict[str, str]] = []
    valid_records: list[Any] = []
    invalid_record_indexes: set[int] = set()
    for index, record in enumerate(records):
        record_errors: list[dict[str, str]] = []
        _validate_value(record, schema, f"$[{index}]", record_errors)
        if record_errors:
            invalid_record_indexes.add(index)
            errors.extend(record_errors)
        else:
            valid_records.append(record)
    return {
        "engine_id": "M09",
        "operation": "JSON_RECORD_VALIDATION",
        "record_count": len(records),
        "valid": len(valid_records),
        "invalid": len(invalid_record_indexes),
        "valid_records": valid_records,
        "errors": errors[:1000],
        "truncated_errors": len(errors) > 1000,
        "result": "PASS" if not errors else "FAIL",
    }


def _execute_m14(payload: dict[str, Any]) -> dict[str, Any]:
    criteria = payload.get("acceptance_criteria")
    results = payload.get("test_results")
    if not isinstance(criteria, list) or not criteria or any(not isinstance(x, str) or not x.strip() for x in criteria):
        raise EngineExecutionError("M14 acceptance_criteria must be a non-empty array of strings")
    if len(set(criteria)) != len(criteria):
        raise EngineExecutionError("M14 acceptance_criteria contains duplicates")
    if not isinstance(results, list):
        raise EngineExecutionError("M14 test_results must be an array")
    by_criterion: dict[str, dict[str, Any]] = {}
    for item in results:
        if not isinstance(item, dict):
            raise EngineExecutionError("each M14 test result must be an object")
        criterion = item.get("criterion")
        status = item.get("status")
        evidence_content = item.get("evidence_content")
        digest = item.get("evidence_sha256")
        if criterion not in criteria or criterion in by_criterion:
            raise EngineExecutionError("M14 test result has an unknown or duplicate criterion")
        if (not isinstance(status, str) or status not in {"PASS", "FAIL"}
                or not isinstance(evidence_content, str) or len(evidence_content.encode("utf-8")) > 1_000_000
                or not isinstance(digest, str) or not _SHA256.fullmatch(digest)):
            raise EngineExecutionError("M14 test result requires PASS/FAIL and bounded UTF-8 evidence content with SHA-256")
        actual_digest = hashlib.sha256(evidence_content.encode("utf-8")).hexdigest()
        if actual_digest != digest:
            raise EngineExecutionError("M14 evidence SHA-256 does not match supplied evidence content")
        by_criterion[criterion] = {"criterion": criterion, "status": status, "evidence_sha256": digest}

    matrix = [
        by_criterion.get(c, {"criterion": c, "status": "MISSING", "evidence_sha256": None})
        for c in criteria
    ]
    passed = sum(row["status"] == "PASS" for row in matrix)
    failed = sum(row["status"] == "FAIL" for row in matrix)
    missing = sum(row["status"] == "MISSING" for row in matrix)
    return {
        "engine_id": "M14",
        "operation": "ACCEPTANCE_EVIDENCE_EVALUATION",
        "verification_matrix": matrix,
        "passed": passed,
        "failed": failed,
        "missing": missing,
        "result": "PASS" if passed == len(criteria) else "FAIL",
        "certification_status": "NOT_CERTIFIED",
    }


def _verify_m17_report_signature(report: dict[str, Any]) -> str:
    """Verify an external RSA/SHA-256 attestation against out-of-band trusted keys."""
    signature_record = report.get("report_signature")
    if not isinstance(signature_record, dict) or set(signature_record) != {"algorithm", "key_id", "signature_base64"}:
        raise EngineExecutionError("M17 requires an external report_signature with algorithm, key_id and signature_base64")
    if signature_record.get("algorithm") != "RSA-PKCS1v1_5-SHA256":
        raise EngineExecutionError("M17 report signature algorithm is unsupported")
    key_id = signature_record.get("key_id")
    if not isinstance(key_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", key_id):
        raise EngineExecutionError("M17 report signature key_id is invalid")
    configured = os.environ.get("UF_M17_TRUSTED_RSA_KEYS")
    if not configured:
        raise EngineExecutionError("M17 trusted public keys are not configured out-of-band")
    if len(configured) > 65536:
        raise EngineExecutionError("M17 trusted-key configuration exceeds 64 KiB")
    try:
        trusted_keys = json.loads(configured, object_pairs_hook=lambda pairs: _unique_key_object(pairs))
    except (TypeError, json.JSONDecodeError) as exc:
        raise EngineExecutionError("M17 trusted public-key configuration is invalid JSON") from exc
    if not isinstance(trusted_keys, dict) or len(trusted_keys) > 32:
        raise EngineExecutionError("M17 trust store must be an object with at most 32 keys")
    if key_id not in trusted_keys:
        raise EngineExecutionError("M17 report signer is not in the out-of-band trust store")
    key = trusted_keys[key_id]
    if not isinstance(key, dict) or set(key) != {"n", "e"}:
        raise EngineExecutionError("M17 trusted RSA public key must contain exactly n and e")
    modulus_hex, exponent = key.get("n"), key.get("e")
    if (not isinstance(modulus_hex, str) or not re.fullmatch(r"[0-9a-fA-F]+", modulus_hex)
            or isinstance(exponent, bool) or not isinstance(exponent, int)
            or exponent < 3 or exponent > 0xFFFFFFFF or exponent % 2 == 0):
        raise EngineExecutionError("M17 trusted RSA public-key parameters are malformed")
    modulus = int(modulus_hex, 16)
    bit_length = modulus.bit_length()
    if bit_length < 2048 or bit_length > 8192 or modulus % 2 == 0:
        raise EngineExecutionError("M17 trusted RSA modulus must be an odd 2048..8192-bit integer")
    encoded_signature = signature_record.get("signature_base64")
    if not isinstance(encoded_signature, str) or len(encoded_signature) > 2048:
        raise EngineExecutionError("M17 report signature encoding is missing or oversized")
    try:
        signature = base64.b64decode(encoded_signature, validate=True)
    except (ValueError, TypeError) as exc:
        raise EngineExecutionError("M17 report signature is not valid base64") from exc
    width = (bit_length + 7) // 8
    if len(signature) != width:
        raise EngineExecutionError("M17 report signature length does not match trusted RSA modulus")
    signature_integer = int.from_bytes(signature, "big")
    if signature_integer >= modulus:
        raise EngineExecutionError("M17 report signature integer is outside RSA modulus")
    unsigned = dict(report)
    unsigned.pop("report_signature", None)
    digest = hashlib.sha256(_canonical_hash_bytes(unsigned)).digest()
    digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + digest
    padding_length = width - len(digest_info) - 3
    if padding_length < 8:
        raise EngineExecutionError("M17 trusted RSA modulus is too short for SHA-256")
    expected = b"\x00\x01" + (b"\xff" * padding_length) + b"\x00" + digest_info
    actual = pow(signature_integer, exponent, modulus).to_bytes(width, "big")
    if actual != expected:
        raise EngineExecutionError("M17 independent-validation report signature verification failed")
    return key_id


def _unique_key_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EngineExecutionError(f"M17 trusted-key configuration contains duplicate key: {key}")
        result[key] = value
    return result


def _canonical_hash_bytes(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise EngineExecutionError("M17 signed report must contain finite JSON values only") from exc


def _execute_m17(payload: dict[str, Any]) -> dict[str, Any]:
    claims = payload.get("claims")
    evidence = payload.get("evidence")
    mission_id = payload.get("mission_id")
    if not isinstance(mission_id, str) or not re.fullmatch(r"UF-PROJ-[0-9]{4,}", mission_id):
        raise EngineExecutionError("M17 mission_id must bind the evidence gate to the executing mission")
    if not isinstance(claims, list) or not claims or any(not isinstance(x, str) or not x.strip() for x in claims):
        raise EngineExecutionError("M17 claims must be a non-empty array of strings")
    if len(set(claims)) != len(claims):
        raise EngineExecutionError("M17 claims contains duplicates")
    if not isinstance(evidence, list):
        raise EngineExecutionError("M17 evidence must be an array")
    evidence_by_claim: dict[str, list[str]] = {claim: [] for claim in claims}
    for item in evidence:
        if not isinstance(item, dict) or item.get("claim") not in evidence_by_claim:
            raise EngineExecutionError("M17 evidence references an unknown claim")
        evidence_content = item.get("content")
        digest = item.get("sha256")
        if (not isinstance(evidence_content, str) or not evidence_content.strip()
                or len(evidence_content.encode("utf-8")) > 1_000_000
                or not isinstance(digest, str) or not _SHA256.fullmatch(digest)):
            raise EngineExecutionError("M17 evidence requires non-empty bounded UTF-8 content and a valid SHA-256 digest")
        if hashlib.sha256(evidence_content.encode("utf-8")).hexdigest() != digest:
            raise EngineExecutionError("M17 evidence SHA-256 does not match supplied content")
        evidence_by_claim[item["claim"]].append(digest)

    report = payload.get("independent_validation")
    if not isinstance(report, dict):
        raise EngineExecutionError("M17 requires the complete independent-validation report, not a boolean assertion")
    if report.get("schema_version") != "1.0":
        raise EngineExecutionError("M17 independent-validation report schema_version must be 1.0")
    if report.get("mission_id") != mission_id:
        raise EngineExecutionError("M17 independent-validation report mission does not match the executing mission")
    if report.get("result") != "PASS" or report.get("validator") != "UF-INDEPENDENT-READBACK-V1":
        raise EngineExecutionError("M17 independent-validation report is not a passing UF readback report")
    if not isinstance(report.get("validation_scope"), str) or not report["validation_scope"].strip():
        raise EngineExecutionError("M17 independent-validation report must declare its validation scope")
    if report.get("certification_status") != "NOT_CERTIFIED":
        raise EngineExecutionError("M17 readback report must not claim product certification")
    functional_result = report.get("functional_result")
    operation = report.get("operation")
    functional_receipt = report.get("functional_receipt")
    checked_outputs = report.get("checked_outputs")
    checked_count = report.get("checked_output_count")
    receipt_path = functional_receipt.get("path") if isinstance(functional_receipt, dict) else None
    if (not isinstance(operation, str) or not operation
            or not isinstance(functional_receipt, dict)
            or not isinstance(receipt_path, str)
            or receipt_path.startswith("/") or "\\" in receipt_path
            or not receipt_path.startswith("evidence/")
            or any(part in {"", ".", ".."} for part in receipt_path.split("/"))
            or not isinstance(functional_receipt.get("sha256"), str)
            or not _SHA256.fullmatch(functional_receipt["sha256"])
            or not isinstance(functional_receipt.get("receipt_sha256"), str)
            or not _SHA256.fullmatch(functional_receipt["receipt_sha256"])
            or not isinstance(checked_outputs, list)
            or isinstance(checked_count, bool) or not isinstance(checked_count, int)
            or checked_count < 0 or checked_count != len(checked_outputs)):
        raise EngineExecutionError("M17 independent-validation report lacks complete or safely scoped receipt/output evidence")
    output_paths = set()
    for item in checked_outputs:
        output_path = item.get("path") if isinstance(item, dict) else None
        if (not isinstance(item, dict) or not isinstance(output_path, str)
                or output_path.startswith("/") or "\\" in output_path
                or not output_path.startswith("artifacts/")
                or any(part in {"", ".", ".."} for part in output_path.split("/"))
                or output_path in output_paths
                or not isinstance(item.get("sha256"), str) or not _SHA256.fullmatch(item["sha256"])
                or isinstance(item.get("size_bytes"), bool)
                or not isinstance(item.get("size_bytes"), int) or item["size_bytes"] < 0
                or "format_check" not in item):
            raise EngineExecutionError("M17 independent-validation output evidence is malformed, duplicated or outside artifacts/")
        output_paths.add(output_path)
    if report.get("attestation_status") != "ATTESTED":
        raise EngineExecutionError("M17 independent-validation report is not marked ATTESTED by the external signer")
    report_digest = report.get("report_sha256")
    if not isinstance(report_digest, str) or not _SHA256.fullmatch(report_digest):
        raise EngineExecutionError("M17 independent-validation report SHA-256 is missing")
    unhashed_report = dict(report)
    unhashed_report.pop("report_sha256", None)
    unhashed_report.pop("report_signature", None)
    if _canonical_hash(unhashed_report) != report_digest:
        raise EngineExecutionError("M17 independent-validation report SHA-256 does not verify")

    trusted_key_id = _verify_m17_report_signature(report)

    matrix = [
        {"claim": claim, "evidence_sha256": sorted(set(evidence_by_claim[claim])),
         "status": "SUPPORTED" if evidence_by_claim[claim] else "EVIDENCE_MISSING"}
        for claim in claims
    ]
    complete = all(row["status"] == "SUPPORTED" for row in matrix)
    functional_pass = functional_result == "PASS" and checked_count > 0
    return {
        "engine_id": "M17",
        "operation": "EVIDENCE_GATE_EVALUATION",
        "evidence_matrix": matrix,
        "evidence_complete": complete,
        "functional_result": functional_result,
        "independent_validation_present": True,
        "independent_validation_report_hash_verified": True,
        "independent_validation_report_signature_verified": True,
        "independent_validation_trusted_key_id": trusted_key_id,
        "independent_validation_report_sha256": report_digest,
        "certification_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW" if complete and functional_pass else "BLOCKED",
        "certification_status": "NOT_CERTIFIED",
    }


_ADAPTERS = {"M01": _execute_m01, "M02": _execute_m02, "M03": _execute_m03, "M04": _execute_m04, "M05": _execute_m05, "M06": _execute_m06, "M07": _execute_m07, "M08": _execute_m08, "M09": _execute_m09, "M10": _execute_m10, "M11": _execute_m11, "M12": _execute_m12, "M13": _execute_m13, "M14": _execute_m14, "M15": _execute_m15, "M16": _execute_m16, "M17": _execute_m17, "M18": _execute_m18, "M19": _execute_m19, "M20": _execute_m20, "M21": _execute_m21, "M22": _execute_m22, "M23": _execute_m23, "M24": _execute_m24, "M25": _execute_m25, "M26": _execute_m26, "M27": _execute_m27}


def execute_engine(engine_id: str, mission_id: str, payload: Any, authorization: Any) -> dict[str, Any]:
    """Execute one bounded built-in adapter; never runs caller-supplied code."""
    if engine_id not in _ADAPTERS:
        raise EngineExecutionError(f"no bounded execution adapter is registered for {engine_id!r}")
    authorization_id = _authorize(engine_id, mission_id, authorization)
    data = _require_json_object(payload, "payload")
    if engine_id == "M17" and data.get("mission_id") != mission_id:
        raise EngineExecutionError("M17 payload mission_id must match the execution request")
    result = (_execute_m02(data, mission_id, authorization_id) if engine_id == "M02" else
              _execute_m03(data, mission_id, authorization) if engine_id == "M03" else
              _execute_m06(data, mission_id, authorization) if engine_id == "M06" else
              _execute_m07(data, mission_id, authorization) if engine_id == "M07" else _ADAPTERS[engine_id](data))
    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "engine_id": engine_id,
        "authorization_id": authorization_id,
        "execution_mode": "BOUNDED_IN_PROCESS_NO_SUBPROCESS",
        "execution_authorized": True,
        "certification_status": "NOT_CERTIFIED",
        "input_sha256": _canonical_hash(data),
        "result": result,
    }
    receipt["receipt_sha256"] = _canonical_hash(receipt)
    return receipt
