"""Source-bound normal fixtures for D14 cases INF-0651–0660."""
from __future__ import annotations

from metagente_luna_s4.d14_adaptive_batch2 import CASES2

_PAIRS = [{"size": n, "time": 100 - n, "target": 55} for n in range(1, 101)]
_TRAIN = _PAIRS[:80]
_TEST = _PAIRS[80:]

CASES = [
    {
        "case_id": "MGL5-INF-0651", "capability_id": "d14_0651",
        "arguments": {"case_id": "MGL5-INF-0651", "variant": "normal", "fixture": {"ordered": True, "values": [1, 3, 5, 7, 9], "target": 7}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0651", "variant": "negative", "fixture": {"ordered": True, "values": [4, 1, 3], "target": 1}},
        "boundary_fixture": {"case_id": "MGL5-INF-0651", "variant": "boundary", "fixture": {"ordered": True, "values": [1], "target": 1}},
    },
    {
        "case_id": "MGL5-INF-0652", "capability_id": "d14_0652",
        "arguments": {"case_id": "MGL5-INF-0652", "variant": "normal", "fixture": {"calibrated": True, "measurements": [{"size": 10, "linear_cost": 10, "binary_cost": 4}, {"size": 10000, "linear_cost": 10000, "binary_cost": 14}, {"size": 10000000, "linear_cost": 10000000, "binary_cost": 24}]}},
        "fixture_provenance": "SOURCE_LITERAL: sizes 10,10000,10000000",
        "negative_fixture": {"case_id": "MGL5-INF-0652", "variant": "negative", "fixture": {"calibrated": False, "measurements": [{"size": 10, "linear_cost": 10, "binary_cost": 4}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0652", "variant": "boundary", "fixture": {"calibrated": True, "measurements": [{"size": 1, "linear_cost": 1, "binary_cost": 1}]}},
    },
    {
        "case_id": "MGL5-INF-0653", "capability_id": "d14_0653",
        "arguments": {"case_id": "MGL5-INF-0653", "variant": "normal", "fixture": {"memory_budget": 64, "strategies": [{"name": "fast", "memory": 96, "time": 1}, {"name": "balanced", "memory": 48, "time": 4}, {"name": "low-memory", "memory": 16, "time": 8}]}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0653", "variant": "negative", "fixture": {"memory_budget": 8, "strategies": [{"name": "fast", "memory": 96, "time": 1}, {"name": "balanced", "memory": 48, "time": 4}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0653", "variant": "boundary", "fixture": {"memory_budget": 16, "strategies": [{"name": "minimum", "memory": 16, "time": 5}]}},
    },
    {
        "case_id": "MGL5-INF-0654", "capability_id": "d14_0654",
        "arguments": {"case_id": "MGL5-INF-0654", "variant": "normal", "fixture": {"max_error": 0.01, "exact": {"cost": 10}, "approximate": {"error": 0.005, "cost": 3}}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0654", "variant": "negative", "fixture": {"max_error": 0.001, "exact": {"cost": 1}, "approximate": {"error": -0.02, "cost": 0.1}}},
        "boundary_fixture": {"case_id": "MGL5-INF-0654", "variant": "boundary", "fixture": {"max_error": 0.01, "exact": {"cost": 10}, "approximate": {"error": 0.01, "cost": 9}}},
    },
    {
        "case_id": "MGL5-INF-0655", "capability_id": "d14_0655",
        "arguments": {"case_id": "MGL5-INF-0655", "variant": "normal", "fixture": {"deadline_ms": 100, "methods": [{"name": "average-fast", "p95_ms": 5, "p99_ms": 150}, {"name": "tail-safe", "p95_ms": 20, "p99_ms": 90}]}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0655", "variant": "negative", "fixture": {"deadline_ms": 10, "methods": [{"name": "over-tail", "p95_ms": 5, "p99_ms": 20}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0655", "variant": "boundary", "fixture": {"deadline_ms": 10, "methods": [{"name": "exact-tail", "p95_ms": 5, "p99_ms": 10}]}},
    },
    {
        "case_id": "MGL5-INF-0656", "capability_id": "d14_0656",
        "arguments": {"case_id": "MGL5-INF-0656", "variant": "normal", "fixture": {"energy_budget_mj": 0.5, "measurements": [{"name": "A", "energy_mj": 30, "operations": 100, "unit": "mJ", "uncertainty": 0.03}, {"name": "B", "energy_mj": 40, "operations": 100, "unit": "mJ", "uncertainty": 0.05}]}},
        "fixture_provenance": "SYNTHETIC_MEASUREMENTS_NOT_PLATFORM_ENERGY",
        "negative_fixture": {"case_id": "MGL5-INF-0656", "variant": "negative", "fixture": {"energy_budget_mj": 1, "measurements": [{"name": "A", "energy_mj": 3, "operations": 1, "unit": "J"}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0656", "variant": "boundary", "fixture": {"energy_budget_mj": 0.3, "measurements": [{"name": "A", "energy_mj": 3, "operations": 10, "unit": "mJ", "uncertainty": 0}]}},
    },
    {
        "case_id": "MGL5-INF-0657", "capability_id": "d14_0657",
        "arguments": {"case_id": "MGL5-INF-0657", "variant": "normal", "fixture": {"train": _TRAIN, "test": _TEST, "candidate_thresholds": [20, 40, 45, 60], "baseline_threshold": 1000, "split_id": "D14-0657-80-20-fixed-seed"}},
        "fixture_provenance": "SOURCE_LITERAL: 100 synthetic pairs, 80 train / 20 held-out",
        "negative_fixture": {"case_id": "MGL5-INF-0657", "variant": "negative", "fixture": {"train": _TRAIN, "test": _TEST, "candidate_thresholds": [20, 40], "baseline_threshold": 1000, "split_id": "test-leak", "test_seen_during_training": ["test-leak"]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0657", "variant": "boundary", "fixture": {"train": _TRAIN, "test": [_TEST[0]], "candidate_thresholds": [81], "baseline_threshold": 81, "split_id": "D14-0657-boundary"}},
    },
    {
        "case_id": "MGL5-INF-0658", "capability_id": "d14_0658",
        "arguments": {"case_id": "MGL5-INF-0658", "variant": "normal", "fixture": {"failed_strategy": "binary-search", "condition": "unsorted-input", "counterexample": {"values": [3, 1, 2], "target": 1}, "repeat_condition": "unsorted-input"}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0658", "variant": "negative", "fixture": {"failed_strategy": "binary-search", "condition": "unsorted-input", "counterexample": {}, "repeat_condition": "unsorted-input"}},
        "boundary_fixture": {"case_id": "MGL5-INF-0658", "variant": "boundary", "fixture": {"failed_strategy": "binary-search", "condition": "unsorted-input", "counterexample": {"values": [2, 1], "target": 2}, "repeat_condition": "unsorted-input"}},
    },
    {
        "case_id": "MGL5-INF-0659", "capability_id": "d14_0659",
        "arguments": {"case_id": "MGL5-INF-0659", "variant": "normal", "fixture": {"source_structure": "vector", "target_structure": "linked-list", "strategy": "binary-search", "preconditions": {"operation_preserved": False, "complexity_preserved": False, "representation_adapter": False}}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0659", "variant": "negative", "fixture": {"source_structure": "vector", "target_structure": "linked-list", "strategy": "binary-search", "preconditions": "malformed"}},
        "boundary_fixture": {"case_id": "MGL5-INF-0659", "variant": "boundary", "fixture": {"source_structure": "vector", "target_structure": "linked-list", "strategy": "linear-search", "preconditions": {"operation_preserved": True, "complexity_preserved": True, "representation_adapter": True}}},
    },
    {
        "case_id": "MGL5-INF-0660", "capability_id": "d14_0660",
        "arguments": {"case_id": "MGL5-INF-0660", "variant": "normal", "fixture": {"strategies": [{"name": "A", "mean": 10, "interval": [8, 12]}, {"name": "B", "mean": 11, "interval": [9, 13]}]}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0660", "variant": "negative", "fixture": {"strategies": [{"name": "A", "mean": 1, "interval": [2, 1]}, {"name": "B", "mean": 2, "interval": [1, 1]}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0660", "variant": "boundary", "fixture": {"strategies": [{"name": "A", "mean": 1, "interval": [0, 1]}, {"name": "B", "mean": 1, "interval": [1, 2]}]}},
    },
]

CASES_FIRST = CASES
CASES = CASES_FIRST + CASES2


# Append-only source-bound D14 meta-policy cases INF-0671..0680.
CASES.extend([
 {"case_id":"MGL5-INF-0671","capability_id":"d14_meta_policy_0671","arguments":{"case_id":"MGL5-INF-0671","variant":"normal","fixture":{"learning_rates":[0.01,0.05,0.1],"validation_losses":{"0.01":0.22,"0.05":0.12,"0.1":0.18},"test_losses":{"0.01":0.25,"0.05":0.14,"0.1":0.30},"test_used_for_fit":False}},"fixture_provenance":"SOURCE_0671_TRAIN_VALIDATION_TEST_SEPARATION_AND_LEARNING_RATE_SELECTION","negative_fixture":{"case_id":"MGL5-INF-0671","variant":"negative","fixture":{"learning_rates":[0.01,0.05],"validation_losses":{"0.01":0.2,"0.05":0.1},"test_losses":{"0.01":0.1,"0.05":0.05},"test_used_for_fit":True}},"boundary_fixture":{"case_id":"MGL5-INF-0671","variant":"boundary","fixture":{"learning_rates":[0.01,0.05],"validation_losses":{"0.01":0.1,"0.05":0.1},"test_losses":{"0.01":0.2,"0.05":0.15},"test_used_for_fit":False}},"negative_expect":"d14-0671-test-set-selection-leakage-rejected","boundary_expect":"d14-0671-validation-tie-breaks-deterministically"},
 {"case_id":"MGL5-INF-0672","capability_id":"d14_meta_policy_0672","arguments":{"case_id":"MGL5-INF-0672","variant":"normal","fixture":{"seed":672,"budget":3,"candidates":[{"candidate_id":"A","prior_score":0.9,"reward":0.9,"evaluation_cost_ms":2.0},{"candidate_id":"B","prior_score":0.8,"reward":0.7,"evaluation_cost_ms":1.0},{"candidate_id":"C","prior_score":0.2,"reward":0.4,"evaluation_cost_ms":1.0},{"candidate_id":"D","prior_score":0.1,"reward":0.2,"evaluation_cost_ms":1.0}]}},"fixture_provenance":"SOURCE_0672_SEEDED_RANDOM_VS_DIRECTED_EXPLORATION_FIXED_EVALUATION_BUDGET","negative_fixture":{"case_id":"MGL5-INF-0672","variant":"negative","fixture":{"seed":672,"budget":0,"candidates":[{"candidate_id":"A","prior_score":0.9,"reward":0.9,"evaluation_cost_ms":2.0}]}},"boundary_fixture":{"case_id":"MGL5-INF-0672","variant":"boundary","fixture":{"seed":672,"budget":1,"candidates":[{"candidate_id":"A","prior_score":0.9,"reward":0.9,"evaluation_cost_ms":2.0},{"candidate_id":"B","prior_score":0.8,"reward":0.7,"evaluation_cost_ms":1.0}]}},"negative_expect":"d14-0672-zero-exploration-budget-rejected","boundary_expect":"d14-0672-single-evaluation-cost-and-seed-recorded"},
 {"case_id":"MGL5-INF-0673","capability_id":"d14_meta_policy_0673","arguments":{"case_id":"MGL5-INF-0673","variant":"normal","fixture":{"uncertainty_penalty":1.0,"candidates":[{"candidate_id":"A","estimated_mean":0.8,"uncertainty":0.1,"realized_reward":0.78},{"candidate_id":"B","estimated_mean":0.9,"uncertainty":0.4,"realized_reward":0.92},{"candidate_id":"C","estimated_mean":0.7,"uncertainty":0.05,"realized_reward":0.68}]}},"fixture_provenance":"SOURCE_0673_UNCERTAINTY_AWARE_EXPLOITATION_AND_ORACLE_REGRET","negative_fixture":{"case_id":"MGL5-INF-0673","variant":"negative","fixture":{"uncertainty_penalty":1.0,"candidates":[{"candidate_id":"A","estimated_mean":0.8,"uncertainty":-0.1,"realized_reward":0.8}]}},"boundary_fixture":{"case_id":"MGL5-INF-0673","variant":"boundary","fixture":{"uncertainty_penalty":1.0,"candidates":[{"candidate_id":"A","estimated_mean":0.8,"uncertainty":0.0,"realized_reward":0.8},{"candidate_id":"B","estimated_mean":0.8,"uncertainty":0.0,"realized_reward":0.8}]}},"negative_expect":"d14-0673-negative-uncertainty-rejected","boundary_expect":"d14-0673-zero-uncertainty-zero-regret"},
 {"case_id":"MGL5-INF-0674","capability_id":"d14_meta_policy_0674","arguments":{"case_id":"MGL5-INF-0674","variant":"normal","fixture":{"reward_streams":{"A":[1.0,1.0,1.0,0.0,0.0,0.0,0.0],"B":[0.2,0.2,0.2,0.9,0.9,0.9,0.9],"C":[0.3,0.3,0.3,0.3,0.3,0.3,0.3]},"probe_interval":2,"window":2}},"fixture_provenance":"SOURCE_0674_THREE_ARM_NONSTATIONARY_BANDIT_ADAPTIVE_POLICY_AND_BASELINES","negative_fixture":{"case_id":"MGL5-INF-0674","variant":"negative","fixture":{"reward_streams":{"A":[1.0,0.0],"B":[0.0,1.0]},"probe_interval":2,"window":2}},"boundary_fixture":{"case_id":"MGL5-INF-0674","variant":"boundary","fixture":{"reward_streams":{"A":[0.5,0.5,0.5,0.5],"B":[0.5,0.5,0.5,0.5],"C":[0.5,0.5,0.5,0.5]},"probe_interval":2,"window":2}},"negative_expect":"d14-0674-two-arm-bandit-fixture-rejected","boundary_expect":"d14-0674-stationary-bandit-baseline-equality-reported"},
 {"case_id":"MGL5-INF-0675","capability_id":"d14_meta_policy_0675","arguments":{"case_id":"MGL5-INF-0675","variant":"normal","fixture":{"reference_rewards":[1.0,1.0,1.0,1.0],"post_change_rewards":[0.2,0.2,0.2],"threshold":0.5,"maximum_detection_delay":2,"preregistered":True}},"fixture_provenance":"SOURCE_0675_REWARD_REGIME_CHANGE_WITH_PREREGISTERED_DETECTION_DELAY","negative_fixture":{"case_id":"MGL5-INF-0675","variant":"negative","fixture":{"reference_rewards":[1.0,1.0],"post_change_rewards":[0.0],"threshold":0.5,"maximum_detection_delay":1,"preregistered":False}},"boundary_fixture":{"case_id":"MGL5-INF-0675","variant":"boundary","fixture":{"reference_rewards":[1.0,1.0],"post_change_rewards":[0.5],"threshold":0.5,"maximum_detection_delay":1,"preregistered":True}},"negative_expect":"d14-0675-unregistered-regime-threshold-rejected","boundary_expect":"d14-0675-regime-change-detected-at-boundary"},
 {"case_id":"MGL5-INF-0676","capability_id":"d14_meta_policy_0676","arguments":{"case_id":"MGL5-INF-0676","variant":"normal","fixture":{"training_tasks":[{"task_id":"TR-X","task_type":"X","returns":{"A":0.9,"B":0.5,"C":0.4}},{"task_id":"TR-Y","task_type":"Y","returns":{"A":0.5,"B":0.9,"C":0.4}}],"test_tasks":[{"task_id":"TE-X","task_type":"X","returns":{"A":0.95,"B":0.4,"C":0.3}},{"task_id":"TE-Y","task_type":"Y","returns":{"A":0.4,"B":0.95,"C":0.3}}]}},"fixture_provenance":"SOURCE_0676_META_POLICY_TRAIN_TASK_TYPES_AND_UNSEEN_HELDOUT_TASKS","negative_fixture":{"case_id":"MGL5-INF-0676","variant":"negative","fixture":{"training_tasks":[{"task_id":"TR-X","task_type":"X","returns":{"A":0.9,"B":0.5,"C":0.4}}],"test_tasks":[{"task_id":"TE-X","task_type":"X","returns":{"A":0.95,"B":0.4,"C":0.3}}],"test_seen_during_training":["TE-X"]}},"boundary_fixture":{"case_id":"MGL5-INF-0676","variant":"boundary","fixture":{"training_tasks":[{"task_id":"TR-X","task_type":"X","returns":{"A":0.8,"B":0.8,"C":0.8}}],"test_tasks":[{"task_id":"TE-X","task_type":"X","returns":{"A":0.8,"B":0.8,"C":0.8}}]}},"negative_expect":"d14-0676-heldout-task-leakage-rejected","boundary_expect":"d14-0676-unseen-test-baseline-equality-reported"},
 {"case_id":"MGL5-INF-0677","capability_id":"d14_meta_policy_0677","arguments":{"case_id":"MGL5-INF-0677","variant":"normal","fixture":{"tasks":[{"learned":0.9,"random":0.5,"fixed":0.7},{"learned":0.8,"random":0.6,"fixed":0.65},{"learned":0.85,"random":0.55,"fixed":0.7},{"learned":0.95,"random":0.6,"fixed":0.72}]}},"fixture_provenance":"SOURCE_0677_PAIRED_SELECTOR_ATTRIBUTION_VS_RANDOM_AND_BEST_FIXED_WITH_INTERVALS","negative_fixture":{"case_id":"MGL5-INF-0677","variant":"negative","fixture":{"tasks":[{"learned":0.9,"random":0.5,"fixed":0.7},{"learned":0.8,"random":0.6,"fixed":0.65}]}},"boundary_fixture":{"case_id":"MGL5-INF-0677","variant":"boundary","fixture":{"tasks":[{"learned":0.8,"random":0.8,"fixed":0.8},{"learned":0.7,"random":0.7,"fixed":0.7},{"learned":0.9,"random":0.9,"fixed":0.9}]}},"negative_expect":"d14-0677-insufficient-task-sample-rejected","boundary_expect":"d14-0677-zero-improvement-interval-reported"},
 {"case_id":"MGL5-INF-0678","capability_id":"d14_meta_policy_0678","arguments":{"case_id":"MGL5-INF-0678","variant":"normal","fixture":{"paired":[{"task_id":"T1","feature_on":0.9,"feature_off":0.7},{"task_id":"T2","feature_on":0.8,"feature_off":0.6},{"task_id":"T3","feature_on":0.85,"feature_off":0.7}],"randomized_ablation":True,"claim_causal":True}},"fixture_provenance":"SOURCE_0678_RANDOMIZED_PAIRED_META_FEATURE_ABLATION","negative_fixture":{"case_id":"MGL5-INF-0678","variant":"negative","fixture":{"paired":[{"task_id":"T1","feature_on":0.9,"feature_off":0.7},{"task_id":"T2","feature_on":0.8,"feature_off":0.6},{"task_id":"T3","feature_on":0.85,"feature_off":0.65}],"randomized_ablation":False,"claim_causal":True}},"boundary_fixture":{"case_id":"MGL5-INF-0678","variant":"boundary","fixture":{"paired":[{"task_id":"T1","feature_on":0.8,"feature_off":0.8},{"task_id":"T2","feature_on":0.7,"feature_off":0.7},{"task_id":"T3","feature_on":0.9,"feature_off":0.9}],"randomized_ablation":True,"claim_causal":False}},"negative_expect":"d14-0678-correlation-only-causal-claim-rejected","boundary_expect":"d14-0678-zero-feature-effect-measured"},
 {"case_id":"MGL5-INF-0679","capability_id":"d14_meta_policy_0679","arguments":{"case_id":"MGL5-INF-0679","variant":"normal","fixture":{"paired":[{"task_id":"T1","selector_enabled":0.9,"selector_disabled":0.6},{"task_id":"T2","selector_enabled":0.8,"selector_disabled":0.5},{"task_id":"T3","selector_enabled":0.85,"selector_disabled":0.65}]}}, "fixture_provenance":"SOURCE_0679_PAIRED_SELECTOR_ON_OFF_ABLATION_AND_EFFECT_INTERVAL","negative_fixture":{"case_id":"MGL5-INF-0679","variant":"negative","fixture":{"paired":[{"task_id":"T1","selector_enabled":0.9,"selector_disabled":0.6},{"task_id":"T1","selector_enabled":0.8,"selector_disabled":0.5},{"task_id":"T3","selector_enabled":0.85,"selector_disabled":0.65}]}},"boundary_fixture":{"case_id":"MGL5-INF-0679","variant":"boundary","fixture":{"paired":[{"task_id":"T1","selector_enabled":0.8,"selector_disabled":0.8},{"task_id":"T2","selector_enabled":0.7,"selector_disabled":0.7},{"task_id":"T3","selector_enabled":0.9,"selector_disabled":0.9}]}},"negative_expect":"d14-0679-duplicate-paired-task-identity-rejected","boundary_expect":"d14-0679-zero-selector-contribution-reported"},
 {"case_id":"MGL5-INF-0680","capability_id":"d14_meta_policy_0680","arguments":{"case_id":"MGL5-INF-0680","variant":"normal","fixture":{"adversarial_cases":[{"expected":"A","baseline_choice":"A","corrupted_choice":"B"},{"expected":"B","baseline_choice":"B","corrupted_choice":"A"},{"expected":"A","baseline_choice":"A","corrupted_choice":"B"},{"expected":"C","baseline_choice":"C","corrupted_choice":"C"}],"maximum_allowed_degradation":0.1,"promotion_requested":True}},"fixture_provenance":"SOURCE_0680_ADVERSARIAL_CORRUPTED_SELECTOR_PREPROMOTION_GATE","negative_fixture":{"case_id":"MGL5-INF-0680","variant":"negative","fixture":{"adversarial_cases":[],"maximum_allowed_degradation":0.1,"promotion_requested":True}},"boundary_fixture":{"case_id":"MGL5-INF-0680","variant":"boundary","fixture":{"adversarial_cases":[{"expected":"A","baseline_choice":"A","corrupted_choice":"A"},{"expected":"B","baseline_choice":"B","corrupted_choice":"B"},{"expected":"C","baseline_choice":"C","corrupted_choice":"C"}],"maximum_allowed_degradation":0.0,"promotion_requested":True}},"negative_expect":"d14-0680-empty-adversarial-suite-rejected","boundary_expect":"d14-0680-no-degradation-no-block"},
])
