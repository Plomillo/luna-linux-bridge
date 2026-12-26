"""Source-bound D16 evaluator plans, batch 0751–0760."""
from __future__ import annotations


def _balance_records() -> list[dict]:
    rows = []
    for index in range(1, 21):
        opening = 1000 + index * 10
        credits = 100 + index
        debits = 30 + index
        closing = opening + credits - debits
        if index == 7:
            closing += 1
        if index == 17:
            closing -= 2
        rows.append({"record_id": f"R{index:02d}", "opening": opening, "credits": credits, "debits": debits, "closing": closing})
    return rows


SCHEMA_USER = {
    "type": "object",
    "required": ["user_id", "age", "active"],
    "properties": {"user_id": {"type": "string"}, "age": {"type": "integer"}, "active": {"type": "boolean"}},
    "additionalProperties": False,
}

CASES = [
    {
        "case_id": "MGL5-INF-0751",
        "capability_id": "d16_eval_0751",
        "arguments": {"case_id": "MGL5-INF-0751", "variant": "normal", "fixture": {
            "schema": SCHEMA_USER,
            "samples": [
                {"id": "U01", "document": {"user_id": "u01", "age": 20, "active": True}, "expected_valid": True},
                {"id": "U02", "document": {"user_id": "u02", "age": 0, "active": False}, "expected_valid": True},
                {"id": "U03", "document": {"user_id": "u03", "age": 99, "active": True}, "expected_valid": True},
                {"id": "U04", "document": {"user_id": "u04", "age": -1, "active": False}, "expected_valid": True},
                {"id": "U05", "document": {"user_id": "u05", "age": 32, "active": True}, "expected_valid": True},
                {"id": "U06", "document": {"user_id": "u06", "age": "32", "active": True}, "expected_valid": False},
                {"id": "U07", "document": {"user_id": "u07", "age": 28, "active": "yes"}, "expected_valid": False},
                {"id": "U08", "document": {"age": 28, "active": True}, "expected_valid": False},
                {"id": "U09", "document": {"user_id": "u09", "age": 41, "active": False}, "expected_valid": True},
                {"id": "U10", "document": {"user_id": "u10", "age": 41, "active": True, "role": "admin"}, "expected_valid": False},
            ],
        }},
        "fixture_provenance": "SOURCE_DERIVED_TEN_JSON_OBJECT_EVALUATION",
    },
    {
        "case_id": "MGL5-INF-0752",
        "capability_id": "d16_eval_0752",
        "arguments": {"case_id": "MGL5-INF-0752", "variant": "normal", "fixture": {
            "schema": {"type": "object", "required": ["age"], "properties": {"age": {"type": "integer"}}, "additionalProperties": False},
            "counterexample": {"age": "thirty-two"}, "legacy_accepted": True,
        }},
        "fixture_provenance": "SOURCE_DERIVED_KNOWN_FALSE_POSITIVE_COUNTEREXAMPLE",
    },
    {
        "case_id": "MGL5-INF-0753",
        "capability_id": "d16_eval_0753",
        "arguments": {"case_id": "MGL5-INF-0753", "variant": "normal", "fixture": {
            "schema": {"type": "object", "required": ["username", "active"], "properties": {"username": {"type": "string"}, "active": {"type": "boolean"}}, "additionalProperties": False},
            "valid_case": {"username": "ana", "active": True},
            "invalid_case": {"username": "ana", "active": "yes"},
            "legacy_rejected": True,
        }},
        "fixture_provenance": "SOURCE_DERIVED_FALSE_NEGATIVE_AND_INVALID_COMPARATOR",
    },
    {
        "case_id": "MGL5-INF-0754",
        "capability_id": "d16_eval_0754",
        "arguments": {"case_id": "MGL5-INF-0754", "variant": "normal", "fixture": {
            "pairs": [
                {"source": "integer", "target": "integer"},
                {"source": "integer", "target": "number"},
                {"source": "number", "target": "number"},
                {"source": "string", "target": "string"},
                {"source": "boolean", "target": "boolean"},
                {"source": "number", "target": "integer"},
                {"source": "boolean", "target": "number"},
                {"source": "integer", "target": "string"},
                {"source": "string", "target": "boolean"},
                {"source": "number", "target": "string"},
            ],
        }},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_COMPATIBLE_INCOMPATIBLE_MATRIX",
    },
    {
        "case_id": "MGL5-INF-0755",
        "capability_id": "d16_eval_0755",
        "arguments": {"case_id": "MGL5-INF-0755", "variant": "normal", "fixture": {"records": _balance_records()}},
        "fixture_provenance": "SOURCE_LITERAL_TWENTY_BALANCE_RECORDS_WITH_TWO_KNOWN_INVARIANT_VIOLATIONS",
    },
    {
        "case_id": "MGL5-INF-0756",
        "capability_id": "d16_eval_0756",
        "arguments": {"case_id": "MGL5-INF-0756", "variant": "normal", "fixture": {"count": 1000, "seed": 756, "diverge_at": 641, "delta": 1}},
        "fixture_provenance": "SOURCE_LITERAL_ONE_THOUSAND_DETERMINISTIC_DIFFERENTIAL_INPUTS",
    },
    {
        "case_id": "MGL5-INF-0757",
        "capability_id": "d16_eval_0757",
        "arguments": {"case_id": "MGL5-INF-0757", "variant": "normal", "fixture": {
            "values": [3, 5, 8, 13, 21],
            "permutations": [[21, 13, 8, 5, 3], [8, 13, 21, 3, 5], [5, 3, 21, 8, 13], [3, 5, 8, 13, 21]],
            "claimed_sums": [50, 50, 50, 50],
        }},
        "fixture_provenance": "SOURCE_DERIVED_METAMORPHIC_SUM_PERMUTATION_SET",
    },
    {
        "case_id": "MGL5-INF-0758",
        "capability_id": "d16_eval_0758",
        "arguments": {"case_id": "MGL5-INF-0758", "variant": "normal", "fixture": {"payloads_hex": ["", "616263", "c3a9", "00ff", "7b2261223a317d"]}},
        "fixture_provenance": "SOURCE_DERIVED_ENCODE_DECODE_ROUNDTRIP_DOMAIN",
    },
    {
        "case_id": "MGL5-INF-0759",
        "capability_id": "d16_eval_0759",
        "arguments": {"case_id": "MGL5-INF-0759", "variant": "normal", "fixture": {
            "case_ids": ["R1", "R2", "R3", "R4"],
            "candidate_outputs": [{"value": 1}, {"value": 2}, {"value": 3}, {"value": "x"}],
            "reference_outputs": [{"value": 1}, {"value": 2}, {"value": 3}, {"value": "x"}],
        }},
        "fixture_provenance": "SOURCE_DERIVED_DISTINCT_REFERENCE_IMPLEMENTATION_OUTPUTS",
    },
    {
        "case_id": "MGL5-INF-0760",
        "capability_id": "d16_eval_0760",
        "arguments": {"case_id": "MGL5-INF-0760", "variant": "normal", "fixture": {
            "external_evidence_available": True,
            "evidence_ids": ["EXT-01", "EXT-02", "EXT-03", "EXT-04"],
            "truth_outputs": [True, False, True, True],
            "oracle_outputs": [True, True, True, False],
        }},
        "fixture_provenance": "SOURCE_DERIVED_EXTERNAL_REFERENCE_EVIDENCE_FOR_FAULTY_ORACLE",
    },
]
