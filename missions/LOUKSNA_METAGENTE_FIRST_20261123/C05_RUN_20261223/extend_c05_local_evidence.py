#!/usr/bin/env python3
"""Append newly materialized source-bound case evidence to an existing local C05 run.

Never rewrites existing evidence directories or ledger/report files. Newly
executed cases are written into the existing evidence root (new per-run UUID
directories only) and the aggregate ledger/report/blockers/manifest are written
to new versioned output paths.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
S3 = ROOT / "missions" / "training-alta-resolucion-20261123" / "s3"
EXPECTED = [f"MGL5-INF-{number:04d}" for number in range(1, 1001)]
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


def next_version_files(out_dir: Path) -> dict[str, Path]:
    version = 2
    while True:
        files = {
            "ledger": out_dir / f"C05_LOCAL_POPULATION_LEDGER_V{version}.jsonl",
            "report": out_dir / f"C05_LOCAL_POPULATION_REPORT_V{version}.json",
            "blockers": out_dir / f"C05_LOCAL_POPULATION_BLOCKERS_V{version}.jsonl",
            "manifest": out_dir / f"C05_LOCAL_EXECUTION_MANIFEST_V{version}.json",
        }
        if not any(path.exists() for path in files.values()):
            return files
        version += 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--case-ids", required=True)
    parser.add_argument("--timeout-seconds", type=int, default=60)
    args = parser.parse_args(argv)

    run_dir = Path(args.run_dir).resolve()
    evidence_root = run_dir / "evidence"
    base_ledger = run_dir / "C05_LOCAL_POPULATION_LEDGER.jsonl"
    base_report = run_dir / "C05_LOCAL_POPULATION_REPORT.json"
    if not evidence_root.is_dir() or not base_ledger.is_file() or not base_report.is_file():
        raise SystemExit("run-dir is missing base evidence root, ledger, or report")
    new_files = next_version_files(run_dir)
    for path in new_files.values():
        if path.exists():
            raise SystemExit(f"refusing to overwrite existing output: {path}")

    program = ROOT / "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    if sha256_file(program) != EXPECTED_PROGRAM_SHA256 or git_blob_file(program) != EXPECTED_PROGRAM_BLOB:
        raise SystemExit("authorized training program hash mismatch")

    sys.path.insert(0, str(S3 / "src"))
    compiler = load_module("build_c05_executable_plans", S3 / "scripts/build_c05_executable_plans.py")
    coverage_mod = load_module("build_c05_coverage_matrix", S3 / "scripts/build_c05_coverage_matrix.py")
    population = load_module("execute_c05_population", S3 / "scripts/execute_c05_population.py")
    plans, plan_report = compiler.compile_plans()
    coverage_rows, coverage_summary = coverage_mod.build()
    coverage_map = {row["CASE_ID"]: row for row in coverage_rows}
    plan_map = {plan["CASE_ID"]: plan for plan in plans}

    requested = [item.strip() for item in args.case_ids.split(",") if item.strip()]
    unknown = set(requested) - set(EXPECTED)
    if unknown:
        raise SystemExit(f"unknown case IDs: {sorted(unknown)}")

    rows = [json.loads(line) for line in base_ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    if [row.get("CASE_ID") for row in rows] != EXPECTED:
        raise SystemExit("base ledger does not contain the canonical 1000 IDs in order")
    row_index = {row["CASE_ID"]: index for index, row in enumerate(rows)}
    previous_report = json.loads(base_report.read_text(encoding="utf-8"))

    executed_rows = []
    for case_id in requested:
        plan = plan_map.get(case_id)
        if plan is None:
            raise SystemExit(f"case {case_id} still has no source-bound executable plan")
        errors = population.plan_errors(plan, case_id)
        if errors:
            raise SystemExit(f"case {case_id} plan errors: {errors}")
        current = rows[row_index[case_id]]
        if current.get("execution_status") not in {"NOT_RUN", None}:
            raise SystemExit(
                f"refusing to re-execute case {case_id} already recorded with status {current.get('execution_status')}"
            )
        try:
            row = population.execute_plan(
                plan, case_id, evidence_root, args.timeout_seconds, None,
            )
        except Exception as exc:  # noqa: BLE001
            row = {
                "CASE_ID": case_id,
                "execution_status": "INCONCLUSIVE",
                "contract_status": "NOT_A_PASS",
                "reason": f"EXECUTION_OR_EVIDENCE_FAILURE:{type(exc).__name__}:{exc}",
            }
        rows[row_index[case_id]] = row
        executed_rows.append(row)

    report = population.validate(rows, evidence_root=evidence_root)
    ledger_text = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    blocker_rows = []
    for index, case_id in enumerate(EXPECTED):
        # A blocker exists only when the case has neither compiled plan nor authentic execution.
        if case_id not in plan_map and rows[index].get("execution_status") == "NOT_RUN":
            coverage = coverage_map.get(case_id, {})
            metadata, excerpt = population.source_record(case_id)
            blocker_rows.append({
                "CASE_ID": case_id,
                "status": "NOT_RUN",
                "operation_invoked": False,
                "blockers": coverage.get("blockers", ["NO_COMPLETE_SOURCE_GROUNDED_PLAN"]),
                "source_metadata": metadata,
                "source_excerpt": excerpt,
                "certification_effect": "BLOCKS_C05",
            })
    write_exclusive(new_files["ledger"], ledger_text)
    write_exclusive(new_files["report"], json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    write_exclusive(
        new_files["blockers"],
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in blocker_rows),
    )

    manifest = {
        "schema": "LOUKSNA-C05-LOCAL-EXECUTION-EXTENSION-MANIFEST-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "base_run_dir": str(run_dir),
        "mode": "LOCAL_SUBPROCESS_TEST_ONLY",
        "sandbox": False,
        "certification": "NOT_PASSED",
        "added_case_ids": requested,
        "plan_report": plan_report,
        "coverage_counts": coverage_summary["counts"],
        "outputs": {name: str(path.relative_to(ROOT)) for name, path in new_files.items()},
        "artifacts": {
            name: {"path": str(path.relative_to(ROOT)), "sha256": sha256_file(path)}
            for name, path in new_files.items()
        },
        "executed": [
            {
                "case_id": row.get("CASE_ID"),
                "execution_status": row.get("execution_status"),
                "contract_status": row.get("contract_status"),
                "independent_validation": row.get("independent_validation"),
                "contract_evaluation": row.get("contract_evaluation"),
            }
            for row in executed_rows
        ],
        "report_summary": {
            "c05_passed": report["c05_passed"],
            "c05_status": report["c05_status"],
            "authentic_results": report["authentic_results"],
            "not_run": report["not_run"],
            "rejected": len(report["rejected"]),
            "contractual_pass": report["contractual_pass"],
            "operation_passed": report["operation_passed"],
            "execution_outcomes": report["execution_outcomes"],
        },
        "previous_report_summary": {
            "c05_status": previous_report.get("c05_status"),
            "authentic_results": previous_report.get("authentic_results"),
            "not_run": previous_report.get("not_run"),
            "contractual_pass": previous_report.get("contractual_pass"),
        },
    }
    write_exclusive(new_files["manifest"], json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
