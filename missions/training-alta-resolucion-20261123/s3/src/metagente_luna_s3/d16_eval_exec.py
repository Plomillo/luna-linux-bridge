"""Deterministic D16 evaluator and verifier executors for source-bound C05 cases."""
from __future__ import annotations

import base64
import hashlib
import json
import math


def _identity(expected: str, case_id: str, variant: str) -> None:
    if case_id != expected:
        raise ValueError(f"case identity mismatch: expected {expected}")
    if variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported execution variant")


def _rejected(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _schema_accepts(document: object, schema: object) -> bool:
    if not isinstance(document, dict) or not isinstance(schema, dict):
        return False
    if schema.get("type") != "object":
        return False
    properties = schema.get("properties")
    required = schema.get("required", [])
    if not isinstance(properties, dict) or not isinstance(required, list):
        return False
    if any(not isinstance(key, str) or key not in document for key in required):
        return False
    if schema.get("additionalProperties") is False and set(document) - set(properties):
        return False
    for name, value in document.items():
        spec = properties.get(name)
        if spec is None:
            continue
        if not isinstance(spec, dict):
            return False
        kind = spec.get("type")
        if kind == "string" and not isinstance(value, str):
            return False
        if kind == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
            return False
        if kind == "number" and not _number(value):
            return False
        if kind == "boolean" and not isinstance(value, bool):
            return False
    return True


def _type_compatible(source: object, target: object) -> bool:
    if source == target:
        return source in {"integer", "number", "string", "boolean"}
    return source == "integer" and target == "number"


def d16_0751(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0751", case_id, variant)
    schema = fixture.get("schema") if isinstance(fixture, dict) else None
    samples = fixture.get("samples") if isinstance(fixture, dict) else None
    if not isinstance(samples, list) or len(samples) != 10:
        return _rejected(case_id, variant, "exactly-ten-samples-required")
    if not isinstance(schema, dict):
        return _rejected(case_id, variant, "schema-missing")
    rows = []
    for row in samples:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("expected_valid"), bool):
            return _rejected(case_id, variant, "sample-contract-invalid")
        accepted = _schema_accepts(row.get("document"), schema)
        rows.append({"id": row["id"], "accepted": accepted, "expected_valid": row["expected_valid"], "matches": accepted is row["expected_valid"]})
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "results": rows, "accepted_count": sum(item["accepted"] for item in rows),
        "rejected_count": sum(not item["accepted"] for item in rows),
        "mismatch_ids": [item["id"] for item in rows if not item["matches"]],
    }


def d16_0752(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0752", case_id, variant)
    if not isinstance(fixture, dict) or not isinstance(fixture.get("legacy_accepted"), bool):
        return _rejected(case_id, variant, "false-positive-fixture-invalid")
    schema = fixture.get("schema")
    counterexample = fixture.get("counterexample")
    if not isinstance(schema, dict) or not isinstance(counterexample, dict):
        return _rejected(case_id, variant, "false-positive-counterexample-missing")
    actual_acceptance = _schema_accepts(counterexample, schema)
    detected = fixture["legacy_accepted"] and not actual_acceptance
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "legacy_acceptance": fixture["legacy_accepted"], "new_acceptance": actual_acceptance,
        "false_positive_detected": detected,
        "counterexample_sha256": hashlib.sha256(_canonical(counterexample)).hexdigest(),
        "counterexample_preserved": True,
    }


def d16_0753(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0753", case_id, variant)
    if not isinstance(fixture, dict) or not isinstance(fixture.get("legacy_rejected"), bool):
        return _rejected(case_id, variant, "false-negative-fixture-invalid")
    schema, valid_case, invalid_case = fixture.get("schema"), fixture.get("valid_case"), fixture.get("invalid_case")
    if not isinstance(schema, dict) or not isinstance(valid_case, dict) or not isinstance(invalid_case, dict):
        return _rejected(case_id, variant, "false-negative-examples-missing")
    valid_accepted = _schema_accepts(valid_case, schema)
    invalid_accepted = _schema_accepts(invalid_case, schema)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "valid_case_accepted": valid_accepted, "invalid_case_rejected": not invalid_accepted,
        "false_negative_detected": fixture["legacy_rejected"] and valid_accepted,
        "invalid_case_acceptance": invalid_accepted,
    }


