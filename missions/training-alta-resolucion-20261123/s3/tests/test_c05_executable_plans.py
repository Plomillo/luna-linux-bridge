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

    assert skipped["MGL5-INF-0601"]["reason"] == "NEGATIVE_CONTROL_NOT_AUTHORED"
    assert skipped["MGL5-INF-0601"]["missing_controls"] == ["negative"]
    ready_ids = {plan["CASE_ID"] for plan in plans}
    assert {"MGL5-INF-0013", "MGL5-INF-0014", "MGL5-INF-0015", "MGL5-INF-0125", "MGL5-INF-0155", "MGL5-INF-0168"} <= ready_ids

    assert skipped["MGL5-INF-0112"]["reason"] == "BOTH_CONTROLS_NOT_AUTHORED"
    assert skipped["MGL5-INF-0112"]["missing_controls"] == ["negative", "boundary"]
    assert report["compiled_executable_plans"] == len(plans) == 85
    assert report["skipped_specs"] == 18
    assert report["not_in_plan_set"] == 915
    assert report["certification"] == "NOT_PASSED"
    schema_rejected_plan = next(plan for plan in plans if plan["CASE_ID"] == "MGL5-INF-0620")
    assert schema_rejected_plan["negative"]["arguments"] == {"panels": 0}
    assert schema_rejected_plan["negative"]["control_metadata"]["expect"] == "trapezoid-zero-panels-rejected"


def test_plan_compiler_rejects_schema_invalid_normal_arguments(monkeypatch):
    import copy

    specs = copy.deepcopy(compiler.CASE_SPECS)
    normal = next(spec for spec in specs if spec["case_id"] == "MGL5-INF-0013")
    normal["arguments"] = {"value_kind": "ordinary"}
    monkeypatch.setattr(compiler, "CASE_SPECS", specs)

    plans, report = compiler.compile_plans()
    skipped = {row["case_id"]: row for row in report["skipped"]}

    assert "MGL5-INF-0013" not in {plan["CASE_ID"] for plan in plans}
    assert skipped["MGL5-INF-0013"]["reason"] == "NORMAL_ARGUMENTS_SCHEMA_INVALID"


def test_plan_compiler_rejects_schema_invalid_control_arguments(monkeypatch):
    import copy

    controls = copy.deepcopy(compiler.CONTROLS)
    controls["MGL5-INF-0013"]["boundary"]["arguments"] = {"value_kind": "ordinary"}
    monkeypatch.setattr(compiler, "CONTROLS", controls)

    plans, report = compiler.compile_plans()
    skipped = {row["case_id"]: row for row in report["skipped"]}

    assert "MGL5-INF-0013" not in {plan["CASE_ID"] for plan in plans}
    assert skipped["MGL5-INF-0013"]["reason"] == "BOUNDARY_CONTROL_ARGUMENTS_SCHEMA_INVALID"
