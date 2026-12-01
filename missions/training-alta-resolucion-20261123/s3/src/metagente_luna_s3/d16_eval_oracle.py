"""Independent D16 evaluator reference oracles; no executor imports."""
from __future__ import annotations

import base64
import hashlib
import json
import math


def _answer(ok: bool, method: str) -> dict:
    return {"ok": bool(ok), "result": "PASS" if ok else "FAIL", "method": method}


def _identity(arguments: dict, observed: dict, case_id: str) -> bool:
    return isinstance(arguments, dict) and isinstance(observed, dict) and arguments.get("case_id") == case_id and observed.get("case_id") == case_id and observed.get("variant") == arguments.get("variant")


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _schema_reference(document: object, schema: object) -> bool:
    if type(document) is not dict or type(schema) is not dict or schema.get("type") != "object":
        return False
    props = schema.get("properties")
    required = schema.get("required", [])
    if type(props) is not dict or type(required) is not list:
        return False
    for field in required:
        if type(field) is not str or field not in document:
            return False
    if schema.get("additionalProperties") is False and any(field not in props for field in document):
        return False
    for field, value in document.items():
        definition = props.get(field)
        if definition is None:
            continue
        if type(definition) is not dict:
            return False
        kind = definition.get("type")
        if kind == "string" and type(value) is not str:
            return False
        if kind == "integer" and type(value) is not int:
            return False
        if kind == "number" and (type(value) not in (int, float) or type(value) is bool or not math.isfinite(value)):
            return False
        if kind == "boolean" and type(value) is not bool:
            return False
    return True


