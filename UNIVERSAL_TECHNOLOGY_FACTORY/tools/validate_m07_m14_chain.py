#!/usr/bin/env python3
"""Live M03-orchestrated M07 isolated tool execution -> M14 evidence acceptance."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


MISSION = "UF-PROJ-9070"
AUTH = {
    "approved": True,
    "mission_id": MISSION,
    "engine_ids": ["M03", "M07", "M14"],
    "authorization_id": "UF-M07-M14-CI-ACCEPTANCE-9070",
    "operation": "EXECUTE_REGISTERED_TOOL",
    "tool_ids": ["PYTHON_UNITTEST_DISCOVERY"],
}


def graph(workspace: Path, *, tool_id: str = "PYTHON_UNITTEST_DISCOVERY",
          evidence_path: str = "/result/evidence_content") -> list[dict]:
    return [
        {
            "id": "execute-tool",
            "depends_on": [],
            "engine_id": "M07",
            "provides": {
                "acceptance-evidence": "1",
                "acceptance-evidence-digest": "1",
            },
            "payload": {
                "operation": "EXECUTE_REGISTERED_TOOL",
                "tool_id": tool_id,
                "workspace_path": str(workspace),
                "timeout_seconds": 30,
            },
        },
        {
            "id": "evaluate-acceptance",
            "depends_on": ["execute-tool"],
            "engine_id": "M14",
            "requires": {
                "acceptance-evidence": "1",
                "acceptance-evidence-digest": "1",
            },
            "payload": {
                "acceptance_criteria": ["isolated-registered-tool-pass"],
                "test_results": [{
                    "criterion": "isolated-registered-tool-pass",
                    "status": "PASS",
                    "evidence_content": None,
                    "evidence_sha256": None,
                }],
            },
            "input_bindings": [
                {
                    "from_component": "execute-tool",
                    "source_path": evidence_path,
                    "target_path": "/test_results/0/evidence_content",
                },
                {
                    "from_component": "execute-tool",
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
    image = os.environ.get("UF_ACCEPTANCE_SANDBOX_IMAGE", "")
    if "@sha256:" not in image:
        raise RuntimeError("M07->M14 chain requires a digest-pinned acceptance image")

    cases: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="uf-m07-m14-") as temp:
        root = Path(temp)
        workspace = root / "workspace"
        (workspace / "src").mkdir(parents=True)
        (workspace / "tests").mkdir()
        (workspace / "src" / "sample.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (workspace / "tests" / "test_sample.py").write_text(
            "import unittest\nfrom sample import add\n"
            "class ToolAcceptance(unittest.TestCase):\n"
            "    def test_add(self): self.assertEqual(add(2, 3), 5)\n"
            "    def test_boundary(self): self.assertEqual(add(0, 0), 0)\n"
            "if __name__ == '__main__': unittest.main()\n",
            encoding="utf-8",
        )
        root.chmod(0o755)
        workspace.chmod(0o755)
        (workspace / "src").chmod(0o755)
        (workspace / "tests").chmod(0o755)

        first = run_graph(graph(workspace))
        assert first["result"] == "PASS" and first["execution_performed"] is True
        assert [item["engine_id"] for item in first["execution_order"]] == ["M07", "M14"]
        tool = first["component_receipts"]["execute-tool"]["result"]
        acceptance = first["component_receipts"]["evaluate-acceptance"]["result"]
        assert tool["result"] == "PASS" and tool["tool_invoked"] is True
        assert tool["image"] == image and tool["execution_boundary"] == "UF-DOCKER-ACCEPTANCE-V1"
        assert tool["exit_code"] == 0 and "UF_TESTS_RUN=2" in tool["stdout"]
        assert tool["isolation_controls"]["network"] == "NONE"
        assert tool["evidence_sha256"] == hashlib.sha256(tool["evidence_content"].encode("utf-8")).hexdigest()
        assert acceptance["result"] == "PASS" and acceptance["passed"] == 1
        cases.append({
            "case": "M03_M07_DIGEST_PINNED_ISOLATED_TOOL_TO_M14_ACCEPTANCE",
            "status": "PASS",
            "image": tool["image"],
            "tool_tests_executed": 2,
            "evidence_sha256": tool["evidence_sha256"],
            "acceptance_passed": acceptance["passed"],
        })

        unregistered = run_graph(graph(workspace, tool_id="UNREGISTERED_SHELL"))
        assert unregistered["result"] == "FAIL"
        assert unregistered["failed_component"] == "execute-tool"
        assert unregistered["downstream_execution_aborted"] is True
        assert unregistered["component_receipts"]["execute-tool"]["result"]["error_type"] == "ENGINE_EXECUTION_REJECTED"
        assert "evaluate-acceptance" not in unregistered["component_receipts"]
        cases.append({
            "case": "M07_UNREGISTERED_TOOL_REJECTED_AND_M14_ABORTED",
            "status": "PASS",
            "downstream_execution_aborted": unregistered["downstream_execution_aborted"],
        })

        wrong_pointer = run_graph(graph(workspace, evidence_path="/result/stdout"))
        assert wrong_pointer["resolution_status"] == "BLOCKED"
        assert wrong_pointer["execution_performed"] is False
        cases.append({
            "case": "M03_WRONG_M07_EVIDENCE_POINTER_BLOCKED",
            "status": "PASS",
            "unresolved_capabilities": wrong_pointer.get("unresolved_capabilities", []),
        })

        try:
            run_graph(graph(workspace), {
                **AUTH,
                "engine_ids": ["M03", "M07"],
                "authorization_id": "UF-M07-M14-OMITTED-ENGINE-9070",
            })
            raise AssertionError("M03 executed an unauthorized M14 component")
        except EngineExecutionError:
            cases.append({"case": "M03_UNAUTHORIZED_M14_DENIED", "status": "PASS"})

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M07-M14-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(case["status"] == "PASS" for case in cases) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M07", "M14"],
        "cases": cases,
        "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {
            "python": sys.version.split()[0],
            "mode": "M03-orchestrated-digest-pinned-Docker",
            "image": image,
        },
        "limitations": [
            "The registered tool set contains only Python unittest discovery.",
            "The two test cases are synthetic fixtures, not a complete product test suite.",
            "Docker isolation does not prove resistance to daemon or host-kernel compromise.",
            "M14 verifies evidence integrity; it does not independently attest the M07 evidence producer.",
            "This workflow evidence is not complete M07 or UF certification.",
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
