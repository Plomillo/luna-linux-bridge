"""Independent D16 metric oracles; no executor imports."""
from __future__ import annotations

import hashlib
import json
import math
from statistics import mean


def _answer(ok: bool, method: str) -> dict:
    return {"ok": bool(ok), "result": "PASS" if ok else "FAIL", "method": method}


def _identity(arguments: dict, observed: dict, case_id: str) -> bool:
    return isinstance(arguments, dict) and isinstance(observed, dict) and arguments.get("case_id") == case_id and observed.get("case_id") == case_id and observed.get("variant") == arguments.get("variant")


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _score_reference(value: object) -> float:
    digest = hashlib.sha256(_canonical(value)).digest()
    return int.from_bytes(digest[:8], "big") / (2**64 - 1)


def _lcg_reference(seed: int) -> float:
    return ((seed * 1664525 + 1013904223) & 0xFFFFFFFF) / 4294967296


def _linear_quantile(values: list[float], q: float) -> float:
    position = (len(values) - 1) * q
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return values[low]
    return values[low] * (high - position) + values[high] * (position - low)


def d16_0761_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0761"):
        return _answer(False, "independent-deterministic-repetition-check")
    fixture = arguments.get("fixture", {})
    rows = observed.get("results")
    if fixture.get("deterministic") is not True or fixture.get("repetitions") != 100 or not isinstance(rows, list) or len(rows) != 100:
        return _answer(False, "independent-deterministic-repetition-check")
    baseline = _score_reference(fixture.get("input"))
    fault_at, delta = fixture.get("fault_at"), fixture.get("delta", 0)
    expected = [baseline + delta if index == fault_at else baseline for index in range(100)]
    if any(not isinstance(row, dict) or row.get("run") != index + 1 or row.get("score") != expected[index] or row.get("decision") is not (expected[index] >= 0.5) for index, row in enumerate(rows)):
        return _answer(False, "independent-deterministic-repetition-check")
    unique = set(expected)
    divergent = [index + 1 for index, value in enumerate(expected) if value != expected[0]]
    ok = observed.get("rejected") is False and observed.get("baseline_score") == baseline and observed.get("stable") is (len(unique) == 1) and observed.get("divergent_run_indexes") == divergent
    return _answer(ok, "independent-deterministic-repetition-check")


def d16_0762_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0762"):
        return _answer(False, "independent-seeded-distribution-recomputation")
    seeds = arguments.get("fixture", {}).get("seeds")
    rows = observed.get("seeded_results")
    if not isinstance(seeds, list) or len(seeds) != 30 or len(set(seeds)) != 30:
        return _answer(observed.get("rejected") is True, "independent-seeded-distribution-recomputation")
    values = [_lcg_reference(seed) for seed in seeds]
    sorted_values = sorted(values)
    expected_rows = [{"seed": seed, "score": value} for seed, value in zip(seeds, values)]
    distribution = observed.get("distribution", {})
    interval = observed.get("interval_95", {})
    ok = (
        observed.get("rejected") is False
        and rows == expected_rows
        and distribution.get("count") == 30
        and math.isclose(distribution.get("mean"), mean(values), rel_tol=0, abs_tol=1e-15)
        and distribution.get("minimum") == min(values)
        and distribution.get("maximum") == max(values)
        and interval.get("method") == "LINEAR_INTERPOLATED_EMPIRICAL_QUANTILES"
        and math.isclose(interval.get("lower"), _linear_quantile(sorted_values, 0.025), rel_tol=0, abs_tol=1e-15)
        and math.isclose(interval.get("upper"), _linear_quantile(sorted_values, 0.975), rel_tol=0, abs_tol=1e-15)
    )
    return _answer(ok, "independent-seeded-distribution-recomputation")


def d16_0766_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0766"):
        return _answer(False, "independent-confusion-matrix-metric-recomputation")
    matrix = arguments.get("fixture", {}).get("confusion_matrix")
    if not isinstance(matrix, list) or not matrix or any(not isinstance(row, list) or len(row) != len(matrix) for row in matrix) or any(type(value) is not int or value < 0 for row in matrix for value in row):
        return _answer(observed.get("rejected") is True, "independent-confusion-matrix-metric-recomputation")
    total = sum(map(sum, matrix))
    if total == 0:
        return _answer(observed.get("rejected") is True, "independent-confusion-matrix-metric-recomputation")
    f1s = []
    tp_all = fp_all = fn_all = 0
    supports = []
    for index in range(len(matrix)):
        tp = matrix[index][index]
        fp = sum(matrix[row][index] for row in range(len(matrix))) - tp
        fn = sum(matrix[index]) - tp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
        supports.append(tp + fn)
        tp_all += tp
        fp_all += fp
        fn_all += fn
    micro_p = tp_all / (tp_all + fp_all) if tp_all + fp_all else 0.0
    micro_r = tp_all / (tp_all + fn_all) if tp_all + fn_all else 0.0
    micro_f1 = 2 * micro_p * micro_r / (micro_p + micro_r) if micro_p + micro_r else 0.0
    micro = observed.get("micro", {})
    ok = (
        observed.get("rejected") is False
        and observed.get("class_support") == supports
        and observed.get("total_observations") == total
        and math.isclose(observed.get("macro_f1"), mean(f1s), rel_tol=0, abs_tol=1e-15)
        and math.isclose(micro.get("precision"), micro_p, rel_tol=0, abs_tol=1e-15)
        and math.isclose(micro.get("recall"), micro_r, rel_tol=0, abs_tol=1e-15)
        and math.isclose(micro.get("f1"), micro_f1, rel_tol=0, abs_tol=1e-15)
    )
    return _answer(ok, "independent-confusion-matrix-metric-recomputation")


