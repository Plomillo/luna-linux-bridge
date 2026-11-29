"""Fail-closed lifecycle coordinator for the implemented UF product pipelines."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from runtime.uf_factory import MissionError, seal_workspace, validate_mission, validate_workspace, verify_plan


class OrchestrationError(ValueError):
    """Raised when project preflight or lifecycle coordination fails."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _write_evidence(path: Path, receipt: dict[str, Any]) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise OrchestrationError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise OrchestrationError("refusing to replace symlinked orchestration evidence")
    fd, temporary = tempfile.mkstemp(prefix=".uf-orchestrator-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _preflight(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest_path = root / "project.manifest.json"
    mission_path = root / "mission.json"
    plan_path = root / "plan.json"
    for required in (manifest_path, mission_path, plan_path):
        if required.is_symlink() or not required.is_file():
            raise OrchestrationError(f"missing or unsafe project control artifact: {required.name}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        mission = json.loads(mission_path.read_text(encoding="utf-8"))
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise OrchestrationError("project control artifacts are unreadable") from exc
    normalized = validate_mission(mission)
    verify_plan(plan)
    if plan.get("mission") != normalized or plan.get("plan_id") != normalized["mission_id"] + "-PLAN-001":
        raise OrchestrationError("plan integrity or mission binding failed")
    if (not isinstance(manifest, dict) or manifest.get("project_id") != normalized["mission_id"]
            or manifest.get("product_families") != normalized["product_families"]
            or manifest.get("execution_authorized") is not False
            or manifest.get("certification_status") not in {"NOT_APPLICABLE", "NOT_CERTIFIED"}):
        raise OrchestrationError("manifest identity, family, execution lock or certification state is invalid")
    if not isinstance(manifest.get("artifacts"), list):
        raise OrchestrationError("manifest artifacts registry must be an array")
    return manifest, normalized


def run_product_pipeline(
    workspace: Path,
    operation: str,
    authorization: dict[str, Any],
    input_path: Path | None = None,
    parameter: str | float | None = None,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    """Preflight, run one supported family pipeline, seal output and validate workspace integrity."""
    root = workspace.expanduser().resolve()
    if not root.is_dir():
        raise OrchestrationError("workspace directory is missing")
    manifest, mission = _preflight(root)
    mission_id = mission["mission_id"]
    family = mission["product_families"]
    if (not isinstance(authorization, dict) or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != operation
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()):
        raise OrchestrationError("operational telemetry requires exact approved mission, operation and authorization binding")
    authorization_id = authorization["authorization_id"]
    from runtime.telemetry import append_event, new_trace_id, verify_workspace_ledger
    trace_id = new_trace_id()
    started_monotonic = time.monotonic()
    append_event(
        root, "pipeline.started", mission_id, operation, authorization_id, "STARTED",
        trace_id=trace_id, metadata={"product_family": family[0]},
    )
    receipt: dict[str, Any]

    if operation == "VERIFY_PYTHON_PRODUCT" and family == ["F02"]:
        if input_path is not None or parameter is not None:
            raise OrchestrationError("F02 verification does not accept an input dataset or parameter")
        from runtime.software_pipeline import verify_python_workspace
        receipt = verify_python_workspace(root, authorization, timeout_seconds)
        evidence_path = root / "evidence" / "python-pipeline-receipt.json"
    elif operation == "INGEST_DATASET" and family == ["F06"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F06 ingestion requires --input and no parameter")
        from runtime.data_pipeline import ingest_and_validate_dataset
        receipt = ingest_and_validate_dataset(root, input_path, authorization)
        evidence_path = root / "evidence" / "data-ingestion-receipt.json"
    elif operation == "TRAIN_LOGISTIC_CLASSIFIER" and family == ["F03"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F03 logistic classifier requires --input dataset JSON and no parameter")
        from runtime.classification_pipeline import train_logistic_classifier
        receipt = train_logistic_classifier(root, input_path, authorization)
        evidence_path = root / "evidence" / "classifier-training-receipt.json"
    elif operation == "TRAIN_LINEAR_REGRESSION" and family == ["F03"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F03 training requires --input and no parameter")
        from runtime.model_pipeline import train_linear_regression
        receipt = train_linear_regression(root, input_path, authorization)
        evidence_path = root / "evidence" / "model-training-receipt.json"
    elif operation == "RUN_AUTOMATION" and family == ["F11"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F11 automation requires --input event/workflow JSON and no parameter")
        from runtime.automation_pipeline import run_automation
        receipt = run_automation(root, input_path, authorization)
        evidence_path = root / "evidence" / "automation-run-receipt.json"
    elif operation == "PROFILE_DATASET" and family == ["F06"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F06 dataset profiling requires --input JSON dataset and no parameter")
        from runtime.data_profiling_pipeline import profile_dataset
        receipt = profile_dataset(root, input_path, authorization)
        evidence_path = root / "evidence" / "dataset-profile-receipt.json"
    elif operation == "BUILD_INITRAMFS" and family == ["F01"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F01 initramfs build requires --input rootfs directory and no parameter")
        from runtime.os_pipeline import build_linux_initramfs
        receipt = build_linux_initramfs(root, input_path, authorization)
        evidence_path = root / "evidence" / "os-initramfs-receipt.json"
    elif operation == "CREATE_HARDWARE_BOM" and family == ["F13"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F13 BOM creation requires --input specification and no parameter")
        from runtime.hardware_pipeline import create_hardware_bom
        receipt = create_hardware_bom(root, input_path, authorization)
        evidence_path = root / "evidence" / "hardware-bom-receipt.json"
    elif operation == "BUILD_CONTAINER_TOPOLOGY" and family == ["F08"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F08 infrastructure topology requires --input specification and no parameter")
        from runtime.infrastructure_pipeline import build_container_topology
        receipt = build_container_topology(root, input_path, authorization)
        evidence_path = root / "evidence" / "infrastructure-receipt.json"
    elif operation == "RENDER_DOCUMENT" and family == ["F10"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F10 document rendering requires --input specification and no parameter")
        from runtime.document_pipeline import render_document
        receipt = render_document(root, input_path, authorization)
        evidence_path = root / "evidence" / "document-render-receipt.json"
    elif operation == "RUN_CHAT_SESSION" and family == ["F05"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F05 chatbot requires --input conversation JSON and no parameter")
        from runtime.chatbot_pipeline import run_chat_session
        receipt = run_chat_session(root, input_path, authorization)
        evidence_path = root / "evidence" / "chat-session-receipt.json"
    elif operation == "RUN_AGENT_WORKFLOW" and family == ["F04"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F04 agent workflow requires --input JSON and no parameter")
        from runtime.agent_pipeline import run_agent_workflow
        receipt = run_agent_workflow(root, input_path, authorization)
        evidence_path = root / "evidence" / "agent-run-receipt.json"
    elif operation == "INTEGRATE_COMPONENTS" and family == ["F12"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F12 integration requires --input specification and no parameter")
        from runtime.integration_pipeline import integrate_components
        receipt = integrate_components(root, input_path, authorization)
        evidence_path = root / "evidence" / "integration-receipt.json"
    elif operation == "STATIC_SECURITY_SCAN" and family == ["F09"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F09 security scan requires --input directory and no parameter")
        from runtime.security_pipeline import scan_f09_workspace
        receipt = scan_f09_workspace(root, input_path, authorization)
        evidence_path = root / "evidence" / "security-scan-receipt.json"
    elif operation == "COMPILE_EVALUATE_PROGRAM" and family == ["F07"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F07 toolchain requires --input and no parameter")
        from runtime.language_pipeline import compile_arithmetic_program
        receipt = compile_arithmetic_program(root, input_path, authorization)
        evidence_path = root / "evidence" / "language-pipeline-receipt.json"
    elif operation == "TRANSFORM_IMAGE" and family == ["F14"]:
        if input_path is None or not isinstance(parameter, str):
            raise OrchestrationError("F14 image transformation requires --input and a transform parameter")
        from runtime.media_pipeline import transform_ppm_image
        receipt = transform_ppm_image(root, input_path, parameter, authorization)
        evidence_path = root / "evidence" / "image-transform-receipt.json"
    elif operation == "PROBE_MP4_VIDEO" and family == ["F14"]:
        if input_path is None or parameter is not None:
            raise OrchestrationError("F14 MP4 probe requires --input video file and no parameter")
        from runtime.video_pipeline import probe_mp4_video
        receipt = probe_mp4_video(root, input_path, authorization)
        evidence_path = root / "evidence" / "video-probe-receipt.json"
    elif operation == "NORMALIZE_AUDIO" and family == ["F14"]:
        if input_path is None or isinstance(parameter, bool) or not isinstance(parameter, (int, float)):
            raise OrchestrationError("F14 audio normalization requires --input and a numeric target peak")
        from runtime.media_pipeline import normalize_wav_audio
        receipt = normalize_wav_audio(root, input_path, float(parameter), authorization)
        evidence_path = root / "evidence" / "audio-normalization-receipt.json"
    else:
        raise OrchestrationError(f"no implemented product pipeline for family={family!r}, operation={operation!r}")

    if not evidence_path.is_file() or evidence_path.is_symlink():
        raise OrchestrationError("functional pipeline did not produce its required evidence receipt")
    functional_evidence_sha = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
    functional_status = receipt.get("result")
    telemetry_functional_result = "PASS" if functional_status in {"PASS", "TRAINED_EVALUATED", "DUPLICATE_SKIPPED"} else "FAIL"
    append_event(
        root, "pipeline.functional_completed", mission_id, operation, authorization_id,
        telemetry_functional_result, trace_id=trace_id,
        duration_ms=min((time.monotonic() - started_monotonic) * 1000.0, 86_400_000.0),
        metadata={
            "functional_result": functional_status,
            "functional_receipt_sha256": receipt.get("receipt_sha256"),
            "functional_evidence_sha256": functional_evidence_sha,
        },
    )

    # Bind every concrete pipeline output (not only the primary bundle) into the project manifest.
    output_candidates: dict[str, dict[str, Any]] = {}
    declared_outputs = receipt.get("outputs", {})
    if declared_outputs is not None:
        if not isinstance(declared_outputs, dict):
            raise OrchestrationError("functional pipeline outputs registry must be an object")
        for output_name, output_record in declared_outputs.items():
            if not isinstance(output_record, dict):
                raise OrchestrationError(f"functional output record is invalid: {output_name}")
            if isinstance(output_record.get("path"), str):
                output_candidates[output_record["path"]] = output_record
    primary_artifact = receipt.get("artifact")
    if isinstance(primary_artifact, dict) and isinstance(primary_artifact.get("path"), str):
        output_candidates[primary_artifact["path"]] = primary_artifact

    retained_artifacts = list(manifest["artifacts"])
    for declared_path, record in sorted(output_candidates.items()):
        relative = Path(declared_path)
        if (relative.is_absolute() or not relative.parts
                or any(part in {"", ".", ".."} for part in relative.parts)
                or relative.as_posix() != declared_path):
            raise OrchestrationError(f"functional pipeline returned an unsafe artifact path: {declared_path!r}")
        artifact_path = root / relative
        if artifact_path.is_symlink() or not artifact_path.is_file() or root not in artifact_path.resolve().parents:
            raise OrchestrationError(f"functional pipeline artifact is missing or unsafe: {declared_path}")
        artifact_bytes = artifact_path.read_bytes()
        actual_sha = hashlib.sha256(artifact_bytes).hexdigest()
        if record.get("sha256") != actual_sha:
            raise OrchestrationError(f"functional pipeline artifact hash mismatch: {declared_path}")
        if "size_bytes" in record and record["size_bytes"] != len(artifact_bytes):
            raise OrchestrationError(f"functional pipeline artifact size mismatch: {declared_path}")
        retained_artifacts = [
            item for item in retained_artifacts
            if not isinstance(item, dict) or item.get("path") != relative.as_posix()
        ]
        retained_artifacts.append({
            "path": relative.as_posix(),
            "role": operation.lower() + "_output",
            "sha256": actual_sha,
            "size_bytes": len(artifact_bytes),
        })
    manifest["artifacts"] = retained_artifacts
    history = manifest.setdefault("pipeline_executions", [])
    if not isinstance(history, list):
        raise OrchestrationError("manifest pipeline_executions registry is malformed")
    history.append({
        "operation": operation,
        "result": receipt.get("result"),
        "authorization_id": receipt.get("authorization_id"),
        "functional_receipt_sha256": receipt.get("receipt_sha256"),
        "artifact_path": primary_artifact.get("path") if isinstance(primary_artifact, dict) else None,
    })
    manifest_path = root / "project.manifest.json"
    fd, temporary_manifest = tempfile.mkstemp(prefix=".uf-manifest-", dir=root)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_manifest, manifest_path)
    except Exception:
        try:
            os.unlink(temporary_manifest)
        except FileNotFoundError:
            pass
        raise

    # Perform a second-pass readback using a separate validator implementation.
    from runtime.independent_validation import validate_functional_evidence
    independent_validation = validate_functional_evidence(
        root, mission_id, operation, authorization, evidence_path, receipt
    )
    append_event(
        root, "pipeline.readback_validated", mission_id, operation, authorization_id, "PASS",
        trace_id=trace_id,
        metadata={
            "validator": independent_validation["validator"],
            "report_sha256": independent_validation["report_sha256"],
            "checked_output_count": independent_validation["checked_output_count"],
        },
    )

    # First seal/readback; then close the operational trace and seal the ledger itself.
    sealed = seal_workspace(root)
    integrity = validate_workspace(root)
    integrity_path = root / "evidence" / "workspace-validation.json"
    integrity_sha = hashlib.sha256(integrity_path.read_bytes()).hexdigest()
    append_event(
        root, "pipeline.integrity_validated", mission_id, operation, authorization_id,
        "PASS" if integrity.get("result") == "PASS" else "FAIL",
        trace_id=trace_id,
        metadata={
            "report_sha256": integrity_sha,
            "checked_artifact_count": len(integrity.get("checked_artifacts", [])),
            "sealed_artifact_count_before_telemetry_close": len(sealed),
        },
    )
    telemetry_report = verify_workspace_ledger(root)
    if telemetry_report.get("verification_status") != "PASS":
        raise OrchestrationError("M18 operational telemetry ledger failed hash-chain verification")
    if not any(item["trace_id"] == trace_id and item["state"] == "INTEGRITY_VALIDATED"
               for item in telemetry_report["traces"]):
        raise OrchestrationError("M18 operational telemetry did not close the current pipeline trace")
    # The new telemetry ledger is a product workspace artifact and must itself be sealed.
    sealed = seal_workspace(root)
    integrity = validate_workspace(root)
    integrity_path = root / "evidence" / "workspace-validation.json"
    integrity_sha = hashlib.sha256(integrity_path.read_bytes()).hexdigest()
    telemetry_ledger = root / "state" / "operational-telemetry.jsonl"
    telemetry_ledger_sha = hashlib.sha256(telemetry_ledger.read_bytes()).hexdigest()
    if integrity.get("result") != "PASS":
        overall = "FAIL"
    elif receipt.get("result") in {"REVIEW_REQUIRED", "DUPLICATE_SKIPPED"}:
        overall = receipt["result"]
    elif receipt.get("result") in {"PASS", "TRAINED_EVALUATED"}:
        overall = "PASS"
    else:
        overall = "FAIL"
    orchestrator_receipt: dict[str, Any] = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "product_family": family[0],
        "operation": operation,
        "result": overall,
        "functional_result": receipt.get("result"),
        "functional_evidence": {"path": evidence_path.relative_to(root).as_posix(), "sha256": functional_evidence_sha},
        "sealed_artifact_count": len(sealed),
        "workspace_integrity": {
            "result": integrity["result"],
            "report_sha256": integrity_sha,
            "checked_artifact_count": len(integrity["checked_artifacts"]),
        },
        "independent_validation": {
            "result": independent_validation["result"],
            "report_sha256": independent_validation["report_sha256"],
            "checked_output_count": independent_validation["checked_output_count"],
            "validator": independent_validation["validator"],
        },
        "operational_observability": {
            "result": telemetry_report["verification_status"],
            "ledger_path": "state/operational-telemetry.jsonl",
            "ledger_sha256": telemetry_ledger_sha,
            "event_count": telemetry_report["event_count"],
            "trace_count": telemetry_report["trace_count"],
            "complete_trace_count": telemetry_report["complete_trace_count"],
            "incomplete_trace_count": telemetry_report["incomplete_trace_count"],
            "failed_trace_count": telemetry_report["failed_trace_count"],
            "current_trace_id": trace_id,
            "current_trace_state": "INTEGRITY_VALIDATED",
            "current_trace_outcome": next(
                item["outcome"] for item in telemetry_report["traces"] if item["trace_id"] == trace_id
            ),
            "operational_alerts": telemetry_report["operational_alerts"],
        },
        "execution_authorized": False,
        "certification_status": "NOT_CERTIFIED",
        "limitations": [
            "Only the family-specific operations explicitly registered in this coordinator can execute.",
            "Workspace integrity validation is not independent product validation.",
            "No product certification decision is made or propagated.",
        ],
    }
    orchestrator_receipt["receipt_sha256"] = hashlib.sha256(_canonical(orchestrator_receipt)).hexdigest()
    _write_evidence(root / "evidence" / "orchestrator-receipt.json", orchestrator_receipt)
    return orchestrator_receipt
