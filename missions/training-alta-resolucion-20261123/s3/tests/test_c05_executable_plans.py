from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_c05_executable_plans.py"
SPEC = importlib.util.spec_from_file_location("build_c05_executable_plans", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
compiler = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compiler)


def test_plan_compiler_reports_exact_missing_control_kinds_without_promoting_cases():
    plans, report = compiler.compile_plans()
    skipped = {row["case_id"]: row for row in report["skipped"]}

    for case_id in (
        "MGL5-INF-0013",
        "MGL5-INF-0014",
        "MGL5-INF-0015",
        "MGL5-INF-0601",
    ):
        assert skipped[case_id]["reason"] == "NEGATIVE_CONTROL_NOT_AUTHORED"
        assert skipped[case_id]["missing_controls"] == ["negative"]

    assert skipped["MGL5-INF-0112"]["reason"] == "BOTH_CONTROLS_NOT_AUTHORED"
    assert skipped["MGL5-INF-0112"]["missing_controls"] == ["negative", "boundary"]
    assert report["compiled_executable_plans"] == len(plans) == 79
    assert report["skipped_specs"] == 24
    assert report["not_in_plan_set"] == 921
    assert report["certification"] == "NOT_PASSED"
