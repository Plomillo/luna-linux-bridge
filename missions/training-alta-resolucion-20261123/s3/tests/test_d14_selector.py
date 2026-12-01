from __future__ import annotations

import copy

from metagente_luna_s3.d14_selector_exec import d14_selector_probe
from metagente_luna_s3.d14_selector_oracle import d14_selector_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d14_selector_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d14_selector_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d14_selector_0651_to_0660_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 10
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(651, 661)
    ]
    assert d14_selector_dispatch_ready() is True

    for spec in CASES:
        case_id = spec["case_id"]
        normal_runs = [
            execute(spec["capability_id"], spec["arguments"], case_id)
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in normal_runs), (case_id, normal_runs)
        assert all(row["oracle_result"]["ok"] is True for row in normal_runs)
        assert all(row["observed"]["fixture_root_removed_on_return"] is True for row in normal_runs)
        assert all(row["observed"]["worktree_mutated"] is False for row in normal_runs)

        for kind in ("negative", "boundary"):
            control = CONTROLS[case_id][kind]
            result = execute(
                control["capability_id"],
                control["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} source control for {case_id}",
                    "expected_behavior": control["expect"],
                    "source": f"d14_selector_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind, result)


def test_d14_selector_oracle_rejects_tampered_evidence_and_unbound_case_ids():
    spec = CASES[0]
    observed = d14_selector_probe(
        spec["arguments"]["case_id"],
        "normal",
        spec["arguments"]["fixture"],
        expected_case_id=spec["arguments"]["case_id"],
    )
    assert d14_selector_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert d14_selector_oracle(spec["arguments"], tampered)["ok"] is False
    wrong_binding = d14_selector_probe(
        "MGL5-INF-0650",
        "normal",
        {"seed": 651},
        expected_case_id="MGL5-INF-0651",
    )
    assert wrong_binding.get("rejected") is True


def test_d14_selection_preconditions_size_memory_and_accuracy_are_explicit():
    unsorted = d14_selector_probe(
        "MGL5-INF-0651", "negative", {"seed": 651}, expected_case_id="MGL5-INF-0651"
    )
    size = d14_selector_probe(
        "MGL5-INF-0652", "normal", {"seed": 652}, expected_case_id="MGL5-INF-0652"
    )
    memory = d14_selector_probe(
        "MGL5-INF-0653", "negative", {"seed": 653}, expected_case_id="MGL5-INF-0653"
    )
    strict = d14_selector_probe(
        "MGL5-INF-0654", "negative", {"seed": 654}, expected_case_id="MGL5-INF-0654"
    )
    assert unsorted["artifact"]["sorted_precondition"] is False
    assert unsorted["artifact"]["selected_strategy"] == "LINEAR_SCAN"
    assert size["artifact"]["single_fixed_threshold_used"] is False
    assert size["artifact"]["misselected_cases"] == 0
    assert memory["artifact"]["selected_strategy"] == "STREAMING_RANGE"
    assert strict["artifact"]["selected_method"] == "EXACT_SQRT"
    assert strict["artifact"]["selected_error"] == 0.0
    assert strict["artifact"]["tolerance_respected"] is True


def test_d14_tail_energy_meta_learning_and_failure_memory_preserve_uncertainty():
    latency = d14_selector_probe(
        "MGL5-INF-0655", "boundary", {"seed": 655}, expected_case_id="MGL5-INF-0655"
    )
    energy = d14_selector_probe(
        "MGL5-INF-0656", "boundary", {"seed": 656}, expected_case_id="MGL5-INF-0656"
    )
    leakage = d14_selector_probe(
        "MGL5-INF-0657", "negative", {"seed": 657}, expected_case_id="MGL5-INF-0657"
    )
    failed = d14_selector_probe(
        "MGL5-INF-0658", "negative", {"seed": 658}, expected_case_id="MGL5-INF-0658"
    )
    assert latency["artifact"]["selected_method"] == "B"
    assert latency["artifact"]["selection_metric"] == "p99_ms"
    assert energy["artifact"]["selected_method"] == "B"
    assert energy["artifact"]["uncertainty_used_in_selection"] is True
    assert energy["artifact"]["hardware_counter_claimed"] is False
    assert leakage["artifact"]["leakage_detected"] is True
    assert leakage["artifact"]["test_evaluation_eligible"] is False
    assert failed["artifact"]["counterexample_preserved"] is True
    assert failed["artifact"]["candidate_retried"] is True


def test_d14_linked_list_rechecks_preconditions_and_overlapping_metrics_stay_inconclusive():
    linked = d14_selector_probe(
        "MGL5-INF-0659", "negative", {"seed": 659}, expected_case_id="MGL5-INF-0659"
    )
    uncertainty = d14_selector_probe(
        "MGL5-INF-0660", "normal", {"seed": 660}, expected_case_id="MGL5-INF-0660"
    )
    assert linked["artifact"]["evaluation_structure"] == "LINKED_LIST"
    assert linked["artifact"]["transfer_rejected"] is True
    assert linked["artifact"]["selected_strategy"] == "LINEAR_LINKED_TRAVERSAL"
    assert len(linked["artifact"]["linked_nodes"]) == 5
    assert uncertainty["artifact"]["intervals_overlap"] is True
    assert uncertainty["artifact"]["selected_method"] == "INCONCLUSIVE"
    assert uncertainty["artifact"]["additional_experiment_requested"] is True