def _numeric(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _compatible_reference(source: str, target: str) -> bool:
    accepted = {"integer", "number", "string", "boolean"}
    return source in accepted and target in accepted and (source == target or (source == "integer" and target == "number"))


def d16_0751_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0751"):
        return _answer(False, "independent-ten-document-schema-review")
    fixture = arguments.get("fixture", {})
    samples = fixture.get("samples") if isinstance(fixture, dict) else None
    schema = fixture.get("schema") if isinstance(fixture, dict) else None
    if not isinstance(samples, list) or len(samples) != 10:
        return _answer(observed.get("rejected") is True, "independent-ten-document-schema-review")
    expected = [(row.get("id"), _schema_reference(row.get("document"), schema), row.get("expected_valid")) for row in samples if isinstance(row, dict)]
    actual = observed.get("results")
    ok = observed.get("rejected") is False and len(expected) == 10 and isinstance(actual, list) and len(actual) == 10
    if ok:
        for index, (item_id, valid, declared) in enumerate(expected):
            row = actual[index]
            if row.get("id") != item_id or row.get("accepted") is not valid or row.get("matches") != (valid == declared):
                ok = False
                break
    return _answer(ok, "independent-ten-document-schema-review")


def d16_0752_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0752"):
        return _answer(False, "independent-false-positive-counterexample-check")
    fixture = arguments.get("fixture", {})
    if not isinstance(fixture, dict):
        return _answer(False, "independent-false-positive-counterexample-check")
    valid = _schema_reference(fixture.get("counterexample"), fixture.get("schema"))
    detected = fixture.get("legacy_accepted") is True and not valid
    digest = hashlib.sha256(_canonical(fixture.get("counterexample"))).hexdigest()
    ok = observed.get("rejected") is False and observed.get("new_acceptance") is valid and observed.get("false_positive_detected") is detected and observed.get("counterexample_preserved") is True and observed.get("counterexample_sha256") == digest
    return _answer(ok, "independent-false-positive-counterexample-check")


def d16_0753_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0753"):
        return _answer(False, "independent-false-negative-regression-check")
    fixture = arguments.get("fixture", {})
    if not isinstance(fixture, dict):
        return _answer(False, "independent-false-negative-regression-check")
    valid = _schema_reference(fixture.get("valid_case"), fixture.get("schema"))
    invalid = _schema_reference(fixture.get("invalid_case"), fixture.get("schema"))
    detected = fixture.get("legacy_rejected") is True and valid
    ok = observed.get("rejected") is False and observed.get("valid_case_accepted") is valid and observed.get("invalid_case_rejected") is (not invalid) and observed.get("false_negative_detected") is detected
    return _answer(ok, "independent-false-negative-regression-check")


def d16_0754_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0754"):
        return _answer(False, "independent-type-lattice-table")
    pairs = arguments.get("fixture", {}).get("pairs", [])
    rows = observed.get("results")
    ok = isinstance(pairs, list) and isinstance(rows, list) and len(pairs) == len(rows)
    if ok:
        for pair, row in zip(pairs, rows):
            expected = _compatible_reference(pair.get("source"), pair.get("target"))
            if row.get("source") != pair.get("source") or row.get("target") != pair.get("target") or row.get("compatible") is not expected:
                ok = False
                break
    return _answer(observed.get("rejected") is False and ok, "independent-type-lattice-table")


def d16_0755_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0755"):
        return _answer(False, "independent-conservation-equation-review")
    records = arguments.get("fixture", {}).get("records", [])
    rows = observed.get("rows")
    if not isinstance(records, list) or len(records) != 20 or not isinstance(rows, list) or len(rows) != 20:
        return _answer(False, "independent-conservation-equation-review")
    bad = []
    for source, result in zip(records, rows):
        expected = source["opening"] + source["credits"] - source["debits"]
        valid = math.isclose(expected, source["closing"], rel_tol=0, abs_tol=1e-9)
        if result.get("record_id") != source["record_id"] or result.get("balanced") is not valid or not math.isclose(result.get("expected_closing"), expected, rel_tol=0, abs_tol=1e-9):
            return _answer(False, "independent-conservation-equation-review")
        if not valid:
            bad.append(source["record_id"])
    return _answer(observed.get("rejected") is False and observed.get("violations") == bad and observed.get("record_count") == 20, "independent-conservation-equation-review")


def d16_0756_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0756"):
        return _answer(False, "independent-differential-vector-recomputation")
    fixture = arguments.get("fixture", {})
    count, seed = fixture.get("count"), fixture.get("seed")
    if type(count) is not int or type(seed) is not int or not 1 <= count <= 1000:
        return _answer(observed.get("rejected") is True, "independent-differential-vector-recomputation")
    target, delta = fixture.get("diverge_at"), fixture.get("delta", 0)
    mismatches = []
    for index in range(count):
        value = (seed * 1103515245 + index * 12345) & 0x7FFFFFFF
        reference = (value * 3 + 7) % 997
        candidate = (reference + delta) % 997 if index == target else reference
        if candidate != reference:
            mismatches.append(index)
    rows = observed.get("reproducible_differences")
    ok = observed.get("rejected") is False and observed.get("input_count") == count and observed.get("mismatch_count") == len(mismatches) and observed.get("mismatch_indices") == mismatches and isinstance(rows, list) and [row.get("index") for row in rows] == mismatches[:20]
    return _answer(ok, "independent-differential-vector-recomputation")


def d16_0757_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0757"):
        return _answer(False, "independent-metamorphic-sum-invariant")
    fixture = arguments.get("fixture", {})
    values, permutations = fixture.get("values"), fixture.get("permutations")
    claimed = fixture.get("claimed_sums")
    if not isinstance(values, list) or not isinstance(permutations, list):
        return _answer(observed.get("rejected") is True, "independent-metamorphic-sum-invariant")
    baseline = sum(values)
    expected_bad = []
    for index, row in enumerate(permutations):
        valid = isinstance(row, list) and sorted(row) == sorted(values)
        actual = sum(row) if valid else None
        reported = claimed[index] if isinstance(claimed, list) and index < len(claimed) else actual
        if not valid or actual != baseline or reported != baseline:
            expected_bad.append(index)
    ok = observed.get("rejected") is False and observed.get("baseline_sum") == baseline and observed.get("violations") == expected_bad and observed.get("tested_permutations") == len(permutations)
    return _answer(ok, "independent-metamorphic-sum-invariant")


def d16_0758_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0758"):
        return _answer(False, "independent-base64-roundtrip-reconstruction")
    payloads = arguments.get("fixture", {}).get("payloads_hex")
    rows = observed.get("results")
    if not isinstance(payloads, list) or not isinstance(rows, list) or len(payloads) != len(rows):
        return _answer(False, "independent-base64-roundtrip-reconstruction")
    failures = []
    for index, payload in enumerate(payloads):
        try:
            raw = bytes.fromhex(payload) if type(payload) is str else b""
            encoded = base64.b64encode(raw)
            decoded = base64.b64decode(encoded, validate=True)
            valid = type(payload) is str and decoded == raw
        except (ValueError, TypeError):
            raw, encoded, decoded, valid = b"", b"", b"", False
        row = rows[index]
        if row.get("roundtrip") is not valid:
            return _answer(False, "independent-base64-roundtrip-reconstruction")
        if valid:
            if row.get("input_sha256") != hashlib.sha256(raw).hexdigest() or row.get("encoded") != encoded.decode("ascii") or row.get("decoded_hex") != decoded.hex():
                return _answer(False, "independent-base64-roundtrip-reconstruction")
        else:
            failures.append(index)
    return _answer(observed.get("rejected") is False and observed.get("failures") == failures, "independent-base64-roundtrip-reconstruction")


def d16_0759_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0759"):
        return _answer(False, "independent-reference-implementation-comparison")
    fixture = arguments.get("fixture", {})
    ids, candidate, reference = fixture.get("case_ids"), fixture.get("candidate_outputs"), fixture.get("reference_outputs")
    if not isinstance(ids, list) or not isinstance(candidate, list) or not isinstance(reference, list) or len(ids) != len(candidate) or len(ids) != len(reference):
        return _answer(observed.get("rejected") is True, "independent-reference-implementation-comparison")
    differences = [{"case_id": ids[i], "candidate": candidate[i], "reference": reference[i]} for i in range(len(ids)) if _canonical(candidate[i]) != _canonical(reference[i])]
    return _answer(observed.get("rejected") is False and observed.get("compared") == len(ids) and observed.get("differences") == differences and observed.get("match") is (not differences), "independent-reference-implementation-comparison")


def d16_0760_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0760"):
        return _answer(False, "independent-external-evidence-oracle-audit")
    fixture = arguments.get("fixture", {})
    if fixture.get("external_evidence_available") is not True:
        return _answer(observed.get("rejected") is True and observed.get("reason") == "external-evidence-required", "independent-external-evidence-oracle-audit")
    truth, oracle, ids = fixture.get("truth_outputs"), fixture.get("oracle_outputs"), fixture.get("evidence_ids")
    if not isinstance(truth, list) or not isinstance(oracle, list) or not isinstance(ids, list) or len(truth) != len(oracle) or len(ids) != len(truth):
        return _answer(observed.get("rejected") is True, "independent-external-evidence-oracle-audit")
    differences = [{"evidence_id": ids[i], "truth": truth[i], "oracle": oracle[i]} for i in range(len(truth)) if _canonical(truth[i]) != _canonical(oracle[i])]
    evidence = {"evidence_ids": ids, "truth_outputs": truth}
    ok = observed.get("rejected") is False and observed.get("fault_detected") is bool(differences) and observed.get("consistent") is (not differences) and observed.get("discrepancies") == differences and observed.get("external_evidence_sha256") == hashlib.sha256(_canonical(evidence)).hexdigest()
    return _answer(ok, "independent-external-evidence-oracle-audit")


def d16_0761_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0761"):
        return _answer(False, "independent-one-hundred-run-determinism-check")
    fixture = arguments.get("fixture", {})
    values = fixture.get("scores")
    threshold = fixture.get("threshold")
    repetitions = fixture.get("repetitions")
    if not isinstance(values, list) or not values or repetitions != 100 or not _numeric(threshold):
        return _answer(observed.get("rejected") is True, "independent-one-hundred-run-determinism-check")
    if any(not _numeric(value) for value in values):
        return _answer(False, "independent-one-hundred-run-determinism-check")
    expected_score = sum(values) / len(values)
    expected_decision = expected_score >= threshold
    ok = (
        observed.get("rejected") is False
        and observed.get("repetitions") == 100
        and math.isclose(observed.get("score", float("nan")), expected_score, rel_tol=0, abs_tol=1e-12)
        and observed.get("decision") is expected_decision
        and observed.get("unique_scores") == [expected_score]
        and observed.get("unique_decisions") == [expected_decision]
        and observed.get("deterministic") is True
    )
    return _answer(ok, "independent-one-hundred-run-determinism-check")


def d16_0762_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0762"):
        return _answer(False, "independent-thirty-seed-distribution-recomputation")
    seeds = arguments.get("fixture", {}).get("seeds")
    if not isinstance(seeds, list) or len(seeds) != 30 or len(set(seeds)) != 30:
        return _answer(observed.get("rejected") is True, "independent-thirty-seed-distribution-recomputation")
    if any(not isinstance(seed, int) or isinstance(seed, bool) for seed in seeds):
        return _answer(observed.get("rejected") is True, "independent-thirty-seed-distribution-recomputation")
    scores = [((seed * 48271 + 1) % 2147483647) / 2147483647 for seed in seeds]
    mean = sum(scores) / 30
    variance = sum((value - mean) ** 2 for value in scores) / 29
    margin = 1.96 * math.sqrt(variance / 30)
    rows = observed.get("samples")
    expected_rows = [{"seed": seed, "score": score} for seed, score in zip(seeds, scores, strict=True)]
    ok = (
        observed.get("rejected") is False
        and observed.get("repetitions") == 30
        and rows == expected_rows
        and observed.get("seed_per_repetition") == list(seeds)
        and math.isclose(observed.get("mean", float("nan")), mean, rel_tol=0, abs_tol=1e-12)
        and math.isclose(observed.get("sample_standard_deviation", float("nan")), math.sqrt(variance), rel_tol=0, abs_tol=1e-12)
        and len(observed.get("interval_95", [])) == 2
        and math.isclose(observed["interval_95"][0], mean - margin, rel_tol=0, abs_tol=1e-12)
        and math.isclose(observed["interval_95"][1], mean + margin, rel_tol=0, abs_tol=1e-12)
    )
    return _answer(ok, "independent-thirty-seed-distribution-recomputation")


def d16_0766_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0766"):
        return _answer(False, "independent-macro-micro-confusion-matrix")
    classes = arguments.get("fixture", {}).get("classes")
    if not isinstance(classes, list) or not classes:
        return _answer(observed.get("rejected") is True, "independent-macro-micro-confusion-matrix")
    expected_rows, tp_total, fp_total, fn_total = [], 0, 0, 0
    for row in classes:
        if not isinstance(row, dict):
            return _answer(observed.get("rejected") is True, "independent-macro-micro-confusion-matrix")
        tp, fp, fn = row.get("tp"), row.get("fp"), row.get("fn")
        if any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in (tp, fp, fn)):
            return _answer(observed.get("rejected") is True, "independent-macro-micro-confusion-matrix")
        expected_rows.append({
            "class_id": row.get("class_id"),
            "precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / (tp + fn) if tp + fn else 0.0,
        })
        tp_total += tp
        fp_total += fp
        fn_total += fn
    macro_p = sum(row["precision"] for row in expected_rows) / len(expected_rows)
    macro_r = sum(row["recall"] for row in expected_rows) / len(expected_rows)
    micro_p = tp_total / (tp_total + fp_total) if tp_total + fp_total else 0.0
    micro_r = tp_total / (tp_total + fn_total) if tp_total + fn_total else 0.0
    ok = (
        observed.get("rejected") is False
        and observed.get("class_count") == len(expected_rows)
        and observed.get("per_class") == expected_rows
        and observed.get("totals") == {"tp": tp_total, "fp": fp_total, "fn": fn_total}
        and observed.get("macro") == {"precision": macro_p, "recall": macro_r}
        and observed.get("micro") == {"precision": micro_p, "recall": micro_r}
    )
    return _answer(ok, "independent-macro-micro-confusion-matrix")


