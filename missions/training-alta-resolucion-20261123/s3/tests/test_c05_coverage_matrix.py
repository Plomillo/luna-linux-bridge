from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_c05_coverage_matrix.py"
SPEC = importlib.util.spec_from_file_location("build_c05_coverage_matrix", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
coverage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(coverage)


def test_coverage_matrix_accounts_for_every_source_case_without_promoting_missing_plans():
    rows, summary = coverage.build()

    assert len(rows) == 1000
    assert [row["CASE_ID"] for row in rows] == [
        f"MGL5-INF-{number:04d}" for number in range(1, 1001)
    ]
    assert summary["counts"]["source_defined"] == 1000
    assert summary["counts"]["normal_spec_defined"] == 103
    assert summary["counts"]["negative_control_defined"] == 86
    assert summary["counts"]["boundary_control_defined"] == 87
    assert summary["counts"]["negative_expectations_defined"] == 86
    assert summary["counts"]["boundary_expectations_defined"] == 87
    assert summary["counts"]["ready_for_execution"] == 86
    assert summary["counts"]["blocked"] == 914
    assert summary["counts"]["interpreter_candidates"] == 7
    assert summary["counts"]["interpreter_ready"] == 2
    assert summary["counts"]["interpreter_blocked"] == 5
    assert summary["counts"]["interpreter_registered"] == 2
    assert summary["counts"]["no_normal_spec_and_no_interpreter_candidate"] == 893
    assert summary["counts"]["normal_spec_incomplete"] == 17
    assert summary["counts"]["schema_valid_normal_arguments"] == 103
    assert summary["counts"]["schema_valid_negative_controls"] == 86
    assert summary["counts"]["schema_rejection_expected_negative_controls"] == 1
    assert summary["counts"]["schema_valid_boundary_controls"] == 87
    assert summary["certification"] == "NOT_PASSED"


def test_coverage_matrix_identifies_missing_plan_and_control_reasons():
    rows, summary = coverage.build()
    by_id = {row["CASE_ID"]: row for row in rows}

    assert by_id["MGL5-INF-0001"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0006"]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0013", "MGL5-INF-0014", "MGL5-INF-0015"):
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["normal_arguments_schema_valid"] is True
        assert by_id[case_id]["negative_arguments_schema_valid"] is True
        assert by_id[case_id]["boundary_arguments_schema_valid"] is True
    assert by_id["MGL5-INF-0620"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0620"]["negative_arguments_schema_valid"] is False
    assert by_id["MGL5-INF-0620"]["negative_schema_rejection_expected"] is True
    for case_id in ("MGL5-INF-0125", "MGL5-INF-0155", "MGL5-INF-0168"):
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["normal_arguments_schema_valid"] is True
        assert by_id[case_id]["negative_arguments_schema_valid"] is True
        assert by_id[case_id]["boundary_arguments_schema_valid"] is True
    assert by_id["MGL5-INF-0100"]["ready_for_execution"] is False
    assert "NORMAL_EXECUTION_SPEC_MISSING" in by_id["MGL5-INF-0100"]["blockers"]
    assert by_id["MGL5-INF-0103"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0107"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0108"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0104"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0105"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0109"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0411"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0411"]["negative_arguments_schema_valid"] is True
    assert by_id["MGL5-INF-0411"]["boundary_arguments_schema_valid"] is True
    assert by_id["MGL5-INF-0106"]["interpreter_status"] == "BLOCKED"
    assert by_id["MGL5-INF-0106"]["ready_for_execution"] is True
    assert "INTERPRETER_CANDIDATE_NOT_READY" not in by_id["MGL5-INF-0106"]["blockers"]
    assert summary["blocker_counts"]["NORMAL_EXECUTION_SPEC_MISSING"] == 897


def test_coverage_matrix_marks_schema_invalid_control_blocked(monkeypatch):
    import copy

    controls = copy.deepcopy(coverage.CONTROLS)
    controls["MGL5-INF-0013"]["boundary"]["arguments"] = {"value_kind": "ordinary"}
    monkeypatch.setattr(coverage, "CONTROLS", controls)

    rows, _summary = coverage.build()
    row = next(item for item in rows if item["CASE_ID"] == "MGL5-INF-0013")

    assert row["ready_for_execution"] is False
    assert row["boundary_arguments_schema_valid"] is False
    assert "BOUNDARY_CONTROL_ARGUMENTS_SCHEMA_INVALID" in row["blockers"]


def test_require_complete_gate_fails_closed_for_incomplete_population(monkeypatch):
    monkeypatch.setattr("sys.argv", ["build_c05_coverage_matrix.py", "--require-complete"])
    assert coverage.main() == 1
