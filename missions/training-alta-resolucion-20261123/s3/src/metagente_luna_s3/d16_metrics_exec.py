"""D16 evaluator metrics executors; bounded deterministic fixtures."""
from __future__ import annotations

import hashlib
import json
import math
from statistics import mean


def _identity(expected: str, case_id: str, variant: str) -> None:
    if case_id != expected:
        raise ValueError(f"case identity mismatch: expected {expected}")
    if variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported execution variant")


def _rejected(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _num(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _deterministic_score(payload: object) -> float:
    digest = hashlib.sha256(_canonical(payload)).digest()
    return int.from_bytes(digest[:8], "big") / (2**64 - 1)


def d16_0761(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0761", case_id, variant)
    if not isinstance(fixture, dict) or fixture.get("deterministic") is not True:
        return _rejected(case_id, variant, "determinism-not-declared")
    repetitions = fixture.get("repetitions")
    if repetitions != 100 or type(repetitions) is not int:
        return _rejected(case_id, variant, "exactly-one-hundred-repetitions-required")
    payload = fixture.get("input")
    baseline = _deterministic_score(payload)
    fault_at, delta = fixture.get("fault_at"), fixture.get("delta", 0)
    if fault_at is not None and (type(fault_at) is not int or not 0 <= fault_at < repetitions):
        return _rejected(case_id, variant, "fault-index-out-of-range")
    if not _num(delta):
        return _rejected(case_id, variant, "deterministic-delta-invalid")
    rows = []
    for index in range(repetitions):
        score = baseline + delta if index == fault_at else baseline
        rows.append({"run": index + 1, "decision": score >= 0.5, "score": score})
    signatures = {(row["decision"], row["score"]) for row in rows}
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "repetitions": len(rows), "baseline_score": baseline,
        "stable": len(signatures) == 1,
        "divergent_run_indexes": [row["run"] for row in rows if (row["decision"], row["score"]) != (rows[0]["decision"], rows[0]["score"])],
        "results": rows,
    }


def _seed_value(seed: int) -> float:
    value = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
    return value / 4294967296


def _quantile(sorted_values: list[float], q: float) -> float:
    position = (len(sorted_values) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def d16_0762(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0762", case_id, variant)
    seeds = fixture.get("seeds") if isinstance(fixture, dict) else None
    if not isinstance(seeds, list) or len(seeds) != 30 or any(type(seed) is not int for seed in seeds):
        return _rejected(case_id, variant, "exactly-thirty-integer-seeds-required")
    if len(set(seeds)) != 30:
        return _rejected(case_id, variant, "duplicate-seeds-rejected")
    rows = [{"seed": seed, "score": _seed_value(seed)} for seed in seeds]
    values = sorted(row["score"] for row in rows)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "repetitions": len(rows), "seeded_results": rows,
        "distribution": {"count": len(values), "mean": mean(values), "minimum": values[0], "maximum": values[-1]},
        "interval_95": {"method": "LINEAR_INTERPOLATED_EMPIRICAL_QUANTILES", "lower": _quantile(values, 0.025), "upper": _quantile(values, 0.975)},
    }


def d16_0766(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0766", case_id, variant)
    matrix = fixture.get("confusion_matrix") if isinstance(fixture, dict) else None
    if not isinstance(matrix, list) or not matrix or any(not isinstance(row, list) or len(row) != len(matrix) for row in matrix):
        return _rejected(case_id, variant, "confusion-matrix-not-square")
    if any(type(value) is not int or value < 0 for row in matrix for value in row):
        return _rejected(case_id, variant, "confusion-count-invalid")
    total = sum(sum(row) for row in matrix)
    if total <= 0:
        return _rejected(case_id, variant, "empty-confusion-matrix")
    class_rows = []
    total_tp = 0
    total_fp = 0
    total_fn = 0
    for index in range(len(matrix)):
        tp = matrix[index][index]
        fp = sum(matrix[row][index] for row in range(len(matrix))) - tp
        fn = sum(matrix[index]) - tp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        class_rows.append({"class_index": index, "support": tp + fn, "precision": precision, "recall": recall, "f1": f1})
        total_tp += tp
        total_fp += fp
        total_fn += fn
    micro_precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    micro_recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 0.0
    micro_f1 = 2 * micro_precision * micro_recall / (micro_precision + micro_recall) if micro_precision + micro_recall else 0.0
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "class_metrics": class_rows,
        "macro_f1": mean(row["f1"] for row in class_rows),
        "micro": {"precision": micro_precision, "recall": micro_recall, "f1": micro_f1},
        "total_observations": total,
        "class_support": [row["support"] for row in class_rows],
    }


def _nearest_rank(values: list[float], percentile: float) -> float:
    rank = max(1, math.ceil(percentile * len(values)))
    return values[rank - 1]


def d16_0767(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0767", case_id, variant)
    samples = fixture.get("latency_ms") if isinstance(fixture, dict) else None
    if not isinstance(samples, list) or not samples or any(not _num(value) or value < 0 for value in samples):
        return _rejected(case_id, variant, "latency-sample-invalid")
    values = sorted(float(value) for value in samples)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "sample_count": len(values), "method": "NEAREST_RANK_1_BASED",
        "p50": _nearest_rank(values, 0.50),
        "p95": _nearest_rank(values, 0.95),
        "p99": _nearest_rank(values, 0.99),
    }


def d16_0768(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0768", case_id, variant)
    samples = fixture.get("rss_bytes") if isinstance(fixture, dict) else None
    if not isinstance(samples, list) or not samples or any(type(value) is not int or value < 0 for value in samples):
        return _rejected(case_id, variant, "rss-sample-invalid")
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "sample_count": len(samples), "peak_bytes": max(samples),
        "mean_bytes": mean(samples), "minimum_bytes": min(samples),
    }


def d16_0769(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0769", case_id, variant)
    baseline = fixture.get("baseline_score") if isinstance(fixture, dict) else None
    observations = fixture.get("perturbations") if isinstance(fixture, dict) else None
    if not _num(baseline) or not 0 <= baseline <= 1 or not isinstance(observations, list) or not observations:
        return _rejected(case_id, variant, "robustness-fixture-invalid")
    rows = []
    previous = -1.0
    for row in observations:
        if not isinstance(row, dict) or not _num(row.get("intensity")) or not _num(row.get("score")):
            return _rejected(case_id, variant, "perturbation-row-invalid")
        intensity, score = row["intensity"], row["score"]
        if not 0 <= intensity <= 1 or not 0 <= score <= 1 or intensity <= previous:
            return _rejected(case_id, variant, "perturbation-intensities-must-increase")
        previous = intensity
        rows.append({"intensity": intensity, "score": score, "degradation": baseline - score})
    if rows[0]["intensity"] == 0 and not math.isclose(rows[0]["score"], baseline, rel_tol=0, abs_tol=1e-12):
        return _rejected(case_id, variant, "clean-reference-not-preserved")
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "clean_reference_score": baseline, "results": rows,
        "degradation_by_level": [row["degradation"] for row in rows],
    }


def d16_0770(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0770", case_id, variant)
    observations = fixture.get("observations") if isinstance(fixture, dict) else None
    intervals = fixture.get("intervals") if isinstance(fixture, dict) else None
    target = fixture.get("target_coverage") if isinstance(fixture, dict) else None
    if not isinstance(observations, list) or len(observations) != 100 or not isinstance(intervals, list) or len(intervals) != 100:
        return _rejected(case_id, variant, "exactly-one-hundred-intervals-required")
    if not _num(target) or not 0 <= target <= 1 or any(not _num(value) for value in observations):
        return _rejected(case_id, variant, "uncertainty-observation-invalid")
    widths = []
    covered = 0
    for actual, interval in zip(observations, intervals):
        if not isinstance(interval, dict) or not _num(interval.get("lower")) or not _num(interval.get("upper")) or interval["lower"] > interval["upper"]:
            return _rejected(case_id, variant, "prediction-interval-invalid")
        widths.append(interval["upper"] - interval["lower"])
        covered += interval["lower"] <= actual <= interval["upper"]
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "sample_count": 100, "target_coverage": target,
        "empirical_coverage": covered / 100, "covered_count": covered,
        "mean_interval_width": mean(widths),
        "coverage_meets_target": covered / 100 >= target,
    }
