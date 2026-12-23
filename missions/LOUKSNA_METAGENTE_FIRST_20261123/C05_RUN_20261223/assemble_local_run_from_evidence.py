#!/usr/bin/env python3
"""Assemble the C05 local ledger/report from already-persisted run artifacts.

The original local population process completed all 521*5 executions and wrote
every artifact, then was terminated while assembling its aggregate ledger. This
script reconstructs rows strictly from the persisted bytes, recomputes artifact
SHA-256 digests, runs the independent validator, and writes new aggregate files.
It never executes a case again or overwrites existing outputs.
"""
from __future__ import annotations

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
ARTIFACT_FILES = {
    "fixture": "fixture.json",
    "environment": "environment.json",
    "environment_lock": "environment_lock.txt",
    "procedure": "procedure.json",
    "control_spec": "control_spec.json",
    "stdout": "stdout.txt",
    "stderr": "stderr.txt",
    "source_excerpt": "source_excerpt.txt",
    "observed": "observed.json",
    "oracle": "oracle.json",
    "metrics": "metrics.json",
    "oracle_source": "oracle_source.py",
    "producer_source": "producer_source.py",
    "sha256sums": "SHA256SUMS",
}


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


def write_exclusive(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
        stream.flush()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_artifacts(evidence_root: Path, case_id: str, run_id: str, run_dir: Path) -> dict:
    entries = {}
    for name, filename in ARTIFACT_FILES.items():
        path = run_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"missing artifact {name} in {run_dir}")
        entries[name] = {
            "path": f"{case_id}/{run_id}/{filename}",
            "sha256": sha256_file(path),
        }
    expected_sums = "".join(
        f"{item['sha256']}  {item['path']}\n"
        for name, item in sorted(entries.items())
        if name != "sha256sums"
    )
    if (run_dir / "SHA256SUMS").read_text(encoding="utf-8") != expected_sums:
        raise ValueError(f"SHA256SUMS content mismatch for {case_id}/{run_id}")
    return entries


def derive_execution_status(oracle: dict, fixture: dict) -> tuple[str, str]:
    lifecycle = fixture.get("lifecycle_status")
    detail = oracle.get("detail")
    if lifecycle == "EXECUTED":
        status = "PASS" if isinstance(detail, dict) and detail.get("ok") is True else "FAIL"
    elif lifecycle == "FAIL":
        status = "FAIL"
    elif lifecycle == "ERROR":
        status = "INCONCLUSIVE"
    elif lifecycle == "REJECTED":
        status = "BLOCKED"
    elif lifecycle == "BLOCKED":
        status = "BLOCKED"
    else:
        raise ValueError(f"unknown lifecycle_status: {lifecycle}")
    return status, lifecycle


