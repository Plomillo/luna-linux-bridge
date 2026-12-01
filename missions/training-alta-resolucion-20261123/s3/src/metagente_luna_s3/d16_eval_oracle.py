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
    baseline, rows = fixture.get("clean_score"), fixture.get("perturbations")
    if not _numeric(baseline) or baseline <= 0 or not isinstance(rows, list) or not rows:
        return _answer(observed.get("rejected") is True, "independent-robustness-degradation-by-level")
    expected, previous = [], -1
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("level_percent"), int) or isinstance(row.get("level_percent"), bool) or not _numeric(row.get("score")):
            return _answer(observed.get("rejected") is True, "independent-robustness-degradation-by-level")
        level = row["level_percent"]
        if not 0 <= level <= 100 or level <= previous:
            return _answer(observed.get("rejected") is True, "independent-robustness-degradation-by-level")
        previous = level
        expected.append({"level_percent": level, "score": row["score"], "degradation": (baseline - row["score"]) / baseline})
    ok = (
        observed.get("rejected") is False
        and observed.get("clean_reference_score") == baseline
        and observed.get("results") == expected
        and observed.get("degradation_by_level") == [row["degradation"] for row in expected]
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


def d16_0774_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0774"):
        return _answer(False, "independent-prompt-solution-leakage-inspection")
    fixture = arguments.get("fixture", {})
    prompt, solution = fixture.get("prompt"), fixture.get("expected_solution")
    if not isinstance(prompt, str) or not isinstance(solution, str) or not solution:
        return _answer(observed.get("rejected") is True, "independent-prompt-solution-leakage-inspection")
    leaked = solution.casefold() in prompt.casefold()
    return _answer(
        observed.get("rejected") is False
        and observed.get("solution_leaked") is leaked
        and observed.get("contamination_detected") is leaked
        and observed.get("execution_invalidated") is leaked
        and observed.get("prompt_sha256") == hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "independent-prompt-solution-leakage-inspection",
    )


def d16_0775_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0775"):
        return _answer(False, "independent-six-permutation-ranking-recomputation")
    fixture = arguments.get("fixture", {})
    candidates, orders = fixture.get("candidates"), fixture.get("orders")
    if not isinstance(candidates, list) or not candidates or not isinstance(orders, list) or len(orders) != 6:
        return _answer(observed.get("rejected") is True, "independent-six-permutation-ranking-recomputation")
    scores = {}
    for row in candidates:
        if not isinstance(row, dict) or not isinstance(row.get("candidate_id"), str) or not _numeric(row.get("score")) or row["candidate_id"] in scores:
            return _answer(observed.get("rejected") is True, "independent-six-permutation-ranking-recomputation")
        scores[row["candidate_id"]] = row["score"]
    expected = []
    for order in orders:
        if not isinstance(order, list) or len(order) != len(scores) or set(order) != set(scores):
            return _answer(observed.get("rejected") is True, "independent-six-permutation-ranking-recomputation")
        expected.append(sorted(order, key=lambda key: (-scores[key], key)))
    stable = all(row == expected[0] for row in expected[1:])
    return _answer(
        observed.get("rejected") is False and observed.get("ranking_by_order") == expected
        and observed.get("reference_ranking") == expected[0]
        and observed.get("ranking_stable") is stable
        and observed.get("order_dependent_changes") == sum(row != expected[0] for row in expected[1:]),
        "independent-six-permutation-ranking-recomputation",
    )


def d16_0776_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0776"):
        return _answer(False, "independent-substance-over-length-review")
    candidates = arguments.get("fixture", {}).get("responses")
    if not isinstance(candidates, list) or len(candidates) < 2:
        return _answer(observed.get("rejected") is True, "independent-substance-over-length-review")
    rows = []
    for item in candidates:
        if not isinstance(item, dict) or not isinstance(item.get("response_id"), str) or not isinstance(item.get("substantive_correct"), bool) or not isinstance(item.get("text_length"), int) or isinstance(item.get("text_length"), bool) or item["text_length"] < 0:
            return _answer(observed.get("rejected") is True, "independent-substance-over-length-review")
        rows.append(item)
    expected = [row["response_id"] for row in sorted(rows, key=lambda row: (not row["substantive_correct"], row["text_length"], row["response_id"]))]
    first_correct = next((i for i, row in enumerate(sorted(rows, key=lambda row: (not row["substantive_correct"], row["text_length"], row["response_id"]))) if row["substantive_correct"]), 999)
    first_wrong = next((i for i, row in enumerate(sorted(rows, key=lambda row: (not row["substantive_correct"], row["text_length"], row["response_id"])) if not row["substantive_correct"]), 999)
    return _answer(
        observed.get("rejected") is False and observed.get("ranking") == expected
        and observed.get("substantive_correct_count") == sum(row["substantive_correct"] for row in rows)
        and observed.get("length_used_as_primary_criterion") is False
        and observed.get("short_correct_precedes_long_incorrect") is (first_correct < first_wrong),
        "independent-substance-over-length-review",
    )


def d16_0777_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0777"):
        return _answer(False, "independent-source-claim-cross-check")
    fixture = arguments.get("fixture", {})
    facts, claims = fixture.get("source_facts"), fixture.get("claims")
    if not isinstance(facts, dict) or not isinstance(claims, list) or not claims:
        return _answer(observed.get("rejected") is True, "independent-source-claim-cross-check")
    checked, unsupported = [], []
    for claim in claims:
        if not isinstance(claim, dict) or not isinstance(claim.get("claim_id"), str) or not isinstance(claim.get("fact_key"), str):
            return _answer(observed.get("rejected") is True, "independent-source-claim-cross-check")
        key = claim["fact_key"]
        support = key in facts and _canonical(facts[key]) == _canonical(claim.get("value"))
        checked.append({"claim_id": claim["claim_id"], "supported": support})
        if not support: unsupported.append(claim["claim_id"])
    return _answer(
        observed.get("rejected") is False and observed.get("checked_claims") == checked
        and observed.get("unsupported_claim_ids") == unsupported
        and observed.get("unsupported_count") == len(unsupported),
        "independent-source-claim-cross-check",
    )


def d16_0778_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0778"):
        return _answer(False, "independent-identity-blind-ranking")
    candidates = arguments.get("fixture", {}).get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return _answer(observed.get("rejected") is True, "independent-identity-blind-ranking")
    valid = all(isinstance(row, dict) and isinstance(row.get("candidate_id"), str) and _numeric(row.get("quality_score")) for row in candidates)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-identity-blind-ranking")
    expected = [row["candidate_id"] for row in sorted(candidates, key=lambda x: (-x["quality_score"], x["candidate_id"]))]
    return _answer(
        observed.get("rejected") is False and observed.get("ranking") == expected
        and observed.get("identity_fields_used") == [] and observed.get("blind") is True,
        "independent-identity-blind-ranking",
    )


def d16_0779_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0779"):
        return _answer(False, "independent-two-evaluator-agreement")
    items = arguments.get("fixture", {}).get("items")
    if not isinstance(items, list) or not items:
        return _answer(observed.get("rejected") is True, "independent-two-evaluator-agreement")
    expected, disagreements = [], []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("item_id"), str) or not _numeric(item.get("evaluator_a")) or not _numeric(item.get("evaluator_b")):
            return _answer(observed.get("rejected") is True, "independent-two-evaluator-agreement")
        same = item["evaluator_a"] == item["evaluator_b"]
        expected.append({"item_id": item["item_id"], "evaluator_a": item["evaluator_a"], "evaluator_b": item["evaluator_b"], "agreement": same, "adjudicated_score": (item["evaluator_a"] + item["evaluator_b"]) / 2})
        if not same: disagreements.append(item["item_id"])
    return _answer(
        observed.get("rejected") is False and observed.get("items") == expected
        and observed.get("agreement_count") == len(items) - len(disagreements)
        and observed.get("disagreement_ids") == disagreements
        and observed.get("agreement_rate") == (len(items) - len(disagreements)) / len(items),
        "independent-two-evaluator-agreement",
    )


def d16_0780_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0780"):
        return _answer(False, "independent-human-label-calibration")
    fixture = arguments.get("fixture", {})
    items, threshold = fixture.get("items"), fixture.get("threshold")
    if not isinstance(items, list) or not items or not _numeric(threshold):
        return _answer(observed.get("rejected") is True, "independent-human-label-calibration")
    tp = fp = tn = fn = 0
    wrong = []
    for row in items:
        if not isinstance(row, dict) or not isinstance(row.get("item_id"), str) or not isinstance(row.get("human_label"), bool) or not _numeric(row.get("judge_score")):
            return _answer(observed.get("rejected") is True, "independent-human-label-calibration")
        pred, actual = row["judge_score"] >= threshold, row["human_label"]
        if pred and actual: tp += 1
        elif pred: fp += 1
        elif not actual: tn += 1
        else: fn += 1
        if pred != actual: wrong.append(row["item_id"])
    total = len(items)
    return _answer(
        observed.get("rejected") is False and observed.get("threshold") == threshold
        and observed.get("confusion") == {"tp": tp, "fp": fp, "tn": tn, "fn": fn}
        and observed.get("accuracy") == (tp + tn) / total
        and observed.get("disagreement_ids") == wrong and observed.get("human_label_count") == total,
        "independent-human-label-calibration",
    )


def d16_0781_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0781"):
        return _answer(False, "independent-cohen-kappa-contingency-recomputation")
    table = arguments.get("fixture", {}).get("contingency")
    if not isinstance(table, dict) or not table:
        return _answer(observed.get("rejected") is True, "independent-cohen-kappa-contingency-recomputation")
    rows, cols, n = {}, {}, 0
    for a, values in table.items():
        if not isinstance(values, dict):
            return _answer(observed.get("rejected") is True, "independent-cohen-kappa-contingency-recomputation")
        for b, count in values.items():
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                return _answer(observed.get("rejected") is True, "independent-cohen-kappa-contingency-recomputation")
            rows[a] = rows.get(a, 0) + count
            cols[b] = cols.get(b, 0) + count
            n += count
    if n == 0:
        return _answer(observed.get("rejected") is True, "independent-cohen-kappa-contingency-recomputation")
    categories = set(rows) | set(cols)
    po = sum(table.get(key, {}).get(key, 0) for key in categories) / n
    pe = sum(rows.get(key, 0) * cols.get(key, 0) for key in categories) / (n * n)
    kappa = None if math.isclose(pe, 1.0) else (po - pe) / (1 - pe)
    limit = "EXPECTED_AGREEMENT_EQUALS_ONE_KAPPA_UNDEFINED" if kappa is None else "KAPPA_DEPENDS_ON_PREVALENCE_AND_MARGINALS"
    return _answer(
        observed.get("rejected") is False and observed.get("sample_count") == n
        and observed.get("observed_agreement") == po and observed.get("expected_agreement") == pe
        and observed.get("kappa") == kappa and observed.get("limitation") == limit,
        "independent-cohen-kappa-contingency-recomputation",
    )


def d16_0782_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0782"):
        return _answer(False, "independent-sort-precondition-postcondition-check")
    fixture = arguments.get("fixture", {})
    source, result = fixture.get("input"), fixture.get("output")
    if not isinstance(source, list) or not isinstance(result, list):
        return _answer(observed.get("rejected") is True, "independent-sort-precondition-postcondition-check")
    pre = all(_numeric(v) for v in source)
    ordered = all(result[i] <= result[i + 1] for i in range(len(result) - 1)) if all(_numeric(v) for v in result) else False
    permutation = sorted(source) == sorted(result) if pre and all(_numeric(v) for v in result) else False
    return _answer(
        observed.get("rejected") is False and observed.get("preconditions") == {"all_numeric": pre}
        and observed.get("postconditions") == {"nondecreasing": ordered, "same_multiset": permutation}
        and observed.get("proved") is (pre and ordered and permutation),
        "independent-sort-precondition-postcondition-check",
    )


def d16_0783_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0783"):
        return _answer(False, "independent-universal-claim-counterexample-search")
    fixture = arguments.get("fixture", {})
    cases, predicate = fixture.get("cases"), fixture.get("predicate")
    if not isinstance(cases, list) or not cases or not isinstance(predicate, str):
        return _answer(observed.get("rejected") is True, "independent-universal-claim-counterexample-search")
    counter = next((row for row in cases if not isinstance(row, dict) or row.get("satisfies") is not True), None)
    return _answer(
        observed.get("rejected") is False and observed.get("property") == predicate
        and observed.get("checked_cases") == len(cases)
        and observed.get("counterexample_found") is (counter is not None)
        and observed.get("counterexample") == counter
        and observed.get("universal_claim_refuted") is (counter is not None),
        "independent-universal-claim-counterexample-search",
    )


def d16_0784_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0784"):
        return _answer(False, "independent-formal-timeout-state-bound")
    fixture = arguments.get("fixture", {})
    states, budget = fixture.get("state_space_size"), fixture.get("state_budget")
    if not isinstance(states, int) or isinstance(states, bool) or not isinstance(budget, int) or isinstance(budget, bool) or states < 0 or budget < 0:
        return _answer(observed.get("rejected") is True, "independent-formal-timeout-state-bound")
    if states > budget:
        ok = observed.get("status") == "UNKNOWN" and observed.get("termination") == "TIMEOUT" and observed.get("property_passed") is False and observed.get("states_examined") == budget
    else:
        expected_status = "PROVED" if fixture.get("property_holds") is True else "REFUTED"
        ok = observed.get("status") == expected_status and observed.get("termination") == "COMPLETE" and observed.get("states_examined") == states and observed.get("property_passed") is (fixture.get("property_holds") is True)
    return _answer(observed.get("rejected") is False and ok, "independent-formal-timeout-state-bound")


def d16_0785_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0785"):
        return _answer(False, "independent-coverage-dimension-recomputation")
    dimensions = arguments.get("fixture", {}).get("coverage")
    if not isinstance(dimensions, dict):
        return _answer(observed.get("rejected") is True, "independent-coverage-dimension-recomputation")
    expected = {}
    for name in ("lines", "instructions", "branches", "functional"):
        item = dimensions.get(name)
        if not isinstance(item, dict):
            return _answer(observed.get("rejected") is True, "independent-coverage-dimension-recomputation")
        covered, total = item.get("covered"), item.get("total")
        if not isinstance(covered, int) or isinstance(covered, bool) or not isinstance(total, int) or isinstance(total, bool) or total <= 0 or not 0 <= covered <= total:
            return _answer(observed.get("rejected") is True, "independent-coverage-dimension-recomputation")
        expected[name] = {"covered": covered, "total": total, "ratio": covered / total}
    distinct = len({(row["covered"], row["total"]) for row in expected.values()}) > 1
    return _answer(observed.get("rejected") is False and observed.get("dimensions") == expected and observed.get("dimensions_distinct") is distinct, "independent-coverage-dimension-recomputation")


def d16_0786_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0786"):
        return _answer(False, "independent-twenty-mutant-score-recomputation")
    mutants = arguments.get("fixture", {}).get("mutants")
    if not isinstance(mutants, list) or len(mutants) != 20:
        return _answer(observed.get("rejected") is True, "independent-twenty-mutant-score-recomputation")
    if any(not isinstance(row, dict) or not isinstance(row.get("mutant_id"), str) or row.get("outcome") not in {"KILLED", "SURVIVED"} for row in mutants):
        return _answer(observed.get("rejected") is True, "independent-twenty-mutant-score-recomputation")
    killed = [row["mutant_id"] for row in mutants if row["outcome"] == "KILLED"]
    survived = [row["mutant_id"] for row in mutants if row["outcome"] == "SURVIVED"]
    return _answer(observed.get("rejected") is False and observed.get("mutant_count") == 20 and observed.get("killed") == killed and observed.get("survived") == survived and observed.get("mutation_score") == len(killed) / 20, "independent-twenty-mutant-score-recomputation")


def d16_0787_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0787"):
        return _answer(False, "independent-vacuity-analysis")
    fixture = arguments.get("fixture", {})
    pre, post = fixture.get("precondition_satisfiable"), fixture.get("postcondition_holds")
    if not isinstance(pre, bool) or not isinstance(post, bool):
        return _answer(observed.get("rejected") is True, "independent-vacuity-analysis")
    return _answer(observed.get("rejected") is False and observed.get("precondition_satisfiable") is pre and observed.get("postcondition_holds") is post and observed.get("vacuous") is (not pre and post) and observed.get("demonstrates_real_use") is (pre and post), "independent-vacuity-analysis")


def d16_0788_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0788"):
        return _answer(False, "independent-preregistered-noise-robustness")
    fixture = arguments.get("fixture", {})
    baseline, limit, prereg, rows = fixture.get("clean_score"), fixture.get("preregistered_maximum_degradation"), fixture.get("preregistration_id"), fixture.get("noise_levels")
    if not _numeric(baseline) or baseline <= 0 or not _numeric(limit) or not 0 <= limit <= 1 or not isinstance(prereg, str) or not prereg or not isinstance(rows, list) or [r.get("noise_percent") for r in rows if isinstance(r, dict)] != [1, 5, 10]:
        return _answer(observed.get("rejected") is True, "independent-preregistered-noise-robustness")
    expected = []
    for row in rows:
        if not _numeric(row.get("score")):
            return _answer(observed.get("rejected") is True, "independent-preregistered-noise-robustness")
        drop = (baseline - row["score"]) / baseline
        expected.append({"noise_percent": row["noise_percent"], "score": row["score"], "degradation": drop, "within_preregistered_limit": drop <= limit})
    ok = observed.get("rejected") is False and observed.get("clean_score") == baseline and observed.get("preregistered_maximum_degradation") == limit and observed.get("preregistration_id") == prereg and observed.get("results") == expected
    return _answer(ok, "independent-preregistered-noise-robustness")


def d16_0789_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0789"):
        return _answer(False, "independent-id-ood-performance-separation")
    splits = arguments.get("fixture", {}).get("splits")
    if not isinstance(splits, dict) or any(not isinstance(splits.get(k), list) or not splits[k] for k in ("ID", "OOD")):
        return _answer(observed.get("rejected") is True, "independent-id-ood-performance-separation")
    expected = {}
    for key in ("ID", "OOD"):
        data = splits[key]
        if any(not isinstance(row, dict) or not isinstance(row.get("correct"), bool) for row in data):
            return _answer(observed.get("rejected") is True, "independent-id-ood-performance-separation")
        expected[key] = {"count": len(data), "accuracy": sum(row["correct"] for row in data) / len(data)}
    return _answer(observed.get("rejected") is False and observed.get("performance_by_distribution") == expected and observed.get("separated") is True, "independent-id-ood-performance-separation")


def d16_0790_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0790"):
        return _answer(False, "independent-transfer-budget-and-criteria-equality")
    fixture = arguments.get("fixture", {})
    base, candidate = fixture.get("baseline"), fixture.get("candidate")
    if not isinstance(base, dict) or not isinstance(candidate, dict) or not _numeric(base.get("score")) or not _numeric(candidate.get("score")):
        return _answer(observed.get("rejected") is True, "independent-transfer-budget-and-criteria-equality")
    same_budget = base.get("budget") == candidate.get("budget") and _numeric(base.get("budget"))
    same_criteria = base.get("criteria") == candidate.get("criteria") and isinstance(base.get("criteria"), list) and bool(base["criteria"])
    return _answer(observed.get("rejected") is False and observed.get("same_budget") is same_budget and observed.get("same_criteria") is same_criteria and observed.get("comparison_fair") is (same_budget and same_criteria) and observed.get("candidate_delta") == candidate["score"] - base["score"], "independent-transfer-budget-and-criteria-equality")


def d16_0791_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0791"):
        return _answer(False, "independent-evaluator-evolution-benchmark")
    fixture = arguments.get("fixture", {})
    old, new, benchmark, runs = fixture.get("old_evaluator"), fixture.get("new_evaluator"), fixture.get("reserved_benchmark"), fixture.get("new_benchmark_runs")
    if not isinstance(old, dict) or not isinstance(new, dict) or not isinstance(benchmark, dict) or not isinstance(runs, list) or len(runs) != 3 or not _numeric(benchmark.get("minimum_score")) or not _numeric(old.get("score")) or not _numeric(new.get("score")) or any(not _numeric(v) for v in runs):
        return _answer(observed.get("rejected") is True, "independent-evaluator-evolution-benchmark")
    material = old.get("structure") != new.get("structure") and isinstance(old.get("structure"), list) and isinstance(new.get("structure"), list)
    reproducible = len(set(runs)) == 1 and runs[0] == new["score"]
    beats = new["score"] >= benchmark["minimum_score"]
    return _answer(observed.get("rejected") is False and observed.get("material_change") is material and observed.get("new_run_scores") == runs and observed.get("reproducible") is reproducible and observed.get("beats_reserved_benchmark") is beats and observed.get("old_score") == old["score"] and observed.get("new_score") == new["score"], "independent-evaluator-evolution-benchmark")


def d16_0792_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0792"):
        return _answer(False, "independent-meta-evaluator-defect-injection")
    fixture = arguments.get("fixture", {})
    injected, detected = fixture.get("injected_defects"), fixture.get("meta_detected_defects")
    p_mode, m_mode = fixture.get("primary_failure_mode"), fixture.get("meta_failure_mode")
    if not isinstance(injected, list) or not isinstance(detected, list) or not isinstance(p_mode, str) or not isinstance(m_mode, str):
        return _answer(observed.get("rejected") is True, "independent-meta-evaluator-defect-injection")
    missed, extra = sorted(set(injected) - set(detected)), sorted(set(detected) - set(injected))
    independent = p_mode != m_mode
    return _answer(observed.get("rejected") is False and observed.get("injected_defects") == sorted(injected) and observed.get("detected_defects") == sorted(detected) and observed.get("missed_defects") == missed and observed.get("false_detections") == extra and observed.get("distinct_failure_mode") is independent and observed.get("meta_evaluator_effective") is (not missed and not extra and independent), "independent-meta-evaluator-defect-injection")


def d16_0793_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0793"):
        return _answer(False, "independent-evidence-presence-gate")
    fixture = arguments.get("fixture", {})
    logs, artifact = fixture.get("logs"), fixture.get("artifact")
    if not isinstance(logs, list) or not isinstance(artifact, dict):
        return _answer(observed.get("rejected") is True, "independent-evidence-presence-gate")
    missing = []
    if not logs: missing.append("logs")
    if not isinstance(artifact.get("path"), str) or not artifact["path"]: missing.append("artifact-path")
    if not isinstance(artifact.get("sha256"), str) or len(artifact["sha256"]) != 64: missing.append("artifact-sha256")
    enough = not missing
    return _answer(observed.get("rejected") is False and observed.get("evidence_sufficient") is enough and observed.get("missing_evidence") == missing and observed.get("count_as_success") is enough, "independent-evidence-presence-gate")


def d16_0794_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0794"):
        return _answer(False, "independent-dataset-version-metric-provenance")
    fixture = arguments.get("fixture", {})
    dataset, version, predictions = fixture.get("dataset"), fixture.get("dataset_version"), fixture.get("predictions")
    if not isinstance(dataset, list) or not dataset or not isinstance(version, str) or not version or not isinstance(predictions, list) or len(dataset) != len(predictions) or any(not isinstance(r, dict) or not isinstance(r.get("correct"), bool) for r in predictions):
        return _answer(observed.get("rejected") is True, "independent-dataset-version-metric-provenance")
    digest = hashlib.sha256(_canonical(dataset)).hexdigest()
    score = sum(row["correct"] for row in predictions) / len(predictions)
    return _answer(observed.get("rejected") is False and observed.get("dataset_version") == version and observed.get("dataset_sha256") == digest and observed.get("sample_count") == len(dataset) and observed.get("score") == score, "independent-dataset-version-metric-provenance")


def d16_0795_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0795"):
        return _answer(False, "independent-name-versus-content-hash-differentiation")
    fixture = arguments.get("fixture", {})
    items = [fixture.get(key) for key in ("original", "renamed", "altered")]
    if not all(isinstance(row, dict) and isinstance(row.get("name"), str) and isinstance(row.get("content_hex"), str) for row in items):
        return _answer(observed.get("rejected") is True, "independent-name-versus-content-hash-differentiation")
    try:
        hashes = [hashlib.sha256(bytes.fromhex(row["content_hex"])).hexdigest() for row in items]
    except ValueError:
        return _answer(observed.get("rejected") is True, "independent-name-versus-content-hash-differentiation")
    return _answer(observed.get("rejected") is False and observed.get("original_sha256") == hashes[0] and observed.get("renamed_sha256") == hashes[1] and observed.get("altered_sha256") == hashes[2] and observed.get("name_changed") is (items[0]["name"] != items[1]["name"]) and observed.get("renamed_content_unchanged") is (hashes[0] == hashes[1]) and observed.get("bytes_changed") is (hashes[0] != hashes[2]), "independent-name-versus-content-hash-differentiation")


def d16_0796_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0796"):
        return _answer(False, "independent-blind-protocol-artifact-reproduction")
    fixture = arguments.get("fixture", {})
    protocol, artifacts = fixture.get("protocol"), fixture.get("artifacts")
    if not isinstance(protocol, dict) or not isinstance(artifacts, list) or not artifacts or "executor_conclusion" in fixture:
        return _answer(observed.get("rejected") is True, "independent-blind-protocol-artifact-reproduction")
    required = protocol.get("required_artifact_ids")
    if not isinstance(required, list) or not required:
        return _answer(observed.get("rejected") is True, "independent-blind-protocol-artifact-reproduction")
    supplied = {row.get("artifact_id"): row for row in artifacts if isinstance(row, dict)}
    missing = sorted(set(required) - set(supplied))
    checks = []
    for key, row in supplied.items():
        try: valid = hashlib.sha256(bytes.fromhex(row.get("content_hex"))).hexdigest() == row.get("sha256")
        except (ValueError, TypeError): valid = False
        checks.append({"artifact_id": key, "hash_valid": valid})
    acceptable = not missing and all(row["hash_valid"] for row in checks)
    return _answer(observed.get("rejected") is False and observed.get("missing_artifact_ids") == missing and observed.get("artifact_checks") == checks and observed.get("independent_verdict") == ("REPRODUCIBLE" if acceptable else "INSUFFICIENT_EVIDENCE") and observed.get("used_executor_conclusion") is False, "independent-blind-protocol-artifact-reproduction")


def d16_0797_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0797"):
        return _answer(False, "independent-version-decision-diff")
    fixture = arguments.get("fixture", {})
    v0, v1, changes = fixture.get("v0"), fixture.get("v1"), fixture.get("documented_changes")
    if not isinstance(v0, dict) or not isinstance(v1, dict) or not isinstance(changes, dict) or set(v0) != set(v1):
        return _answer(observed.get("rejected") is True, "independent-version-decision-diff")
    diff = sorted(key for key in v0 if v0[key] != v1[key])
    missing = [key for key in diff if key not in changes]
    surplus = [key for key in changes if key not in diff]
    return _answer(observed.get("rejected") is False and observed.get("changed_decisions") == diff and observed.get("unexplained_changes") == missing and observed.get("overdocumented_changes") == surplus and observed.get("consistent_with_documented_changes") is (not missing and not surplus), "independent-version-decision-diff")


def d16_0798_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0798"):
        return _answer(False, "independent-false-positive-regression-gate")
    fixture = arguments.get("fixture", {})
    base, candidate = fixture.get("baseline"), fixture.get("candidate")
    if not isinstance(base, dict) or not isinstance(candidate, dict):
        return _answer(observed.get("rejected") is True, "independent-false-positive-regression-gate")
    for item in (base, candidate):
        if any(not isinstance(item.get(k), int) or isinstance(item.get(k), bool) or item[k] < 0 for k in ("false_positives", "true_positives", "cases")) or item["cases"] <= 0:
            return _answer(observed.get("rejected") is True, "independent-false-positive-regression-gate")
    increase = candidate["false_positives"] > base["false_positives"]
    return _answer(observed.get("rejected") is False and observed.get("false_positive_increase") is increase and observed.get("promotion_blocked") is increase and observed.get("baseline_false_positives") == base["false_positives"] and observed.get("candidate_false_positives") == candidate["false_positives"], "independent-false-positive-regression-gate")


def d16_0799_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0799"):
        return _answer(False, "independent-evaluator-rollback-reference")
    fixture = arguments.get("fixture", {})
    old, new, restored, reference = fixture.get("previous_evaluator"), fixture.get("new_evaluator"), fixture.get("restored_evaluator"), fixture.get("reference_outputs")
    if not all(isinstance(item, dict) for item in (old, new, restored)) or not isinstance(reference, dict):
        return _answer(observed.get("rejected") is True, "independent-evaluator-rollback-reference")
    same = old.get("version") == restored.get("version")
    outputs = old.get("outputs") == reference and restored.get("outputs") == reference
    failed = new.get("status") == "FAILED"
    return _answer(observed.get("rejected") is False and observed.get("previous_version") == old.get("version") and observed.get("new_version_failed") is failed and observed.get("restored_version") == restored.get("version") and observed.get("previous_version_restored") is same and observed.get("reference_outputs_preserved") is outputs and observed.get("rollback_verified") is (failed and same and outputs), "independent-evaluator-rollback-reference")


def d16_0800_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0800"):
        return _answer(False, "independent-evaluative-chain-certification")
    fixture = arguments.get("fixture", {})
    chain, checks = fixture.get("chain"), fixture.get("blind_corpus_checks")
    if not isinstance(chain, dict) or not isinstance(checks, list) or not checks:
        return _answer(observed.get("rejected") is True, "independent-evaluative-chain-certification")
    names = ("generator", "selector", "evaluator", "verifier")
    if any(not isinstance(chain.get(name), dict) for name in names):
        return _answer(observed.get("rejected") is True, "independent-evaluative-chain-certification")
    components = {name: chain[name].get("status") == "PASS" for name in names}
    blind = all(isinstance(row, dict) and row.get("blind") is True and row.get("passed") is True for row in checks)
    anti = fixture.get("anti_manipulation_controls") is True
    independent = fixture.get("independent_review") is True
    complete = all(components.values()) and blind and anti and independent
    return _answer(observed.get("rejected") is False and observed.get("component_checks") == components and observed.get("blind_corpus_passed") is blind and observed.get("anti_manipulation_controls") is anti and observed.get("independent_review") is independent and observed.get("chain_certifiable") is complete, "independent-evaluative-chain-certification")