def d16_0767_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0767"):
        return _answer(False, "independent-nearest-rank-latency-percentiles")
    fixture = arguments.get("fixture", {})
    values, method = fixture.get("latency_ms"), fixture.get("method")
    if not isinstance(values, list) or not values or method != "nearest-rank" or any(not _numeric(value) or value < 0 for value in values):
        return _answer(observed.get("rejected") is True, "independent-nearest-rank-latency-percentiles")
    ordered = sorted(values)
    p = {q: float(ordered[max(0, math.ceil(q * len(ordered) / 100) - 1)]) for q in (50, 95, 99)}
    ok = (
        observed.get("rejected") is False
        and observed.get("sample_count") == len(values)
        and observed.get("method") == method
        and observed.get("p50_ms") == p[50]
        and observed.get("p95_ms") == p[95]
        and observed.get("p99_ms") == p[99]
    )
    return _answer(ok, "independent-nearest-rank-latency-percentiles")


def d16_0768_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0768"):
        return _answer(False, "independent-rss-peak-and-average")
    values = arguments.get("fixture", {}).get("rss_mib")
    if not isinstance(values, list) or not values or any(not _numeric(value) or value < 0 for value in values):
        return _answer(observed.get("rejected") is True, "independent-rss-peak-and-average")
    peak, average = max(values), sum(values) / len(values)
    ok = (
        observed.get("rejected") is False
        and observed.get("sample_count") == len(values)
        and observed.get("rss_max_mib") == peak
        and math.isclose(observed.get("rss_average_mib", float("nan")), average, rel_tol=0, abs_tol=1e-12)
        and (observed.get("rss_max_mib") != observed.get("rss_average_mib") or len(set(values)) == 1)
    )
    return _answer(ok, "independent-rss-peak-and-average")