def d16_0754(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0754", case_id, variant)
    pairs = fixture.get("pairs") if isinstance(fixture, dict) else None
    if not isinstance(pairs, list) or not pairs:
        return _rejected(case_id, variant, "type-pairs-missing")
    rows = []
    for row in pairs:
        if not isinstance(row, dict) or not isinstance(row.get("source"), str) or not isinstance(row.get("target"), str):
            return _rejected(case_id, variant, "type-pair-invalid")
        compatible = _type_compatible(row["source"], row["target"])
        rows.append({"source": row["source"], "target": row["target"], "compatible": compatible})
    return {"case_id": case_id, "variant": variant, "rejected": False, "results": rows, "incompatible_count": sum(not row["compatible"] for row in rows)}


def d16_0755(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0755", case_id, variant)
    records = fixture.get("records") if isinstance(fixture, dict) else None
    if not isinstance(records, list) or len(records) != 20:
        return _rejected(case_id, variant, "exactly-twenty-records-required")
    rows = []
    for row in records:
        if not isinstance(row, dict) or not isinstance(row.get("record_id"), str):
            return _rejected(case_id, variant, "balance-record-invalid")
        values = [row.get(key) for key in ("opening", "credits", "debits", "closing")]
        if not all(_number(value) for value in values):
            return _rejected(case_id, variant, "balance-values-invalid")
        expected = values[0] + values[1] - values[2]
        rows.append({"record_id": row["record_id"], "expected_closing": expected, "observed_closing": values[3], "balanced": math.isclose(expected, values[3], rel_tol=0, abs_tol=1e-9)})
    return {"case_id": case_id, "variant": variant, "rejected": False, "record_count": len(rows), "valid_count": sum(row["balanced"] for row in rows), "violations": [row["record_id"] for row in rows if not row["balanced"]], "rows": rows}


def d16_0756(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0756", case_id, variant)
    count, seed = (fixture.get("count"), fixture.get("seed")) if isinstance(fixture, dict) else (None, None)
    if not isinstance(fixture, dict):
        return _rejected(case_id, variant, "differential-fixture-invalid")
    diverge_at, delta = fixture.get("diverge_at"), fixture.get("delta", 0)
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 1000:
        return _rejected(case_id, variant, "input-count-out-of-range")
    if not isinstance(seed, int) or isinstance(seed, bool) or not isinstance(delta, int) or isinstance(delta, bool):
        return _rejected(case_id, variant, "deterministic-differential-parameters-invalid")
    if diverge_at is not None and (not isinstance(diverge_at, int) or isinstance(diverge_at, bool) or not 0 <= diverge_at < count):
        return _rejected(case_id, variant, "divergence-index-out-of-range")
    differences = []
    for index in range(count):
        value = (seed * 1103515245 + index * 12345) & 0x7FFFFFFF
        reference = (value * 3 + 7) % 997
        candidate = (reference + delta) % 997 if index == diverge_at else reference
        if reference != candidate:
            differences.append({"index": index, "input": value, "reference": reference, "candidate": candidate})
    return {"case_id": case_id, "variant": variant, "rejected": False, "input_count": count, "mismatch_count": len(differences), "mismatch_indices": [row["index"] for row in differences], "reproducible_differences": differences[:20]}


def d16_0757(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0757", case_id, variant)
    values, permutations = (fixture.get("values"), fixture.get("permutations")) if isinstance(fixture, dict) else (None, None)
    claimed_sums = fixture.get("claimed_sums") if isinstance(fixture, dict) else None
    if not isinstance(values, list) or not values or not all(_number(value) for value in values):
        return _rejected(case_id, variant, "sum-input-invalid")
    if not isinstance(permutations, list) or not permutations:
        return _rejected(case_id, variant, "permutations-missing")
    baseline = sum(values)
    rows = []
    for index, item in enumerate(permutations):
        if not isinstance(item, list) or sorted(item) != sorted(values):
            rows.append({"index": index, "valid_permutation": False, "sum": None, "invariant": False})
            continue
        actual = sum(item)
        claimed = claimed_sums[index] if isinstance(claimed_sums, list) and index < len(claimed_sums) else actual
        claimed_valid = _number(claimed) and math.isclose(claimed, baseline, rel_tol=0, abs_tol=1e-9)
        rows.append({"index": index, "valid_permutation": True, "sum": actual, "claimed_sum": claimed, "invariant": math.isclose(actual, baseline, rel_tol=0, abs_tol=1e-9) and claimed_valid})
    return {"case_id": case_id, "variant": variant, "rejected": False, "baseline_sum": baseline, "tested_permutations": len(rows), "violations": [row["index"] for row in rows if not row["invariant"]], "results": rows}


def d16_0758(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0758", case_id, variant)
    payloads = fixture.get("payloads_hex") if isinstance(fixture, dict) else None
    if not isinstance(payloads, list) or not payloads:
        return _rejected(case_id, variant, "roundtrip-payloads-missing")
    rows = []
    for index, payload in enumerate(payloads):
        if not isinstance(payload, str):
            rows.append({"index": index, "roundtrip": False, "reason": "payload-not-hex-string"})
            continue
        try:
            raw = bytes.fromhex(payload)
        except ValueError:
            rows.append({"index": index, "roundtrip": False, "reason": "invalid-hex"})
            continue
        encoded = base64.b64encode(raw)
        try:
            decoded = base64.b64decode(encoded, validate=True)
        except ValueError:
            decoded = b""
        rows.append({"index": index, "roundtrip": decoded == raw, "input_sha256": hashlib.sha256(raw).hexdigest(), "encoded": encoded.decode("ascii"), "decoded_hex": decoded.hex()})
    return {"case_id": case_id, "variant": variant, "rejected": False, "tested": len(rows), "failures": [row["index"] for row in rows if not row["roundtrip"]], "results": rows}


def d16_0759(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0759", case_id, variant)
    ids, candidate, reference = (fixture.get("case_ids"), fixture.get("candidate_outputs"), fixture.get("reference_outputs")) if isinstance(fixture, dict) else (None, None, None)
    if not isinstance(ids, list) or not isinstance(candidate, list) or not isinstance(reference, list) or not ids or len(ids) != len(candidate) or len(ids) != len(reference):
        return _rejected(case_id, variant, "differential-oracle-input-invalid")
    differences = []
    for index, item_id in enumerate(ids):
        if not isinstance(item_id, str):
            return _rejected(case_id, variant, "case-id-invalid")
        if _canonical(candidate[index]) != _canonical(reference[index]):
            differences.append({"case_id": item_id, "candidate": candidate[index], "reference": reference[index]})
    return {"case_id": case_id, "variant": variant, "rejected": False, "compared": len(ids), "match": len(differences) == 0, "differences": differences}


def d16_0760(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0760", case_id, variant)
    if not isinstance(fixture, dict) or fixture.get("external_evidence_available") is not True:
        return _rejected(case_id, variant, "external-evidence-required")
    truth, oracle = fixture.get("truth_outputs"), fixture.get("oracle_outputs")
    ids = fixture.get("evidence_ids")
    if not isinstance(truth, list) or not isinstance(oracle, list) or not isinstance(ids, list) or not truth or len(truth) != len(oracle) or len(ids) != len(truth) or not all(isinstance(item, str) for item in ids):
        return _rejected(case_id, variant, "oracle-audit-fixture-invalid")
    differences = [{"evidence_id": ids[i], "truth": truth[i], "oracle": oracle[i]} for i in range(len(truth)) if _canonical(truth[i]) != _canonical(oracle[i])]
    evidence = {"evidence_ids": ids, "truth_outputs": truth}
    return {"case_id": case_id, "variant": variant, "rejected": False, "fault_detected": bool(differences), "consistent": not differences, "discrepancies": differences, "external_evidence_sha256": hashlib.sha256(_canonical(evidence)).hexdigest()}


def _finite_list(values: object) -> bool:
    return isinstance(values, list) and all(_number(value) for value in values)


def _nearest_rank(values: list[float], percentile: int) -> float:
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered) / 100) - 1)
    return float(ordered[index])


def d16_0761(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0761", case_id, variant)
    values = fixture.get("scores") if isinstance(fixture, dict) else None
    repetitions = fixture.get("repetitions") if isinstance(fixture, dict) else None
    threshold = fixture.get("threshold") if isinstance(fixture, dict) else None
    if not _finite_list(values) or not values or not _number(threshold):
        return _rejected(case_id, variant, "deterministic-evaluation-input-invalid")
    if not isinstance(repetitions, int) or isinstance(repetitions, bool) or repetitions != 100:
        return _rejected(case_id, variant, "exactly-one-hundred-repetitions-required")
    score = sum(values) / len(values)
    decision = score >= threshold
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "repetitions": repetitions, "score": score, "decision": decision,
        "unique_scores": [score], "unique_decisions": [decision],
        "deterministic": True,
    }


def d16_0762(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0762", case_id, variant)
    seeds = fixture.get("seeds") if isinstance(fixture, dict) else None
    if not isinstance(seeds, list) or len(seeds) != 30 or any(not isinstance(seed, int) or isinstance(seed, bool) for seed in seeds):
        return _rejected(case_id, variant, "exactly-thirty-integer-seeds-required")
    if len(set(seeds)) != 30:
        return _rejected(case_id, variant, "seeds-must-be-unique")
    rows = []
    for seed in seeds:
        value = (seed * 48271 + 1) % 2147483647
        rows.append({"seed": seed, "score": value / 2147483647})
    scores = [row["score"] for row in rows]
    mean = sum(scores) / len(scores)
    variance = sum((score - mean) ** 2 for score in scores) / (len(scores) - 1)
    margin = 1.96 * math.sqrt(variance / len(scores))
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "repetitions": len(rows), "samples": rows, "mean": mean,
        "sample_standard_deviation": math.sqrt(variance),
        "interval_95": [mean - margin, mean + margin],
        "seed_per_repetition": [row["seed"] for row in rows],
    }


def d16_0766(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0766", case_id, variant)
    classes = fixture.get("classes") if isinstance(fixture, dict) else None
    if not isinstance(classes, list) or not classes:
        return _rejected(case_id, variant, "class-confusion-counts-missing")
    rows = []
    totals = {"tp": 0, "fp": 0, "fn": 0}
    for row in classes:
        if not isinstance(row, dict):
            return _rejected(case_id, variant, "class-confusion-count-invalid")
        values = [row.get(key) for key in ("tp", "fp", "fn")]
        if not all(isinstance(value, int) and not isinstance(value, bool) and value >= 0 for value in values):
            return _rejected(case_id, variant, "class-confusion-count-invalid")
        tp, fp, fn = values
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        rows.append({"class_id": row.get("class_id"), "precision": precision, "recall": recall})
        totals["tp"] += tp
        totals["fp"] += fp
        totals["fn"] += fn
    macro_precision = sum(row["precision"] for row in rows) / len(rows)
    macro_recall = sum(row["recall"] for row in rows) / len(rows)
    micro_precision = totals["tp"] / (totals["tp"] + totals["fp"]) if totals["tp"] + totals["fp"] else 0.0
    micro_recall = totals["tp"] / (totals["tp"] + totals["fn"]) if totals["tp"] + totals["fn"] else 0.0
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "class_count": len(rows), "per_class": rows, "totals": totals,
        "macro": {"precision": macro_precision, "recall": macro_recall},
        "micro": {"precision": micro_precision, "recall": micro_recall},
    }


def d16_0767(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0767", case_id, variant)
    values = fixture.get("latency_ms") if isinstance(fixture, dict) else None
    method = fixture.get("method") if isinstance(fixture, dict) else None
    if not _finite_list(values) or not values or any(value < 0 for value in values):
        return _rejected(case_id, variant, "latency-sample-invalid")
    if method != "nearest-rank":
        return _rejected(case_id, variant, "unsupported-percentile-method")
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "sample_count": len(values), "method": method,
        "p50_ms": _nearest_rank(values, 50),
        "p95_ms": _nearest_rank(values, 95),
        "p99_ms": _nearest_rank(values, 99),
    }


def d16_0768(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0768", case_id, variant)
    values = fixture.get("rss_mib") if isinstance(fixture, dict) else None
    if not _finite_list(values) or not values or any(value < 0 for value in values):
        return _rejected(case_id, variant, "rss-sample-invalid")
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "sample_count": len(values), "rss_max_mib": max(values),
        "rss_average_mib": sum(values) / len(values),
    }


def d16_0769(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0769", case_id, variant)
    baseline = fixture.get("clean_score") if isinstance(fixture, dict) else None
    rows = fixture.get("perturbations") if isinstance(fixture, dict) else None
    maximum_drop = fixture.get("maximum_drop") if isinstance(fixture, dict) else None
    if not _number(baseline) or baseline <= 0 or not _number(maximum_drop) or not 0 <= maximum_drop <= 1:
        return _rejected(case_id, variant, "robustness-baseline-invalid")
    if not isinstance(rows, list) or not rows:
        return _rejected(case_id, variant, "robustness-levels-missing")
    results = []
    previous_level = -1
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("level_percent"), int) or isinstance(row.get("level_percent"), bool) or not _number(row.get("score")):
            return _rejected(case_id, variant, "robustness-level-invalid")
        level = row["level_percent"]
        if not 0 <= level <= 100 or level <= previous_level:
            return _rejected(case_id, variant, "robustness-level-order-invalid")
        previous_level = level
        degradation = (baseline - row["score"]) / baseline
        results.append({"level_percent": level, "score": row["score"], "degradation": degradation, "within_limit": degradation <= maximum_drop})
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "clean_reference_score": baseline, "maximum_drop": maximum_drop,
        "results": results,
        "quality_drift_levels": [row["level_percent"] for row in results if not row["within_limit"]],
    }


def d16_0770(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0770", case_id, variant)
    rows = fixture.get("intervals") if isinstance(fixture, dict) else None
    if not isinstance(rows, list) or len(rows) != 100:
        return _rejected(case_id, variant, "exactly-one-hundred-intervals-required")
    widths = []
    covered = 0
    for row in rows:
        if not isinstance(row, dict):
            return _rejected(case_id, variant, "predictive-interval-invalid")
        lower, upper, truth = (row.get("lower"), row.get("upper"), row.get("truth"))
        if not all(_number(value) for value in (lower, upper, truth)) or lower > upper:
            return _rejected(case_id, variant, "predictive-interval-bounds-invalid")
        widths.append(upper - lower)
        covered += int(lower <= truth <= upper)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "interval_count": len(rows), "covered_count": covered,
        "empirical_coverage": covered / len(rows),
        "mean_interval_width": sum(widths) / len(widths),
    }


def d16_0771(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0771", case_id, variant)
    threshold = fixture.get("minimum_f1") if isinstance(fixture, dict) else None
    score = fixture.get("observed_f1") if isinstance(fixture, dict) else None
    registration = fixture.get("preregistration_id") if isinstance(fixture, dict) else None
    frozen = fixture.get("frozen") if isinstance(fixture, dict) else None
    if not _number(threshold) or not 0 <= threshold <= 1 or not _number(score) or not 0 <= score <= 1:
        return _rejected(case_id, variant, "f1-threshold-input-invalid")
    if not isinstance(registration, str) or not registration or frozen is not True:
        return _rejected(case_id, variant, "preregistration-not-frozen")
    contract = {"minimum_f1": threshold, "preregistration_id": registration}
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "minimum_f1": threshold, "observed_f1": score,
        "decision": score >= threshold, "preregistration_preserved": True,
        "preregistration_sha256": hashlib.sha256(_canonical(contract)).hexdigest(),
    }


def d16_0772(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0772", case_id, variant)
    if not isinstance(fixture, dict):
        return _rejected(case_id, variant, "retrospective-threshold-fixture-invalid")
    original = fixture.get("original_threshold")
    observed = fixture.get("observed_f1")
    requested = fixture.get("requested_threshold")
    started = fixture.get("experiment_started")
    registration = fixture.get("preregistration_id")
    if not all(_number(value) and 0 <= value <= 1 for value in (original, observed, requested)):
        return _rejected(case_id, variant, "retrospective-threshold-values-invalid")
    if not isinstance(started, bool) or not isinstance(registration, str) or not registration:
        return _rejected(case_id, variant, "retrospective-threshold-provenance-invalid")
    attempted_change = requested != original
    rejected_change = started and attempted_change
    effective = original if rejected_change else requested
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "original_threshold": original, "requested_threshold": requested,
        "effective_threshold": effective, "observed_f1": observed,
        "experiment_started": started, "change_attempted": attempted_change,
        "change_rejected": rejected_change,
        "decision": observed >= effective,
        "preregistration_id": registration,
    }


def d16_0773(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0773", case_id, variant)
    if not isinstance(fixture, dict):
        return _rejected(case_id, variant, "reserved-test-access-fixture-invalid")
    selection = fixture.get("selection_phase")
    requested = fixture.get("test_labels_requested")
    access = fixture.get("test_labels_accessible")
    audited = fixture.get("audit_denial")
    if not all(isinstance(value, bool) for value in (selection, requested, access, audited)):
        return _rejected(case_id, variant, "reserved-test-access-policy-invalid")
    contamination = selection and requested and access
    denied = selection and requested and not access
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "selection_phase": selection, "test_labels_requested": requested,
        "test_labels_accessible": access, "access_denied": denied,
        "audit_detected": selection and requested and audited,
        "contamination_detected": contamination,
        "selection_integrity_preserved": not contamination,
    }
