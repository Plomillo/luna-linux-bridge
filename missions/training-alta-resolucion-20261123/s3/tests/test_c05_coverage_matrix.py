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
    assert summary["counts"]["normal_spec_defined"] == 661
    assert summary["counts"]["ready_for_execution"] == 661
    assert summary["counts"]["blocked"] == 339
    assert summary["counts"]["interpreter_candidates"] == 16
    assert summary["counts"]["interpreter_ready"] == 16
    assert summary["counts"]["interpreter_blocked"] == 0
    assert summary["counts"]["interpreter_registered"] == 16
    assert summary["counts"]["no_normal_spec_and_no_interpreter_candidate"] == 339
    assert summary["counts"]["normal_spec_incomplete"] == 0
    assert summary["certification"] == "NOT_PASSED"


def test_coverage_matrix_identifies_missing_plan_and_control_reasons():
    rows, summary = coverage.build()
    by_id = {row["CASE_ID"]: row for row in rows}

    assert by_id["MGL5-INF-0001"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0220"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0006"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0054"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0055"]["ready_for_execution"] is True
    assert "NORMAL_EXECUTION_SPEC_MISSING" not in by_id["MGL5-INF-0054"]["blockers"]
    assert by_id["MGL5-INF-0103"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0107"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0108"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0104"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0105"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0109"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0218"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0221"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0222"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0248"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0235"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0246"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0228"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0231"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0230"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0265"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0239"]["normal_spec_defined"] is True
    assert by_id["MGL5-INF-0467"]["normal_spec_defined"] is True
    assert by_id["MGL5-INF-0502"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0505"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0510"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0521"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0522"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0523"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0525"]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0210", "MGL5-INF-0224", "MGL5-INF-0225", "MGL5-INF-0232", "MGL5-INF-0240", "MGL5-INF-0241", "MGL5-INF-0242", "MGL5-INF-0245"):
        assert by_id[case_id]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0239"]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0251", "MGL5-INF-0252", "MGL5-INF-0253", "MGL5-INF-0254", "MGL5-INF-0255", "MGL5-INF-0256"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0295", "MGL5-INF-0296", "MGL5-INF-0297", "MGL5-INF-0298", "MGL5-INF-0299"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0331", "MGL5-INF-0332", "MGL5-INF-0333", "MGL5-INF-0334", "MGL5-INF-0336", "MGL5-INF-0337", "MGL5-INF-0338"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in (f"MGL5-INF-{number:04d}" for number in range(340, 351)):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0381", "MGL5-INF-0382", "MGL5-INF-0383", "MGL5-INF-0386", "MGL5-INF-0387", "MGL5-INF-0390", "MGL5-INF-0392"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0379", "MGL5-INF-0380", "MGL5-INF-0384", "MGL5-INF-0385", "MGL5-INF-0388", "MGL5-INF-0393", "MGL5-INF-0396", "MGL5-INF-0398"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0389", "MGL5-INF-0391", "MGL5-INF-0394", "MGL5-INF-0395", "MGL5-INF-0397", "MGL5-INF-0399", "MGL5-INF-0400"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0455", "MGL5-INF-0456", "MGL5-INF-0457", "MGL5-INF-0458", "MGL5-INF-0460", "MGL5-INF-0461", "MGL5-INF-0462"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0459", "MGL5-INF-0463", "MGL5-INF-0464", "MGL5-INF-0465", "MGL5-INF-0466", "MGL5-INF-0468", "MGL5-INF-0469"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0472", "MGL5-INF-0473", "MGL5-INF-0474", "MGL5-INF-0475", "MGL5-INF-0476", "MGL5-INF-0477", "MGL5-INF-0478"):
        assert by_id[case_id]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0308"]["ready_for_execution"] is True
    for case_id in (f"MGL5-INF-{number:04d}" for number in range(651, 671)):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in (f"MGL5-INF-{number:04d}" for number in range(351, 379)):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0281", "MGL5-INF-0282", "MGL5-INF-0283", "MGL5-INF-0284", "MGL5-INF-0285"):
        assert by_id[case_id]["ready_for_execution"] is True
    for case_id in ("MGL5-INF-0301", "MGL5-INF-0302", "MGL5-INF-0303", "MGL5-INF-0304", "MGL5-INF-0305", "MGL5-INF-0306", "MGL5-INF-0307", "MGL5-INF-0309", *[f"MGL5-INF-{number:04d}" for number in range(310, 322)], "MGL5-INF-0322", "MGL5-INF-0323", "MGL5-INF-0324", "MGL5-INF-0325", "MGL5-INF-0326", "MGL5-INF-0327", "MGL5-INF-0328", "MGL5-INF-0329", "MGL5-INF-0330", "MGL5-INF-0335", "MGL5-INF-0339"):
        assert by_id[case_id]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0121"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0126"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0106"]["interpreter_status"] == "READY"
    assert by_id["MGL5-INF-0106"]["ready_for_execution"] is True
    assert "INTERPRETER_CANDIDATE_NOT_READY" not in by_id["MGL5-INF-0106"]["blockers"]
    assert summary["blocker_counts"]["NORMAL_EXECUTION_SPEC_MISSING"] == 339


