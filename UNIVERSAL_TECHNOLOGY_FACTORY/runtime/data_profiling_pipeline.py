"""F06 data quality profiling and reproducible dataset package generation."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import os
import statistics
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class DataProfilingError(ValueError):
    """Raised when a dataset cannot pass the profile/quality gates."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DataProfilingError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise DataProfilingError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise DataProfilingError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-data-profile-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "unsupported"


def _profile(records: list[dict[str, Any]]) -> dict[str, Any]:
    fields = sorted({key for record in records for key in record})
    if len(fields) > 256:
        raise DataProfilingError("dataset has more than 256 distinct fields")
    duplicate_hashes = Counter(hashlib.sha256(_canonical(record)).hexdigest() for record in records)
    duplicate_records = sum(count - 1 for count in duplicate_hashes.values() if count > 1)
    columns = []
    candidate_keys = []
    for field in fields:
        present = [record[field] for record in records if field in record]
        non_null = [value for value in present if value is not None]
        types = Counter(_type_name(value) for value in present)
        canonical_values = Counter(_canonical(value) for value in non_null)
        unique_non_null = len(canonical_values)
        is_candidate_key = bool(records) and len(present) == len(records) and len(non_null) == len(records) and unique_non_null == len(records)
        if is_candidate_key:
            candidate_keys.append(field)
        numeric = [value for value in non_null if isinstance(value, (int, float)) and not isinstance(value, bool)]
        numeric_profile = None
        if numeric and all(math.isfinite(float(value)) for value in numeric):
            numeric_profile = {
                "min": min(numeric),
                "max": max(numeric),
                "mean": round(statistics.fmean(numeric), 12),
            }
        frequent = []
        for value_bytes, count in sorted(canonical_values.items(), key=lambda pair: (-pair[1], pair[0]))[:10]:
            frequent.append({
                "value_sha256": hashlib.sha256(value_bytes).hexdigest(),
                "frequency": count,
            })
        columns.append({
            "name": field,
            "present_count": len(present),
            "missing_count": len(records) - len(present),
            "null_count": sum(value is None for value in present),
            "non_null_count": len(non_null),
            "distinct_non_null_count": unique_non_null,
            "duplicate_non_null_count": len(non_null) - unique_non_null,
            "type_counts": dict(sorted(types.items())),
            "type_drift": len(types) > 1,
            "candidate_key": is_candidate_key,
            "numeric": numeric_profile,
            "top_value_fingerprints": frequent,
        })
    return {
        "schema_version": "1.0",
        "record_count": len(records),
        "field_count": len(fields),
        "duplicate_record_count": duplicate_records,
        "candidate_key_fields": candidate_keys,
        "columns": columns,
        "privacy_note": "Top values are represented by SHA-256 fingerprints; raw categorical values are not copied into this profile.",
    }