def reconstruct_case(plan: dict, case_id: str, evidence_root: Path, modules: dict) -> dict:
    case_dir = evidence_root / case_id
    if not case_dir.is_dir():
        raise FileNotFoundError(f"missing case evidence dir: {case_dir}")
    run_dirs = sorted(path for path in case_dir.iterdir() if path.is_dir())
    if len(run_dirs) != 5:
        raise ValueError(f"{case_id}: expected 5 run dirs, found {len(run_dirs)}")
    reconstructed = []
    for run_dir in run_dirs:
        run_id = run_dir.name
        fixture = load_json(run_dir / "fixture.json")
        oracle = load_json(run_dir / "oracle.json")
        observed = load_json(run_dir / "observed.json")
        metrics = load_json(run_dir / "metrics.json")
        procedure = load_json(run_dir / "procedure.json")
        environment = load_json(run_dir / "environment.json")
        if fixture.get("case_id") != case_id or oracle.get("case_id") != case_id:
            raise ValueError(f"{case_id}/{run_id}: case identity mismatch")
        if fixture.get("run_id") != run_id or oracle.get("run_id") != run_id:
            raise ValueError(f"{case_id}/{run_id}: run identity mismatch")
        kind = fixture.get("run_kind")
        status, lifecycle = derive_execution_status(oracle, fixture)
        capability_id = fixture.get("capability_id")
        capability = modules["REGISTRY"].get(capability_id)
        artifacts = build_artifacts(evidence_root, case_id, run_id, run_dir)
        persisted = {
            "case_id": case_id,
            "run_id": run_id,
            "started": metrics.get("started"),
            "ended": metrics.get("ended"),
            "artifacts": artifacts,
            "clean_state": True,
            "execution_status": status,
            "exit_code": observed.get("exit_code"),
            "agent_version": "0.1.0",
            "executor_version": capability.version if capability is not None else None,
            "machinery": "LOCAL_SUBPROCESS_TEST_ONLY",
            "independent_validation": {"passed": False, "status": "NOT_RUN"},
            "evidence_status": "PERSISTED_NOT_INDEPENDENTLY_VALIDATED",
            "kind": kind,
        }
        full_run = {
            "case_id": case_id,
            "run_id": run_id,
            "run_kind": kind,
            "lifecycle_status": lifecycle,
            "execution_status": status,
            "oracle_result": oracle.get("detail"),
            "observed": observed.get("value"),
            "exit_code": observed.get("exit_code"),
            "procedure": procedure,
            "environment": environment,
        }
        reconstructed.append((kind, metrics.get("started") or 0, persisted, full_run))
    priority = {"NORMAL": 0, "NEGATIVE": 1, "BOUNDARY": 2}
    reconstructed.sort(key=lambda item: (priority.get(item[0], 9), item[1], item[2]["run_id"]))
    kinds = [item[0] for item in reconstructed]
    if kinds != ["NORMAL", "NORMAL", "NORMAL", "NEGATIVE", "BOUNDARY"]:
        raise ValueError(f"{case_id}: unexpected run kinds {kinds}")
    persisted_runs = [item[2] for item in reconstructed]
    full_runs = [item[3] for item in reconstructed]
    row = modules["assemble_case_record"](case_id, [
        {"case_id": case_id, "run_kind": persisted["kind"], "persisted_evidence": persisted}
        for persisted in persisted_runs
    ])
    row["source_metadata"] = plan["source_metadata"]
    row["contract_evaluation"] = modules["evaluate_contract"](plan, full_runs)
    row["independent_validation"] = modules["independent_validate_case"](row, evidence_root)
    contract_pass = (
        row["execution_status"] == "PASS"
        and row["contract_evaluation"]["normal_repetitions_pass"]
        and row["contract_evaluation"]["controls_pass"]
        and row["independent_validation"].get("status") == "PASS"
    )
    row["contract_status"] = "PASS" if contract_pass else "NOT_A_PASS"
    return row


