#!/usr/bin/env python3
"""Live M03-orchestrated M13 regression report -> M14 acceptance evidence chain."""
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
    "engine_ids": ["M03", "M13", "M14"],
    "authorization_id": "UF-M13-M14-CI-ACCEPTANCE-9040",
}


def graph(*, baseline: dict | None = None, candidate: dict | None = None,
          budget: float = 5.0, report_path: str = "/result/report_content",
          digest_path: str = "/result/report_sha256") -> list[dict]:
    baseline = baseline or {"latency_ms": 100.0, "throughput": 100.0}
    candidate = candidate or {"latency_ms": 95.0, "throughput": 104.0}
    return [
        {
            "id": "compare-regression",
            "depends_on": [],
            "engine_id": "M13",
            "provides": {
                "regression-report": "1",
                "regression-report-digest": "1",
            },
            "payload": {
                "baseline_metrics": baseline,
                "candidate_metrics": candidate,
                "max_regression_percent": budget,
                "metric_directions": {
                    "latency_ms": "lower_is_better",
                    "throughput": "higher_is_better",
                },
            },
        },
        {
            "id": "evaluate-acceptance",
            "depends_on": ["compare-regression"],
            "engine_id": "M14",
            "requires": {
                "regression-report": "1",
                "regression-report-digest": "1",
            },
            "payload": {
                "acceptance_criteria": ["regression-budget"],
                "test_results": [{
                    "criterion": "regression-budget",
                    "status": "PASS",
                    "evidence_content": None,
                    "evidence_sha256": None,
                }],
            },
            "input_bindings": [
                {
                    "from_component": "compare-regression",
                    "source_path": report_path,
                    "target_path": "/test_results/0/evidence_content",
                },
                {
                    "from_component": "compare-regression",
                    "source_path": digest_path,
                    "target_path": "/test_results/0/evidence_sha256",
                },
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
    assert [item["engine_id"] for item in first["execution_order"]] == ["M13", "M14"]
    comparison = first["component_receipts"]["compare-regression"]["result"]
    acceptance = first["component_receipts"]["evaluate-acceptance"]["result"]
    assert comparison["result"] == "PASS"
    assert comparison["report_sha256"] == hashlib.sha256(comparison["report_content"].encode("utf-8")).hexdigest()
    assert acceptance["result"] == "PASS" and acceptance["passed"] == 1 and acceptance["missing"] == 0
    cases.append({
        "case": "M03_EXECUTED_M13_REGRESSION_REPORT_TO_M14_ACCEPTANCE",
        "status": "PASS",
        "execution_order": [item["engine_id"] for item in first["execution_order"]],
        "regression_report_sha256": comparison["report_sha256"],
        "acceptance_passed": acceptance["passed"],
    })

    repeated = run_graph(graph())
    repeated_report = repeated["component_receipts"]["compare-regression"]["result"]["report_sha256"]
    assert repeated_report == comparison["report_sha256"]
    cases.append({
        "case": "M13_M14_REPEAT_EXECUTION_DETERMINISTIC",
        "status": "PASS",
        "report_sha256": repeated_report,
    })

    regression = run_graph(graph(candidate={"latency_ms": 106.0, "throughput": 100.0}))
    assert regression["result"] == "FAIL"
    assert regression["failed_component"] == "compare-regression"
    assert regression["downstream_execution_aborted"] is True
    assert "evaluate-acceptance" not in regression["component_receipts"]
    cases.append({
        "case": "M13_REGRESSION_OVER_BUDGET_BLOCKS_M14_ACCEPTANCE",
        "status": "PASS",
        "regression_count": regression["component_receipts"]["compare-regression"]["result"]["regression_count"],
        "downstream_execution_aborted": regression["downstream_execution_aborted"],
    })

    exact_boundary = run_graph(graph(candidate={"latency_ms": 105.0, "throughput": 95.0}, budget=5.0))
    assert exact_boundary["result"] == "PASS"
    assert exact_boundary["component_receipts"]["compare-regression"]["result"]["regression_count"] == 0
    cases.append({
        "case": "M13_EXACT_REGRESSION_BUDGET_BOUNDARY_ACCEPTED",
        "status": "PASS",
        "budget_percent": 5.0,
    })

    incomparable = run_graph(graph(baseline={"latency_ms": 0.0, "throughput": 100.0}, candidate={"latency_ms": 1.0, "throughput": 100.0}))
    assert incomparable["result"] == "FAIL"
    assert incomparable["failed_component"] == "compare-regression"
    assert incomparable["downstream_execution_aborted"] is True
    cases.append({
        "case": "M13_INCOMPARABLE_ZERO_BASELINE_FAILS_CLOSED",
        "status": "PASS",
        "incomparable_count": incomparable["component_receipts"]["compare-regression"]["result"]["incomparable_count"],
    })

    wrong_pointer = run_graph(graph(report_path="/result/metrics"))
    assert wrong_pointer["resolution_status"] == "BLOCKED"
    assert wrong_pointer["execution_performed"] is False
    cases.append({
        "case": "M03_WRONG_REGRESSION_EVIDENCE_POINTER_BLOCKED",
        "status": "PASS",
        "unresolved_capabilities": wrong_pointer.get("unresolved_capabilities", []),
    })

    try:
        run_graph(graph(), {
            **AUTH,
            "engine_ids": ["M03", "M13"],
            "authorization_id": "UF-M13-M14-OMITTED-ENGINE-9040",
        })
        raise AssertionError("M03 executed an unauthorized M14 component")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M14_DOWNSTREAM_ENGINE_DENIED", "status": "PASS"})

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M13-M14-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(case["status"] == "PASS" for case in cases) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M13", "M14"],
        "cases": cases,
        "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {
            "python": sys.version.split()[0],
            "mode": "bounded-in-process-no-subprocess",
            "metrics": "deterministic-synthetic-fixture",
        },
        "limitations": [
            "The metric fixture is synthetic and does not represent production workload telemetry.",
            "M13 compares supplied metrics; it does not independently measure the workload.",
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
    print(json.dumps({
        "result": report["result"],
        "case_count": len(cases),
        "evidence_sha256": report["evidence_sha256"],
    }, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
