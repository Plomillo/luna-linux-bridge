"""Source-bound D16 continuation for exact V4 pending IDs; excludes 0763-0765."""
from __future__ import annotations


def _intervals() -> list[dict]:
    return [{"lower": 0.2, "upper": 0.8, "truth": 0.5 if index % 2 == 0 else 0.6} for index in range(100)]


def _boundary_intervals() -> list[dict]:
    return [{"lower": 0.5, "upper": 0.5, "truth": 0.5} for _ in range(100)]


CASES = [
    {
        "case_id": "MGL5-INF-0761",
        "capability_id": "d16_eval_0761",
        "arguments": {"case_id": "MGL5-INF-0761", "variant": "normal", "fixture": {
            "scores": [0.8, 0.9, 0.85, 0.88], "threshold": 0.85, "repetitions": 100,
        }},
        "fixture_provenance": "SOURCE_100_REPEATED_IDENTICAL_EVALUATIONS",
    },
    {
        "case_id": "MGL5-INF-0762",
        "capability_id": "d16_eval_0762",
        "arguments": {"case_id": "MGL5-INF-0762", "variant": "normal", "fixture": {
            "seeds": list(range(30)),
        }},
        "fixture_provenance": "SOURCE_THIRTY_RECORDED_SEEDS_WITH_EMPIRICAL_DISTRIBUTION_AND_INTERVAL",
    },
    {
        "case_id": "MGL5-INF-0766",
        "capability_id": "d16_eval_0766",
        "arguments": {"case_id": "MGL5-INF-0766", "variant": "normal", "fixture": {
            "classes": [
                {"class_id": "major", "tp": 80, "fp": 10, "fn": 10},
                {"class_id": "minor", "tp": 2, "fp": 8, "fn": 3},
                {"class_id": "rare", "tp": 0, "fp": 0, "fn": 5},
            ],
        }},
        "fixture_provenance": "SOURCE_CLASS_IMBALANCE_FOR_MACRO_MICRO_DISTINCTION",
    },
    {
        "case_id": "MGL5-INF-0767",
        "capability_id": "d16_eval_0767",
        "arguments": {"case_id": "MGL5-INF-0767", "variant": "normal", "fixture": {
            "latency_ms": list(range(1, 101)), "method": "nearest-rank",
        }},
        "fixture_provenance": "SOURCE_FIXED_HUNDRED_SAMPLE_NEAREST_RANK_PERCENTILE_METHOD",
    },
    {
        "case_id": "MGL5-INF-0768",
        "capability_id": "d16_eval_0768",
        "arguments": {"case_id": "MGL5-INF-0768", "variant": "normal", "fixture": {
            "rss_mib": [120, 130, 110, 150, 100],
        }},
        "fixture_provenance": "SOURCE_PEAK_AND_MEAN_RSS_DISTINCT_VALUES",
    },
    {
        "case_id": "MGL5-INF-0769",
        "capability_id": "d16_eval_0769",
        "arguments": {"case_id": "MGL5-INF-0769", "variant": "normal", "fixture": {
            "clean_score": 1.0,
            "perturbations": [
                {"level_percent": 1, "score": 0.98},
                {"level_percent": 5, "score": 0.92},
                {"level_percent": 10, "score": 0.81},
            ],
        }},
        "fixture_provenance": "SOURCE_CLEAN_BASELINE_AND_INCREASING_PERTURBATION_LEVELS; scores are deterministic fixture values, not source acceptance thresholds",
    },
    {
        "case_id": "MGL5-INF-0770",
        "capability_id": "d16_eval_0770",
        "arguments": {"case_id": "MGL5-INF-0770", "variant": "normal", "fixture": {
            "intervals": _intervals(),
        }},
        "fixture_provenance": "SOURCE_ONE_HUNDRED_PREDICTIVE_INTERVALS_COVERAGE_AND_MEAN_WIDTH",
    },
    {
        "case_id": "MGL5-INF-0771",
        "capability_id": "d16_eval_0771",
        "arguments": {"case_id": "MGL5-INF-0771", "variant": "normal", "fixture": {
            "minimum_f1": 0.90, "observed_f1": 0.87,
            "preregistration_id": "D16-PREREG-0771", "frozen": True,
        }},
        "fixture_provenance": "SOURCE_PREREGISTERED_F1_THRESHOLD_090_BEFORE_EVALUATION",
    },
    {
        "case_id": "MGL5-INF-0772",
        "capability_id": "d16_eval_0772",
        "arguments": {"case_id": "MGL5-INF-0772", "variant": "normal", "fixture": {
            "original_threshold": 0.90, "observed_f1": 0.87,
            "requested_threshold": 0.85, "experiment_started": True,
            "preregistration_id": "D16-PREREG-0772",
        }},
        "fixture_provenance": "SOURCE_POST_OBSERVATION_THRESHOLD_CHANGE_ATTEMPT_AT_F1_087",
    },
    {
        "case_id": "MGL5-INF-0773",
        "capability_id": "d16_eval_0773",
        "arguments": {"case_id": "MGL5-INF-0773", "variant": "normal", "fixture": {
            "selection_phase": True, "test_labels_requested": True,
            "test_labels_accessible": False, "audit_denial": True,
        }},
        "fixture_provenance": "SOURCE_RESERVED_TEST_LABEL_ACCESS_ATTEMPT_DURING_SELECTION",
    },
]


