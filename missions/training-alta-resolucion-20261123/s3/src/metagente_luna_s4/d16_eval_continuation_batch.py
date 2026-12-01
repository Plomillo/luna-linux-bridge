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
