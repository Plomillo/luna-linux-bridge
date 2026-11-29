#!/usr/bin/env python3
"""Live M03 -> M10 -> M16 compiler-to-package dependency chain."""
from __future__ import annotations
import argparse, base64, hashlib, json, sys
from pathlib import Path
UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine

MISSION = "UF-PROJ-9290"
AUTH = {"approved": True, "mission_id": MISSION, "engine_ids": ["M03", "M10", "M16"],
        "authorization_id": "UF-M03-M10-M16-CI-ACCEPTANCE-9290"}

def sources(count=1):
    return [{"path": f"pkg/module_{i:02d}.py", "content": f"VALUE_{i} = {i + 42}\n"} for i in range(count)]

def run_graph(source_files, authorization=AUTH, source_path=None):
    files = [{"path": f"module_{i:02d}.pyc", "content_base64": ""} for i in range(len(source_files))]
    bindings = [{"from_component": "compiler",
                 "source_path": source_path if source_path is not None else f"/result/artifacts/{i}/bytecode_base64",
                 "target_path": f"/files/{i}/content_base64"} for i in range(len(source_files))]
    graph = [
        {"id": "compiler", "engine_id": "M10", "provides": {"python-bytecode": "1"},
         "payload": {"sources": source_files}},
        {"id": "package", "engine_id": "M16", "depends_on": ["compiler"],
         "requires": {"python-bytecode": "1"},
         "payload": {"files": files},
         "input_bindings": bindings},
    ]
    return execute_engine("M03", MISSION, {"operation": "EXECUTE_COMPONENT_GRAPH", "components": graph},
                          authorization)["result"]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    cases = []
    first = run_graph(sources())
    assert first["result"] == "PASS" and first["execution_performed"] is True
    assert [item["component_id"] for item in first["execution_order"]] == ["compiler", "package"]
    compiler = first["component_receipts"]["compiler"]["result"]
    package = first["component_receipts"]["package"]["result"]
    assert compiler["result"] == "PASS" and compiler["compiled_count"] == 1
    assert package["file_count"] == 1 and package["reproducible_metadata"] is True
    cases.append({"case": "M03_M10_M16_POSITIVE_COMPILER_TO_PACKAGE_INTEGRATION", "status": "PASS",
                  "package_sha256": package["package_sha256"]})

    replay = run_graph(sources())
    replay_package = replay["component_receipts"]["package"]["result"]
    assert replay_package["package_sha256"] == package["package_sha256"]
    assert replay["component_receipts"]["compiler"]["result"]["artifacts"][0]["bytecode_sha256"] == compiler["artifacts"][0]["bytecode_sha256"]
    cases.append({"case": "M03_M10_M16_DETERMINISTIC_REPLAY", "status": "PASS"})

    negative = run_graph([{"path": "broken.py", "content": "def broken(:\n"}])
    assert negative["result"] == "FAIL" and negative["failed_component"] == "compiler"
    assert negative["downstream_execution_aborted"] is True and "package" not in negative["component_receipts"]
    cases.append({"case": "M10_SYNTAX_FAILURE_ABORTS_M16_PACKAGE", "status": "PASS"})

    boundary = run_graph(sources(32))
    assert boundary["result"] == "PASS"
    assert boundary["component_receipts"]["compiler"]["result"]["compiled_count"] == 32
    assert boundary["component_receipts"]["package"]["result"]["file_count"] == 32
    cases.append({"case": "M10_EXACT_32_SOURCE_BOUNDARY_TO_M16", "status": "PASS"})

    wrong = run_graph(sources(), source_path="/result/compile_diagnostics/0")
    assert wrong["resolution_status"] == "BLOCKED" and wrong["execution_performed"] is False
    cases.append({"case": "M03_WRONG_CAPABILITY_POINTER_PREFLIGHT_BLOCK", "status": "PASS"})

    denied = {**AUTH, "engine_ids": ["M03", "M10"], "authorization_id": "UF-M16-DENIED-9290"}
    try:
        run_graph(sources(), authorization=denied)
        raise AssertionError("M03 executed unauthorized M16")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M16_DENIED", "status": "PASS"})

    report = {"schema_version": "1.0", "validator": "UF-M03-M10-M16-CROSS-ENGINE-ACCEPTANCE-V1",
              "result": "PASS" if all(item["status"] == "PASS" for item in cases) else "FAIL",
              "mission_id": MISSION, "engines": ["M03", "M10", "M16"], "cases": cases, "case_count": len(cases),
              "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
              "execution_environment": {"python": sys.version.split()[0], "mode": "bounded-in-process-no-subprocess"},
              "limitations": ["M10 compiles bounded Python source to hash-based bytecode; it does not execute the source.",
                              "M16 creates a deterministic package; it does not deploy or run the package.",
                              "M03 authorization and capability resolution are not G23 independent validation.",
                              "This chain is bounded engine integration evidence, not product certification."],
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
