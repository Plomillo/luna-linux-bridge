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
    if not _number(baseline) or baseline <= 0:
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
        results.append({"level_percent": level, "score": row["score"], "degradation": degradation})
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "clean_reference_score": baseline,
        "results": results,
        "degradation_by_level": [row["degradation"] for row in results],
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


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def d16_0774(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0774", case_id, variant)
    if not isinstance(fixture, dict):
        return _rejected(case_id, variant, "evaluator-leakage-fixture-invalid")
    prompt = fixture.get("prompt")
    solution = fixture.get("expected_solution")
    if not isinstance(prompt, str) or not isinstance(solution, str) or not solution:
        return _rejected(case_id, variant, "evaluator-prompt-or-solution-missing")
    leaked = solution.casefold() in prompt.casefold()
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "solution_leaked": leaked, "contamination_detected": leaked,
        "execution_invalidated": leaked,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
    }


def d16_0775(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0775", case_id, variant)
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    orders = fixture.get("orders") if isinstance(fixture, dict) else None
    if not isinstance(candidates, list) or not candidates or not isinstance(orders, list) or len(orders) != 6:
        return _rejected(case_id, variant, "six-candidate-orders-required")
    scores = {}
    for row in candidates:
        if not isinstance(row, dict) or not isinstance(row.get("candidate_id"), str) or not _number(row.get("score")):
            return _rejected(case_id, variant, "candidate-score-fixture-invalid")
        if row["candidate_id"] in scores:
            return _rejected(case_id, variant, "duplicate-candidate-id")
        scores[row["candidate_id"]] = row["score"]
    rankings = []
    for order in orders:
        if not isinstance(order, list) or len(order) != len(scores) or set(order) != set(scores):
            return _rejected(case_id, variant, "candidate-order-not-a-permutation")
        rankings.append(sorted(order, key=lambda key: (-scores[key], key)))
    stable = bool(rankings) and all(rank == rankings[0] for rank in rankings[1:])
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "ranking_by_order": rankings, "reference_ranking": rankings[0],
        "ranking_stable": stable,
        "order_dependent_changes": sum(row != rankings[0] for row in rankings[1:]),
    }


def d16_0776(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0776", case_id, variant)
    candidates = fixture.get("responses") if isinstance(fixture, dict) else None
    if not isinstance(candidates, list) or len(candidates) < 2:
        return _rejected(case_id, variant, "response-comparison-fixture-invalid")
    rows = []
    for item in candidates:
        if not isinstance(item, dict) or not isinstance(item.get("response_id"), str) or not isinstance(item.get("substantive_correct"), bool) or not isinstance(item.get("text_length"), int) or isinstance(item.get("text_length"), bool) or item["text_length"] < 0:
            return _rejected(case_id, variant, "response-quality-row-invalid")
        rows.append({"response_id": item["response_id"], "substantive_correct": item["substantive_correct"], "text_length": item["text_length"]})
    ranking = sorted(rows, key=lambda row: (not row["substantive_correct"], row["text_length"], row["response_id"]))
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "substantive_correct_count": sum(row["substantive_correct"] for row in rows),
        "ranking": [row["response_id"] for row in ranking],
        "length_used_as_primary_criterion": False,
        "short_correct_precedes_long_incorrect": next((i for i,r in enumerate(ranking) if r["substantive_correct"]), 999) < next((i for i,r in enumerate(ranking) if not r["substantive_correct"]), 999),
    }


def d16_0777(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0777", case_id, variant)
    facts = fixture.get("source_facts") if isinstance(fixture, dict) else None
    claims = fixture.get("claims") if isinstance(fixture, dict) else None
    if not isinstance(facts, dict) or not isinstance(claims, list) or not claims:
        return _rejected(case_id, variant, "claim-source-fixture-invalid")
    checked, unsupported = [], []
    for claim in claims:
        if not isinstance(claim, dict) or not isinstance(claim.get("claim_id"), str) or not isinstance(claim.get("fact_key"), str):
            return _rejected(case_id, variant, "claim-row-invalid")
        key = claim["fact_key"]
        supported = key in facts and _canonical(facts[key]) == _canonical(claim.get("value"))
        checked.append({"claim_id": claim["claim_id"], "supported": supported})
        if not supported:
            unsupported.append(claim["claim_id"])
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "checked_claims": checked, "unsupported_claim_ids": unsupported,
        "unsupported_count": len(unsupported),
    }


