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


def d16_0761(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0761", case_id, variant)
    return _rejected(case_id, variant, "case-not-authored-in-this-batch")
