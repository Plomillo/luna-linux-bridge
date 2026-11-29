"""Mission-scoped F06 data ingestion and validation pipeline using engine M09."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any


class DataPipelineError(ValueError):
    """Raised when a data pipeline request cannot be processed safely."""


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DataPipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise DataPipelineError(f"non-standard JSON numeric constant is forbidden: {value}")


def _atomic_write(path: Path, payload: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise DataPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise DataPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-write-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def ingest_and_validate_dataset(workspace: Path, source: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Validate JSON records through M09 and atomically publish only an all-valid dataset.

    The operation is local and deterministic. Invalid input generates evidence but never
    replaces the workspace dataset. This performs schema validation, not semantic data review.
    """
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file():
        raise DataPipelineError("F06 workspace or project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DataPipelineError("project manifest is unreadable") from exc
    mission_id = manifest.get("project_id")
    if manifest.get("factory_adapter") != "data-knowledge-v1":
        raise DataPipelineError("only data-knowledge-v1 workspaces are supported")
    if manifest.get("execution_authorized") is not False:
        raise DataPipelineError("workspace manifest execution lock must remain false")
    if not isinstance(authorization, dict):
        raise DataPipelineError("authorization must be a JSON object")
    if (authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "INGEST_DATASET"
            or authorization.get("engine_ids") != ["M09"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise DataPipelineError("authorization must approve INGEST_DATASET for this mission and M09")

    schema_path = root / "schemas" / "record.schema.json"
    if schema_path.is_symlink() or not schema_path.is_file() or root not in schema_path.resolve().parents:
        raise DataPipelineError("record schema is missing or unsafe")
    try:
        schema_bytes = schema_path.read_bytes()
        schema = json.loads(schema_bytes.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DataPipelineError("record schema is not valid strict JSON") from exc
    if not isinstance(schema, dict):
        raise DataPipelineError("record schema root must be an object")

    source_path = source.expanduser()
    if source_path.is_symlink() or not source_path.is_file():
        raise DataPipelineError("source dataset must be a regular non-symlink file")
    source_bytes = source_path.read_bytes()
    if len(source_bytes) > 2_000_000:
        raise DataPipelineError("source dataset exceeds the 2 MB ingestion limit")
    try:
        records = json.loads(source_bytes.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DataPipelineError("source dataset is not valid strict UTF-8 JSON") from exc
    if not isinstance(records, list):
        raise DataPipelineError("source dataset root must be a JSON array")
    if len(records) > 10_000:
        raise DataPipelineError("source dataset exceeds 10,000 records")

    # Keep the engine authorization scoped to the validator's declared capability.
    from runtime.engine_execution import execute_engine, EngineExecutionError
    engine_authorization = {
        "approved": True,
        "mission_id": mission_id,
        "engine_ids": ["M09"],
        "authorization_id": authorization["authorization_id"],
    }
    try:
        engine_receipt = execute_engine("M09", mission_id, {"schema": schema, "records": records}, engine_authorization)
    except EngineExecutionError as exc:
        raise DataPipelineError(f"M09 rejected the schema or payload: {exc}") from exc

    valid = engine_receipt["result"]["result"] == "PASS"
    receipt: dict[str, Any] = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F06_DATASET_INGESTION_AND_VALIDATION",
        "authorization_id": authorization["authorization_id"],
        "engine_id": "M09",
        "result": "PASS" if valid else "FAIL",
        "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "schema_sha256": hashlib.sha256(schema_bytes).hexdigest(),
        "engine_receipt_sha256": engine_receipt["receipt_sha256"],
        "record_count": len(records),
        "valid_records": engine_receipt["result"]["valid"],
        "invalid_records": engine_receipt["result"]["invalid"],
        "validation_errors": engine_receipt["result"]["errors"],
        "dataset_published": valid,
        "artifact": None,
        "limitations": [
            "Schema validation does not establish semantic correctness, provenance, representativeness or privacy compliance.",
            "No external source is fetched and no database is modified.",
            "This operation does not independently validate or certify the data product."
        ],
    }
    if valid:
        normalized = _canonical_bytes(records) + b"\n"
        output = root / "artifacts" / "records.json"
        _atomic_write(output, normalized)
        receipt["artifact"] = {
            "path": "artifacts/records.json",
            "size_bytes": len(normalized),
            "sha256": hashlib.sha256(normalized).hexdigest(),
        }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical_bytes(receipt)).hexdigest()
    evidence = root / "evidence" / "data-ingestion-receipt.json"
    _atomic_write(evidence, json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n")
    return receipt
