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
    by_id = {row["CASE_ID"]: row for row in rows}

    assert len(rows) == 1000
    assert [row["CASE_ID"] for row in rows] == [
        f"MGL5-INF-{number:04d}" for number in range(1, 1001)
    ]
    assert summary["counts"]["source_defined"] == 1000
    ready = summary["counts"]["ready_for_execution"]
    blocked = summary["counts"]["blocked"]
    assert summary["counts"]["normal_spec_defined"] == ready + summary["counts"]["normal_spec_incomplete"]
    assert ready + blocked == summary["counts"]["source_defined"] == 1000
    assert summary["counts"]["interpreter_candidates"] == 16
    assert summary["counts"]["interpreter_ready"] == 16
    assert summary["counts"]["interpreter_blocked"] == 0
    assert summary["counts"]["interpreter_registered"] == 16
    assert summary["counts"]["no_normal_spec_and_no_interpreter_candidate"] == blocked - summary["counts"]["normal_spec_incomplete"]
    assert summary["counts"]["normal_spec_incomplete"] == 1
    assert summary["counts"]["independent_control_adjudication_missing"] == 0
    assert summary["certification"] == "NOT_PASSED"
    assert summary["duplicate_case_ids"] == []
    assert summary["counts"]["ready_for_execution"] == 585
    assert summary["counts"]["blocked"] == 415
    assert by_id["MGL5-INF-0555"]["normal_spec_defined"] is True
    assert by_id["MGL5-INF-0555"]["normal_capability"] == "d12_observability_runtime"
    assert by_id["MGL5-INF-0555"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0561"]["normal_spec_defined"] is True
    assert by_id["MGL5-INF-0561"]["normal_capability"] == "request_log"
    assert by_id["MGL5-INF-0561"]["ready_for_execution"] is True
    for number in range(551, 561):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_capability"] == "d12_observability_runtime"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["ready_for_execution"] is True
    for number in range(562, 569):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] == "d12_sli_alert"
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    for number in range(573, 578):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] == "d12_resilience"
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    for number in range(578, 581):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] == "d12_recovery"
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    for number in range(581, 591):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] == "d12_watchdog"
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    for number in range(591, 601):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] == "d12_deep_observability"
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    for number in range(641, 651):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] in {
            "lorenz_system", "lorenz_sensitivity", "convex_quadratic",
            "nonconvex_landscape", "gradient_compare", "gradient_network_check",
            "mass_conservation", "energy_conservation", "seed_reproducibility",
            "scientific_audit",
        }
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    for number in range(651, 661):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] in {
            "selector_preconditions", "selector_size_cost", "selector_memory_budget",
            "selector_exactness", "selector_tail_latency", "selector_energy_budget",
            "selector_learned_threshold", "selector_failure_memory",
            "selector_transfer_preconditions", "selector_uncertainty",
        }
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    for number in range(661, 671):
        case_id = f"MGL5-INF-{number:04d}"
        assert by_id[case_id]["normal_spec_defined"] is True
        assert by_id[case_id]["normal_capability"] in {
            "meta_dataset_provenance", "meta_feature_profile", "bias_coverage_guard",
            "family_holdout_overfit", "few_shot_holdout", "unlabeled_domain_adapt",
            "ood_shift_detector", "objective_reweight", "pareto_frontier",
            "hard_memory_budget",
        }
        assert by_id[case_id]["ready_for_execution"] is True
        assert by_id[case_id]["negative_control_defined"] is True
        assert by_id[case_id]["boundary_control_defined"] is True
    assert by_id["MGL5-INF-0503"]["normal_capability"] == "d11_orchestration_probe"
    assert by_id["MGL5-INF-0503"]["ready_for_execution"] is True
    assert "INDEPENDENT_CONTROL_ADJUDICATION_MISSING" not in by_id["MGL5-INF-0503"]["blockers"]
    assert by_id["MGL5-INF-0065"]["source_defined"] is True
    assert by_id["MGL5-INF-0065"]["normal_spec_defined"] is True
    assert by_id["MGL5-INF-0065"]["ready_for_execution"] is True
    assert by_id["MGL5-INF-0066"]["normal_spec_defined"] is True
    assert by_id["MGL5-INF-0066"]["ready_for_execution"] is False
    assert "NORMAL_CAPABILITY_UNREGISTERED" in by_id["MGL5-INF-0066"]["blockers"]
    assert "NEGATIVE_CONTROL_MISSING" in by_id["MGL5-INF-0066"]["blockers"]
    assert "BOUNDARY_CONTROL_MISSING" in by_id["MGL5-INF-0066"]["blockers"]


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
    assert summary["blocker_counts"]["NORMAL_EXECUTION_SPEC_MISSING"] == summary["counts"]["blocked"] - summary["counts"]["normal_spec_incomplete"]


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
    assert report["compiled_executable_plans"] == len(expected_ids)
    assert report["not_in_plan_set"] == 1000 - len(expected_ids)
    rows, _ = coverage.build()
    expected_skipped = sum(row["normal_spec_defined"] and not row["ready_for_execution"] for row in rows)
    assert report["skipped_specs"] == expected_skipped
