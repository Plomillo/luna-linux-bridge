#!/usr/bin/env python3
"""Live M03-orchestrated M11 interface-contract -> M14 acceptance chain."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine
MISSION = "UF-PROJ-9060"
AUTH = {"approved": True, "mission_id": MISSION, "engine_ids": ["M03", "M11", "M14"],
        "authorization_id": "UF-M11-M14-CI-ACCEPTANCE-9060"}

def graph(contracts: list[dict], *, evidence_path: str = "/result/evidence_content") -> list[dict]:
    return [
        {"id": "check-interfaces", "depends_on": [], "engine_id": "M11",
         "provides": {"acceptance-evidence": "1", "acceptance-evidence-digest": "1", "acceptance-status": "1"},
         "payload": {"components": contracts}},
        {"id": "evaluate-acceptance", "depends_on": ["check-interfaces"], "engine_id": "M14",
         "requires": {"acceptance-evidence": "1", "acceptance-evidence-digest": "1", "acceptance-status": "1"},
         "payload": {"acceptance_criteria": ["INTERFACE_CONTRACTS_COMPATIBLE"],
                     "test_results": [{"criterion": "INTERFACE_CONTRACTS_COMPATIBLE", "status": None,
                                       "evidence_content": None, "evidence_sha256": None}]},
         "input_bindings": [
             {"from_component": "check-interfaces", "source_path": evidence_path, "target_path": "/test_results/0/evidence_content"},
             {"from_component": "check-interfaces", "source_path": "/result/evidence_sha256", "target_path": "/test_results/0/evidence_sha256"},
             {"from_component": "check-interfaces", "source_path": "/result/acceptance_status", "target_path": "/test_results/0/status"},
         ]},
    ]

def run_graph(contracts: list[dict], authorization: dict = AUTH, *, evidence_path: str = "/result/evidence_content") -> dict:
    return execute_engine("M03", MISSION, {"operation": "EXECUTE_COMPONENT_GRAPH",
        "components": graph(contracts, evidence_path=evidence_path)}, authorization)["result"]

def compatible_contracts() -> list[dict]:
    return [{"id": "provider", "provides": {"dataset.v1": "1"}, "requires": {}},
            {"id": "consumer", "provides": {}, "requires": {"dataset.v1": "1"}}]

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    cases: list[dict] = []
    first = run_graph(compatible_contracts())
    assert first["result"] == "PASS" and first["execution_performed"] is True
    assert [x["engine_id"] for x in first["execution_order"]] == ["M11", "M14"]
    m11 = first["component_receipts"]["check-interfaces"]["result"]
    m14 = first["component_receipts"]["evaluate-acceptance"]["result"]
    assert m11["integration_status"] == "COMPATIBLE" and m11["acceptance_status"] == "PASS"
    assert m14["result"] == "PASS" and m14["passed"] == 1
    cases.append({"case": "M03_EXECUTED_M11_INTERFACE_CHECK_TO_M14_ACCEPTANCE", "status": "PASS",
                  "execution_order": ["M11", "M14"], "evidence_sha256": m11["evidence_sha256"]})
    replay = run_graph(compatible_contracts())
    replay_m11 = replay["component_receipts"]["check-interfaces"]["result"]
    assert replay_m11["evidence_content"] == m11["evidence_content"]
    assert replay_m11["evidence_sha256"] == m11["evidence_sha256"]
    cases.append({"case": "M11_M14_REPEAT_EXECUTION_DETERMINISTIC", "status": "PASS"})
    rejected = run_graph([{"id": "consumer", "provides": {}, "requires": {"missing.interface": "1"}}])
    assert rejected["result"] == "FAIL" and rejected["failed_component"] == "check-interfaces"
    assert rejected["downstream_execution_aborted"] is True
    assert "evaluate-acceptance" not in rejected["component_receipts"]
    failed = rejected["component_receipts"]["check-interfaces"]["result"]
    assert failed["acceptance_status"] == "FAIL" and failed["unsatisfied"] == 1
    cases.append({"case": "M11_UNSATISFIED_INTERFACE_RETAINED_AND_M14_ABORTED", "status": "PASS",
                  "negative_evidence_sha256": failed["evidence_sha256"], "downstream_execution_aborted": True})
    wrong = run_graph(compatible_contracts(), evidence_path="/result/interface_checks")
    assert wrong["resolution_status"] == "BLOCKED" and wrong["execution_performed"] is False
    cases.append({"case": "M03_WRONG_EVIDENCE_POINTER_BLOCKED_BEFORE_EXECUTION", "status": "PASS"})
    boundary_contracts = [{"id": f"component-{i:03d}", "provides": {}, "requires": {}} for i in range(256)]
    boundary = run_graph(boundary_contracts)
    assert boundary["result"] == "PASS"
    assert boundary["component_receipts"]["check-interfaces"]["result"]["component_count"] == 256
    assert boundary["component_receipts"]["evaluate-acceptance"]["result"]["result"] == "PASS"
    cases.append({"case": "M11_EXACT_256_COMPONENT_BOUNDARY_ACCEPTED", "status": "PASS", "component_count": 256})
    unauthorized = {**AUTH, "engine_ids": ["M03", "M11"], "authorization_id": "UF-M11-M14-OMITTED-ENGINE-9060"}
    try:
        run_graph(compatible_contracts(), unauthorized)
        raise AssertionError("M03 executed an unauthorized M14 component")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M14_DENIED", "status": "PASS"})
    report = {"schema_version": "1.0", "validator": "UF-M03-M11-M14-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(x["status"] == "PASS" for x in cases) else "FAIL",
        "mission_id": MISSION, "engines": ["M03", "M11", "M14"], "cases": cases, "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {"python": sys.version.split()[0], "mode": "bounded-in-process-no-subprocess"},
        "limitations": ["M11 validates declared interface names and exact versions; it does not prove runtime ABI compatibility.",
            "The 256-component boundary uses empty interface declarations and does not establish large-graph performance.",
            "M14 verifies the M11 evidence digest and evaluates the declared acceptance criterion; it is not an independent attestor.",
            "This workflow evidence is not external independent validation or product certification."],
        "certification_status": "NOT_CERTIFIED", "independent_validation": "NOT_PERFORMED"}
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "case_count": len(cases),
                      "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1
if __name__ == "__main__":
    raise SystemExit(main())
