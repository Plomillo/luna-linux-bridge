#!/usr/bin/env python3
"""Live M03-orchestrated M09 -> M08 -> M13 -> M14 training/regression acceptance."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


MISSION = "UF-PROJ-9040"
AUTH = {
    "approved": True,
    "mission_id": MISSION,
    "engine_ids": ["M03", "M09", "M08", "M13", "M14"],
    "authorization_id": "UF-M09-M08-M13-M14-CI-ACCEPTANCE-9040",
}
ROWS = [
    {"features": [0.0], "target": 1.0},
    {"features": [1.0], "target": 3.0},
    {"features": [2.0], "target": 5.0},
    {"features": [3.0], "target": 7.0},
    {"features": [4.0], "target": 9.0},
]
SCHEMA = {
    "type": "object",
    "required": ["features", "target"],
    "properties": {
        "features": {"type": "array", "minItems": 1, "maxItems": 1, "items": {"type": "number"}},
        "target": {"type": "number"},
    },
    "additionalProperties": False,
}


def graph(*, baseline_mse: float = 1.0,
          metric_path: str = "/result/mean_squared_error",
          report_path: str = "/result/report_content",
          digest_path: str = "/result/report_sha256") -> list[dict]:
    return [
        {
            "id": "validate-dataset",
            "depends_on": [],
            "engine_id": "M09",
            "provides": {"validated-dataset": "1"},
            "payload": {"schema": SCHEMA, "records": ROWS},
        },
        {
            "id": "train-model",
            "depends_on": ["validate-dataset"],
            "engine_id": "M08",
            "provides": {"trained-model-metric": "1"},
            "requires": {"validated-dataset": "1"},
            "payload": {"training_data": None, "epochs": 120, "learning_rate": 0.03},
            "input_bindings": [{
                "from_component": "validate-dataset",
                "source_path": "/result/valid_records",
                "target_path": "/training_data",
            }],
        },
        {
            "id": "compare-regression",
            "depends_on": ["train-model"],
            "engine_id": "M13",
            "provides": {"acceptance-evidence": "1", "acceptance-evidence-digest": "1"},
            "requires": {"trained-model-metric": "1"},
            "payload": {
                "baseline_metrics": {"mean_squared_error": baseline_mse},
                "candidate_metrics": {"mean_squared_error": None},
                "max_regression_percent": 5.0,
                "metric_directions": {"mean_squared_error": "lower_is_better"},
            },
            "input_bindings": [{
                "from_component": "train-model",
                "source_path": metric_path,
                "target_path": "/candidate_metrics/mean_squared_error",
            }],
        },
        {
            "id": "evaluate-acceptance",
            "depends_on": ["compare-regression"],
            "engine_id": "M14",
            "requires": {"acceptance-evidence": "1", "acceptance-evidence-digest": "1"},
            "payload": {
                "acceptance_criteria": ["training-regression-budget"],
                "test_results": [{
                    "criterion": "training-regression-budget",
                    "status": "PASS",
                    "evidence_content": None,
                    "evidence_sha256": None,
                }],
            },
            "input_bindings": [
                {"from_component": "compare-regression", "source_path": report_path,
                 "target_path": "/test_results/0/evidence_content"},
                {"from_component": "compare-regression", "source_path": digest_path,
                 "target_path": "/test_results/0/evidence_sha256"},
            ],
        },
    ]


def run_graph(components: list[dict], authorization: dict = AUTH) -> dict:
    return execute_engine(
        "M03", MISSION,
        {"operation": "EXECUTE_COMPONENT_GRAPH", "components": components},
        authorization,
    )["result"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    cases: list[dict] = []

    first = run_graph(graph())
    assert first["result"] == "PASS" and first["execution_performed"] is True
    assert [item["engine_id"] for item in first["execution_order"]] == ["M09", "M08", "M13", "M14"]
    dataset = first["component_receipts"]["validate-dataset"]["result"]
    trained = first["component_receipts"]["train-model"]["result"]
    comparison = first["component_receipts"]["compare-regression"]["result"]
    acceptance = first["component_receipts"]["evaluate-acceptance"]["result"]
    assert dataset["valid"] == len(ROWS) and dataset["invalid"] == 0
    assert trained["training_performed"] is True and trained["sample_count"] == len(ROWS)
    assert comparison["result"] == "PASS"
    assert comparison["metrics"][0]["candidate"] == trained["mean_squared_error"]
    assert comparison["report_sha256"] == hashlib.sha256(comparison["report_content"].encode("utf-8")).hexdigest()
    assert acceptance["result"] == "PASS" and acceptance["passed"] == 1 and acceptance["missing"] == 0
    cases.append({
        "case": "M09_M08_M13_M14_EXECUTED_DATA_TRAIN_REGRESSION_ACCEPTANCE",
        "status": "PASS",
        "execution_order": [item["engine_id"] for item in first["execution_order"]],
        "training_mse": trained["mean_squared_error"],
        "regression_report_sha256": comparison["report_sha256"],
        "acceptance_passed": acceptance["passed"],
    })

    repeated = run_graph(graph())
    repeated_report = repeated["component_receipts"]["compare-regression"]["result"]["report_sha256"]
    assert repeated_report == comparison["report_sha256"]
    cases.append({"case": "M09_M08_M13_M14_REPEAT_EXECUTION_DETERMINISTIC",
                  "status": "PASS", "report_sha256": repeated_report})

    over_budget = run_graph(graph(baseline_mse=1e-9))
    assert over_budget["result"] == "FAIL"
    assert over_budget["failed_component"] == "compare-regression"
    assert over_budget["downstream_execution_aborted"] is True
    assert "evaluate-acceptance" not in over_budget["component_receipts"]
    cases.append({
        "case": "M13_TRAINED_MODEL_REGRESSION_OVER_BUDGET_BLOCKS_M14",
        "status": "PASS",
        "candidate_mse": over_budget["component_receipts"]["train-model"]["result"]["mean_squared_error"],
        "downstream_execution_aborted": over_budget["downstream_execution_aborted"],
    })

    zero_baseline = run_graph(graph(baseline_mse=0.0))
    assert zero_baseline["result"] == "FAIL"
    assert zero_baseline["failed_component"] == "compare-regression"
    assert zero_baseline["downstream_execution_aborted"] is True
    cases.append({
        "case": "M13_ZERO_BASELINE_INCOMPARABILITY_FAILS_CLOSED",
        "status": "PASS",
        "incomparable_count": zero_baseline["component_receipts"]["compare-regression"]["result"]["incomparable_count"],
    })

    direct_boundary = execute_engine("M13", MISSION, {
        "baseline_metrics": {"latency_ms": 100.0},
        "candidate_metrics": {"latency_ms": 105.0},
        "max_regression_percent": 5.0,
        "metric_directions": {"latency_ms": "lower_is_better"},
    }, {
        "approved": True, "mission_id": MISSION, "engine_ids": ["M13"],
        "authorization_id": "UF-M13-EXACT-BOUNDARY-9040",
    })["result"]
    assert direct_boundary["result"] == "PASS"
    assert direct_boundary["metrics"][0]["status"] == "WITHIN_BUDGET"
    cases.append({"case": "M13_EXACT_REGRESSION_BUDGET_BOUNDARY_ACCEPTED",
                  "status": "PASS", "budget_percent": 5.0})

    wrong_pointer = run_graph(graph(metric_path="/result/model_sha256"))
    assert wrong_pointer["resolution_status"] == "BLOCKED"
    assert wrong_pointer["execution_performed"] is False
    cases.append({"case": "M03_WRONG_TRAINED_METRIC_POINTER_BLOCKED",
                  "status": "PASS", "unresolved_capabilities": wrong_pointer.get("unresolved_capabilities", [])})

    try:
        run_graph(graph(), {
            **AUTH,
            "engine_ids": ["M03", "M09", "M08", "M13"],
            "authorization_id": "UF-M09-M08-M13-M14-OMITTED-ENGINE-9040",
        })
        raise AssertionError("M03 executed an unauthorized M14 component")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M14_DOWNSTREAM_ENGINE_DENIED", "status": "PASS"})

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M09-M08-M13-M14-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(case["status"] == "PASS" for case in cases) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M09", "M08", "M13", "M14"],
        "cases": cases,
        "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {
            "python": sys.version.split()[0],
            "mode": "bounded-in-process-no-subprocess",
            "dataset": "synthetic-linear-training-fixture",
        },
        "limitations": [
            "The dataset and model-training fixture are synthetic and do not establish production model quality.",
            "M08 mean-squared error is measured on training data, not a held-out evaluation set.",
            "M13 compares supplied metrics; it does not independently measure workload performance.",
            "M14 verifies supplied evidence content and digest; it does not independently attest the evidence producer.",
            "This workflow evidence is not independent external attestation or product certification.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "case_count": len(cases),
                      "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