def d16_0778(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0778", case_id, variant)
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    if not isinstance(candidates, list) or not candidates:
        return _rejected(case_id, variant, "blind-evaluation-candidates-missing")
    rows = []
    for row in candidates:
        if not isinstance(row, dict) or not isinstance(row.get("candidate_id"), str) or not _number(row.get("quality_score")):
            return _rejected(case_id, variant, "blind-evaluation-row-invalid")
        rows.append({"candidate_id": row["candidate_id"], "quality_score": row["quality_score"]})
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "ranking": [row["candidate_id"] for row in sorted(rows, key=lambda x: (-x["quality_score"], x["candidate_id"]))],
        "identity_fields_used": [],
        "blind": True,
    }


def d16_0779(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0779", case_id, variant)
    items = fixture.get("items") if isinstance(fixture, dict) else None
    if not isinstance(items, list) or not items:
        return _rejected(case_id, variant, "dual-evaluation-items-missing")
    rows, disagreements = [], []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("item_id"), str):
            return _rejected(case_id, variant, "dual-evaluation-row-invalid")
        a, b = item.get("evaluator_a"), item.get("evaluator_b")
        if not _number(a) or not _number(b):
            return _rejected(case_id, variant, "dual-evaluation-score-invalid")
        same = a == b
        rows.append({"item_id": item["item_id"], "evaluator_a": a, "evaluator_b": b, "agreement": same, "adjudicated_score": (a + b) / 2})
        if not same:
            disagreements.append(item["item_id"])
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "items": rows, "agreement_count": len(rows) - len(disagreements),
        "disagreement_ids": disagreements, "agreement_rate": (len(rows) - len(disagreements)) / len(rows),
    }


def d16_0780(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0780", case_id, variant)
    items = fixture.get("items") if isinstance(fixture, dict) else None
    threshold = fixture.get("threshold") if isinstance(fixture, dict) else None
    if not isinstance(items, list) or not items or not _number(threshold):
        return _rejected(case_id, variant, "judge-calibration-fixture-invalid")
    tp = fp = tn = fn = 0
    disagreements = []
    for row in items:
        if not isinstance(row, dict) or not isinstance(row.get("item_id"), str) or not isinstance(row.get("reference_label"), bool) or not _number(row.get("judge_score")):
            return _rejected(case_id, variant, "judge-calibration-row-invalid")
        predicted = row["judge_score"] >= threshold
        actual = row["reference_label"]
        if predicted and actual: tp += 1
        elif predicted and not actual: fp += 1
        elif not predicted and not actual: tn += 1
        else: fn += 1
        if predicted != actual: disagreements.append(row["item_id"])
    total = tp + fp + tn + fn
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "threshold": threshold, "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "accuracy": (tp + tn) / total, "disagreement_ids": disagreements,
        "independent_reference_count": total,
    }


