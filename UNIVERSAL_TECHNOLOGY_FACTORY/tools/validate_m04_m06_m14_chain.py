#!/usr/bin/env python3
"""Live M03 execution chains from M04-M06 build/integrity engines into M14."""
from __future__ import annotations
import argparse, base64, hashlib, json, sys
from pathlib import Path
UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine

MISSION = "UF-PROJ-9285"
AUTH = {"approved": True, "mission_id": MISSION, "engine_ids": ["M03", "M04", "M05", "M06", "M14"],
        "authorization_id": "UF-M04-M06-M14-CI-ACCEPTANCE-9285"}
CAPABILITIES = {"acceptance-evidence": "1", "acceptance-evidence-digest": "1", "acceptance-status": "1"}

def payloads():
    return {
        "M04": {"files": [{"path": "src/app.py", "content": "VALUE = 7\n"}, {"path": "README.md", "content": "bounded build fixture\n"}]},
        "M05": {"operation": "BUILD_NEWC_INITRAMFS", "entries": [
            {"path": "init", "type": "file", "mode": 0o755,
             "content_base64": base64.b64encode(b"#!/bin/sh\nexit 0\n").decode("ascii")}]},
        "M06": {"model_config": {"model_id": "fixture-model", "revision": "1"},
                "artifacts": [{"name": "model.json", "content_base64": base64.b64encode(b'{"weights":[1,2,3]}').decode("ascii"),
                               "sha256": hashlib.sha256(b'{"weights":[1,2,3]}').hexdigest()}]},
    }

def boundary_payload(engine_id):
    if engine_id == "M04":
        files = [{"path": "src/main.py", "content": "VALUE = 1\n"}]
        files.extend({"path": f"docs/file-{i:03d}.txt", "content": "x"} for i in range(127))
        return {"files": files}
    if engine_id == "M05":
        entries = [{"path": "init", "type": "file", "mode": 0o755,
                    "content_base64": base64.b64encode(b"#!/bin/sh\nexit 0\n").decode("ascii")}]
        entries.extend({"path": f"dir-{i:04d}", "type": "directory", "mode": 0o755} for i in range(4095))
        return {"operation": "BUILD_NEWC_INITRAMFS", "entries": entries}
    artifacts = []
    for i in range(64):
        raw = f"artifact-{i:02d}".encode("ascii")
        artifacts.append({"name": f"weights/{i:02d}.bin", "content_base64": base64.b64encode(raw).decode("ascii"),
                          "sha256": hashlib.sha256(raw).hexdigest()})
    return {"model_config": {"model_id": "boundary-model", "revision": "1"}, "artifacts": artifacts}

def negative_payload(engine_id):
    if engine_id == "M04":
        return {"files": [{"path": "src/bad.py", "content": "def broken(:\n"}]}
    if engine_id == "M05":
        return {"operation": "BUILD_NEWC_INITRAMFS", "entries": [
            {"path": "etc", "type": "directory", "mode": 0o755}]}
    return {"model_config": {"model_id": "tampered-model"},
            "artifacts": [{"name": "model.bin", "content_base64": base64.b64encode(b"actual").decode("ascii"),
                           "sha256": hashlib.sha256(b"expected").hexdigest()}]}

