"""Capabilities that have a schema and an oracle id. Unknown ids cannot run."""
from __future__ import annotations

import ipaddress
from collections.abc import Callable

from pydantic import BaseModel

from metagente_luna_s3 import (
    apk_inventory_exec,
    apk_inventory_oracle,
    apk_signature_exec,
    apk_signature_oracle,
    archive_exec,
    archive_oracle,
    batch3_exec,
    batch3_oracle,
    batch4_exec,
    batch4_oracle,
    batch5_exec,
    batch5_oracle,
    batch6_exec,
    batch6_oracle,
    d01_exec,
    d01_oracle,
    d03_engineering_exec,
    d03_engineering_oracle,
    d03_exec,
    d03_oracle,
    d04_backend_exec,
    d04_backend_oracle,
    d04_compiler_exec,
    d04_compiler_oracle,
    d04_runtime_exec,
    d04_runtime_oracle,
    d05_exec,
    d05_oracle,
    d06_dns_exec,
    d06_dns_oracle,
    d06_http_exec,
    d06_http_oracle,
    d06_ip_exec,
    d06_ip_oracle,
    d06_queue_exec,
    d06_queue_oracle,
    d06_tcp_exec,
    d06_tcp_handshake_exec,
    d06_tcp_handshake_oracle,
    d06_tcp_oracle,
    d06_tcp_timeout_exec,
    d06_tcp_timeout_oracle,
    d06_tls_exec,
    d06_tls_oracle,
    d07_advanced_exec,
    d07_advanced_oracle,
    d07_database_exec,
    d07_database_oracle,
    d07_document_exec,
    d07_document_oracle,
    d07_durability_exec,
    d07_durability_oracle,
    d07_storage_exec,
    d07_storage_oracle,
    d08_confine_exec,
    d08_confine_oracle,
    d08_guard_exec,
    d08_guard_oracle,
    d08_policy_exec,
    d08_policy_oracle,
    d08_security_exec,
    d08_security_oracle,
    d09_ml_exec,
    d09_ml_oracle,
    d10_git_exec,
    d10_git_oracle,
    d10_git_sign_exec,
    d10_git_sign_oracle,
    d10_history_exec,
    d10_history_oracle,
    d10_object_exec,
    d10_object_oracle,
    d10_recover_exec,
    d10_recover_oracle,
    d11_orchestration_exec,
    d11_orchestration_oracle,
    d14_adaptive_exec,
    d14_adaptive_exec2,
    d14_adaptive_oracle,
    d14_adaptive_oracle2,
    d14_meta_evidence_exec,
    d14_meta_evidence_oracle,
    d14_meta_policy_exec,
    d14_meta_policy_oracle,
    d12_observability_exec,
    d12_observability_oracle,
    d15_meta_exec,
    d15_meta_oracle,
    d16_eval_exec,
    d16_eval_oracle,
    format_exec,
    format_oracle,
    more_exec,
    more_oracle,
    zip_central_exec,
    zip_central_oracle,
)
from metagente_luna_s3.independent_oracles import cidr_bounds_oracle
from metagente_luna_s4 import c05_preflight, c05_preflight_oracle


class Capability(BaseModel):
    capability_id: str
    version: str
    input_schema: dict
    output_schema: dict
    oracle_id: str
    status: str


def cidr_bounds(cidr: str) -> dict:
    """Calculate IPv4 CIDR bounds; invalid prefixes return an explicit rejection."""
    try:
        address, prefix_s = cidr.split("/")
        octets = address.split(".")
        if len(octets) != 4 or any(not part.isdecimal() for part in octets):
            return {"accepted": False, "rejected": True, "reason": "invalid IPv4 address"}
        values = [int(part) for part in octets]
        if any(value < 0 or value > 255 for value in values):
            return {"accepted": False, "rejected": True, "reason": "IPv4 octet out of range"}
        if not prefix_s.isdecimal() or not 0 <= int(prefix_s) <= 32:
            return {"accepted": False, "rejected": True, "reason": "IPv4 prefix length out of range"}
        ip = 0
        for part in values:
            ip = (ip << 8) | part
        prefix = int(prefix_s)
        mask = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF
        network = ip & mask
        broadcast = network | (0xFFFFFFFF ^ mask)

        def dotted(value: int) -> str:
            return ".".join(str((value >> shift) & 255) for shift in (24, 16, 8, 0))

        return {"network": dotted(network), "broadcast": dotted(broadcast)}
    except (ValueError, TypeError):
        return {"accepted": False, "rejected": True, "reason": "malformed CIDR"}


def cidr_oracle(cidr: str, observed: dict) -> dict:
    try:
        network = ipaddress.ip_interface(cidr).network
    except ValueError:
        ok = observed.get("accepted") is False and observed.get("rejected") is True
        return {"ok": ok, "expected": {"rejected": True}, "method": "independent ipaddress input validation"}
    ok = (
        observed.get("accepted") is not False
        and observed.get("network") == str(network.network_address)
        and observed.get("broadcast") == str(network.broadcast_address)
    )
    return {"ok": ok, "expected": {"network": str(network.network_address), "broadcast": str(network.broadcast_address)}, "method": "independent ipaddress reference implementation"}


_OBJECT = {"type": "object"}
_TEXT = {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}, "additionalProperties": False}


def _cap(name: str, oracle: str, schema: dict) -> Capability:
    return Capability(capability_id=name, version="1", input_schema=schema, output_schema=_OBJECT, oracle_id=oracle, status="TESTED")