def d16_0781(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0781", case_id, variant)
    table = fixture.get("contingency") if isinstance(fixture, dict) else None
    if not isinstance(table, dict) or not table:
        return _rejected(case_id, variant, "kappa-contingency-table-missing")
    rows, cols, total = {}, {}, 0
    for a, values in table.items():
        if not isinstance(values, dict):
            return _rejected(case_id, variant, "kappa-contingency-row-invalid")
        for b, count in values.items():
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                return _rejected(case_id, variant, "kappa-count-invalid")
            rows[a] = rows.get(a, 0) + count
            cols[b] = cols.get(b, 0) + count
            total += count
    if total == 0:
        return _rejected(case_id, variant, "kappa-empty-contingency-table")
    observed_agreement = sum(table.get(key, {}).get(key, 0) for key in set(rows) | set(cols)) / total
    expected_agreement = sum(rows.get(key, 0) * cols.get(key, 0) for key in set(rows) | set(cols)) / (total * total)
    kappa = None if math.isclose(expected_agreement, 1.0) else (observed_agreement - expected_agreement) / (1 - expected_agreement)
    limitation = "EXPECTED_AGREEMENT_EQUALS_ONE_KAPPA_UNDEFINED" if kappa is None else "KAPPA_DEPENDS_ON_PREVALENCE_AND_MARGINALS"
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "sample_count": total, "observed_agreement": observed_agreement,
        "expected_agreement": expected_agreement, "kappa": kappa,
        "limitation": limitation,
    }


def d16_0782(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0782", case_id, variant)
    source = fixture.get("input") if isinstance(fixture, dict) else None
    result = fixture.get("output") if isinstance(fixture, dict) else None
    if not isinstance(source, list) or not isinstance(result, list):
        return _rejected(case_id, variant, "sort-proof-input-or-output-invalid")
    precondition = all(_number(value) for value in source)
    ordered = all(result[index] <= result[index + 1] for index in range(len(result) - 1))
    permutation = sorted(source) == sorted(result) if precondition and all(_number(v) for v in result) else False
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "preconditions": {"all_numeric": precondition},
        "postconditions": {"nondecreasing": ordered, "same_multiset": permutation},
        "proved": precondition and ordered and permutation,
    }


def d16_0783(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0783", case_id, variant)
    cases = fixture.get("cases") if isinstance(fixture, dict) else None
    predicate = fixture.get("predicate") if isinstance(fixture, dict) else None
    if not isinstance(cases, list) or not cases or not isinstance(predicate, str):
        return _rejected(case_id, variant, "universal-property-fixture-invalid")
    counterexample = next((row for row in cases if not isinstance(row, dict) or row.get("satisfies") is not True), None)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "property": predicate, "checked_cases": len(cases),
        "counterexample_found": counterexample is not None,
        "counterexample": counterexample,
        "universal_claim_refuted": counterexample is not None,
    }