def main() -> int:
    run_dir = Path(__file__).resolve().parent / "LOCAL_RUN_20261223"
    evidence_root = run_dir / "evidence"
    outputs = {
        "ledger": run_dir / "C05_LOCAL_POPULATION_LEDGER.jsonl",
        "report": run_dir / "C05_LOCAL_POPULATION_REPORT.json",
        "blockers": run_dir / "C05_LOCAL_POPULATION_BLOCKERS.jsonl",
        "summary": run_dir / "C05_LOCAL_EXECUTION_SUMMARY.json",
    }
    for path in outputs.values():
        if path.exists():
            raise SystemExit(f"refusing to overwrite existing output: {path}")
    existing_manifest = load_json(run_dir / "C05_LOCAL_EXECUTION_MANIFEST.json")

    sys.path.insert(0, str(S3 / "src"))
    compiler = load_module("build_c05_executable_plans", S3 / "scripts/build_c05_executable_plans.py")
    coverage_mod = load_module("build_c05_coverage_matrix", S3 / "scripts/build_c05_coverage_matrix.py")
    population = load_module("execute_c05_population", S3 / "scripts/execute_c05_population.py")
    plans, plan_report = compiler.compile_plans()
    coverage_rows, coverage_summary = coverage_mod.build()
    coverage_map = {row["CASE_ID"]: row for row in coverage_rows}
    plan_map = {plan["CASE_ID"]: plan for plan in plans}
    if len(plan_map) != 521:
        raise SystemExit(f"unexpected compiled plan count at assembly: {len(plan_map)}")
    modules = {
        "REGISTRY": sys.modules["metagente_luna_s3.registry"].REGISTRY,
        "assemble_case_record": sys.modules["metagente_luna_s4.evidence"].assemble_case_record,
        "evaluate_contract": population.evaluate_contract,
        "independent_validate_case": sys.modules["metagente_luna_s4.independent_validator"].independently_validate_case,
    }

    evidence_case_dirs = sorted(path.name for path in evidence_root.iterdir() if path.is_dir())
    if sorted(plan_map) != evidence_case_dirs:
        missing = sorted(set(plan_map) - set(evidence_case_dirs))
        extra = sorted(set(evidence_case_dirs) - set(plan_map))
        raise SystemExit(f"evidence case set mismatch missing={missing[:5]} extra={extra[:5]}")

    executed_rows = {}
    for case_id in sorted(plan_map):
        executed_rows[case_id] = reconstruct_case(plan_map[case_id], case_id, evidence_root, modules)

    rows = []
    blocker_inventory = []
    for case_id in EXPECTED:
        if case_id in executed_rows:
            rows.append(executed_rows[case_id])
            continue
        coverage = coverage_map.get(case_id, {})
        reasons = coverage.get("blockers", ["NO_COMPLETE_SOURCE_GROUNDED_PLAN"])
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
        rows.append({
            "CASE_ID": case_id,
            "execution_status": "NOT_RUN",
            "contract_status": "NOT_A_PASS",
            "reason": "NO_COMPLETE_SOURCE_GROUNDED_EXECUTION_PLAN",
        })

    report = modules["validate"] = None  # placeholder overwritten below
    sys.path.insert(0, str(S3 / "src"))
    from metagente_luna_s4.c05_validator import validate as validate_population

    report = validate_population(rows, evidence_root=evidence_root)
    write_exclusive(
        outputs["ledger"],
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
    )
    write_exclusive(
        outputs["report"],
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )
    write_exclusive(
        outputs["blockers"],
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in blocker_inventory),
    )

    executed_values = [executed_rows[case_id] for case_id in sorted(executed_rows)]
    summary = {
        "schema": "LOUKSNA-C05-LOCAL-EVIDENCE-SUMMARY-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "mode": "LOCAL_SUBPROCESS_TEST_ONLY",
        "sandbox": False,
        "certification": "NOT_PASSED",
        "note": (
            "All 521 source-bound plans had persisted evidence from the completed local run; "
            "the aggregate ledger was reconstructed from persisted bytes after the original "
            "process was terminated during aggregation. No case was re-executed."
        ),
        "assembled_from": {
            "manifest": "LOCAL_RUN_20261223/C05_LOCAL_EXECUTION_MANIFEST.json",
            "manifest_sha256": sha256_file(run_dir / "C05_LOCAL_EXECUTION_MANIFEST.json"),
            "evidence_case_dirs": len(evidence_case_dirs),
            "evidence_files": sum(1 for _ in evidence_root.rglob("*") if _.is_file()),
        },
        "plan_report": plan_report,
        "coverage_counts": coverage_summary["counts"],
        "executed_count": len(executed_values),
        "execution_status_counts": dict(sorted(Counter(row["execution_status"] for row in executed_values).items())),
        "contract_status_counts": dict(sorted(Counter(row["contract_status"] for row in executed_values).items())),
        "independent_status_counts": dict(sorted(Counter(
            (row.get("independent_validation") or {}).get("status") for row in executed_values
        ).items())),
        "failures": [
            {
                "case_id": row["CASE_ID"],
                "execution_status": row["execution_status"],
                "contract_status": row["contract_status"],
                "contract_evaluation": row.get("contract_evaluation"),
                "independent_validation": row.get("independent_validation"),
            }
            for row in executed_values
            if row["execution_status"] != "PASS"
            or row["contract_status"] != "PASS"
            or (row.get("independent_validation") or {}).get("status") != "PASS"
        ],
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
            name: {"path": str(path.relative_to(ROOT)), "sha256": sha256_file(path)}
            for name, path in outputs.items()
            if path.exists()
        },
        "existing_manifest_snapshot": existing_manifest.get("mode"),
    }
    write_exclusive(outputs["summary"], json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "summary": str(outputs["summary"]),
        "executed_count": summary["executed_count"],
        "execution_status_counts": summary["execution_status_counts"],
        "contract_status_counts": summary["contract_status_counts"],
        "independent_status_counts": summary["independent_status_counts"],
        "report_summary": summary["report_summary"],
        "failures": [item["case_id"] for item in summary["failures"]],
    }, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
