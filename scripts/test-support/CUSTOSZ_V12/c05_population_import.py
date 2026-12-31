#!/usr/bin/env python3
"""Source-bound C05 historical attempt importer for the CUSTOSZ V12 worker."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
from typing import Any

RESULT_SCHEMA = "custoszv12.c05.result-manifest.v1"

def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def load_artifact(root: Path, descriptor: dict[str, Any]) -> tuple[Path, str]:
    rel = descriptor.get("path")
    expected = descriptor.get("sha256")
    if not isinstance(rel, str) or not isinstance(expected, str) or len(expected) != 64:
        raise ValueError("C05_ARTIFACT_DESCRIPTOR_INVALID")
    path = (root / rel).resolve()
    if not path.is_file() or sha_file(path) != expected:
        raise ValueError("C05_ARTIFACT_HASH_MISMATCH:" + rel)
    return path, expected

def attempt_row(store, attempt_id: str) -> dict:
    db = store._connect()
    try:
        row = db.execute("SELECT * FROM v12_attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
        if row is None:
            raise KeyError("C05_ATTEMPT_NOT_FOUND:" + attempt_id)
        return dict(row)
    finally:
        db.close()

def make_result_manifest(*, store, attempt_id: str, case_def, run: dict, evidence_root: Path, state: str, source_run_id: str, independent_receipt_sha256: str | None = None, inconclusive_reason: str | None = None) -> tuple[dict, str, str]:
    artifacts = run.get("artifacts", {})
    required = ("fixture", "observed", "oracle", "environment", "stdout", "stderr")
    resolved = {name: load_artifact(evidence_root, artifacts[name]) for name in required}
    paths = {name: value[0] for name, value in resolved.items()}
    hashes = {name: value[1] for name, value in resolved.items()}
    metrics = {}
    if "metrics" in artifacts:
        metric_path, _ = load_artifact(evidence_root, artifacts["metrics"])
        try:
            metrics = json.loads(metric_path.read_text())
        except Exception:
            metrics = {"metrics_parse": "UNAVAILABLE"}
    try:
        env = json.loads(paths["environment"].read_text())
        env_name = str(env.get("image") or env.get("name") or env.get("runtime") or run.get("machinery") or "DOCKER_RESTRICTED_CONTAINER")
    except Exception:
        env_name = str(run.get("machinery") or "DOCKER_RESTRICTED_CONTAINER")
    row = attempt_row(store, attempt_id)
    logs = [
        {"uri": paths["stdout"].as_uri(), "sha256": hashes["stdout"]},
        {"uri": paths["stderr"].as_uri(), "sha256": hashes["stderr"]},
    ]
    evidence = [
        {"kind": "fixture", "uri": paths["fixture"].as_uri(), "sha256": hashes["fixture"]},
        {"kind": "logs", "uri": paths["stdout"].as_uri(), "sha256": hashes["stdout"]},
        {"kind": "logs", "uri": paths["stderr"].as_uri(), "sha256": hashes["stderr"]},
        {"kind": "oracle", "uri": paths["oracle"].as_uri(), "sha256": hashes["oracle"]},
        {"kind": "environment", "uri": paths["environment"].as_uri(), "sha256": hashes["environment"]},
    ]
    exit_code = run.get("exit_code")
    result_sha = hashes["observed"]
    oracle_sha = hashes["oracle"]
    manifest = {
        "schema": RESULT_SCHEMA,
        "case_id": case_def.case_id,
        "attempt_id": attempt_id,
        "case_manifest_sha256": row["case_manifest_sha256"],
        "run_id": str(run.get("run_id")),
        "execution_kind": row["execution_kind"],
        "input_sha256": row["input_sha256"],
        "fixture_id": case_def.fixture_id,
        "fixture_sha256": hashes["fixture"],
        "environment": {"name": env_name, "sha256": hashes["environment"]},
        "action": case_def.source_operation,
        "exit_code": exit_code,
        "logs": logs,
        "metrics": metrics,
        "evidence": evidence,
        "oracle_result": {"verdict": state, "sha256": oracle_sha},
        "result_sha256": result_sha,
        "oracle_sha256": oracle_sha,
        "source_run_id": str(source_run_id),
        "source_execution_kind": run.get("kind"),
        "independent_validation_receipt_sha256": independent_receipt_sha256,
        "inconclusive_reason": inconclusive_reason,
    }
    if exit_code is None:
        manifest["exit_code_not_applicable_reason"] = "Source ledger records no process exit code; raw stdout/stderr and oracle evidence are retained."
    return manifest, result_sha, oracle_sha

def import_case(*, controller, attempts, store, registry, case_row: dict, evidence_root: Path, state: str, executor_id: str, source_run_id: str, independent_receipt: dict | None = None, inconclusive_reason: str | None = None, retry_parents: list[str] | None = None) -> list[str]:
    case_id = case_row.get("CASE_ID", case_row.get("case_id"))
    if not isinstance(case_id, str):
        raise ValueError("C05_CASE_ID_MISSING")
    case_def = registry.training_by_id.get(case_id)
    if case_def is None:
        raise ValueError("C05_CASE_NOT_IN_TRAINING_PROGRAM:" + case_id)
    if state not in {"PASS", "INCONCLUSIVE", "FAIL"}:
        raise ValueError("C05_IMPORT_STATE_INVALID")
    if len(case_row.get("repetitions", [])) != 3 or len(case_row.get("controls", [])) != 2:
        raise ValueError("C05_IMPORT_REQUIRES_THREE_NORMAL_AND_TWO_CONTROLS")
    receipt_sha = independent_receipt.get("receipt_sha256") if independent_receipt else None
    runs = []
    for index, run in enumerate(case_row["repetitions"], start=1):
        runs.append((run, "NORMAL_REPETITION", index))
    for index, run in enumerate(case_row["controls"], start=4):
        kind = run.get("kind")
        if kind == "NEGATIVE":
            runs.append((run, "NEGATIVE_CONTROL", None))
        elif kind == "BOUNDARY":
            runs.append((run, "BOUNDARY_CONTROL", None))
        else:
            raise ValueError("C05_UNKNOWN_CONTROL_KIND")
    attempt_ids = []
    next_attempt_no = 0
    if retry_parents:
        if len(retry_parents) != len(runs):
            raise ValueError("C05_RERUN_PARENT_COUNT_MISMATCH")
        db = store._connect()
        try:
            row = db.execute(
                "SELECT COALESCE(MAX(attempt_no), 0) AS max_attempt_no FROM v12_attempts WHERE campaign_id=? AND condition_id='C05' AND case_id=?",
                (controller.campaign_id, case_id),
            ).fetchone()
            next_attempt_no = int(row["max_attempt_no"])
        finally:
            db.close()
    for position, (run, root_kind, repetition_index) in enumerate(runs, start=1):
        if retry_parents:
            parent = retry_parents[position - 1]
            parent_record = attempt_row(store, parent)
            if parent_record["state"] not in {"FAIL", "BLOCKED", "INCONCLUSIVE"}:
                raise ValueError("C05_RERUN_PARENT_MUST_BE_TERMINAL_NONPASS")
            # attempt_no is unique per campaign/condition/case. A reexecution
            # must advance beyond the entire existing attempt history, while
            # supersedes_attempt_id preserves the individual lineage.
            attempt_no = next_attempt_no + position
            aid = attempts.create("C05", case_id, attempt_no, executor_id, case_def.section_sha256,
                                  execution_kind="REEXECUTION", repetition_index=repetition_index,
                                  supersedes_attempt_id=parent)
        else:
            attempt_no = position
            aid = attempts.create("C05", case_id, attempt_no, executor_id, case_def.section_sha256,
                                  execution_kind=root_kind, repetition_index=repetition_index)
        attempts.mark_running(aid)
        manifest, result_sha, oracle_sha = make_result_manifest(
            store=store, attempt_id=aid, case_def=case_def, run=run,
            evidence_root=evidence_root, state=state, source_run_id=source_run_id,
            independent_receipt_sha256=receipt_sha, inconclusive_reason=inconclusive_reason)
        attempts.record_result(aid, state, result_sha, oracle_sha, manifest)
        attempt_ids.append(aid)
    return attempt_ids

def existing_case_attempts(store, campaign_id: str, case_id: str) -> list[dict]:
    db = store._connect()
    try:
        rows = db.execute("SELECT * FROM v12_attempts WHERE campaign_id=? AND condition_id='C05' AND case_id=? ORDER BY attempt_no", (campaign_id, case_id)).fetchall()
        return [dict(row) for row in rows]
    finally:
        db.close()