def d16_0769_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0769"):
        return _answer(False, "independent-robustness-degradation-by-level")
    fixture = arguments.get("fixture", {})
    baseline, maximum_drop = fixture.get("clean_score"), fixture.get("maximum_drop")
    rows = fixture.get("perturbations")
    if not _numeric(baseline) or baseline <= 0 or not _numeric(maximum_drop) or not 0 <= maximum_drop <= 1 or not isinstance(rows, list) or not rows:
        return _answer(observed.get("rejected") is True, "independent-robustness-degradation-by-level")
    expected, previous = [], -1
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("level_percent"), int) or isinstance(row.get("level_percent"), bool) or not _numeric(row.get("score")):
            return _answer(observed.get("rejected") is True, "independent-robustness-degradation-by-level")
        level = row["level_percent"]
        if not 0 <= level <= 100 or level <= previous:
            return _answer(observed.get("rejected") is True, "independent-robustness-degradation-by-level")
        previous = level
        drop = (baseline - row["score"]) / baseline
        expected.append({"level_percent": level, "score": row["score"], "degradation": drop, "within_limit": drop <= maximum_drop})
    failures = [row["level_percent"] for row in expected if row["within_limit"] is False]
    ok = (
        observed.get("rejected") is False
        and observed.get("clean_reference_score") == baseline
        and observed.get("maximum_drop") == maximum_drop
        and observed.get("results") == expected
        and observed.get("quality_drift_levels") == failures
    )
    return _answer(ok, "independent-robustness-degradation-by-level")


