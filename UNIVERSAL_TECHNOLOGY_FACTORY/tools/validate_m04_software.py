#!/usr/bin/env python3
"""M04 software manufacturing acceptance: compile, bundle, isolated tests and readback."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from runtime.engine_execution import execute_engine
from runtime.orchestrator import run_product_pipeline
from runtime.uf_factory import manufacture_python_software


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _make_container_readable(workspace: Path, temporary_root: Path) -> None:
    temporary_root.chmod(0o755)
    for current, directories, files in os.walk(workspace, followlinks=False):
        current_path = Path(current)
        if current_path.is_symlink():
            raise RuntimeError("symlink found in M04 acceptance workspace")
        current_path.chmod(0o755)
        for name in directories:
            child = current_path / name
            if child.is_symlink():
                raise RuntimeError("symlink directory rejected in M04 workspace")
            child.chmod(0o755)
        for name in files:
            child = current_path / name
            if child.is_symlink() or not child.is_file():
                raise RuntimeError("non-regular file rejected in M04 workspace")
            child.chmod(0o644)


def run(evidence_out: Path) -> dict[str, Any]:
    image = os.environ.get("UF_ACCEPTANCE_SANDBOX_IMAGE", "")
    if "@sha256:" not in image:
        raise RuntimeError("M04 requires a digest-pinned UF_ACCEPTANCE_SANDBOX_IMAGE")
    mission = {
        "mission_id": "UF-PROJ-9902",
        "title": "M04 complete Python software manufacture",
        "objective": "Compile, bundle, execute generated tests in an isolated container and independently read back product evidence",
        "operation": "manufacture",
        "product_families": ["F02"],
        "knowledge_domains": ["D01"],
        "acceptance_criteria": [
            "All Python source and test files compile",
            "Generated product tests pass in digest-pinned isolated container",
            "Deterministic source bundle and installable package have SHA-256 digests",
            "Independent evidence readback and workspace integrity pass",
        ],
        "constraints": [
            "No host execution of generated product code",
            "No network access inside the acceptance container",
            "No workspace writes from the acceptance container",
        ],
    }
    mission_id = mission["mission_id"]
    m04_authorization = {
        "approved": True,
        "mission_id": mission_id,
        "engine_ids": ["M04"],
        "authorization_id": "UF-M04-CI-AUTH-001",
    }
    pipeline_authorization = {
        "approved": True,
        "mission_id": mission_id,
        "operation": "VERIFY_PYTHON_PRODUCT",
        "authorization_id": "UF-M04-CI-ACCEPTANCE-001",
    }

    with tempfile.TemporaryDirectory(prefix="uf-live-m04-") as temp:
        temporary_root = Path(temp)
        workspace = manufacture_python_software(mission, temporary_root / "workspaces")
        _make_container_readable(workspace, temporary_root)

        relative_files = []
        for base in (workspace / "src", workspace / "tests", workspace / "pyproject.toml", workspace / "README.md"):
            if base.is_dir():
                for file_path in sorted(base.rglob("*")):
                    if file_path.is_symlink():
                        raise RuntimeError("M04 source tree contains a symlink")
                    if file_path.is_file():
                        relative_files.append(file_path)
            elif base.is_file():
                relative_files.append(base)
        files = [
            {"path": file_path.relative_to(workspace).as_posix(),
             "content": file_path.read_text(encoding="utf-8")}
            for file_path in relative_files
        ]
        if not files or not any(item["path"].startswith("src/") for item in files) or not any(item["path"].startswith("tests/") for item in files):
            raise RuntimeError("M04 workspace must contain both source and test files")

        m04_receipt = execute_engine("M04", mission_id, {"files": files}, m04_authorization)
        build = m04_receipt["result"]
        if (
            build.get("result") != "PASS"
            or build.get("build_completed") is not True
            or build.get("source_bundle_created") is not True
            or build.get("product_tests_executed") is not False
            or build.get("python_compile_count", 0) < 1
        ):
            raise RuntimeError(f"M04 source build/compile failed: {json.dumps(build, sort_keys=True)}")
        bundle = base64.b64decode(build["bundle_base64"], validate=True)
        if _sha256(bundle) != build["bundle_sha256"]:
            raise RuntimeError("M04 deterministic source bundle SHA-256 mismatch")
        with zipfile.ZipFile(__import__("io").BytesIO(bundle)) as archive:
            names = sorted(archive.namelist())
        if names != sorted(item["path"] for item in files):
            raise RuntimeError("M04 source bundle entries differ from the source manifest")

        pipeline = run_product_pipeline(
            workspace, "VERIFY_PYTHON_PRODUCT", pipeline_authorization, timeout_seconds=90
        )
        functional_path = workspace / "evidence" / "python-pipeline-receipt.json"
        independent_path = workspace / "evidence" / "independent-validation-report.json"
        integrity_path = workspace / "evidence" / "workspace-validation.json"
        functional = json.loads(functional_path.read_text(encoding="utf-8"))
        independent = json.loads(independent_path.read_text(encoding="utf-8"))
        integrity = json.loads(integrity_path.read_text(encoding="utf-8"))
        if (
            pipeline.get("result") != "PASS"
            or functional.get("result") != "PASS"
            or functional.get("acceptance_image") != image
            or functional.get("tests_run", 0) < 1
            or independent.get("result") != "PASS"
            or integrity.get("result") != "PASS"
        ):
            raise RuntimeError("M04 isolated tests, independent readback or workspace integrity failed")

        report = {
            "schema_version": "1.0",
            "evidence_type": "UF-M04-SOFTWARE-MANUFACTURE-ACCEPTANCE-V1",
            "mission_id": mission_id,
            "source_commit": os.environ.get("GITHUB_SHA"),
            "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
            "workflow_run_number": os.environ.get("GITHUB_RUN_NUMBER"),
            "acceptance_status": "PASS",
            "m04_build": {
                "result": build["result"],
                "build_completed": build["build_completed"],
                "python_compile_count": build["python_compile_count"],
                "file_count": build["file_count"],
                "manifest_sha256": build["manifest_sha256"],
                "bundle_sha256": build["bundle_sha256"],
                "bundle_size": build["bundle_size"],
                "receipt_sha256": m04_receipt["receipt_sha256"],
            },
            "product_tests": {
                "result": functional["result"],
                "tests_run": functional["tests_run"],
                "acceptance_image": functional["acceptance_image"],
                "execution_boundary": functional["execution_boundary"],
                "runner_output": functional["runner_output"],
                "package_sha256": functional["artifact"]["sha256"],
                "functional_receipt_sha256": functional["receipt_sha256"],
            },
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
            "orchestrator_receipt_sha256": pipeline["receipt_sha256"],
            "certification_status": "NOT_CERTIFIED",
            "limitations": [
                "This is one Python product-family acceptance scenario, not full acceptance of all 27 engines.",
                "Container isolation does not prove resistance to Docker daemon, runtime or host-kernel compromise.",
                "Independent readback is scoped to this generated product and does not constitute independent organizational certification.",
            ],
        }

    encoded = json.dumps(report, sort_keys=True, indent=2) + "\n"
    evidence_out.parent.mkdir(parents=True, exist_ok=True)
    evidence_out.write_text(encoded, encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.evidence_out)
    print(json.dumps({
        "acceptance_status": report["acceptance_status"],
        "mission_id": report["mission_id"],
        "m04_bundle_sha256": report["m04_build"]["bundle_sha256"],
        "product_tests_run": report["product_tests"]["tests_run"],
        "product_package_sha256": report["product_tests"]["package_sha256"],
        "independent_validation": report["independent_validation"]["result"],
        "workspace_integrity": report["workspace_integrity"]["result"],
        "certification_status": report["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
