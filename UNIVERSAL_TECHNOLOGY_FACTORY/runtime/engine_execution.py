"""Bounded, in-process execution adapters for selected UF engines.

This layer performs real data validation and evidence evaluation. It never
launches commands, loads project code, accesses the network, installs packages,
or certifies products. Every call requires a mission-scoped authorization.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import marshal
import re
import struct
import sys
import io
import zipfile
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
        if (not isinstance(path, str) or not path or path.startswith("/") or "\\\\" in path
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
        return {"engine_id": "M04", "operation": "SOFTWARE_SOURCE_BUNDLE_BUILD", "result": "FAIL",
                "compile_diagnostics": compile_result["errors"], "artifacts": [], "build_completed": False}
    manifest = [{"path": x["path"], "size": len(x["content"].encode("utf-8")),
                 "sha256": hashlib.sha256(x["content"].encode("utf-8")).hexdigest()} for x in sorted(normalized, key=lambda x: x["path"])]
    return {"engine_id": "M04", "operation": "SOFTWARE_SOURCE_BUNDLE_BUILD", "result": "PASS",
            "file_count": len(manifest), "manifest": manifest, "manifest_sha256": _canonical_hash(manifest),
            "python_compile_count": len(python_sources), "compile_diagnostics": [],
            "build_completed": True, "product_tests_executed": False}

def _execute_m06(payload: dict[str, Any]) -> dict[str, Any]:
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
        if not isinstance(name, str) or not name or name in names or not isinstance(encoded, str) or not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise EngineExecutionError("M06 artifact metadata is invalid or duplicated")
        names.add(name)
        try: raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc: raise EngineExecutionError(f"M06 invalid base64 for {name}") from exc
        total += len(raw)
        if total > 100_000_000: raise EngineExecutionError("M06 model artifact payload exceeds 100 MB")
        actual = hashlib.sha256(raw).hexdigest()
        if actual != digest: raise EngineExecutionError(f"M06 SHA-256 mismatch for {name}")
        checked.append({"name": name, "size": len(raw), "sha256": actual})
    return {"engine_id": "M06", "operation": "MODEL_ARTIFACT_INTEGRITY_VALIDATION",
            "model_config_sha256": _canonical_hash(config), "artifact_count": len(checked),
            "total_bytes": total, "artifacts": checked, "manifest_sha256": _canonical_hash(checked),
            "integrity_status": "PASS", "training_performed": False, "model_quality_validated": False}

def _execute_m08(payload: dict[str, Any]) -> dict[str, Any]:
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
        if (not isinstance(path, str) or not path or path.startswith("/") or "\\\\" in path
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
def _execute_m01(payload: dict[str, Any]) -> dict[str, Any]:
    from .engine_processors import process_engine
    try:
        result = process_engine("M01", payload)
    except EngineDispatchError as exc:
        raise EngineExecutionError(str(exc)) from exc
    text = result["normalized_request"]
    words = re.findall(r"[\\w]+(?:['’-][\\w]+)*", text.casefold(), flags=re.UNICODE)
    return {"engine_id": "M01", "operation": "NORMALIZE_AND_ANALYZE_REQUEST",
            **result, "token_count": len(words), "unique_token_count": len(set(words)),
            "normalized_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "analysis_status": "COMPLETED", "intent_inferred": False}

def _execute_m02(payload: dict[str, Any]) -> dict[str, Any]:
    from .engine_processors import process_engine
    try:
        result = process_engine("M02", payload)
    except EngineDispatchError as exc:
        raise EngineExecutionError(str(exc)) from exc
    steps = result["work_breakdown"]["steps"]
    gates = result["work_breakdown"]["acceptance_gates"]
    return {"engine_id": "M02", "operation": "DECOMPOSE_OBJECTIVE_AND_GATE_CONSTRAINTS",
            "architecture_outline": result["architecture_outline"],
            "work_breakdown": result["work_breakdown"],
            "step_count": len(steps), "gate_count": len(gates),
            "plan_sha256": _canonical_hash({"steps": steps, "gates": gates}),
            "execution_authorized": False}

def _execute_m07(payload: dict[str, Any]) -> dict[str, Any]:
    requested = payload.get("requested_tools")
    allowlist = payload.get("allowlist", [])
    denied = payload.get("denied_tools", [])
    if not isinstance(requested, list) or not requested or any(not isinstance(x, str) or not x.strip() for x in requested):
        raise EngineExecutionError("M07 requested_tools must be a non-empty array of tool names")
    if not isinstance(allowlist, list) or any(not isinstance(x, str) or not x.strip() for x in allowlist):
        raise EngineExecutionError("M07 allowlist must be an array of tool names")
    if not isinstance(denied, list) or any(not isinstance(x, str) or not x.strip() for x in denied):
        raise EngineExecutionError("M07 denied_tools must be an array of tool names")
    if len(set(requested)) != len(requested) or len(set(allowlist)) != len(allowlist) or len(set(denied)) != len(denied):
        raise EngineExecutionError("M07 tool lists must not contain duplicates")
    if set(allowlist) & set(denied):
        raise EngineExecutionError("M07 tool cannot be both allowed and denied")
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
    return {"engine_id": "M11", "operation": "INTERFACE_CONTRACT_INTEGRATION_CHECK",
            "component_count": len(contracts), "interface_checks": results,
            "satisfied": sum(x["status"] == "SATISFIED" for x in results),
            "unsatisfied": sum(x["status"] == "UNSATISFIED" for x in results),
            "integration_status": "COMPATIBLE" if all(x["status"] == "SATISFIED" for x in results) else "BLOCKED"}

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
    return {"engine_id": "M12", "operation": "READ_ONLY_LOG_TRIAGE",
            "observed_failure": failure, "findings": findings[:200],
            "finding_count": len(findings), "candidate_categories": categories,
            "root_cause_status": "UNCONFIRMED", "repair_applied": False,
            "log_sha256": hashlib.sha256("\\n".join(logs).encode("utf-8")).hexdigest()}

def _execute_m13(payload: dict[str, Any]) -> dict[str, Any]:
    baseline = payload.get("baseline_metrics")
    candidate = payload.get("candidate_metrics")
    budget = payload.get("max_regression_percent", 0.0)
    if not isinstance(baseline, dict) or not baseline or not isinstance(candidate, dict) or not candidate:
        raise EngineExecutionError("M13 baseline_metrics and candidate_metrics must be non-empty objects")
    if set(baseline) != set(candidate) or any(not isinstance(k, str) or not k for k in baseline):
        raise EngineExecutionError("M13 metric keys must match exactly")
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not 0 <= budget <= 100:
        raise EngineExecutionError("M13 max_regression_percent must be between 0 and 100")
    metrics = []
    for key in sorted(baseline):
        old, new = baseline[key], candidate[key]
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not __import__("math").isfinite(x) or x < 0 for x in (old, new)):
            raise EngineExecutionError(f"M13 metric {key} must contain finite non-negative numbers")
        change = 0.0 if old == 0 and new == 0 else (None if old == 0 else ((new - old) / old) * 100.0)
        metrics.append({"metric": key, "baseline": old, "candidate": new, "change_percent": change,
                        "status": "UNCOMPARABLE_ZERO_BASELINE" if change is None else ("REGRESSION" if change > budget else "WITHIN_BUDGET")})
    regressions = [x for x in metrics if x["status"] == "REGRESSION"]
    incomparable = [x for x in metrics if x["change_percent"] is None]
    return {"engine_id": "M13", "operation": "METRIC_REGRESSION_COMPARISON",
            "metrics": metrics, "regression_budget_percent": budget,
            "regression_count": len(regressions), "incomparable_count": len(incomparable),
            "result": "FAIL" if regressions else ("INCOMPLETE" if incomparable else "PASS"),
            "optimization_applied": False}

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
    return {"engine_id": "M15", "operation": "HEURISTIC_ASSET_THREAT_SCREEN",
            "threat_register": register, "trust_boundaries": boundaries,
            "asset_count": len(assets), "candidate_threat_count": sum(len(x["candidate_threats"]) for x in register),
            "security_review_required": True, "risk_acceptance_performed": False}

def _execute_m18(payload: dict[str, Any]) -> dict[str, Any]:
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
    return {"engine_id": "M18", "operation": "TELEMETRY_EVENT_AGGREGATION",
            "event_count": len(events), "counts_by_name": dict(sorted(counts.items())),
            "counts_by_severity": dict(sorted(severities.items())),
            "duration_ms": {"count": len(durations), "min": durations[0] if durations else None,
                            "max": durations[-1] if durations else None, "p50": percentile(0.50), "p95": percentile(0.95)},
            "telemetry_sha256": _canonical_hash(events), "alerting_performed": False}
def _execute_m03(payload: dict[str, Any]) -> dict[str, Any]:
    """Resolve a dependency graph and return a deterministic topological order."""
    try:
        result = process_engine("M03", payload)
    except EngineDispatchError as exc:
        raise EngineExecutionError(f"M03 dependency resolution failed: {exc}") from exc
    inventory = result["dependency_inventory"]
    return {"engine_id": "M03", "operation": "DEPENDENCY_GRAPH_RESOLUTION",
            "dependency_inventory": inventory,
            "compatibility_checks": result["compatibility_checks"],
            "resolution_status": "RESOLVED", "execution_performed": True,
            "certification_status": "NOT_CERTIFIED"}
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
    for index, record in enumerate(records):
        _validate_value(record, schema, f"$[{index}]", errors)
    return {
        "engine_id": "M09",
        "operation": "JSON_RECORD_VALIDATION",
        "record_count": len(records),
        "valid": len(records) - len({e['path'].split(']')[0] for e in errors}),
        "invalid": len({e['path'].split(']')[0] for e in errors}),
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


def _execute_m17(payload: dict[str, Any]) -> dict[str, Any]:
    claims = payload.get("claims")
    evidence = payload.get("evidence")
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
        if (not isinstance(evidence_content, str) or len(evidence_content.encode("utf-8")) > 1_000_000
                or not isinstance(digest, str) or not _SHA256.fullmatch(digest)):
            raise EngineExecutionError("M17 evidence requires bounded UTF-8 content and a valid SHA-256 digest")
        if hashlib.sha256(evidence_content.encode("utf-8")).hexdigest() != digest:
            raise EngineExecutionError("M17 evidence SHA-256 does not match supplied content")
        evidence_by_claim[item["claim"]].append(digest)

    matrix = [
        {"claim": claim, "evidence_sha256": sorted(set(evidence_by_claim[claim])),
         "status": "SUPPORTED" if evidence_by_claim[claim] else "EVIDENCE_MISSING"}
        for claim in claims
    ]
    complete = all(row["status"] == "SUPPORTED" for row in matrix)
    independent = payload.get("independent_validation") is True
    return {
        "engine_id": "M17",
        "operation": "EVIDENCE_GATE_EVALUATION",
        "evidence_matrix": matrix,
        "evidence_complete": complete,
        "independent_validation_present": independent,
        "certification_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW" if complete and independent else "BLOCKED",
        "certification_status": "NOT_CERTIFIED",
    }


_ADAPTERS = {"M01": _execute_m01, "M02": _execute_m02, "M03": _execute_m03, "M04": _execute_m04, "M06": _execute_m06, "M07": _execute_m07, "M08": _execute_m08, "M09": _execute_m09, "M10": _execute_m10, "M11": _execute_m11, "M12": _execute_m12, "M13": _execute_m13, "M14": _execute_m14, "M15": _execute_m15, "M16": _execute_m16, "M17": _execute_m17, "M18": _execute_m18, "M24": _execute_m24}


def execute_engine(engine_id: str, mission_id: str, payload: Any, authorization: Any) -> dict[str, Any]:
    """Execute one bounded built-in adapter; never runs caller-supplied code."""
    if engine_id not in _ADAPTERS:
        raise EngineExecutionError(f"no bounded execution adapter is registered for {engine_id!r}")
    authorization_id = _authorize(engine_id, mission_id, authorization)
    data = _require_json_object(payload, "payload")
    result = _ADAPTERS[engine_id](data)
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
