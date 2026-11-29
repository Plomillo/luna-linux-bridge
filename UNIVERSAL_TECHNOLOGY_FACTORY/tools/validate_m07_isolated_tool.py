#!/usr/bin/env python3
"""Live M07 registered-tool invocation inside the digest-pinned Docker boundary."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


def run(evidence_out: Path) -> dict:
    image = os.environ.get("UF_ACCEPTANCE_SANDBOX_IMAGE", "")
    if "@sha256:" not in image:
        raise RuntimeError("M07 requires a digest-pinned acceptance image")
    mission = "UF-PROJ-9907"
    authorization = {
        "approved": True,
        "mission_id": mission,
        "engine_ids": ["M07"],
        "authorization_id": "UF-M07-CI-LIVE-TOOL-001",
        "operation": "EXECUTE_REGISTERED_TOOL",
        "tool_ids": ["PYTHON_UNITTEST_DISCOVERY"],
    }
    with tempfile.TemporaryDirectory(prefix="uf-live-m07-") as temp:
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
        result = execute_engine("M07", mission, {
            "operation": "EXECUTE_REGISTERED_TOOL",
            "tool_id": "PYTHON_UNITTEST_DISCOVERY",
            "workspace_path": str(workspace),
            "timeout_seconds": 30,
        }, authorization)
        tool = result["result"]
        if tool.get("result") != "PASS" or tool.get("tool_invoked") is not True:
            raise RuntimeError("M07 registered tool execution did not PASS")
        if tool.get("image") != image or tool.get("execution_boundary") != "UF-DOCKER-ACCEPTANCE-V1":
            raise RuntimeError("M07 execution did not bind the configured immutable image and runner")
        if tool.get("exit_code") != 0 or tool.get("isolation_controls", {}).get("network") != "NONE":
            raise RuntimeError("M07 isolation policy or tool exit status did not verify")
        if "UF_TESTS_RUN=2" not in tool.get("stdout", ""):
            raise RuntimeError("M07 isolated tool did not execute both registered acceptance tests")
        denied = False
        try:
            execute_engine("M07", mission, {
                "operation": "EXECUTE_REGISTERED_TOOL",
                "tool_id": "UNREGISTERED_SHELL",
                "workspace_path": str(workspace),
                "timeout_seconds": 30,
            }, authorization)
        except EngineExecutionError:
            denied = True
        if not denied:
            raise RuntimeError("M07 executed an unregistered tool")
        report = {
            "schema_version": "1.0",
            "evidence_type": "UF-M07-LIVE-ISOLATED-TOOL-ACCEPTANCE-V1",
            "mission_id": mission,
            "tool_id": tool["tool_id"],
            "tool_invoked": tool["tool_invoked"],
            "result": tool["result"],
            "execution_boundary": tool["execution_boundary"],
            "image": tool["image"],
            "exit_code": tool["exit_code"],
            "stdout_sha256": tool["stdout_sha256"],
            "stderr_sha256": tool["stderr_sha256"],
            "isolation_controls": tool["isolation_controls"],
            "two_tests_executed": True,
            "unregistered_tool_denied": denied,
            "runner_receipt_sha256": result["receipt_sha256"],
            "certification_status": "NOT_CERTIFIED",
            "limitations": [
                "The registered tool set contains only Python unittest discovery.",
                "Docker isolation does not prove resistance to daemon or host-kernel compromise.",
                "This single tool witness is not complete M07 or UF certification.",
            ],
        }
    evidence_out.parent.mkdir(parents=True, exist_ok=True)
    evidence_out.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.evidence_out)
    print(json.dumps({
        "result": report["result"],
        "tool_id": report["tool_id"],
        "execution_boundary": report["execution_boundary"],
        "two_tests_executed": report["two_tests_executed"],
        "unregistered_tool_denied": report["unregistered_tool_denied"],
        "certification_status": report["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
