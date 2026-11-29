#!/usr/bin/env python3
"""Live M03-orchestrated M21 dependency-pruning decision -> M14 evidence acceptance."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine
MISSION = "UF-PROJ-9210"
AUTH = {"approved": True, "mission_id": MISSION, "engine_ids": ["M03", "M21", "M14"], "authorization_id": "UF-M21-M14-CI-ACCEPTANCE-9210"}
def components():
    return [{"id": "root", "depends_on": []}, {"id": "library", "depends_on": ["root"]}, {"id": "unused", "depends_on": []}]
def run_graph(items=None, authorization=AUTH, evidence_path="/result/evidence_content"):
    graph = [
        {"id": "prune", "engine_id": "M21", "provides": {"acceptance-evidence": "1", "acceptance-evidence-digest": "1", "acceptance-status": "1"}, "payload": {"components": components() if items is None else items, "roots": ["library"]}},
        {"id": "accept", "depends_on": ["prune"], "engine_id": "M14", "requires": {"acceptance-evidence": "1", "acceptance-evidence-digest": "1", "acceptance-status": "1"},
         "payload": {"acceptance_criteria": ["DEPENDENCY_PRUNING_DECISION_VALID"], "test_results": [{"criterion": "DEPENDENCY_PRUNING_DECISION_VALID", "status": None, "evidence_content": None, "evidence_sha256": None}]},
         "input_bindings": [
             {"from_component": "prune", "source_path": evidence_path, "target_path": "/test_results/0/evidence_content"},
             {"from_component": "prune", "source_path": "/result/evidence_sha256", "target_path": "/test_results/0/evidence_sha256"},
             {"from_component": "prune", "source_path": "/result/acceptance_status", "target_path": "/test_results/0/status"}]}]
    return execute_engine("M03", MISSION, {"operation": "EXECUTE_COMPONENT_GRAPH", "components": graph}, authorization)["result"]
def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--evidence-out", type=Path, required=True); args = parser.parse_args()
    cases = []
    first = run_graph()
    assert first["result"] == "PASS" and first["execution_performed"] is True
    assert [x["engine_id"] for x in first["execution_order"]] == ["M21", "M14"]
    prune = first["component_receipts"]["prune"]["result"]; accept = first["component_receipts"]["accept"]["result"]
    assert prune["retained_components"] == ["library", "root"] and prune["pruned_components"] == ["unused"]
    assert prune["pruning_executed"] is False and prune["behavioral_equivalence_verified"] is False
    assert accept["result"] == "PASS" and accept["passed"] == 1
    cases.append({"case": "M21_DECISION_TO_M14_ACCEPTANCE_WITH_SCOPE_LIMITATIONS", "status": "PASS", "evidence_sha256": prune["evidence_sha256"]})
    replay = run_graph(); rp = replay["component_receipts"]["prune"]["result"]
    assert rp["evidence_content"] == prune["evidence_content"] and rp["evidence_sha256"] == prune["evidence_sha256"]
    cases.append({"case": "M21_M14_DETERMINISTIC_REPLAY", "status": "PASS"})
    invalid = run_graph([{"id": "root", "depends_on": ["missing"]}])
    assert invalid["result"] == "FAIL" and invalid["failed_component"] == "prune" and invalid["downstream_execution_aborted"] is True and "accept" not in invalid["component_receipts"]
    cases.append({"case": "M21_UNKNOWN_DEPENDENCY_NEGATIVE_RECEIPT_AND_M14_ABORT", "status": "PASS"})
    wrong = run_graph(evidence_path="/result/pruned_components")
    assert wrong["resolution_status"] == "BLOCKED" and wrong["execution_performed"] is False
    cases.append({"case": "M03_WRONG_EVIDENCE_POINTER_PREFLIGHT_BLOCK", "status": "PASS"})
    boundary_items = [{"id": "root", "depends_on": []}, {"id": "library", "depends_on": ["root"]}] + [{"id": f"node-{i:04d}", "depends_on": []} for i in range(254)]
    boundary = run_graph(boundary_items)
    assert boundary["result"] == "PASS" and boundary["component_receipts"]["prune"]["result"]["retained_count"] == 2
    cases.append({"case": "M03_M21_EXACT_256_COMPONENT_GRAPH_BOUNDARY", "status": "PASS", "component_count": 256})
    denied = {**AUTH, "engine_ids": ["M03", "M21"], "authorization_id": "UF-M21-M14-DENIED-9210"}
    try: run_graph(authorization=denied); raise AssertionError("M03 executed unauthorized M14")
    except EngineExecutionError: cases.append({"case": "M03_UNAUTHORIZED_M14_DENIED", "status": "PASS"})
    report = {"schema_version": "1.0", "validator": "UF-M03-M21-M14-CROSS-ENGINE-ACCEPTANCE-V1", "result": "PASS" if all(x["status"] == "PASS" for x in cases) else "FAIL",
      "mission_id": MISSION, "engines": ["M03", "M21", "M14"], "cases": cases, "case_count": len(cases),
      "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
      "execution_environment": {"python": sys.version.split()[0], "mode": "bounded-in-process-no-subprocess"},
      "limitations": ["M21 computes a dependency-retention decision; it does not physically remove components.", "Behavioral equivalence is not verified.", "M14 verifies evidence integrity and the declared criterion; it is not an independent attestor.", "This workflow evidence is not external independent validation or product certification."],
      "certification_status": "NOT_CERTIFIED", "independent_validation": "NOT_PERFORMED"}
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False); report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True); args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "case_count": len(cases), "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1
if __name__ == "__main__": raise SystemExit(main())