def run_graph(engine_id, payload, authorization=AUTH, evidence_path="/result/evidence_content"):
    graph = [
        {"id": "build", "engine_id": engine_id, "provides": CAPABILITIES, "payload": payload},
        {"id": "accept", "depends_on": ["build"], "engine_id": "M14", "requires": CAPABILITIES,
         "payload": {"acceptance_criteria": [f"{engine_id}_BOUNDED_OPERATION_VALID"],
                     "test_results": [{"criterion": f"{engine_id}_BOUNDED_OPERATION_VALID", "status": None,
                                       "evidence_content": None, "evidence_sha256": None}]},
         "input_bindings": [
             {"from_component": "build", "source_path": evidence_path, "target_path": "/test_results/0/evidence_content"},
             {"from_component": "build", "source_path": "/result/evidence_sha256", "target_path": "/test_results/0/evidence_sha256"},
             {"from_component": "build", "source_path": "/result/chain_acceptance_status" if engine_id == "M04" else "/result/acceptance_status", "target_path": "/test_results/0/status"}]}]
    return execute_engine("M03", MISSION, {"operation": "EXECUTE_COMPONENT_GRAPH", "components": graph}, authorization)["result"]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    source_payloads, cases = payloads(), []
    for engine_id in ("M04", "M05", "M06"):
        first = run_graph(engine_id, source_payloads[engine_id])
        assert first["result"] == "PASS" and first["execution_performed"] is True
        assert [item["engine_id"] for item in first["execution_order"]] == [engine_id, "M14"]
        source = first["component_receipts"]["build"]["result"]
        accepted = first["component_receipts"]["accept"]["result"]
        assert (source["chain_acceptance_status"] == "PASS" if engine_id == "M04" else source["acceptance_status"] == "PASS")\n        assert len(source["evidence_sha256"]) == 64
        assert accepted["result"] == "PASS" and accepted["passed"] == 1
        if engine_id == "M04":
            assert source["source_bundle_created"] is True and source["product_tests_executed"] is False
            assert source["acceptance_status"] == "PENDING_ISOLATED_PRODUCT_ACCEPTANCE"
            assert source["chain_acceptance_status"] == "PASS"
        elif engine_id == "M05":
            assert source["os_image_built"] is True and source["bootability_verified"] is False
        else:
            assert source["integrity_status"] == "PASS" and source["model_quality_validated"] is False
        cases.append({"case": f"{engine_id}_TO_M14_POSITIVE_INTEGRATION", "status": "PASS", "evidence_sha256": source["evidence_sha256"]})

        replay = run_graph(engine_id, source_payloads[engine_id])
        replay_source = replay["component_receipts"]["build"]["result"]
        assert replay_source["evidence_content"] == source["evidence_content"]
        assert replay_source["evidence_sha256"] == source["evidence_sha256"]
        cases.append({"case": f"{engine_id}_DETERMINISTIC_EVIDENCE_REPLAY", "status": "PASS"})

        negative = run_graph(engine_id, negative_payload(engine_id))
        assert negative["result"] == "FAIL" and negative["failed_component"] == "build"
        assert negative["downstream_execution_aborted"] is True and "accept" not in negative["component_receipts"]
        cases.append({"case": f"{engine_id}_INVALID_BUILD_OR_INTEGRITY_NEGATIVE", "status": "PASS"})

        boundary = run_graph(engine_id, boundary_payload(engine_id))
        assert boundary["result"] == "PASS"
        cases.append({"case": f"{engine_id}_MAXIMUM_DECLARED_INPUT_BOUNDARY", "status": "PASS"})

        wrong = run_graph(engine_id, source_payloads[engine_id], evidence_path="/result/manifest_sha256")
        assert wrong["resolution_status"] == "BLOCKED" and wrong["execution_performed"] is False
        cases.append({"case": f"{engine_id}_WRONG_EVIDENCE_POINTER_PREFLIGHT_BLOCK", "status": "PASS"})

        denied = {**AUTH, "engine_ids": ["M03", engine_id], "authorization_id": f"UF-{engine_id}-M14-DENIED-9285"}
        try:
            run_graph(engine_id, source_payloads[engine_id], authorization=denied)
            raise AssertionError("M03 executed unauthorized M14")
        except EngineExecutionError:
            cases.append({"case": f"{engine_id}_UNAUTHORIZED_M14_DENIED", "status": "PASS"})

    report = {"schema_version": "1.0", "validator": "UF-M04-M06-M14-CROSS-ENGINE-ACCEPTANCE-V1",
              "result": "PASS" if all(item["status"] == "PASS" for item in cases) else "FAIL",
              "mission_id": MISSION, "engines": ["M03", "M04", "M05", "M06", "M14"],
              "cases": cases, "case_count": len(cases),
              "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
              "execution_environment": {"python": sys.version.split()[0], "mode": "bounded-in-process-no-subprocess"},
              "limitations": ["M04 verifies deterministic source bundling and M10 compilation; product tests are not run by this chain.",
                              "M05 builds a newc initramfs; kernel bootability is not asserted by this chain.",
                              "M06 verifies artifact byte integrity; it does not validate model quality or training.",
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
