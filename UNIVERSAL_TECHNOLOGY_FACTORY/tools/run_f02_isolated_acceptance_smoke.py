"""Live F02 end-to-end smoke proving digest-pinned isolated product acceptance.

This is an operational acceptance witness, not a UF certification decision.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))

from runtime.uf_factory import manufacture_python_software
from runtime.orchestrator import run_product_pipeline


def _make_container_readable(workspace: Path, temporary_root: Path) -> None:
    """Expose only this disposable test project as read-only-readable to UID 65534."""
    temporary_root.chmod(0o755)
    for current, directories, files in os.walk(workspace, followlinks=False):
        current_path = Path(current)
        if current_path.is_symlink():
            raise RuntimeError("symlink encountered while preparing isolated smoke workspace")
        current_path.chmod(0o755)
        for name in directories:
            child = current_path / name
            if child.is_symlink():
                raise RuntimeError("symlink directory rejected in isolated smoke workspace")
            child.chmod(0o755)
        for name in files:
            child = current_path / name
            if child.is_symlink() or not child.is_file():
                raise RuntimeError("non-regular file rejected in isolated smoke workspace")
            child.chmod(0o644)


def run(evidence_out: Path) -> dict[str, Any]:
    image = os.environ.get("UF_ACCEPTANCE_SANDBOX_IMAGE", "")
    if "@sha256:" not in image:
        raise RuntimeError("digest-pinned UF_ACCEPTANCE_SANDBOX_IMAGE is not configured")
    mission = {
        "mission_id": "UF-PROJ-9901",
        "title": "Live isolated acceptance smoke",
        "objective": "Manufacture and verify a deterministic Python product in an isolated container",
        "operation": "manufacture",
        "product_families": ["F02"],
        "knowledge_domains": ["D01"],
        "acceptance_criteria": ["CLI starts", "Generated product tests pass"],
        "constraints": ["No execution outside the authorized read-only acceptance container"],
    }
    authorization = {
        "approved": True,
        "mission_id": mission["mission_id"],
        "operation": "VERIFY_PYTHON_PRODUCT",
        "authorization_id": "UF-CI-LIVE-ISOLATED-F02-ACCEPTANCE",
    }
    with tempfile.TemporaryDirectory(prefix="uf-live-f02-") as temp:
        temporary_root = Path(temp)
        workspace = manufacture_python_software(mission, temporary_root / "workspaces")
        _make_container_readable(workspace, temporary_root)
        receipt = run_product_pipeline(
            workspace, "VERIFY_PYTHON_PRODUCT", authorization, timeout_seconds=90
        )
        functional_path = workspace / "evidence" / "python-pipeline-receipt.json"
        functional = json.loads(functional_path.read_text(encoding="utf-8"))
        independent_path = workspace / "evidence" / "independent-validation-report.json"
        independent = json.loads(independent_path.read_text(encoding="utf-8"))
        integrity_path = workspace / "evidence" / "workspace-validation.json"
        integrity = json.loads(integrity_path.read_text(encoding="utf-8"))
        if receipt.get("result") != "PASS":
            raise RuntimeError("F02 orchestration did not PASS")
        if functional.get("acceptance_image") != image:
            raise RuntimeError("functional receipt does not bind the configured digest-pinned image")
        if functional.get("execution_boundary") != "UF-DOCKER-ACCEPTANCE-V1":
            raise RuntimeError("functional receipt does not identify the isolated runner")
        if functional.get("tests_run", 0) < 1:
            raise RuntimeError("isolated runner discovered no product tests")
        if independent.get("result") != "PASS" or integrity.get("result") != "PASS":
            raise RuntimeError("independent readback or workspace integrity did not PASS")
        report = {
            "schema_version": "1.0",
            "evidence_type": "UF-LIVE-DIGEST-PINNED-F02-ACCEPTANCE-V1",
            "mission_id": mission["mission_id"],
            "operation": "VERIFY_PYTHON_PRODUCT",
            "result": "PASS",
            "acceptance_image": image,
            "execution_boundary": functional["execution_boundary"],
            "tests_run": functional["tests_run"],
            "runner_output": functional["runner_output"],
            "artifact": functional["artifact"],
            "functional_receipt_sha256": functional["receipt_sha256"],
            "independent_validation": {
                "result": independent["result"],
                "report_sha256": independent["report_sha256"],
                "validator": independent["validator"],
                "checked_output_count": independent["checked_output_count"],
            },
            "workspace_integrity": {
                "result": integrity["result"],
                "checked_artifact_count": len(integrity["checked_artifacts"]),
            },
            "orchestrator_receipt_sha256": receipt["receipt_sha256"],
            "certification_status": "NOT_CERTIFIED",
            "limitations": [
                "This proves one live F02 acceptance execution in the stated container, not all 27 engine contracts.",
                "Container isolation does not prove resistance to Docker daemon, runtime or host-kernel compromise.",
                "The witness is not an independent organizational certification or UF product certificate.",
            ],
        }
    evidence_out.parent.mkdir(parents=True, exist_ok=True)
    evidence_out.write_text(json.dumps(report, sort_keys=True, indent=2) + "\\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.evidence_out)
    print(json.dumps({
        "result": report["result"],
        "mission_id": report["mission_id"],
        "acceptance_image": report["acceptance_image"],
        "tests_run": report["tests_run"],
        "functional_receipt_sha256": report["functional_receipt_sha256"],
        "independent_validation": report["independent_validation"]["result"],
        "workspace_integrity": report["workspace_integrity"]["result"],
        "certification_status": report["certification_status"],
        "evidence_path": str(args.evidence_out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
