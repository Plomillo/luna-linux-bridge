"""F03 bounded linear-regression training and holdout evaluation pipeline."""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any


class ModelPipelineError(ValueError):
    """Raised when model training input or authorization is invalid."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ModelPipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise ModelPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ModelPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-model-", dir=path.parent)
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


def _validate_rows(rows: Any, label: str, width: int | None = None) -> tuple[int, list[dict[str, Any]]]:
    if not isinstance(rows, list) or not rows or len(rows) > 10_000:
        raise ModelPipelineError(f"{label} must contain 1..10000 rows")
    checked = []
    resolved_width = width
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != {"features", "target"}:
            raise ModelPipelineError(f"{label}[{index}] requires exactly features and target")
        features, target = row["features"], row["target"]
        if not isinstance(features, list) or not 1 <= len(features) <= 64:
            raise ModelPipelineError(f"{label}[{index}].features must contain 1..64 values")
        if resolved_width is None:
            resolved_width = len(features)
        if len(features) != resolved_width:
            raise ModelPipelineError(f"{label} feature vectors must have one consistent width")
        values = features + [target]
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(value) or abs(value) > 1_000_000 for value in values):
            raise ModelPipelineError(f"{label}[{index}] values must be finite numbers bounded by 1e6")
        checked.append({"features": features, "target": target})
    return int(resolved_width or 0), checked


def train_linear_regression(workspace: Path, dataset_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Train M08 linear regression and evaluate on a disjoint holdout set.

    The operation produces model parameters and reproducible metrics; it does not
    claim general-purpose ML capability, model quality approval or certification.
    """
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise ModelPipelineError("F03 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ModelPipelineError("project manifest is unreadable") from exc
    if not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1":
        raise ModelPipelineError("model pipeline requires a family-template workspace")
    if manifest.get("product_families") != ["F03"] or manifest.get("execution_authorized") is not False:
        raise ModelPipelineError("model pipeline requires an execution-locked F03 workspace")
    mission_id = manifest.get("project_id")
    expected_auth = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected_auth
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "TRAIN_LINEAR_REGRESSION"
            or authorization.get("engine_ids") != ["M08"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise ModelPipelineError("authorization must exactly bind this mission, TRAIN_LINEAR_REGRESSION and M08")

    source = dataset_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise ModelPipelineError("dataset must be a regular non-symlink file")
    raw = source.read_bytes()
    if len(raw) > 2_000_000:
        raise ModelPipelineError("training dataset exceeds 2 MB")
    try:
        dataset = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=lambda value: (_ for _ in ()).throw(ModelPipelineError(f"non-finite JSON constant: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ModelPipelineError("dataset must be strict UTF-8 JSON") from exc
    if not isinstance(dataset, dict) or set(dataset) - {"training_data", "validation_data", "epochs", "learning_rate"}:
        raise ModelPipelineError("dataset must contain only training_data, validation_data, epochs and learning_rate")
    train_rows = dataset.get("training_data")
    validation_rows = dataset.get("validation_data")
    width, train_rows = _validate_rows(train_rows, "training_data")
    validation_width, validation_rows = _validate_rows(validation_rows, "validation_data", width)
    if validation_width != width or len(train_rows) + len(validation_rows) > 10_000:
        raise ModelPipelineError("training/validation dimensions or combined sample count are invalid")
    train_hashes = {_canonical(row) for row in train_rows}
    if any(_canonical(row) in train_hashes for row in validation_rows):
        raise ModelPipelineError("training and validation splits overlap; holdout leakage is prohibited")
    epochs = dataset.get("epochs", 200)
    learning_rate = dataset.get("learning_rate", 0.03)
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 1_000:
        raise ModelPipelineError("epochs must be an integer from 1 to 1000")
    if (isinstance(learning_rate, bool) or not isinstance(learning_rate, (int, float))
            or not math.isfinite(learning_rate) or not 0 < learning_rate <= 0.1):
        raise ModelPipelineError("learning_rate must be finite and in (0, 0.1]")

    from runtime.engine_execution import execute_engine, EngineExecutionError
    engine_authorization = {
        "approved": True, "mission_id": mission_id, "engine_ids": ["M08"],
        "authorization_id": authorization["authorization_id"],
    }
    try:
        engine_receipt = execute_engine(
            "M08", mission_id,
            {"training_data": train_rows, "epochs": epochs, "learning_rate": learning_rate},
            engine_authorization,
        )
    except EngineExecutionError as exc:
        raise ModelPipelineError(f"M08 training failed: {exc}") from exc

    model = engine_receipt["result"]["model"]
    weights, bias = model["weights"], model["bias"]
    predictions = [sum(weight * value for weight, value in zip(weights, row["features"])) + bias for row in validation_rows]
    validation_mse = sum((prediction - row["target"]) ** 2 for prediction, row in zip(predictions, validation_rows)) / len(validation_rows)
    if not math.isfinite(validation_mse):
        raise ModelPipelineError("holdout evaluation produced a non-finite metric")

    model_artifact = {
        "schema_version": "1.0",
        "model_type": "bounded_linear_regression",
        "mission_id": mission_id,
        "engine_id": "M08",
        "feature_count": width,
        "weights": weights,
        "bias": bias,
        "training": {
            "sample_count": len(train_rows),
            "epochs": epochs,
            "learning_rate": learning_rate,
            "mean_squared_error": engine_receipt["result"]["mean_squared_error"],
        },
        "validation": {
            "sample_count": len(validation_rows),
            "mean_squared_error": validation_mse,
            "holdout_disjoint": True,
        },
        "quality_decision": "METRICS_RECORDED_NO_AUTOMATIC_APPROVAL",
        "certification_status": "NOT_CERTIFIED",
    }
    model_bytes = json.dumps(model_artifact, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    model_path = root / "artifacts" / "linear-regression-model.json"
    _atomic_write(model_path, model_bytes)

    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F03_LINEAR_REGRESSION_TRAIN_AND_HOLDOUT_EVALUATION",
        "authorization_id": authorization["authorization_id"],
        "engine_id": "M08",
        "result": "TRAINED_EVALUATED",
        "training_engine_receipt_sha256": engine_receipt["receipt_sha256"],
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "model_sha256": hashlib.sha256(model_bytes).hexdigest(),
        "training_sample_count": len(train_rows),
        "validation_sample_count": len(validation_rows),
        "training_mse": engine_receipt["result"]["mean_squared_error"],
        "validation_mse": validation_mse,
        "validation_split_disjoint": True,
        "artifact": {"path": "artifacts/linear-regression-model.json", "size_bytes": len(model_bytes), "sha256": hashlib.sha256(model_bytes).hexdigest()},
        "limitations": [
            "Only bounded full-batch linear regression is implemented by this pipeline.",
            "No neural-network training, GPU execution, model registry or hyperparameter search is provided.",
            "Holdout metrics are recorded but no acceptance threshold or model quality approval is inferred.",
            "This is not independent validation or certification.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    evidence = root / "evidence" / "model-training-receipt.json"
    _atomic_write(evidence, json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n")
    return receipt
