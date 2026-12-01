from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from metagente_luna_s3.d12_observability_exec import observability_probe
from metagente_luna_s3.d12_observability_oracle import observability_oracle
from metagente_luna_s4.d12_observability_batch import CASES

COVERAGE_SCRIPT = Path(__file__).parents[1] / "scripts" / "build_c05_coverage_matrix.py"
COVERAGE_SPEC = importlib.util.spec_from_file_location("d12_candidate_coverage", COVERAGE_SCRIPT)
assert COVERAGE_SPEC is not None and COVERAGE_SPEC.loader is not None
coverage = importlib.util.module_from_spec(COVERAGE_SPEC)
COVERAGE_SPEC.loader.exec_module(coverage)


def test_d12_candidate_probes_recompute_normal_negative_and_boundary_variants():
    assert len(CASES) == 50
    assert [case["case_id"] for case in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(551, 601)
    ]

    for case in CASES:
        base = case["arguments"]
        case_id = case["case_id"]
        for variant in ("normal", "negative", "boundary"):
            arguments = {**base, "variant": variant}
            snapshots = [
                observability_probe(case_id, variant, arguments["fixture"])
                for _ in range(3 if variant == "normal" else 1)
            ]
            assert all(row.get("rejected") is not True for row in snapshots), (case_id, variant, snapshots)
            assert all(
                observability_oracle(arguments, row).get("ok") is True
                for row in snapshots
            ), (case_id, variant, snapshots)
            if variant == "normal":
                encoded = [
                    json.dumps(row, sort_keys=True, separators=(",", ":"))
                    for row in snapshots
                ]
                assert encoded[0] == encoded[1] == encoded[2], (case_id, encoded)
                assert snapshots[0]["fixture_written"] is True
                assert snapshots[0]["fixture_verified"] is True
                assert snapshots[0]["fixture_root_removed_on_return"] is True
                assert snapshots[0]["worktree_mutated"] is False


def test_pool_saturation_equality_boundary_keeps_timeout_and_metrics_distinct():
    observed = observability_probe("MGL5-INF-0572", "boundary", {"seed": 572})
    verdict = observability_oracle(
        {"case_id": "MGL5-INF-0572", "variant": "boundary", "fixture": {"seed": 572}},
        observed,
    )
    assert observed["wait_ms"] == observed["timeout_ms"] == 3000
    assert observed["wait_timeout_detected"] is False
    assert observed["metric_names"] == [
        "active_connections", "pool_size", "timeout_ms", "wait_ms", "waiting_requests"
    ]
    assert observed["metrics_separated"] is True
    assert verdict["ok"] is True


def test_d12_simulation_candidates_do_not_promote_unmaterialized_cases():
    rows, summary = coverage.build()
    by_id = {row["CASE_ID"]: row for row in rows}

    for number in range(551, 601):
        case_id = f"MGL5-INF-{number:04d}"
        row = by_id[case_id]
        assert row["source_defined"] is True
        if 551 <= number <= 560:
            assert row["normal_spec_defined"] is True
            assert row["normal_capability"] == "d12_observability_runtime"

            assert row["ready_for_execution"] is True
            assert row["negative_control_defined"] is True
            assert row["boundary_control_defined"] is True
        elif 562 <= number <= 568:
            assert row["normal_spec_defined"] is True
            assert row["normal_capability"] == "d12_sli_alert"
            assert row["ready_for_execution"] is True
            assert row["negative_control_defined"] is True
            assert row["boundary_control_defined"] is True
        elif 578 <= number <= 580:
            assert row["normal_spec_defined"] is True
            assert row["normal_capability"] == "d12_recovery"
            assert row["ready_for_execution"] is True
            assert row["negative_control_defined"] is True
            assert row["boundary_control_defined"] is True
        elif 573 <= number <= 577:
            assert row["normal_spec_defined"] is True
            assert row["normal_capability"] == "d12_resilience"
            assert row["ready_for_execution"] is True
            assert row["negative_control_defined"] is True
            assert row["boundary_control_defined"] is True
        elif 581 <= number <= 590:
            assert row["normal_spec_defined"] is True
            assert row["normal_capability"] == "d12_watchdog"
            assert row["ready_for_execution"] is True
            assert row["negative_control_defined"] is True
            assert row["boundary_control_defined"] is True
        elif 591 <= number <= 600:
            assert row["normal_spec_defined"] is True
            assert row["normal_capability"] == "d12_deep_observability"
            assert row["ready_for_execution"] is True
            assert row["negative_control_defined"] is True
            assert row["boundary_control_defined"] is True
        elif number == 561:
            assert row["normal_spec_defined"] is True
            assert row["normal_capability"] == "request_log"
            assert row["ready_for_execution"] is True
        else:
            assert row["normal_spec_defined"] is False
            assert row["ready_for_execution"] is False
            assert set(row["blockers"]) == {
                "NORMAL_EXECUTION_SPEC_MISSING",
                "NEGATIVE_CONTROL_MISSING",
                "BOUNDARY_CONTROL_MISSING",
            }

    assert summary["counts"]["source_defined"] == 1000
    assert summary["counts"]["ready_for_execution"] + summary["counts"]["blocked"] == 1000
    assert summary["certification"] == "NOT_PASSED"
    assert summary["counts"]["ready_for_execution"] == 575
    assert summary["counts"]["blocked"] == 425


def test_d12_probe_rejects_unbound_case_ids_variants_and_seed_mismatch():
    assert observability_probe("MGL5-INF-0550", "normal", {"seed": 551}).get("rejected") is True
    assert observability_probe("MGL5-INF-0551", "unlisted", {"seed": 551}).get("rejected") is True
    assert observability_probe("MGL5-INF-0551", "normal", {"seed": 552}).get("rejected") is True
