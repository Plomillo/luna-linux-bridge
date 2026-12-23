#!/usr/bin/env python3
"""Reconcile the contractual C05 checkpoint with the authorized technical snapshot.

This script is intentionally read-only with respect to canonical records. It
writes new reconciliation artifacts under C05_RUN_20261223 and never promotes
planning counts to execution results.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN_DIR = Path(__file__).resolve().parent
S3 = ROOT / "missions" / "training-alta-resolucion-20261123" / "s3"
SOURCE_BRANCH = "openhands/c05-source-fix"
SOURCE_COMMIT = "af12fc0f83c310286e8e06b4232ef8c68e8838ec"
SOURCE_PROGRAM = "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
EXPECTED_PROGRAM_SHA256 = "f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"
EXPECTED_PROGRAM_BLOB = "c259b6bca37fdfc9711ffda07b3e388e3b9774ff"
EXPECTED_PROTOCOL_SHA256 = "81752b5d837b69a0e50fbb1ec3a6c4f8701cbcad0cbfdb1ebd16ab1efddf06a5"
EXPECTED_IDS = [f"MGL5-INF-{number:04d}" for number in range(1, 1001)]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def git_show(rev: str, path: str) -> bytes:
    return subprocess.run(
        ["git", "show", f"{rev}:{path}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    sys.path.insert(0, str(S3 / "src"))
    program = (ROOT / SOURCE_PROGRAM).read_bytes()
    protocol = (ROOT / "PROTODEFINITIVO.txt").read_bytes()
    source_inventory = json.loads(
        (ROOT / "missions/LOUKSNA_METAGENTE_FIRST_20261123/SOURCE_INVENTORY.json").read_text(encoding="utf-8")
    )
    counter = json.loads(
        (ROOT / "missions/LOUKSNA_METAGENTE_FIRST_20261123/COUNTER.json").read_text(encoding="utf-8")
    )
    cp_c05 = json.loads(
        (ROOT / "missions/LOUKSNA_METAGENTE_FIRST_20261123/CP-C05.json").read_text(encoding="utf-8")
    )
    dependencies = json.loads(
        (ROOT / "missions/LOUKSNA_METAGENTE_FIRST_20261123/DEPENDENCIES.json").read_text(encoding="utf-8")
    )
    if sha256_bytes(program) != EXPECTED_PROGRAM_SHA256 or git_blob(program) != EXPECTED_PROGRAM_BLOB:
        raise SystemExit("authorized training program hash mismatch")
    if sha256_bytes(protocol) != EXPECTED_PROTOCOL_SHA256:
        raise SystemExit("protocol hash mismatch")

    legacy_raw = git_show(
        SOURCE_COMMIT, "missions/training-alta-resolucion-20261123/CASE_REGISTER.json"
    )
    legacy = json.loads(legacy_raw)
    legacy_states = legacy["states"]
    legacy_blocked = [case_id for case_id in EXPECTED_IDS if legacy_states.get(case_id) == "BLOCKED"]
    legacy_pass = [case_id for case_id in EXPECTED_IDS if legacy_states.get(case_id) == "PASS"]
    legacy_not_run = [case_id for case_id in EXPECTED_IDS if legacy_states.get(case_id) == "NOT_RUN"]
    legacy_first_not_run = min(legacy_not_run, key=lambda item: int(item.rsplit("-", 1)[1]))

    coverage = load_module("build_c05_coverage_matrix", S3 / "scripts/build_c05_coverage_matrix.py")
    compiler = load_module("build_c05_executable_plans", S3 / "scripts/build_c05_executable_plans.py")
    coverage_rows, coverage_summary = coverage.build()
    plans, plan_report = compiler.compile_plans()
    plan_ids = sorted(plan["CASE_ID"] for plan in plans)
    plan_id_set = set(plan_ids)
    missing_ids = [case_id for case_id in EXPECTED_IDS if case_id not in plan_id_set]
    ready_ids = sorted(row["CASE_ID"] for row in coverage_rows if row["ready_for_execution"])
    if ready_ids != plan_ids:
        raise SystemExit("compiled plan IDs differ from coverage-ready IDs")
    interpreter_ids = sorted(
        row["CASE_ID"] for row in coverage_rows if row["interpreter_candidate_defined"]
    )
    interpreter_in_plan = sorted(set(interpreter_ids) & plan_id_set)
    if len(interpreter_in_plan) != len(interpreter_ids):
        raise SystemExit("interpreter candidate outside compiled plan set")

    coverage_output = RUN_DIR / "C05_PLAN_COVERAGE_20261223.jsonl"
    report_output = RUN_DIR / "C05_PLAN_REPORT_af12fc0f.json"
    reconciliation_output = RUN_DIR / "C05_RECONCILIATION_20261223.json"
    for path in (coverage_output, report_output, reconciliation_output):
        if path.exists():
            raise SystemExit(f"refusing to overwrite existing artifact: {path}")

    coverage_text = []
    for row in coverage_rows:
        case_id = row["CASE_ID"]
        enriched = {
            **row,
            "historical_case_register_status": legacy_states.get(case_id),
            "technical_plan_compiled": case_id in plan_id_set,
            "technical_plan_source": f"{SOURCE_BRANCH}@{SOURCE_COMMIT}",
        }
        coverage_text.append(json.dumps(enriched, ensure_ascii=False, sort_keys=True))
    coverage_output.write_text("\n".join(coverage_text) + "\n", encoding="utf-8")
    report_output.write_text(
        json.dumps(plan_report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    blocker_counts = Counter(reason for row in coverage_rows for reason in row["blockers"])
    reconciliation = {
        "schema": "LOUKSNA-C05-RECONCILIATION-20261223-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "contractual_branch": subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "contractual_head": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "canonical_state": {
            "counter": counter,
            "cp_c05": cp_c05,
            "dependencies": dependencies,
        },
        "authority": {
            "protocol": {
                "path": "PROTODEFINITIVO.txt",
                "sha256": sha256_bytes(protocol),
                "git_blob": git_blob(protocol),
                "unchanged_from_manifest": (
                    sha256_bytes(protocol) == source_inventory["documents"]["sha256"]
                ),
            },
            "training_program": {
                "path": SOURCE_PROGRAM,
                "sha256": sha256_bytes(program),
                "git_blob": git_blob(program),
                "bytes": len(program),
                "expected_sha256": EXPECTED_PROGRAM_SHA256,
                "expected_git_blob": EXPECTED_PROGRAM_BLOB,
                "unchanged_from_manifest": (
                    sha256_bytes(program)
                    == source_inventory["training_program"]["sha256"]
                    and git_blob(program) == source_inventory["training_program"]["git_blob_sha"]
                ),
                "excluded_files_not_read": ["Louksna.md", "LEEME.txt", "programa de entrenamiento.txt"],
            },
        },
        "historical_checkpoint_audit": {
            "source_branch": SOURCE_BRANCH,
            "source_commit": SOURCE_COMMIT,
            "legacy_case_register": {
                "path": "missions/training-alta-resolucion-20261123/CASE_REGISTER.json",
                "sha256": sha256_bytes(legacy_raw),
                "git_blob": git_blob(legacy_raw),
                "counts": legacy["counts"],
                "pass_ids": legacy_pass,
                "blocked_ids": legacy_blocked,
                "first_not_run_id": legacy_first_not_run,
                "not_run_count": len(legacy_not_run),
            },
            "historical_pass_disposition": (
                "The 14 PASS entries come from the historical helper/register ledger. "
                "The technical branch's append-only reconciliation records them as "
                "helper results, not contractual case evidence, with contractual_pass=0. "
                "They are preserved in history and re-executed as fresh individual cases."
            ),
            "historical_blocked_disposition": (
                "MGL5-INF-0009 and MGL5-INF-0016 are the two BLOCKED entries in the "
                "historical CASE_REGISTER. Both have source-bound plans with negative "
                "and boundary controls in the technical snapshot; they still require "
                "fresh execution evidence and are not assumed PASS."
            ),
            "first_historical_unresolved_case": legacy_first_not_run,
            "first_case_without_authentic_contractual_evidence": EXPECTED_IDS[0],
        },
        "technical_branch_reconciliation": {
            "branch": SOURCE_BRANCH,
            "commit": SOURCE_COMMIT,
            "method": "Explicit file import from immutable commit without cherry-pick or history rewrite",
            "expected_cases": 1000,
            "contract_ids_exact": EXPECTED_IDS,
            "coverage_counts": coverage_summary["counts"],
            "coverage_blocker_counts": dict(sorted(blocker_counts.items())),
            "compiled_executable_plans": plan_report["compiled_executable_plans"],
            "not_in_plan_set": plan_report["not_in_plan_set"],
            "skipped_specs": plan_report["skipped_specs"],
            "interpreter_candidates": plan_report["interpreter_candidates"],
            "interpreter_ready": plan_report["interpreter_ready"],
            "interpreter_blocked": plan_report["interpreter_blocked"],
            "interpreter_registered": plan_report["interpreter_registered"],
            "interpreter_ids": interpreter_ids,
            "interpreter_candidate_ids_inside_compiled_plan_set": interpreter_in_plan,
            "interpreter_candidates_overlap_all_compiled_plans": (
                len(interpreter_in_plan) == len(interpreter_ids)
            ),
            "candidate_overlap_with_plan_ids": len(interpreter_in_plan),
            "duplicate_normal_specs": coverage_summary["duplicate_case_ids"],
            "plan_ids_missing_from_plan_set_count": len(missing_ids),
            "first_plan_missing_case": missing_ids[0] if missing_ids else None,
            "v4_pending_plan_coverage": coverage_summary["v4_pending_plan_coverage"],
            "semantics": (
                "521 source-bound executable plans and 16 READY interpreter candidates "
                "are planning coverage only, not executed cases. 479 cases have no "
                "normal spec/controls and remain explicit blockers/NOT_RUN."
            ),
            "certification": "NOT_PASSED",
        },
        "artifacts": {
            "plan_coverage": {
                "path": str(coverage_output.relative_to(ROOT)),
                "sha256": sha256_bytes(coverage_output.read_bytes()),
                "rows": len(coverage_rows),
            },
            "plan_report": {
                "path": str(report_output.relative_to(ROOT)),
                "sha256": sha256_bytes(report_output.read_bytes()),
            },
        },
        "next_action": {
            "condition": "C05",
            "batch": ["MGL5-INF-0001", "MGL5-INF-0020"],
            "first_historical_not_run": legacy_first_not_run,
            "rule": "Execute fresh individual evidence and independent validation; never infer PASS.",
        },
    }
    reconciliation_output.write_text(
        json.dumps(reconciliation, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "reconciliation": str(reconciliation_output),
        "coverage": str(coverage_output),
        "plan_report": str(report_output),
        "compiled_executable_plans": plan_report["compiled_executable_plans"],
        "not_in_plan_set": plan_report["not_in_plan_set"],
        "interpreter_candidates": plan_report["interpreter_candidates"],
        "interpreter_overlap": len(interpreter_in_plan),
        "legacy_blocked": legacy_blocked,
        "legacy_first_not_run": legacy_first_not_run,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
