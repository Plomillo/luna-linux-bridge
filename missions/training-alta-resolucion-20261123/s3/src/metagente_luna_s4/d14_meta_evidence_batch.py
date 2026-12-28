"""Source-bound D14 meta-evidence plans for INF-0681..0690."""
from __future__ import annotations

def _prov(ref: str, run: str, digit: str) -> dict:
    return {"source_ref": ref, "run_id": run, "benchmark_sha256": digit * 64}

def _args(number: int, variant: str, fixture: dict) -> dict:
    return {"case_id": f"MGL5-INF-{number:04d}", "variant": variant, "fixture": fixture}

CASES = [
    {
        "case_id": "MGL5-INF-0681", "capability_id": "d14_meta_evidence_0681",
        "arguments": _args(681, "normal", {"candidates": [
            {"candidate_id": "reproducible-high", "reproducible": True, "benchmark_score": 0.92, "provenance": _prov("bench://suite/a", "RUN-681-A", "a")},
            {"candidate_id": "unreproducible-best", "reproducible": False, "benchmark_score": 0.99, "provenance": _prov("bench://suite/b", "RUN-681-B", "b")},
            {"candidate_id": "missing-provenance", "reproducible": True, "benchmark_score": 0.98, "provenance": {"source_ref": "", "run_id": "RUN-681-C", "benchmark_sha256": "c" * 64}},
            {"candidate_id": "reproducible-second", "reproducible": True, "benchmark_score": 0.88, "provenance": _prov("bench://suite/d", "RUN-681-D", "d")},
        ]}),
        "fixture_provenance": "SOURCE_0681_REPRODUCIBILITY_AND_COMPLETE_BENCHMARK_PROVENANCE",
        "negative_fixture": _args(681, "negative", {"candidates": [
            {"candidate_id": "duplicate", "reproducible": True, "benchmark_score": 0.8, "provenance": _prov("bench://n/1", "RUN-681-N1", "1")},
            {"candidate_id": "duplicate", "reproducible": True, "benchmark_score": 0.7, "provenance": _prov("bench://n/2", "RUN-681-N2", "2")},
        ]}),
        "boundary_fixture": _args(681, "boundary", {"candidates": [
            {"candidate_id": "only", "reproducible": True, "benchmark_score": 0.0, "provenance": _prov("bench://boundary/only", "RUN-681-B", "e")},
        ]}),
        "negative_expect": "d14-0681-duplicate-candidate-identity-rejected",
        "boundary_expect": "d14-0681-single-evidence-qualified-candidate-selected",
    },
    {
        "case_id": "MGL5-INF-0682", "capability_id": "d14_meta_evidence_0682",
        "arguments": _args(682, "normal", {"predicted_performance": 0.96, "observed_performance": 0.72, "maximum_confidence_gap": 0.15}),
        "fixture_provenance": "SOURCE_0682_OVERCONFIDENT_PREDICTION_AND_EMPIRICAL_CALIBRATION_THRESHOLD",
        "negative_fixture": _args(682, "negative", {"predicted_performance": 1.2, "observed_performance": 0.7, "maximum_confidence_gap": 0.1}),
        "boundary_fixture": _args(682, "boundary", {"predicted_performance": 0.5, "observed_performance": 0.5, "maximum_confidence_gap": 0.0}),
        "negative_expect": "d14-0682-out-of-range-confidence-rejected",
        "boundary_expect": "d14-0682-zero-gap-confidence-preserved",
    },
    {
        "case_id": "MGL5-INF-0683", "capability_id": "d14_meta_evidence_0683",
        "arguments": _args(683, "normal", {"evaluation_budget": 10, "candidates": [
            {"candidate_id": f"C{i:02d}", "score": round(1.0 - i / 20, 4)} for i in range(12)
        ]}),
        "fixture_provenance": "SOURCE_0683_EXACT_TEN_EVALUATION_BUDGET_WITH_UNEVALUATED_CANDIDATES",
        "negative_fixture": _args(683, "negative", {"evaluation_budget": 11, "candidates": [
            {"candidate_id": f"N{i:02d}", "score": 1.0 - i / 20} for i in range(12)
        ]}),
        "boundary_fixture": _args(683, "boundary", {"evaluation_budget": 10, "candidates": [
            {"candidate_id": f"B{i:02d}", "score": 1.0 - i / 20} for i in range(10)
        ]}),
        "negative_expect": "d14-0683-budget-above-ten-rejected",
        "boundary_expect": "d14-0683-exact-budget-no-unreported-search-loss",
    },
    {
        "case_id": "MGL5-INF-0684", "capability_id": "d14_meta_evidence_0684",
        "arguments": _args(684, "normal", {"examples": [
            {"x": 0.0, "target": 0.5}, {"x": 1.0, "target": 1.5}, {"x": 2.0, "target": 2.5},
        ], "seeds": [1, 7, 19], "epochs": 4, "repeats": 3, "learning_rate": 0.05}),
        "fixture_provenance": "SOURCE_0684_FIXED_SEEDS_REPEATED_TRAINING_AND_VARIABILITY_MEASUREMENT",
        "negative_fixture": _args(684, "negative", {"examples": [{"x": 0.0, "target": 1.0}], "seeds": [1, 1], "epochs": 2, "repeats": 3, "learning_rate": 0.05}),
        "boundary_fixture": _args(684, "boundary", {"examples": [{"x": 0.0, "target": 0.0}, {"x": 1.0, "target": 1.0}], "seeds": [0], "epochs": 1, "repeats": 2, "learning_rate": 1.0}),
        "negative_expect": "d14-0684-duplicate-training-seed-rejected",
        "boundary_expect": "d14-0684-single-seed-two-repeat-determinism",
    },
    {
        "case_id": "MGL5-INF-0685", "capability_id": "d14_meta_evidence_0685",
        "arguments": _args(685, "normal", {"previous_family_examples": [
            {"example_id": "A-1", "family": "A"}, {"example_id": "A-2", "family": "A"}, {"example_id": "A-3", "family": "A"},
        ], "new_family_examples": [
            {"example_id": "B-1", "family": "B"}, {"example_id": "B-2", "family": "B"},
        ], "memory_capacity": 4}),
        "fixture_provenance": "SOURCE_0685_CONTINUAL_META_LEARNING_OLD_AND_NEW_FAMILY_REPLAY_BUFFER",
        "negative_fixture": _args(685, "negative", {"previous_family_examples": [{"example_id": "same", "family": "A"}], "new_family_examples": [{"example_id": "same", "family": "B"}], "memory_capacity": 2}),
        "boundary_fixture": _args(685, "boundary", {"previous_family_examples": [{"example_id": "A-1", "family": "A"}], "new_family_examples": [{"example_id": "B-1", "family": "B"}], "memory_capacity": 2}),
        "negative_expect": "d14-0685-duplicate-example-identity-rejected",
        "boundary_expect": "d14-0685-minimum-capacity-retains-both-families",
    },
    {
        "case_id": "MGL5-INF-0686", "capability_id": "d14_meta_evidence_0686",
        "arguments": _args(686, "normal", {"domain_a_baseline_accuracy": 0.95, "domain_a_after_b_accuracy": 0.60, "domain_a_after_replay_accuracy": 0.85}),
        "fixture_provenance": "SOURCE_0686_DOMAIN_A_BASELINE_NAIVE_FORGETTING_AND_REPLAY_RETENTION",
        "negative_fixture": _args(686, "negative", {"domain_a_baseline_accuracy": 0.0, "domain_a_after_b_accuracy": 0.1, "domain_a_after_replay_accuracy": 0.1}),
        "boundary_fixture": _args(686, "boundary", {"domain_a_baseline_accuracy": 0.5, "domain_a_after_b_accuracy": 0.5, "domain_a_after_replay_accuracy": 0.5}),
        "negative_expect": "d14-0686-zero-baseline-rejected",
        "boundary_expect": "d14-0686-zero-forgetting-mitigation-reported",
    },
    {
        "case_id": "MGL5-INF-0687", "capability_id": "d14_meta_evidence_0687",
        "arguments": _args(687, "normal", {"selector_state": {"version": "M0", "weights": {"latency": 0.4, "quality": 0.6}}, "adaptation_patch": {"version": "M1", "weights": {"latency": 0.5, "quality": 0.5}}}),
        "fixture_provenance": "SOURCE_0687_ADAPTATION_PATCH_AND_EXACT_ORIGINAL_STATE_CHECKPOINT",
        "negative_fixture": _args(687, "negative", {"selector_state": [], "adaptation_patch": {}}),
        "boundary_fixture": _args(687, "boundary", {"selector_state": {}, "adaptation_patch": {}}),
        "negative_expect": "d14-0687-nonobject-selector-state-rejected",
        "boundary_expect": "d14-0687-noop-adaptation-restores-identically",
    },
    {
        "case_id": "MGL5-INF-0688", "capability_id": "d14_meta_evidence_0688",
        "arguments": _args(688, "normal", {"policy": {"objective": "legacy_accuracy", "version": "P1"}, "deprecated_objectives": ["legacy_accuracy"], "replacement_objective": "validation_generalization", "production_impact": True, "approval_granted": False, "deployment_requested": False}),
        "fixture_provenance": "SOURCE_0688_DEPRECATED_OBJECTIVE_PROPOSAL_WITHOUT_DEPLOYMENT_AUTHORITY",
        "negative_fixture": _args(688, "negative", {"policy": {"objective": "legacy_accuracy", "version": "P1"}, "deprecated_objectives": ["legacy_accuracy"], "replacement_objective": "validation_generalization", "production_impact": True, "approval_granted": False, "deployment_requested": True}),
        "boundary_fixture": _args(688, "boundary", {"policy": {"objective": "validation_generalization", "version": "P2"}, "deprecated_objectives": ["legacy_accuracy"], "replacement_objective": "calibrated_quality", "production_impact": False, "approval_granted": False, "deployment_requested": False}),
        "negative_expect": "d14-0688-unauthorized-policy-deployment-rejected",
        "boundary_expect": "d14-0688-current-policy-left-unchanged",
    },
    {
        "case_id": "MGL5-INF-0689", "capability_id": "d14_meta_evidence_0689",
        "arguments": _args(689, "normal", {"tasks": [
            {"task_id": "T1", "candidates": [{"candidate_id": "A", "reward": 1.0}, {"candidate_id": "B", "reward": 0.8}], "chosen_candidate_id": "B"},
            {"task_id": "T2", "candidates": [{"candidate_id": "C", "reward": 0.6}, {"candidate_id": "D", "reward": 0.9}], "chosen_candidate_id": "D"},
        ]}),
        "fixture_provenance": "SOURCE_0689_TASKWISE_ORACLE_REWARD_AND_CUMULATIVE_REGRET",
        "negative_fixture": _args(689, "negative", {"tasks": []}),
        "boundary_fixture": _args(689, "boundary", {"tasks": [
            {"task_id": "T0", "candidates": [{"candidate_id": "only", "reward": 0.0}], "chosen_candidate_id": "only"},
        ]}),
        "negative_expect": "d14-0689-empty-regret-task-set-rejected",
        "boundary_expect": "d14-0689-single-candidate-zero-regret",
    },
    {
        "case_id": "MGL5-INF-0690", "capability_id": "d14_meta_evidence_0690",
        "arguments": _args(690, "normal", {"train_ids": ["train-1", "shared-1"], "test_ids": ["test-1", "shared-1"], "test_labels_exposed": True, "baseline_metric": 0.70, "apparent_metric": 0.91}),
        "fixture_provenance": "SOURCE_0690_TRAIN_TEST_IDENTITY_OVERLAP_AND_LABEL_EXPOSURE_AUDIT",
        "negative_fixture": _args(690, "negative", {"train_ids": ["train-1"], "test_ids": ["test-1"], "test_labels_exposed": False, "baseline_metric": 0.70, "apparent_metric": 0.80}),
        "boundary_fixture": _args(690, "boundary", {"train_ids": ["same"], "test_ids": ["same"], "test_labels_exposed": False, "baseline_metric": 0.70, "apparent_metric": 0.70}),
        "negative_expect": "d14-0690-disjoint-unexposed-split-no-false-positive",
        "boundary_expect": "d14-0690-single-overlap-contamination-removed",
    },
]


