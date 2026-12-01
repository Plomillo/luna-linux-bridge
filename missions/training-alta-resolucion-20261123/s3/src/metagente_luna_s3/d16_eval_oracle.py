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
    if schema.get("additionalProperties") is False:
        if any(field not in props for field in document):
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
            if row.get("id") != item_id or row.get("accepted") is not valid or row.get("matches") is not (valid is declared):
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
