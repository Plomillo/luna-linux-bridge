#!/usr/bin/env python3
"""Live M03-orchestrated M15 heuristic security screen -> M14 evidence acceptance."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


MISSION = "UF-PROJ-9080"
AUTH = {
    "approved": True,
    "mission_id": MISSION,
    "engine_ids": ["M03", "M15", "M14"],
    "authorization_id": "UF-M15-M14-CI-ACCEPTANCE-9080",
}
SAFE_ASSETS = ["public static image asset", "application source tree"]


def graph(*, assets: list[str] | None = None,
          evidence_path: str = "/result/evidence_content") -> list[dict]:
    return [
        {
            "id": "security-screen",
            "depends_on": [],
            "engine_id": "M15",
            "provides": {
                "acceptance-evidence": "1",
                "acceptance-evidence-digest": "1",
            },
            "payload": {
                "assets": SAFE_ASSETS if assets is None else assets,
                "trust_boundaries": ["CI workspace", "digest-pinned execution container"],
            },
        },
        {
            "id": "evaluate-acceptance",
            "depends_on": ["security-screen"],
            "engine_id": "M14",
            "requires": {
                "acceptance-evidence": "1",
                "acceptance-evidence-digest": "1",
            },
            "payload": {
                "acceptance_criteria": ["no-heuristic-candidate-threats"],
                "test_results": [{
                    "criterion": "no-heuristic-candidate-threats",
                    "status": "PASS",
                    "evidence_content": None,
                    "evidence_sha256": None,
                }],
            },
            "input_bindings": [
                {
                    "from_component": "security-screen",
                    "source_path": evidence_path,
                    "target_path": "/test_results/0/evidence_content",
                },
                {
                    "from_component": "security-screen",
                    "source_path": "/result/evidence_sha256",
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
    assert [item["engine_id"] for item in first["execution_order"]] == ["M15", "M14"]
    security = first["component_receipts"]["security-screen"]["result"]
    acceptance = first["component_receipts"]["evaluate-acceptance"]["result"]
    assert security["candidate_threat_count"] == 0 and security["result"] == "PASS"
    assert security["security_review_required"] is True and security["risk_acceptance_performed"] is False
    assert security["evidence_sha256"] == hashlib.sha256(security["evidence_content"].encode("utf-8")).hexdigest()
    assert acceptance["result"] == "PASS" and acceptance["passed"] == 1
    cases.append({
        "case": "M03_M15_SECURITY_EVIDENCE_TO_M14_ACCEPTANCE",
        "status": "PASS",
        "candidate_threat_count": security["candidate_threat_count"],
        "evidence_sha256": security["evidence_sha256"],
        "acceptance_passed": acceptance["passed"],
    })

    repeated = run_graph(graph())
    repeated_hash = repeated["component_receipts"]["security-screen"]["result"]["evidence_sha256"]
    assert repeated_hash == security["evidence_sha256"]
    cases.append({
        "case": "M15_M14_REPEAT_EXECUTION_DETERMINISTIC",
        "status": "PASS",
        "evidence_sha256": repeated_hash,
    })

    risky = run_graph(graph(assets=["API token credential stored in config"]))
    assert risky["result"] == "FAIL"
    assert risky["failed_component"] == "security-screen"
    assert risky["downstream_execution_aborted"] is True
    assert risky["component_receipts"]["security-screen"]["result"]["candidate_threat_count"] > 0
    assert "evaluate-acceptance" not in risky["component_receipts"]
    cases.append({
        "case": "M15_HEURISTIC_SECRET_CANDIDATE_BLOCKS_M14",
        "status": "PASS",
        "candidate_threat_count": risky["component_receipts"]["security-screen"]["result"]["candidate_threat_count"],
        "downstream_execution_aborted": risky["downstream_execution_aborted"],
    })

    boundary = run_graph(graph(assets=[f"safe-asset-{i:03d}" for i in range(200)]))
    assert boundary["result"] == "PASS"
    assert boundary["component_receipts"]["security-screen"]["result"]["asset_count"] == 200
    cases.append({
        "case": "M15_MAXIMUM_200_ASSET_BOUNDARY_ACCEPTED",
        "status": "PASS",
        "asset_count": 200,
    })

    wrong_pointer = run_graph(graph(evidence_path="/result/threat_register"))
    assert wrong_pointer["resolution_status"] == "BLOCKED"
    assert wrong_pointer["execution_performed"] is False
    cases.append({
        "case": "M03_WRONG_SECURITY_EVIDENCE_POINTER_BLOCKED",
        "status": "PASS",
        "unresolved_capabilities": wrong_pointer.get("unresolved_capabilities", []),
    })

    try:
        run_graph(graph(), {
            **AUTH,
            "engine_ids": ["M03", "M15"],
            "authorization_id": "UF-M15-M14-OMITTED-ENGINE-9080",
        })
        raise AssertionError("M03 executed an unauthorized M14 component")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M14_DENIED", "status": "PASS"})

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M15-M14-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(case["status"] == "PASS" for case in cases) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M15", "M14"],
        "cases": cases,
        "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {
            "python": sys.version.split()[0],
            "mode": "bounded-in-process-no-subprocess",
            "security_scope": "heuristic-candidate-screen-only",
        },
        "limitations": [
            "M15 is a heuristic candidate screen, not complete SAST, DAST, dependency, container or infrastructure security testing.",
            "Zero candidate threats does not establish that an asset is secure.",
            "Security review remains required and risk acceptance is not performed by M15.",
            "M14 verifies evidence integrity; it does not independently attest the M15 evidence producer.",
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
