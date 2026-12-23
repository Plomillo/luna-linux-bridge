#!/usr/bin/env python3
"""Execute corrective C05 repair-v1 runs for the four preserved local failures.

This script never touches the original LOCAL_RUN_20261223 evidence tree or
aggregate files. It runs the explicitly versioned repair source tree with the
opt-in ``LOCAL_NAMESPACED_READONLY_V1`` profile and writes only new exclusive
paths under REPAIR_V1_20261223.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RUN_DIR = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
REPAIR_SOURCE = ROOT / "missions" / "training-alta-resolucion-20261123" / "s3-repair-v1"
ORIGINAL_RUN = RUN_DIR / "LOCAL_RUN_20261223"
REPAIR_VERSION = "s3-repair-v1"
REPAIR_COMMIT = "2ef3768841c2124edec214a3d50c3c150f9b5a12"
AFFECTED = ["MGL5-INF-0218", "MGL5-INF-0220", "MGL5-INF-0235", "MGL5-INF-0248"]
EXPECTED_PROGRAM_SHA256 = "f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"
EXPECTED_PROGRAM_BLOB = "c259b6bca37fdfc9711ffda07b3e388e3b9774ff"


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


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tree_manifest(base: Path) -> list[dict]:
    """Hash only source files tracked in git at the current commit.

    The first repair attempt traversed the working directory and accidentally
    included ignored .hypothesis cache files in its provenance manifest. This
    corrected attempt scopes the manifest to the exact committed source tree.
    """
    relative_base = str(base.relative_to(ROOT))
    raw = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--", relative_base],
        check=True, capture_output=True,
    ).stdout
    tracked = sorted(ROOT / item.decode("utf-8") for item in raw.split(b"\0") if item)
    entries = []
    for path in tracked:
        if not path.is_file():
            raise RuntimeError(f"tracked repair source file missing: {path}")
        entries.append({
            "path": str(path.relative_to(ROOT)),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "git_blob": git_blob_file(path),
        })
    return entries


def snapshot_original() -> dict:
    names = [
        "C05_LOCAL_POPULATION_LEDGER.jsonl",
        "C05_LOCAL_POPULATION_REPORT.json",
        "C05_LOCAL_POPULATION_BLOCKERS.jsonl",
        "C05_LOCAL_EXECUTION_SUMMARY.json",
        "C05_LOCAL_EXECUTION_MANIFEST.json",
    ]
    return {
        name: {
            "path": str((ORIGINAL_RUN / name).relative_to(ROOT)),
            "sha256": sha256_file(ORIGINAL_RUN / name),
            "bytes": (ORIGINAL_RUN / name).stat().st_size,
        }
        for name in names
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repair-dir", default=str(RUN_DIR / "REPAIR_V1_20261223"))
    parser.add_argument("--timeout-seconds", type=int, default=60)
    args = parser.parse_args(argv)

    repair_dir = Path(args.repair_dir).resolve()
    evidence_root = repair_dir / "evidence"
    if repair_dir.exists():
        raise SystemExit(f"refusing to reuse existing repair directory: {repair_dir}")
    outputs = {
        "cases": repair_dir / "C05_REPAIR_V1_CASES.jsonl",
        "manifest": repair_dir / "C05_REPAIR_V1_RUN_MANIFEST.json",
        "runs": repair_dir / "C05_REPAIR_V1_RUNS.jsonl",
    }
    if any(path.exists() for path in outputs.values()):
        raise SystemExit("refusing to overwrite existing repair outputs")

    program = ROOT / "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    if sha256_file(program) != EXPECTED_PROGRAM_SHA256 or git_blob_file(program) != EXPECTED_PROGRAM_BLOB:
        raise SystemExit("authorized training program hash mismatch")
    head = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if head != REPAIR_COMMIT:
        raise SystemExit(f"expected repair source commit {REPAIR_COMMIT}, HEAD is {head}")
    diff = subprocess.run(
        ["git", "-C", str(ROOT), "status", "--porcelain", "--", str(REPAIR_SOURCE.relative_to(ROOT))],
        check=True, capture_output=True, text=True,
    ).stdout
    dirty_tracked = [line for line in diff.splitlines() if not line.startswith("?? ")]
    if dirty_tracked:
        raise SystemExit("repair source tree has modified tracked files: " + "; ".join(dirty_tracked[:5]))

    original_before = snapshot_original()
    repair_manifest = tree_manifest(REPAIR_SOURCE)

    sys.path.insert(0, str(REPAIR_SOURCE / "src"))
    compiler = load_module("build_c05_executable_plans", REPAIR_SOURCE / "scripts/build_c05_executable_plans.py")
    population = load_module("execute_c05_population", REPAIR_SOURCE / "scripts/execute_c05_population.py")
    from metagente_luna_s4.evidence import assemble_case_record
    from metagente_luna_s4.independent_validator import independently_validate_case
    from metagente_luna_s4.runner import execute_isolated

    plans, plan_report = compiler.compile_plans()
    plan_map = {plan["CASE_ID"]: plan for plan in plans}
    missing = [case_id for case_id in AFFECTED if case_id not in plan_map]
    if missing:
        raise SystemExit(f"repair cases missing from compiled plans: {missing}")
    for case_id in AFFECTED:
        errors = population.plan_errors(plan_map[case_id], case_id)
        if errors:
            raise SystemExit(f"invalid merged plan for {case_id}: {errors}")

    repair_dir.mkdir(parents=True, exist_ok=False)
    evidence_root.mkdir(parents=True, exist_ok=False)
    cases = []
    run_rows = []
    for case_id in AFFECTED:
        plan = plan_map[case_id]
        runs = []
        for repetition in range(1, 4):
            record = execute_isolated(
                plan["normal"]["capability_id"], plan["normal"]["arguments"], case_id,
                evidence_root=str(evidence_root), run_kind="NORMAL",
                source_metadata=plan["source_metadata"], source_excerpt=plan["source_excerpt"],
                timeout_seconds=args.timeout_seconds, sandbox_image=None,
                repair_profile="LOCAL_NAMESPACED_READONLY_V1",
            )
            runs.append(record)
        for kind in ("negative", "boundary"):
            item = plan[kind]
            record = execute_isolated(
                item["capability_id"], item["arguments"], case_id,
                evidence_root=str(evidence_root), run_kind=kind.upper(),
                control_metadata=item["control_metadata"],
                source_metadata=plan["source_metadata"], source_excerpt=plan["source_excerpt"],
                timeout_seconds=args.timeout_seconds, sandbox_image=None,
                repair_profile="LOCAL_NAMESPACED_READONLY_V1",
            )
            runs.append(record)
        row = assemble_case_record(case_id, runs)
        row["source_metadata"] = plan["source_metadata"]
        row["contract_evaluation"] = population.evaluate_contract(plan, runs)
        row["independent_validation"] = independently_validate_case(row, evidence_root)
        contract_pass = (
            row["execution_status"] == "PASS"
            and row["contract_evaluation"]["normal_repetitions_pass"]
            and row["contract_evaluation"]["controls_pass"]
            and row["independent_validation"].get("status") == "PASS"
        )
        row["contract_status"] = "PASS" if contract_pass else "NOT_A_PASS"
        cases.append(row)
        for record in runs:
            isolation = (record.get("persisted_evidence") or {})
            run_rows.append({
                "case_id": case_id,
                "run_id": record.get("run_id"),
                "run_kind": record.get("run_kind"),
                "execution_status": record.get("execution_status"),
                "lifecycle_status": record.get("lifecycle_status"),
                "result_status": record.get("result_status"),
                "oracle_result": record.get("oracle_result"),
                "machinery": record.get("backend"),
                "repair_profile": "LOCAL_NAMESPACED_READONLY_V1",
                "evidence_run_id": isolation.get("run_id"),
                "evidence_kind": isolation.get("kind"),
            })
        print(json.dumps({
            "case_id": case_id,
            "execution_status": row["execution_status"],
            "contract_status": row["contract_status"],
            "independent": row["independent_validation"].get("status"),
        }, sort_keys=True), flush=True)

    original_after = snapshot_original()
    if original_after != original_before:
        raise SystemExit("original local evidence files changed during repair execution")

    write_exclusive(
        outputs["cases"],
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in cases),
    )
    write_exclusive(
        outputs["runs"],
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in run_rows),
    )
    manifest = {
        "schema": "LOUKSNA-C05-REPAIR-V1-RUN-MANIFEST",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "repair_version": REPAIR_VERSION,
        "repair_source_commit": REPAIR_COMMIT,
        "repair_profile": "LOCAL_NAMESPACED_READONLY_V1",
        "machinery": "LOCAL_SUBPROCESS_TEST_ONLY",
        "sandbox": False,
        "certification": "NOT_PASSED",
        "affected_case_ids": AFFECTED,
        "case_count": len(cases),
        "run_count": len(run_rows),
        "all_cases_contract_pass": all(
            row.get("execution_status") == "PASS"
            and row.get("contract_status") == "PASS"
            and (row.get("independent_validation") or {}).get("status") == "PASS"
            for row in cases
        ),
        "original_evidence_preserved": original_before,
        "attempt": 2,
        "attempt_note": "Corrected provenance manifest scopes source files to the exact committed repair source tree; attempt 1 evidence remains preserved under REPAIR_V1_20261223.",
        "repair_source_manifest": {
            "scope": "git-tracked files under the versioned repair source tree at repair_source_commit",
            "file_count": len(repair_manifest),
            "manifest_sha256": hashlib.sha256(
                json.dumps(repair_manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
            "files": repair_manifest,
        },
        "plan_report": plan_report,
        "outputs": {
            "cases": {
                "path": str(outputs["cases"].relative_to(ROOT)),
                "sha256": sha256_file(outputs["cases"]),
            },
            "runs": {
                "path": str(outputs["runs"].relative_to(ROOT)),
                "sha256": sha256_file(outputs["runs"]),
            },
            "evidence_root": str(evidence_root.relative_to(ROOT)),
        },
        "source_provenance": {
            "path": str((REPAIR_SOURCE / "REPAIR_V1_PROVENANCE.json").relative_to(ROOT)),
            "sha256": sha256_file(REPAIR_SOURCE / "REPAIR_V1_PROVENANCE.json"),
        },
        "execution_script": {
            "path": str(Path(__file__).resolve().relative_to(ROOT)),
            "sha256": sha256_file(Path(__file__).resolve()),
        },
        "program": {
            "path": str(program.relative_to(ROOT)),
            "sha256": EXPECTED_PROGRAM_SHA256,
            "git_blob": EXPECTED_PROGRAM_BLOB,
        },
    }
    write_exclusive(
        outputs["manifest"],
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )
    if not manifest["all_cases_contract_pass"]:
        print("repair runs did not all pass; evidence preserved", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
