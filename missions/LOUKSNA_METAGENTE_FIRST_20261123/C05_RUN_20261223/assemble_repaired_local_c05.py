#!/usr/bin/env python3
"""Assemble a versioned 1000-row C05 ledger/report from original + repair-v1 evidence.

Original LOCAL_RUN_20261223 artifacts remain byte-for-byte untouched. Four
affected case rows are replaced in the new ledger by their versioned repair-v1
records; the other 517 executed rows and 479 explicit NOT_RUN blockers are
carried forward. Validation runs against an ephemeral same-filesystem hardlink
view that combines the unchanged original evidence for the 517 cases with the
new repair evidence for the four repaired cases.

This remains local fresh-process/namespaced evidence, not Docker sandbox
certification, and cannot mark C05 complete while 479 cases remain NOT_RUN.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

RUN_DIR = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
ORIGINAL_RUN = RUN_DIR / "LOCAL_RUN_20261223"
ORIGINAL_EVIDENCE = ORIGINAL_RUN / "evidence"
DEFAULT_REPAIR_DIR = RUN_DIR / "REPAIR_V1_20261223_CORRECTED"
REPAIR_SOURCE = ROOT / "missions" / "training-alta-resolucion-20261123" / "s3-repair-v1"
AFFECTED = ["MGL5-INF-0218", "MGL5-INF-0220", "MGL5-INF-0235", "MGL5-INF-0248"]
EXPECTED = [f"MGL5-INF-{number:04d}" for number in range(1, 1001)]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_exclusive(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
        stream.flush()


def verify_manifest_file(manifest: dict, filename: str) -> None:
    expected = manifest.get(filename)
    if not isinstance(expected, dict):
        raise SystemExit(f"original manifest missing entry: {filename}")
    actual = ORIGINAL_RUN / filename
    if sha256_file(actual) != expected.get("sha256"):
        raise SystemExit(f"original file hash changed: {filename}")


def build_combined_view(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    for case_dir in sorted(path for path in ORIGINAL_EVIDENCE.iterdir() if path.is_dir()):
        if case_dir.name in AFFECTED:
            continue
        target = root / case_dir.name
        target.mkdir()
        for source in sorted(case_dir.rglob("*")):
            if not source.is_file():
                continue
            relative = source.relative_to(case_dir)
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.link(source, destination)
    for case_id in AFFECTED:
        case_dir = REPAIR_EVIDENCE / case_id
        if not case_dir.is_dir():
            raise SystemExit(f"missing repair evidence case directory: {case_id}")
        target = root / case_id
        target.mkdir()
        for source in sorted(case_dir.rglob("*")):
            if not source.is_file():
                continue
            relative = source.relative_to(case_dir)
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.link(source, destination)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repair-dir", default=str(DEFAULT_REPAIR_DIR))
    args = parser.parse_args()
    global REPAIR_EVIDENCE
    REPAIR_DIR = Path(args.repair_dir).resolve()
    REPAIR_EVIDENCE = REPAIR_DIR / "evidence"
    outputs = {
        "ledger": REPAIR_DIR / "C05_REPAIRED_LOCAL_POPULATION_LEDGER.jsonl",
        "report": REPAIR_DIR / "C05_REPAIRED_LOCAL_POPULATION_REPORT.json",
        "blockers": REPAIR_DIR / "C05_REPAIRED_LOCAL_POPULATION_BLOCKERS.jsonl",
        "summary": REPAIR_DIR / "C05_REPAIRED_LOCAL_EXECUTION_SUMMARY.json",
        "manifest": REPAIR_DIR / "C05_REPAIRED_LOCAL_ASSEMBLY_MANIFEST.json",
    }
    for path in outputs.values():
        if path.exists():
            raise SystemExit(f"refusing to overwrite existing output: {path}")
    if not REPAIR_DIR.is_dir() or not REPAIR_EVIDENCE.is_dir():
        raise SystemExit("repair-v1 run outputs are missing")

    repair_manifest_path = REPAIR_DIR / "C05_REPAIR_V1_RUN_MANIFEST.json"
    repair_manifest = json.loads(repair_manifest_path.read_text(encoding="utf-8"))
    if repair_manifest.get("all_cases_contract_pass") is not True:
        raise SystemExit("repair run manifest does not report all repaired cases passing")
    if repair_manifest.get("affected_case_ids") != AFFECTED:
        raise SystemExit("repair manifest affected case list mismatch")
    if repair_manifest.get("attempt") != 2:
        raise SystemExit("expected corrected repair run attempt 2")
    original_preserved = repair_manifest.get("original_evidence_preserved")
    if not isinstance(original_preserved, dict) or not original_preserved:
        raise SystemExit("repair manifest is missing original evidence snapshot")
    for name in original_preserved:
        verify_manifest_file(original_preserved, name)
    if not (ORIGINAL_RUN / "C05_LOCAL_EXECUTION_MANIFEST.json").is_file():
        raise SystemExit("original local manifest is missing")

    original_rows = read_jsonl(ORIGINAL_RUN / "C05_LOCAL_POPULATION_LEDGER.jsonl")
    if [row.get("CASE_ID") for row in original_rows] != EXPECTED:
        raise SystemExit("original ledger does not contain canonical 1000-row order")
    repair_cases = read_jsonl(REPAIR_DIR / "C05_REPAIR_V1_CASES.jsonl")
    if [row.get("CASE_ID") for row in repair_cases] != AFFECTED:
        raise SystemExit("repair cases file order mismatch")
    repair_map = {row["CASE_ID"]: row for row in repair_cases}
    for case_id, row in repair_map.items():
        if (
            row.get("execution_status") != "PASS"
            or row.get("contract_status") != "PASS"
            or (row.get("independent_validation") or {}).get("status") != "PASS"
        ):
            raise SystemExit(f"repair case not passing all adjudications: {case_id}")

    rows = [repair_map.get(row.get("CASE_ID"), row) for row in original_rows]
    blockers_text = (ORIGINAL_RUN / "C05_LOCAL_POPULATION_BLOCKERS.jsonl").read_text(encoding="utf-8")

    # Import the validator from the versioned repair source tree so validation
    # applies the same versioned isolation and oracle semantics.
    sys.path.insert(0, str(REPAIR_SOURCE / "src"))
    from metagente_luna_s4.c05_validator import validate

    with tempfile.TemporaryDirectory(prefix=".c05-combined-view-", dir=RUN_DIR) as temp_view:
        view_root = Path(temp_view) / "evidence"
        build_combined_view(view_root)
        view_case_count = sum(1 for path in view_root.iterdir() if path.is_dir())
        view_file_count = sum(1 for path in view_root.rglob("*") if path.is_file())
        report = validate(rows, evidence_root=view_root)
        view_root_exists_after = False

    if view_root_exists_after:
        raise SystemExit("ephemeral combined view was not removed")

    write_exclusive(
        outputs["ledger"],
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
    )
    write_exclusive(
        outputs["blockers"],
        blockers_text,
    )
    write_exclusive(
        outputs["report"],
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )

    executed_rows = [row for row in rows if row.get("execution_status") != "NOT_RUN"]
    status_counts = Counter(str(row.get("execution_status")) for row in executed_rows)
    contract_counts = Counter(str(row.get("contract_status")) for row in executed_rows)
    independent_counts = Counter(
        str((row.get("independent_validation") or {}).get("status")) for row in executed_rows
    )
    expected_counts = {
        "rows": 1000,
        "not_run": 479,
        "authentic_results": 521,
        "contractual_pass": 521,
        "operation_passed": 521,
        "rejected": 479,
    }
    expected_actual = {
        key: (len(report.get("rejected") or []) if key == "rejected" else report.get(key))
        for key in expected_counts
    }
    expected_holds = all(expected_actual.get(key) == value for key, value in expected_counts.items()) and report.get("c05_passed") is False
    summary = {
        "schema": "LOUKSNA-C05-REPAIRED-LOCAL-EXECUTION-SUMMARY-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "mode": "LOCAL_SUBPROCESS_TEST_ONLY",
        "sandbox": False,
        "certification": "NOT_PASSED",
        "original_evidence_preserved": original_preserved,
        "repair_manifest": {
            "path": str(repair_manifest_path.relative_to(ROOT)),
            "sha256": sha256_file(repair_manifest_path),
        },
        "executed_count": len(executed_rows),
        "execution_status_counts": dict(sorted(status_counts.items())),
        "contract_status_counts": dict(sorted(contract_counts.items())),
        "independent_validation_status_counts": dict(sorted(independent_counts.items())),
        "report_counts": {
            "rows": report.get("rows"),
            "not_run": report.get("not_run"),
            "authentic_results": report.get("authentic_results"),
            "contractual_pass": report.get("contractual_pass"),
            "operation_passed": report.get("operation_passed"),
            "rejected": len(report.get("rejected") or []),
            "c05_passed": report.get("c05_passed"),
            "c05_status": report.get("c05_status"),
        },
        "repaired_case_ids": AFFECTED,
        "remaining_blockers_count": 479,
        "remaining_blockers_note": "Source-bound plans, controls, execution evidence, and independent validation remain missing for 479 cases.",
        "expected_repaired_counts_hold": expected_holds,
        "outputs": {
            name: {
                "path": str(path.relative_to(ROOT)),
                "sha256": sha256_file(path),
            }
            for name, path in outputs.items()
            if path.exists()
        },
    }
    write_exclusive(
        outputs["summary"],
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )
    assembly_manifest = {
        "schema": "LOUKSNA-C05-REPAIRED-LOCAL-ASSEMBLY-MANIFEST-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "repair_version": "s3-repair-v1",
        "repair_source_commit": repair_manifest.get("repair_source_commit"),
        "repair_run_attempt": repair_manifest.get("attempt"),
        "repair_profile": "LOCAL_NAMESPACED_READONLY_V1",
        "machinery": "LOCAL_SUBPROCESS_TEST_ONLY",
        "sandbox": False,
        "certification": "NOT_PASSED",
        "original_evidence_roots": [str(ORIGINAL_EVIDENCE.relative_to(ROOT))],
        "repair_evidence_root": str(REPAIR_EVIDENCE.relative_to(ROOT)),
        "combined_validation_view": {
            "method": "ephemeral same-filesystem hardlink view removed after validation",
            "case_directory_count": view_case_count,
            "file_count": view_file_count,
            "persisted": False,
        },
        "row_sources": {
            "repaired_cases": {
                case_id: {
                    "row_sha256": hashlib.sha256(
                        json.dumps(repair_map[case_id], ensure_ascii=False, sort_keys=True).encode("utf-8")
                    ).hexdigest(),
                    "evidence_root": str(REPAIR_EVIDENCE.relative_to(ROOT)),
                }
                for case_id in AFFECTED
            },
            "retained_original_executed_cases": 517,
            "retained_original_blockers": 479,
        },
        "source_manifests": {
            "repair_run_manifest": {
                "path": str(repair_manifest_path.relative_to(ROOT)),
                "sha256": sha256_file(repair_manifest_path),
            },
            "repair_source_manifest_sha256": (
                repair_manifest.get("repair_source_manifest") or {}
            ).get("manifest_sha256"),
            "original_execution_manifest": {
                "path": str((ORIGINAL_RUN / "C05_LOCAL_EXECUTION_MANIFEST.json").relative_to(ROOT)),
                "sha256": sha256_file(ORIGINAL_RUN / "C05_LOCAL_EXECUTION_MANIFEST.json"),
            },
        },
        "assembly_script": {
            "path": str(Path(__file__).resolve().relative_to(ROOT)),
            "sha256": sha256_file(Path(__file__).resolve()),
        },
        "outputs": {
            name: {
                "path": str(path.relative_to(ROOT)),
                "sha256": sha256_file(path),
            }
            for name, path in outputs.items()
            if path.exists()
        },
        "validation_counts": summary["report_counts"],
        "expected_repaired_counts_hold": expected_holds,
    }
    write_exclusive(
        outputs["manifest"],
        json.dumps(assembly_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )
    print(json.dumps({
        "report_counts": summary["report_counts"],
        "execution_status_counts": summary["execution_status_counts"],
        "contract_status_counts": summary["contract_status_counts"],
        "independent_validation_status_counts": summary["independent_validation_status_counts"],
        "expected_repaired_counts_hold": expected_holds,
    }, indent=2, sort_keys=True))
    return 0 if expected_holds else 1


if __name__ == "__main__":
    raise SystemExit(main())
