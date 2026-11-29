#!/usr/bin/env python3
"""Live M03 execution chains from M12/M18 diagnostic engines into M14 acceptance."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine
from runtime.telemetry import ZERO_HASH, _digest

MISSION = "UF-PROJ-9280"
AUTH = {"approved": True, "mission_id": MISSION, "engine_ids": ["M03", "M12", "M14", "M18"],
        "authorization_id": "UF-M12-M18-M14-CI-ACCEPTANCE-9280"}
CAPABILITIES = {"acceptance-evidence": "1", "acceptance-evidence-digest": "1", "acceptance-status": "1"}

def ledger_events():
    trace = "a" * 32
    events = []
    previous = ZERO_HASH
    names = ["pipeline.started", "pipeline.functional_completed", "pipeline.readback_validated", "pipeline.integrity_validated"]
    results = ["STARTED", "PASS", "PASS", "PASS"]
    for index, (name, result) in enumerate(zip(names, results), start=1):
        record = {
            "schema_version": "1.0", "sequence": index, "timestamp": f"2026-11-29T16:00:0{index}Z",
            "trace_id": trace, "event_type": name, "mission_id": MISSION,
            "operation": "BUILD_PACKAGE", "authorization_id": "UF-TELEMETRY-ACCEPTANCE-9280",
            "result": result, "duration_ms": index * 5, "metadata": {},
            "previous_event_sha256": previous,
        }
        record["event_sha256"] = _digest(record)
        previous = record["event_sha256"]
        events.append(record)
    return events

def payloads():
    return {
        "M12": {"observed_failure": "generated test failure", "log_lines": ["AssertionError: test failed in bounded fixture"]},
        "M18": {"operation": "VERIFY_OPERATIONAL_LEDGER", "events": ledger_events()},
    }

def boundary_payload(engine_id):
    if engine_id == "M12":
        return {"observed_failure": "maximum log batch", "log_lines": ["ordinary diagnostic line"] * 2000}
    return {"operation": "VERIFY_OPERATIONAL_LEDGER", "events": ledger_events()}

def negative_payload(engine_id):
    if engine_id == "M12":
        return {"observed_failure": "missing logs", "log_lines": []}
    events = ledger_events()
    events[1]["metadata"] = {"tampered": True}
    return {"operation": "VERIFY_OPERATIONAL_LEDGER", "events": events}

def run_graph(engine_id, payload, authorization=AUTH, evidence_path="/result/evidence_content"):
    graph = [
        {"id": "diagnostic", "engine_id": engine_id, "provides": CAPABILITIES, "payload": payload},
        {"id": "accept", "depends_on": ["diagnostic"], "engine_id": "M14", "requires": CAPABILITIES,
         "payload": {"acceptance_criteria": [f"{engine_id}_DIAGNOSTIC_EVIDENCE_VALID"],
                     "test_results": [{"criterion": f"{engine_id}_DIAGNOSTIC_EVIDENCE_VALID", "status": None,
                                       "evidence_content": None, "evidence_sha256": None}]},
         "input_bindings": [
             {"from_component": "diagnostic", "source_path": evidence_path, "target_path": "/test_results/0/evidence_content"},
             {"from_component": "diagnostic", "source_path": "/result/evidence_sha256", "target_path": "/test_results/0/evidence_sha256"},
             {"from_component": "diagnostic", "source_path": "/result/acceptance_status", "target_path": "/test_results/0/status"}]}]
    return execute_engine("M03", MISSION, {"operation": "EXECUTE_COMPONENT_GRAPH", "components": graph}, authorization)["result"]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    source_payloads, cases = payloads(), []
    for engine_id in ("M12", "M18"):
        first = run_graph(engine_id, source_payloads[engine_id])
        assert first["result"] == "PASS" and first["execution_performed"] is True
        assert [item["engine_id"] for item in first["execution_order"]] == [engine_id, "M14"]
        source = first["component_receipts"]["diagnostic"]["result"]
        accepted = first["component_receipts"]["accept"]["result"]
        assert source["acceptance_status"] == "PASS" and len(source["evidence_sha256"]) == 64
        assert accepted["result"] == "PASS" and accepted["passed"] == 1
        if engine_id == "M12":
            assert source["root_cause_status"] == "UNCONFIRMED" and source["repair_applied"] is False
        else:
            assert source["verification_status"] == "PASS" and source["complete_trace_count"] == 1
        cases.append({"case": f"{engine_id}_TO_M14_POSITIVE_INTEGRATION", "status": "PASS", "evidence_sha256": source["evidence_sha256"]})

        replay = run_graph(engine_id, source_payloads[engine_id])
        replay_source = replay["component_receipts"]["diagnostic"]["result"]
        assert replay_source["evidence_content"] == source["evidence_content"]
        assert replay_source["evidence_sha256"] == source["evidence_sha256"]
        cases.append({"case": f"{engine_id}_DETERMINISTIC_EVIDENCE_REPLAY", "status": "PASS"})

        negative = run_graph(engine_id, negative_payload(engine_id))
        assert negative["result"] == "FAIL" and negative["failed_component"] == "diagnostic"
        assert negative["downstream_execution_aborted"] is True and "accept" not in negative["component_receipts"]
        cases.append({"case": f"{engine_id}_MALFORMED_DIAGNOSTIC_INPUT_FAIL_CLOSED", "status": "PASS"})

        boundary = run_graph(engine_id, boundary_payload(engine_id))
        assert boundary["result"] == "PASS"
        cases.append({"case": f"{engine_id}_MAXIMUM_OR_MINIMUM_VALID_BOUNDARY", "status": "PASS"})

        wrong = run_graph(engine_id, source_payloads[engine_id], evidence_path="/result/telemetry_sha256")
        assert wrong["resolution_status"] == "BLOCKED" and wrong["execution_performed"] is False
        cases.append({"case": f"{engine_id}_WRONG_EVIDENCE_POINTER_PREFLIGHT_BLOCK", "status": "PASS"})

        denied = {**AUTH, "engine_ids": ["M03", engine_id], "authorization_id": f"UF-{engine_id}-M14-DENIED-9280"}
        try:
            run_graph(engine_id, source_payloads[engine_id], authorization=denied)
            raise AssertionError("M03 executed unauthorized M14")
        except EngineExecutionError:
            cases.append({"case": f"{engine_id}_UNAUTHORIZED_M14_DENIED", "status": "PASS"})

    report = {"schema_version": "1.0", "validator": "UF-M12-M18-M14-CROSS-ENGINE-ACCEPTANCE-V1",
              "result": "PASS" if all(item["status"] == "PASS" for item in cases) else "FAIL",
              "mission_id": MISSION, "engines": ["M03", "M12", "M14", "M18"], "cases": cases, "case_count": len(cases),
              "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
              "execution_environment": {"python": sys.version.split()[0], "mode": "bounded-in-process-no-subprocess"},
              "limitations": ["M12 performs read-only heuristic log triage; root cause remains unconfirmed and no repair is applied.",
                              "M18 validates a bounded hash-chained lifecycle ledger; this does not provide remote/WORM storage.",
                              "M14 verifies evidence integrity and declared criteria; it is not G23 independent validation.",
                              "This chain is bounded engine integration evidence, not product certification."],
              "certification_status": "NOT_CERTIFIED", "independent_validation": "NOT_PERFORMED"}
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "case_count": len(cases), "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