def test_require_complete_gate_fails_closed_for_incomplete_population(monkeypatch):
    monkeypatch.setattr("sys.argv", ["build_c05_coverage_matrix.py", "--require-complete"])
    assert coverage.main() == 1


def test_executable_plan_compiler_matches_all_coverage_ready_case_ids():
    plan_script = Path(__file__).parents[1] / "scripts" / "build_c05_executable_plans.py"
    plan_spec = importlib.util.spec_from_file_location("build_c05_executable_plans", plan_script)
    assert plan_spec is not None and plan_spec.loader is not None
    plan_compiler = importlib.util.module_from_spec(plan_spec)
    plan_spec.loader.exec_module(plan_compiler)

    plans, report = plan_compiler.compile_plans()
    rows, _ = coverage.build()
    expected_ids = {row["CASE_ID"] for row in rows if row["ready_for_execution"]}
    compiled_ids = {plan["CASE_ID"] for plan in plans}

    assert compiled_ids == expected_ids
    assert "MGL5-INF-0265" in compiled_ids
    assert "MGL5-INF-0239" in compiled_ids
    assert "MGL5-INF-0467" in compiled_ids
    assert report["compiled_executable_plans"] == 661
    assert report["not_in_plan_set"] == 339
    assert report["skipped_specs"] == 0
    assert report["coverage_blocked_case_count"] == 339

def test_d15_and_d16_family_plans_and_both_controls_are_in_coverage():
    rows, summary = coverage.build()
    by_id = {row["CASE_ID"]: row for row in rows}
    family_ids = [f"MGL5-INF-{number:04d}" for number in range(651, 671)] + [f"MGL5-INF-{number:04d}" for number in range(701, 763)] + [f"MGL5-INF-{number:04d}" for number in range(766, 801)]

    assert all(by_id[case_id]["normal_spec_defined"] for case_id in family_ids)
    assert all(by_id[case_id]["negative_control_defined"] for case_id in family_ids)
    assert all(by_id[case_id]["boundary_control_defined"] for case_id in family_ids)
    assert all(by_id[case_id]["ready_for_execution"] for case_id in family_ids)
    assert summary["counts"]["normal_spec_defined"] == 661
    assert summary["counts"]["ready_for_execution"] == 661


def test_exact_v4_634_case_id_reconciliation_is_id_based_and_never_promotes_execution():
    rows, summary = coverage.build()
    report = summary["v4_pending_plan_coverage"]
    source = summary["v4_pending_source"]
    assert source["candidate_count"] == 634
    assert source["candidate_unique_ids"] == 634
    assert len(report["ready_plan_ids"]) + len(report["missing_or_blocked_ids"]) == 634
    assert report["ready_for_execution"] == len(report["ready_plan_ids"])
    assert report["still_missing_or_blocked"] == len(report["missing_or_blocked_ids"])
    assert report["state_semantics"] == "PLAN_COVERAGE_ONLY_NOT_EXECUTION_OR_CERTIFICATION"
    assert summary["certification"] == "NOT_PASSED"
    expected_d16 = {
        "MGL5-INF-0761", "MGL5-INF-0762",
        *{f"MGL5-INF-{number:04d}" for number in range(766, 801)},
    }
    index = __import__("json").loads(coverage.V4_INDEX.read_text(encoding="utf-8"))
    v4_ids = {row["case_id"] for row in index["records"]}
    assert index["index_version"] == "V2"
    assert index["hash_completeness"] == {
        "candidate": 634,
        "m03_receipt": 634,
        "m02_plan_receipt": 634,
        "source_excerpt": 634,
    }
    assert all(len(row["candidate_sha256"]) == 64 for row in index["records"])
    assert all(len(row["m03_dependency_preflight_receipt_sha256"]) == 64 for row in index["records"])
    assert all(len(row["m02_plan_receipt_sha256"]) == 64 for row in index["records"])
    assert all(len(row["source_excerpt_sha256"]) == 64 for row in index["records"])
    assert expected_d16 <= v4_ids
    assert not ({"MGL5-INF-0763", "MGL5-INF-0764", "MGL5-INF-0765"} & v4_ids)
    matrix = {row["CASE_ID"]: row for row in rows}
    assert all(matrix[case_id]["ready_for_execution"] for case_id in expected_d16)
