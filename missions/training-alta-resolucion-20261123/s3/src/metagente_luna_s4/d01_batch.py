"""Runs the encoding cases whose inputs are in the program text. One match here is not C05."""
from __future__ import annotations

from metagente_luna_s4.runner import execute

LIGATURE = "\ufb01"
CASES = [
    {"case_id": "MGL5-INF-0001", "capability_id": "utf8_roundtrip", "arguments": {"text": "Luna-2026"}},
    {"case_id": "MGL5-INF-0002", "capability_id": "utf8_roundtrip", "arguments": {"text": "computación, información, ñandú"}},
    {"case_id": "MGL5-INF-0003", "capability_id": "utf8_reject_invalid", "arguments": {"payload_hex": "80"}},
    {"case_id": "MGL5-INF-0004", "capability_id": "utf16_encode", "arguments": {"text": "LUNA", "byte_order": "LE"}},
    {"case_id": "MGL5-INF-0005", "capability_id": "utf16_encode", "arguments": {"text": "LUNA", "byte_order": "BE"}},
    {"case_id": "MGL5-INF-0006", "capability_id": "bom_policy", "arguments": {"without_bom": "LUNA", "with_bom_visible": "LUNA"}, "fixture_provenance": "SYNTHETIC_MINIMAL"},
    {"case_id": "MGL5-INF-0007", "capability_id": "u32_endian", "arguments": {"payload_hex": "01020304"}},
    {"case_id": "MGL5-INF-0008", "capability_id": "uint16_bounds", "arguments": {"values": [0, 65535, 65536]}},
    {"case_id": "MGL5-INF-0009", "capability_id": "int16_values", "arguments": {"values": [-32768, -1, 0, 32767, 32768]}},
    {"case_id": "MGL5-INF-0010", "capability_id": "twos_complement_16", "arguments": {"hex_value": "0xFFFF", "width": 16}},
    {"case_id": "MGL5-INF-0011", "capability_id": "float_bits", "arguments": {"value": 1.5, "kind": 32, "reference": "0x3fc00000"}},
    {"case_id": "MGL5-INF-0012", "capability_id": "float_bits", "arguments": {"value": 1.5, "kind": 64, "reference": "0x3ff8000000000000"}},
    {"case_id": "MGL5-INF-0013", "capability_id": "nan_policy", "arguments": {"value_kind": "nan"}},
    {"case_id": "MGL5-INF-0014", "capability_id": "inf_policy", "arguments": {"value_kind": "both"}},
    {"case_id": "MGL5-INF-0015", "capability_id": "subnormal_f32", "arguments": {"value_kind": "smallest-subnormal"}},
    {"case_id": "MGL5-INF-0016", "capability_id": "nfc_compare", "arguments": {"decomposed": "e\u0301", "composed": "\u00e9"}},
    {"case_id": "MGL5-INF-0017", "capability_id": "nfd_decompose", "arguments": {"composed": "\u00e9"}},
    {"case_id": "MGL5-INF-0018", "capability_id": "nfkc_compat", "arguments": {"text": LIGATURE}},
    {"case_id": "MGL5-INF-0025", "capability_id": "json_roundtrip", "arguments": {"document": {"text": "ñ", "flag": True, "empty": None, "count": 1, "items": [1], "child": {"ok": False}}}, "fixture_provenance": "SYNTHETIC_MINIMAL"},
    {"case_id": "MGL5-INF-0028", "capability_id": "json_reject", "arguments": {"texts": ["{a:1}", "{\"a\":1,}"]}},
    {"case_id": "MGL5-INF-0042", "capability_id": "decimal_text", "arguments": {"text": "0.10"}, "fixture_provenance": "SOURCE_LITERAL: decimal monetario 0.10; decimal string is preserved without float conversion"},
    {"case_id": "MGL5-INF-0046", "capability_id": "base64_bytes", "arguments": {"payload_hex": "00ff"}, "fixture_provenance": "SOURCE_LITERAL: byte values 0x00 and 0xFF; exact two-byte fixture"},
    {"case_id": "MGL5-INF-0030", "capability_id": "xml_expanded", "arguments": {"document": '<a:item xmlns:a="urn:x"><b:item xmlns:b="urn:x"/></a:item>'}, "fixture_provenance": "SOURCE_SEMANTICS: two prefixes a/b share the existing control URI urn:x"},
    {"case_id": "MGL5-INF-0034", "capability_id": "yaml_ambiguous", "arguments": {"text": "flag: yes\\ndate: 2026-01-02\\n", "schema_version": "1.1"}, "fixture_provenance": "SOURCE_SEMANTICS: same declared ambiguous scalar fixture as boundary control, evaluated under explicit YAML 1.1 schema"},

    {"case_id": "MGL5-INF-0039", "capability_id": "schema_migrate", "arguments": {"document": {"version": 1, "name": "Luna", "count": 3}}, "fixture_provenance": "SOURCE_LITERAL: versions 1 and 2; invariant fields name/count are drawn from the paired negative control"},

    {"case_id": "MGL5-INF-0040", "capability_id": "schema_unknown_field", "arguments": {"record": {"name": "Luna", "version": 2, "extra": "future"}, "known_fields": ["name", "version"]}, "fixture_provenance": "SOURCE_SEMANTICS: one additional unrecognized field; field names/values are drawn from the authored controls"},
{"case_id":"MGL5-INF-0019","capability_id":"text_units","arguments":{"text":"👨🏽‍🚀"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: emoji modifier plus ZWJ sequence"},
{"case_id":"MGL5-INF-0020","capability_id":"text_units","arguments":{"text":"é"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: combining mark distinguishes bytes, code points and graphemes"},
{"case_id":"MGL5-INF-0021","capability_id":"crlf_roundtrip","arguments":{"text":"alpha\r\nbeta\r\n"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: two CRLF-terminated lines"},
{"case_id":"MGL5-INF-0022","capability_id":"crlf_to_lf","arguments":{"text":"alpha\r\nbeta\n"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: mixed CRLF/LF line endings"},
{"case_id":"MGL5-INF-0023","capability_id":"csv_roundtrip","arguments":{"rows":[["a,b","say \"hello\""],["x","y"]]},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: comma and escaped quote in CSV field"},
{"case_id":"MGL5-INF-0024","capability_id":"csv_newline","arguments":{"text":"\"line1\nline2\",value\n"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: quoted multiline field remains one CSV record"},
{"case_id":"MGL5-INF-0026","capability_id":"json_text","arguments":{"text":"ñandú"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: non-ASCII JSON string"},
{"case_id":"MGL5-INF-0027","capability_id":"duplicate_keys","arguments":{"text":"{\"a\":1,\"a\":2}"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: duplicate JSON object key with distinct values"},
{"case_id":"MGL5-INF-0029","capability_id":"canonical_json","arguments":{"left":{"z":1,"a":2},"right":{"a":2,"z":1}},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: key-order permutation with identical values"},
{"case_id":"MGL5-INF-0031","capability_id":"xml_entities","arguments":{"document":"<r>&lt;tag&gt; &amp; &quot;x&quot; &apos;y&apos;</r>"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: predefined XML entity references"},
{"case_id":"MGL5-INF-0032","capability_id":"xml_unbalanced","arguments":{"document":"<root><child></root>"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: mismatched XML closing element"},
{"case_id":"MGL5-INF-0033","capability_id":"yaml_types","arguments":{"text":"name: Luna\nenabled: true\ncount: 3\nitems:\n  - alpha\n"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: YAML string, boolean, integer and list"},
{"case_id":"MGL5-INF-0035","capability_id":"protobuf_old_reader","arguments":{"wire_hex":"080712036e6577"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: protobuf field 1 varint plus unknown field 2 length-delimited"},
{"case_id":"MGL5-INF-0036","capability_id":"framed_record","arguments":{"payload_hex":"010203"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: three-byte payload with length and additive checksum"},
{"case_id":"MGL5-INF-0037","capability_id":"truncated_records","arguments":{"payload_hex":"010203"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: every prefix truncation of a framed three-byte payload"},
{"case_id":"MGL5-INF-0038","capability_id":"oversize_length","arguments":{"payload_hex":"010203"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: declared 65535-byte length against a three-byte payload"},
{"case_id":"MGL5-INF-0041","capability_id":"float32_exactness","arguments":{"values":[16777216,16777217,16777218]},"fixture_provenance":"SOURCE_LITERAL: 64-bit integer to float32 exactness around 2^24"},
{"case_id":"MGL5-INF-0043","capability_id":"three_states","arguments":{"present":{"b":null,"c":""},"absent_key":"a"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: distinct absent, null and empty-string fields"},
{"case_id":"MGL5-INF-0044","capability_id":"zlib_roundtrip","arguments":{"payload_hex":"000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f404142434445464748494a4b4c4d4e4f505152535455565758595a5b5c5d5e5f606162636465666768696a6b6c6d6e6f707172737475767778797a7b7c7d7e7f808182838485868788898a8b8c8d8e8f909192939495969798999a9b9c9d9e9fa0a1a2a3a4a5a6a7a8a9aaabacadaeafb0b1b2b3b4b5b6b7b8b9babbbcbdbebfc0c1c2c3c4c5c6c7c8c9cacbcccdcecfd0d1d2d3d4d5d6d7d8d9dadbdcdddedfe0e1e2e3e4e5e6e7e8e9eaebecedeeeff0f1f2f3f4f5f6f7f8f9fafbfcfdfeff"},"fixture_provenance":"SOURCE_LITERAL: 256-byte deterministic corpus, byte values 0x00 through 0xFF"},
{"case_id":"MGL5-INF-0045","capability_id":"zlib_corrupt","arguments":{"payload_hex":"000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f404142434445464748494a4b4c4d4e4f505152535455565758595a5b5c5d5e5f606162636465666768696a6b6c6d6e6f707172737475767778797a7b7c7d7e7f808182838485868788898a8b8c8d8e8f909192939495969798999a9b9c9d9e9fa0a1a2a3a4a5a6a7a8a9aaabacadaeafb0b1b2b3b4b5b6b7b8b9babbbcbdbebfc0c1c2c3c4c5c6c7c8c9cacbcccdcecfd0d1d2d3d4d5d6d7d8d9dadbdcdddedfe0e1e2e3e4e5e6e7e8e9eaebecedeeeff0f1f2f3f4f5f6f7f8f9fafbfcfdfeff"},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: same deterministic 256-byte corpus, compressed stream altered by executor"},
{"case_id":"MGL5-INF-0047","capability_id":"base64_reject","arguments":{"text":"A==="},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: illegal Base64 padding"},
{"case_id":"MGL5-INF-0049","capability_id":"cbor_roundtrip","arguments":{"document":{"name":"Luna","enabled":true,"count":3,"items":[1,2]}},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: mixed scalar/list CBOR-compatible map"},
{"case_id":"MGL5-INF-0050","capability_id":"manifest_hash","arguments":{"document":{"name":"Luna","version":1,"items":["a","b"]},"altered":{"name":"Luna","version":2,"items":["a","b"]}},"fixture_provenance":"SOURCE_CRITERION_MINIMAL_FIXTURE: stable manifest and one-field mutation"},
    {"case_id": "MGL5-INF-0048", "capability_id": "sha256_text", "arguments": {"text": "abc"}},
]


def run_case(spec: dict) -> dict:
    runs = [execute(spec["capability_id"], spec["arguments"], spec["case_id"]) for _ in range(3)]
    observed = [run["observed"] for run in runs]
    same = all(item == observed[0] for item in observed)
    oracle_ok = all(run["oracle_result"] and run["oracle_result"].get("ok") is True for run in runs)
    primary_ok = all(run["execution_status"] == "EXECUTED" for run in runs) and same and oracle_ok
    return {
        "case_id": spec["case_id"],
        "capability_id": spec["capability_id"],
        "arguments": spec["arguments"],
        "fixture_provenance": spec.get("fixture_provenance", "PROGRAM_LITERAL"),
        "repetitions": [run["run_id"] for run in runs],
        "observed": observed[0],
        "oracle_method": None if not runs[0]["oracle_result"] else runs[0]["oracle_result"].get("method"),
        "stdout": [run["stdout"] for run in runs],
        "stderr": [run["stderr"] for run in runs],
        "exit_code": [run["exit_code"] for run in runs],
        "execution_status": "CRITERION_MET" if primary_ok else "FAIL",
        "protocol_gap": "separate negative and boundary runs were not executed for this case",
        "backend": "LOCAL_TEST_ONLY",
        "independent_review": "NOT_AVAILABLE",
        "teo_status": "NOT_APPLICABLE",
        "c05_gate": "NOT_PASSED",
        "c08_status": "NOT_ACCREDITED",
    }


def run_all() -> list[dict]:
    return [run_case(spec) for spec in CASES]


def assess_c05(executed: list[dict]) -> dict:
    met = [row["case_id"] for row in executed if row["execution_status"] == "CRITERION_MET"]
    return {
        "source": "mission/authority/PROTODEFINITIVO.txt",
        "source_lines": "589-643",
        "acceptance_text": "los 1.000 identificadores tienen expedientes individuales y resultados auténticos, sin ocultar fallos.",
        "operation_text": "Ejecutar cada caso individualmente",
        "identifiers": 1000,
        "executed_this_run": len(executed),
        "criterion_met_this_run": len(met),
        "not_run": 1000 - len(executed),
        "gate": "NOT_PASSED",
        "counter": "4/26",
        "reason": f"{1000 - len(executed)} cases were not executed. A matching criterion is not the common protocol PASS, because the separate negative and boundary runs are still missing.",
        "teo_engineering_board": "NOT_DEFINED_IN_PROTOCOL",
        "teo_cases": "MGL5-TEO-0001..0050 remain NOT_RUN",
    }
