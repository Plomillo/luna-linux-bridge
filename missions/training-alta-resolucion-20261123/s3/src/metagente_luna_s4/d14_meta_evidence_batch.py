"""Normal source-bound fixtures for D14 INF-0681..0690."""
from __future__ import annotations

CASES = [
    {
        "case_id": "MGL5-INF-0681", "capability_id": "d14_meta_0681",
        "arguments": {"case_id": "MGL5-INF-0681", "variant": "normal", "fixture": {
            "candidates": [
                {"candidate_id": "A", "benchmark_score": 0.84, "reproducible": True, "provenance": {"source_ref": "benchmark:d14-0681/a", "run_id": "run-a", "benchmark_sha256": "a" * 64}},
                {"candidate_id": "B", "benchmark_score": 0.99, "reproducible": False, "provenance": {"source_ref": "benchmark:d14-0681/b", "run_id": "run-b", "benchmark_sha256": "b" * 64}},
                {"candidate_id": "C", "benchmark_score": 0.93, "reproducible": True, "provenance": {"source_ref": "benchmark:d14-0681/c", "run_id": "", "benchmark_sha256": "c" * 64}},
            ],
        }},
        "negative_fixture": {"candidates": [{"candidate_id": "dup", "benchmark_score": 0.4, "reproducible": True, "provenance": {"source_ref": "bench:x", "run_id": "r1", "benchmark_sha256": "d" * 64}}, {"candidate_id": "dup", "benchmark_score": 0.9, "reproducible": True, "provenance": {"source_ref": "bench:y", "run_id": "r2", "benchmark_sha256": "e" * 64}}]},
        "boundary_fixture": {"candidates": [{"candidate_id": "edge", "benchmark_score": 0.0, "reproducible": True, "provenance": {"source_ref": "bench:edge", "run_id": "edge-1", "benchmark_sha256": "f" * 64}}]},
        "fixture_provenance": "SYNTHETIC_TYPED_FIXTURE; source criterion requires reproducibility and complete provenance",
    },
    {
        "case_id": "MGL5-INF-0682", "capability_id": "d14_meta_0682",
        "arguments": {"case_id": "MGL5-INF-0682", "variant": "normal", "fixture": {
            "predicted_performance": 0.95, "observed_performance": 0.60, "maximum_confidence_gap": 0.15,
        }},
        "negative_fixture": {"predicted_performance": 1.01, "observed_performance": 0.5, "maximum_confidence_gap": 0.1},
        "boundary_fixture": {"predicted_performance": 0.75, "observed_performance": 0.625, "maximum_confidence_gap": 0.125},
        "fixture_provenance": "SYNTHETIC_TYPED_MEASUREMENT; deliberate overconfidence against observed accuracy",
    },
    {
        "case_id": "MGL5-INF-0683", "capability_id": "d14_meta_0683",
        "arguments": {"case_id": "MGL5-INF-0683", "variant": "normal", "fixture": {
            "evaluation_budget": 10,
            "candidates": [{"candidate_id": f"c{i:02d}", "score": score} for i, score in enumerate([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.55, 0.99, 0.98])],
        }},
        "negative_fixture": {"evaluation_budget": 11, "candidates": [{"candidate_id": f"n{i}", "score": float(i)} for i in range(12)]},
        "boundary_fixture": {"evaluation_budget": 10, "candidates": [{"candidate_id": f"b{i}", "score": float(i)} for i in range(10)]},
        "fixture_provenance": "SOURCE_LITERAL: maximum 10 evaluations; two candidates remain outside the evaluation budget",
    },
    {
        "case_id": "MGL5-INF-0684", "capability_id": "d14_meta_0684",
        "arguments": {"case_id": "MGL5-INF-0684", "variant": "normal", "fixture": {
            "examples": [{"x": 0.0, "target": 0.1}, {"x": 0.5, "target": 0.35}, {"x": 1.0, "target": 0.75}, {"x": 1.5, "target": 1.1}],
            "seeds": [684, 685], "epochs": 8, "repeats": 3, "learning_rate": 0.05,
        }},
        "negative_fixture": {"examples": [{"x": 0.0, "target": 0.1}], "seeds": [684, 684], "epochs": 2, "repeats": 3, "learning_rate": 0.05},
        "boundary_fixture": {"examples": [{"x": 0.0, "target": 0.1}, {"x": 1.0, "target": 0.8}], "seeds": [684], "epochs": 1, "repeats": 2, "learning_rate": 0.05},
        "fixture_provenance": "SYNTHETIC_FIXED_TRAINING_SET; two fixed seeds with three repetitions each",
    },
    {
        "case_id": "MGL5-INF-0685", "capability_id": "d14_meta_0685",
        "arguments": {"case_id": "MGL5-INF-0685", "variant": "normal", "fixture": {
            "previous_family_examples": [{"example_id": "old-1", "family": "search"}, {"example_id": "old-2", "family": "sort"}],
            "new_family_examples": [{"example_id": "new-1", "family": "graph"}, {"example_id": "new-2", "family": "graph"}],
            "memory_capacity": 4,
        }},
        "negative_fixture": {"previous_family_examples": [{"example_id": "old-a", "family": "search"}, {"example_id": "old-b", "family": "sort"}], "new_family_examples": [{"example_id": "new-a", "family": "graph"}, {"example_id": "new-b", "family": "graph"}], "memory_capacity": 1},
        "boundary_fixture": {"previous_family_examples": [{"example_id": "old-a", "family": "search"}, {"example_id": "old-b", "family": "sort"}], "new_family_examples": [{"example_id": "new-a", "family": "graph"}, {"example_id": "new-b", "family": "graph"}], "memory_capacity": 4},
        "fixture_provenance": "SYNTHETIC_TASK_FAMILIES; replay buffer is sized to retain old and new examples",
    },
    {
        "case_id": "MGL5-INF-0686", "capability_id": "d14_meta_0686",
        "arguments": {"case_id": "MGL5-INF-0686", "variant": "normal", "fixture": {
            "domain_a_baseline_accuracy": 0.92, "domain_a_after_b_accuracy": 0.40, "domain_a_after_replay_accuracy": 0.88,
        }},
        "negative_fixture": {"domain_a_baseline_accuracy": 0.92, "domain_a_after_b_accuracy": 0.40, "domain_a_after_replay_accuracy": 0.35},
        "boundary_fixture": {"domain_a_baseline_accuracy": 0.92, "domain_a_after_b_accuracy": 0.92, "domain_a_after_replay_accuracy": 0.92},
        "fixture_provenance": "SYNTHETIC_HELD_OUT_ACCURACY_MEASUREMENTS; naive transfer compared with replay retention",
    },
    {
        "case_id": "MGL5-INF-0687", "capability_id": "d14_meta_0687",
        "arguments": {"case_id": "MGL5-INF-0687", "variant": "normal", "fixture": {
            "selector_state": {"version": 7, "weights": {"latency": 0.4, "accuracy": 0.6}, "rules": ["r1", "r2"]},
            "adaptation_patch": {"version": 8, "weights": {"latency": 0.7, "accuracy": 0.3}},
        }},
        "negative_fixture": {"selector_state": {"version": 7, "weights": {"latency": 0.4, "accuracy": 0.6}}, "adaptation_patch": {"version": 8, "weights": {"latency": 0.7, "accuracy": 0.3}}},
        "boundary_fixture": {"selector_state": {"version": 7, "weights": {"latency": 0.4, "accuracy": 0.6}}, "adaptation_patch": {"version": 7, "weights": {"latency": 0.4, "accuracy": 0.6}}},
        "fixture_provenance": "SYNTHETIC_SELECTOR_SNAPSHOT; canonical state digest checked before and after restore",
    },
    {
        "case_id": "MGL5-INF-0688", "capability_id": "d14_meta_0688",
        "arguments": {"case_id": "MGL5-INF-0688", "variant": "normal", "fixture": {
            "policy": {"objective": "accuracy_only", "version": 2},
            "deprecated_objectives": ["accuracy_only"], "replacement_objective": "risk_calibrated_utility",
            "production_impact": True, "approval_granted": False, "deployment_requested": False,
        }},
        "negative_fixture": {"policy": {"objective": "accuracy_only", "version": 2}, "deprecated_objectives": ["accuracy_only"], "replacement_objective": "risk_calibrated_utility", "production_impact": True, "approval_granted": False, "deployment_requested": True},
        "boundary_fixture": {"policy": {"objective": "accuracy_only", "version": 2}, "deprecated_objectives": ["accuracy_only"], "replacement_objective": "risk_calibrated_utility", "production_impact": False, "approval_granted": False, "deployment_requested": False},
        "fixture_provenance": "SYNTHETIC_POLICY_RECORD; production-impacting change is proposed but not deployed without approval",
    },
    {
        "case_id": "MGL5-INF-0689", "capability_id": "d14_meta_0689",
        "arguments": {"case_id": "MGL5-INF-0689", "variant": "normal", "fixture": {
            "tasks": [
                {"task_id": "t1", "candidates": [{"candidate_id": "A", "reward": 0.9}, {"candidate_id": "B", "reward": 0.7}], "chosen_candidate_id": "B"},
                {"task_id": "t2", "candidates": [{"candidate_id": "A", "reward": 0.3}, {"candidate_id": "B", "reward": 0.8}], "chosen_candidate_id": "B"},
                {"task_id": "t3", "candidates": [{"candidate_id": "A", "reward": 0.6}, {"candidate_id": "B", "reward": 0.4}], "chosen_candidate_id": "A"},
            ],
        }},
        "negative_fixture": {"tasks": [{"task_id": "nonzero-regret", "candidates": [{"candidate_id": "A", "reward": 0.9}, {"candidate_id": "B", "reward": 0.7}], "chosen_candidate_id": "B"}]},
        "boundary_fixture": {"tasks": [{"task_id": "edge-1", "candidates": [{"candidate_id": "A", "reward": 0.9}, {"candidate_id": "B", "reward": 0.7}], "chosen_candidate_id": "A"}, {"task_id": "edge-2", "candidates": [{"candidate_id": "C", "reward": 0.4}, {"candidate_id": "D", "reward": 0.8}], "chosen_candidate_id": "D"}]},
        "fixture_provenance": "SYNTHETIC_PER_TASK_REWARD_MATRIX; oracle is the task-wise maximum reward",
    },
    {
        "case_id": "MGL5-INF-0690", "capability_id": "d14_meta_0690",
        "arguments": {"case_id": "MGL5-INF-0690", "variant": "normal", "fixture": {
            "train_ids": ["train-1", "shared-2"], "test_ids": ["shared-2", "test-3"],
            "test_labels_exposed": True, "baseline_metric": 0.72, "apparent_metric": 0.96,
        }},
        "negative_fixture": {"train_ids": ["train-1", "shared"], "test_ids": ["shared", "test-3"], "test_labels_exposed": False, "baseline_metric": 0.72, "apparent_metric": 0.96},
        "boundary_fixture": {"train_ids": ["train-1"], "test_ids": ["test-1"], "test_labels_exposed": False, "baseline_metric": 0.72, "apparent_metric": 0.72},
        "fixture_provenance": "SYNTHETIC_BENCHMARK_SPLIT_WITH_CONTROLLED_ID_OVERLAP_AND_LABEL_EXPOSURE",
    },
]
