"""F03 bounded binary logistic-regression training and holdout evaluation."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class ClassificationPipelineError(ValueError):
    """Raised when classification inputs or training gates are invalid."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ClassificationPipelineError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise ClassificationPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ClassificationPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-classifier-", dir=path.parent)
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


def _sigmoid(value: float) -> float:
    if value >= 0:
        exp_value = math.exp(-min(value, 700.0))
        return 1.0 / (1.0 + exp_value)
    exp_value = math.exp(max(value, -700.0))
    return exp_value / (1.0 + exp_value)


def _binary_metrics(actual: list[int], predicted: list[int]) -> dict[str, Any]:
    tp = sum(a == 1 and p == 1 for a, p in zip(actual, predicted))
    tn = sum(a == 0 and p == 0 for a, p in zip(actual, predicted))
    fp = sum(a == 0 and p == 1 for a, p in zip(actual, predicted))
    fn = sum(a == 1 and p == 0 for a, p in zip(actual, predicted))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    accuracy = (tp + tn) / len(actual) if actual else 0.0
    return {
        "accuracy": round(accuracy, 8),
        "precision": round(precision, 8),
        "recall": round(recall, 8),
        "f1": round(f1, 8),
        "confusion_matrix": {"true_positive": tp, "true_negative": tn, "false_positive": fp, "false_negative": fn},
    }