def profile_dataset(workspace: Path, dataset_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Validate a JSON-object dataset with M09, profile quality and package outputs via M16."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise DataProfilingError("F06 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        schema_path = root / "schemas" / "record.schema.json"
        if schema_path.is_symlink() or not schema_path.is_file():
            raise DataProfilingError("F06 record schema is missing or unsafe")
        schema = json.loads(schema_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object,
                            parse_constant=lambda value: (_ for _ in ()).throw(DataProfilingError(f"non-finite schema constant: {value}")))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DataProfilingError("F06 manifest or record schema is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "data-knowledge-v1"
            or manifest.get("product_families") != ["F06"] or manifest.get("execution_authorized") is not False):
        raise DataProfilingError("profile pipeline requires an execution-locked F06 data workspace")
    mission_id = manifest.get("project_id")
    expected = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "PROFILE_DATASET"
            or authorization.get("engine_ids") != ["M09", "M16"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise DataProfilingError("authorization must bind PROFILE_DATASET to M09 and M16")

    source = dataset_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise DataProfilingError("dataset input must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 10_000_000:
        raise DataProfilingError("dataset input must contain 1..10 MB")
    try:
        records = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                             parse_constant=lambda value: (_ for _ in ()).throw(DataProfilingError(f"non-finite JSON constant: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DataProfilingError("dataset must be strict UTF-8 JSON without duplicate keys") from exc
    if not isinstance(records, list) or not 1 <= len(records) <= 100_000:
        raise DataProfilingError("dataset must contain 1..100000 records")
    if any(not isinstance(record, dict) for record in records):
        raise DataProfilingError("every dataset record must be a JSON object")
    try:
        validation = execute_engine("M09", mission_id, {"schema": schema, "records": records}, {
            "approved": True, "mission_id": mission_id,
            "engine_ids": ["M09", "M16"], "authorization_id": authorization["authorization_id"],
        })
    except EngineExecutionError as exc:
        raise DataProfilingError(f"M09 schema validation failed: {exc}") from exc
    if validation["result"]["result"] != "PASS":
        receipt = {
            "schema_version": "1.0", "mission_id": mission_id,
            "operation": "F06_DATASET_PROFILE", "authorization_id": authorization["authorization_id"],
            "result": "FAIL", "validation_errors": validation["result"]["errors"][:100],
            "dataset_sha256": hashlib.sha256(raw).hexdigest(),
            "profile_created": False,
            "limitations": ["Invalid datasets are not profiled or packaged."],
        }
        receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
        _atomic_write(root / "evidence" / "dataset-profile-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return receipt

    profile = _profile(records)
    profile["mission_id"] = mission_id
    profile["dataset_sha256"] = hashlib.sha256(raw).hexdigest()
    profile["schema_sha256"] = hashlib.sha256(_canonical(schema)).hexdigest()
    profile["schema_engine_receipt_sha256"] = validation["receipt_sha256"]
    profile_bytes = json.dumps(profile, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    normalized_dataset = json.dumps(records, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    package_files = [
        {"path": "dataset.json", "content_base64": base64.b64encode(normalized_dataset).decode("ascii")},
        {"path": "dataset-profile.json", "content_base64": base64.b64encode(profile_bytes).decode("ascii")},
    ]
    try:
        package = execute_engine("M16", mission_id, {"files": package_files}, {
            "approved": True, "mission_id": mission_id,
            "engine_ids": ["M09", "M16"], "authorization_id": authorization["authorization_id"],
        })
        package_bytes = base64.b64decode(package["result"]["package_base64"], validate=True)
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
            if sorted(archive.namelist()) != ["dataset-profile.json", "dataset.json"]:
                raise DataProfilingError("M16 dataset package members mismatch")
            if archive.read("dataset.json") != normalized_dataset or archive.read("dataset-profile.json") != profile_bytes:
                raise DataProfilingError("M16 dataset package content mismatch")
    except (EngineExecutionError, KeyError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, DataProfilingError):
            raise
        raise DataProfilingError(f"M16 dataset profile packaging failed: {exc}") from exc
    if hashlib.sha256(package_bytes).hexdigest() != package["result"]["package_sha256"]:
        raise DataProfilingError("M16 dataset package SHA-256 mismatch")

    outputs = {
        "dataset-profile.json": profile_bytes,
        "dataset.json": normalized_dataset,
        "dataset-profile-package.zip": package_bytes,
    }
    output_records = {}
    for name, data in outputs.items():
        relative = "artifacts/data/" + name
        _atomic_write(root / relative, data)
        output_records[name] = {"path": relative, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F06_DATASET_PROFILE",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "record_count": profile["record_count"],
        "field_count": profile["field_count"],
        "duplicate_record_count": profile["duplicate_record_count"],
        "candidate_key_fields": profile["candidate_key_fields"],
        "validation_engine_receipt_sha256": validation["receipt_sha256"],
        "package_engine_receipt_sha256": package["receipt_sha256"],
        "dataset_sha256": profile["dataset_sha256"],
        "outputs": output_records,
        "artifact": output_records["dataset-profile-package.zip"],
        "limitations": [
            "Profile statistics are descriptive and do not prove representativeness, fairness or causal validity.",
            "Top categorical values are hashed; raw values are not copied to the profile.",
            "No external source ingestion, streaming, distributed processing or data certification is performed.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "dataset-profile-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