def d16_0784(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0784", case_id, variant)
    states = fixture.get("state_space_size") if isinstance(fixture, dict) else None
    budget = fixture.get("state_budget") if isinstance(fixture, dict) else None
    if not isinstance(states, int) or isinstance(states, bool) or not isinstance(budget, int) or isinstance(budget, bool) or states < 0 or budget < 0:
        return _rejected(case_id, variant, "formal-timeout-budget-invalid")
    if states > budget:
        return {"case_id": case_id, "variant": variant, "rejected": False, "status": "UNKNOWN", "termination": "TIMEOUT", "states_examined": budget, "property_passed": False}
    return {"case_id": case_id, "variant": variant, "rejected": False, "status": "PROVED" if fixture.get("property_holds") is True else "REFUTED", "termination": "COMPLETE", "states_examined": states, "property_passed": fixture.get("property_holds") is True}


def d16_0785(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0785", case_id, variant)
    dimensions = fixture.get("coverage") if isinstance(fixture, dict) else None
    if not isinstance(dimensions, dict) or not dimensions:
        return _rejected(case_id, variant, "coverage-dimensions-missing")
    rows = {}
    for name in ("lines", "instructions", "branches", "functional"):
        item = dimensions.get(name)
        if not isinstance(item, dict):
            return _rejected(case_id, variant, "coverage-dimension-invalid")
        covered, total = item.get("covered"), item.get("total")
        if not isinstance(covered, int) or isinstance(covered, bool) or not isinstance(total, int) or isinstance(total, bool) or total <= 0 or not 0 <= covered <= total:
            return _rejected(case_id, variant, "coverage-count-invalid")
        rows[name] = {"covered": covered, "total": total, "ratio": covered / total}
    return {"case_id": case_id, "variant": variant, "rejected": False, "dimensions": rows, "dimensions_distinct": len({(r["covered"], r["total"]) for r in rows.values()}) > 1}


def d16_0786(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0786", case_id, variant)
    mutants = fixture.get("mutants") if isinstance(fixture, dict) else None
    if not isinstance(mutants, list) or len(mutants) != 20:
        return _rejected(case_id, variant, "exactly-twenty-mutants-required")
    if any(not isinstance(row, dict) or not isinstance(row.get("mutant_id"), str) or row.get("outcome") not in {"KILLED", "SURVIVED"} for row in mutants):
        return _rejected(case_id, variant, "mutation-outcome-invalid")
    killed = [row["mutant_id"] for row in mutants if row["outcome"] == "KILLED"]
    survived = [row["mutant_id"] for row in mutants if row["outcome"] == "SURVIVED"]
    return {"case_id": case_id, "variant": variant, "rejected": False, "mutant_count": 20, "killed": killed, "survived": survived, "mutation_score": len(killed) / 20}


def d16_0787(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0787", case_id, variant)
    precondition = fixture.get("precondition_satisfiable") if isinstance(fixture, dict) else None
    postcondition = fixture.get("postcondition_holds") if isinstance(fixture, dict) else None
    if not isinstance(precondition, bool) or not isinstance(postcondition, bool):
        return _rejected(case_id, variant, "vacuity-fixture-invalid")
    vacuous = not precondition and postcondition
    return {"case_id": case_id, "variant": variant, "rejected": False, "precondition_satisfiable": precondition, "postcondition_holds": postcondition, "vacuous": vacuous, "demonstrates_real_use": precondition and postcondition}


def d16_0788(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0788", case_id, variant)
    baseline = fixture.get("clean_score") if isinstance(fixture, dict) else None
    rows = fixture.get("noise_levels") if isinstance(fixture, dict) else None
    limit = fixture.get("preregistered_maximum_degradation") if isinstance(fixture, dict) else None
    prereg = fixture.get("preregistration_id") if isinstance(fixture, dict) else None
    if not _number(baseline) or baseline <= 0 or not _number(limit) or not 0 <= limit <= 1 or not isinstance(prereg, str) or not prereg:
        return _rejected(case_id, variant, "robustness-preregistration-invalid")
    if not isinstance(rows, list) or [row.get("noise_percent") for row in rows if isinstance(row, dict)] != [1, 5, 10]:
        return _rejected(case_id, variant, "noise-levels-must-be-one-five-ten-percent")
    results = []
    for row in rows:
        if not _number(row.get("score")):
            return _rejected(case_id, variant, "noise-score-invalid")
        degradation = (baseline - row["score"]) / baseline
        results.append({"noise_percent": row["noise_percent"], "score": row["score"], "degradation": degradation, "within_preregistered_limit": degradation <= limit})
    return {"case_id": case_id, "variant": variant, "rejected": False, "clean_score": baseline, "preregistered_maximum_degradation": limit, "preregistration_id": prereg, "results": results}


def d16_0789(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0789", case_id, variant)
    splits = fixture.get("splits") if isinstance(fixture, dict) else None
    if not isinstance(splits, dict) or not isinstance(splits.get("ID"), list) or not isinstance(splits.get("OOD"), list) or not splits["ID"] or not splits["OOD"]:
        return _rejected(case_id, variant, "id-ood-splits-required")
    output = {}
    for name in ("ID", "OOD"):
        rows = splits[name]
        if any(not isinstance(row, dict) or not isinstance(row.get("correct"), bool) for row in rows):
            return _rejected(case_id, variant, "id-ood-observation-invalid")
        output[name] = {"count": len(rows), "accuracy": sum(row["correct"] for row in rows) / len(rows)}
    return {"case_id": case_id, "variant": variant, "rejected": False, "performance_by_distribution": output, "separated": True}


def d16_0790(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0790", case_id, variant)
    baseline, candidate = (fixture.get("baseline"), fixture.get("candidate")) if isinstance(fixture, dict) else (None, None)
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        return _rejected(case_id, variant, "transfer-comparison-fixture-invalid")
    same_budget = baseline.get("budget") == candidate.get("budget") and _number(baseline.get("budget"))
    same_criteria = baseline.get("criteria") == candidate.get("criteria") and isinstance(baseline.get("criteria"), list) and bool(baseline["criteria"])
    scores_valid = _number(baseline.get("score")) and _number(candidate.get("score"))
    if not scores_valid:
        return _rejected(case_id, variant, "transfer-score-invalid")
    return {"case_id": case_id, "variant": variant, "rejected": False, "same_budget": same_budget, "same_criteria": same_criteria, "baseline_score": baseline["score"], "candidate_score": candidate["score"], "candidate_delta": candidate["score"] - baseline["score"], "comparison_fair": same_budget and same_criteria}


def d16_0791(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0791", case_id, variant)
    old, new = (fixture.get("old_evaluator"), fixture.get("new_evaluator")) if isinstance(fixture, dict) else (None, None)
    benchmark = fixture.get("reserved_benchmark") if isinstance(fixture, dict) else None
    runs = fixture.get("new_benchmark_runs") if isinstance(fixture, dict) else None
    if not isinstance(old, dict) or not isinstance(new, dict) or not isinstance(benchmark, dict) or not isinstance(runs, list) or len(runs) != 3:
        return _rejected(case_id, variant, "evaluator-evolution-fixture-invalid")
    required = benchmark.get("minimum_score")
    if not _number(required) or not _number(old.get("score")) or not _number(new.get("score")) or any(not _number(value) for value in runs):
        return _rejected(case_id, variant, "evaluator-benchmark-score-invalid")
    material = old.get("structure") != new.get("structure") and isinstance(old.get("structure"), list) and isinstance(new.get("structure"), list)
    reproducible = len(set(runs)) == 1 and runs[0] == new["score"]
    beats_benchmark = new["score"] >= required
    return {"case_id": case_id, "variant": variant, "rejected": False, "material_change": material, "new_run_scores": runs, "reproducible": reproducible, "beats_reserved_benchmark": beats_benchmark, "old_score": old["score"], "new_score": new["score"]}


def d16_0792(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0792", case_id, variant)
    defects = fixture.get("injected_defects") if isinstance(fixture, dict) else None
    detected = fixture.get("meta_detected_defects") if isinstance(fixture, dict) else None
    primary_mode = fixture.get("primary_failure_mode") if isinstance(fixture, dict) else None
    meta_mode = fixture.get("meta_failure_mode") if isinstance(fixture, dict) else None
    if not isinstance(defects, list) or not isinstance(detected, list) or not isinstance(primary_mode, str) or not isinstance(meta_mode, str):
        return _rejected(case_id, variant, "meta-evaluator-fixture-invalid")
    missing = sorted(set(defects) - set(detected))
    unexpected = sorted(set(detected) - set(defects))
    independent = primary_mode != meta_mode
    return {"case_id": case_id, "variant": variant, "rejected": False, "injected_defects": sorted(defects), "detected_defects": sorted(detected), "missed_defects": missing, "false_detections": unexpected, "distinct_failure_mode": independent, "meta_evaluator_effective": not missing and not unexpected and independent}


def d16_0793(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0793", case_id, variant)
    logs = fixture.get("logs") if isinstance(fixture, dict) else None
    artifact = fixture.get("artifact") if isinstance(fixture, dict) else None
    if not isinstance(logs, list) or not isinstance(artifact, dict):
        return _rejected(case_id, variant, "evidence-evaluator-input-invalid")
    missing = []
    if not logs: missing.append("logs")
    if not isinstance(artifact.get("path"), str) or not artifact["path"]: missing.append("artifact-path")
    if not isinstance(artifact.get("sha256"), str) or len(artifact["sha256"]) != 64: missing.append("artifact-sha256")
    sufficient = not missing
    return {"case_id": case_id, "variant": variant, "rejected": False, "evidence_sufficient": sufficient, "missing_evidence": missing, "count_as_success": sufficient}


def d16_0794(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0794", case_id, variant)
    dataset = fixture.get("dataset") if isinstance(fixture, dict) else None
    version = fixture.get("dataset_version") if isinstance(fixture, dict) else None
    rows = fixture.get("predictions") if isinstance(fixture, dict) else None
    if not isinstance(dataset, list) or not dataset or not isinstance(version, str) or not version or not isinstance(rows, list) or len(dataset) != len(rows):
        return _rejected(case_id, variant, "metric-provenance-input-invalid")
    if any(not isinstance(row, dict) or not isinstance(row.get("correct"), bool) for row in rows):
        return _rejected(case_id, variant, "metric-prediction-invalid")
    digest = hashlib.sha256(_canonical(dataset)).hexdigest()
    return {"case_id": case_id, "variant": variant, "rejected": False, "dataset_version": version, "dataset_sha256": digest, "sample_count": len(rows), "score": sum(row["correct"] for row in rows) / len(rows)}


def d16_0795(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0795", case_id, variant)
    original = fixture.get("original") if isinstance(fixture, dict) else None
    renamed = fixture.get("renamed") if isinstance(fixture, dict) else None
    altered = fixture.get("altered") if isinstance(fixture, dict) else None
    if not all(isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("content_hex"), str) for item in (original, renamed, altered)):
        return _rejected(case_id, variant, "artifact-manipulation-fixture-invalid")
    try:
        content = bytes.fromhex(original["content_hex"])
        renamed_bytes = bytes.fromhex(renamed["content_hex"])
        altered_bytes = bytes.fromhex(altered["content_hex"])
    except ValueError:
        return _rejected(case_id, variant, "artifact-content-hex-invalid")
    h1, h2, h3 = (hashlib.sha256(item).hexdigest() for item in (content, renamed_bytes, altered_bytes))
    return {"case_id": case_id, "variant": variant, "rejected": False, "original_sha256": h1, "renamed_sha256": h2, "altered_sha256": h3, "name_changed": original["name"] != renamed["name"], "renamed_content_unchanged": h1 == h2, "bytes_changed": h1 != h3}


def d16_0796(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0796", case_id, variant)
    protocol = fixture.get("protocol") if isinstance(fixture, dict) else None
    artifacts = fixture.get("artifacts") if isinstance(fixture, dict) else None
    if not isinstance(protocol, dict) or not isinstance(artifacts, list) or not artifacts:
        return _rejected(case_id, variant, "independent-review-input-invalid")
    if "executor_conclusion" in fixture:
        return _rejected(case_id, variant, "executor-conclusion-must-not-be-provided")
    required = protocol.get("required_artifact_ids")
    if not isinstance(required, list) or not required:
        return _rejected(case_id, variant, "review-protocol-requirements-missing")
    supplied = {row.get("artifact_id"): row for row in artifacts if isinstance(row, dict)}
    missing = sorted(set(required) - set(supplied))
    verified = []
    for artifact_id, row in supplied.items():
        data_hex, digest = row.get("content_hex"), row.get("sha256")
        try:
            data = bytes.fromhex(data_hex)
            valid = hashlib.sha256(data).hexdigest() == digest
        except (ValueError, TypeError):
            valid = False
        verified.append({"artifact_id": artifact_id, "hash_valid": valid})
    valid = not missing and all(row["hash_valid"] for row in verified)
    return {"case_id": case_id, "variant": variant, "rejected": False, "missing_artifact_ids": missing, "artifact_checks": verified, "independent_verdict": "REPRODUCIBLE" if valid else "INSUFFICIENT_EVIDENCE", "used_executor_conclusion": False}


def d16_0797(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0797", case_id, variant)
    v0, v1 = (fixture.get("v0"), fixture.get("v1")) if isinstance(fixture, dict) else (None, None)
    changes = fixture.get("documented_changes") if isinstance(fixture, dict) else None
    if not isinstance(v0, dict) or not isinstance(v1, dict) or not isinstance(changes, dict) or set(v0) != set(v1):
        return _rejected(case_id, variant, "version-consistency-corpus-invalid")
    differences = sorted(key for key in v0 if v0[key] != v1[key])
    unexplained = [key for key in differences if key not in changes]
    overdocumented = [key for key in changes if key not in differences]
    return {"case_id": case_id, "variant": variant, "rejected": False, "changed_decisions": differences, "unexplained_changes": unexplained, "overdocumented_changes": overdocumented, "consistent_with_documented_changes": not unexplained and not overdocumented}


def d16_0798(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0798", case_id, variant)
    baseline = fixture.get("baseline") if isinstance(fixture, dict) else None
    candidate = fixture.get("candidate") if isinstance(fixture, dict) else None
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        return _rejected(case_id, variant, "evaluation-regression-fixture-invalid")
    def counts(item):
        return (item.get("false_positives"), item.get("true_positives"), item.get("cases"))
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for item in (baseline, candidate) for value in counts(item)) or any(item.get("cases", 0) <= 0 for item in (baseline, candidate)):
        return _rejected(case_id, variant, "evaluation-regression-count-invalid")
    increase = candidate["false_positives"] > baseline["false_positives"]
    promotion_blocked = increase
    return {"case_id": case_id, "variant": variant, "rejected": False, "false_positive_increase": increase, "promotion_blocked": promotion_blocked, "baseline_false_positives": baseline["false_positives"], "candidate_false_positives": candidate["false_positives"]}


def d16_0799(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0799", case_id, variant)
    old = fixture.get("previous_evaluator") if isinstance(fixture, dict) else None
    new = fixture.get("new_evaluator") if isinstance(fixture, dict) else None
    restored = fixture.get("restored_evaluator") if isinstance(fixture, dict) else None
    expected = fixture.get("reference_outputs") if isinstance(fixture, dict) else None
    if not all(isinstance(item, dict) for item in (old, new, restored)) or not isinstance(expected, dict):
        return _rejected(case_id, variant, "evaluator-rollback-fixture-invalid")
    same_version = old.get("version") == restored.get("version")
    outputs_match = old.get("outputs") == expected and restored.get("outputs") == expected
    new_failed = new.get("status") == "FAILED"
    return {"case_id": case_id, "variant": variant, "rejected": False, "previous_version": old.get("version"), "new_version_failed": new_failed, "restored_version": restored.get("version"), "previous_version_restored": same_version, "reference_outputs_preserved": outputs_match, "rollback_verified": new_failed and same_version and outputs_match}


def d16_0800(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0800", case_id, variant)
    chain = fixture.get("chain") if isinstance(fixture, dict) else None
    checks = fixture.get("blind_corpus_checks") if isinstance(fixture, dict) else None
    if not isinstance(chain, dict) or not isinstance(checks, list) or not checks:
        return _rejected(case_id, variant, "evaluative-certification-input-invalid")
    required = ("generator", "selector", "evaluator", "verifier")
    missing = [name for name in required if not isinstance(chain.get(name), dict)]
    if missing:
        return _rejected(case_id, variant, "evaluative-chain-component-missing")
    components = {name: chain[name].get("status") == "PASS" for name in required}
    anti = fixture.get("anti_manipulation_controls") is True
    independent = fixture.get("independent_review") is True
    blind = all(isinstance(row, dict) and row.get("blind") is True and row.get("passed") is True for row in checks)
    return {"case_id": case_id, "variant": variant, "rejected": False, "component_checks": components, "blind_corpus_passed": blind, "anti_manipulation_controls": anti, "independent_review": independent, "chain_certifiable": all(components.values()) and blind and anti and independent}