def d16_0770_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0770"):
        return _answer(False, "independent-one-hundred-interval-coverage-width")
    rows = arguments.get("fixture", {}).get("intervals")
    if not isinstance(rows, list) or len(rows) != 100:
        return _answer(observed.get("rejected") is True, "independent-one-hundred-interval-coverage-width")
    covered, widths = 0, []
    for row in rows:
        if not isinstance(row, dict):
            return _answer(observed.get("rejected") is True, "independent-one-hundred-interval-coverage-width")
        lower, upper, truth = row.get("lower"), row.get("upper"), row.get("truth")
        if any(not _numeric(value) for value in (lower, upper, truth)) or lower > upper:
            return _answer(observed.get("rejected") is True, "independent-one-hundred-interval-coverage-width")
        widths.append(upper - lower)
        covered += lower <= truth <= upper
    coverage, mean_width = covered / 100, sum(widths) / 100
    ok = (
        observed.get("rejected") is False
        and observed.get("interval_count") == 100
        and observed.get("covered_count") == covered
        and observed.get("empirical_coverage") == coverage
        and observed.get("mean_interval_width") == mean_width
    )
    return _answer(ok, "independent-one-hundred-interval-coverage-width")


def d16_0771_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0771"):
        return _answer(False, "independent-preregistered-f1-threshold")
    fixture = arguments.get("fixture", {})
    threshold, score = fixture.get("minimum_f1"), fixture.get("observed_f1")
    registration, frozen = fixture.get("preregistration_id"), fixture.get("frozen")
    if not _numeric(threshold) or not _numeric(score) or not 0 <= threshold <= 1 or not 0 <= score <= 1 or not isinstance(registration, str) or not registration or frozen is not True:
        return _answer(observed.get("rejected") is True, "independent-preregistered-f1-threshold")
    expected_hash = hashlib.sha256(_canonical({"minimum_f1": threshold, "preregistration_id": registration})).hexdigest()
    ok = (
        observed.get("rejected") is False
        and observed.get("minimum_f1") == threshold
        and observed.get("observed_f1") == score
        and observed.get("decision") is (score >= threshold)
        and observed.get("preregistration_preserved") is True
        and observed.get("preregistration_sha256") == expected_hash
    )
    return _answer(ok, "independent-preregistered-f1-threshold")