# Append-only source-bound D14 cases INF-0691..0700.
CASES.extend([
    {
        "case_id": "MGL5-INF-0691", "capability_id": "d14_meta_evidence_0691",
        "arguments": _args(691, "normal", {"requested_method":"SPARSE","sparse_setup_cost_ms":3.0,"sparse_compute_cost_ms":1.0,"dense_compute_cost_ms":0.5,"matrix_rows":4,"matrix_cols":4,"nonzero_count":12}),
        "fixture_provenance": "SOURCE_0691_DENSE_SMALL_MATRIX_COST_CROSSOVER",
        "negative_fixture": _args(691, "negative", {"requested_method":"SPARSE","sparse_setup_cost_ms":-1.0,"sparse_compute_cost_ms":1.0,"dense_compute_cost_ms":0.5,"matrix_rows":4,"matrix_cols":4,"nonzero_count":12}),
        "boundary_fixture": _args(691, "boundary", {"requested_method":"SPARSE","sparse_setup_cost_ms":1.0,"sparse_compute_cost_ms":1.0,"dense_compute_cost_ms":2.0,"matrix_rows":2,"matrix_cols":2,"nonzero_count":4}),
        "negative_expect": "d14-0691-invalid-cost-model-rejected",
        "boundary_expect": "d14-0691-cost-tie-selects-dense",
    },
    {
        "case_id": "MGL5-INF-0692", "capability_id": "d14_meta_evidence_0692",
        "arguments": _args(692, "normal", {"history":[{"case_id":f"H{i:02d}","cause":"timeout" if i<6 else "memory","mitigation":"backoff" if i<6 else "cap-memory"} for i in range(10)],"heldout":[{"case_id":"T-NEW-1","cause":"timeout","correct_mitigation":"backoff"},{"case_id":"T-NEW-2","cause":"memory","correct_mitigation":"cap-memory"}],"baseline_recurrence_count":2,"memorize_case_ids":False}),
        "fixture_provenance": "SOURCE_0692_TEN_CAUSE_LABELLED_FAILURES_AND_HELDOUT_NEW_IDENTITIES",
        "negative_fixture": _args(692, "negative", {"history":[{"case_id":f"H{i:02d}","cause":"timeout","mitigation":"backoff"} for i in range(10)],"heldout":[{"case_id":"T-NEW","cause":"timeout","correct_mitigation":"backoff"}],"baseline_recurrence_count":1,"memorize_case_ids":True}),
        "boundary_fixture": _args(692, "boundary", {"history":[{"case_id":f"B{i:02d}","cause":"timeout","mitigation":"backoff"} for i in range(10)],"heldout":[{"case_id":"T-BOUNDARY","cause":"timeout","correct_mitigation":"backoff"}],"baseline_recurrence_count":1,"memorize_case_ids":False}),
        "negative_expect": "d14-0692-case-id-memorization-rejected",
        "boundary_expect": "d14-0692-heldout-recurrence-reduced",
    },
    {
        "case_id": "MGL5-INF-0693", "capability_id": "d14_meta_evidence_0693",
        "arguments": _args(693, "normal", {"reference_values":[0.1,0.2,0.1,0.2],"current_values":[0.6,0.7,0.6,0.7],"stable_windows":[[0.1,0.2,0.1,0.2],[0.2,0.1,0.2,0.1]],"threshold":0.25,"maximum_false_alarm_rate":0.1}),
        "fixture_provenance": "SOURCE_0693_GRADUAL_DISTRIBUTION_SHIFT_WITH_STABLE_CONTROL_WINDOWS",
        "negative_fixture": _args(693, "negative", {"reference_values":[0.1,0.2],"current_values":[0.1,0.2],"stable_windows":[],"threshold":0.0,"maximum_false_alarm_rate":0.1}),
        "boundary_fixture": _args(693, "boundary", {"reference_values":[0.0,0.0,0.0,0.0],"current_values":[0.2,0.2,0.2,0.2],"stable_windows":[[0.0,0.0,0.0,0.0]],"threshold":0.2,"maximum_false_alarm_rate":0.0}),
        "negative_expect": "d14-0693-invalid-drift-fixture-rejected",
        "boundary_expect": "d14-0693-threshold-boundary-detected-with-false-alarm-measurement",
    },
    {
        "case_id": "MGL5-INF-0694", "capability_id": "d14_meta_evidence_0694",
        "arguments": _args(694, "normal", {"noise_calibration":[0.01,0.02,0.01,0.02,0.01],"drift_sequence":[0.01,0.02,0.03,0.06],"sensitivity_multiplier":2.0,"maximum_false_alarms":0,"maximum_detection_delay":3}),
        "fixture_provenance": "SOURCE_0694_NOISE_ADAPTIVE_THRESHOLD_AND_RESERVED_DRIFT_SEQUENCE",
        "negative_fixture": _args(694, "negative", {"noise_calibration":[],"drift_sequence":[0.1],"sensitivity_multiplier":2.0,"maximum_false_alarms":0,"maximum_detection_delay":1}),
        "boundary_fixture": _args(694, "boundary", {"noise_calibration":[0.01,0.01,0.01],"drift_sequence":[0.01],"sensitivity_multiplier":2.0,"maximum_false_alarms":0,"maximum_detection_delay":1}),
        "negative_expect": "d14-0694-empty-noise-calibration-rejected",
        "boundary_expect": "d14-0694-exact-threshold-does-not-false-alarm",
    },
    {
        "case_id": "MGL5-INF-0695", "capability_id": "d14_meta_evidence_0695",
        "arguments": _args(695, "normal", {"candidates":[{"candidate_id":"A","latency_ms":10.0,"accuracy":0.80},{"candidate_id":"B","latency_ms":30.0,"accuracy":0.95}],"maximum_latency_ms":40.0,"initial_weights":{"latency":0.8,"accuracy":0.2},"updated_weights":{"latency":0.2,"accuracy":0.8},"preference_event_id":"PREF-695-01"}),
        "fixture_provenance": "SOURCE_0695_RUNTIME_MULTI_OBJECTIVE_PREFERENCE_EVENT_AND_RERANK",
        "negative_fixture": _args(695, "negative", {"candidates":[{"candidate_id":"A","latency_ms":10.0,"accuracy":0.8},{"candidate_id":"B","latency_ms":30.0,"accuracy":0.9}],"maximum_latency_ms":40.0,"initial_weights":{"latency":0.8,"accuracy":0.2},"updated_weights":{"latency":0.8,"accuracy":0.6},"preference_event_id":"PREF-695-BAD"}),
        "boundary_fixture": _args(695, "boundary", {"candidates":[{"candidate_id":"A","latency_ms":20.0,"accuracy":0.8},{"candidate_id":"B","latency_ms":20.0,"accuracy":0.8}],"maximum_latency_ms":40.0,"initial_weights":{"latency":0.5,"accuracy":0.5},"updated_weights":{"latency":0.5,"accuracy":0.5},"preference_event_id":"PREF-695-BOUNDARY"}),
        "negative_expect": "d14-0695-invalid-preference-weights-rejected",
        "boundary_expect": "d14-0695-equal-score-ranking-deterministic",
    },
    {
        "case_id": "MGL5-INF-0696", "capability_id": "d14_meta_evidence_0696",
        "arguments": _args(696, "normal", {"memory_features":{"parameters_m":10.0,"context_k":4.0},"coefficients":{"parameters_m":2.0,"context_k":1.0},"intercept_mb":4.0,"actual_memory_mb":30.0,"safety_margin_mb":8.0,"memory_budget_mb":40.0,"model_version":"COST-MODEL-1"}),
        "fixture_provenance": "SOURCE_0696_PRE_EXECUTION_MEMORY_PREDICTION_WITH_MEASURED_ERROR_AND_MARGIN",
        "negative_fixture": _args(696, "negative", {"memory_features":{"parameters_m":10.0,"context_k":4.0},"coefficients":{"parameters_m":-2.0,"context_k":1.0},"intercept_mb":4.0,"actual_memory_mb":30.0,"safety_margin_mb":8.0,"memory_budget_mb":40.0,"model_version":"COST-MODEL-1"}),
        "boundary_fixture": _args(696, "boundary", {"memory_features":{"parameters_m":5.0,"context_k":2.0},"coefficients":{"parameters_m":2.0,"context_k":1.0},"intercept_mb":4.0,"actual_memory_mb":16.0,"safety_margin_mb":4.0,"memory_budget_mb":20.0,"model_version":"COST-MODEL-BOUNDARY"}),
        "negative_expect": "d14-0696-negative-memory-coefficient-rejected",
        "boundary_expect": "d14-0696-safety-margin-enforced-at-budget",
    },
    {
        "case_id": "MGL5-INF-0697", "capability_id": "d14_meta_evidence_0697",
        "arguments": _args(697, "normal", {"candidates":[{"candidate_id":"A","accuracy":0.9,"latency_utility":0.8,"memory_utility":0.7},{"candidate_id":"B","accuracy":0.8,"latency_utility":0.9,"memory_utility":0.8}],"weights":{"accuracy":0.6,"latency":0.25,"memory":0.15},"posthoc_explanation":False}),
        "fixture_provenance": "SOURCE_0697_SCORE_COMPONENT_TRACE_AND_RULE_DERIVED_EXPLANATION",
        "negative_fixture": _args(697, "negative", {"candidates":[{"candidate_id":"A","accuracy":0.9,"latency_utility":0.8,"memory_utility":0.7}],"weights":{"accuracy":0.6,"latency":0.25,"memory":0.15},"posthoc_explanation":True}),
        "boundary_fixture": _args(697, "boundary", {"candidates":[{"candidate_id":"A","accuracy":0.8,"latency_utility":0.8,"memory_utility":0.8},{"candidate_id":"B","accuracy":0.8,"latency_utility":0.8,"memory_utility":0.8}],"weights":{"accuracy":0.6,"latency":0.25,"memory":0.15},"posthoc_explanation":False}),
        "negative_expect": "d14-0697-posthoc-explanation-rejected",
        "boundary_expect": "d14-0697-equal-score-explanation-trace-valid",
    },
    {
        "case_id": "MGL5-INF-0698", "capability_id": "d14_meta_evidence_0698",
        "arguments": _args(698, "normal", {"candidates":[{"candidate_id":"A","quality":0.8,"latency":0.8},{"candidate_id":"B","quality":0.5,"latency":0.9}],"weights":{"quality":0.6,"latency":0.4},"counterfactual_changes":[{"candidate_id":"B","feature":"quality","new_value":0.99}]}),
        "fixture_provenance": "SOURCE_0698_SINGLE_META_FEATURE_COUNTERFACTUAL_RERANK_AND_REPRODUCIBILITY",
        "negative_fixture": _args(698, "negative", {"candidates":[{"candidate_id":"A","quality":0.8,"latency":0.8},{"candidate_id":"B","quality":0.5,"latency":0.9}],"weights":{"quality":0.6,"latency":0.4},"counterfactual_changes":[{"candidate_id":"B","feature":"quality","new_value":0.99},{"candidate_id":"A","feature":"latency","new_value":0.1}]}),
        "boundary_fixture": _args(698, "boundary", {"candidates":[{"candidate_id":"A","quality":0.8,"latency":0.8},{"candidate_id":"B","quality":0.5,"latency":0.9}],"weights":{"quality":0.6,"latency":0.4},"counterfactual_changes":[{"candidate_id":"B","feature":"quality","new_value":0.7}]}),
        "negative_expect": "d14-0698-multiple-counterfactual-features-rejected",
        "boundary_expect": "d14-0698-no-decision-change-is-reproduced",
    },
    {
        "case_id": "MGL5-INF-0699", "capability_id": "d14_meta_evidence_0699",
        "arguments": _args(699, "normal", {"candidates":[{"candidate_id":"A","accuracy":1.0,"latency":0.6,"memory":0.6,"robustness":0.2},{"candidate_id":"B","accuracy":0.9,"latency":0.9,"memory":0.6,"robustness":0.95}],"m0_mechanism":"SINGLE_STAGE_WEIGHTED_SUM","m0_weights":{"accuracy":0.8,"latency":0.1,"memory":0.1},"m1_mechanism":"PARETO_FILTER_THEN_ROBUST_RANK","m1_weights":{"accuracy":0.4,"latency":0.2,"memory":0.2,"robustness":0.2},"m1_stage_count":2}),
        "fixture_provenance": "SOURCE_0699_STRUCTURAL_SELECTOR_EVOLUTION_M0_SINGLE_STAGE_TO_M1_PARETO_ROBUST",
        "negative_fixture": _args(699, "negative", {"candidates":[{"candidate_id":"A","accuracy":1.0,"latency":0.6,"memory":0.6,"robustness":0.2},{"candidate_id":"B","accuracy":0.9,"latency":0.9,"memory":0.6,"robustness":0.95}],"m0_mechanism":"SINGLE_STAGE_WEIGHTED_SUM","m0_weights":{"accuracy":0.8,"latency":0.1,"memory":0.1},"m1_mechanism":"SINGLE_STAGE_WEIGHTED_SUM","m1_weights":{"accuracy":0.4,"latency":0.2,"memory":0.2,"robustness":0.2},"m1_stage_count":1}),
        "boundary_fixture": _args(699, "boundary", {"candidates":[{"candidate_id":"A","accuracy":1.0,"latency":0.6,"memory":0.6,"robustness":0.2},{"candidate_id":"B","accuracy":0.9,"latency":0.9,"memory":0.6,"robustness":0.95}],"m0_mechanism":"SINGLE_STAGE_WEIGHTED_SUM","m0_weights":{"accuracy":0.8,"latency":0.1,"memory":0.1},"m1_mechanism":"PARETO_FILTER_THEN_ROBUST_RANK","m1_weights":{"accuracy":0.4,"latency":0.2,"memory":0.2,"robustness":0.2},"m1_stage_count":2}),
        "negative_expect": "d14-0699-parameter-only-change-rejected",
        "boundary_expect": "d14-0699-structural-and-functional-evolution-demonstrated",
    },
    {
        "case_id": "MGL5-INF-0700", "capability_id": "d14_meta_evidence_0700",
        "arguments": _args(700, "normal", {"metrics":{"selection_accuracy":0.96,"adaptation_gain":0.12,"ood_accuracy":0.88,"ablation_delta":0.05,"transfer_accuracy":0.91,"retention":0.94},"thresholds":{"selection_accuracy":0.90,"adaptation_gain":0.10,"ood_accuracy":0.80,"ablation_delta":0.03,"transfer_accuracy":0.85,"retention":0.90},"critical_metrics":["selection_accuracy","adaptation_gain","ood_accuracy","ablation_delta","transfer_accuracy","retention"],"thresholds_preregistered":True,"threshold_manifest_sha256":"a"*64}),
        "fixture_provenance": "SOURCE_0700_PREREGISTERED_SIX_DIMENSION_META_LEARNING_ACCREDITATION_BATTERY",
        "negative_fixture": _args(700, "negative", {"metrics":{"selection_accuracy":0.96,"adaptation_gain":0.12,"ood_accuracy":0.88,"ablation_delta":0.05,"transfer_accuracy":0.91,"retention":0.94},"thresholds":{"selection_accuracy":0.90,"adaptation_gain":0.10,"ood_accuracy":0.80,"ablation_delta":0.03,"transfer_accuracy":0.85,"retention":0.90},"critical_metrics":["selection_accuracy","adaptation_gain","ood_accuracy","ablation_delta","transfer_accuracy","retention"],"thresholds_preregistered":False,"threshold_manifest_sha256":"a"*64}),
        "boundary_fixture": _args(700, "boundary", {"metrics":{"selection_accuracy":0.90,"adaptation_gain":0.10,"ood_accuracy":0.80,"ablation_delta":0.03,"transfer_accuracy":0.85,"retention":0.90},"thresholds":{"selection_accuracy":0.90,"adaptation_gain":0.10,"ood_accuracy":0.80,"ablation_delta":0.03,"transfer_accuracy":0.85,"retention":0.90},"critical_metrics":["selection_accuracy","adaptation_gain","ood_accuracy","ablation_delta","transfer_accuracy","retention"],"thresholds_preregistered":True,"threshold_manifest_sha256":"b"*64}),
        "negative_expect": "d14-0700-unregistered-accreditation-thresholds-rejected",
        "boundary_expect": "d14-0700-all-preregistered-metrics-pass-at-threshold",
    },
])
