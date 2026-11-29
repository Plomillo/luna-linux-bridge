#!/usr/bin/env python3
"""Live M03-orchestrated M09 validated-dataset -> M08 training acceptance."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


MISSION = "UF-PROJ-9030"
AUTH = {
    "approved": True,
    "mission_id": MISSION,
    "engine_ids": ["M03", "M09", "M08"],
    "authorization_id": "UF-M09-M08-CI-ACCEPTANCE-9030",
}
SCHEMA = {
    "type": "object",
    "required": ["features", "target"],
    "properties": {
        "features": {
            "type": "array",
            "minItems": 1,
            "maxItems": 1,
            "items": {"type": "number"},
        },
        "target": {"type": "number"},
    },
    "additionalProperties": False,
}
ROWS = [
    {"features": [0.0], "target": 1.0},
    {"features": [1.0], "target": 3.0},
    {"features": [2.0], "target": 5.0},
    {"features": [3.0], "target": 7.0},
    {"features": [4.0], "target": 9.0},
]


def graph(records: list[dict], *, source_path: str = "/result/valid_records",
          epochs: int = 120) -> list[dict]:
    return [
        {
            "id": "validate-dataset",
            "depends_on": [],
            "engine_id": "M09",
            "provides": {"validated-dataset": "1"},
            "payload": {"schema": SCHEMA, "records": records},
        },
        {
            "id": "train-model",
            "depends_on": ["validate-dataset"],
            "engine_id": "M08",
            "requires": {"validated-dataset": "1"},
            "payload": {"training_data": None, "epochs": epochs, "learning_rate": 0.03},
            "input_bindings": [{
                "from_component": "validate-dataset",
                "source_path": source_path,
                "target_path": "/training_data",
            }],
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

    first = run_graph(graph(ROWS))
    assert first["result"] == "PASS" and first["execution_performed"] is True
    assert [item["engine_id"] for item in first["execution_order"]] == ["M09", "M08"]
    validated = first["component_receipts"]["validate-dataset"]["result"]
    trained = first["component_receipts"]["train-model"]["result"]
    assert validated["valid"] == len(ROWS) and validated["invalid"] == 0
    assert validated["valid_records"] == ROWS
    assert trained["training_performed"] is True and trained["sample_count"] == len(ROWS)
    cases.append({
        "case": "M03_EXECUTED_M09_VALIDATED_DATASET_TO_M08_TRAINING",
        "status": "PASS",
        "execution_order": [item["engine_id"] for item in first["execution_order"]],
        "dataset_record_count": validated["record_count"],
        "validated_record_count": validated["valid"],
        "model_sha256": trained["model_sha256"],
    })

    repeated = run_graph(graph(ROWS))
    repeated_model = repeated["component_receipts"]["train-model"]["result"]["model_sha256"]
    assert repeated_model == trained["model_sha256"]
    cases.append({
        "case": "M09_M08_REPEAT_EXECUTION_DETERMINISTIC",
        "status": "PASS",
        "model_sha256": repeated_model,
    })

    invalid_rows = ROWS + [{"features": [5.0]}]
    rejected = run_graph(graph(invalid_rows))
    assert rejected["result"] == "FAIL"
    assert rejected["failed_component"] == "validate-dataset"
    assert rejected["downstream_execution_aborted"] is True
    assert "train-model" not in rejected["component_receipts"]
    cases.append({
        "case": "M09_INVALID_RECORD_REJECTED_AND_M08_DOWNSTREAM_ABORTED",
        "status": "PASS",
        "invalid_record_count": rejected["component_receipts"]["validate-dataset"]["result"]["invalid"],
        "downstream_execution_aborted": rejected["downstream_execution_aborted"],
    })

    wrong_binding = run_graph(graph(ROWS, source_path="/result/errors"))
    assert wrong_binding["resolution_status"] == "BLOCKED"
    assert wrong_binding["execution_performed"] is False
    cases.append({
        "case": "M03_WRONG_VALIDATED_DATASET_POINTER_BLOCKED_BEFORE_EXECUTION",
        "status": "PASS",
        "unresolved_capabilities": wrong_binding.get("unresolved_capabilities", []),
    })

    try:
        run_graph(graph(ROWS), {
            **AUTH,
            "engine_ids": ["M03", "M09"],
            "authorization_id": "UF-M09-M08-OMITTED-ENGINE-9030",
        })
        raise AssertionError("M03 executed an unauthorized M08 component")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M08_DOWNSTREAM_ENGINE_DENIED", "status": "PASS"})

    boundary_rows = [{"features": [1.0], "target": 2.0}] * 10000
    boundary = run_graph(graph(boundary_rows, epochs=1))
    assert boundary["result"] == "PASS"
    assert boundary["component_receipts"]["validate-dataset"]["result"]["record_count"] == 10000
    assert boundary["component_receipts"]["train-model"]["result"]["sample_count"] == 10000
    cases.append({
        "case": "M09_MAXIMUM_RECORD_COUNT_BOUNDARY_TO_M08",
        "status": "PASS",
        "record_count": 10000,
        "training_epochs": 1,
    })

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M09-M08-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(case["status"] == "PASS" for case in cases) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M09", "M08"],
        "cases": cases,
        "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {
            "python": sys.version.split()[0],
            "mode": "bounded-in-process-no-subprocess",
            "dataset": "synthetic-linear-training-fixture",
        },
        "limitations": [
            "The dataset and regression training fixture are synthetic and do not establish production model quality.",
            "M08 generalization requires a separate held-out evaluation; this chain proves validated-input handoff and deterministic bounded training only.",
            "The in-process M03 chain is not an OS security sandbox.",
            "This workflow evidence is not independent external attestation or product certification.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": report["result"],
        "case_count": len(cases),
        "evidence_sha256": report["evidence_sha256"],
    }, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