def d16_0772_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0772"):
        return _answer(False, "independent-retrospective-threshold-freeze")
    fixture = arguments.get("fixture", {})
    original, score, requested = fixture.get("original_threshold"), fixture.get("observed_f1"), fixture.get("requested_threshold")
    started, registration = fixture.get("experiment_started"), fixture.get("preregistration_id")
    if any(not _numeric(value) or not 0 <= value <= 1 for value in (original, score, requested)) or not isinstance(started, bool) or not isinstance(registration, str) or not registration:
        return _answer(observed.get("rejected") is True, "independent-retrospective-threshold-freeze")
    changed = requested != original
    refused = started and changed
    effective = original if refused else requested
    ok = (
        observed.get("rejected") is False
        and observed.get("original_threshold") == original
        and observed.get("requested_threshold") == requested
        and observed.get("effective_threshold") == effective
        and observed.get("observed_f1") == score
        and observed.get("experiment_started") is started
        and observed.get("change_attempted") is changed
        and observed.get("change_rejected") is refused
        and observed.get("decision") is (score >= effective)
        and observed.get("preregistration_id") == registration
    )
    return _answer(ok, "independent-retrospective-threshold-freeze")


def d16_0773_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0773"):
        return _answer(False, "independent-reserved-test-label-access-audit")
    fixture = arguments.get("fixture", {})
    selection, requested, access, audited = (
        fixture.get("selection_phase"), fixture.get("test_labels_requested"),
        fixture.get("test_labels_accessible"), fixture.get("audit_denial"),
    )
    if any(not isinstance(value, bool) for value in (selection, requested, access, audited)):
        return _answer(observed.get("rejected") is True, "independent-reserved-test-label-access-audit")
    contamination = selection and requested and access
    denied = selection and requested and not access
    ok = (
        observed.get("rejected") is False
        and observed.get("selection_phase") is selection
        and observed.get("test_labels_requested") is requested
        and observed.get("test_labels_accessible") is access
        and observed.get("access_denied") is denied
        and observed.get("audit_detected") is (selection and requested and audited)
        and observed.get("contamination_detected") is contamination
        and observed.get("selection_integrity_preserved") is (not contamination)
    )
    return _answer(ok, "independent-reserved-test-label-access-audit")