REGISTRY: dict[str, Capability] = {
    "cidr_bounds": _cap("cidr_bounds", "ipaddress", {"type": "object", "required": ["cidr"], "properties": {"cidr": {"type": "string"}}, "additionalProperties": False}),
    "utf8_roundtrip": _cap("utf8_roundtrip", "utf8_manual", _TEXT),
    "utf8_reject_invalid": _cap("utf8_reject_invalid", "utf8_state_machine", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "utf16_encode": _cap("utf16_encode", "utf16_units", {"type": "object", "required": ["text", "byte_order"], "properties": {"text": {"type": "string"}, "byte_order": {"type": "string"}}, "additionalProperties": False}),
    "u32_endian": _cap("u32_endian", "shifts", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "uint16_bounds": _cap("uint16_bounds", "uint16_range", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array"}}, "additionalProperties": False}),
    "int16_values": _cap("int16_values", "int16_range", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array"}}, "additionalProperties": False}),
    "twos_complement_16": _cap("twos_complement_16", "sign_bit", {"type": "object", "required": ["hex_value", "width"], "properties": {"hex_value": {"type": "string"}, "width": {"type": "integer"}}, "additionalProperties": False}),
    "float_bits": _cap("float_bits", "published_bits", {"type": "object", "required": ["value", "kind", "reference"], "properties": {"value": {"type": "number"}, "kind": {"type": "integer"}, "reference": {"type": "string"}}, "additionalProperties": False}),
    "nan_policy": _cap("nan_policy", "nan_bits", {"type": "object", "required": ["value_kind"], "properties": {"value_kind": {"type": "string", "enum": ["nan", "negative-nan", "finite"]}}, "additionalProperties": False}),
    "inf_policy": _cap("inf_policy", "inf_signs", {"type": "object", "required": ["value_kind"], "properties": {"value_kind": {"type": "string", "enum": ["both", "positive", "negative", "finite"]}}, "additionalProperties": False}),
    "subnormal_f32": _cap("subnormal_f32", "subnormal_bits", {"type": "object", "required": ["value_kind"], "properties": {"value_kind": {"type": "string", "enum": ["smallest-subnormal", "zero", "smallest-normal"]}}, "additionalProperties": False}),
    "nfc_compare": _cap("nfc_compare", "nfc_table", {"type": "object", "required": ["decomposed", "composed"], "properties": {"decomposed": {"type": "string"}, "composed": {"type": "string"}}, "additionalProperties": False}),
    "nfd_decompose": _cap("nfd_decompose", "nfd_table", {"type": "object", "required": ["composed"], "properties": {"composed": {"type": "string"}}, "additionalProperties": False}),
    "nfkc_compat": _cap("nfkc_compat", "nfkc_table", {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}, "additionalProperties": False}),
    "bom_policy": _cap("bom_policy", "bom_visible", {"type": "object", "required": ["without_bom", "with_bom_visible"], "properties": {"without_bom": {"type": "string"}, "with_bom_visible": {"type": "string"}}, "additionalProperties": False}),
    "yaml_ambiguous": _cap("yaml_ambiguous", "yaml_ambiguous_oracle", {"type": "object", "required": ["text", "schema_version"], "properties": {"text": {"type": "string"}, "schema_version": {"type": "string", "enum": ["1.1", "1.2"]}}, "additionalProperties": False}),
    "yaml_types": _cap("yaml_types", "yaml_types_oracle", {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}, "additionalProperties": False}),
    "json_roundtrip": _cap("json_roundtrip", "json_types", {"type": "object", "required": ["document"], "properties": {"document": {"type": "object"}}, "additionalProperties": False}),
    "json_reject": _cap("json_reject", "json_scan", {"type": "object", "required": ["texts"], "properties": {"texts": {"type": "array"}}, "additionalProperties": False}),
    "sha256_text": _cap("sha256_text", "nist_abc", _TEXT),
    "text_units": _cap("text_units", "units", _TEXT),
    "crlf_roundtrip": _cap("crlf_roundtrip", "crlf_lines", _TEXT),
    "crlf_to_lf": _cap("crlf_to_lf", "lf_only", _TEXT),
    "csv_roundtrip": _cap("csv_roundtrip", "csv_rows", {"type": "object", "required": ["rows"], "properties": {"rows": {"type": "array"}}, "additionalProperties": False}),
    "csv_newline": _cap("csv_newline", "one_record", _TEXT),
    "json_text": _cap("json_text", "json_string", _TEXT),
    "duplicate_keys": _cap("duplicate_keys", "key_count", _TEXT),
    "canonical_json": _cap("canonical_json", "canonical_pair", {"type": "object", "required": ["left", "right"], "properties": {"left": {"type": "object"}, "right": {"type": "object"}}, "additionalProperties": False}),
    "xml_expanded": _cap("xml_expanded", "expanded_name", {"type": "object", "required": ["document"], "properties": {"document": {"type": "string"}}, "additionalProperties": False}),
    "xml_entities": _cap("xml_entities", "predefined_entities", {"type": "object", "required": ["document"], "properties": {"document": {"type": "string"}}, "additionalProperties": False}),
    "xml_unbalanced": _cap("xml_unbalanced", "parse_error", {"type": "object", "required": ["document"], "properties": {"document": {"type": "string"}}, "additionalProperties": False}),
    "framed_record": _cap("framed_record", "frame_sum", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "truncated_records": _cap("truncated_records", "cuts", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "oversize_length": _cap("oversize_length", "huge_length", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "float32_exactness": _cap("float32_exactness", "f32_table", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array"}}, "additionalProperties": False}),
    "decimal_text": _cap("decimal_text", "decimal_literal", _TEXT),
    "three_states": _cap("three_states", "state_table", {"type": "object", "required": ["present", "absent_key"], "properties": {"present": {"type": "object"}, "absent_key": {"type": "string"}}, "additionalProperties": False}),
    "protobuf_old_reader": _cap("protobuf_old_reader", "protobuf_wire_oracle", {"type": "object", "required": ["wire_hex"], "properties": {"wire_hex": {"type": "string"}}, "additionalProperties": False}),
    "schema_migrate": _cap("schema_migrate", "schema_v2_oracle", {"type": "object", "required": ["document"], "properties": {"document": {"type": "object"}}, "additionalProperties": False}),
    "schema_unknown_field": _cap("schema_unknown_field", "unknown_field_oracle", {"type": "object", "required": ["record", "known_fields"], "properties": {"record": {"type": "object"}, "known_fields": {"type": "array", "items": {"type": "string"}}}, "additionalProperties": False}),
    "cbor_roundtrip": _cap("cbor_roundtrip", "cbor_vector_oracle", {"type": "object", "required": ["document"], "properties": {"document": {"type": "object"}}, "additionalProperties": False}),
    "zlib_roundtrip": _cap("zlib_roundtrip", "payload_hash", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "zlib_corrupt": _cap("zlib_corrupt", "damaged", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "base64_bytes": _cap("base64_bytes", "b64_table", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "base64_reject": _cap("base64_reject", "bad_padding", _TEXT),
    "manifest_hash": _cap("manifest_hash", "stable_digest", {"type": "object", "required": ["document", "altered"], "properties": {"document": {"type": "object"}, "altered": {"type": "object"}}, "additionalProperties": False}),
    "magic_bytes": _cap("magic_bytes", "signature", {"type": "object", "required": ["name", "payload_hex"], "properties": {"name": {"type": "string"}, "payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "elf_header": _cap("elf_header", "elf_header_oracle", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "array_sum": _cap("array_sum", "total", {"type": "object", "required": ["values", "empty"], "properties": {"values": {"type": "array"}, "empty": {"type": "array"}}, "additionalProperties": False}),
    "array_minmax": _cap("array_minmax", "extremes", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array"}}, "additionalProperties": False}),
    "tokenize": _cap("tokenize", "token_vector", _TEXT),
    "ipv4_check": _cap("ipv4_check", "ip_module", {"type": "object", "required": ["addresses"], "properties": {"addresses": {"type": "array"}}, "additionalProperties": False}),
    "binary_float_gap": _cap("binary_float_gap", "decimal_gap", {"type": "object", "required": ["left", "right", "target"], "properties": {"left": {"type": "number"}, "right": {"type": "number"}, "target": {"type": "number"}}, "additionalProperties": False}),
    "duplicates": _cap("duplicates", "repeated", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array"}}, "additionalProperties": False}),
    "brackets": _cap("brackets", "bracket_pairs", {"type": "object", "required": ["texts"], "properties": {"texts": {"type": "array"}}, "additionalProperties": False}),
    "binary_insert": _cap("binary_insert", "sorted_values", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array"}}, "additionalProperties": False}),
    "arithmetic": _cap("arithmetic", "stated_value", {"type": "object", "required": ["expression"], "properties": {"expression": {"type": "string"}}, "additionalProperties": False}),
    "child_status": _cap("child_status", "exit_seven", {"type": "object", "required": ["exit_code"], "properties": {"exit_code": {"type": "integer", "minimum": 0, "maximum": 255}}, "additionalProperties": False}),
    "ipv6_reject": _cap("ipv6_reject", "two_compressions", {"type": "object", "required": ["address"], "properties": {"address": {"type": "string"}}, "additionalProperties": False}),
    "ipv6_prefix": _cap("ipv6_prefix", "stated_prefix", {"type": "object", "required": ["cidr"], "properties": {"cidr": {"type": "string"}}, "additionalProperties": False}),
    "threshold": _cap("threshold", "fever_rule", {"type": "object", "required": ["low", "high", "limit"], "properties": {"low": {"type": "number"}, "high": {"type": "number"}, "limit": {"type": "number"}}, "additionalProperties": False}),
    "l2_norm": _cap("l2_norm", "thirteen", {"type": "object", "required": ["components"], "properties": {"components": {"type": "array"}}, "additionalProperties": False}),
    "ratio": _cap("ratio", "stated_ratio", {"type": "object", "required": ["numerator", "denominator"], "properties": {"numerator": {"type": "integer"}, "denominator": {"type": "integer"}}, "additionalProperties": False}),
    "precision_recall": _cap("precision_recall", "rates", {"type": "object", "required": ["true_positive", "false_positive", "false_negative"], "properties": {"true_positive": {"type": "integer"}, "false_positive": {"type": "integer"}, "false_negative": {"type": "integer"}}, "additionalProperties": False}),
    "f1_score": _cap("f1_score", "harmonic", {"type": "object", "required": ["precision", "recall"], "properties": {"precision": {"type": "number"}, "recall": {"type": "number"}}, "additionalProperties": False}),
    "increment": _cap("increment", "counted", {"type": "object", "required": ["times"], "properties": {"times": {"type": "integer"}}, "additionalProperties": False}),
    "pearson": _cap("pearson", "correlation", {"type": "object", "required": ["left", "right"], "properties": {"left": {"type": "array"}, "right": {"type": "array"}}, "additionalProperties": False}),
    "acf_lag0": _cap("acf_lag0", "lag_identity", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array"}}, "additionalProperties": False}),
    "linear_integral": _cap("linear_integral", "half", {"type": "object", "required": ["panels"], "properties": {"panels": {"type": "integer", "minimum": 1}}, "additionalProperties": False}),
    "square_integral": _cap("square_integral", "one_third", {"type": "object", "required": ["panels"], "properties": {"panels": {"type": "integer", "minimum": 1}}, "additionalProperties": False}),
    "cosine_set": _cap("cosine_set", "axis_cosines", {"type": "object", "required": ["pairs"], "properties": {"pairs": {"type": "array"}}, "additionalProperties": False}),
    "confined": _cap("confined", "escapes", {"type": "object", "required": ["requested"], "properties": {"requested": {"type": "string"}}, "additionalProperties": False}),
    "request_log": _cap("request_log", "request_counts", {"type": "object", "required": ["successes", "failures"], "properties": {"successes": {"type": "integer"}, "failures": {"type": "integer"}}, "additionalProperties": False}),
    "stable_ages": _cap("stable_ages", "stable_age_records", {
        "type": "object", "required": ["records"],
        "properties": {"records": {"type": "array", "items": {
            "type": "object", "required": ["id", "age"],
            "properties": {"id": {"type": "string"}, "age": {"type": "integer"}},
            "additionalProperties": False,
        }}}, "additionalProperties": False,
    }),
    "stack_sequence": _cap("stack_sequence", "stack_state_machine", {
        "type": "object", "required": ["steps"],
        "properties": {"steps": {"type": "array", "items": {"type": "string"}}},
        "additionalProperties": False,
    }),

    "fifo_queue": _cap("fifo_queue", "fifo_queue_reference", {"type": "object", "required": ["steps"], "properties": {"steps": {"type": "array", "items": {"type": "string"}}}, "additionalProperties": False}),
    "bst_inorder": _cap("bst_inorder", "bst_inorder_reference", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array", "items": {"type": "integer"}}}, "additionalProperties": False}),
    "dfs_graph": _cap("dfs_graph", "dfs_graph_reference", {"type": "object", "required": ["nodes", "edges", "start"], "properties": {"nodes": {"type": "array", "items": {"type": "string"}}, "edges": {"type": "array", "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}}, "start": {"type": "string"}}, "additionalProperties": False}),
    "linked_list": _cap("linked_list", "linked_list_reference", {"type": "object", "required": ["operations"], "properties": {"operations": {"type": "array", "items": {"type": "object"}}}, "additionalProperties": False}),

    "dijkstra": _cap("dijkstra", "dijkstra_reference", {"type": "object", "required": ["nodes", "edges", "start", "target"], "properties": {"nodes": {"type": "array", "items": {"type": "string"}}, "edges": {"type": "array", "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": ["string", "number"]}}}, "start": {"type": "string"}, "target": {"type": "string"}}, "additionalProperties": False}),
    "avl_tree": _cap("avl_tree", "avl_tree_reference", {"type": "object", "required": ["values"], "properties": {"values": {"type": "array", "items": {"type": "integer"}}}, "additionalProperties": False}),
    "bellman_ford_cycle": _cap("bellman_ford_cycle", "bellman_ford_cycle_reference", {"type": "object", "required": ["nodes", "edges", "start"], "properties": {"nodes": {"type": "array", "items": {"type": "string"}}, "edges": {"type": "array", "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": ["string", "number"]}}}, "start": {"type": "string"}}, "additionalProperties": False}),
    "linear_search_complexity": _cap("linear_search_complexity", "linear_search_complexity_reference", {"type": "object", "required": ["sizes", "target"], "properties": {"sizes": {"type": "array", "items": {"type": "integer"}}, "target": {"type": "integer"}}, "additionalProperties": False}),
    "shortest_path": _cap("shortest_path", "shortest_path_reference", {
        "type": "object", "required": ["nodes", "edges", "start", "target"],
        "properties": {
            "nodes": {"type": "array", "items": {"type": "string"}},
            "edges": {"type": "array", "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}},
            "start": {"type": "string"}, "target": {"type": "string"},
        }, "additionalProperties": False,
    }),
    "matrix_multiply": _cap("matrix_multiply", "matrix_product_reference", {
        "type": "object", "required": ["left", "right"],
        "properties": {"left": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                       "right": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}},
        "additionalProperties": False,
    }),
    "determinant_3x3": _cap("determinant_3x3", "determinant_reference", {
        "type": "object", "required": ["matrix"],
        "properties": {"matrix": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}},
        "additionalProperties": False,
    }),
    "moving_average_c05": _cap("moving_average_c05", "moving_average_c05_reference", {
        "type": "object", "required": ["values", "window"],
        "properties": {"values": {"type": "array", "items": {"type": "number"}},
                       "window": {"type": "integer", "minimum": 1}},
        "additionalProperties": False,
    }),
}

REGISTRY["d09_ml_probe"] = _cap(
    "d09_ml_probe", "d09_ml_reference",
    {"type": "object", "required": ["case_id", "variant", "fixture"],
     "properties": {"case_id": {"type": "string", "pattern": "^MGL5-INF-04(0[1-9]|10|1[1-7]|1[89]|2[0-7]|2[89]|3[0-9]|4[0-9]|50)$"},
                    "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
                    "fixture": {"type": "object"}},
     "additionalProperties": False},
)

REGISTRY["c05_preflight_blocked"] = _cap(
    "c05_preflight_blocked", "c05_preflight_blocked_oracle",
    {"type": "object", "required": ["case_id", "blocker_code", "phase", "details"],
     "properties": {"case_id": {"type": "string"}, "blocker_code": {"type": "string"},
                    "phase": {"type": "string"}, "details": {"type": "string"}},
     "additionalProperties": False},
)

_ARCHIVE_SCHEMAS = {
    "zip_path_safety": {"type": "object", "required": ["entries"], "properties": {"entries": {"type": "array", "items": {"type": "object", "required": ["name", "data_hex"], "properties": {"name": {"type": "string"}, "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False}}}, "additionalProperties": False},
    "zip_crc": {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string", "minLength": 2, "pattern": "^([0-9a-fA-F]{2})+$"}}, "additionalProperties": False},
    "zip_duplicates": {"type": "object", "required": ["names", "payloads_hex"], "properties": {"names": {"type": "array", "items": {"type": "string"}}, "payloads_hex": {"type": "array", "items": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}}, "additionalProperties": False},
    "tar_offsets": {"type": "object", "required": ["entries"], "properties": {"entries": {"type": "array", "minItems": 3, "items": {"type": "object", "required": ["name", "data_hex"], "properties": {"name": {"type": "string"}, "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False}}}, "additionalProperties": False},
    "tar_truncated": {"type": "object", "required": ["first_hex", "second_hex", "cut_into_second"], "properties": {"first_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})+$"}, "second_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})+$"}, "cut_into_second": {"type": "integer", "minimum": 0}}, "additionalProperties": False},
    "gzip_crc": {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False},
}
_ARCHIVE_ORACLES = {"zip_path_safety": "archive_path", "zip_crc": "archive_zip_crc", "zip_duplicates": "archive_zip_duplicates", "tar_offsets": "archive_tar_offsets", "tar_truncated": "archive_tar_truncated", "gzip_crc": "archive_gzip_crc"}
for _archive_name, _archive_oracle in _ARCHIVE_ORACLES.items():
    REGISTRY[_archive_name] = _cap(_archive_name, _archive_oracle, _ARCHIVE_SCHEMAS[_archive_name])

REGISTRY["apk_inventory"] = _cap(
    "apk_inventory",
    "apk_inventory_independent",
    {
        "type": "object",
        "required": ["entries"],
        "properties": {
            "entries": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["name", "data_hex"],
                    "properties": {
                        "name": {"type": "string", "minLength": 1},
                        "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"},
                    },
                    "additionalProperties": False,
                },
            },
        },
        "additionalProperties": False,
    },
)

REGISTRY["zip_central_compare"] = _cap(
    "zip_central_compare",
    "zip_central_independent",
    {
        "type": "object",
        "required": ["entries", "tamper_central_name"],
        "properties": {
            "entries": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["name", "data_hex"],
                    "properties": {
                        "name": {"type": "string", "minLength": 1},
                        "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"},
                    },
                    "additionalProperties": False,
                },
            },
            "tamper_central_name": {"type": "boolean"},
        },
        "additionalProperties": False,
    },
)

REGISTRY["apk_signature_verify"] = _cap(
    "apk_signature_verify",
    "apk_signature_independent",
    {
        "type": "object",
        "required": ["entries", "signature_mode"],
        "properties": {
            "entries": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["name", "data_hex"],
                    "properties": {
                        "name": {"type": "string", "minLength": 1},
                        "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"},
                    },
                    "additionalProperties": False,
                },
            },
            "signature_mode": {"type": "string", "enum": ["valid", "invalid", "absent"]},
        },
        "additionalProperties": False,
    },
)

_FORMAT_SCHEMAS = {
    "sqlite_header": {"type": "object", "required": ["page_size"], "properties": {"page_size": {"type": "integer", "enum": [512, 1024, 2048, 4096, 8192, 16384, 32768, 65536]}}, "additionalProperties": False},
    "sqlite_integrity": {"type": "object", "required": ["corrupt", "values"], "properties": {"corrupt": {"type": "boolean"}, "values": {"type": "array", "items": {"type": "string"}}}, "additionalProperties": False},
    "wasm_header": {"type": "object", "required": ["magic_hex", "version"], "properties": {"magic_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2}){4}$"}, "version": {"type": "integer", "minimum": 0, "maximum": 4294967295}}, "additionalProperties": False},
    "png_chunks": {"type": "object", "required": ["chunks", "tamper_index"], "properties": {"chunks": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["type", "data_hex"], "properties": {"type": {"type": "string", "pattern": "^[A-Z]{4}$"}, "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False}}, "tamper_index": {"type": "integer", "minimum": -1, "maximum": 100}}, "additionalProperties": False},
    "unknown_format": {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string", "minLength": 2, "pattern": "^([0-9a-fA-F]{2})+$"}}, "additionalProperties": False},
    "block_entropy": {"type": "object", "required": ["payload_hex", "block_size"], "properties": {"payload_hex": {"type": "string", "minLength": 2, "pattern": "^([0-9a-fA-F]{2})+$"}, "block_size": {"type": "integer", "minimum": 1, "maximum": 1048576}}, "additionalProperties": False},
    "binary_diff": {"type": "object", "required": ["left_hex", "right_hex"], "properties": {"left_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}, "right_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False},
    "bounded_declared_size": {"type": "object", "required": ["declared_size", "payload_hex"], "properties": {"declared_size": {"type": "integer", "minimum": 0}, "payload_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False},
    "reproducible_structure": {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False},
    "jpeg_markers": {"type": "object", "required": ["segments", "truncate_last"], "properties": {"segments": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "object", "required": ["marker", "payload_hex"], "properties": {"marker": {"type": "string", "enum": ["DQT", "SOF0"]}, "payload_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})+$"}}, "additionalProperties": False}}, "truncate_last": {"type": "boolean"}}, "additionalProperties": False},
    "partial_recovery": {"type": "object", "required": ["header_hex", "payload_hex", "expected_magic_hex"], "properties": {"header_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})+$"}, "payload_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}, "expected_magic_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})+$"}}, "additionalProperties": False},
    "timestamp_provenance": {"type": "object", "required": ["metadata_timestamp", "filesystem_timestamp"], "properties": {"metadata_timestamp": {"type": "integer"}, "filesystem_timestamp": {"type": "integer"}}, "additionalProperties": False},
    "dependency_graph": {"type": "object", "required": ["root", "nodes", "edges"], "properties": {"root": {"type": "string"}, "nodes": {"type": "array", "items": {"type": "string"}, "uniqueItems": True}, "edges": {"type": "array", "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}}}, "additionalProperties": False},
    "protocol_version_diff": {"type": "object", "required": ["old_fields", "new_fields"], "properties": {"old_fields": {"type": "array", "items": {"type": "object", "required": ["name", "width", "offset"], "properties": {"name": {"type": "string"}, "width": {"type": "integer", "minimum": 1}, "offset": {"type": "integer", "minimum": 0}}, "additionalProperties": False}}, "new_fields": {"type": "array", "items": {"type": "object", "required": ["name", "width", "offset"], "properties": {"name": {"type": "string"}, "width": {"type": "integer", "minimum": 1}, "offset": {"type": "integer", "minimum": 0}}, "additionalProperties": False}}}, "additionalProperties": False},
    "section_overlaps": {"type": "object", "required": ["sections"], "properties": {"sections": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["name", "offset", "size"], "properties": {"name": {"type": "string"}, "offset": {"type": "integer", "minimum": 0}, "size": {"type": "integer", "minimum": 1}}, "additionalProperties": False}}}, "additionalProperties": False},
    "nested_zip_tar": {"type": "object", "required": ["entries"], "properties": {"entries": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["name", "data_hex"], "properties": {"name": {"type": "string"}, "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False}}}, "additionalProperties": False},
    "forensic_report": {"type": "object", "required": ["payload_hex", "declared_size", "stored_crc32", "sections"], "properties": {"payload_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}, "declared_size": {"type": "integer", "minimum": 0}, "stored_crc32": {"type": "integer", "minimum": 0, "maximum": 4294967295}, "sections": {"type": "array", "items": {"type": "object", "required": ["name", "offset", "size"], "properties": {"name": {"type": "string"}, "offset": {"type": "integer", "minimum": 0}, "size": {"type": "integer", "minimum": 1}}, "additionalProperties": False}}}, "additionalProperties": False},
    "seven_zip_list": {"type": "object", "required": ["entries"], "properties": {"entries": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["name", "data_hex"], "properties": {"name": {"type": "string", "minLength": 1}, "data_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False}}}, "additionalProperties": False},
    "seven_zip_missing_volume": {"type": "object", "required": ["payload_hex", "volume_size", "missing_part"], "properties": {"payload_hex": {"type": "string", "minLength": 2, "maxLength": 32768, "pattern": "^([0-9a-fA-F]{2})+$"}, "volume_size": {"type": "integer", "enum": [1024, 2048]}, "missing_part": {"type": "integer", "minimum": 1, "maximum": 99}}, "additionalProperties": False},
    "wasm_sections": {"type": "object", "required": ["sections", "truncate_index"], "properties": {"sections": {"type": "array", "maxItems": 100, "items": {"type": "object", "required": ["section_id", "payload_hex"], "properties": {"section_id": {"type": "integer", "minimum": 0, "maximum": 12}, "payload_hex": {"type": "string", "pattern": "^([0-9a-fA-F]{2})*$"}}, "additionalProperties": False}}, "truncate_index": {"type": "integer", "minimum": -1, "maximum": 99}}, "additionalProperties": False},
    "wasm_type_indices": {"type": "object", "required": ["type_count", "function_type_indices"], "properties": {"type_count": {"type": "integer", "minimum": 0}, "function_type_indices": {"type": "array", "items": {"type": "integer"}}}, "additionalProperties": False},
    "pdf_objects": {"type": "object", "required": ["references", "missing_object"], "properties": {"references": {"type": "array", "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "integer", "minimum": 0}}}, "missing_object": {"type": "integer", "minimum": 0}}, "additionalProperties": False},
    "pdf_xref": {"type": "object", "required": ["corrupt_object"], "properties": {"corrupt_object": {"type": "integer", "minimum": 0, "maximum": 2}}, "additionalProperties": False},
    "pdf_encryption_boundary": {"type": "object", "required": ["pdf_hex"], "properties": {"pdf_hex": {"type": "string", "minLength": 10, "pattern": "^([0-9a-fA-F]{2})+$"}}, "additionalProperties": False},
    "elf_symbol_tables": {"type": "object", "required": ["payload_hex", "require_complete"], "properties": {"payload_hex": {"type": "string", "minLength": 20, "maxLength": 32768, "pattern": "^([0-9a-fA-F]{2})+$"}, "require_complete": {"type": "boolean"}, "required_symbols": {"type": "array", "items": {"type": "string"}, "uniqueItems": True}}, "additionalProperties": False},
    "elf_host_compatibility": {"type": "object", "required": ["payload_hex", "native_machine"], "properties": {"payload_hex": {"type": "string", "minLength": 40, "pattern": "^([0-9a-fA-F]{2})+$"}, "native_machine": {"type": "integer", "minimum": 0, "maximum": 65535}}, "additionalProperties": False},
    "elf_section_layout": {"type": "object", "required": ["payload_hex", "include_load_segments"], "properties": {"payload_hex": {"type": "string", "minLength": 40, "maxLength": 32768, "pattern": "^([0-9a-fA-F]{2})+$"}, "include_load_segments": {"type": "boolean"}}, "additionalProperties": False},
    "elf_dynamic_dependencies": {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string", "minLength": 40, "maxLength": 32768, "pattern": "^([0-9a-fA-F]{2})+$"}}, "additionalProperties": False},
    "elf_rpath_runpath": {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string", "minLength": 40, "maxLength": 32768, "pattern": "^([0-9a-fA-F]{2})+$"}}, "additionalProperties": False},
    "pe_inspect": {"type": "object", "required": ["payload_hex", "mode"], "properties": {"payload_hex": {"type": "string", "minLength": 40, "maxLength": 32768, "pattern": "^([0-9a-fA-F]{2})+$"}, "mode": {"type": "string", "enum": ["header", "sections", "imports"]}}, "additionalProperties": False},
}
_FORMAT_ORACLES = {"sqlite_header": "sqlite_header_independent", "sqlite_integrity": "sqlite_integrity_independent", "wasm_header": "wasm_header_independent", "png_chunks": "png_chunks_independent", "unknown_format": "unknown_format_independent", "block_entropy": "block_entropy_independent", "binary_diff": "binary_diff_independent", "bounded_declared_size": "bounded_size_independent", "reproducible_structure": "reproducible_structure_independent", "jpeg_markers": "jpeg_markers_independent", "partial_recovery": "partial_recovery_independent", "timestamp_provenance": "timestamp_provenance_independent", "dependency_graph": "dependency_graph_independent", "protocol_version_diff": "protocol_version_diff_independent", "section_overlaps": "section_overlaps_independent", "nested_zip_tar": "nested_zip_tar_independent", "forensic_report": "forensic_report_independent", "seven_zip_list": "seven_zip_list_independent", "seven_zip_missing_volume": "seven_zip_missing_volume_independent", "wasm_sections": "wasm_sections_independent", "wasm_type_indices": "wasm_type_indices_independent", "pdf_objects": "pdf_objects_independent", "pdf_xref": "pdf_xref_independent", "pdf_encryption_boundary": "pdf_encryption_boundary_independent", "elf_symbol_tables": "elf_symbol_tables_independent", "elf_host_compatibility": "elf_host_compatibility_independent", "elf_section_layout": "elf_section_layout_independent", "elf_dynamic_dependencies": "elf_dynamic_dependencies_independent", "elf_rpath_runpath": "elf_rpath_runpath_independent", "pe_inspect": "pe_inspect_independent"}
for _format_name, _format_oracle in _FORMAT_ORACLES.items():
    REGISTRY[_format_name] = _cap(_format_name, _format_oracle, _FORMAT_SCHEMAS[_format_name])

ORACLES: dict[str, Callable[..., dict]] = {
    "ipaddress": cidr_bounds_oracle,
    "utf8_manual": d01_oracle.utf8_manual,
    "utf8_state_machine": d01_oracle.utf8_state_machine,
    "utf16_units": d01_oracle.utf16_units,
    "shifts": d01_oracle.shifts,
    "uint16_range": d01_oracle.uint16_range,
    "int16_range": d01_oracle.int16_range,
    "sign_bit": d01_oracle.sign_bit,
    "published_bits": d01_oracle.published_bits,
    "nan_bits": d01_oracle.nan_bits,
    "inf_signs": d01_oracle.inf_signs,
    "subnormal_bits": d01_oracle.subnormal_bits,
    "nfc_table": d01_oracle.nfc_table,
    "nfd_table": d01_oracle.nfd_table,
    "nfkc_table": d01_oracle.nfkc_table,
    "bom_visible": d01_oracle.bom_visible,
    "json_types": d01_oracle.json_types,
    "yaml_types_oracle": d01_oracle.yaml_types_oracle,
    "yaml_ambiguous_oracle": d01_oracle.yaml_ambiguous_oracle,
    "json_scan": d01_oracle.json_scan,
    "nist_abc": d01_oracle.nist_abc,
    "units": more_oracle.units,
    "crlf_lines": more_oracle.crlf_lines,
    "lf_only": more_oracle.lf_only,
    "csv_rows": more_oracle.csv_rows,
    "one_record": more_oracle.one_record,
    "json_string": more_oracle.json_string,
    "key_count": more_oracle.key_count,
    "canonical_pair": more_oracle.canonical_pair,
    "expanded_name": more_oracle.expanded_name,
    "predefined_entities": more_oracle.predefined_entities,
    "parse_error": more_oracle.parse_error,
    "frame_sum": more_oracle.frame_sum,
    "cuts": more_oracle.cuts,
    "huge_length": more_oracle.huge_length,
    "f32_table": more_oracle.f32_table,
    "decimal_literal": more_oracle.decimal_literal,
    "state_table": more_oracle.state_table,
    "protobuf_wire_oracle": more_oracle.protobuf_wire_oracle,
    "schema_v2_oracle": more_oracle.schema_v2_oracle,
    "unknown_field_oracle": more_oracle.unknown_field_oracle,
    "cbor_vector_oracle": more_oracle.cbor_vector_oracle,
    "payload_hash": more_oracle.payload_hash,
    "damaged": more_oracle.damaged,
    "b64_table": more_oracle.b64_table,
    "bad_padding": more_oracle.bad_padding,
    "stable_digest": more_oracle.stable_digest,
    "signature": more_oracle.signature,
    "elf_header_oracle": more_oracle.elf_header_oracle,
    "total": more_oracle.total,
    "extremes": more_oracle.extremes,
    "token_vector": more_oracle.token_vector,
    "ip_module": more_oracle.ip_module,
    "decimal_gap": more_oracle.decimal_gap,
    "repeated": batch3_oracle.repeated,
    "bracket_pairs": batch3_oracle.bracket_pairs,
    "sorted_values": batch3_oracle.sorted_values,
    "stated_value": batch3_oracle.stated_value,
    "exit_seven": batch3_oracle.exit_seven,
    "two_compressions": batch3_oracle.two_compressions,
    "stated_prefix": batch3_oracle.stated_prefix,
    "fever_rule": batch3_oracle.fever_rule,
    "thirteen": batch3_oracle.thirteen,
    "stated_ratio": batch3_oracle.stated_ratio,
    "rates": batch3_oracle.rates,
    "harmonic": batch3_oracle.harmonic,
    "counted": batch4_oracle.counted,
    "correlation": batch4_oracle.correlation,
    "lag_identity": batch4_oracle.lag_identity,
    "half": batch4_oracle.half,
    "one_third": batch4_oracle.one_third,
    "axis_cosines": batch4_oracle.axis_cosines,
    "escapes": batch4_oracle.escapes,
    "request_counts": batch4_oracle.request_counts,
    "stable_age_records": batch6_oracle.stable_ages_oracle,
    "fifo_queue_reference": batch6_oracle.fifo_queue_oracle,
    "bst_inorder_reference": batch6_oracle.bst_inorder_oracle,
    "dfs_graph_reference": batch6_oracle.dfs_graph_oracle,
    "linked_list_reference": batch6_oracle.linked_list_oracle,
    "stack_state_machine": batch6_oracle.stack_sequence_oracle,
    "shortest_path_reference": batch6_oracle.shortest_path_oracle,
    "dijkstra_reference": batch6_oracle.dijkstra_oracle,
    "avl_tree_reference": batch6_oracle.avl_tree_oracle,
    "bellman_ford_cycle_reference": batch6_oracle.bellman_ford_cycle_oracle,
    "linear_search_complexity_reference": batch6_oracle.linear_search_complexity_oracle,
    "matrix_product_reference": batch6_oracle.matrix_multiply_oracle,
    "determinant_reference": batch6_oracle.determinant_3x3_oracle,
    "moving_average_c05_reference": batch6_oracle.moving_average_oracle,
}

REGISTRY.update({
    "dex_header": _cap("dex_header", "dex_header_independent", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
    "dex_tables": _cap("dex_tables", "dex_tables_independent", {"type": "object", "required": ["payload_hex"], "properties": {"payload_hex": {"type": "string"}}, "additionalProperties": False}),
})

ORACLES["c05_preflight_blocked_oracle"] = c05_preflight_oracle.blocked_preflight_oracle
ORACLES.update({"archive_path": archive_oracle.path_oracle, "archive_zip_crc": archive_oracle.crc_oracle, "archive_zip_duplicates": archive_oracle.duplicate_oracle, "archive_tar_offsets": archive_oracle.tar_offsets_oracle, "archive_tar_truncated": archive_oracle.truncated_oracle, "archive_gzip_crc": archive_oracle.gzip_oracle})
ORACLES.update({"sqlite_header_independent": format_oracle.sqlite_header_oracle, "sqlite_integrity_independent": format_oracle.sqlite_integrity_oracle, "wasm_header_independent": format_oracle.wasm_header_oracle})
ORACLES["png_chunks_independent"] = format_oracle.png_chunks_oracle
ORACLES.update({"unknown_format_independent": format_oracle.unknown_format_oracle, "block_entropy_independent": format_oracle.block_entropy_oracle, "binary_diff_independent": format_oracle.binary_diff_oracle, "bounded_size_independent": format_oracle.bounded_size_oracle, "reproducible_structure_independent": format_oracle.reproducible_oracle})
ORACLES["jpeg_markers_independent"] = format_oracle.jpeg_markers_oracle
ORACLES.update({"partial_recovery_independent": format_oracle.partial_recovery_oracle, "timestamp_provenance_independent": format_oracle.timestamp_provenance_oracle, "dependency_graph_independent": format_oracle.dependency_graph_oracle})
ORACLES.update({"protocol_version_diff_independent": format_oracle.protocol_version_diff_oracle, "section_overlaps_independent": format_oracle.section_overlaps_oracle, "nested_zip_tar_independent": format_oracle.nested_zip_tar_oracle})
ORACLES["forensic_report_independent"] = format_oracle.forensic_report_oracle
ORACLES.update({"seven_zip_list_independent": archive_oracle.seven_zip_list_oracle, "seven_zip_missing_volume_independent": archive_oracle.seven_zip_missing_volume_oracle})
ORACLES.update({"wasm_sections_independent": format_oracle.wasm_sections_oracle, "wasm_type_indices_independent": format_oracle.wasm_type_indices_oracle})
ORACLES.update({"pdf_objects_independent": format_oracle.pdf_objects_oracle, "pdf_xref_independent": format_oracle.pdf_xref_oracle})
ORACLES["pdf_encryption_boundary_independent"] = format_oracle.pdf_encryption_boundary_oracle
ORACLES["elf_symbol_tables_independent"] = format_oracle.elf_symbol_tables_oracle
ORACLES["elf_host_compatibility_independent"] = format_oracle.elf_host_compatibility_oracle
ORACLES["elf_section_layout_independent"] = format_oracle.elf_section_layout_oracle
ORACLES["elf_dynamic_dependencies_independent"] = format_oracle.elf_dynamic_dependencies_oracle
ORACLES["elf_rpath_runpath_independent"] = format_oracle.elf_rpath_runpath_oracle
ORACLES["pe_inspect_independent"] = format_oracle.pe_inspect_oracle

ORACLES["d09_ml_reference"] = d09_ml_oracle.d09_ml_oracle
ORACLES["apk_inventory_independent"] = apk_inventory_oracle.apk_inventory_oracle
ORACLES["apk_signature_independent"] = apk_signature_oracle.apk_signature_oracle
ORACLES["zip_central_independent"] = zip_central_oracle.zip_central_compare_oracle

EXECUTORS: dict[str, Callable[..., dict]] = {
    "cidr_bounds": cidr_bounds,
    "utf8_roundtrip": d01_exec.utf8_roundtrip,
    "utf8_reject_invalid": d01_exec.utf8_reject_invalid,
    "utf16_encode": d01_exec.utf16_encode,
    "u32_endian": d01_exec.u32_endian,
    "uint16_bounds": d01_exec.uint16_bounds,
    "int16_values": d01_exec.int16_values,
    "twos_complement_16": d01_exec.twos_complement_16,
    "float_bits": lambda value, kind, reference: d01_exec.float_bits(value, kind),
    "nan_policy": d01_exec.nan_policy,
    "inf_policy": d01_exec.inf_policy,
    "subnormal_f32": d01_exec.subnormal_f32,
    "nfc_compare": d01_exec.nfc_compare,
    "nfd_decompose": d01_exec.nfd_decompose,
    "nfkc_compat": d01_exec.nfkc_compat,
    "bom_policy": d01_exec.bom_policy,
    "json_roundtrip": d01_exec.json_roundtrip,
    "yaml_types": d01_exec.yaml_types,
    "yaml_ambiguous": d01_exec.yaml_ambiguous,
    "json_reject": d01_exec.json_reject,
    "sha256_text": d01_exec.sha256_text,
    "text_units": more_exec.text_units,
    "crlf_roundtrip": more_exec.crlf_roundtrip,
    "crlf_to_lf": more_exec.crlf_to_lf,
    "csv_roundtrip": more_exec.csv_roundtrip,
    "csv_newline": more_exec.csv_newline,
    "json_text": more_exec.json_text,
    "duplicate_keys": more_exec.duplicate_keys,
    "canonical_json": more_exec.canonical_json,
    "xml_expanded": more_exec.xml_expanded,
    "xml_entities": more_exec.xml_entities,
    "xml_unbalanced": more_exec.xml_unbalanced,
    "framed_record": more_exec.framed_record,
    "truncated_records": more_exec.truncated_records,
    "oversize_length": more_exec.oversize_length,
    "float32_exactness": more_exec.float32_exactness,
    "decimal_text": more_exec.decimal_text,
    "three_states": more_exec.three_states,
    "protobuf_old_reader": more_exec.protobuf_old_reader,
    "schema_migrate": more_exec.schema_migrate,
    "schema_unknown_field": more_exec.schema_unknown_field,
    "cbor_roundtrip": more_exec.cbor_roundtrip,
    "zlib_roundtrip": more_exec.zlib_roundtrip,
    "zlib_corrupt": more_exec.zlib_corrupt,
    "base64_bytes": more_exec.base64_bytes,
    "base64_reject": more_exec.base64_reject,
    "manifest_hash": more_exec.manifest_hash,
    "magic_bytes": more_exec.magic_bytes,
    "elf_header": more_exec.elf_header,
    "array_sum": more_exec.array_sum,
    "array_minmax": more_exec.array_minmax,
    "tokenize": more_exec.tokenize,
    "ipv4_check": more_exec.ipv4_check,
    "binary_float_gap": more_exec.binary_float_gap,
    "duplicates": batch3_exec.duplicates,
    "brackets": batch3_exec.brackets,
    "binary_insert": batch3_exec.binary_insert,
    "arithmetic": batch3_exec.arithmetic,
    "child_status": batch3_exec.child_status,
    "ipv6_reject": batch3_exec.ipv6_reject,
    "ipv6_prefix": batch3_exec.ipv6_prefix,
    "threshold": batch3_exec.threshold,
    "l2_norm": batch3_exec.l2_norm,
    "ratio": batch3_exec.ratio,
    "precision_recall": batch3_exec.precision_recall,
    "f1_score": batch3_exec.f1_score,
    "increment": batch4_exec.increment,
    "pearson": batch4_exec.pearson,
    "acf_lag0": batch4_exec.acf_series,
    "linear_integral": batch4_exec.linear_integral,
    "square_integral": batch4_exec.square_integral,
    "cosine_set": batch4_exec.cosine_set,
    "confined": batch4_exec.confined,
    "request_log": batch4_exec.request_log,
    "stable_ages": batch6_exec.stable_ages,
    "fifo_queue": batch6_exec.fifo_queue,
    "bst_inorder": batch6_exec.bst_inorder,
    "dfs_graph": batch6_exec.dfs_graph,
    "linked_list": batch6_exec.linked_list,
    "stack_sequence": batch6_exec.stack_sequence,
    "shortest_path": batch6_exec.shortest_path,
    "dijkstra": batch6_exec.dijkstra,
    "avl_tree": batch6_exec.avl_tree,
    "bellman_ford_cycle": batch6_exec.bellman_ford_cycle,
    "linear_search_complexity": batch6_exec.linear_search_complexity,
    "matrix_multiply": batch6_exec.matrix_multiply,
    "determinant_3x3": batch6_exec.determinant_3x3,
    "moving_average_c05": batch6_exec.moving_average,
}

EXECUTORS["d09_ml_probe"] = d09_ml_exec.d09_ml_probe
EXECUTORS["apk_inventory"] = apk_inventory_exec.apk_inventory
EXECUTORS["apk_signature_verify"] = apk_signature_exec.apk_signature_verify
EXECUTORS["zip_central_compare"] = zip_central_exec.zip_central_compare

EXECUTORS.update({"zip_path_safety": archive_exec.zip_path_safety, "zip_crc": archive_exec.zip_crc, "zip_duplicates": archive_exec.zip_duplicates, "tar_offsets": archive_exec.tar_offsets, "tar_truncated": archive_exec.tar_truncated, "gzip_crc": archive_exec.gzip_crc})
EXECUTORS.update({"sqlite_header": format_exec.sqlite_header, "sqlite_integrity": format_exec.sqlite_integrity, "wasm_header": format_exec.wasm_header})
EXECUTORS["png_chunks"] = format_exec.png_chunks
EXECUTORS.update({"unknown_format": format_exec.unknown_format, "block_entropy": format_exec.block_entropy, "binary_diff": format_exec.binary_diff, "bounded_declared_size": format_exec.bounded_declared_size, "reproducible_structure": format_exec.reproducible_structure})
EXECUTORS["jpeg_markers"] = format_exec.jpeg_markers
EXECUTORS.update({"partial_recovery": format_exec.partial_recovery, "timestamp_provenance": format_exec.timestamp_provenance, "dependency_graph": format_exec.dependency_graph})
EXECUTORS.update({"protocol_version_diff": format_exec.protocol_version_diff, "section_overlaps": format_exec.section_overlaps, "nested_zip_tar": format_exec.nested_zip_tar})
EXECUTORS["forensic_report"] = format_exec.forensic_report
EXECUTORS.update({"seven_zip_list": archive_exec.seven_zip_list, "seven_zip_missing_volume": archive_exec.seven_zip_missing_volume})
EXECUTORS.update({"wasm_sections": format_exec.wasm_sections, "wasm_type_indices": format_exec.wasm_type_indices})
EXECUTORS.update({"pdf_objects": format_exec.pdf_objects, "pdf_xref": format_exec.pdf_xref})
EXECUTORS["pdf_encryption_boundary"] = format_exec.pdf_encryption_boundary
EXECUTORS["elf_symbol_tables"] = format_exec.elf_symbol_tables
EXECUTORS["elf_host_compatibility"] = format_exec.elf_host_compatibility
EXECUTORS["elf_section_layout"] = format_exec.elf_section_layout
EXECUTORS["elf_dynamic_dependencies"] = format_exec.elf_dynamic_dependencies
EXECUTORS["elf_rpath_runpath"] = format_exec.elf_rpath_runpath
EXECUTORS["pe_inspect"] = format_exec.pe_inspect

ORACLES.update({
    "dex_header_independent": format_oracle.dex_header_oracle,
    "dex_tables_independent": format_oracle.dex_tables_oracle,
})

EXECUTORS["c05_preflight_blocked"] = c05_preflight.blocked_preflight_probe

EXECUTORS.update({
    "dex_header": lambda payload_hex: format_exec.dex_inspect(payload_hex, "header"),
    "dex_tables": lambda payload_hex: format_exec.dex_inspect(payload_hex, "tables"),
})

for _name, _oracle_name, _schema in batch5_exec.SPECS:
    REGISTRY[_name] = _cap(_name, _oracle_name, _schema)
    EXECUTORS[_name] = getattr(batch5_exec, _name)
    ORACLES[_oracle_name] = getattr(batch5_oracle, _oracle_name)


def run(capability_id: str, arguments: dict) -> dict:
    if capability_id not in REGISTRY or capability_id not in EXECUTORS:
        raise KeyError(capability_id)
    return EXECUTORS[capability_id](**arguments)


# D03 source-grounded implementations. Source-omitted literals are explicitly
# recorded as fixture choices in d03_batch.py rather than attributed to source.
REGISTRY.update({
    "fibonacci_compare": _cap("fibonacci_compare", "fibonacci_independent", {"type":"object","required":["n"],"properties":{"n":{"type":"integer"}},"additionalProperties":False}),
    "knapsack_01": _cap("knapsack_01", "knapsack_independent", {"type":"object","required":["items","capacity"],"properties":{"capacity":{"type":"integer"},"items":{"type":"array","items":{"type":"object","required":["weight","value"],"properties":{"weight":{"type":"integer"},"value":{"type":"integer"}},"additionalProperties":False}}},"additionalProperties":False}),
    "email_syntax": _cap("email_syntax", "email_syntax_independent", {"type":"object","required":["addresses"],"properties":{"addresses":{"type":"array","items":{"type":"string"}}},"additionalProperties":False}),
    "optional_value": _cap("optional_value", "optional_value_independent", {"type":"object","required":["present","value","default"],"properties":{"present":{"type":"boolean"},"value":{"type":["string","null"]},"default":{"type":"string"}},"additionalProperties":False}),
    "read_cleanup": _cap("read_cleanup", "read_cleanup_independent", {"type":"object","required":["payload_hex","fail_read"],"properties":{"payload_hex":{"type":"string"},"fail_read":{"type":"boolean"}},"additionalProperties":False}),
    "finally_once": _cap("finally_once", "finally_once_independent", {"type":"object","required":["raise_error","message"],"properties":{"raise_error":{"type":"boolean"},"message":{"type":"string"}},"additionalProperties":False}),
    "raii_release": _cap("raii_release", "raii_release_independent", {"type":"object","required":["early_exit","payload_hex"],"properties":{"early_exit":{"type":"boolean"},"payload_hex":{"type":"string"}},"additionalProperties":False}),
    "nested_depth": _cap("nested_depth", "nested_depth_independent", {"type":"object","required":["depth","max_depth"],"properties":{"depth":{"type":"integer"},"max_depth":{"type":"integer"}},"additionalProperties":False}),
    "typed_assignment": _cap("typed_assignment", "typed_assignment_independent", {"type":"object","required":["source"],"properties":{"source":{"type":"string"}},"additionalProperties":False}),
})
ORACLES.update({
    "fibonacci_compare": d03_oracle.fibonacci_oracle,
    "knapsack_01": d03_oracle.knapsack_oracle,
    "email_syntax": d03_oracle.email_oracle,
    "optional_value": d03_oracle.optional_value_oracle,
    "read_cleanup": d03_oracle.cleanup_oracle,
    "finally_once": d03_oracle.finally_oracle,
    "raii_release": d03_oracle.raii_oracle,
    "nested_depth": d03_oracle.nested_depth_oracle,
    "typed_assignment": d03_oracle.typed_assignment_oracle,
    "fibonacci_independent": d03_oracle.fibonacci_oracle,
    "knapsack_independent": d03_oracle.knapsack_oracle,
    "email_syntax_independent": d03_oracle.email_oracle,
    "optional_value_independent": d03_oracle.optional_value_oracle,
    "read_cleanup_independent": d03_oracle.cleanup_oracle,
    "finally_once_independent": d03_oracle.finally_oracle,
    "raii_release_independent": d03_oracle.raii_oracle,
    "nested_depth_independent": d03_oracle.nested_depth_oracle,
    "typed_assignment_independent": d03_oracle.typed_assignment_oracle,
})
EXECUTORS.update({
    "fibonacci_compare": d03_exec.fibonacci_compare,
    "knapsack_01": d03_exec.knapsack_01,
    "email_syntax": d03_exec.email_syntax,
    "optional_value": d03_exec.optional_value,
    "read_cleanup": d03_exec.read_cleanup,
    "finally_once": d03_exec.finally_once,
    "raii_release": d03_exec.raii_release,
    "nested_depth": d03_exec.nested_depth_probe,
    "typed_assignment": d03_exec.typed_assignment,
})


# D03 engineering cases 0131-0150. Case 0142 is already implemented by
# the confined capability and retains its original controls.
_D03_ENGINEERING = {
    "race_counter": ({"type":"object","required":["threads","increments","repetitions"],"properties":{"threads":{"type":"integer"},"increments":{"type":"integer"},"repetitions":{"type":"integer"}},"additionalProperties":False}, "race_counter_independent", d03_engineering_exec.race_counter, d03_engineering_oracle.race_counter_oracle),
    "deadlock_probe": ({"type":"object","required":["timeout_seconds"],"properties":{"timeout_seconds":{"type":"number"}},"additionalProperties":False}, "deadlock_independent", d03_engineering_exec.deadlock_probe, d03_engineering_oracle.deadlock_oracle),
    "mutex_section": ({"type":"object","required":["workers","iterations"],"properties":{"workers":{"type":"integer"},"iterations":{"type":"integer"}},"additionalProperties":False}, "mutex_independent", d03_engineering_exec.mutex_section, d03_engineering_oracle.mutex_oracle),
    "atomic_counter": ({"type":"object","required":["workers","increments"],"properties":{"workers":{"type":"integer"},"increments":{"type":"integer"}},"additionalProperties":False}, "atomic_independent", d03_engineering_exec.atomic_counter, d03_engineering_oracle.atomic_oracle),
    "producer_consumer": ({"type":"object","required":["messages","queue_capacity"],"properties":{"messages":{"type":"integer"},"queue_capacity":{"type":"integer"}},"additionalProperties":False}, "producer_consumer_independent", d03_engineering_exec.producer_consumer, d03_engineering_oracle.queue_oracle),
    "immutable_sharing": ({"type":"object","required":["readers","values"],"properties":{"readers":{"type":"integer"},"values":{"type":"array","items":{"type":"integer"}}},"additionalProperties":False}, "immutable_independent", d03_engineering_exec.immutable_sharing, d03_engineering_oracle.immutable_oracle),
    "api_contract": ({"type":"object","required":["payload"],"properties":{"payload":{"type":"object"}},"additionalProperties":False}, "api_contract_independent", d03_engineering_exec.api_contract, d03_engineering_oracle.api_oracle),
    "idempotent_operation": ({"type":"object","required":["key","payload","repeats"],"properties":{"key":{"type":"string"},"payload":{"type":"object"},"repeats":{"type":"integer"}},"additionalProperties":False}, "idempotency_independent", d03_engineering_exec.idempotent_operation, d03_engineering_oracle.idempotency_oracle),
    "paginate": ({"type":"object","required":["total","page_size"],"properties":{"total":{"type":"integer"},"page_size":{"type":"integer"}},"additionalProperties":False}, "pagination_independent", d03_engineering_exec.paginate, d03_engineering_oracle.pagination_oracle),
    "validate_inputs": ({"type":"object","required":["values"],"properties":{"values":{"type":"array"}},"additionalProperties":False}, "validation_independent", d03_engineering_exec.validate_inputs, d03_engineering_oracle.validation_oracle),
    "sql_parameterization": ({"type":"object","required":["payload"],"properties":{"payload":{"type":"string"}},"additionalProperties":False}, "sql_parameterization_independent", d03_engineering_exec.sql_parameterization, d03_engineering_oracle.sql_oracle),
    "path_traversal": ({"type":"object","required":["requested"],"properties":{"requested":{"type":"string"}},"additionalProperties":False}, "path_traversal_independent", d03_engineering_exec.path_traversal, d03_engineering_oracle.path_oracle),
    "refactor_equivalence": ({"type":"object","required":["count","seed"],"properties":{"count":{"type":"integer"},"seed":{"type":"integer"}},"additionalProperties":False}, "refactor_independent", d03_engineering_exec.refactor_equivalence, d03_engineering_oracle.refactor_oracle),
    "modular_design": ({"type":"object","required":["values"],"properties":{"values":{"type":"array"}},"additionalProperties":False}, "modular_design_independent", d03_engineering_exec.modular_design, d03_engineering_oracle.modular_oracle),
    "mutation_suite": ({"type":"object","required":["variant"],"properties":{"variant":{"type":"string","enum":["standard","one_mutant","boundary"]}},"additionalProperties":False}, "mutation_suite_independent", d03_engineering_exec.mutation_suite, d03_engineering_oracle.mutation_suite_oracle),
    "integration_flow": ({"type":"object","required":["name","email"],"properties":{"name":{"type":"string"},"email":{"type":"string"}},"additionalProperties":False}, "integration_flow_independent", d03_engineering_exec.integration_flow, d03_engineering_oracle.integration_oracle),
    "acceptance_user": ({"type":"object","required":["name","email","consent"],"properties":{"name":{"type":"string"},"email":{"type":"string"},"consent":{"type":"boolean"}},"additionalProperties":False}, "acceptance_independent", d03_engineering_exec.acceptance_user, d03_engineering_oracle.acceptance_oracle),
    "fuzz_parser": ({"type":"object","required":["iterations","seed"],"properties":{"iterations":{"type":"integer"},"seed":{"type":"integer"}},"additionalProperties":False}, "fuzz_independent", d03_engineering_exec.fuzz_parser, d03_engineering_oracle.fuzz_oracle),
    "mutation_detection": ({"type":"object","required":["mutant_delta"],"properties":{"mutant_delta":{"type":"integer"}},"additionalProperties":False}, "mutation_detection_independent", d03_engineering_exec.mutation_detection, d03_engineering_oracle.mutation_detection_oracle),
    "reproducible_build": ({"type":"object","required":["source_text","commit_id"],"properties":{"source_text":{"type":"string"},"commit_id":{"type":"string"},"perturb_second":{"type":"boolean"}},"additionalProperties":False}, "reproducible_build_independent", d03_engineering_exec.reproducible_build, d03_engineering_oracle.reproducible_oracle),
}
for _case_name, (_schema, _oracle_name, _executor, _oracle) in _D03_ENGINEERING.items():
    REGISTRY[_case_name] = _cap(_case_name, _oracle_name, _schema)
    EXECUTORS[_case_name] = _executor
    ORACLES[_oracle_name] = _oracle
    ORACLES[_case_name] = _oracle


_D04_COMPILER_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["compiler_frontend"] = _cap(
    "compiler_frontend", "compiler_frontend_independent", _D04_COMPILER_SCHEMA
)
EXECUTORS["compiler_frontend"] = d04_compiler_exec.compiler_frontend
ORACLES["compiler_frontend_independent"] = d04_compiler_oracle.compiler_frontend_oracle


_D04_BACKEND_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["compiler_backend"] = _cap(
    "compiler_backend", "compiler_backend_independent", _D04_BACKEND_SCHEMA
)
EXECUTORS["compiler_backend"] = d04_backend_exec.compiler_backend
ORACLES["compiler_backend_independent"] = d04_backend_oracle.compiler_backend_oracle


_D04_RUNTIME_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["compiler_runtime"] = _cap(
    "compiler_runtime", "compiler_runtime_independent", _D04_RUNTIME_SCHEMA
)
EXECUTORS["compiler_runtime"] = d04_runtime_exec.compiler_runtime
ORACLES["compiler_runtime_independent"] = d04_runtime_oracle.compiler_runtime_oracle


_D05_OS_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-02(0[1-9]|10|1[1-9]|18|21|22|23|20|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d05_os_probe"] = _cap(
    "d05_os_probe", "d05_os_probe_independent", _D05_OS_SCHEMA
)
EXECUTORS["d05_os_probe"] = d05_exec.os_probe
ORACLES["d05_os_probe_independent"] = d05_oracle.os_probe_oracle
ORACLES["d05_os_probe"] = d05_oracle.os_probe_oracle


_D06_DNS_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-02(57|58|59|60|61|62|63)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "properties": {"timeout_seconds": {"type": "number", "minimum": 0.05, "maximum": 1.0}},
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d06_dns_probe"] = _cap(
    "d06_dns_probe", "d06_dns_probe_independent", _D06_DNS_SCHEMA
)
EXECUTORS["d06_dns_probe"] = d06_dns_exec.dns_probe
ORACLES["d06_dns_probe_independent"] = d06_dns_oracle.dns_probe_oracle
ORACLES["d06_dns_probe"] = d06_dns_oracle.dns_probe_oracle



_D06_TCP_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "const": "MGL5-INF-0265"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "properties": {"timeout_seconds": {"type": "number", "minimum": 0.05, "maximum": 1.0}},
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d06_tcp_refused"] = _cap(
    "d06_tcp_refused", "d06_tcp_refused_independent", _D06_TCP_SCHEMA
)
EXECUTORS["d06_tcp_refused"] = d06_tcp_exec.tcp_refused_probe
ORACLES["d06_tcp_refused_independent"] = d06_tcp_oracle.tcp_refused_oracle
ORACLES["d06_tcp_refused"] = d06_tcp_oracle.tcp_refused_oracle

_D06_TCP_TIMEOUT_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "const": "MGL5-INF-0266"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": ["seed", "timeout_budget", "timeout_mode", "target_mode"],
            "properties": {
                "seed": {"type": "integer", "const": 266},
                "timeout_budget": {"type": "integer", "const": 0},
                "timeout_mode": {"type": "string", "const": "UNLIMITED"},
                "target_mode": {"type": "string", "enum": ["FILTERED", "CLOSED", "LISTENING"]},
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d06_tcp_timeout"] = _cap(
    "d06_tcp_timeout", "d06_tcp_timeout_independent", _D06_TCP_TIMEOUT_SCHEMA
)
EXECUTORS["d06_tcp_timeout"] = d06_tcp_timeout_exec.tcp_timeout_probe
ORACLES["d06_tcp_timeout_independent"] = d06_tcp_timeout_oracle.tcp_timeout_oracle
ORACLES["d06_tcp_timeout"] = d06_tcp_timeout_oracle.tcp_timeout_oracle

_D06_TCP_HANDSHAKE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "const": "MGL5-INF-0264"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": ["seed", "timeout_seconds"],
            "properties": {
                "seed": {"type": "integer", "const": 264},
                "timeout_seconds": {"type": "number", "minimum": 0.2, "maximum": 5.0},
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d06_tcp_handshake"] = _cap(
    "d06_tcp_handshake", "d06_tcp_handshake_independent", _D06_TCP_HANDSHAKE_SCHEMA
)
EXECUTORS["d06_tcp_handshake"] = d06_tcp_handshake_exec.tcp_handshake_probe
ORACLES["d06_tcp_handshake_independent"] = d06_tcp_handshake_oracle.tcp_handshake_oracle
ORACLES["d06_tcp_handshake"] = d06_tcp_handshake_oracle.tcp_handshake_oracle

_D06_IP_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-025[1-6]$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d06_ip_probe"] = _cap(
    "d06_ip_probe", "d06_ip_probe_independent", _D06_IP_SCHEMA
)
EXECUTORS["d06_ip_probe"] = d06_ip_exec.ip_probe
ORACLES["d06_ip_probe_independent"] = d06_ip_oracle.ip_probe_oracle
ORACLES["d06_ip_probe"] = d06_ip_oracle.ip_probe_oracle

_D06_QUEUE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-029[5-9]$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d06_queue_probe"] = _cap(
    "d06_queue_probe", "d06_queue_probe_independent", _D06_QUEUE_SCHEMA
)
EXECUTORS["d06_queue_probe"] = d06_queue_exec.queue_probe
ORACLES["d06_queue_probe_independent"] = d06_queue_oracle.queue_probe_oracle
ORACLES["d06_queue_probe"] = d06_queue_oracle.queue_probe_oracle

_D07_DURABILITY_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(3[1-4]|3[6-8])$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d07_durability_probe"] = _cap(
    "d07_durability_probe", "d07_durability_probe_independent", _D07_DURABILITY_SCHEMA
)
EXECUTORS["d07_durability_probe"] = d07_durability_exec.durability_probe
ORACLES["d07_durability_probe_independent"] = d07_durability_oracle.durability_probe_oracle
ORACLES["d07_durability_probe"] = d07_durability_oracle.durability_probe_oracle

_D07_DOCUMENT_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(4[0-9]|50)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d07_document_probe"] = _cap(
    "d07_document_probe", "d07_document_probe_independent", _D07_DOCUMENT_SCHEMA
)
EXECUTORS["d07_document_probe"] = d07_document_exec.document_probe
ORACLES["d07_document_probe_independent"] = d07_document_oracle.document_probe_oracle
ORACLES["d07_document_probe"] = d07_document_oracle.document_probe_oracle

_D10_GIT_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "const": "MGL5-INF-0451"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": ["seed"],
            "properties": {"seed": {"type": "integer", "const": 451}},
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d10_git_repo_init"] = _cap(
    "d10_git_repo_init", "d10_git_repo_init_independent", _D10_GIT_SCHEMA
)
EXECUTORS["d10_git_repo_init"] = d10_git_exec.git_probe
ORACLES["d10_git_repo_init_independent"] = d10_git_oracle.git_probe_oracle
ORACLES["d10_git_repo_init"] = d10_git_oracle.git_probe_oracle

_D10_GIT_OPERATIONS_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-045[2-4]$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": ["seed"],
            "properties": {
                "seed": {"type": "integer", "enum": [452, 453, 454]},
                "author_name": {"type": "string"},
                "author_email": {"type": "string"},
                "message": {"type": "string", "minLength": 1},
                "before_content_hex": {"type": "string", "pattern": "^(?:[0-9a-f]{2})*$"},
                "after_content_hex": {"type": "string", "pattern": "^(?:[0-9a-f]{2})*$"},
                "branch_name": {"type": "string", "minLength": 1},
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d10_git_operations"] = _cap(
    "d10_git_operations", "d10_git_operations_independent", _D10_GIT_OPERATIONS_SCHEMA
)
EXECUTORS["d10_git_operations"] = d10_git_exec.git_operations_probe
ORACLES["d10_git_operations_independent"] = d10_git_oracle.git_operations_oracle
ORACLES["d10_git_operations"] = d10_git_oracle.git_operations_oracle

_D10_GIT_SIGN_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"const": "MGL5-INF-0467"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": [
                "seed", "signer_email", "message",
                "authorized_signing_key_pem", "signing_key_pem",
            ],
            "properties": {
                "seed": {"const": 467},
                "signer_email": {"const": "c05-fixture@example.invalid"},
                "message": {"type": "string", "minLength": 1, "maxLength": 256},
                "authorized_signing_key_pem": {
                    "type": "string", "pattern": "^-----BEGIN OPENSSH PRIVATE KEY-----"
                },
                "signing_key_pem": {
                    "type": "string", "pattern": "^-----BEGIN OPENSSH PRIVATE KEY-----"
                },
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d10_git_sign_probe"] = _cap(
    "d10_git_sign_probe", "d10_git_sign_independent", _D10_GIT_SIGN_SCHEMA
)
EXECUTORS["d10_git_sign_probe"] = d10_git_sign_exec.git_sign_probe
ORACLES["d10_git_sign_independent"] = d10_git_sign_oracle.git_sign_oracle
ORACLES["d10_git_sign_probe"] = d10_git_sign_oracle.git_sign_oracle

_D10_HISTORY_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-04(55|56|57|58|60|61|62)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": ["seed"],
            "properties": {
                "seed": {"type": "integer"},
                "ahead": {"type": "integer"},
                "diverge": {"type": "boolean"},
                "resolve": {"type": "string"},
                "start_merge": {"type": "boolean"},
                "abort": {"type": "boolean"},
                "unique": {"type": "boolean"},
                "missing_upstream": {"type": "boolean"},
                "conflict": {"type": "boolean"},
                "blank": {"type": "boolean"},
                "dirty": {"type": "boolean"},
                "empty_start": {"type": "boolean"},
                "mode": {"type": "string"},
                "steps": {"type": "integer"},
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d10_history_probe"] = _cap(
    "d10_history_probe", "d10_history_probe_independent", _D10_HISTORY_SCHEMA
)
EXECUTORS["d10_history_probe"] = d10_history_exec.history_probe
ORACLES["d10_history_probe_independent"] = d10_history_oracle.history_probe_oracle
ORACLES["d10_history_probe"] = d10_history_oracle.history_probe_oracle

_D10_OBJECT_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-04(72|73|74|75|76|77|78)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": ["seed"],
            "properties": {
                "seed": {"type": "integer"},
                "present": {"type": "boolean"},
                "empty": {"type": "boolean"},
                "advance": {"type": "boolean"},
                "update": {"type": "boolean"},
                "follow": {"type": "boolean"},
                "missing": {"type": "boolean"},
                "lines": {"type": "integer"},
                "corrupt": {"type": "boolean"},
                "delete": {"type": "boolean"},
                "depth": {"type": "integer"},
                "deepen": {"type": "boolean"},
                "mirror": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d10_object_probe"] = _cap(
    "d10_object_probe", "d10_object_probe_independent", _D10_OBJECT_SCHEMA
)
EXECUTORS["d10_object_probe"] = d10_object_exec.object_probe
ORACLES["d10_object_probe_independent"] = d10_object_oracle.object_probe_oracle
ORACLES["d10_object_probe"] = d10_object_oracle.object_probe_oracle

_D10_RECOVER_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-04(59|63|64|65|66|68|69)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "required": ["seed"],
            "properties": {
                "seed": {"type": "integer"},
                "rebase": {"type": "boolean"},
                "abort": {"type": "boolean"},
                "confirm": {"type": "boolean"},
                "checkpoint": {"type": "boolean"},
                "save": {"type": "boolean"},
                "dirty": {"type": "boolean"},
                "span": {"type": "integer"},
                "culprit": {"type": "integer"},
                "inverted": {"type": "boolean"},
                "annotated": {"type": "boolean"},
                "minimal_message": {"type": "boolean"},
                "hook": {"type": "boolean"},
                "malformed": {"type": "boolean"},
                "pattern": {"type": "string"},
                "negate": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d10_recover_probe"] = _cap(
    "d10_recover_probe", "d10_recover_probe_independent", _D10_RECOVER_SCHEMA
)
EXECUTORS["d10_recover_probe"] = d10_recover_exec.recover_probe
ORACLES["d10_recover_probe_independent"] = d10_recover_oracle.recover_probe_oracle
ORACLES["d10_recover_probe"] = d10_recover_oracle.recover_probe_oracle

_D06_HTTP_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-02(72|73|74|75|76|77|78|79|80)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {
            "type": "object",
            "properties": {"timeout_seconds": {"type": "number", "minimum": 0.5, "maximum": 5.0}},
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}
REGISTRY["d06_http_probe"] = _cap(
    "d06_http_probe", "d06_http_probe_independent", _D06_HTTP_SCHEMA
)
EXECUTORS["d06_http_probe"] = d06_http_exec.http_probe
ORACLES["d06_http_probe_independent"] = d06_http_oracle.http_probe_oracle
ORACLES["d06_http_probe"] = d06_http_oracle.http_probe_oracle


_D07_DATABASE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(01|02|03|04|05|06|07|09)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d07_database_probe"] = _cap(
    "d07_database_probe", "d07_database_probe_independent", _D07_DATABASE_SCHEMA
)
EXECUTORS["d07_database_probe"] = d07_database_exec.database_probe
ORACLES["d07_database_probe_independent"] = d07_database_oracle.database_probe_oracle
ORACLES["d07_database_probe"] = d07_database_oracle.database_probe_oracle


_D07_ADVANCED_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(1[0-9]|20|21)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d07_advanced_probe"] = _cap(
    "d07_advanced_probe", "d07_advanced_probe_independent", _D07_ADVANCED_SCHEMA
)
EXECUTORS["d07_advanced_probe"] = d07_advanced_exec.advanced_database_probe
ORACLES["d07_advanced_probe_independent"] = d07_advanced_oracle.advanced_database_oracle
ORACLES["d07_advanced_probe"] = d07_advanced_oracle.advanced_database_oracle

_D07_STORAGE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(22|23|24|25|26|27|28|29|30|35|39)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d07_storage_probe"] = _cap(
    "d07_storage_probe", "d07_storage_probe_independent", _D07_STORAGE_SCHEMA
)
EXECUTORS["d07_storage_probe"] = d07_storage_exec.storage_probe
ORACLES["d07_storage_probe_independent"] = d07_storage_oracle.storage_oracle
ORACLES["d07_storage_probe"] = d07_storage_oracle.storage_oracle


_TLS_SCHEMA = {
    "type": "object",
    "required": [
        "fixture_id", "hostname", "client_min_version", "client_max_version",
        "server_min_version", "server_max_version",
    ],
    "properties": {
        "fixture_id": {
            "type": "string",
            "enum": ["valid", "expired", "wrong_host", "wildcard", "untrusted"],
        },
        "hostname": {"type": "string", "minLength": 1},
        "client_min_version": {"type": "string", "enum": ["TLS1.2", "TLS1.3"]},
        "client_max_version": {"type": "string", "enum": ["TLS1.2", "TLS1.3"]},
        "server_min_version": {"type": "string", "enum": ["TLS1.2", "TLS1.3"]},
        "server_max_version": {"type": "string", "enum": ["TLS1.2", "TLS1.3"]},
    },
    "additionalProperties": False,
}
REGISTRY["d06_tls_probe"] = _cap("d06_tls_probe", "d06_tls_independent", _TLS_SCHEMA)
EXECUTORS["d06_tls_probe"] = d06_tls_exec.tls_probe
ORACLES["d06_tls_independent"] = d06_tls_oracle.tls_probe_oracle



_D08_CONFINE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(81|82|83|86|87|90|92)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d08_confine_probe"] = _cap(
    "d08_confine_probe", "d08_confine_probe_independent", _D08_CONFINE_SCHEMA
)
EXECUTORS["d08_confine_probe"] = d08_confine_exec.confine_probe
ORACLES["d08_confine_probe_independent"] = d08_confine_oracle.confine_probe_oracle
ORACLES["d08_confine_probe"] = d08_confine_oracle.confine_probe_oracle

_D08_POLICY_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(79|80|84|85|88|93|96|98)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d08_policy_probe"] = _cap(
    "d08_policy_probe", "d08_policy_probe_independent", _D08_POLICY_SCHEMA
)
EXECUTORS["d08_policy_probe"] = d08_policy_exec.policy_probe
ORACLES["d08_policy_probe_independent"] = d08_policy_oracle.policy_probe_oracle
ORACLES["d08_policy_probe"] = d08_policy_oracle.policy_probe_oracle

_D08_GUARD_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-(0389|0391|0394|0395|0397|0399|0400)$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d08_guard_probe"] = _cap(
    "d08_guard_probe", "d08_guard_probe_independent", _D08_GUARD_SCHEMA
)
EXECUTORS["d08_guard_probe"] = d08_guard_exec.guard_probe
ORACLES["d08_guard_probe_independent"] = d08_guard_oracle.guard_probe_oracle
ORACLES["d08_guard_probe"] = d08_guard_oracle.guard_probe_oracle

_D08_SECURITY_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "pattern": "^MGL5-INF-03(5[1-9]|6[0-9]|7[0-8])$"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d08_security_probe"] = _cap(
    "d08_security_probe", "d08_security_probe_independent", _D08_SECURITY_SCHEMA
)
EXECUTORS["d08_security_probe"] = d08_security_exec.security_probe
ORACLES["d08_security_probe_independent"] = d08_security_oracle.security_probe_oracle


_D15_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
for _number in range(701, 751):
    _capability_id = f"d15_meta_{_number:04d}"
    _oracle_id = f"{_capability_id}_independent"
    _schema = {
        **_D15_SCHEMA,
        "properties": {
            **_D15_SCHEMA["properties"],
            "case_id": {"type": "string", "const": f"MGL5-INF-{_number:04d}"},
        },
    }
    REGISTRY[_capability_id] = _cap(_capability_id, _oracle_id, _schema)
    EXECUTORS[_capability_id] = getattr(d15_meta_exec, f"d15_{_number:04d}")
    ORACLES[_oracle_id] = getattr(d15_meta_oracle, f"d15_{_number:04d}_oracle")

for _number in range(751, 761):
    _capability_id = f"d16_eval_{_number:04d}"
    _oracle_id = f"{_capability_id}_independent"
    _schema = {
        **_D15_SCHEMA,
        "properties": {
            **_D15_SCHEMA["properties"],
            "case_id": {"type": "string", "const": f"MGL5-INF-{_number:04d}"},
        },
    }
    REGISTRY[_capability_id] = _cap(_capability_id, _oracle_id, _schema)
    EXECUTORS[_capability_id] = getattr(d16_eval_exec, f"d16_{_number:04d}")
    ORACLES[_oracle_id] = getattr(d16_eval_oracle, f"d16_{_number:04d}_oracle")

_D16_V4_PENDING = (761, 762, 766, 767, 768, 769, 770, 771, 772, 773, 774, 775, 776, 777, 778, 779, 780, 781, 782, 783, 784, 785, 786, 787, 788, 789, 790, 791, 792, 793, 794, 795, 796, 797, 798, 799, 800)
for _number in _D16_V4_PENDING:
    _capability_id = f"d16_eval_{_number:04d}"
    _oracle_id = f"{_capability_id}_independent"
    _schema = {
        **_D15_SCHEMA,
        "properties": {
            **_D15_SCHEMA["properties"],
            "case_id": {"type": "string", "const": f"MGL5-INF-{_number:04d}"},
        },
    }
    REGISTRY[_capability_id] = _cap(_capability_id, _oracle_id, _schema)
    EXECUTORS[_capability_id] = getattr(d16_eval_exec, f"d16_{_number:04d}")
    ORACLES[_oracle_id] = getattr(d16_eval_oracle, f"d16_{_number:04d}_oracle")

_D11_ORCHESTRATION_SCHEMA = {
    "type":"object",
    "required":["case_id","variant","fixture"],
    "properties":{
        "case_id":{"type":"string","enum":["MGL5-INF-0501","MGL5-INF-0504","MGL5-INF-0506","MGL5-INF-0507","MGL5-INF-0508","MGL5-INF-0509","MGL5-INF-0511","MGL5-INF-0529","MGL5-INF-0512","MGL5-INF-0513","MGL5-INF-0514","MGL5-INF-0515","MGL5-INF-0516","MGL5-INF-0517","MGL5-INF-0518","MGL5-INF-0519","MGL5-INF-0520","MGL5-INF-0524","MGL5-INF-0526","MGL5-INF-0527","MGL5-INF-0528","MGL5-INF-0530","MGL5-INF-0531","MGL5-INF-0532","MGL5-INF-0533","MGL5-INF-0534","MGL5-INF-0535","MGL5-INF-0536","MGL5-INF-0537","MGL5-INF-0538","MGL5-INF-0539","MGL5-INF-0540","MGL5-INF-0541","MGL5-INF-0542","MGL5-INF-0543","MGL5-INF-0544","MGL5-INF-0545","MGL5-INF-0546","MGL5-INF-0547","MGL5-INF-0548","MGL5-INF-0549","MGL5-INF-0550","MGL5-INF-0502","MGL5-INF-0505","MGL5-INF-0510","MGL5-INF-0521","MGL5-INF-0522","MGL5-INF-0523","MGL5-INF-0525"]},
        "variant":{"type":"string","enum":["normal","negative","boundary"]},
        "fixture":{"type":"object","required":["seed"],"properties":{"seed":{"type":"integer"}},"additionalProperties":True},
    },
    "additionalProperties":False,
}
REGISTRY["d11_orchestration_probe"] = _cap("d11_orchestration_probe","d11_orchestration_probe_independent",_D11_ORCHESTRATION_SCHEMA)
EXECUTORS["d11_orchestration_probe"] = d11_orchestration_exec.orchestration_probe
ORACLES["d11_orchestration_probe_independent"] = d11_orchestration_oracle.orchestration_oracle

# D14 adaptive-selector cases INF-0651–0670.
_D14_SCHEMA = {"type": "object", "required": ["case_id", "variant", "fixture"], "properties": {"case_id": {"type": "string", "enum": [f"MGL5-INF-{n:04d}" for n in range(651, 671)]}, "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]}, "fixture": {"type": "object"}}, "additionalProperties": False}
for _d14_n in range(651, 661):
    _d14_id = f"d14_{_d14_n:04d}"
    _d14_oracle_id = f"d14_oracle_{_d14_n:04d}"
    REGISTRY[_d14_id] = _cap(_d14_id, _d14_oracle_id, _D14_SCHEMA)
    EXECUTORS[_d14_id] = d14_adaptive_exec.EXECUTORS[_d14_id]
    ORACLES[_d14_oracle_id] = d14_adaptive_oracle.ORACLES[_d14_oracle_id]
for _d14_n in range(661, 671):
    _d14_id = f"d14_{_d14_n:04d}"
    _d14_oracle_id = f"d14_oracle_{_d14_n:04d}"
    REGISTRY[_d14_id] = _cap(_d14_id, _d14_oracle_id, _D14_SCHEMA)
    EXECUTORS[_d14_id] = d14_adaptive_exec2.EXECUTORS[_d14_id]
    ORACLES[_d14_oracle_id] = d14_adaptive_oracle2.ORACLES[_d14_oracle_id]

# D14 meta-evidence probes INF-0681..0690: dedicated executor and independent oracle.
_D14_META_EVIDENCE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
for _number in range(671, 681):
    _capability_id = f"d14_meta_policy_{_number:04d}"
    _oracle_id = f"{_capability_id}_independent"
    _schema = {
        **_D14_META_EVIDENCE_SCHEMA,
        "properties": {
            **_D14_META_EVIDENCE_SCHEMA["properties"],
            "case_id": {"type": "string", "const": f"MGL5-INF-{_number:04d}"},
        },
    }
    REGISTRY[_capability_id] = _cap(_capability_id, _oracle_id, _schema)
    EXECUTORS[_capability_id] = getattr(d14_meta_policy_exec, f"d14_{_number:04d}")
    ORACLES[_oracle_id] = getattr(d14_meta_policy_oracle, f"d14_{_number:04d}_oracle")

for _number in range(681, 701):
    _capability_id = f"d14_meta_evidence_{_number:04d}"
    _oracle_id = f"{_capability_id}_independent"
    _schema = {
        **_D14_META_EVIDENCE_SCHEMA,
        "properties": {
            **_D14_META_EVIDENCE_SCHEMA["properties"],
            "case_id": {"type": "string", "const": f"MGL5-INF-{_number:04d}"},
        },
    }
    REGISTRY[_capability_id] = _cap(_capability_id, _oracle_id, _schema)
    EXECUTORS[_capability_id] = getattr(d14_meta_evidence_exec, f"d14_{_number:04d}")
    ORACLES[_oracle_id] = getattr(d14_meta_evidence_oracle, f"d14_{_number:04d}_oracle")

# D12 observability cases with distinct, deterministic executors and independent oracles.
_D12_OBSERVABILITY_CASES = (551,552,553,554,556,557,558,559,560,562,563,564,565,566,567,568) + tuple(range(569,601))
_D12_OBSERVABILITY_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
for _number in _D12_OBSERVABILITY_CASES:
    _capability_id = f"d12_observability_{_number:04d}"
    _oracle_id = f"{_capability_id}_independent"
    _schema = {
        **_D12_OBSERVABILITY_SCHEMA,
        "properties": {
            **_D12_OBSERVABILITY_SCHEMA["properties"],
            "case_id": {"type": "string", "const": f"MGL5-INF-{_number:04d}"},
        },
    }
    REGISTRY[_capability_id] = _cap(_capability_id, _oracle_id, _schema)
    EXECUTORS[_capability_id] = d12_observability_exec.make_executor(_number)
    ORACLES[_oracle_id] = d12_observability_oracle.make_oracle(_number)



# Source-specific D06 network/distributed-system cases INF-0267..0300.
from metagente_luna_s3 import d06_network_lab_exec, d06_network_lab_oracle
_D06_NETWORK_LAB_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string"},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d06_network_lab"] = _cap("d06_network_lab", "d06_network_lab_independent", _D06_NETWORK_LAB_SCHEMA)
EXECUTORS["d06_network_lab"] = d06_network_lab_exec.probe
ORACLES["d06_network_lab_independent"] = d06_network_lab_oracle.oracle


# Source-specific D13 scientific-computing operations and independent oracle.
from metagente_luna_s3 import d13_science_exec, d13_science_oracle
_D13_CASE_IDS = [f"MGL5-INF-{n:04d}" for n in (603,604,605,606,610,612,613,614,615,617,619,622,624,625,628,630,631,634,635,636,637,640,641,642,643,644,645,646,647,648,649,650)]
_D13_SCIENCE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "enum": _D13_CASE_IDS},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d13_scientific"] = _cap("d13_scientific", "d13_scientific_independent", _D13_SCIENCE_SCHEMA)
EXECUTORS["d13_scientific"] = d13_science_exec.execute
ORACLES["d13_scientific_independent"] = d13_science_oracle.oracle


# Source-specific D10 local Git-plumbing operations for INF-0470..0500.
from metagente_luna_s3 import d10_source_ops_exec, d10_source_ops_oracle
_D10_SOURCE_CASE_IDS = [f"MGL5-INF-{n:04d}" for n in (470,471,479,*range(480,501))]
_D10_SOURCE_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "enum": _D10_SOURCE_CASE_IDS},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d10_source_ops"] = _cap("d10_source_ops", "d10_source_ops_independent", _D10_SOURCE_SCHEMA)
EXECUTORS["d10_source_ops"] = d10_source_ops_exec.execute
ORACLES["d10_source_ops_independent"] = d10_source_ops_oracle.oracle


# D17 fifth-order evolution test operations, INF-0801..0850.
from metagente_luna_s3 import d17_evolution_exec, d17_evolution_oracle
_D17_CASE_IDS = [f"MGL5-INF-{n:04d}" for n in range(801, 851)]
_D17_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "enum": _D17_CASE_IDS},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d17_evolution"] = _cap("d17_evolution", "d17_evolution_independent", _D17_SCHEMA)
EXECUTORS["d17_evolution"] = d17_evolution_exec.execute
ORACLES["d17_evolution_independent"] = d17_evolution_oracle.oracle


# Source-specific D18 transfer operations, INF-0851..0900.
from metagente_luna_s3 import d18_transfer_exec, d18_transfer_oracle
_D18_CASE_IDS = [f"MGL5-INF-{n:04d}" for n in range(851,901)]
_D18_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "enum": _D18_CASE_IDS},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d18_transfer"] = _cap("d18_transfer", "d18_transfer_independent", _D18_SCHEMA)
EXECUTORS["d18_transfer"] = d18_transfer_exec.execute
ORACLES["d18_transfer_independent"] = d18_transfer_oracle.oracle


# Source-bound D19 governance and epistemic-integrity operations.
from metagente_luna_s3 import d19_governance_exec, d19_governance_oracle
_D19_CASE_IDS = [f"MGL5-INF-{n:04d}" for n in range(901,951)]
_D19_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "enum": _D19_CASE_IDS},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d19_governance"] = _cap("d19_governance", "d19_governance_independent", _D19_SCHEMA)
EXECUTORS["d19_governance"] = d19_governance_exec.execute
ORACLES["d19_governance_independent"] = d19_governance_oracle.oracle


# D20 integrated final mission operations, INF-0951..1000.
from metagente_luna_s3 import d20_integrated_exec, d20_integrated_oracle
_D20_CASE_IDS = [f"MGL5-INF-{n:04d}" for n in range(951,1001)]
_D20_SCHEMA = {
    "type": "object",
    "required": ["case_id", "variant", "fixture"],
    "properties": {
        "case_id": {"type": "string", "enum": _D20_CASE_IDS},
        "variant": {"type": "string", "enum": ["normal", "negative", "boundary"]},
        "fixture": {"type": "object"},
    },
    "additionalProperties": False,
}
REGISTRY["d20_integrated"] = _cap("d20_integrated", "d20_integrated_independent", _D20_SCHEMA)
EXECUTORS["d20_integrated"] = d20_integrated_exec.execute
ORACLES["d20_integrated_independent"] = d20_integrated_oracle.oracle
