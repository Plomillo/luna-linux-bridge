#!/usr/bin/env python3
"""Execute source-bound C05 plans in explicit LOCAL_SUBPROCESS_TEST_ONLY mode.

The technical population script requires an immutable Docker image ID. Docker is
not available in this environment. This runner therefore invokes the same
source-bound plan executor with sandbox_image=None and records the truthful
isolation metadata (`FRESH_PROCESS_TEMPORARY_WORKSPACE`, no sandbox) in every
run artifact. It never claims sandbox execution or C05 certification.

Outputs are append-only/exclusive: existing output files or evidence
directories cause a refusal instead of an overwrite.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import importlib.util
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

RUN_DIR = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
S3 = ROOT / "missions" / "training-alta-resolucion-20261123" / "s3"
EXPECTED = [f"MGL5-INF-{number:04d}" for number in range(1, 1001)]
SOURCE_BRANCH = "openhands/c05-source-fix"
SOURCE_COMMIT = "af12fc0f83c310286e8e06b4232ef8c68e8838ec"
EXPECTED_PROGRAM_SHA256 = "f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"
EXPECTED_PROGRAM_BLOB = "c259b6bca37fdfc9711ffda07b3e388e3b9774ff"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_file(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def write_exclusive(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
        stream.flush()


def tree_manifest() -> list[dict]:
    entries = []
    for top in ("src", "scripts", "fixtures", "tests"):
        base = S3 / top
        for path in sorted(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            entries.append({
                "path": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "git_blob": git_blob_file(path),
            })
    return entries


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--case-ids", default="")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int, default=1000)
    parser.add_argument("--max-workers", type=int, default=4)
    parser.add_argument("--timeout-seconds", type=int, default=60)
    args = parser.parse_args(argv)

    sys.path.insert(0, str(S3 / "src"))
    out_dir = Path(args.output_dir).resolve()
    evidence_root = out_dir / "evidence"
    ledger_path = out_dir / "C05_LOCAL_POPULATION_LEDGER.jsonl"
    report_path = out_dir / "C05_LOCAL_POPULATION_REPORT.json"
    blockers_path = out_dir / "C05_LOCAL_POPULATION_BLOCKERS.jsonl"
    manifest_path = out_dir / "C05_LOCAL_EXECUTION_MANIFEST.json"
    for path in (ledger_path, report_path, blockers_path, manifest_path):
        if path.exists():
            raise SystemExit(f"refusing to overwrite existing output: {path}")
    if evidence_root.exists():
        raise SystemExit(f"refusing to reuse existing evidence root: {evidence_root}")
    out_dir.mkdir(parents=True, exist_ok=True)
    evidence_root.mkdir()

    program = ROOT / "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    if sha256_file(program) != EXPECTED_PROGRAM_SHA256 or git_blob_file(program) != EXPECTED_PROGRAM_BLOB:
        raise SystemExit("authorized training program hash mismatch")
    protocol = ROOT / "PROTODEFINITIVO.txt"
    protocol_sha = sha256_file(protocol)

    compiler = load_module("build_c05_executable_plans", S3 / "scripts/build_c05_executable_plans.py")
    coverage_mod = load_module("build_c05_coverage_matrix", S3 / "scripts/build_c05_coverage_matrix.py")
    population = load_module("execute_c05_population", S3 / "scripts/execute_c05_population.py")
    plans, plan_report = compiler.compile_plans()
    coverage_rows, coverage_summary = coverage_mod.build()
    coverage_map = {row["CASE_ID"]: row for row in coverage_rows}

    plan_map = {plan["CASE_ID"]: plan for plan in plans}
    if len(plan_map) != len(plans):
        raise SystemExit("duplicate plan IDs")
    requested = {item.strip() for item in args.case_ids.split(",") if item.strip()}
    if requested:
        unknown = requested - set(EXPECTED)
        if unknown:
            raise SystemExit(f"unknown case IDs: {sorted(unknown)}")
        selected_ids = [cid for cid in EXPECTED if cid in requested]
    else:
        selected_ids = [
            cid for cid in EXPECTED
            if args.start <= int(cid.rsplit("-", 1)[1]) <= args.end
        ]
    planned_selected = [cid for cid in selected_ids if cid in plan_map]
    selected_set = set(selected_ids)
    planned_selected_set = set(planned_selected)

    valid_plan_ids = set()
    invalid_plan_reasons = {}
    for case_id in planned_selected:
        errors = population.plan_errors(plan_map[case_id], case_id)
        if errors:
            invalid_plan_reasons[case_id] = errors
        else:
            valid_plan_ids.add(case_id)

    manifest = {
        "schema": "LOUKSNA-C05-LOCAL-EXECUTION-MANIFEST-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "mode": "LOCAL_SUBPROCESS_TEST_ONLY",
        "sandbox": False,
        "isolation_mode": "FRESH_PROCESS_TEMPORARY_WORKSPACE",
        "certification": "NOT_PASSED",
        "semantics": (
            "Supplemental source-bound execution evidence produced without Docker. "
            "Each run records machinery=LOCAL_SUBPROCESS_TEST_ONLY and "
            "isolation.mode=FRESH_PROCESS_TEMPORARY_WORKSPACE. This is not container "
            "sandbox evidence and does not certify C05."
        ),
        "docker_available": __import__("shutil").which("docker") is not None,
        "technical_source": {
            "branch": SOURCE_BRANCH,
            "commit": SOURCE_COMMIT,
            "imported_file_count": len(tree_manifest()),
            "imported_tree_manifest_sha256": hashlib.sha256(
                json.dumps(tree_manifest(), sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
            "program_sha256": EXPECTED_PROGRAM_SHA256,
            "program_git_blob": EXPECTED_PROGRAM_BLOB,
            "protocol_sha256": protocol_sha,
        },
        "selection": {
            "case_ids_arg": args.case_ids or None,
            "start": args.start,
            "end": args.end,
            "selected_count": len(selected_ids),
            "selected_planned_count": len(planned_selected),
            "selected_planned_valid_count": len(valid_plan_ids),
            "selected_unplanned_count": len(selected_ids) - len(planned_selected),
            "invalid_plan_reasons": invalid_plan_reasons,
            "max_workers": args.max_workers,
            "timeout_seconds": args.timeout_seconds,
        },
        "plan_report": plan_report,
        "coverage_counts": coverage_summary["counts"],
        "outputs": {
            "ledger": str(ledger_path.relative_to(ROOT)) if out_dir.is_relative_to(ROOT) else str(ledger_path),
            "report": str(report_path.relative_to(ROOT)) if out_dir.is_relative_to(ROOT) else str(report_path),
            "blockers": str(blockers_path.relative_to(ROOT)) if out_dir.is_relative_to(ROOT) else str(blockers_path),
            "evidence_root": str(evidence_root.relative_to(ROOT)) if out_dir.is_relative_to(ROOT) else str(evidence_root),
        },
    }
    write_exclusive(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    def execute_one(case_id: str) -> tuple[str, dict]:
        try:
            return case_id, population.execute_plan(
                plan_map[case_id], case_id, evidence_root, args.timeout_seconds, None,
            )
        except Exception as exc:  # noqa: BLE001 - preserve per-case failure independently
            return case_id, {
                "CASE_ID": case_id,
                "execution_status": "INCONCLUSIVE",
                "contract_status": "NOT_A_PASS",
                "reason": f"EXECUTION_OR_EVIDENCE_FAILURE:{type(exc).__name__}:{exc}",
            }

    executed: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.max_workers)) as pool:
        for case_id, row in pool.map(execute_one, sorted(valid_plan_ids)):
            executed[case_id] = row
            print(json.dumps({
                "case_id": case_id,
                "execution_status": row.get("execution_status"),
                "contract_status": row.get("contract_status"),
                "independent": (row.get("independent_validation") or {}).get("status"),
            }, sort_keys=True), flush=True)

    rows = []
    blocker_inventory = []
    for case_id in EXPECTED:
        plan = plan_map.get(case_id)
        errors = population.plan_errors(plan, case_id) if plan is not None else ["NO_COMPLETE_SOURCE_GROUNDED_PLAN"]
        if case_id in planned_selected_set:
            if case_id in invalid_plan_reasons or plan is None:
                rows.append({
                    "CASE_ID": case_id,
                    "execution_status": "NOT_RUN",
                    "contract_status": "NOT_A_PASS",
                    "reason": "INVALID_SOURCE_GROUNDED_PLAN",
                    "plan_errors": invalid_plan_reasons.get(case_id, ["NO_COMPLETE_SOURCE_GROUNDED_PLAN"]),
                })
            else:
                rows.append(executed[case_id])
            continue
        if plan is None or errors:
            coverage = coverage_map.get(case_id, {})
            reasons = coverage.get("blockers") or errors
            metadata, excerpt = population.source_record(case_id)
            blocker_inventory.append({
                "CASE_ID": case_id,
                "status": "NOT_RUN",
                "operation_invoked": False,
                "blockers": reasons,
                "source_metadata": metadata,
                "source_excerpt": excerpt,
                "certification_effect": "BLOCKS_C05",
            })
            reason = (
                "NO_COMPLETE_SOURCE_GROUNDED_EXECUTION_PLAN"
                if plan is None else "INVALID_SOURCE_GROUNDED_EXECUTION_PLAN"
            )
            rows.append({
                "CASE_ID": case_id,
                "execution_status": "NOT_RUN",
                "contract_status": "NOT_A_PASS",
                "reason": reason,
            })
        else:
            rows.append({
                "CASE_ID": case_id,
                "execution_status": "NOT_RUN",
                "contract_status": "NOT_A_PASS",
                "reason": "NOT_IN_SELECTED_BATCH",
            })

    report = population.validate(rows, evidence_root=evidence_root)
    ledger_text = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    blocker_text = "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in blocker_inventory
    )
    write_exclusive(ledger_path, ledger_text)
    write_exclusive(report_path, json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    write_exclusive(blockers_path, blocker_text)

    executed_rows = [rows[idx] for idx, cid in enumerate(EXPECTED) if cid in planned_selected_set]
    status_counts = Counter(str(row.get("execution_status")) for row in executed_rows)
    contract_counts = Counter(str(row.get("contract_status")) for row in executed_rows)
    independent_counts = Counter(
        str((row.get("independent_validation") or {}).get("status")) for row in executed_rows
    )
    summary = {
        "evidence_root": str(evidence_root),
        "selected": len(selected_ids),
        "planned_selected": len(planned_selected),
        "valid_planned_selected": len(valid_plan_ids),
        "executed_rows": len(executed_rows),
        "status_counts": dict(sorted(status_counts.items())),
        "contract_status_counts": dict(sorted(contract_counts.items())),
        "independent_status_counts": dict(sorted(independent_counts.items())),
        "report_summary": {
            "c05_passed": report["c05_passed"],
            "c05_status": report["c05_status"],
            "rows": report["rows"],
            "authentic_results": report["authentic_results"],
            "not_run": report["not_run"],
            "rejected": len(report["rejected"]),
            "contractual_pass": report["contractual_pass"],
            "operation_passed": report["operation_passed"],
            "execution_outcomes": report["execution_outcomes"],
            "rejection_reasons": dict(sorted(Counter(
                reason for item in report["rejected"] for reason in item.get("reasons", [])
            ).items())),
        },
        "artifacts": {
            "ledger_sha256": sha256_file(ledger_path),
            "report_sha256": sha256_file(report_path),
            "blockers_sha256": sha256_file(blockers_path),
            "manifest_sha256": sha256_file(manifest_path),
        },
        "failures": [
            {
                "case_id": row.get("CASE_ID"),
                "execution_status": row.get("execution_status"),
                "contract_status": row.get("contract_status"),
                "reason": row.get("reason"),
                "contract_evaluation": row.get("contract_evaluation"),
                "independent_validation": row.get("independent_validation"),
            }
            for row in executed_rows
            if row.get("execution_status") != "PASS"
            or row.get("contract_status") != "PASS"
            or (row.get("independent_validation") or {}).get("status") != "PASS"
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