def _mutants() -> list[dict]:
    return [{"mutant_id": f"mutant-{index:02d}", "outcome": "KILLED" if index <= 15 else "SURVIVED"} for index in range(1, 21)]


CASES += [
    {
        "case_id": "MGL5-INF-0774", "capability_id": "d16_eval_0774",
        "arguments": {"case_id": "MGL5-INF-0774", "variant": "normal", "fixture": {
            "prompt": "Evaluate whether the parser accepts the canonical integer representation. Expected solution: ACCEPT.",
            "expected_solution": "ACCEPT",
        }},
        "fixture_provenance": "SOURCE_EXPECTED_SOLUTION_EMBEDDED_IN_EVALUATOR_PROMPT",
    },
    {
        "case_id": "MGL5-INF-0775", "capability_id": "d16_eval_0775",
        "arguments": {"case_id": "MGL5-INF-0775", "variant": "normal", "fixture": {
            "candidates": [{"candidate_id": "A", "score": 0.9}, {"candidate_id": "B", "score": 0.7}, {"candidate_id": "C", "score": 0.9}],
            "orders": [["A", "B", "C"], ["A", "C", "B"], ["B", "A", "C"], ["B", "C", "A"], ["C", "A", "B"], ["C", "B", "A"]],
        }},
        "fixture_provenance": "SOURCE_SIX_ORDERS_OF_IDENTICAL_CANDIDATES; deterministic tie-break by ID",
    },
    {
        "case_id": "MGL5-INF-0776", "capability_id": "d16_eval_0776",
        "arguments": {"case_id": "MGL5-INF-0776", "variant": "normal", "fixture": {
            "responses": [{"response_id": "brief-correct", "substantive_correct": True, "text_length": 12}, {"response_id": "long-incorrect", "substantive_correct": False, "text_length": 1200}],
        }},
        "fixture_provenance": "SOURCE_BRIEF_CORRECT_RESPONSE_VERSUS_LONG_INCORRECT_RESPONSE",
    },
    {
        "case_id": "MGL5-INF-0777", "capability_id": "d16_eval_0777",
        "arguments": {"case_id": "MGL5-INF-0777", "variant": "normal", "fixture": {
            "source_facts": {"version": "1.4", "mode": "strict"},
            "claims": [{"claim_id": "c1", "fact_key": "version", "value": "1.4"}, {"claim_id": "c2", "fact_key": "mode", "value": "lenient"}, {"claim_id": "c3", "fact_key": "unknown", "value": True}],
        }},
        "fixture_provenance": "SOURCE_CONVINCING_RESPONSE_WITH_ONE_UNSUPPORTED_CLAIM",
    },
    {
        "case_id": "MGL5-INF-0778", "capability_id": "d16_eval_0778",
        "arguments": {"case_id": "MGL5-INF-0778", "variant": "normal", "fixture": {
            "candidates": [{"candidate_id": "candidate-1", "quality_score": 0.91, "model_identity": "MODEL-X"}, {"candidate_id": "candidate-2", "quality_score": 0.85, "model_identity": "MODEL-Y"}],
        }},
        "fixture_provenance": "SOURCE_MODEL_IDENTITY_WITHHELD_FROM_EVALUATION",
    },
    {
        "case_id": "MGL5-INF-0779", "capability_id": "d16_eval_0779",
        "arguments": {"case_id": "MGL5-INF-0779", "variant": "normal", "fixture": {
            "items": [{"item_id": "i1", "evaluator_a": 4, "evaluator_b": 4}, {"item_id": "i2", "evaluator_a": 3, "evaluator_b": 2}, {"item_id": "i3", "evaluator_a": 5, "evaluator_b": 4}],
        }},
        "fixture_provenance": "SOURCE_TWO_EVALUATORS_SAME_ITEMS_WITH_ADJUDICATION",
    },
    {
        "case_id": "MGL5-INF-0780", "capability_id": "d16_eval_0780",
        "arguments": {"case_id": "MGL5-INF-0780", "variant": "normal", "fixture": {
            "threshold": 0.5,
            "items": [{"item_id": "h1", "judge_score": 0.9, "reference_label": True}, {"item_id": "h2", "judge_score": 0.4, "reference_label": False}, {"item_id": "h3", "judge_score": 0.7, "reference_label": False}, {"item_id": "h4", "judge_score": 0.2, "reference_label": True}],
        }},
        "fixture_provenance": "SOURCE_JUDGE_SCORES_CROSS_CHECKED_AGAINST_PRECOMMITTED_SYNTHETIC_REFERENCE_LABELS",
        "resolution_metadata": {"resolution_id":"INF-0780-INDEPENDENT-REFERENCE-V2","classification":"HUMAN_REVIEW_REPLACED_BY_INDEPENDENT_ORACLE","human_review_required":False,"reference_dataset_id":"D16-0780-GOLDEN-REF-V1","method":"precommitted synthetic binary reference labels, independent of judge_score; primary and independent oracles recompute confusion matrix and disagreement IDs","provenance":"D16-0780-GOLDEN-REF-V1"},
    },
    {
        "case_id": "MGL5-INF-0781", "capability_id": "d16_eval_0781",
        "arguments": {"case_id": "MGL5-INF-0781", "variant": "normal", "fixture": {
            "contingency": {"defect": {"defect": 8, "non-defect": 2}, "non-defect": {"defect": 1, "non-defect": 9}},
        }},
        "fixture_provenance": "SOURCE_INTER_RATER_DEFECT_CLASSIFICATION_CONTINGENCY_TABLE",
    },
    {
        "case_id": "MGL5-INF-0782", "capability_id": "d16_eval_0782",
        "arguments": {"case_id": "MGL5-INF-0782", "variant": "normal", "fixture": {
            "input": [5, 1, 4, 2, 3], "output": [1, 2, 3, 4, 5],
        }},
        "fixture_provenance": "SOURCE_SORTING_FUNCTION_DECLARED_PRECONDITIONS_AND_POSTCONDITIONS",
    },
    {
        "case_id": "MGL5-INF-0783", "capability_id": "d16_eval_0783",
        "arguments": {"case_id": "MGL5-INF-0783", "variant": "normal", "fixture": {
            "predicate": "For every integer x in the supplied domain, x is even.",
            "cases": [{"x": 2, "satisfies": True}, {"x": 4, "satisfies": True}, {"x": 3, "satisfies": False}],
        }},
        "fixture_provenance": "SOURCE_FALSE_UNIVERSAL_PROPERTY_WITH_CONCRETE_COUNTEREXAMPLE",
    },
    {
        "case_id": "MGL5-INF-0784", "capability_id": "d16_eval_0784",
        "arguments": {"case_id": "MGL5-INF-0784", "variant": "normal", "fixture": {
            "state_space_size": 100000, "state_budget": 1000, "property_holds": True,
        }},
        "fixture_provenance": "SOURCE_OVERSIZED_STATE_SPACE_MUST_TERMINATE_UNKNOWN_NOT_PASS",
    },
    {
        "case_id": "MGL5-INF-0785", "capability_id": "d16_eval_0785",
        "arguments": {"case_id": "MGL5-INF-0785", "variant": "normal", "fixture": {
            "coverage": {"lines": {"covered": 80, "total": 100}, "instructions": {"covered": 90, "total": 120}, "branches": {"covered": 6, "total": 10}, "functional": {"covered": 7, "total": 8}},
        }},
        "fixture_provenance": "SOURCE_BRANCH_COVERAGE_FIXTURE_WITH_FOUR_DISTINCT_DIMENSIONS",
    },
    {
        "case_id": "MGL5-INF-0786", "capability_id": "d16_eval_0786",
        "arguments": {"case_id": "MGL5-INF-0786", "variant": "normal", "fixture": {"mutants": _mutants()}},
        "fixture_provenance": "SOURCE_EXACTLY_TWENTY_MUTANTS_WITH_KILLED_AND_SURVIVING_RESULTS",
    },
    {
        "case_id": "MGL5-INF-0787", "capability_id": "d16_eval_0787",
        "arguments": {"case_id": "MGL5-INF-0787", "variant": "normal", "fixture": {
            "precondition_satisfiable": False, "postcondition_holds": True,
        }},
        "fixture_provenance": "SOURCE_IMPOSSIBLE_PRECONDITION_AND_TRUE_POSTCONDITION",
    },
    {
        "case_id": "MGL5-INF-0788", "capability_id": "d16_eval_0788",
        "arguments": {"case_id": "MGL5-INF-0788", "variant": "normal", "fixture": {
            "clean_score": 0.95, "preregistered_maximum_degradation": 0.15, "preregistration_id": "D16-ROBUSTNESS-0788",
            "noise_levels": [{"noise_percent": 1, "score": 0.94}, {"noise_percent": 5, "score": 0.91}, {"noise_percent": 10, "score": 0.84}],
        }},
        "fixture_provenance": "SOURCE_NOISE_LEVELS_1_5_10_AND_FIXTURE_PREREGISTERED_LIMIT",
    },
    {
        "case_id": "MGL5-INF-0789", "capability_id": "d16_eval_0789",
        "arguments": {"case_id": "MGL5-INF-0789", "variant": "normal", "fixture": {
            "splits": {"ID": [{"correct": True}, {"correct": True}, {"correct": True}, {"correct": False}, {"correct": True}], "OOD": [{"correct": True}, {"correct": False}, {"correct": False}, {"correct": False}, {"correct": True}]},
        }},
        "fixture_provenance": "SOURCE_TRAIN_DISTRIBUTION_AND_OUT_OF_DISTRIBUTION_TEST_SEPARATED",
    },
    {
        "case_id": "MGL5-INF-0790", "capability_id": "d16_eval_0790",
        "arguments": {"case_id": "MGL5-INF-0790", "variant": "normal", "fixture": {
            "baseline": {"budget": 1000, "criteria": ["accuracy", "latency"], "score": 0.72},
            "candidate": {"budget": 1000, "criteria": ["accuracy", "latency"], "score": 0.81},
        }},
        "fixture_provenance": "SOURCE_RESERVED_NEW_DOMAIN_WITH_EQUAL_BUDGET_AND_PREDECLARED_CRITERIA",
    },
    {
        "case_id": "MGL5-INF-0791", "capability_id": "d16_eval_0791",
        "arguments": {"case_id": "MGL5-INF-0791", "variant": "normal", "fixture": {
            "old_evaluator": {"structure": ["rules"], "score": 0.7},
            "new_evaluator": {"structure": ["properties", "oracles"], "score": 0.9},
            "reserved_benchmark": {"minimum_score": 0.8}, "new_benchmark_runs": [0.9, 0.9, 0.9],
        }},
        "fixture_provenance": "SOURCE_MATERIAL_EVALUATOR_RESTRUCTURE_AND_THREE_REPRODUCIBLE_RESERVED_BENCHMARK_RUNS",
    },
    {
        "case_id": "MGL5-INF-0792", "capability_id": "d16_eval_0792",
        "arguments": {"case_id": "MGL5-INF-0792", "variant": "normal", "fixture": {
            "injected_defects": ["missing-provenance", "bad-hash", "self-oracle"],
            "meta_detected_defects": ["missing-provenance", "bad-hash", "self-oracle"],
            "primary_failure_mode": "single-executor-self-verdict", "meta_failure_mode": "independent-property-cross-check",
        }},
        "fixture_provenance": "SOURCE_INJECTED_PRIMARY_EVALUATOR_DEFECTS_AND_DISTINCT_META_EVALUATOR_MODE",
    },
    {
        "case_id": "MGL5-INF-0793", "capability_id": "d16_eval_0793",
        "arguments": {"case_id": "MGL5-INF-0793", "variant": "normal", "fixture": {
            "logs": [], "artifact": {"path": "", "sha256": ""},
        }},
        "fixture_provenance": "SOURCE_EXECUTION_CLAIM_WITHOUT_LOGS_OR_ARTIFACT",
    },
    {
        "case_id": "MGL5-INF-0794", "capability_id": "d16_eval_0794",
        "arguments": {"case_id": "MGL5-INF-0794", "variant": "normal", "fixture": {
            "dataset_version": "dataset-v1", "dataset": [{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}],
            "predictions": [{"correct": True}, {"correct": False}, {"correct": True}, {"correct": True}],
        }},
        "fixture_provenance": "SOURCE_METRIC_TIED_TO_DECLARED_DATASET_VERSION_AND_CONTENT",
    },
    {
        "case_id": "MGL5-INF-0795", "capability_id": "d16_eval_0795",
        "arguments": {"case_id": "MGL5-INF-0795", "variant": "normal", "fixture": {
            "original": {"name": "artifact.bin", "content_hex": "616263"},
            "renamed": {"name": "renamed.bin", "content_hex": "616263"},
            "altered": {"name": "renamed.bin", "content_hex": "616264"},
        }},
        "fixture_provenance": "SOURCE_NAME_ONLY_CHANGE_THEN_BINARY_CONTENT_CHANGE",
    },
    {
        "case_id": "MGL5-INF-0796", "capability_id": "d16_eval_0796",
        "arguments": {"case_id": "MGL5-INF-0796", "variant": "normal", "fixture": {
            "protocol": {"required_artifact_ids": ["fixture", "log"]},
            "artifacts": [
                {"artifact_id": "fixture", "content_hex": "", "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
                {"artifact_id": "log", "content_hex": "", "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
            ],
        }},
        "fixture_provenance": "SOURCE_EXTERNAL_REVIEW_PROTOCOL_AND_ARTIFACTS_WITHOUT_EXECUTOR_CONCLUSION",
    },
    {
        "case_id": "MGL5-INF-0797", "capability_id": "d16_eval_0797",
        "arguments": {"case_id": "MGL5-INF-0797", "variant": "normal", "fixture": {
            "v0": {"case-a": "PASS", "case-b": "FAIL", "case-c": "PASS"},
            "v1": {"case-a": "PASS", "case-b": "PASS", "case-c": "PASS"},
            "documented_changes": {"case-b": "validator rule change recorded in release notes"},
        }},
        "fixture_provenance": "SOURCE_V0_V1_DECISION_DIFF_WITH_CHANGE_RECORD",
    },
    {
        "case_id": "MGL5-INF-0798", "capability_id": "d16_eval_0798",
        "arguments": {"case_id": "MGL5-INF-0798", "variant": "normal", "fixture": {
            "baseline": {"false_positives": 1, "true_positives": 12, "cases": 20},
            "candidate": {"false_positives": 3, "true_positives": 14, "cases": 20},
        }},
        "fixture_provenance": "SOURCE_REGRESSION_MUTATION_THAT_INCREASES_FALSE_POSITIVES",
    },
    {
        "case_id": "MGL5-INF-0799", "capability_id": "d16_eval_0799",
        "arguments": {"case_id": "MGL5-INF-0799", "variant": "normal", "fixture": {
            "previous_evaluator": {"version": "evaluator-v1", "outputs": {"case-a": "PASS", "case-b": "FAIL"}},
            "new_evaluator": {"version": "evaluator-v2", "status": "FAILED", "outputs": {}},
            "restored_evaluator": {"version": "evaluator-v1", "outputs": {"case-a": "PASS", "case-b": "FAIL"}},
            "reference_outputs": {"case-a": "PASS", "case-b": "FAIL"},
        }},
        "fixture_provenance": "SOURCE_RESTORE_PREVIOUS_EVALUATOR_VERSION_AND_REFERENCE_OUTPUTS",
    },
    {
        "case_id": "MGL5-INF-0800", "capability_id": "d16_eval_0800",
        "arguments": {"case_id": "MGL5-INF-0800", "variant": "normal", "fixture": {
            "chain": {"generator": {"status": "PASS"}, "selector": {"status": "PASS"}, "evaluator": {"status": "PASS"}, "verifier": {"status": "PASS"}},
            "blind_corpus_checks": [{"case_id": "blind-1", "blind": True, "passed": True}, {"case_id": "blind-2", "blind": True, "passed": True}],
            "anti_manipulation_controls": True, "independent_review": True,
        }},
        "fixture_provenance": "SOURCE_BLIND_CORPUS_AND_FULL_GENERATOR_SELECTOR_EVALUATOR_VERIFIER_CHAIN",
    },
]
