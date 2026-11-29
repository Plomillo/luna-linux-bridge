#!/usr/bin/env python3
"""Execute and attest the bounded M03 -> M10 -> M16 capability handoff."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_execution import execute_engine


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path)
    args = parser.parse_args()

    mission_id = "UF-M03-CI-ACCEPTANCE"
    authorization = {
        "approved": True,
        "mission_id": mission_id,
        "engine_ids": ["M03", "M10", "M16"],
        "authorization_id": "UF-M03-CI-AUTH-001",
    }
    components = [
        {
            "id": "compiler",
            "depends_on": [],
            "engine_id": "M10",
            "provides": {"python-bytecode": "1"},
            "payload": {"sources": [{"path": "module.py", "content": "VALUE = 42\n"}]},
        },
        {
            "id": "package",
            "depends_on": ["compiler"],
            "engine_id": "M16",
            "requires": {"python-bytecode": "1"},
            "payload": {"files": [{"path": "module.pyc", "content_base64": ""}]},
            "input_bindings": [{
                "from_component": "compiler",
                "source_path": "/result/artifacts/0/bytecode_base64",
                "target_path": "/files/0/content_base64",
            }],
        },
    ]

    resolution = execute_engine(
        "M03", mission_id,
        {"operation": "RESOLVE_DEPENDENCIES", "components": components},
        authorization,
    )
    resolved = resolution["result"]
    if (
        resolved.get("resolution_status") != "RESOLVED"
        or resolved.get("capability_status") != "SATISFIED"
        or resolved.get("execution_performed") is not False
    ):
        raise SystemExit(f"M03 capability resolution failed: {json.dumps(resolved, sort_keys=True)}")

    execution = execute_engine(
        "M03", mission_id,
        {"operation": "EXECUTE_COMPONENT_GRAPH", "components": components},
        authorization,
    )
    executed = execution["result"]
    if (
        executed.get("result") != "PASS"
        or executed.get("execution_performed") is not True
        or executed.get("executed_component_count") != 2
        or executed.get("capability_status") != "SATISFIED"
    ):
        raise SystemExit(f"M03 live component execution failed: {json.dumps(executed, sort_keys=True)}")

    package_receipt = executed["component_receipts"]["package"]
    package_sha = package_receipt["result"].get("package_sha256")
    registry = executed["runtime_capability_registry"]
    capability_checks = executed["runtime_capability_checks"]
    if not isinstance(package_sha, str) or len(package_sha) != 64:
        raise SystemExit("M03 M16 package result lacks a SHA-256 digest")
    if registry.get("registered_engine_count") != 27 or len(registry.get("registry_sha256", "")) != 64:
        raise SystemExit("M03 runtime capability registry is incomplete or unhashed")
    if not capability_checks or any(item.get("status") != "SATISFIED" for item in capability_checks):
        raise SystemExit("M03 runtime capability checks are not all SATISFIED")

    report = {
        "acceptance_status": "PASS",
        "mission_id": mission_id,
        "source_commit": os.environ.get("GITHUB_SHA"),
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
        "workflow_run_number": os.environ.get("GITHUB_RUN_NUMBER"),
        "registry_version": registry["version"],
        "registered_engine_count": registry["registered_engine_count"],
        "registered_capability_count": registry["registered_capability_count"],
        "registry_sha256": registry["registry_sha256"],
        "resolution_status": resolved["resolution_status"],
        "capability_status": resolved["capability_status"],
        "resolution_receipt_sha256": resolution["receipt_sha256"],
        "execution_status": executed["result"],
        "execution_performed": executed["execution_performed"],
        "execution_order": executed["execution_order"],
        "execution_receipt_sha256": execution["receipt_sha256"],
        "component_receipt_sha256": {
            component_id: receipt["receipt_sha256"]
            for component_id, receipt in executed["component_receipts"].items()
        },
        "package_sha256": package_sha,
        "runtime_capability_checks": capability_checks,
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    encoded = json.dumps(report, sort_keys=True, indent=2) + "\n"
    print(encoded, end="")
    if args.evidence_out:
        args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
        args.evidence_out.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
