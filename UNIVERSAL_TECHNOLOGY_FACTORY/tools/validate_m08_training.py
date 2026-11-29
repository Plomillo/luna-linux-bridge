#!/usr/bin/env python3
"""Reproducible M08 training and held-out regression evaluation acceptance."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


def run(evidence_out: Path) -> dict:
    mission = "UF-PROJ-9908"
    authorization = {
        "approved": True,
        "mission_id": mission,
        "engine_ids": ["M08"],
        "authorization_id": "UF-M08-CI-TRAIN-EVAL-001",
    }
    training = {
        "training_data": [
            {"features": [float(x)], "target": float(2 * x + 1)}
            for x in range(11)
        ],
        "epochs": 1000,
        "learning_rate": 0.01,
    }
    first = execute_engine("M08", mission, training, authorization)
    second = execute_engine("M08", mission, training, authorization)
    model = first["result"]["model"]
    if first["result"]["model_sha256"] != second["result"]["model_sha256"]:
        raise RuntimeError("M08 identical training inputs did not reproduce the same model digest")
    if model != second["result"]["model"]:
        raise RuntimeError("M08 identical training inputs did not reproduce identical parameters")
    holdout_x = [11.0, 12.0, 13.0, 14.0]
    actual = [2.0 * x + 1.0 for x in holdout_x]
    predicted = [sum(w * x for w, x in zip(model["weights"], [x])) + model["bias"] for x in holdout_x]
    evaluation = execute_engine("M08", mission, {
        "operation": "EVALUATE_REGRESSION",
        "y_true": actual,
        "y_pred": predicted,
    }, authorization)
    metrics = evaluation["result"]
    if metrics.get("evaluation_performed") is not True or metrics.get("sample_count") != len(holdout_x):
        raise RuntimeError("M08 did not evaluate every held-out sample")
    if metrics.get("r_squared") is None or metrics["r_squared"] < 0.99:
        raise RuntimeError("M08 held-out R-squared fell below the 0.99 acceptance threshold")
    if metrics["mean_absolute_error"] > 0.1 or metrics["root_mean_squared_error"] > 0.1:
        raise RuntimeError("M08 held-out regression error exceeded the 0.1 acceptance threshold")
    mismatch_denied = False
    try:
        execute_engine("M08", mission, {
            "operation": "EVALUATE_REGRESSION", "y_true": [1.0, 2.0], "y_pred": [1.0],
        }, authorization)
    except EngineExecutionError:
        mismatch_denied = True
    if not mismatch_denied:
        raise RuntimeError("M08 accepted mismatched holdout arrays")
    report = {
        "schema_version": "1.0",
        "evidence_type": "UF-M08-REPRODUCIBLE-TRAINING-HOLDOUT-EVALUATION-V1",
        "mission_id": mission,
        "training_operation": first["result"]["operation"],
        "training_sample_count": first["result"]["sample_count"],
        "epochs": first["result"]["epochs"],
        "model_sha256": first["result"]["model_sha256"],
        "reproducible_model_digest": first["result"]["model_sha256"] == second["result"]["model_sha256"],
        "holdout_sample_count": metrics["sample_count"],
        "holdout_metrics": {
            "mean_squared_error": metrics["mean_squared_error"],
            "root_mean_squared_error": metrics["root_mean_squared_error"],
            "mean_absolute_error": metrics["mean_absolute_error"],
            "r_squared": metrics["r_squared"],
            "evaluation_sha256": metrics["evaluation_sha256"],
        },
        "holdout_thresholds": {"minimum_r_squared": 0.99, "maximum_mae": 0.1, "maximum_rmse": 0.1},
        "mismatched_holdout_rejected": mismatch_denied,
        "training_receipt_sha256": first["receipt_sha256"],
        "evaluation_receipt_sha256": evaluation["receipt_sha256"],
        "acceptance_status": "PASS",
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    evidence_out.parent.mkdir(parents=True, exist_ok=True)
    evidence_out.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.evidence_out)
    print(json.dumps({
        "acceptance_status": report["acceptance_status"],
        "reproducible_model_digest": report["reproducible_model_digest"],
        "holdout_metrics": report["holdout_metrics"],
        "mismatched_holdout_rejected": report["mismatched_holdout_rejected"],
        "certification_status": report["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
