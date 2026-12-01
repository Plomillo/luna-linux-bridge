"""Source-bound D16 metric plans for 0761–0762 and 0766–0770."""
from __future__ import annotations


def _interval_fixture(perfect: bool = False) -> dict:
    observations = [float(index) for index in range(100)]
    intervals = []
    for index, value in enumerate(observations):
        if perfect:
            intervals.append({"lower": value, "upper": value})
        elif index < 90:
            intervals.append({"lower": value - 1, "upper": value + 1})
        else:
            intervals.append({"lower": value + 1, "upper": value + 2})
    return {"observations": observations, "intervals": intervals, "target_coverage": 0.9}


CASES = [
    {
        "case_id": "MGL5-INF-0761",
        "capability_id": "d16_metrics_0761",
        "arguments": {"case_id": "MGL5-INF-0761", "variant": "normal", "fixture": {"deterministic": True, "repetitions": 100, "input": {"features": [2, 5, 8], "threshold": 0.5}, "fault_at": None, "delta": 0}},
        "fixture_provenance": "SOURCE_SEED_0761_SAME_INPUT_ONE_HUNDRED_DETERMINISTIC_REPETITIONS",
    },
    {
        "case_id": "MGL5-INF-0762",
        "capability_id": "d16_metrics_0762",
        "arguments": {"case_id": "MGL5-INF-0762", "variant": "normal", "fixture": {"seeds": list(range(76201, 76231))}},
        "fixture_provenance": "SOURCE_SEED_0762_THIRTY_UNIQUE_REPRODUCIBLE_RANDOM_SEEDS",
    },
    {
        "case_id": "MGL5-INF-0766",
        "capability_id": "d16_metrics_0766",
        "arguments": {"case_id": "MGL5-INF-0766", "variant": "normal", "fixture": {"confusion_matrix": [[90, 10], [0, 10]]}},
        "fixture_provenance": "SOURCE_SEED_0766_IMBALANCED_TWO_CLASS_CONFUSION_MATRIX",
    },
    {
        "case_id": "MGL5-INF-0767",
        "capability_id": "d16_metrics_0767",
        "arguments": {"case_id": "MGL5-INF-0767", "variant": "normal", "fixture": {"latency_ms": list(range(1, 101))}},
        "fixture_provenance": "SOURCE_SEED_0767_FIXED_ONE_HUNDRED_SAMPLE_LATENCY_VECTOR",
    },
    {
        "case_id": "MGL5-INF-0768",
        "capability_id": "d16_metrics_0768",
        "arguments": {"case_id": "MGL5-INF-0768", "variant": "normal", "fixture": {"rss_bytes": [100, 120, 150, 110, 180, 160, 130, 170, 140, 200]}},
        "fixture_provenance": "SOURCE_SEED_0768_TEN_RSS_SAMPLES_PEAK_AND_ARITHMETIC_MEAN",
    },
    {
        "case_id": "MGL5-INF-0769",
        "capability_id": "d16_metrics_0769",
        "arguments": {"case_id": "MGL5-INF-0769", "variant": "normal", "fixture": {"baseline_score": 1.0, "perturbations": [{"intensity": 0.0, "score": 1.0}, {"intensity": 0.01, "score": 0.995}, {"intensity": 0.05, "score": 0.96}, {"intensity": 0.1, "score": 0.91}]}},
        "fixture_provenance": "SOURCE_SEED_0769_CLEAN_BASELINE_AND_INCREASING_PERTURBATION_LEVELS",
    },
    {
        "case_id": "MGL5-INF-0770",
        "capability_id": "d16_metrics_0770",
        "arguments": {"case_id": "MGL5-INF-0770", "variant": "normal", "fixture": _interval_fixture()},
        "fixture_provenance": "SOURCE_SEED_0770_ONE_HUNDRED_PREDICTION_INTERVALS_WITH_NINETY_PERCENT_COVERAGE_TARGET",
    },
]