def d16_0767_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0767"):
        return _answer(False, "independent-nearest-rank-percentile-recomputation")
    samples = arguments.get("fixture", {}).get("latency_ms")
    if not isinstance(samples, list) or not samples or any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in samples):
        return _answer(observed.get("rejected") is True, "independent-nearest-rank-percentile-recomputation")
    values = sorted(samples)
    def rank(percentile: float) -> float:
        return values[max(1, math.ceil(percentile * len(values))) - 1]
    ok = observed.get("rejected") is False and observed.get("method") == "NEAREST_RANK_1_BASED" and observed.get("sample_count") == len(values) and observed.get("p50") == rank(0.50) and observed.get("p95") == rank(0.95) and observed.get("p99") == rank(0.99)
    return _answer(ok, "independent-nearest-rank-percentile-recomputation")


def d16_0768_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0768"):
        return _answer(False, "independent-rss-mean-and-peak-recomputation")
    samples = arguments.get("fixture", {}).get("rss_bytes")
    if not isinstance(samples, list) or not samples or any(type(value) is not int or value < 0 for value in samples):
        return _answer(observed.get("rejected") is True, "independent-rss-mean-and-peak-recomputation")
    ok = observed.get("rejected") is False and observed.get("sample_count") == len(samples) and observed.get("peak_bytes") == max(samples) and observed.get("minimum_bytes") == min(samples) and math.isclose(observed.get("mean_bytes"), sum(samples) / len(samples), rel_tol=0, abs_tol=1e-15)
    return _answer(ok, "independent-rss-mean-and-peak-recomputation")


def d16_0769_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0769"):
        return _answer(False, "independent-robustness-degradation-review")
    fixture = arguments.get("fixture", {})
    baseline, perturbations = fixture.get("baseline_score"), fixture.get("perturbations")
    if type(baseline) not in (int, float) or not isinstance(perturbations, list) or not perturbations:
        return _answer(observed.get("rejected") is True, "independent-robustness-degradation-review")
    if any(not isinstance(row, dict) for row in perturbations):
        return _answer(observed.get("rejected") is True, "independent-robustness-degradation-review")
    expected = [{"intensity": row["intensity"], "score": row["score"], "degradation": baseline - row["score"]} for row in perturbations]
    ok = observed.get("rejected") is False and observed.get("clean_reference_score") == baseline and observed.get("results") == expected and observed.get("degradation_by_level") == [row["degradation"] for row in expected]
    return _answer(ok, "independent-robustness-degradation-review")


def d16_0770_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0770"):
        return _answer(False, "independent-interval-coverage-and-width-recomputation")
    fixture = arguments.get("fixture", {})
    observations, intervals = fixture.get("observations"), fixture.get("intervals")
    target = fixture.get("target_coverage")
    if not isinstance(observations, list) or len(observations) != 100 or not isinstance(intervals, list) or len(intervals) != 100:
        return _answer(observed.get("rejected") is True, "independent-interval-coverage-and-width-recomputation")
    covered = 0
    widths = []
    for actual, interval in zip(observations, intervals):
        if not isinstance(interval, dict) or interval.get("lower") > interval.get("upper"):
            return _answer(observed.get("rejected") is True, "independent-interval-coverage-and-width-recomputation")
        covered += interval["lower"] <= actual <= interval["upper"]
        widths.append(interval["upper"] - interval["lower"])
    coverage = covered / 100
    ok = observed.get("rejected") is False and observed.get("sample_count") == 100 and observed.get("target_coverage") == target and observed.get("covered_count") == covered and math.isclose(observed.get("empirical_coverage"), coverage, rel_tol=0, abs_tol=1e-15) and math.isclose(observed.get("mean_interval_width"), mean(widths), rel_tol=0, abs_tol=1e-15) and observed.get("coverage_meets_target") is (coverage >= target)
    return _answer(ok, "independent-interval-coverage-and-width-recomputation")
