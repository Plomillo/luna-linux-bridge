#!/usr/bin/env python3
"""Systematic executed-test evidence inventory for UF engines M01-M27.

This runner executes the existing engine execution test module, records each
individual test result, and reports coverage dimensions without promoting
missing dimensions or test-suite success into product certification.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
TEST_FILE = UF_ROOT / "tests" / "test_engine_execution.py"
sys.path.insert(0, str(UF_ROOT))
sys.path.insert(0, str(TEST_FILE.parent))

ENGINE_PATTERN = re.compile(r"\.test_(M\d{2})_", re.IGNORECASE)
NEGATIVE_MARKERS = (
    "reject", "deny", "block", "fail", "invalid", "mismatch", "tamper",
    "unsupported", "missing", "untrusted", "traversal", "cycle",
)
BOUNDARY_MARKERS = (
    "oversized", "limit", "bounded", "maximum", "truncated", "beyond",
    "recursion_depth", "extreme", "size", "empty", "duplicate", "path", "non_finite",
)
REGRESSION_MARKERS = (
    "deterministic", "reproducible", "tamper", "regression", "round_trip",
    "metrics", "readback", "repeat",
)


def flatten(suite: unittest.TestSuite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def classify(name: str) -> set[str]:
    lowered = name.lower()
    dimensions = set()
    negative = any(marker in lowered for marker in NEGATIVE_MARKERS)
    if negative:
        dimensions.add("negative")
    else:
        dimensions.add("positive")
    if any(marker in lowered for marker in BOUNDARY_MARKERS):
        dimensions.add("boundary")
    if any(marker in lowered for marker in REGRESSION_MARKERS):
        dimensions.add("regression")
    if "executes_dependency_graph" in lowered or "live_capabilities" in lowered:
        dimensions.add("integration")
    return dimensions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()

    spec = importlib.util.spec_from_file_location("uf_test_engine_execution", TEST_FILE)
    if spec is None or spec.loader is None:
        raise SystemExit("cannot load engine execution tests")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    tests = list(flatten(suite))
    if not tests:
        raise SystemExit("engine execution test module contains no tests")

    result = unittest.TestResult()
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(unittest.TestSuite(tests))

    failures = {test.id(): "FAIL" for test, _ in result.failures}
    failures.update({test.id(): "ERROR" for test, _ in result.errors})
    skipped = {test.id(): reason for test, reason in result.skipped}
    rows = []
    by_engine = {f"M{i:02d}": [] for i in range(1, 28)}
    unassigned = []

    for test in tests:
        name = test.id()
        match = ENGINE_PATTERN.search(name)
        engine_ids = [match.group(1).upper()] if match else []
        if "test_all_27_engine_adapters_" in name:
            engine_ids = [f"M{i:02d}" for i in range(1, 28)]
        if "test_m03_executes_dependency_graph_and_binds_real_outputs" in name:
            engine_ids = ["M03", "M10", "M16"]
        if "test_m03_resolves_live_engine_capabilities_without_executing_components" in name:
            engine_ids = ["M03"]
        status = "FAIL" if name in failures else "SKIP" if name in skipped else "PASS"
        row = {
            "test_id": name,
            "engine_ids": engine_ids,
            "status": status,
            "dimensions": sorted(classify(name)),
            "skip_reason": skipped.get(name),
            "failure_kind": failures.get(name),
        }
        rows.append(row)
        if engine_ids:
            for engine_id in engine_ids:
                by_engine[engine_id].append(row)
        else:
            unassigned.append(row)

    engine_summary = {}
    for engine_id, engine_tests in by_engine.items():
        dimensions = sorted({dimension for row in engine_tests for dimension in row["dimensions"]})
        statuses = {row["status"] for row in engine_tests}
        engine_summary[engine_id] = {
            "test_count": len(engine_tests),
            "passed": sum(row["status"] == "PASS" for row in engine_tests),
            "failed": sum(row["status"] in {"FAIL", "ERROR"} for row in engine_tests),
            "skipped": sum(row["status"] == "SKIP" for row in engine_tests),
            "observed_dimensions": dimensions,
            "missing_dimensions": sorted({"positive", "negative", "boundary", "integration", "regression"} - set(dimensions)),
            "execution_status": "PASS" if engine_tests and statuses == {"PASS"} else "INCOMPLETE_OR_FAILED",
        }

    report = {
        "schema_version": "1.0",
        "validator": "UF-M01-M27-EXECUTED-TEST-INVENTORY-V1",
        "result": "PASS" if not result.failures and not result.errors and all(by_engine.values()) else "FAIL",
        "coverage_status": "ALL_27_HAVE_EXECUTED_TESTS" if all(by_engine.values()) else "ENGINE_TEST_COVERAGE_INCOMPLETE",
        "source_test_module": "tests/test_engine_execution.py",
        "tests_run": result.testsRun,
        "passed": result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        "failed": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "registered_engine_count": 27,
        "engines_with_executed_tests": sum(bool(items) for items in by_engine.values()),
        "engine_coverage": engine_summary,
        "unassigned_control_tests": unassigned,
        "test_results": rows,
        "limitations": [
            "This is an executed test inventory, not proof that each engine is a complete production implementation.",
            "Coverage dimensions are classified from explicit test names; missing dimensions remain visible and are not inferred.",
            "A passing unit test does not establish real-product acceptance, independent validation, or certification.",
            "Cross-engine integration is separately evidenced by the M03 live graph and M24-M09-M16 acceptance workflows.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": report["result"],
        "tests_run": report["tests_run"],
        "engines_with_executed_tests": report["engines_with_executed_tests"],
        "engines_missing_negative_or_boundary": [
            engine for engine, data in engine_summary.items()
            if "negative" in data["missing_dimensions"] or "boundary" in data["missing_dimensions"]
        ],
        "evidence_sha256": report["evidence_sha256"],
    }, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
