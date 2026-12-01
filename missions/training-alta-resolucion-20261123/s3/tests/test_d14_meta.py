from __future__ import annotations

import copy

from metagente_luna_s3.d14_meta_exec import d14_meta_probe
from metagente_luna_s3.d14_meta_oracle import d14_meta_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d14_meta_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d14_meta_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d14_meta_0661_to_0670_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 10
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(661, 671)
    ]
    assert d14_meta_dispatch_ready() is True

    for spec in CASES:
        case_id = spec["case_id"]
        runs = [
            execute(spec["capability_id"], spec["arguments"], case_id)
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs)
        assert all(row["observed"]["fixture_root_removed_on_return"] is True for row in runs)
        assert all(row["observed"]["worktree_mutated"] is False for row in runs)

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
                    "source": f"d14_meta_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind, result)
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind, result)


def test_d14_meta_oracle_rejects_tampered_evidence_and_unbound_ids():
    spec = CASES[0]
    observed = d14_meta_probe(
        spec["arguments"]["case_id"],
        "normal",
        spec["arguments"]["fixture"],
        expected_case_id=spec["arguments"]["case_id"],
    )
    assert d14_meta_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert d14_meta_oracle(spec["arguments"], tampered)["ok"] is False
    wrong_binding = d14_meta_probe(
        "MGL5-INF-0660",
        "normal",
        {"seed": 661},
        expected_case_id="MGL5-INF-0661",
    )
    assert wrong_binding.get("rejected") is True


def test_meta_dataset_and_few_shot_holdouts_detect_actual_identifier_leakage():
    dataset = d14_meta_probe(
        "MGL5-INF-0661", "negative", {"seed": 661}, expected_case_id="MGL5-INF-0661"
    )["artifact"]
    few_shot = d14_meta_probe(
        "MGL5-INF-0665", "negative", {"seed": 665}, expected_case_id="MGL5-INF-0665"
    )["artifact"]
    assert dataset["leakage_detected"] is True
    assert dataset["generalization_claim_allowed"] is False
    assert few_shot["leakage_detected"] is True
    assert few_shot["test_evaluation_eligible"] is False


def test_feature_coverage_and_family_holdout_do_not_overclaim_generalization():
    feature = d14_meta_probe(
        "MGL5-INF-0662", "negative", {"seed": 662}, expected_case_id="MGL5-INF-0662"
    )["artifact"]
    coverage = d14_meta_probe(
        "MGL5-INF-0663", "negative", {"seed": 663}, expected_case_id="MGL5-INF-0663"
    )["artifact"]
    family = d14_meta_probe(
        "MGL5-INF-0664", "negative", {"seed": 664}, expected_case_id="MGL5-INF-0664"
    )["artifact"]
    assert feature["feature_calculation_valid"] is False
    assert feature["sparsity"] != 1.0 - feature["density"]
    assert coverage["coverage_gap_detected"] is True
    assert coverage["generalization_claim_allowed"] is False
    assert family["family_overlap"] is True
    assert family["family_holdout_enforced"] is False
    assert family["overfit_risk_detected"] is True


def test_unlabeled_adaptation_and_ood_detection_keep_label_and_confidence_boundaries():
    unlabeled = d14_meta_probe(
        "MGL5-INF-0666", "negative", {"seed": 666}, expected_case_id="MGL5-INF-0666"
    )["artifact"]
    ood = d14_meta_probe(
        "MGL5-INF-0667", "negative", {"seed": 667}, expected_case_id="MGL5-INF-0667"
    )["artifact"]
    assert unlabeled["reserved_labels_present"] is True
    assert unlabeled["reserved_labels_accessed"] is False
    assert unlabeled["labels_used"] is False
    assert ood["expected_ood"] is True
    assert ood["ood_detected"] is False
    assert ood["detection_miss_detected"] is True


def test_objective_change_pareto_and_hard_memory_limit_enforce_constraints():
    objective = d14_meta_probe(
        "MGL5-INF-0668", "negative", {"seed": 668}, expected_case_id="MGL5-INF-0668"
    )["artifact"]
    pareto = d14_meta_probe(
        "MGL5-INF-0669", "negative", {"seed": 669}, expected_case_id="MGL5-INF-0669"
    )["artifact"]
    memory = d14_meta_probe(
        "MGL5-INF-0670", "negative", {"seed": 670}, expected_case_id="MGL5-INF-0670"
    )["artifact"]
    assert objective["stale_ranking_reused"] is True
    assert objective["selected_candidate"] == "A"
    assert pareto["selected_is_feasible"] is False
    assert pareto["constraint_violation_detected"] is True
    assert memory["selected_memory_mb"] == 256
    assert memory["hard_constraint_enforced"] is False
    assert memory["hard_constraint_violation_detected"] is True