def train_logistic_classifier(workspace: Path, dataset_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Train an L2-regularized binary classifier with deterministic batch gradient descent."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise ClassificationPipelineError("F03 workspace or regular manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ClassificationPipelineError("F03 manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F03"] or manifest.get("execution_authorized") is not False):
        raise ClassificationPipelineError("classifier requires an execution-locked F03 workspace")
    mission_id = manifest.get("project_id")
    expected = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "TRAIN_LOGISTIC_CLASSIFIER"
            or authorization.get("engine_ids") != ["M08", "M16"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise ClassificationPipelineError("authorization must bind TRAIN_LOGISTIC_CLASSIFIER to M08 and M16")

    source = dataset_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise ClassificationPipelineError("dataset must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 2_000_000:
        raise ClassificationPipelineError("dataset must contain 1..2 MB")
    try:
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(ClassificationPipelineError(f"non-finite JSON value: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ClassificationPipelineError("dataset must be strict UTF-8 JSON with unique keys") from exc
    required = {"training_features", "training_targets", "validation_features", "validation_targets"}
    if not isinstance(spec, dict) or set(spec) not in (required, required | {"max_epochs"}):
        raise ClassificationPipelineError("dataset must contain training_features/targets and validation_features/targets")
    x_train, y_train = spec["training_features"], spec["training_targets"]
    x_valid, y_valid = spec["validation_features"], spec["validation_targets"]
    if not isinstance(x_train, list) or not 2 <= len(x_train) <= 5000:
        raise ClassificationPipelineError("training data must contain 2..5000 rows")
    if not isinstance(x_valid, list) or not 1 <= len(x_valid) <= 2000:
        raise ClassificationPipelineError("validation data must contain 1..2000 rows")
    if not isinstance(y_train, list) or len(y_train) != len(x_train) or not isinstance(y_valid, list) or len(y_valid) != len(x_valid):
        raise ClassificationPipelineError("feature/target row counts do not match")
    dimensions = len(x_train[0]) if isinstance(x_train[0], list) else 0
    if not 1 <= dimensions <= 64:
        raise ClassificationPipelineError("feature dimensions must be 1..64")
    def validate_features(rows: list[Any], label: str) -> list[list[float]]:
        result = []
        for row_index, row in enumerate(rows):
            if not isinstance(row, list) or len(row) != dimensions:
                raise ClassificationPipelineError(f"{label}[{row_index}] has an inconsistent feature dimension")
            converted = []
            for value in row:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ClassificationPipelineError(f"{label} contains a non-numeric feature")
                try:
                    numeric = float(value)
                except (OverflowError, ValueError) as exc:
                    raise ClassificationPipelineError(f"{label} contains an out-of-range feature") from exc
                if not math.isfinite(numeric) or abs(numeric) > 1_000_000_000:
                    raise ClassificationPipelineError(f"{label} contains a non-finite or out-of-range feature")
                converted.append(numeric)
            result.append(converted)
        return result
    def validate_targets(values: list[Any], label: str) -> list[int]:
        if any(isinstance(value, bool) or value not in (0, 1) for value in values):
            raise ClassificationPipelineError(f"{label} must contain binary labels 0 or 1")
        if set(values) != {0, 1}:
            raise ClassificationPipelineError(f"{label} must contain both classes 0 and 1")
        return [int(value) for value in values]
    training = validate_features(x_train, "training_features")
    validation = validate_features(x_valid, "validation_features")
    targets = validate_targets(y_train, "training_targets")
    validation_targets = validate_targets(y_valid, "validation_targets")

    epochs = spec.get("max_epochs", 500)
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 5000:
        raise ClassificationPipelineError("max_epochs must be an integer from 1 to 5000")
    learning_rate = 0.05
    l2 = 0.0001
    weights = [0.0] * dimensions
    bias = 0.0
    actual_epochs = 0
    for epoch in range(epochs):
        grad_weights = [0.0] * dimensions
        grad_bias = 0.0
        for row, target in zip(training, targets):
            probability = _sigmoid(sum(weight * value for weight, value in zip(weights, row)) + bias)
            error = probability - target
            grad_bias += error
            for index, value in enumerate(row):
                grad_weights[index] += error * value
        count = float(len(training))
        grad_bias /= count
        grad_weights = [gradient / count + l2 * weight for gradient, weight in zip(grad_weights, weights)]
        update_weights = [learning_rate * gradient for gradient in grad_weights]
        update_bias = learning_rate * grad_bias
        weights = [weight - update for weight, update in zip(weights, update_weights)]
        bias -= update_bias
        actual_epochs = epoch + 1
        if max([abs(update_bias), *(abs(value) for value in update_weights)]) < 1e-9:
            break
        if any(not math.isfinite(value) for value in weights) or not math.isfinite(bias):
            raise ClassificationPipelineError("training diverged to non-finite model parameters")

    probabilities = [_sigmoid(sum(weight * value for weight, value in zip(weights, row)) + bias) for row in validation]
    predictions = [1 if probability >= 0.5 else 0 for probability in probabilities]
    metrics = _binary_metrics(validation_targets, predictions)
    train_probabilities = [_sigmoid(sum(weight * value for weight, value in zip(weights, row)) + bias) for row in training]
    epsilon = 1e-15
    loss = -sum(
        target * math.log(max(epsilon, probability)) + (1 - target) * math.log(max(epsilon, 1 - probability))
        for target, probability in zip(targets, train_probabilities)
    ) / len(targets)
    if not math.isfinite(loss):
        raise ClassificationPipelineError("training loss is non-finite")

    model = {
        "schema_version": "1.0",
        "model_type": "binary_logistic_regression",
        "mission_id": mission_id,
        "feature_count": dimensions,
        "weights": [round(value, 12) for value in weights],
        "bias": round(bias, 12),
        "decision_threshold": 0.5,
        "training": {
            "algorithm": "deterministic_batch_gradient_descent",
            "epochs_requested": epochs,
            "epochs_executed": actual_epochs,
            "learning_rate": learning_rate,
            "l2_regularization": l2,
            "training_rows": len(training),
            "training_log_loss": round(loss, 12),
            "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        },
        "validation": {
            "rows": len(validation),
            "metrics": metrics,
            "probabilities": [round(value, 12) for value in probabilities],
            "predictions": predictions,
        },
        "limits": [
            "Binary classification only; labels must be 0 and 1.",
            "No feature scaling or automatic categorical encoding is performed.",
            "CPU-only bounded batch gradient descent; no GPU or neural network training.",
        ],
    }
    model_bytes = json.dumps(model, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    package_files = [{"path": "logistic-model.json", "content_base64": base64.b64encode(model_bytes).decode("ascii")}]
    try:
        package_receipt = execute_engine("M16", mission_id, {"files": package_files}, {
            "approved": True, "mission_id": mission_id,
            "engine_ids": ["M08", "M16"], "authorization_id": authorization["authorization_id"],
        })
        package_bytes = base64.b64decode(package_receipt["result"]["package_base64"], validate=True)
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
            if archive.namelist() != ["logistic-model.json"] or archive.read("logistic-model.json") != model_bytes:
                raise ClassificationPipelineError("M16 classifier package content mismatch")
    except (EngineExecutionError, KeyError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, ClassificationPipelineError):
            raise
        raise ClassificationPipelineError(f"M16 classifier package generation failed: {exc}") from exc
    if hashlib.sha256(package_bytes).hexdigest() != package_receipt["result"]["package_sha256"]:
        raise ClassificationPipelineError("M16 classifier package hash mismatch")

    outputs = {"logistic-model.json": model_bytes, "logistic-model-package.zip": package_bytes}
    output_records = {}
    for name, data in outputs.items():
        relative = "artifacts/ai/" + name
        _atomic_write(root / relative, data)
        output_records[name] = {"path": relative, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F03_LOGISTIC_CLASSIFIER_TRAINING",
        "authorization_id": authorization["authorization_id"],
        "result": "TRAINED_EVALUATED",
        "model_type": model["model_type"],
        "feature_count": dimensions,
        "training_rows": len(training),
        "validation_rows": len(validation),
        "epochs_executed": actual_epochs,
        "validation_metrics": metrics,
        "training_log_loss": round(loss, 12),
        "package_engine_receipt_sha256": package_receipt["receipt_sha256"],
        "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "outputs": output_records,
        "artifact": output_records["logistic-model-package.zip"],
        "limitations": model["limits"],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "classifier-training-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
