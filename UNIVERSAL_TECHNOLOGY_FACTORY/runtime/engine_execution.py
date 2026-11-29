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


_ADAPTERS = {"M03": _execute_m03, "M09": _execute_m09, "M10": _execute_m10, "M14": _execute_m14, "M17": _execute_m17}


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
