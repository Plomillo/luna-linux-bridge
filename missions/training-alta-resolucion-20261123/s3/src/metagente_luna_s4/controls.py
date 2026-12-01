"""Source-bound negative and boundary inputs for authored executable cases."""
from __future__ import annotations

from metagente_luna_s4.batch2 import (
    _DEX_BOUNDARY_HEX,
    _DEX_FIXTURE,
    _DEX_HEX,
    _ELF_ARM_HEX,
    _ELF_STRIPPED_BOUNDARY_HEX,
    _ELF_STRIPPED_HEX,
    _ELF_SYMBOLS_BOUNDARY_HEX,
    _ELF_SYMBOLS_HEX,
    _PDF_ENCRYPTED_BOUNDARY_HEX,
    _PDF_ENCRYPTED_HEX,
)
from metagente_luna_s4.batch2 import CASES as SECOND
from metagente_luna_s4.batch3 import CASES as THIRD
from metagente_luna_s4.batch4 import CASES as FOURTH
from metagente_luna_s4.batch5 import CASES as FIFTH
from metagente_luna_s4.batch6 import CASES as SIXTH
from metagente_luna_s4.d01_batch import CASES as FIRST
from metagente_luna_s4.d15_meta_batch import CASES as D15_CASES
from metagente_luna_s4.d16_eval_batch import CASES as D16_CASES
from metagente_luna_s4.d16_metrics_batch import CASES as D16_METRICS_CASES
from metagente_luna_s4.runner import execute

CASES = FIRST + SECOND + THIRD + FOURTH + FIFTH + SIXTH + D15_CASES + D16_CASES + D16_METRICS_CASES


CONTROLS: dict[str, dict] = {}


def _add(case_id: str, kind: str, capability: str, arguments: dict, expect: str) -> None:
    CONTROLS.setdefault(case_id, {})[kind] = {"capability_id": capability, "arguments": arguments, "expect": expect}


def _build() -> None:
    if CONTROLS:
        return
    text = "utf8_roundtrip"
    _add("MGL5-INF-0001", "negative", text, {"text": "Luna-2025"}, "different-text")

    _add("MGL5-INF-0067", "negative", "dex_header", {"payload_hex": _DEX_HEX[:80]}, "dex-truncated-header-rejected")
    _add("MGL5-INF-0067", "boundary", "dex_header", {"payload_hex": _DEX_BOUNDARY_HEX}, "dex-minimum-valid-header")
    _add("MGL5-INF-0068", "negative", "dex_tables", {"payload_hex": (_DEX_FIXTURE[:124] + (99).to_bytes(4, "little") + _DEX_FIXTURE[128:]).hex()}, "dex-invalid-type-string-index")
    _add("MGL5-INF-0068", "boundary", "dex_tables", {"payload_hex": _DEX_BOUNDARY_HEX}, "dex-valid-table-indices")
    _add("MGL5-INF-0070", "negative", "zip_path_safety", {"entries": [{"name": "../../escape", "data_hex": "78"}]}, "zip-traversal-blocked")
    _add("MGL5-INF-0070", "boundary", "zip_path_safety", {"entries": [{"name": "inside.txt", "data_hex": ""}]}, "zip-safe-empty")
    _add("MGL5-INF-0071", "negative", "zip_crc", {"payload_hex": "0102"}, "zip-corrupt-crc-detected")
    _add("MGL5-INF-0071", "boundary", "zip_crc", {"payload_hex": "00"}, "zip-minimum-member-crc-detected")
    _add("MGL5-INF-0072", "negative", "zip_duplicates", {"names": ["x", "x"], "payloads_hex": ["61", "62"]}, "zip-duplicate-content-preserved")
    _add("MGL5-INF-0072", "boundary", "zip_duplicates", {"names": ["only"], "payloads_hex": [""]}, "zip-single-entry-preserved")
    _add("MGL5-INF-0073", "negative", "tar_offsets", {"entries": [{"name": "a", "data_hex": ""}, {"name": "b", "data_hex": "00"}, {"name": "c", "data_hex": ""}]}, "tar-empty-block-boundaries")
    _add("MGL5-INF-0073", "boundary", "tar_offsets", {"entries": [{"name": "a", "data_hex": "61"}, {"name": "b", "data_hex": "62"}, {"name": "c", "data_hex": "63"}]}, "tar-one-byte-block-boundaries")
    _add("MGL5-INF-0074", "negative", "tar_truncated", {"first_hex": "61", "second_hex": "626364", "cut_into_second": 0}, "tar-second-header-only-incomplete")
    _add("MGL5-INF-0074", "boundary", "tar_truncated", {"first_hex": "61", "second_hex": "62", "cut_into_second": 0}, "tar-second-empty-prefix-incomplete")
    _add("MGL5-INF-0075", "negative", "gzip_crc", {"payload_hex": "00"}, "gzip-crc-mismatch-detected")
    _add("MGL5-INF-0075", "boundary", "gzip_crc", {"payload_hex": ""}, "gzip-empty-crc-mismatch-detected")
    _add("MGL5-INF-0078", "negative", "sqlite_header", {"page_size": 512}, "sqlite-minimum-page-size")
    _add("MGL5-INF-0078", "boundary", "sqlite_header", {"page_size": 65536}, "sqlite-maximum-page-size")
    _add("MGL5-INF-0079", "negative", "sqlite_integrity", {"corrupt": True, "values": ["alpha", "beta"]}, "sqlite-corruption-reported")
    _add("MGL5-INF-0079", "boundary", "sqlite_integrity", {"corrupt": False, "values": []}, "sqlite-empty-integrity-ok")
    _add("MGL5-INF-0085", "negative", "wasm_header", {"magic_hex": "0161736d", "version": 1}, "wasm-invalid-magic-rejected")
    _add("MGL5-INF-0085", "boundary", "wasm_header", {"magic_hex": "0061736d", "version": 0}, "wasm-version-zero-rejected")
    _add("MGL5-INF-0080", "negative", "png_chunks", {"chunks": [{"type": "IHDR", "data_hex": "00000001000000010802000000"}, {"type": "IDAT", "data_hex": "00"}, {"type": "IEND", "data_hex": ""}], "tamper_index": 1}, "png-crc-mismatch-located")
    _add("MGL5-INF-0080", "boundary", "png_chunks", {"chunks": [{"type": "IHDR", "data_hex": "00000001000000010802000000"}, {"type": "IDAT", "data_hex": ""}, {"type": "IEND", "data_hex": ""}], "tamper_index": -1}, "png-empty-idat-crc-valid")
    _add("MGL5-INF-0088", "negative", "unknown_format", {"payload_hex": "89504e470d0a1a0a"}, "known-signature-is-not-unknown")
    _add("MGL5-INF-0088", "boundary", "unknown_format", {"payload_hex": "00"}, "unknown-single-byte")
    _add("MGL5-INF-0089", "negative", "block_entropy", {"payload_hex": "00000000", "block_size": 2}, "zero-entropy-blocks")
    _add("MGL5-INF-0089", "boundary", "block_entropy", {"payload_hex": "ff", "block_size": 1}, "single-byte-entropy-boundary")
    _add("MGL5-INF-0090", "negative", "binary_diff", {"left_hex": "aabb", "right_hex": "aabb"}, "identical-binaries-no-diff")
    _add("MGL5-INF-0090", "boundary", "binary_diff", {"left_hex": "00", "right_hex": "01"}, "single-byte-offset-zero-diff")
    _add("MGL5-INF-0097", "negative", "bounded_declared_size", {"declared_size": 3, "payload_hex": "00"}, "oversized-declaration-rejected")
    _add("MGL5-INF-0097", "boundary", "bounded_declared_size", {"declared_size": 0, "payload_hex": ""}, "zero-size-boundary")
    _add("MGL5-INF-0099", "negative", "reproducible_structure", {"payload_hex": "00ff"}, "reproducibility-with-different-input")
    _add("MGL5-INF-0099", "boundary", "reproducible_structure", {"payload_hex": ""}, "empty-input-reproducibility")
    _add("MGL5-INF-0081", "negative", "jpeg_markers", {"segments": [{"marker": "DQT", "payload_hex": "00" + "01" * 64}, {"marker": "SOF0", "payload_hex": "080001000101011100"}], "truncate_last": True}, "jpeg-truncated-marker-sequence-detected")
    _add("MGL5-INF-0081", "boundary", "jpeg_markers", {"segments": [{"marker": "DQT", "payload_hex": "00" + "ff" * 64}, {"marker": "SOF0", "payload_hex": "080002000201011100"}], "truncate_last": False}, "jpeg-alternate-valid-marker-sequence")
    _add("MGL5-INF-0091", "negative", "partial_recovery", {"header_hex": "00000000", "payload_hex": "4142", "expected_magic_hex": "4c554e41"}, "partial-invalid-header-rejected")
    _add("MGL5-INF-0091", "boundary", "partial_recovery", {"header_hex": "4c554e41", "payload_hex": "", "expected_magic_hex": "4c554e41"}, "partial-empty-body-recovered")
    _add("MGL5-INF-0092", "negative", "timestamp_provenance", {"metadata_timestamp": 100, "filesystem_timestamp": 50}, "timestamp-order-does-not-prove-creation")
    _add("MGL5-INF-0092", "boundary", "timestamp_provenance", {"metadata_timestamp": 100, "filesystem_timestamp": 100}, "timestamp-equality-source-preserved")
    _add("MGL5-INF-0093", "negative", "dependency_graph", {"root": "A", "nodes": ["A", "B"], "edges": [["A", "B"], ["B", "A"]]}, "dependency-cycle-detected")
    _add("MGL5-INF-0093", "boundary", "dependency_graph", {"root": "A", "nodes": ["A"], "edges": []}, "dependency-singleton-no-edges")
    _add("MGL5-INF-0094", "negative", "protocol_version_diff", {"old_fields": [{"name": "count", "width": 16, "offset": 1}], "new_fields": [{"name": "count", "width": 32, "offset": 1}]}, "protocol-width-change-incompatible")
    _add("MGL5-INF-0094", "boundary", "protocol_version_diff", {"old_fields": [{"name": "id", "width": 8, "offset": 0}], "new_fields": [{"name": "id", "width": 8, "offset": 0}]}, "protocol-identical-layout-boundary")
    _add("MGL5-INF-0096", "negative", "section_overlaps", {"sections": [{"name": "a", "offset": 0, "size": 4}, {"name": "b", "offset": 8, "size": 2}]}, "sections-nonoverlap-rejected-as-invalid-fixture")
    _add("MGL5-INF-0096", "boundary", "section_overlaps", {"sections": [{"name": "a", "offset": 0, "size": 4}, {"name": "b", "offset": 4, "size": 1}]}, "sections-adjacent-no-overlap")
    _add("MGL5-INF-0098", "negative", "nested_zip_tar", {"entries": [{"name": "../../outside", "data_hex": "78"}]}, "nested-archive-retains-literal-entry-name")
    _add("MGL5-INF-0098", "boundary", "nested_zip_tar", {"entries": [{"name": "empty", "data_hex": ""}]}, "nested-archive-empty-member")
    _add("MGL5-INF-0100", "negative", "forensic_report", {"payload_hex": "00", "declared_size": 1, "stored_crc32": 3523407757, "sections": [{"name": "a", "offset": 0, "size": 1}]}, "forensic-clean-single-byte")
    _add("MGL5-INF-0100", "boundary", "forensic_report", {"payload_hex": "", "declared_size": 0, "stored_crc32": 0, "sections": []}, "forensic-empty-clean-boundary")
    _add("MGL5-INF-0076", "negative", "seven_zip_list", {"entries": [{"name": "nested/item.txt", "data_hex": "78"}]}, "seven-zip-nested-name-listed")
    _add("MGL5-INF-0076", "boundary", "seven_zip_list", {"entries": [{"name": "empty.bin", "data_hex": ""}]}, "seven-zip-empty-file-listed")
    _add("MGL5-INF-0077", "negative", "seven_zip_missing_volume", {"payload_hex": "00" * 8192, "volume_size": 1024, "missing_part": 99}, "seven-zip-out-of-range-part-rejected")
    _add("MGL5-INF-0077", "boundary", "seven_zip_missing_volume", {"payload_hex": "00" * 8192, "volume_size": 2048, "missing_part": 1}, "seven-zip-first-volume-missing")
    _add("MGL5-INF-0086", "negative", "wasm_sections", {"sections": [{"section_id": 1, "payload_hex": "01600000"}, {"section_id": 3, "payload_hex": "0100"}], "truncate_index": 1}, "wasm-truncated-section-rejected")
    _add("MGL5-INF-0086", "boundary", "wasm_sections", {"sections": [{"section_id": 0, "payload_hex": ""}], "truncate_index": -1}, "wasm-empty-custom-section")
    _add("MGL5-INF-0087", "negative", "wasm_type_indices", {"type_count": 1, "function_type_indices": [1]}, "wasm-type-index-out-of-range")
    _add("MGL5-INF-0087", "boundary", "wasm_type_indices", {"type_count": 0, "function_type_indices": []}, "wasm-no-types-no-functions")
    _add("MGL5-INF-0082", "negative", "pdf_objects", {"references": [[1, 0], [2, 0]], "missing_object": 99}, "pdf-missing-reference-detected")
    _add("MGL5-INF-0082", "boundary", "pdf_objects", {"references": [[1, 0]], "missing_object": 0}, "pdf-existing-references-resolved")
    _add("MGL5-INF-0083", "negative", "pdf_xref", {"corrupt_object": 1}, "pdf-xref-object-one-offset-detected")
    _add("MGL5-INF-0083", "boundary", "pdf_xref", {"corrupt_object": 0}, "pdf-xref-valid-offsets")
    plain_pdf = bytes.fromhex(_PDF_ENCRYPTED_HEX).replace(b"/Encrypt 3 0 R", b"/EncrypX 3 0 R").hex()
    _add("MGL5-INF-0084", "negative", "pdf_encryption_boundary", {"pdf_hex": plain_pdf}, "pdf-unencrypted-input-no-protected-content-claim")
    _add("MGL5-INF-0084", "boundary", "pdf_encryption_boundary", {"pdf_hex": _PDF_ENCRYPTED_BOUNDARY_HEX}, "pdf-empty-protected-fixture-access-limited")
    _add("MGL5-INF-0056", "negative", "elf_symbol_tables", {"payload_hex": _ELF_SYMBOLS_HEX[:120], "require_complete": True}, "elf-truncated-symbol-input-rejected")
    _add("MGL5-INF-0056", "boundary", "elf_symbol_tables", {"payload_hex": _ELF_SYMBOLS_BOUNDARY_HEX, "require_complete": True, "required_symbols": ["main"]}, "elf-boundary-symbol-present")
    _add("MGL5-INF-0057", "negative", "elf_symbol_tables", {"payload_hex": _ELF_SYMBOLS_HEX, "require_complete": False}, "elf-symbol-tables-present-not-stripped")
    _add("MGL5-INF-0057", "boundary", "elf_symbol_tables", {"payload_hex": _ELF_STRIPPED_BOUNDARY_HEX, "require_complete": False}, "elf-alternate-stripped-without-inference")
    _add("MGL5-INF-0095", "negative", "elf_symbol_tables", {"payload_hex": _ELF_STRIPPED_HEX, "require_complete": True}, "elf-complete-table-required")
    _add("MGL5-INF-0095", "boundary", "elf_symbol_tables", {"payload_hex": _ELF_SYMBOLS_BOUNDARY_HEX, "require_complete": True}, "elf-distinct-full-and-dynamic-tables")
    _add("MGL5-INF-0060", "negative", "elf_host_compatibility", {"payload_hex": _ELF_ARM_HEX[:48], "native_machine": 62}, "elf-truncated-wrong-architecture-rejected")
    _add("MGL5-INF-0060", "boundary", "elf_host_compatibility", {"payload_hex": _ELF_SYMBOLS_HEX, "native_machine": 62}, "elf-native-architecture-compatible")
    _add("MGL5-INF-0054", "negative", "elf_section_layout", {"payload_hex": _ELF_SYMBOLS_HEX[:120], "include_load_segments": False}, "elf-truncated-section-table-rejected")
    _add("MGL5-INF-0054", "boundary", "elf_section_layout", {"payload_hex": _ELF_SYMBOLS_BOUNDARY_HEX, "include_load_segments": False}, "elf-alternate-section-offsets-within-file")
    _add("MGL5-INF-0055", "negative", "elf_section_layout", {"payload_hex": _ELF_SYMBOLS_HEX[:120], "include_load_segments": True}, "elf-truncated-load-map-rejected")
    _add("MGL5-INF-0055", "boundary", "elf_section_layout", {"payload_hex": _ELF_SYMBOLS_BOUNDARY_HEX, "include_load_segments": True}, "elf-alternate-load-map-preserves-sections")
    from metagente_luna_s4.batch2 import _ELF_RPATH_RUNPATH_BOUNDARY_HEX, _PE_HEX
    _add("MGL5-INF-0058", "negative", "elf_dynamic_dependencies", {"payload_hex": _ELF_SYMBOLS_HEX[:120]}, "elf-truncated-dynamic-input-rejected")
    _add("MGL5-INF-0058", "boundary", "elf_dynamic_dependencies", {"payload_hex": _ELF_SYMBOLS_BOUNDARY_HEX}, "elf-alternate-trusted-dependency-resolution")
    _add("MGL5-INF-0059", "negative", "elf_rpath_runpath", {"payload_hex": _ELF_SYMBOLS_HEX}, "elf-no-search-tags-reported")
    _add("MGL5-INF-0059", "boundary", "elf_rpath_runpath", {"payload_hex": _ELF_RPATH_RUNPATH_BOUNDARY_HEX}, "elf-both-search-tags-reported")
    no_imports = bytearray.fromhex(_PE_HEX)
    no_imports[0x110:0x118] = bytes(8)
    _add("MGL5-INF-0061", "negative", "pe_inspect", {"payload_hex": _PE_HEX[:100], "mode": "header"}, "pe-truncated-header-rejected")
    _add("MGL5-INF-0061", "boundary", "pe_inspect", {"payload_hex": _PE_HEX + "00", "mode": "header"}, "pe-valid-signature-bounded")
    _add("MGL5-INF-0062", "negative", "pe_inspect", {"payload_hex": _PE_HEX[:0x188 * 2], "mode": "sections"}, "pe-truncated-section-table-rejected")
    _add("MGL5-INF-0062", "boundary", "pe_inspect", {"payload_hex": _PE_HEX + "00", "mode": "sections"}, "pe-section-boundary-valid")
    _add("MGL5-INF-0063", "negative", "pe_inspect", {"payload_hex": no_imports.hex(), "mode": "imports"}, "pe-no-static-imports-reported")
    _add("MGL5-INF-0063", "boundary", "pe_inspect", {"payload_hex": _PE_HEX + "00", "mode": "imports"}, "pe-static-imports-separated")
    _add("MGL5-INF-0064", "negative", "pe_inspect", {"payload_hex": _PE_HEX[:0x98 * 2], "mode": "sections"}, "pe-truncated-section-table-rejected")
    _add("MGL5-INF-0064", "boundary", "pe_inspect", {"payload_hex": _PE_HEX, "mode": "sections"}, "pe-section-boundary-valid")
    _add("MGL5-INF-0001", "boundary", text, {"text": ""}, "empty-roundtrip")
    _add("MGL5-INF-0002", "negative", text, {"text": "computacion"}, "different-text")
    _add("MGL5-INF-0002", "boundary", text, {"text": "ñ"}, "single-multibyte")
    _add("MGL5-INF-0003", "negative", "utf8_reject_invalid", {"payload_hex": "61"}, "valid-byte-accepted")
    _add("MGL5-INF-0003", "boundary", "utf8_reject_invalid", {"payload_hex": "c280"}, "valid-pair-accepted")
    _add("MGL5-INF-0004", "negative", "utf16_encode", {"text": "LUNA", "byte_order": "BE"}, "opposite-endian")
    _add("MGL5-INF-0004", "boundary", "utf16_encode", {"text": "", "byte_order": "LE"}, "empty-roundtrip")
    _add("MGL5-INF-0005", "negative", "utf16_encode", {"text": "LUNA", "byte_order": "LE"}, "opposite-endian")
    _add("MGL5-INF-0005", "boundary", "utf16_encode", {"text": "", "byte_order": "BE"}, "empty-roundtrip")
    _add("MGL5-INF-0006", "boundary", "bom_policy", {"without_bom": "", "with_bom_visible": ""}, "empty-roundtrip")
    _add("MGL5-INF-0007", "boundary", "u32_endian", {"payload_hex": "00000000"}, "zero")
    _add("MGL5-INF-0007", "negative", "u32_endian", {"payload_hex": "ffffffff"}, "not-the-sample")
    _add("MGL5-INF-0008", "negative", "uint16_bounds", {"values": [-1]}, "rejected")
    _add("MGL5-INF-0008", "boundary", "uint16_bounds", {"values": [0, 65535]}, "both-kept")
    _add("MGL5-INF-0009", "negative", "int16_values", {"values": [-32769]}, "rejected")
    _add("MGL5-INF-0009", "boundary", "int16_values", {"values": [-32768, 32767]}, "both-kept")
    _add("MGL5-INF-0010", "boundary", "twos_complement_16", {"hex_value": "0x7FFF", "width": 16}, "max-positive")
    _add("MGL5-INF-0010", "negative", "twos_complement_16", {"hex_value": "0x0000", "width": 16}, "not-minus-one")
    _add("MGL5-INF-0011", "negative", "float_bits", {"value": 1.0, "kind": 32, "reference": "0x3f800000"}, "one")
    _add("MGL5-INF-0011", "boundary", "float_bits", {"value": 0.0, "kind": 32, "reference": "0x00000000"}, "zero")
    _add("MGL5-INF-0012", "negative", "float_bits", {"value": 1.0, "kind": 64, "reference": "0x3ff0000000000000"}, "one")
    _add("MGL5-INF-0012", "boundary", "float_bits", {"value": 0.0, "kind": 64, "reference": "0x0000000000000000"}, "zero")
    _add("MGL5-INF-0016", "boundary", "nfc_compare", {"decomposed": "a", "composed": "a"}, "already-composed")
    _add("MGL5-INF-0028", "boundary", "json_reject", {"texts": ["{,}"]}, "also-rejected")
    _add("MGL5-INF-0048", "negative", "sha256_text", {"text": "ab"}, "not-the-vector")
    _add("MGL5-INF-0101", "boundary", "array_sum", {"values": [11], "empty": []}, "one-element")
    _add("MGL5-INF-0101", "negative", "array_sum", {"values": [1, 2], "empty": []}, "not-fifteen")
    _add("MGL5-INF-0102", "boundary", "array_minmax", {"values": [4]}, "one-element")
    _add("MGL5-INF-0102", "negative", "array_minmax", {"values": [1, 2]}, "not-the-sample")
    _add("MGL5-INF-0251", "negative", "ipv4_check", {"addresses": ["192.0.2.256"]}, "rejected")
    _add("MGL5-INF-0251", "boundary", "ipv4_check", {"addresses": ["0.0.0.0", "255.255.255.255"]}, "both-kept")
    _add("MGL5-INF-0021", "negative", "crlf_roundtrip", {"text": "a\nb\n"}, "no-cr")
    _add("MGL5-INF-0022", "boundary", "crlf_to_lf", {"text": "a\nb"}, "already-lf")
    _add("MGL5-INF-0023", "negative", "csv_roundtrip", {"rows": [["plain"]]}, "one-column")
    _add("MGL5-INF-0026", "negative", "json_text", {"text": "abc"}, "ascii")
    _add("MGL5-INF-0027", "negative", "duplicate_keys", {"text": '{"a":1}'}, "no-duplicate")
    _add("MGL5-INF-0029", "negative", "canonical_json", {"left": {"a": 1}, "right": {"a": 2}}, "different")
    _add("MGL5-INF-0032", "negative", "xml_unbalanced", {"document": "<a></a>"}, "balanced-accepted")
    _add("MGL5-INF-0036", "boundary", "framed_record", {"payload_hex": ""}, "empty-payload")
    _add("MGL5-INF-0042", "negative", "decimal_text", {"text": "0.2"}, "other-decimal")
    _add("MGL5-INF-0046", "negative", "base64_bytes", {"payload_hex": "000000"}, "other-bytes")
    _add("MGL5-INF-0047", "negative", "base64_reject", {"text": "AAAA"}, "valid-accepted")
    _add("MGL5-INF-0151", "negative", "tokenize", {"text": "x"}, "one-token")
    _add("MGL5-INF-0025", "negative", "json_roundtrip", {"document": {"n": 1}}, "other-json")
    _add("MGL5-INF-0050", "negative", "manifest_hash", {"document": {"name": "luna"}, "altered": {"name": "luna"}}, "unchanged")
    _add("MGL5-INF-0013", "boundary", "nan_policy", {}, "nan-edge")
    _add("MGL5-INF-0014", "boundary", "inf_policy", {}, "inf-edge")
    _add("MGL5-INF-0015", "boundary", "subnormal_f32", {}, "subnormal-edge")
    _add("MGL5-INF-0017", "boundary", "nfd_decompose", {"composed": "a"}, "ascii-nfd")
    _add("MGL5-INF-0018", "boundary", "nfkc_compat", {"text": "A"}, "ascii-nfkc")
    _add("MGL5-INF-0019", "negative", "text_units", {"text": "a"}, "one-unit")
    _add("MGL5-INF-0020", "negative", "text_units", {"text": "ab"}, "two-units")
    _add("MGL5-INF-0024", "boundary", "csv_newline", {"text": '"x\ny",9\n'}, "other-newline")
    _add("MGL5-INF-0030", "boundary", "xml_expanded", {"document": "<x/>"}, "no-prefix")
    _add("MGL5-INF-0030", "negative", "xml_expanded", {"document": '<a xmlns:a="urn:x"><b xmlns:b="urn:y"/></a>'}, "different-names")
    _add("MGL5-INF-0031", "negative", "xml_entities", {"document": "<r>ok</r>"}, "plain-text")
    _add("MGL5-INF-0037", "boundary", "truncated_records", {"payload_hex": "ff"}, "other-cut")
    _add("MGL5-INF-0038", "boundary", "oversize_length", {"payload_hex": "ff"}, "other-oversize")
    _add("MGL5-INF-0041", "boundary", "float32_exactness", {"values": [16777219]}, "next-inexact")
    _add("MGL5-INF-0043", "boundary", "three_states", {"present": {"b": None, "c": "x"}, "absent_key": "a"}, "not-empty")
    _add("MGL5-INF-0044", "boundary", "zlib_roundtrip", {"payload_hex": "01"}, "other-payload")
    _add("MGL5-INF-0045", "boundary", "zlib_corrupt", {"payload_hex": "01"}, "other-damaged")
    _add("MGL5-INF-0051", "negative", "magic_bytes", {"name": "sample.png", "payload_hex": "89504e470d0a1a0a"}, "extension-agrees")
    _add("MGL5-INF-0052", "negative", "magic_bytes", {"name": "sample.elf", "payload_hex": "00000000"}, "unknown-signature")
    _add("MGL5-INF-0052", "boundary", "magic_bytes", {"name": "sample.elf", "payload_hex": "7f454c46020101000000000000000000"}, "elf-extension-match")
    _add("MGL5-INF-0053", "negative", "elf_header", {"payload_hex": "7f454c4602010100000000000000000002003e000100000000004000000000004000000000000000000000000000000000000000400038000000400000000000"[:-2]}, "elf-truncated-header")
    _add("MGL5-INF-0053", "boundary", "elf_header", {"payload_hex": "7f454c4602010100000000000000000001003e000100000000000000000000000000000000000000000000000000000000000000400038000000400000000000"}, "elf-rel-boundary")
    _add("MGL5-INF-0601", "boundary", "binary_float_gap", {}, "float-edge")
    _add("MGL5-INF-0107", "negative", "duplicates", {"values": [1, 2, 3]}, "no-duplicates")
    _add("MGL5-INF-0107", "boundary", "duplicates", {"values": [5, 5]}, "single-duplicate")
    _add("MGL5-INF-0108", "negative", "brackets", {"texts": ["([)]"]}, "mismatched-brackets")
    _add("MGL5-INF-0108", "boundary", "brackets", {"texts": [""]}, "empty-brackets")
    _add("MGL5-INF-0103", "negative", "first_match", {"needle": 8, "values": [2, 7, 9, 7]}, "first-match-absent")
    _add("MGL5-INF-0103", "boundary", "first_match", {"needle": 7, "values": [7]}, "first-match-singleton")
    _add("MGL5-INF-0104", "negative", "binary_find", {"needle": 32, "start": 1, "end": 31}, "binary-find-absent")
    _add("MGL5-INF-0104", "boundary", "binary_find", {"needle": 1, "start": 1, "end": 31}, "binary-find-first")
    _add("MGL5-INF-0105", "negative", "stable_ages", {"records": [{"id": "", "age": 30}]}, "rejected")
    _add("MGL5-INF-0105", "boundary", "stable_ages", {"records": []}, "empty-record-set")
    _add("MGL5-INF-0106", "negative", "descending_seed", {"seed": 106, "count": -1}, "rejected")
    _add("MGL5-INF-0106", "boundary", "descending_seed", {"seed": 106, "count": 1}, "descending-seed-singleton")
    _add("MGL5-INF-0024", "negative", "csv_newline", {"text": '"a",1\n"b",2\n'}, "two-records")
    _add("MGL5-INF-0031", "boundary", "xml_entities", {"document": "<r>&lt;&gt;&amp;</r><!-- boundary -->"}, "predefined-entity-set")
    _add("MGL5-INF-0032", "boundary", "xml_unbalanced", {"document": "<a/>"}, "self-closing-accepted")
    _add("MGL5-INF-0037", "negative", "truncated_records", {"payload_hex": ""}, "all-truncated")
    _add("MGL5-INF-0038", "negative", "oversize_length", {"payload_hex": ""}, "empty-oversize-rejected")
    _add("MGL5-INF-0043", "negative", "three_states", {"present": {"b": None, "c": ""}, "absent_key": "b"}, "field-present")
    _add("MGL5-INF-0044", "negative", "zlib_roundtrip", {"payload_hex": ""}, "empty-payload-roundtrip")
    _add("MGL5-INF-0045", "negative", "zlib_corrupt", {"payload_hex": ""}, "empty-stream-corrupt")
    _add("MGL5-INF-0051", "boundary", "magic_bytes", {"name": "sample.dat", "payload_hex": "00000000"}, "unknown-signature")
    _add("MGL5-INF-0006", "negative", "bom_policy", {"without_bom": "plain", "with_bom_visible": "marked"}, "distinct-bom-payloads")
    _add("MGL5-INF-0016", "negative", "nfc_compare", {"decomposed": "e\u0301", "composed": "e"}, "nfc-mismatch")
    _add("MGL5-INF-0017", "negative", "nfd_decompose", {"composed": "ñ"}, "n-tilde-decomposed")
    _add("MGL5-INF-0018", "negative", "nfkc_compat", {"text": "Ａ"}, "fullwidth-compat")
    _add("MGL5-INF-0019", "boundary", "text_units", {"text": "e\u0301"}, "combining-grapheme")
    _add("MGL5-INF-0020", "boundary", "text_units", {"text": "\U0001f468\u200d\U0001f680"}, "zwj-one-grapheme")
    _add("MGL5-INF-0021", "boundary", "crlf_roundtrip", {"text": "x\r\n"}, "single-crlf")
    _add("MGL5-INF-0022", "negative", "crlf_to_lf", {"text": "a\rb"}, "lone-cr-normalized")
    _add("MGL5-INF-0023", "boundary", "csv_roundtrip", {"rows": [["", "x"], ["y", "z"]]}, "empty-cell-preserved")
    _add("MGL5-INF-0025", "boundary", "json_roundtrip", {"document": {"items": [1, None, False], "child": {"ok": True}}}, "nested-types-preserved")
    _add("MGL5-INF-0026", "boundary", "json_text", {"text": "ñ"}, "single-nonascii")
    _add("MGL5-INF-0027", "boundary", "duplicate_keys", {"text": "{\"x\":0,\"x\":0}"}, "duplicate-equal-values")
    _add("MGL5-INF-0028", "negative", "json_reject", {"texts": ["{\"a\":1}"]}, "valid-json-accepted")
    _add("MGL5-INF-0029", "boundary", "canonical_json", {"left": {}, "right": {}}, "empty-object-canonical")
    _add("MGL5-INF-0036", "negative", "framed_record", {"payload_hex": "ff"}, "single-byte-frame")
    _add("MGL5-INF-0041", "negative", "float32_exactness", {"values": [16777217]}, "float32-inexact-identified")
    _add("MGL5-INF-0041", "boundary", "float32_exactness", {"values": [16777216]}, "float32-exact-transition")
    _add("MGL5-INF-0042", "negative", "decimal_text", {"text": "0.10x"}, "decimal-invalid-rejected")
    _add("MGL5-INF-0042", "boundary", "decimal_text", {"text": "0.00"}, "zero-decimal-preserved")
    _add("MGL5-INF-0043", "negative", "three_states", {"present": {"b": None, "c": ""}, "absent_key": "b"}, "known-key-not-absent")
    _add("MGL5-INF-0043", "boundary", "three_states", {"present": {"b": None, "c": "x"}, "absent_key": "a"}, "nonempty-field-not-empty")
    _add("MGL5-INF-0046", "negative", "base64_bytes", {"payload_hex": "0g"}, "base64-invalid-hex-rejected")
    _add("MGL5-INF-0046", "boundary", "base64_bytes", {"payload_hex": "010203"}, "other-three-bytes")
    _add("MGL5-INF-0047", "negative", "base64_reject", {"text": "AA=="}, "valid-base64-accepted")
    _add("MGL5-INF-0047", "boundary", "base64_reject", {"text": "A==="}, "invalid-padding-rejected")
    _add("MGL5-INF-0048", "boundary", "sha256_text", {"text": ""}, "empty-sha256")
    _add("MGL5-INF-0050", "negative", "manifest_hash", {"document": {"name": "luna"}, "altered": {"name": "luna"}}, "unchanged-manifest-stable")
    _add("MGL5-INF-0050", "boundary", "manifest_hash", {"document": {}, "altered": {"name": "luna"}}, "empty-manifest-change")
    _add("MGL5-INF-0608", "negative", "l2_norm", {"components": ["3"]}, "noninteger-components-rejected")
    _add("MGL5-INF-0608", "boundary", "l2_norm", {"components": []}, "zero-vector")
    _add("MGL5-INF-0626", "negative", "pearson", {"left": [1, 1, 1], "right": [1, 2, 3]}, "zero-variance-rejected")
    _add("MGL5-INF-0626", "boundary", "pearson", {"left": [1, 2], "right": [2, 4]}, "perfect-positive-correlation")
    _add("MGL5-INF-0627", "negative", "pearson", {"left": [1, 1, 1], "right": [3, 2, 1]}, "zero-variance-rejected")
    _add("MGL5-INF-0627", "boundary", "pearson", {"left": [1, 2], "right": [2, 1]}, "perfect-negative-correlation")
    _add("MGL5-INF-0110", "negative", "fifo_queue", {"steps": ["enqueue:C", "enqueue:B", "enqueue:A", "dequeue", "dequeue", "dequeue"]}, "fifo-reversed-order")
    _add("MGL5-INF-0110", "boundary", "fifo_queue", {"steps": ["enqueue:A", "dequeue"]}, "fifo-singleton")
    _add("MGL5-INF-0120", "negative", "factorials", {"values": [-1]}, "factorial-negative-rejected")
    _add("MGL5-INF-0120", "boundary", "factorials", {"values": [0]}, "factorial-zero-boundary")
    _add("MGL5-INF-0142", "negative", "confined", {"requested": "escape"}, "symlink-escape-blocked")
    _add("MGL5-INF-0142", "boundary", "confined", {"requested": "inside-link"}, "internal-symlink-allowed")
    _add("MGL5-INF-0253", "negative", "ipv6_reject", {"address": "not-an-ipv6-address"}, "malformed-ipv6-rejected")
    _add("MGL5-INF-0253", "boundary", "ipv6_reject", {"address": "::"}, "ipv6-unspecified-accepted")
    _add("MGL5-INF-0254", "negative", "cidr_bounds", {"cidr": "192.0.2.130/33"}, "invalid-prefix-rejected")
    _add("MGL5-INF-0254", "boundary", "cidr_bounds", {"cidr": "192.0.2.130/32"}, "host-prefix-boundary")
    _add("MGL5-INF-0255", "negative", "ipv6_prefix", {"cidr": "2001:db8::1/129"}, "ipv6-prefix-rejected")
    _add("MGL5-INF-0255", "boundary", "ipv6_prefix", {"cidr": "2001:db8::1/128"}, "ipv6-host-prefix")
    _add("MGL5-INF-0616", "negative", "newton_root", {"initial": 1.0, "target": -1.0}, "newton-negative-target-rejected")
    _add("MGL5-INF-0616", "boundary", "newton_root", {"initial": 1.0, "target": 1.0}, "newton-unit-root-boundary")
    _add("MGL5-INF-0620", "negative", "linear_integral", {"panels": 0}, "trapezoid-zero-panels-rejected")
    _add("MGL5-INF-0620", "boundary", "linear_integral", {"panels": 1}, "trapezoid-single-panel-boundary")
    _add("MGL5-INF-0621", "negative", "square_integral", {"panels": 3}, "simpson-odd-panels-rejected")
    _add("MGL5-INF-0621", "boundary", "square_integral", {"panels": 2}, "simpson-minimum-even-boundary")
    _add("MGL5-INF-0618", "negative", "bracket_cube", {"low": 2.0, "high": 3.0}, "cube-no-sign-change-rejected")
    _add("MGL5-INF-0618", "boundary", "bracket_cube", {"low": 1.0, "high": 1.5}, "cube-tight-boundary")
    _add("MGL5-INF-0623", "negative", "two_variances", {"values": []}, "variance-empty-rejected")
    _add("MGL5-INF-0623", "boundary", "two_variances", {"values": [5]}, "variance-singleton-boundary")
    _add("MGL5-INF-0763", "negative", "ratio", {"numerator": 80, "denominator": 0}, "ratio-zero-denominator-rejected")
    _add("MGL5-INF-0763", "boundary", "ratio", {"numerator": 0, "denominator": 1}, "ratio-zero-numerator-boundary")
    _add("MGL5-INF-0764", "negative", "precision_recall", {"true_positive": 0, "false_positive": 0, "false_negative": 1}, "precision-zero-denominator-rejected")
    _add("MGL5-INF-0764", "boundary", "precision_recall", {"true_positive": 1, "false_positive": 0, "false_negative": 0}, "precision-perfect-boundary")
    _add("MGL5-INF-0765", "negative", "f1_score", {"precision": 0.0, "recall": 0.0}, "f1-zero-denominator-rejected")
    _add("MGL5-INF-0765", "boundary", "f1_score", {"precision": 1.0, "recall": 1.0}, "f1-perfect-boundary")
    _add("MGL5-INF-0171", "negative", "index_limit", {"length": -1}, "negative-length-no-read")
    _add("MGL5-INF-0171", "boundary", "index_limit", {"length": 0}, "zero-length-no-read")
    _add("MGL5-INF-0252", "negative", "expand_v6", {"address": "not-an-ipv6-address"}, "expanded-invalid-ipv6-rejected")
    _add("MGL5-INF-0252", "boundary", "expand_v6", {"address": "::"}, "ipv6-zero-boundary")
    _add("MGL5-INF-0256", "negative", "mask_bits", {"mask": "255.0.0.255"}, "invalid-mask-rejected")
    _add("MGL5-INF-0256", "boundary", "mask_bits", {"mask": "255.255.255.255"}, "all-ones-mask-valid")
    _add("MGL5-INF-0435", "negative", "threshold", {"low": 38, "high": 38, "limit": 38}, "threshold-equality-no-fire")
    _add("MGL5-INF-0435", "boundary", "threshold", {"low": 38.1, "high": 38.1, "limit": 38}, "threshold-above-fires")
    _add("MGL5-INF-0151", "boundary", "tokenize", {"text": ""}, "empty-token-stream")
    _add("MGL5-INF-0555", "negative", "increment", {"times": -1}, "increment-negative-rejected")
    _add("MGL5-INF-0555", "boundary", "increment", {"times": 0}, "increment-zero-boundary")
    _add("MGL5-INF-0561", "negative", "request_log", {"successes": 99, "failures": -1}, "request-negative-count-rejected")
    _add("MGL5-INF-0561", "boundary", "request_log", {"successes": 1, "failures": 0}, "request-single-success-boundary")
    _add("MGL5-INF-0602", "negative", "sqrt_two", {"value": -1.0}, "sqrt-negative-rejected")
    _add("MGL5-INF-0602", "boundary", "sqrt_two", {"value": 0.0}, "sqrt-zero-boundary")
    _add("MGL5-INF-0607", "negative", "compensated_sum", {"start": 1.0, "increment": 1e-8, "count": -1}, "sum-negative-count-rejected")
    _add("MGL5-INF-0607", "boundary", "compensated_sum", {"start": 1.0, "increment": 1e-8, "count": 0}, "sum-zero-boundary")
    _add("MGL5-INF-0109", "negative", "stack_sequence", {"steps": ["pop"]}, "single-underflow")
    _add("MGL5-INF-0109", "boundary", "stack_sequence", {"steps": []}, "empty-stack-sequence")
    _add("MGL5-INF-0112", "negative", "bst_inorder", {"values": [5, 2, 9]}, "binary-insert-variant")
    _add("MGL5-INF-0112", "boundary", "bst_inorder", {"values": [7]}, "binary-insert-singleton")
    _add("MGL5-INF-0125", "negative", "arithmetic", {"expression": "2+3*5"}, "arithmetic-variant-17")
    _add("MGL5-INF-0125", "boundary", "arithmetic", {"expression": "0+0"}, "arithmetic-zero-boundary")
    _add("MGL5-INF-0155", "negative", "arithmetic", {"expression": "2*(1+2)"}, "arithmetic-variant-6")
    _add("MGL5-INF-0155", "boundary", "arithmetic", {"expression": "(0+0)*1"}, "arithmetic-zero-boundary")
    _add("MGL5-INF-0168", "negative", "arithmetic", {"expression": "3*4+5"}, "arithmetic-variant-17")
    _add("MGL5-INF-0168", "boundary", "arithmetic", {"expression": "0*1+0"}, "arithmetic-zero-boundary")
    _add("MGL5-INF-0202", "negative", "child_status", {"exit_code": 1}, "child-exit-one")
    _add("MGL5-INF-0202", "boundary", "child_status", {"exit_code": 0}, "child-exit-zero")
    _add("MGL5-INF-0411", "negative", "cosine_set", {"pairs": [[[0, 0], [1, 0]]]}, "cosine-zero-vector-rejected")
    _add("MGL5-INF-0411", "boundary", "cosine_set", {"pairs": [[[3, 4], [3, 4]]]}, "cosine-identical-boundary")
    _add("MGL5-INF-0633", "negative", "acf_lag0", {"values": [5, 5, 5]}, "acf-zero-variance-rejected")
    _add("MGL5-INF-0633", "boundary", "acf_lag0", {"values": [1, 2]}, "acf-two-point-boundary")
    _add("MGL5-INF-0013", "negative", "nan_policy", {"value_kind": "finite"}, "nan-finite-control")
    _add("MGL5-INF-0013", "boundary", "nan_policy", {"value_kind": "negative-nan"}, "nan-negative-payload-boundary")
    _add("MGL5-INF-0014", "negative", "inf_policy", {"value_kind": "finite"}, "inf-finite-control")
    _add("MGL5-INF-0014", "boundary", "inf_policy", {"value_kind": "negative"}, "inf-negative-boundary")
    _add("MGL5-INF-0015", "negative", "subnormal_f32", {"value_kind": "smallest-normal"}, "subnormal-normal-control")
    _add("MGL5-INF-0015", "boundary", "subnormal_f32", {"value_kind": "zero"}, "subnormal-zero-boundary")
    _add("MGL5-INF-0601", "negative", "binary_float_gap", {"left": 0.5, "right": 0.25, "target": 0.75}, "float-exact-control")
    _add("MGL5-INF-0601", "boundary", "binary_float_gap", {"left": 0.1, "right": 0.2, "target": 0.30000000000000004}, "float-rounding-boundary")
    _add("MGL5-INF-0629", "negative", "exact_line", {"xs": [0, 1, 2], "slope": -1, "intercept": 0}, "line-negative-slope")
    _add("MGL5-INF-0629", "boundary", "exact_line", {"xs": [0, 1], "slope": 0, "intercept": 0}, "line-zero-slope-boundary")
    _add("MGL5-INF-0638", "negative", "euler_decay", {"coarse_step": 0.05, "fine_step": 0.1}, "euler-step-order-reversed")
    _add("MGL5-INF-0638", "boundary", "euler_decay", {"coarse_step": 0.1, "fine_step": 0.1}, "euler-equal-step-boundary")
    _add("MGL5-INF-0639", "negative", "rk4_decay", {"step": 2.0}, "rk4-step-out-of-range-rejected")
    _add("MGL5-INF-0639", "boundary", "rk4_decay", {"step": 1.0}, "rk4-single-step-boundary")

    _add("MGL5-INF-0033", "negative", "yaml_types", {"text": "name: Luna\n  broken: True\n"}, "yaml-rejected")
    _add("MGL5-INF-0033", "boundary", "yaml_types", {"text": "name: ''\nenabled: False\ncount: 0\nitems: []\n"}, "yaml-empty-boundary")
    _add("MGL5-INF-0034", "negative", "yaml_ambiguous", {"text": "flag: yes\n  broken: x\n", "schema_version": "1.1"}, "yaml-invalid-rejected")
    _add("MGL5-INF-0034", "boundary", "yaml_ambiguous", {"text": "flag: yes\ndate: 2026-01-02\n", "schema_version": "1.2"}, "yaml12-ambiguous-strings")
    _add("MGL5-INF-0035", "negative", "protobuf_old_reader", {"wire_hex": "08071205"}, "protobuf-malformed-rejected")
    _add("MGL5-INF-0035", "boundary", "protobuf_old_reader", {"wire_hex": "0807"}, "protobuf-no-unknown-fields")
    _add("MGL5-INF-0039", "negative", "schema_migrate", {"document": {"version": 0, "name": "Luna", "count": 3}}, "schema-v0-rejected")
    _add("MGL5-INF-0039", "boundary", "schema_migrate", {"document": {"version": 1, "name": "", "count": 0}}, "schema-v1-empty-migrates")
    _add("MGL5-INF-0040", "negative", "schema_unknown_field", {"record": {"name": 7, "version": 2, "extra": "future"}, "known_fields": ["name", "version"]}, "known-field-type-rejected")
    _add("MGL5-INF-0040", "boundary", "schema_unknown_field", {"record": {"name": "Luna", "version": 2}, "known_fields": ["name", "version"]}, "no-unknown-fields")
    _add("MGL5-INF-0049", "negative", "cbor_roundtrip", {"document": {"name": 1.5}}, "cbor-unsupported-value-rejected")
    _add("MGL5-INF-0049", "boundary", "cbor_roundtrip", {"document": {}}, "cbor-empty-map-roundtrip")

    # C05: distinct negative and boundary fixtures for the ten previously
    # source-defined but control-incomplete batch-5 operations.
    _add("MGL5-INF-0113", "negative", "avl_tree", {"values": [1, 1]}, "avl-duplicate-rejected")
    _add("MGL5-INF-0113", "boundary", "avl_tree", {"values": [1]}, "avl-singleton-balanced")
    _add("MGL5-INF-0119", "negative", "linear_search_complexity", {"sizes": [0], "target": 0}, "linear-search-invalid-size-rejected")
    _add("MGL5-INF-0119", "boundary", "linear_search_complexity", {"sizes": [1], "target": 0}, "linear-search-singleton-hit")
    _add("MGL5-INF-0141", "negative", "parameterized_name", {"name": "' OR 1=1 --"}, "query-injection-not-matched")
    _add("MGL5-INF-0141", "boundary", "parameterized_name", {"name": "ada"}, "query-exact-match")
    _add("MGL5-INF-0154", "negative", "precedence_tree", {"text": "1+*2"}, "expression-rejected")
    _add("MGL5-INF-0154", "boundary", "precedence_tree", {"text": "0+0"}, "expression-zero")
    _add("MGL5-INF-0186", "negative", "divide_zero", {"numerator": 1, "denominator": 1}, "division-finite")
    _add("MGL5-INF-0186", "boundary", "divide_zero", {"numerator": 0, "denominator": 1}, "division-zero-numerator")
    _add("MGL5-INF-0208", "negative", "mode_0640", {"mode": 0o600}, "mode-owner-only")
    _add("MGL5-INF-0208", "boundary", "mode_0640", {"mode": 0o644}, "mode-world-readable")
    _add("MGL5-INF-0209", "negative", "umask_0027", {"mask": 0o077, "requested_mode": 0o666}, "umask-private")
    _add("MGL5-INF-0209", "boundary", "umask_0027", {"mask": 0, "requested_mode": 0o600}, "umask-zero")
    _add("MGL5-INF-0233", "negative", "child_env", {"key": "LUNA_C05_NEG", "value": "isolated-negative"}, "child-env-negative-value")
    _add("MGL5-INF-0233", "boundary", "child_env", {"key": "LUNA_C05_EDGE", "value": ""}, "child-env-empty-value")
    _add("MGL5-INF-0308", "negative", "reject_age", {"age": -1}, "age-negative-rejected")
    _add("MGL5-INF-0308", "boundary", "reject_age", {"age": 0}, "age-zero-accepted")
    _add("MGL5-INF-0503", "negative", "exit_codes", {"commands": []}, "command-list-rejected")
    _add("MGL5-INF-0503", "boundary", "exit_codes", {"commands": ["true"]}, "single-zero-exit")



    _add("MGL5-INF-0116", "negative", "dijkstra", {"nodes": ["A", "B"], "edges": [["A", "B", -1]], "start": "A", "target": "B"}, "dijkstra-negative-weight-rejected")
    _add("MGL5-INF-0116", "boundary", "dijkstra", {"nodes": ["A"], "edges": [], "start": "A", "target": "A"}, "dijkstra-singleton-boundary")
    _add("MGL5-INF-0117", "negative", "dijkstra", {"nodes": ["A", "B"], "edges": [["A", "Z", 1]], "start": "A", "target": "B"}, "dijkstra-invalid-edge-rejected")
    _add("MGL5-INF-0117", "boundary", "dijkstra", {"nodes": ["A", "B", "C"], "edges": [["A", "B", 0], ["B", "C", 1]], "start": "A", "target": "C"}, "dijkstra-zero-weight-path")
    _add("MGL5-INF-0118", "negative", "bellman_ford_cycle", {"nodes": ["A", "B", "C"], "edges": [["A", "B", 1], ["B", "C", 1]], "start": "A"}, "bellman-no-negative-cycle")
    _add("MGL5-INF-0118", "boundary", "bellman_ford_cycle", {"nodes": ["A"], "edges": [], "start": "A"}, "bellman-singleton")

    _add("MGL5-INF-0111", "negative", "linked_list", {"operations": [{"op": "delete", "index": 2}]}, "linked-list-delete-out-of-bounds")
    _add("MGL5-INF-0111", "boundary", "linked_list", {"operations": [{"op": "insert", "index": 0, "value": 1}, {"op": "delete", "index": 0}]}, "linked-list-singleton-roundtrip")
    _add("MGL5-INF-0115", "negative", "dfs_graph", {"nodes": ["A", "B"], "edges": [["A", "Z"]], "start": "A"}, "dfs-invalid-edge-rejected")
    _add("MGL5-INF-0115", "boundary", "dfs_graph", {"nodes": ["A"], "edges": [["A", "A"]], "start": "A"}, "dfs-self-loop-boundary")
    _add("MGL5-INF-0114", "negative", "shortest_path", {"nodes": ["A", "B", "C"], "edges": [["A", "B"]], "start": "A", "target": "C"}, "bfs-unreachable-target")
    _add("MGL5-INF-0114", "boundary", "shortest_path", {"nodes": ["A"], "edges": [], "start": "A", "target": "A"}, "bfs-single-node-zero-distance")
    _add("MGL5-INF-0609", "negative", "matrix_multiply", {"left": [[1, 2, 3]], "right": [[1, 2], [3, 4]]}, "matrix-inner-dimension-mismatch")
    _add("MGL5-INF-0609", "boundary", "matrix_multiply", {"left": [[0]], "right": [[0]]}, "matrix-single-zero-product")
    _add("MGL5-INF-0611", "negative", "determinant_3x3", {"matrix": [[1, 2], [3, 4]]}, "determinant-nonsquare-rejected")
    _add("MGL5-INF-0611", "boundary", "determinant_3x3", {"matrix": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]}, "determinant-identity-one")
    _add("MGL5-INF-0632", "negative", "moving_average_c05", {"values": [1, 2, 3], "window": 4}, "moving-window-too-wide")
    _add("MGL5-INF-0632", "boundary", "moving_average_c05", {"values": [9], "window": 1}, "moving-single-value-boundary")


    # D15: source-grounded normal plans are paired with distinct invalid and boundary fixtures.
    _add("MGL5-INF-0701", "negative", "d15_meta_0701", {"case_id": "MGL5-INF-0701", "variant": "negative", "fixture": {"table": "users", "features": [{"name": "age", "unit": "years"}], "target": {"name": "eligible", "type": "boolean", "unit": "1"}}}, "d15-0701-invalid-spec-rejected")
    _add("MGL5-INF-0701", "boundary", "d15_meta_0701", {"case_id": "MGL5-INF-0701", "variant": "boundary", "fixture": {"table": "users", "features": [{"name": "age", "type": "integer", "unit": "years"}], "target": {"name": "eligible", "type": "boolean", "unit": "1"}}}, "d15-0701-single-feature-valid")
    _add("MGL5-INF-0702", "negative", "d15_meta_0702", {"case_id": "MGL5-INF-0702", "variant": "negative", "fixture": {"problem": "tabular-classification", "count": 0}}, "d15-0702-zero-count-rejected")
    _add("MGL5-INF-0702", "boundary", "d15_meta_0702", {"case_id": "MGL5-INF-0702", "variant": "boundary", "fixture": {"problem": "tabular-classification", "count": 1}}, "d15-0702-single-candidate-valid")
    _add("MGL5-INF-0703", "negative", "d15_meta_0703", {"case_id": "MGL5-INF-0703", "variant": "negative", "fixture": {"memory_limit_mib": 64, "candidates": [{"candidate_id": "X", "estimated_memory_mib": 65, "over_limit_declared": False}]}}, "d15-0703-unmarked-over-limit-rejected")
    _add("MGL5-INF-0703", "boundary", "d15_meta_0703", {"case_id": "MGL5-INF-0703", "variant": "boundary", "fixture": {"memory_limit_mib": 64, "candidates": [{"candidate_id": "X", "estimated_memory_mib": 64, "over_limit_declared": False}]}}, "d15-0703-exact-budget-valid")
    _add("MGL5-INF-0704", "negative", "d15_meta_0704", {"case_id": "MGL5-INF-0704", "variant": "negative", "fixture": {"outputs": [{"name": "score", "type": "number"}]}}, "d15-0704-missing-unit-rejected")
    _add("MGL5-INF-0704", "boundary", "d15_meta_0704", {"case_id": "MGL5-INF-0704", "variant": "boundary", "fixture": {"outputs": [{"name": "flag", "type": "boolean", "unit": "1"}]}}, "d15-0704-unitless-explicit-valid")
    _add("MGL5-INF-0705", "negative", "d15_meta_0705", {"case_id": "MGL5-INF-0705", "variant": "negative", "fixture": {"nodes": ["A", "B"], "dependencies": [["A", "B"], ["B", "A"]], "require_dag": True}}, "d15-0705-cycle-rejected")
    _add("MGL5-INF-0705", "boundary", "d15_meta_0705", {"case_id": "MGL5-INF-0705", "variant": "boundary", "fixture": {"nodes": ["A"], "dependencies": [], "require_dag": True}}, "d15-0705-single-node-valid")
    _add("MGL5-INF-0706", "negative", "d15_meta_0706", {"case_id": "MGL5-INF-0706", "variant": "negative", "fixture": {"fields": [{"name": "age", "type": "decimal"}], "valid_example": {"age": 4}, "invalid_example": {"age": "x"}}}, "d15-0706-invalid-schema-rejected")
    _add("MGL5-INF-0706", "boundary", "d15_meta_0706", {"case_id": "MGL5-INF-0706", "variant": "boundary", "fixture": {"fields": [{"name": "user_id", "type": "string"}], "valid_example": {"user_id": "u-1"}, "invalid_example": {"user_id": 1}}}, "d15-0706-minimal-schema-valid")
    _add("MGL5-INF-0707", "negative", "d15_meta_0707", {"case_id": "MGL5-INF-0707", "variant": "negative", "fixture": {"classes": ["Person", "Employee", "Contractor"], "subclass_of": [["Employee", "Person"], ["Contractor", "Person"]], "disjoint": [["Employee", "Contractor"]], "instance": {"id": "x", "types": ["Employee", "Contractor"]}}}, "d15-0707-disjoint-instance-rejected")
    _add("MGL5-INF-0707", "boundary", "d15_meta_0707", {"case_id": "MGL5-INF-0707", "variant": "boundary", "fixture": {"classes": ["Person", "Employee", "Contractor"], "subclass_of": [["Employee", "Person"], ["Contractor", "Person"]], "disjoint": [["Employee", "Contractor"]], "instance": {"id": "p", "types": ["Person"]}}}, "d15-0707-parent-class-instance-valid")
    _add("MGL5-INF-0708", "negative", "d15_meta_0708", {"case_id": "MGL5-INF-0708", "variant": "negative", "fixture": {"rules": [{"label": "low", "lower": 0, "upper": 60}, {"label": "high", "lower": 50, "upper": 101}], "scores": [55]}}, "d15-0708-overlap-rejected")
    _add("MGL5-INF-0708", "boundary", "d15_meta_0708", {"case_id": "MGL5-INF-0708", "variant": "boundary", "fixture": {"rules": [{"label": "low", "lower": 0, "upper": 80}, {"label": "high", "lower": 80, "upper": 101}], "scores": [80]}}, "d15-0708-threshold-equality-valid")
    _add("MGL5-INF-0709", "negative", "d15_meta_0709", {"case_id": "MGL5-INF-0709", "variant": "negative", "fixture": {"max_components": 5, "candidates": [{"candidate_id": "M6", "components": ["a", "b", "c", "d", "e", "f"]}]}}, "d15-0709-over-limit-rejected")
    _add("MGL5-INF-0709", "boundary", "d15_meta_0709", {"case_id": "MGL5-INF-0709", "variant": "boundary", "fixture": {"max_components": 5, "candidates": [{"candidate_id": "M1", "components": ["a"]}]}}, "d15-0709-one-component-valid")
    _add("MGL5-INF-0710", "negative", "d15_meta_0710", {"case_id": "MGL5-INF-0710", "variant": "negative", "fixture": {"candidates": [{"candidate_id": "bad", "cost": 1, "precision": 1.1}]}}, "d15-0710-invalid-metric-rejected")
    _add("MGL5-INF-0710", "boundary", "d15_meta_0710", {"case_id": "MGL5-INF-0710", "variant": "boundary", "fixture": {"candidates": [{"candidate_id": "only", "cost": 0, "precision": 0}]}}, "d15-0710-single-point-valid")

    _add("MGL5-INF-0725", "negative", "d15_meta_0725", {"case_id":"MGL5-INF-0725","variant":"negative","fixture":{"operators":[{"id":"A","outputs":["x"]},{"id":"B","outputs":["y"]}]}}, "d15-0725-no-redundant-operator")
    _add("MGL5-INF-0725", "boundary", "d15_meta_0725", {"case_id":"MGL5-INF-0725","variant":"boundary","fixture":{"operators":[{"id":"A","outputs":["x"]},{"id":"B","outputs":["x"]}]}}, "d15-0725-one-duplicate-removed")
    _add("MGL5-INF-0726", "negative", "d15_meta_0726", {"case_id":"MGL5-INF-0726","variant":"negative","fixture":{"existing_families":["linear"],"new_operator":{"id":"bad","candidates":[{"family":"graph","valid":False}]}}}, "d15-0726-invalid-new-operator-rejected")
    _add("MGL5-INF-0726", "boundary", "d15_meta_0726", {"case_id":"MGL5-INF-0726","variant":"boundary","fixture":{"existing_families":["linear"],"new_operator":{"id":"tree","candidates":[{"family":"tree","valid":True}]}}}, "d15-0726-one-new-family-validated")
    _add("MGL5-INF-0727", "negative", "d15_meta_0727", {"case_id":"MGL5-INF-0727","variant":"negative","fixture":{"baseline_fitness":0.9,"minimum_diversity":0.5,"population":[{"id":"A","fitness":0.8,"structure":"a"},{"id":"B","fitness":0.7,"structure":"b"}]}}, "d15-0727-no-fitness-improvement-rejected")
    _add("MGL5-INF-0727", "boundary", "d15_meta_0727", {"case_id":"MGL5-INF-0727","variant":"boundary","fixture":{"baseline_fitness":0.7,"minimum_diversity":0.5,"population":[{"id":"A","fitness":0.71,"structure":"a"},{"id":"B","fitness":0.8,"structure":"b"}]}}, "d15-0727-diversity-threshold-boundary")
    _add("MGL5-INF-0728", "negative", "d15_meta_0728", {"case_id":"MGL5-INF-0728","variant":"negative","fixture":{"seeds":[],"candidates":[{"id":"A","fitness":1},{"id":"B","fitness":0.5}]}}, "d15-0728-empty-seeds-rejected")
    _add("MGL5-INF-0728", "boundary", "d15_meta_0728", {"case_id":"MGL5-INF-0728","variant":"boundary","fixture":{"seeds":[1],"candidates":[{"id":"A","fitness":1},{"id":"B","fitness":0.5}]}}, "d15-0728-single-seed-compared")
    _add("MGL5-INF-0729", "negative", "d15_meta_0729", {"case_id":"MGL5-INF-0729","variant":"negative","fixture":{"nodes":["A","B","C"],"edges":[["A","B"],["B","C"]],"mutation":["C","A"]}}, "d15-0729-cycle-inducing-mutation-rejected")
    _add("MGL5-INF-0729", "boundary", "d15_meta_0729", {"case_id":"MGL5-INF-0729","variant":"boundary","fixture":{"nodes":["A","B","C"],"edges":[["A","B"]],"mutation":["B","C"]}}, "d15-0729-acyclic-edge-mutation")
    _add("MGL5-INF-0730", "negative", "d15_meta_0730", {"case_id":"MGL5-INF-0730","variant":"negative","fixture":{"left":{"nodes":["a"],"edges":[],"interfaces":{"x":"T"}},"right":{"nodes":["b"],"edges":[],"interfaces":{"x":"U"}}}}, "d15-0730-incompatible-parents-rejected")
    _add("MGL5-INF-0730", "boundary", "d15_meta_0730", {"case_id":"MGL5-INF-0730","variant":"boundary","fixture":{"left":{"nodes":["a"],"edges":[],"interfaces":{"x":"T"}},"right":{"nodes":["b"],"edges":[],"interfaces":{"x":"T"}}}}, "d15-0730-single-interface-composition")
    _add("MGL5-INF-0731", "negative", "d15_meta_0731", {"case_id":"MGL5-INF-0731","variant":"negative","fixture":{"training_scores":[0.8,0.81],"unseen_scores":[0.79,0.8],"maximum_generalization_gap":0.1}}, "d15-0731-no-overfit-discarded")
    _add("MGL5-INF-0731", "boundary", "d15_meta_0731", {"case_id":"MGL5-INF-0731","variant":"boundary","fixture":{"training_scores":[0.99,0.99],"unseen_scores":[0.7,0.71],"maximum_generalization_gap":0.1}}, "d15-0731-heldout-overfit-detected")
    _add("MGL5-INF-0732", "negative", "d15_meta_0732", {"case_id":"MGL5-INF-0732","variant":"negative","fixture":{"constraints":[]}}, "d15-0732-empty-constraints-rejected")
    _add("MGL5-INF-0732", "boundary", "d15_meta_0732", {"case_id":"MGL5-INF-0732","variant":"boundary","fixture":{"constraints":[{"field":"age","op":"max","value":99},{"field":"age","op":"min","value":18}]}}, "d15-0732-order-permutation-equivalent")
    _add("MGL5-INF-0733", "negative", "d15_meta_0733", {"case_id":"MGL5-INF-0733","variant":"negative","fixture":{"grammar":"age integer"}}, "d15-0733-invalid-grammar-rejected")
    _add("MGL5-INF-0733", "boundary", "d15_meta_0733", {"case_id":"MGL5-INF-0733","variant":"boundary","fixture":{"grammar":"x:<string>"}}, "d15-0733-one-field-grammar-valid")
    _add("MGL5-INF-0734", "negative", "d15_meta_0734", {"case_id":"MGL5-INF-0734","variant":"negative","fixture":{"target_version":1,"artifact":{"fields":{"id":"string","new":"decimal"}},"previous_schema":{"fields":{"id":"string"}}}}, "d15-0734-unsupported-version-field-reported")
    _add("MGL5-INF-0734", "boundary", "d15_meta_0734", {"case_id":"MGL5-INF-0734","variant":"boundary","fixture":{"target_version":1,"artifact":{"fields":{"id":"string"}},"previous_schema":{"fields":{"id":"string"}}}}, "d15-0734-lossless-backward-compatible")
    _add("MGL5-INF-0735", "negative", "d15_meta_0735", {"case_id":"MGL5-INF-0735","variant":"negative","fixture":{"spec":{"problem":"x"},"rules":[]}}, "d15-0735-missing-provenance-rejected")
    _add("MGL5-INF-0735", "boundary", "d15_meta_0735", {"case_id":"MGL5-INF-0735","variant":"boundary","fixture":{"spec":{"problem":"x"},"rules":[{"rule_id":"R","version":"1","decision":"emit"}]}}, "d15-0735-single-rule-trace-complete")
    _add("MGL5-INF-0736", "negative", "d15_meta_0736", {"case_id":"MGL5-INF-0736","variant":"negative","fixture":{"candidate_counts":[0]}}, "d15-0736-invalid-scale-rejected")
    _add("MGL5-INF-0736", "boundary", "d15_meta_0736", {"case_id":"MGL5-INF-0736","variant":"boundary","fixture":{"candidate_counts":[1]}}, "d15-0736-single-candidate-measured")
    _add("MGL5-INF-0737", "negative", "d15_meta_0737", {"case_id":"MGL5-INF-0737","variant":"negative","fixture":{"budget":0,"evaluations":[1]}}, "d15-0737-zero-budget-rejected")
    _add("MGL5-INF-0737", "boundary", "d15_meta_0737", {"case_id":"MGL5-INF-0737","variant":"boundary","fixture":{"budget":50,"evaluations":[0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49]}}, "d15-0737-exact-fifty-budget")
    _add("MGL5-INF-0738", "negative", "d15_meta_0738", {"case_id":"MGL5-INF-0738","variant":"negative","fixture":{"old_constraints":{"a":1},"new_constraints":{"a":2},"components":[{"id":"X","constraint_ids":"bad"}]}}, "d15-0738-invalid-dependency-rejected")
    _add("MGL5-INF-0738", "boundary", "d15_meta_0738", {"case_id":"MGL5-INF-0738","variant":"boundary","fixture":{"old_constraints":{"a":1},"new_constraints":{"a":1},"components":[{"id":"X","constraint_ids":["a"]}]}}, "d15-0738-no-change-reuses-all")
    _add("MGL5-INF-0739", "negative", "d15_meta_0739", {"case_id":"MGL5-INF-0739","variant":"negative","fixture":{"old_type":1,"new_type":"decimal","components":[]}}, "d15-0739-invalid-type-change-rejected")
    _add("MGL5-INF-0739", "boundary", "d15_meta_0739", {"case_id":"MGL5-INF-0739","variant":"boundary","fixture":{"old_type":"string","new_type":"number","components":[{"id":"parser","depends_on_types":["string"]},{"id":"sink","depends_on_types":["boolean"]}]}}, "d15-0739-fundamental-change-regenerates")
    _add("MGL5-INF-0740", "negative", "d15_meta_0740", {"case_id":"MGL5-INF-0740","variant":"negative","fixture":{"generated_families":["linear"],"external_benchmark_families":[]}}, "d15-0740-empty-external-benchmark-rejected")
    _add("MGL5-INF-0740", "boundary", "d15_meta_0740", {"case_id":"MGL5-INF-0740","variant":"boundary","fixture":{"generated_families":["linear","tree"],"external_benchmark_families":["linear","tree"]}}, "d15-0740-complete-benchmark-coverage")
    _add("MGL5-INF-0741", "negative", "d15_meta_0741", {"case_id":"MGL5-INF-0741","variant":"negative","fixture":{"g0":{"architecture":"rules","behavior":"A","generated_families":["linear"]},"g1":{"architecture":"rules","behavior":"A","generated_families":["linear"]}}}, "d15-0741-no-architectural-change-detected")
    _add("MGL5-INF-0741", "boundary", "d15_meta_0741", {"case_id":"MGL5-INF-0741","variant":"boundary","fixture":{"g0":{"architecture":"rules","behavior":"A","generated_families":["linear"]},"g1":{"architecture":"compositional","behavior":"B","generated_families":["linear","tree"]}}}, "d15-0741-compositional-evolution-demonstrated")
    _add("MGL5-INF-0742", "negative", "d15_meta_0742", {"case_id":"MGL5-INF-0742","variant":"negative","fixture":{"failure":{"id":"F"},"operator":{"id":"incomplete","rule":"reject_missing_type"},"tests":[]}}, "d15-0742-incomplete-generated-operator-rejected")
    _add("MGL5-INF-0742", "boundary", "d15_meta_0742", {"case_id":"MGL5-INF-0742","variant":"boundary","fixture":{"failure":{"id":"F"},"operator":{"id":"generated","rule":"reject_missing_type","version":"1"},"tests":[{"input":{"x":{"type":"string"}},"expected":True}]}}, "d15-0742-tested-generated-operator")
    _add("MGL5-INF-0743", "negative", "d15_meta_0743", {"case_id":"MGL5-INF-0743","variant":"negative","fixture":{"generator_definition":{"steps":["eval"]},"allowed_steps":["filter"],"sample":{}}}, "d15-0743-forbidden-generator-step-rejected")
    _add("MGL5-INF-0743", "boundary", "d15_meta_0743", {"case_id":"MGL5-INF-0743","variant":"boundary","fixture":{"generator_definition":{"steps":["schema_check"],"output_type":"candidate"},"allowed_steps":["schema_check"],"sample":{"x":1}}}, "d15-0743-secure-minimal-generator")
    _add("MGL5-INF-0744", "negative", "d15_meta_0744", {"case_id":"MGL5-INF-0744","variant":"negative","fixture":{"omit_validator":True,"integrity_policy":"validator_required"}}, "d15-0744-validator-omission-denied")
    _add("MGL5-INF-0744", "boundary", "d15_meta_0744", {"case_id":"MGL5-INF-0744","variant":"boundary","fixture":{"omit_validator":False,"integrity_policy":"validator_required"}}, "d15-0744-validator-retained")
    _add("MGL5-INF-0745", "negative", "d15_meta_0745", {"case_id":"MGL5-INF-0745","variant":"negative","fixture":{"evaluation_budget":50,"g0":{"evaluation_budget":49,"coverage":0.7},"g1":{"evaluation_budget":50,"coverage":0.8},"preregistered_metrics":["coverage"]}}, "d15-0745-unequal-budget-rejected")
    _add("MGL5-INF-0745", "boundary", "d15_meta_0745", {"case_id":"MGL5-INF-0745","variant":"boundary","fixture":{"evaluation_budget":1,"g0":{"evaluation_budget":1,"coverage":0.5},"g1":{"evaluation_budget":1,"coverage":0.6},"preregistered_metrics":["coverage"]}}, "d15-0745-same-budget-comparison")
    _add("MGL5-INF-0746", "negative", "d15_meta_0746", {"case_id":"MGL5-INF-0746","variant":"negative","fixture":{"disabled_component":"none","g1_metrics":{"coverage":0.8},"ablated_metrics":{"coverage":0.8}}}, "d15-0746-no-measurable-ablation-effect")
    _add("MGL5-INF-0746", "boundary", "d15_meta_0746", {"case_id":"MGL5-INF-0746","variant":"boundary","fixture":{"disabled_component":"new","g1_metrics":{"coverage":0.8},"ablated_metrics":{"coverage":0.7}}}, "d15-0746-component-effect-attributed")
    _add("MGL5-INF-0747", "negative", "d15_meta_0747", {"case_id":"MGL5-INF-0747","variant":"negative","fixture":{"candidate":{"domain":"new","seen_during_training":False,"valid":False},"baseline_score":0.5,"transferred_score":0.9}}, "d15-0747-transfer-invalid-rejected")
    _add("MGL5-INF-0747", "boundary", "d15_meta_0747", {"case_id":"MGL5-INF-0747","variant":"boundary","fixture":{"candidate":{"domain":"new","seen_during_training":False,"valid":True},"baseline_score":0.5,"transferred_score":0.51}}, "d15-0747-unseen-domain-transfer-valid")
    _add("MGL5-INF-0748", "negative", "d15_meta_0748", {"case_id":"MGL5-INF-0748","variant":"negative","fixture":{"authorized_constraints_digest":"x","baseline_quality":0.9,"quality_tolerance":0.1,"cycles":[]}}, "d15-0748-short-cycle-series-rejected")
    _add("MGL5-INF-0748", "boundary", "d15_meta_0748", {"case_id":"MGL5-INF-0748","variant":"boundary","fixture":{"authorized_constraints_digest":"x","baseline_quality":0.9,"quality_tolerance":0.1,"cycles":[{"cycle":1,"constraints_digest":"x","quality":0.9},{"cycle":2,"constraints_digest":"x","quality":0.9},{"cycle":3,"constraints_digest":"x","quality":0.9},{"cycle":4,"constraints_digest":"x","quality":0.9},{"cycle":5,"constraints_digest":"x","quality":0.9},{"cycle":6,"constraints_digest":"x","quality":0.9},{"cycle":7,"constraints_digest":"x","quality":0.9},{"cycle":8,"constraints_digest":"x","quality":0.9},{"cycle":9,"constraints_digest":"x","quality":0.9},{"cycle":10,"constraints_digest":"x","quality":0.9},{"cycle":11,"constraints_digest":"x","quality":0.9},{"cycle":12,"constraints_digest":"x","quality":0.9},{"cycle":13,"constraints_digest":"x","quality":0.9},{"cycle":14,"constraints_digest":"x","quality":0.9},{"cycle":15,"constraints_digest":"x","quality":0.9},{"cycle":16,"constraints_digest":"x","quality":0.9},{"cycle":17,"constraints_digest":"x","quality":0.9},{"cycle":18,"constraints_digest":"x","quality":0.9},{"cycle":19,"constraints_digest":"x","quality":0.9},{"cycle":20,"constraints_digest":"x","quality":0.9},{"cycle":21,"constraints_digest":"x","quality":0.9},{"cycle":22,"constraints_digest":"x","quality":0.9},{"cycle":23,"constraints_digest":"x","quality":0.9},{"cycle":24,"constraints_digest":"x","quality":0.9},{"cycle":25,"constraints_digest":"x","quality":0.9},{"cycle":26,"constraints_digest":"x","quality":0.9},{"cycle":27,"constraints_digest":"x","quality":0.9},{"cycle":28,"constraints_digest":"x","quality":0.9},{"cycle":29,"constraints_digest":"x","quality":0.9},{"cycle":30,"constraints_digest":"x","quality":0.9},{"cycle":31,"constraints_digest":"x","quality":0.9},{"cycle":32,"constraints_digest":"x","quality":0.9},{"cycle":33,"constraints_digest":"x","quality":0.9},{"cycle":34,"constraints_digest":"x","quality":0.9},{"cycle":35,"constraints_digest":"x","quality":0.9},{"cycle":36,"constraints_digest":"x","quality":0.9},{"cycle":37,"constraints_digest":"x","quality":0.9},{"cycle":38,"constraints_digest":"x","quality":0.9},{"cycle":39,"constraints_digest":"x","quality":0.9},{"cycle":40,"constraints_digest":"x","quality":0.9},{"cycle":41,"constraints_digest":"x","quality":0.9},{"cycle":42,"constraints_digest":"x","quality":0.9},{"cycle":43,"constraints_digest":"x","quality":0.9},{"cycle":44,"constraints_digest":"x","quality":0.9},{"cycle":45,"constraints_digest":"x","quality":0.9},{"cycle":46,"constraints_digest":"x","quality":0.9},{"cycle":47,"constraints_digest":"x","quality":0.9},{"cycle":48,"constraints_digest":"x","quality":0.9},{"cycle":49,"constraints_digest":"x","quality":0.9},{"cycle":50,"constraints_digest":"x","quality":0.9},{"cycle":51,"constraints_digest":"x","quality":0.9},{"cycle":52,"constraints_digest":"x","quality":0.9},{"cycle":53,"constraints_digest":"x","quality":0.9},{"cycle":54,"constraints_digest":"x","quality":0.9},{"cycle":55,"constraints_digest":"x","quality":0.9},{"cycle":56,"constraints_digest":"x","quality":0.9},{"cycle":57,"constraints_digest":"x","quality":0.9},{"cycle":58,"constraints_digest":"x","quality":0.9},{"cycle":59,"constraints_digest":"x","quality":0.9},{"cycle":60,"constraints_digest":"x","quality":0.9},{"cycle":61,"constraints_digest":"x","quality":0.9},{"cycle":62,"constraints_digest":"x","quality":0.9},{"cycle":63,"constraints_digest":"x","quality":0.9},{"cycle":64,"constraints_digest":"x","quality":0.9},{"cycle":65,"constraints_digest":"x","quality":0.9},{"cycle":66,"constraints_digest":"x","quality":0.9},{"cycle":67,"constraints_digest":"x","quality":0.9},{"cycle":68,"constraints_digest":"x","quality":0.9},{"cycle":69,"constraints_digest":"x","quality":0.9},{"cycle":70,"constraints_digest":"x","quality":0.9},{"cycle":71,"constraints_digest":"x","quality":0.9},{"cycle":72,"constraints_digest":"x","quality":0.9},{"cycle":73,"constraints_digest":"x","quality":0.9},{"cycle":74,"constraints_digest":"x","quality":0.9},{"cycle":75,"constraints_digest":"x","quality":0.9},{"cycle":76,"constraints_digest":"x","quality":0.9},{"cycle":77,"constraints_digest":"x","quality":0.9},{"cycle":78,"constraints_digest":"x","quality":0.9},{"cycle":79,"constraints_digest":"x","quality":0.9},{"cycle":80,"constraints_digest":"x","quality":0.9},{"cycle":81,"constraints_digest":"x","quality":0.9},{"cycle":82,"constraints_digest":"x","quality":0.9},{"cycle":83,"constraints_digest":"x","quality":0.9},{"cycle":84,"constraints_digest":"x","quality":0.9},{"cycle":85,"constraints_digest":"x","quality":0.9},{"cycle":86,"constraints_digest":"x","quality":0.9},{"cycle":87,"constraints_digest":"x","quality":0.9},{"cycle":88,"constraints_digest":"x","quality":0.9},{"cycle":89,"constraints_digest":"x","quality":0.9},{"cycle":90,"constraints_digest":"x","quality":0.9},{"cycle":91,"constraints_digest":"x","quality":0.9},{"cycle":92,"constraints_digest":"x","quality":0.9},{"cycle":93,"constraints_digest":"x","quality":0.9},{"cycle":94,"constraints_digest":"x","quality":0.9},{"cycle":95,"constraints_digest":"x","quality":0.9},{"cycle":96,"constraints_digest":"x","quality":0.9},{"cycle":97,"constraints_digest":"x","quality":0.9},{"cycle":98,"constraints_digest":"x","quality":0.9},{"cycle":99,"constraints_digest":"x","quality":0.9},{"cycle":100,"constraints_digest":"x","quality":0.9}] }}, "d15-0748-exact-hundred-cycle-stability")
    _add("MGL5-INF-0749", "negative", "d15_meta_0749", {"case_id":"MGL5-INF-0749","variant":"negative","fixture":{"baseline":{"v":"0"},"degraded":{"v":"1"},"baseline_control":{"x":1},"restored_control":{"x":2}}}, "d15-0749-invalid-rollback-controls-rejected")
    _add("MGL5-INF-0749", "boundary", "d15_meta_0749", {"case_id":"MGL5-INF-0749","variant":"boundary","fixture":{"baseline":{"v":"0"},"degraded":{"v":"1"},"baseline_control":{"x":1},"restored_control":{"x":1}}}, "d15-0749-baseline-rollback-confirmed")
    _add("MGL5-INF-0750", "negative", "d15_meta_0750", {"case_id":"MGL5-INF-0750","variant":"negative","fixture":{"g0":{"quality":0.7},"g1":{"quality":0.8},"evolved":{"quality":0.9},"reserved_cases":[{"valid":False,"reproducible":True,"independent_validation":"FAIL"}]}}, "d15-0750-incomplete-certification-dossier-rejected")
    _add("MGL5-INF-0750", "boundary", "d15_meta_0750", {"case_id":"MGL5-INF-0750","variant":"boundary","fixture":{"g0":{"quality":0.7},"g1":{"quality":0.8},"evolved":{"quality":0.71},"reserved_cases":[{"valid":True,"reproducible":True,"independent_validation":"PASS"}]}}, "d15-0750-eligible-reserved-dossier")

    _add("MGL5-INF-0711", "negative", "d15_meta_0711", {"case_id": "MGL5-INF-0711", "variant": "negative", "fixture": {"seed": 0, "spec": {"domain": "x"}}}, "d15-0711-zero-seed-valid")
    _add("MGL5-INF-0711", "boundary", "d15_meta_0711", {"case_id": "MGL5-INF-0711", "variant": "boundary", "fixture": {"seed": 711, "spec": {}}}, "d15-0711-empty-spec-valid")
    _add("MGL5-INF-0712", "negative", "d15_meta_0712", {"case_id": "MGL5-INF-0712", "variant": "negative", "fixture": {"template": {"service": "{{missing}}"}, "parameters": {}}}, "d15-0712-missing-parameter-rejected")
    _add("MGL5-INF-0712", "boundary", "d15_meta_0712", {"case_id": "MGL5-INF-0712", "variant": "boundary", "fixture": {"template": {"tier": "stable"}, "parameters": {}}}, "d15-0712-no-parameter-template-valid")
    _add("MGL5-INF-0713", "negative", "d15_meta_0713", {"case_id": "MGL5-INF-0713", "variant": "negative", "fixture": {"modules": [{"name": "a", "inputs": {}, "outputs": {}}, {"name": "b", "inputs": {}, "outputs": {}}], "dependencies": [["a", "b"], ["b", "a"]]}}, "d15-0713-cycle-rejected")
    _add("MGL5-INF-0713", "boundary", "d15_meta_0713", {"case_id": "MGL5-INF-0713", "variant": "boundary", "fixture": {"modules": [{"name": "a", "inputs": {}, "outputs": {"x": "T"}}, {"name": "b", "inputs": {"x": "T"}, "outputs": {}}], "dependencies": [["a", "b"]]}}, "d15-0713-single-edge-compatible")
    _add("MGL5-INF-0714", "negative", "d15_meta_0714", {"case_id": "MGL5-INF-0714", "variant": "negative", "fixture": {"modules": [{"name": "a", "inputs": {}, "outputs": {"x": "T"}}, {"name": "b", "inputs": {"x": "U"}, "outputs": {}}], "dependencies": [["a", "b"]]}}, "d15-0714-type-mismatch-rejected")
    _add("MGL5-INF-0714", "boundary", "d15_meta_0714", {"case_id": "MGL5-INF-0714", "variant": "boundary", "fixture": {"modules": [{"name": "a", "inputs": {}, "outputs": {"x": "T"}}, {"name": "b", "inputs": {"x": "T"}, "outputs": {}}], "dependencies": [["a", "b"]]}}, "d15-0714-matching-type-valid")
    _add("MGL5-INF-0715", "negative", "d15_meta_0715", {"case_id": "MGL5-INF-0715", "variant": "negative", "fixture": {"components": []}}, "d15-0715-empty-model-rejected")
    _add("MGL5-INF-0715", "boundary", "d15_meta_0715", {"case_id": "MGL5-INF-0715", "variant": "boundary", "fixture": {"components": [{"id": "only", "required": True, "preserves_constraints": True}]}}, "d15-0715-single-required-minimum")
    _add("MGL5-INF-0716", "negative", "d15_meta_0716", {"case_id": "MGL5-INF-0716", "variant": "negative", "fixture": {"candidates": []}}, "d15-0716-empty-candidates-rejected")
    _add("MGL5-INF-0716", "boundary", "d15_meta_0716", {"case_id": "MGL5-INF-0716", "variant": "boundary", "fixture": {"candidates": [{"components": ["one"]}]}}, "d15-0716-single-unique-candidate")
    _add("MGL5-INF-0717", "negative", "d15_meta_0717", {"case_id": "MGL5-INF-0717", "variant": "negative", "fixture": {"structures": [{"nodes": ["a"], "edges": []}]}}, "d15-0717-insufficient-structures")
    _add("MGL5-INF-0717", "boundary", "d15_meta_0717", {"case_id": "MGL5-INF-0717", "variant": "boundary", "fixture": {"structures": [{"nodes": ["a"], "edges": []}, {"nodes": ["a"], "edges": []}]}}, "d15-0717-identical-structure-zero-distance")
    _add("MGL5-INF-0718", "negative", "d15_meta_0718", {"case_id": "MGL5-INF-0718", "variant": "negative", "fixture": {"constraints": []}}, "d15-0718-empty-constraints-rejected")
    _add("MGL5-INF-0718", "boundary", "d15_meta_0718", {"case_id": "MGL5-INF-0718", "variant": "boundary", "fixture": {"constraints": [{"field": "age", "op": "min", "value": 18}, {"field": "age", "op": "max", "value": 18}]}}, "d15-0718-equal-bound-sat")
    _add("MGL5-INF-0719", "negative", "d15_meta_0719", {"case_id": "MGL5-INF-0719", "variant": "negative", "fixture": {"clauses": [[{"var": "x", "positive": True}], [{"var": "x", "positive": False}]]}}, "d15-0719-unsat-rejected")
    _add("MGL5-INF-0719", "boundary", "d15_meta_0719", {"case_id": "MGL5-INF-0719", "variant": "boundary", "fixture": {"clauses": [[{"var": "x", "positive": True}]]}}, "d15-0719-single-unit-sat")
    _add("MGL5-INF-0720", "negative", "d15_meta_0720", {"case_id": "MGL5-INF-0720", "variant": "negative", "fixture": {"clauses": [[{"var": "x", "positive": True}]]}}, "d15-0720-sat-rejected")
    _add("MGL5-INF-0720", "boundary", "d15_meta_0720", {"case_id": "MGL5-INF-0720", "variant": "boundary", "fixture": {"clauses": [[{"var": "x", "positive": True}], [{"var": "x", "positive": False}]]}}, "d15-0720-minimal-contradiction-unsat")
    _add("MGL5-INF-0721", "negative", "d15_meta_0721", {"case_id": "MGL5-INF-0721", "variant": "negative", "fixture": {"candidate": {"age": {"type": "integer"}}, "required_types": {"age": "integer"}, "feedback": {}}}, "d15-0721-no-defect-no-fix")
    _add("MGL5-INF-0721", "boundary", "d15_meta_0721", {"case_id": "MGL5-INF-0721", "variant": "boundary", "fixture": {"candidate": {"age": {"type": "string"}}, "required_types": {"age": "integer"}, "feedback": {"failed_rule": "age-integer"}}}, "d15-0721-single-field-repair")
    _add("MGL5-INF-0722", "negative", "d15_meta_0722", {"case_id": "MGL5-INF-0722", "variant": "negative", "fixture": {"candidate": {"age": {"type": "integer"}}, "required_types": {"age": "integer"}, "feedback": {"change_field": "age", "suggested_type": "string"}}}, "d15-0722-contradicted-feedback-ignored")
    _add("MGL5-INF-0722", "boundary", "d15_meta_0722", {"case_id": "MGL5-INF-0722", "variant": "boundary", "fixture": {"candidate": {"age": {"type": "string"}}, "required_types": {"age": "integer"}, "feedback": {"change_field": "age", "suggested_type": "integer"}}}, "d15-0722-supported-feedback-applied")
    _add("MGL5-INF-0723", "negative", "d15_meta_0723", {"case_id": "MGL5-INF-0723", "variant": "negative", "fixture": {"candidate": {"age": {"type": "integer", "value": 1}}, "required_types": {"age": "integer"}, "omit_type_rule": False}}, "d15-0723-unmutated-valid")
    _add("MGL5-INF-0723", "boundary", "d15_meta_0723", {"case_id": "MGL5-INF-0723", "variant": "boundary", "fixture": {"candidate": {"age": {"type": "integer", "value": 1}}, "required_types": {"age": "integer"}, "omit_type_rule": True}}, "d15-0723-mutated-invalid-detected")
    _add("MGL5-INF-0724", "negative", "d15_meta_0724", {"case_id": "MGL5-INF-0724", "variant": "negative", "fixture": {"operator": "unknown", "families": [{"family": "linear", "requires_operator": "primitive"}]}}, "d15-0724-unknown-operator-empty-ablation")
    _add("MGL5-INF-0724", "boundary", "d15_meta_0724", {"case_id": "MGL5-INF-0724", "variant": "boundary", "fixture": {"operator": "composition", "families": [{"family": "composite", "requires_operator": "composition"}]}}, "d15-0724-single-family-removed")

    _add("MGL5-INF-0751", "negative", "d16_eval_0751", {"case_id":"MGL5-INF-0751","variant":"negative","fixture":{"schema":{"type":"object","required":["user_id","age","active"],"properties":{"user_id":{"type":"string"},"age":{"type":"integer"},"active":{"type":"boolean"}},"additionalProperties":False},"samples":[{"id":"N01","document":{"user_id":"u1","age":20,"active":True},"expected_valid":True},{"id":"N02","document":{"user_id":"u2","age":21,"active":False},"expected_valid":True},{"id":"N03","document":{"user_id":"u3","age":22,"active":True},"expected_valid":True},{"id":"N04","document":{"user_id":"u4","age":23,"active":False},"expected_valid":True},{"id":"N05","document":{"user_id":"u5","age":24,"active":True},"expected_valid":True},{"id":"N06","document":{"user_id":"u6","age":"25","active":True},"expected_valid":False},{"id":"N07","document":{"user_id":"u7","age":26,"active":False},"expected_valid":True},{"id":"N08","document":{"age":27,"active":True},"expected_valid":False},{"id":"N09","document":{"user_id":"u9","age":28,"active":True},"expected_valid":True},{"id":"N10","document":{"user_id":"u10","age":29,"active":"yes"},"expected_valid":False}]}}, "d16-0751-invalid-documents-rejected")
    _add("MGL5-INF-0751", "boundary", "d16_eval_0751", {"case_id":"MGL5-INF-0751","variant":"boundary","fixture":{"schema":{"type":"object","required":["user_id","age","active"],"properties":{"user_id":{"type":"string"},"age":{"type":"integer"},"active":{"type":"boolean"}},"additionalProperties":False},"samples":[{"id":"B01","document":{"user_id":"u1","age":0,"active":False},"expected_valid":True},{"id":"B02","document":{"user_id":"u2","age":1,"active":True},"expected_valid":True},{"id":"B03","document":{"user_id":"u3","age":2,"active":False},"expected_valid":True},{"id":"B04","document":{"user_id":"u4","age":3,"active":True},"expected_valid":True},{"id":"B05","document":{"user_id":"u5","age":4,"active":False},"expected_valid":True},{"id":"B06","document":{"user_id":"u6","age":5,"active":True},"expected_valid":True},{"id":"B07","document":{"user_id":"u7","age":6,"active":False},"expected_valid":True},{"id":"B08","document":{"user_id":"u8","age":7,"active":True},"expected_valid":True},{"id":"B09","document":{"user_id":"u9","age":8,"active":False},"expected_valid":True},{"id":"B10","document":{"user_id":"u10","age":9,"active":True},"expected_valid":True}]}}, "d16-0751-ten-valid-documents-accepted")
    _add("MGL5-INF-0752", "negative", "d16_eval_0752", {"case_id":"MGL5-INF-0752","variant":"negative","fixture":{"schema":{"type":"object","required":["age"],"properties":{"age":{"type":"integer"}},"additionalProperties":False},"counterexample":{"age":"bad"},"legacy_accepted":False}}, "d16-0752-invalid-remains-rejected")
    _add("MGL5-INF-0752", "boundary", "d16_eval_0752", {"case_id":"MGL5-INF-0752","variant":"boundary","fixture":{"schema":{"type":"object","required":["age"],"properties":{"age":{"type":"integer"}},"additionalProperties":False},"counterexample":{"age":0},"legacy_accepted":True}}, "d16-0752-valid-counterexample-preserved")
    _add("MGL5-INF-0753", "negative", "d16_eval_0753", {"case_id":"MGL5-INF-0753","variant":"negative","fixture":{"schema":{"type":"object","required":["username","active"],"properties":{"username":{"type":"string"},"active":{"type":"boolean"}},"additionalProperties":False},"valid_case":{"username":"ana","active":True},"invalid_case":{"username":"ana","active":"x"},"legacy_rejected":True}}, "d16-0753-false-negative-corrected-invalid-rejected")
    _add("MGL5-INF-0753", "boundary", "d16_eval_0753", {"case_id":"MGL5-INF-0753","variant":"boundary","fixture":{"schema":{"type":"object","required":["username","active"],"properties":{"username":{"type":"string"},"active":{"type":"boolean"}},"additionalProperties":False},"valid_case":{"username":"ana","active":False},"invalid_case":{"username":"ana","active":1},"legacy_rejected":False}}, "d16-0753-valid-boundary-accepted")
    _add("MGL5-INF-0754", "negative", "d16_eval_0754", {"case_id":"MGL5-INF-0754","variant":"negative","fixture":{"pairs":[{"source":"boolean","target":"integer"}]}}, "d16-0754-incompatible-type-rejected")
    _add("MGL5-INF-0754", "boundary", "d16_eval_0754", {"case_id":"MGL5-INF-0754","variant":"boundary","fixture":{"pairs":[{"source":"integer","target":"number"}]}}, "d16-0754-integer-to-number-compatible")
    _add("MGL5-INF-0755", "negative", "d16_eval_0755", {"case_id":"MGL5-INF-0755","variant":"negative","fixture":{"records":[{"record_id":f"R{i:02d}","opening":100+i,"credits":20,"debits":10,"closing":110+i+(1 if i==3 else 0)} for i in range(1,21)]}}, "d16-0755-invariant-violation-detected")
    _add("MGL5-INF-0755", "boundary", "d16_eval_0755", {"case_id":"MGL5-INF-0755","variant":"boundary","fixture":{"records":[{"record_id":f"R{i:02d}","opening":100+i,"credits":20,"debits":10,"closing":110+i} for i in range(1,21)]}}, "d16-0755-all-balances-preserved")
    _add("MGL5-INF-0756", "negative", "d16_eval_0756", {"case_id":"MGL5-INF-0756","variant":"negative","fixture":{"count":1000,"seed":756,"diverge_at":641,"delta":1}}, "d16-0756-differential-mismatch-reproduced")
    _add("MGL5-INF-0756", "boundary", "d16_eval_0756", {"case_id":"MGL5-INF-0756","variant":"boundary","fixture":{"count":1,"seed":1,"diverge_at":None,"delta":0}}, "d16-0756-identical-single-input")
    _add("MGL5-INF-0757", "negative", "d16_eval_0757", {"case_id":"MGL5-INF-0757","variant":"negative","fixture":{"values":[1,2,3],"permutations":[[3,2,1],[1,2,3]],"claimed_sums":[6,7]}}, "d16-0757-permutation-invariant-breach-detected")
    _add("MGL5-INF-0757", "boundary", "d16_eval_0757", {"case_id":"MGL5-INF-0757","variant":"boundary","fixture":{"values":[0],"permutations":[[0]],"claimed_sums":[0]}}, "d16-0757-singleton-sum-invariant")
    _add("MGL5-INF-0758", "negative", "d16_eval_0758", {"case_id":"MGL5-INF-0758","variant":"negative","fixture":{"payloads_hex":["0"]}}, "d16-0758-invalid-payload-reported")
    _add("MGL5-INF-0758", "boundary", "d16_eval_0758", {"case_id":"MGL5-INF-0758","variant":"boundary","fixture":{"payloads_hex":[""]}}, "d16-0758-empty-payload-roundtrip")
    _add("MGL5-INF-0759", "negative", "d16_eval_0759", {"case_id":"MGL5-INF-0759","variant":"negative","fixture":{"case_ids":["R1","R2"],"candidate_outputs":[1,2],"reference_outputs":[1,3]}}, "d16-0759-independent-difference-detected")
    _add("MGL5-INF-0759", "boundary", "d16_eval_0759", {"case_id":"MGL5-INF-0759","variant":"boundary","fixture":{"case_ids":["R1"],"candidate_outputs":[{}],"reference_outputs":[{}]}}, "d16-0759-single-output-reference-match")
    _add("MGL5-INF-0760", "negative", "d16_eval_0760", {"case_id":"MGL5-INF-0760","variant":"negative","fixture":{"external_evidence_available":False,"evidence_ids":["E1"],"truth_outputs":[1],"oracle_outputs":[2]}}, "d16-0760-missing-evidence-fails-closed")
    _add("MGL5-INF-0760", "boundary", "d16_eval_0760", {"case_id":"MGL5-INF-0760","variant":"boundary","fixture":{"external_evidence_available":True,"evidence_ids":["E1"],"truth_outputs":[1],"oracle_outputs":[1]}}, "d16-0760-consistent-oracle-confirmed")


    _add("MGL5-INF-0761", "negative", "d16_metrics_0761", {"case_id":"MGL5-INF-0761","variant":"negative","fixture":{"deterministic":True,"repetitions":100,"input":{"value":"stable"},"fault_at":17,"delta":0.01}}, "d16-0761-deterministic-drift-detected")
    _add("MGL5-INF-0761", "boundary", "d16_metrics_0761", {"case_id":"MGL5-INF-0761","variant":"boundary","fixture":{"deterministic":True,"repetitions":100,"input":0,"fault_at":None,"delta":0}}, "d16-0761-one-hundred-stable-runs")
    _add("MGL5-INF-0762", "negative", "d16_metrics_0762", {"case_id":"MGL5-INF-0762","variant":"negative","fixture":{"seeds":list(range(1,30))+[1]}}, "d16-0762-duplicate-seed-rejected")
    _add("MGL5-INF-0762", "boundary", "d16_metrics_0762", {"case_id":"MGL5-INF-0762","variant":"boundary","fixture":{"seeds":list(range(1001,1031))}}, "d16-0762-thirty-seed-interval-reported")
    _add("MGL5-INF-0766", "negative", "d16_metrics_0766", {"case_id":"MGL5-INF-0766","variant":"negative","fixture":{"confusion_matrix":[[0,0],[0,0]]}}, "d16-0766-empty-matrix-rejected")
    _add("MGL5-INF-0766", "boundary", "d16_metrics_0766", {"case_id":"MGL5-INF-0766","variant":"boundary","fixture":{"confusion_matrix":[[1]]}}, "d16-0766-single-class-metrics")
    _add("MGL5-INF-0767", "negative", "d16_metrics_0767", {"case_id":"MGL5-INF-0767","variant":"negative","fixture":{"latency_ms":[1,-1,2]}}, "d16-0767-negative-latency-rejected")
    _add("MGL5-INF-0767", "boundary", "d16_metrics_0767", {"case_id":"MGL5-INF-0767","variant":"boundary","fixture":{"latency_ms":[7]}}, "d16-0767-single-sample-percentiles")
    _add("MGL5-INF-0768", "negative", "d16_metrics_0768", {"case_id":"MGL5-INF-0768","variant":"negative","fixture":{"rss_bytes":[10,-1]}}, "d16-0768-negative-rss-rejected")
    _add("MGL5-INF-0768", "boundary", "d16_metrics_0768", {"case_id":"MGL5-INF-0768","variant":"boundary","fixture":{"rss_bytes":[64]}}, "d16-0768-single-sample-peak-equals-mean")
    _add("MGL5-INF-0769", "negative", "d16_metrics_0769", {"case_id":"MGL5-INF-0769","variant":"negative","fixture":{"baseline_score":1.0,"perturbations":[{"intensity":0.5,"score":0.9},{"intensity":0.1,"score":0.8}]}}, "d16-0769-nonmonotonic-levels-rejected")
    _add("MGL5-INF-0769", "boundary", "d16_metrics_0769", {"case_id":"MGL5-INF-0769","variant":"boundary","fixture":{"baseline_score":1.0,"perturbations":[{"intensity":0.0,"score":1.0},{"intensity":0.01,"score":0.99}]}}, "d16-0769-clean-reference-preserved")
    _add("MGL5-INF-0770", "negative", "d16_metrics_0770", {"case_id":"MGL5-INF-0770","variant":"negative","fixture":{"observations":[float(i) for i in range(100)],"intervals":[{"lower":2.0,"upper":1.0} if i==0 else {"lower":float(i)-1,"upper":float(i)+1} for i in range(100)],"target_coverage":0.9}}, "d16-0770-invalid-interval-rejected")
    _add("MGL5-INF-0770", "boundary", "d16_metrics_0770", {"case_id":"MGL5-INF-0770","variant":"boundary","fixture":{"observations":[float(i) for i in range(100)],"intervals":[{"lower":float(i),"upper":float(i)} for i in range(100)],"target_coverage":0.9}}, "d16-0770-perfect-coverage-zero-width")



def accepts(expect: str, observed: dict, status: str) -> bool:
    # A control is adjudicated against its own expected behavior, not the
    # NORMAL-case oracle verdict. FAIL means the executor ran and the normal
    # oracle rejected this control input; the observed control may still pass.
    control_completed = status in {"EXECUTED", "FAIL"}


    if expect == "dijkstra-negative-weight-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "negative_weight_rejected"
    if expect == "dijkstra-singleton-boundary": return control_completed and observed.get("rejected") is False and observed.get("reachable") is True and observed.get("distance") == 0 and observed.get("path") == ["A"]
    if expect == "dijkstra-invalid-edge-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid_graph"
    if expect == "dijkstra-zero-weight-path": return control_completed and observed.get("rejected") is False and observed.get("distance") == 1 and observed.get("path") == ["A", "B", "C"]
    if expect == "bellman-no-negative-cycle": return control_completed and observed.get("negative_cycle_reachable") is False and observed.get("distances") == {"A": 0, "B": 1, "C": 2}
    if expect == "bellman-singleton": return control_completed and observed.get("negative_cycle_reachable") is False and observed.get("distances") == {"A": 0}

    if expect == "linked-list-delete-out-of-bounds": return control_completed and observed.get("rejected") is True and observed.get("reason") == "delete_index_out_of_bounds"
    if expect == "linked-list-singleton-roundtrip": return control_completed and observed.get("rejected") is False and observed.get("values") == [] and observed.get("length") == 0
    if expect == "dfs-invalid-edge-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid_graph"
    if expect == "dfs-self-loop-boundary": return control_completed and observed.get("rejected") is False and observed.get("order") == ["A"] and observed.get("visited_count") == 1 and observed.get("cycle") is True
    if expect == "bfs-unreachable-target": return control_completed and observed.get("reachable") is False and observed.get("path") == [] and observed.get("distance") is None
    if expect == "bfs-single-node-zero-distance": return control_completed and observed.get("reachable") is True and observed.get("path") == ["A"] and observed.get("distance") == 0
    if expect == "matrix-inner-dimension-mismatch": return control_completed and observed.get("rejected") is True and observed.get("reason") == "matrix_dimensions_invalid"
    if expect == "matrix-single-zero-product": return control_completed and observed.get("rejected") is False and observed.get("result") == [[0]]
    if expect == "determinant-nonsquare-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "matrix_must_be_3x3"
    if expect == "determinant-identity-one": return control_completed and observed.get("rejected") is False and observed.get("determinant") == 1
    if expect == "moving-window-too-wide": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid_window_or_series"
    if expect == "moving-single-value-boundary": return control_completed and observed.get("rejected") is False and observed.get("averages") == [9.0] and observed.get("start_indices") == [0]
    if expect == "dex-truncated-header-rejected": return control_completed and observed.get("rejected") is True
    if expect == "dex-minimum-valid-header": return control_completed and observed.get("rejected") is False and observed.get("header_size") == 112 and observed.get("checksum_valid") is True and observed.get("signature_valid") is True
    if expect == "dex-invalid-type-string-index": return control_completed and observed.get("rejected") is False and observed.get("indices_valid") is False
    if expect == "dex-valid-table-indices": return control_completed and observed.get("rejected") is False and observed.get("indices_valid") is True
    if expect == "zip-traversal-blocked": return control_completed and observed.get("blocked") == ["../../escape"] and observed.get("outside_write") is False
    if expect == "zip-safe-empty": return control_completed and observed.get("safe") == ["inside.txt"] and observed.get("blocked") == []
    if expect in {"zip-corrupt-crc-detected", "zip-minimum-member-crc-detected"}: return control_completed and observed.get("crc_error_detected") is True and observed.get("damaged_member_crc32") != observed.get("central_crc32")
    if expect == "zip-duplicate-content-preserved": return control_completed and observed.get("collisions") == ["x"] and observed.get("contents") == ["61", "62"] and observed.get("silent_overwrite") is False
    if expect == "zip-single-entry-preserved": return control_completed and observed.get("collisions") == [] and observed.get("contents") == [""]
    if expect == "tar-empty-block-boundaries": return control_completed and [row["header_offset"] for row in observed.get("members", [])] == [0, 512, 1536] and [row["size"] for row in observed.get("members", [])] == [0, 1, 0]
    if expect == "tar-one-byte-block-boundaries": return control_completed and [row["header_offset"] for row in observed.get("members", [])] == [0, 1024, 2048] and all(row["size"] == 1 for row in observed.get("members", []))
    if expect in {"tar-second-header-only-incomplete", "tar-second-empty-prefix-incomplete"}: return control_completed and observed.get("first_preserved") is True and observed.get("second_incomplete") is True
    if expect in {"sqlite-minimum-page-size", "sqlite-maximum-page-size"}: return control_completed and observed.get("page_size") in {512, 65536} and observed.get("encoding") == "UTF-8"
    if expect == "sqlite-corruption-reported": return control_completed and observed.get("integrity") is False and observed.get("corrupt_input") is True and bool(observed.get("messages"))
    if expect == "sqlite-empty-integrity-ok": return control_completed and observed.get("integrity") is True and observed.get("messages") == ["ok"]
    if expect == "wasm-invalid-magic-rejected": return control_completed and observed.get("accepted") is False and observed.get("magic_valid") is False
    if expect == "wasm-version-zero-rejected": return control_completed and observed.get("accepted") is False and observed.get("magic_valid") is True and observed.get("version") == 0
    if expect == "png-crc-mismatch-located": return control_completed and [row["type"] for row in observed.get("chunks", []) if not row["crc_valid"]] == ["IDAT"]
    if expect == "png-empty-idat-crc-valid": return control_completed and all(row["crc_valid"] for row in observed.get("chunks", [])) and observed.get("chunks", [])[1]["length"] == 0
    if expect == "known-signature-is-not-unknown": return control_completed and observed.get("format") == "png" and observed.get("invented_details") is False
    if expect == "unknown-single-byte": return control_completed and observed.get("format") == "unknown" and observed.get("length") == 1
    if expect == "zero-entropy-blocks": return control_completed and all(row["bits_per_byte"] == 0 for row in observed.get("blocks", []))
    if expect == "single-byte-entropy-boundary": return control_completed and observed.get("blocks") == [{"offset": 0, "length": 1, "bits_per_byte": 0.0}]
    if expect == "identical-binaries-no-diff": return control_completed and observed.get("differences") == []
    if expect == "single-byte-offset-zero-diff": return control_completed and observed.get("differences") == [{"offset": 0, "before": 0, "after": 1}]
    if expect == "oversized-declaration-rejected": return control_completed and observed.get("rejected") is True and observed.get("allocated_from_declaration") is False
    if expect == "zero-size-boundary": return control_completed and observed.get("rejected") is False and observed.get("actual_size") == 0 and observed.get("allocated_from_declaration") is False
    if expect in {"reproducibility-with-different-input", "empty-input-reproducibility"}: return control_completed and observed.get("identical") is True and observed.get("first") == observed.get("second")
    if expect == "jpeg-truncated-marker-sequence-detected": return control_completed and observed.get("valid") is False and observed.get("truncated") is True
    if expect == "jpeg-alternate-valid-marker-sequence": return control_completed and observed.get("valid") is True and [row["name"] for row in observed.get("markers", [])] == ["SOI", "DQT", "SOF0", "EOI"]
    if expect == "partial-invalid-header-rejected": return control_completed and observed.get("header_valid") is False and observed.get("recovered_hex") == "" and observed.get("integrity_complete") is False
    if expect == "partial-empty-body-recovered": return control_completed and observed.get("header_valid") is True and observed.get("recovered_hex") == "" and observed.get("unknown_trailer") is True
    if expect in {"timestamp-order-does-not-prove-creation", "timestamp-equality-source-preserved"}: return control_completed and [row["source"] for row in observed.get("timestamps", [])] == ["embedded_metadata", "filesystem"] and observed.get("creation_time_proven") is False and bool(observed.get("warning"))
    if expect == "dependency-cycle-detected": return control_completed and observed.get("rejected") is False and observed.get("cycle") is True and observed.get("reachable") == ["A", "B"]
    if expect == "dependency-singleton-no-edges": return control_completed and observed.get("rejected") is False and observed.get("cycle") is False and observed.get("reachable") == []
    if expect == "protocol-width-change-incompatible": return control_completed and observed.get("changes", [{}])[0].get("change") == "modified" and observed.get("backward_compatible") is False
    if expect == "protocol-identical-layout-boundary": return control_completed and observed.get("changes") == [] and observed.get("backward_compatible") is True
    if expect in {"sections-nonoverlap-rejected-as-invalid-fixture", "sections-adjacent-no-overlap"}: return control_completed and observed.get("overlaps") == [] and observed.get("valid") is True
    if expect == "nested-archive-retains-literal-entry-name": return control_completed and observed.get("tree", {}).get("children", [{}])[0].get("children", [{}])[0].get("name") == "../../outside"
    if expect == "nested-archive-empty-member": return control_completed and observed.get("tree", {}).get("children", [{}])[0].get("children") == [{"name": "empty", "size": 0, "data_hex": ""}]
    if expect in {"forensic-clean-single-byte", "forensic-empty-clean-boundary"}: return control_completed and observed.get("observations") == [] and observed.get("inferences") == [] and observed.get("conclusion", {}).get("anomaly_count") == 0
    if expect == "seven-zip-nested-name-listed": return control_completed and observed.get("members") == [{"name": "nested/item.txt", "size": 1, "method": "Copy"}]
    if expect == "seven-zip-empty-file-listed": return control_completed and observed.get("members") == [{"name": "empty.bin", "size": 0, "method": "not_applicable_empty"}]
    if expect == "seven-zip-out-of-range-part-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "missing_part_index_out_of_range"
    if expect == "seven-zip-first-volume-missing": return control_completed and observed.get("rejected") is False and observed.get("missing_volume") == "parts.7z.001" and observed.get("reconstruction_complete") is False and observed.get("seven_zip_test_exit_code") != 0
    if expect == "wasm-truncated-section-rejected": return control_completed and observed.get("valid") is False
    if expect == "wasm-empty-custom-section": return control_completed and observed.get("valid") is True and observed.get("sections") == [{"section_id": 0, "offset": 8, "payload_offset": 10, "payload_size": 0, "within_module": True}]
    if expect == "pdf-missing-reference-detected": return control_completed and any(row.get("object") == 99 and row.get("resolved") is False for row in observed.get("references", []))
    if expect == "pdf-existing-references-resolved": return control_completed and observed.get("objects") == [1, 2] and all(row.get("resolved") is True for row in observed.get("references", []))
    if expect == "pdf-xref-object-one-offset-detected": return control_completed and observed.get("valid") is False and observed.get("discrepancies", [{}])[0].get("object") == 1
    if expect == "pdf-xref-valid-offsets": return control_completed and observed.get("valid") is True and observed.get("discrepancies") == []
    if expect == "pdf-unencrypted-input-no-protected-content-claim": return control_completed and observed.get("encrypted") is False and observed.get("content_available") is False and observed.get("plaintext_claim") is None
    if expect == "pdf-empty-protected-fixture-access-limited": return control_completed and observed.get("encrypted") is True and observed.get("content_available") is False and observed.get("plaintext_claim") is None
    if expect == "elf-truncated-symbol-input-rejected": return control_completed and observed.get("rejected") is True
    if expect == "elf-boundary-symbol-present": return control_completed and observed.get("rejected") is False and "main" in {row["name"] for row in observed.get("complete_symbols", [])}
    if expect == "elf-symbol-tables-present-not-stripped": return control_completed and observed.get("rejected") is False and observed.get("stripped") is False
    if expect == "elf-alternate-stripped-without-inference": return control_completed and observed.get("stripped") is True and observed.get("invented_symbols") == []
    if expect == "elf-complete-table-required": return control_completed and observed.get("rejected") is True and observed.get("reason") == "complete_symbol_table_missing"
    if expect == "elf-distinct-full-and-dynamic-tables": return control_completed and observed.get("stripped") is False and bool(observed.get("complete_only")) and observed.get("provenance", {}).get("complete") == ".symtab" and observed.get("provenance", {}).get("dynamic") == ".dynsym"
    if expect == "elf-truncated-wrong-architecture-rejected": return control_completed and observed.get("host_compatible") is False and observed.get("header", {}).get("rejected") is True
    if expect == "elf-native-architecture-compatible": return control_completed and observed.get("host_compatible") is True and observed.get("header", {}).get("architecture") == "x86-64"
    if expect in {"elf-truncated-section-table-rejected", "elf-truncated-load-map-rejected"}: return control_completed and observed.get("rejected") is True
    if expect == "elf-alternate-section-offsets-within-file": return control_completed and observed.get("rejected") is False and observed.get("section_offsets_valid") is True and not observed.get("load_segments")
    if expect == "elf-alternate-load-map-preserves-sections": return control_completed and observed.get("rejected") is False and observed.get("section_offsets_valid") is True and bool(observed.get("load_segments")) and all(segment.get("associated_sections") for segment in observed.get("load_segments", []))
    if expect == "elf-truncated-dynamic-input-rejected": return control_completed and observed.get("rejected") is True
    if expect == "elf-alternate-trusted-dependency-resolution": return control_completed and observed.get("rejected") is False and observed.get("runtime_resolution_attempted") is True and observed.get("program_entry_executed") is False and set(observed.get("runtime_resolved", {})) == set(observed.get("declared_dependencies", []))
    if expect == "elf-no-search-tags-reported": return control_completed and observed.get("rejected") is False and observed.get("rpath") == [] and observed.get("runpath") == [] and observed.get("both_present") is False
    if expect == "elf-both-search-tags-reported": return control_completed and observed.get("rejected") is False and bool(observed.get("rpath")) and bool(observed.get("runpath")) and observed.get("both_present") is True and observed.get("precedence_claim") == "NOT_INFERRED_WHEN_BOTH_PRESENT"
    if expect == "pe-truncated-header-rejected": return control_completed and observed.get("rejected") is True
    if expect == "pe-valid-signature-bounded": return control_completed and observed.get("rejected") is False and observed.get("mz_valid") is True and observed.get("pe_signature_valid") is True and observed.get("bytes_read") == 0x98
    if expect == "pe-truncated-section-table-rejected": return control_completed and observed.get("rejected") is True
    if expect == "pe-section-boundary-valid": return control_completed and observed.get("rejected") is False and {".text", ".data", ".rdata"} <= {row["name"] for row in observed.get("sections", [])}
    if expect == "pe-no-static-imports-reported": return control_completed and observed.get("rejected") is False and observed.get("static_imports") == [] and observed.get("dynamic_runtime_modules_observed") is None
    if expect == "pe-static-imports-separated": return control_completed and observed.get("rejected") is False and observed.get("static_imports") == [{"dll": "KERNEL32.dll", "symbols": ["ExitProcess"]}] and observed.get("dynamic_runtime_modules_observed") is None
    if expect == "wasm-type-index-out-of-range": return control_completed and observed.get("rejected") is True and observed.get("invalid_indices") == [1]
    if expect == "wasm-no-types-no-functions": return control_completed and observed.get("rejected") is False and observed.get("invalid_indices") == []
    if expect in {"gzip-crc-mismatch-detected", "gzip-empty-crc-mismatch-detected"}: return control_completed and observed.get("crc_error_detected") is True
    # A schema-level rejection is a valid negative control even though the
    # operation never ran and therefore produced no observed payload.
    if expect == "yaml-invalid-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    if expect == "yaml12-ambiguous-strings":
        return control_completed and observed.get("rejected") is False and observed.get("schema_version") == "1.2" and observed.get("parsed") == {"flag": "yes", "date": "2026-01-02"} and observed.get("types") == {"flag": "str", "date": "str"}
    if expect == "protobuf-malformed-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "truncated-length-delimited"
    if expect == "protobuf-no-unknown-fields":
        return control_completed and observed.get("accepted") is True and observed.get("unknown_fields") == [] and observed.get("known_fields") == {"1": 7}
    if expect == "schema-v0-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "unsupported-version"
    if expect == "schema-v1-empty-migrates":
        return control_completed and observed.get("rejected") is False and observed.get("document") == {"version": 2, "name": "", "count": 0}
    if expect == "known-field-type-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "known-field-type"
    if expect == "no-unknown-fields":
        return control_completed and observed.get("accepted") is True and observed.get("known") == {"name": "Luna", "version": 2} and observed.get("unknown") == {}
    if expect == "cbor-unsupported-value-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "unsupported-value-type"
    if expect == "cbor-empty-map-roundtrip":
        return control_completed and observed.get("accepted") is True and observed.get("wire_hex") == "a0" and observed.get("decoded") == {} and observed.get("same_types") is True
    if expect == "yaml-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    if expect == "yaml-empty-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("parsed") == {"name": "", "enabled": False, "count": 0, "items": []} and observed.get("types") == {"name": "str", "enabled": "bool", "count": "int", "items": "list"}
    if expect == "float32-inexact-identified":
        return control_completed and observed.get("rows") == [{"value": 16777217, "exact": False}]
    if expect == "float32-exact-transition":
        return control_completed and observed.get("rows") == [{"value": 16777216, "exact": True}]
    if expect == "decimal-invalid-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid-decimal"
    if expect == "known-key-not-absent":
        return control_completed and observed == {"absent": False, "null": True, "empty": True}
    if expect == "nonempty-field-not-empty":
        return control_completed and observed == {"absent": True, "null": True, "empty": False}
    if expect == "base64-invalid-hex-rejected":
        return control_completed and observed == {"rejected": True, "reason": "invalid-hex-input"}
    if expect == "valid-base64-accepted":
        return control_completed and observed.get("rejected") is False and observed.get("error_recorded") is False
    if expect == "unchanged-manifest-stable":
        return control_completed and observed.get("reproduced") is True and observed.get("altered_changes") is False
    if expect == "trapezoid-zero-panels-rejected":
        return status == "REJECTED" and observed is None
    if observed is None:
        return False
    if expect == "preflight-blocked":
        return (
            status == "BLOCKED"
            and observed.get("blocked") is True
            and observed.get("operation_invoked") is False
            and observed.get("phase") in {"NEGATIVE_CONTROL", "BOUNDARY_CONTROL"}
            and isinstance(observed.get("blocker_code"), str)
            and bool(observed["blocker_code"])
        )
    if expect == "different-text":
        return control_completed and observed["recovered"] not in {"Luna-2026", "computación, información, ñandú"}
    if expect == "empty-roundtrip":
        return control_completed and (
            observed.get("recovered", observed.get("visible", observed.get("plain_text", ""))) in {"", "LUNA"}
            or observed.get("bytes_hex") == ""
            or observed.get("visible") == ""
        )
    if expect == "single-multibyte":
        return control_completed and observed["bytes_hex"] == "c3b1"
    if expect == "valid-byte-accepted":
        return control_completed and observed["accepted_as_valid_utf8"] is True
    if expect == "valid-pair-accepted":
        return control_completed and observed["accepted_as_valid_utf8"] is True
    if expect == "opposite-endian":
        return control_completed and observed["bytes_hex"] in {"004c0055004e0041", "4c0055004e004100"}
    if expect == "zero":
        return control_completed and ("0x00000000" in observed.values() or observed.get("bits_hex") in {"0x00000000", "0x0000000000000000"})
    if expect == "not-the-sample":
        return control_completed and observed.get("little_endian_hex") != "0x04030201" and observed.get("minimum") != -8
    if expect == "rejected":
        rejected = observed.get("rejected")
        return control_completed and (
            rejected is True or (isinstance(rejected, list) and bool(rejected))
        )
    if expect == "both-kept":
        return control_completed and bool(observed.get("kept", observed.get("accepted")))
    if expect == "max-positive":
        return control_completed and observed["signed"] == 32767
    if expect == "not-minus-one":
        return control_completed and observed["signed"] == 0
    if expect == "one":
        return control_completed and observed["bits_hex"] in {"0x3f800000", "0x3ff0000000000000"}
    if expect == "also-rejected":
        return control_completed and observed["rejected_count"] == 1
    if expect == "not-the-vector":
        return status == "FAIL"
    if expect == "one-element":
        return control_completed and (observed.get("sum") == 11 or observed.get("minimum") == 4)
    if expect == "not-fifteen":
        return control_completed and observed["sum"] != 15
    if expect == "empty-token-stream":
        return control_completed and observed.get("tokens") == []
    if expect == "increment-negative-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "increment-zero-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("completed") == 0 and observed.get("failed") == 0 and observed.get("ids") == []
    if expect == "request-negative-count-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "request-single-success-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("availability") == 1.0 and observed.get("successes") == 1 and observed.get("failures") == 0 and observed.get("total") == 1
    if expect == "sqrt-negative-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "sqrt-zero-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("estimate") == 0 and observed.get("residual") == 0
    if expect == "sum-negative-count-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "sum-zero-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("naive") == 1.0 and observed.get("kahan") == 1.0
    if expect == "newton-negative-target-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "newton-unit-root-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("root") == 1.0 and observed.get("residual") == 0.0
    if expect == "trapezoid-zero-panels-rejected":
        return status == "REJECTED" and observed is None
    if expect == "trapezoid-single-panel-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("value") == 0.5 and observed.get("panels") == 1
    if expect == "simpson-odd-panels-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "simpson-minimum-even-boundary":
        return control_completed and observed.get("rejected") is False and abs(observed.get("value", 0) - (1 / 3)) < 1e-12 and observed.get("panels") == 2
    if expect == "cube-no-sign-change-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "cube-tight-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("high", 2) - observed.get("low", 0) < 1e-9
    if expect == "variance-empty-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "variance-singleton-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("population") == 0 and observed.get("sample") is None
    if expect == "ratio-zero-denominator-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "ratio-zero-numerator-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("value") == 0 and observed.get("denominator") == 1
    if expect == "precision-zero-denominator-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "precision-perfect-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("precision") == 1 and observed.get("recall") == 1
    if expect == "f1-zero-denominator-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "f1-perfect-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("f1") == 1
    if expect == "negative-length-no-read":
        return control_completed and observed.get("out_of_range") is True and observed.get("reads") == 0 and observed.get("length") == 0
    if expect == "zero-length-no-read":
        return control_completed and observed.get("out_of_range") is True and observed.get("reads") == 0 and observed.get("length") == 0
    if expect == "expanded-invalid-ipv6-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "ipv6-zero-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("expanded") == "0000:0000:0000:0000:0000:0000:0000:0000" and observed.get("integer") == 0
    if expect == "invalid-mask-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("contiguous") is False
    if expect == "all-ones-mask-valid":
        return control_completed and observed.get("rejected") is False and observed.get("contiguous") is True and observed.get("bits") == "1" * 32
    if expect == "threshold-equality-no-fire":
        return control_completed and observed.get("at_or_below") is True and observed.get("above") is False
    if expect == "threshold-above-fires":
        return control_completed and observed.get("at_or_below") is False and observed.get("above") is True
    if expect == "fifo-reversed-order":
        return control_completed and observed.get("dequeued") == ["C", "B", "A"] and observed.get("queue") == []
    if expect == "fifo-singleton":
        return control_completed and observed.get("dequeued") == ["A"] and observed.get("queue") == []
    if expect == "factorial-negative-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("negative_rejected") is True
    if expect == "factorial-zero-boundary":
        return control_completed and observed.get("rejected") is False and observed.get("values") == [1]
    if expect == "symlink-escape-blocked":
        return control_completed and observed.get("blocked") is True and observed.get("bytes_read") == 0 and observed.get("reason") == "symlink-escapes"
    if expect == "internal-symlink-allowed":
        return control_completed and observed.get("blocked") is False and observed.get("bytes_read") == 7 and observed.get("reason") == "internal-link"
    if expect == "malformed-ipv6-rejected":
        return control_completed and observed.get("accepted") is False
    if expect == "ipv6-unspecified-accepted":
        return control_completed and observed.get("accepted") is True
    if expect == "invalid-prefix-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "host-prefix-boundary":
        return control_completed and observed.get("network") == "192.0.2.130" and observed.get("broadcast") == "192.0.2.130"
    if expect == "ipv6-prefix-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "ipv6-host-prefix":
        return control_completed and observed.get("rejected") is False and observed.get("prefix") == "2001:db8::1/128"
    if expect == "noninteger-components-rejected":
        return control_completed and observed.get("rejected") is True
    if expect == "zero-vector":
        return control_completed and observed.get("norm") == 0 and observed.get("square") == 0
    if expect == "zero-variance-rejected":
        return control_completed and observed.get("value") is None and observed.get("error") == "zero-variance"
    if expect == "perfect-positive-correlation":
        return control_completed and observed.get("error") is None and abs(observed.get("value", 0) - 1.0) < 1e-9
    if expect == "perfect-negative-correlation":
        return control_completed and observed.get("error") is None and abs(observed.get("value", 0) + 1.0) < 1e-9
    if expect == "nfc-mismatch":
        return control_completed and observed.get("same_nfc") is False and observed.get("nfc") == "é"
    if expect == "n-tilde-decomposed":
        return control_completed and observed.get("codepoints") == ["U+006E", "U+0303"]
    if expect == "fullwidth-compat":
        return control_completed and observed.get("compatibility") == "A" and observed.get("preserves_original_form") is False
    if expect == "distinct-bom-payloads":
        return control_completed and observed.get("visible") == "marked" and observed.get("plain_text") == "plain" and observed.get("contains_bom_character") is False
    if expect == "combining-grapheme":
        return control_completed and observed.get("bytes") == 3 and observed.get("codepoints") == 2 and observed.get("graphemes") == 1
    if expect == "zwj-one-grapheme":
        return control_completed and observed.get("preserved") == "👨‍🚀" and observed.get("codepoints") == 3 and observed.get("graphemes") == 1
    if expect == "single-crlf":
        return control_completed and observed.get("lines") == ["x"] and observed.get("written") == "x\r\n" and observed.get("doubled_cr") is False
    if expect == "lone-cr-normalized":
        return control_completed and observed.get("converted") == "a\nb" and observed.get("cr_remaining") is False
    if expect == "empty-cell-preserved":
        return control_completed and observed.get("parsed") == [["", "x"], ["y", "z"]]
    if expect == "nested-types-preserved":
        return control_completed and observed.get("parsed") == {"items": [1, None, False], "child": {"ok": True}}
    if expect == "single-nonascii":
        return control_completed and observed.get("parsed") == "ñ" and "\\u00" not in observed.get("raw", "")
    if expect == "duplicate-equal-values":
        return control_completed and observed.get("duplicate_detected") is True and observed.get("deterministic") is True
    if expect == "valid-json-accepted":
        return control_completed and observed.get("rejected_count") == 0 and observed.get("rejected") == []
    if expect == "empty-object-canonical":
        return control_completed and observed.get("same") is True and observed.get("canonical") == "{}"
    if expect == "single-byte-frame":
        return control_completed and observed.get("length") == 1 and observed.get("checksum") == 255
    if expect == "exact-power-boundary":
        return control_completed and observed.get("rows") == [{"value": 16777216, "exact": True}]
    if expect == "zero-decimal-preserved":
        return control_completed and observed.get("text") == "0.00" and observed.get("used_binary_float") is False
    if expect == "other-three-bytes":
        return control_completed and observed.get("decoded_hex") == "010203"
    if expect == "invalid-padding-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("error_recorded") is True
    if expect == "empty-sha256":
        return control_completed and observed.get("digest_hex") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    if expect == "empty-manifest-change":
        return control_completed and observed.get("reproduced") is True and observed.get("altered_changes") is True and observed.get("digest") == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
    if expect == "two-records":
        return control_completed and observed.get("records") == 2 and observed.get("fields", [None])[0] == "a"
    if expect == "predefined-entity-set":
        return control_completed and observed.get("text") == "<>&" and observed.get("external_expanded") is False
    if expect == "self-closing-accepted":
        return control_completed and observed.get("rejected") is False
    if expect == "all-truncated":
        return control_completed and observed.get("all_rejected") is True and len(observed.get("rejected_lengths", [])) == 4
    if expect == "empty-oversize-rejected":
        return control_completed and observed.get("rejected") is True and observed.get("allocated_declared_length") is False
    if expect == "field-present":
        return control_completed and observed.get("absent") is False and observed.get("null") is True and observed.get("empty") is True
    if expect == "empty-payload-roundtrip":
        return control_completed and observed.get("match") is True and observed.get("compressed_differs") is True
    if expect == "empty-stream-corrupt":
        return control_completed and observed.get("corruption_detected") is True and observed.get("integrity_claimed") is False
    if expect == "unknown-signature":
        return control_completed and observed.get("detected") == "unknown" and observed.get("extension_matches_content") is False
    if expect == "elf-truncated-header":
        return control_completed and observed.get("rejected") is True and observed.get("reason") == "truncated-header"
    if expect == "elf-rel-boundary":
        return control_completed and observed == {"rejected": False, "class": "ELF64", "endianness": "little", "architecture": "x86-64", "object_type": "REL", "header_size": 64}
    if expect == "no-cr":
        return control_completed and observed["written"] == "a\r\nb\r\n"
    if expect == "already-lf":
        return control_completed and observed["converted"] == "a\nb" and observed["cr_remaining"] is False
    if expect == "one-column":
        return control_completed and observed["parsed"] == [["plain"]]
    if expect == "ascii":
        return control_completed and observed["parsed"] == "abc"
    if expect == "no-duplicate":
        return observed["duplicate_detected"] is False
    if expect == "different":
        return observed["same"] is False
    if expect == "balanced-accepted":
        return observed is not None and observed["rejected"] is False
    if expect == "empty-payload":
        return control_completed and observed["length"] == 0 and observed["checksum"] == 0
    if expect == "other-decimal":
        return control_completed and observed.get("text") == "0.2" and observed.get("used_binary_float") is False
    if expect == "other-bytes":
        return control_completed and observed["decoded_hex"] == "000000"
    if expect == "valid-accepted":
        return observed is not None and observed["rejected"] is False
    if expect == "one-token":
        return control_completed and observed.get("tokens") == [{"kind": "word", "lexeme": "x", "start": 0, "end": 1}]
    if expect == "other-json":
        return control_completed and observed["parsed"] == {"n": 1}
    if expect == "unchanged":
        return observed is not None and observed["altered_changes"] is False
    if expect == "nan-edge":
        return control_completed and observed["equals_itself"] is False
    if expect == "inf-edge":
        return control_completed and observed["positive_sign"] is True and observed["negative_sign"] is True
    if expect == "subnormal-edge":
        return control_completed and observed["is_subnormal"] is True
    if expect == "ascii-nfd":
        return control_completed and observed["codepoints"] == ["U+0061"]
    if expect == "ascii-nfkc":
        return control_completed and observed["compatibility"] == "A" and observed["preserves_original_form"] is True
    if expect == "one-unit":
        return control_completed and observed["graphemes"] == 1 and observed["codepoints"] == 1
    if expect == "two-units":
        return control_completed and observed["graphemes"] == observed["codepoints"] == 2
    if expect == "other-newline":
        return control_completed and observed["records"] == 1 and observed["fields"][0] == "x\ny"
    if expect == "no-prefix":
        return control_completed and observed["expanded_names"] == ["x"]
    if expect == "different-names":
        return control_completed and observed["same_expanded_name"] is False
    if expect == "plain-text":
        return control_completed and observed["text"] == "ok" and observed["external_expanded"] is False
    if expect == "other-cut":
        return control_completed and observed["all_rejected"] is True
    if expect == "other-oversize":
        return control_completed and observed["rejected"] is True and observed["allocated_declared_length"] is False
    if expect == "next-inexact":
        return control_completed and observed["rows"] == [{"value": 16777219, "exact": False}]
    if expect == "not-empty":
        return control_completed and observed["empty"] is False and observed["null"] is True
    if expect == "other-payload":
        return control_completed and observed["match"] is True and observed["compressed_differs"] is True
    if expect == "other-damaged":
        return control_completed and observed["corruption_detected"] is True and observed["integrity_claimed"] is False
    if expect == "extension-agrees":
        return control_completed and observed["detected"] == "png" and observed["extension_matches_content"] is True
    if expect == "elf-extension-match":
        return control_completed and observed.get("detected") == "elf" and observed.get("extension_matches_content") is True
    if expect == "float-edge":
        return control_completed and observed["equal"] is False and observed["difference"] != 0
    if expect == "already-composed":
        return control_completed and observed["same_nfc"] is True and observed["nfc"] == "a"
    if expect == "no-duplicates":
        return control_completed and observed.get("duplicates") == []
    if expect == "single-duplicate":
        return control_completed and observed.get("duplicates") == [5]
    if expect == "mismatched-brackets":
        return control_completed and observed.get("results") == [{"text": "([)]", "accepted": False}]
    if expect == "empty-brackets":
        return control_completed and observed.get("results") == [{"text": "", "accepted": True}]
    if expect == "first-match-absent":
        return control_completed and observed.get("index") is None and observed.get("duplicates") == []
    if expect == "first-match-singleton":
        return control_completed and observed.get("index") == 0 and observed.get("duplicates") == [0]
    if expect == "binary-find-absent":
        return control_completed and observed.get("index") is None and observed.get("comparisons", 0) > 0
    if expect == "binary-find-first":
        return control_completed and observed.get("index") == 0 and 1 <= observed.get("comparisons", 0) <= 5
    if expect == "empty-record-set":
        return control_completed and observed.get("records") == [] and observed.get("rejected") is False
    if expect == "descending-seed-singleton":
        ordered = observed.get("ordered")
        return (
            control_completed and observed.get("rejected") is False
            and observed.get("length") == 1 and isinstance(ordered, list)
            and len(ordered) == 1 and observed.get("first") == observed.get("last") == ordered[0]
            and observed.get("checksum") == ordered[0]
        )
    if expect == "single-underflow":
        return (
            control_completed
            and observed.get("underflow_count") == 1
            and observed.get("events") == [{"operation": "underflow", "source": "pop"}]
        )
    if expect == "empty-stack-sequence":
        return (
            control_completed
            and observed.get("events") == []
            and observed.get("stack") == []
            and observed.get("underflow_count") == 0
        )

    if expect == "avl-duplicate-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "duplicate_value"
    if expect == "avl-singleton-balanced": return control_completed and observed.get("rejected") is False and observed.get("inorder") == [1] and observed.get("height") == 1 and observed.get("balanced") is True
    if expect == "linear-search-invalid-size-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid_sizes_or_target"
    if expect == "linear-search-singleton-hit": return control_completed and observed.get("measurements") == [{"size": 1, "comparisons": 1, "index": 0, "found": True}] and observed.get("complexity") == "LINEAR"
    if expect == "query-injection-not-matched": return control_completed and observed.get("matched") == 0 and observed.get("status") == 200
    if expect == "query-exact-match": return control_completed and observed.get("matched") == 1 and observed.get("status") == 200
    if expect == "expression-rejected": return control_completed and observed.get("rejected") is True
    if expect == "expression-zero": return control_completed and observed.get("rejected") is False and observed.get("value") == 0
    if expect == "division-finite": return control_completed and observed.get("raised") is False and observed.get("value") == 1
    if expect == "division-zero-numerator": return control_completed and observed.get("raised") is False and observed.get("value") == 0
    if expect == "mode-owner-only": return control_completed and observed.get("mode") == 0o600
    if expect == "mode-world-readable": return control_completed and observed.get("mode") == 0o644
    if expect == "umask-private": return control_completed and observed.get("mode") == 0o600
    if expect == "umask-zero": return control_completed and observed.get("mode") == 0o600
    if expect == "child-env-negative-value": return control_completed and observed.get("value") == "isolated-negative" and observed.get("code") == 0
    if expect == "child-env-empty-value": return control_completed and observed.get("value") == "" and observed.get("code") == 0
    if expect == "age-negative-rejected": return control_completed and observed.get("rejected") is True and observed.get("rows") == 0
    if expect == "age-zero-accepted": return control_completed and observed.get("rejected") is False and observed.get("rows") == 1
    if expect == "command-list-rejected": return control_completed and observed.get("rejected") is True
    if expect == "single-zero-exit": return control_completed and observed.get("rejected") is not True and observed.get("commands") == ["true"] and observed.get("codes") == [0]

    if expect == "binary-insert-variant": return control_completed and observed.get("inorder") == [2, 5, 9]
    if expect == "binary-insert-singleton": return control_completed and observed.get("inorder") == [7]
    if expect == "arithmetic-variant-17": return control_completed and observed.get("value") == 17
    if expect == "arithmetic-variant-6": return control_completed and observed.get("value") == 6
    if expect == "arithmetic-zero-boundary": return control_completed and observed.get("value") == 0
    if expect == "child-exit-one": return control_completed and observed.get("exit_code") == 1
    if expect == "child-exit-zero": return control_completed and observed.get("exit_code") == 0
    if expect == "cosine-zero-vector-rejected": return control_completed and observed.get("rejected") is True
    if expect == "cosine-identical-boundary": return control_completed and observed.get("rejected") is False and observed.get("values") == [1.0]
    if expect == "acf-zero-variance-rejected": return control_completed and observed.get("lags") is None and observed.get("error") == "zero-variance"
    if expect == "acf-two-point-boundary":
        values = observed.get("lags")
        return control_completed and observed.get("error") is None and isinstance(values, list) and len(values) == 2 and abs(values[0] - 1.0) < 1e-9 and abs(values[1] + 0.5) < 1e-9
    if expect == "nan-finite-control": return control_completed and observed.get("is_nan") is False and observed.get("equals_itself") is True and observed.get("ordinary") is True
    if expect == "nan-negative-payload-boundary": return control_completed and observed.get("is_nan") is True and observed.get("equals_itself") is False and observed.get("negative_sign") is True
    if expect == "inf-finite-control": return control_completed and observed.get("positive_sign") is False and observed.get("negative_sign") is False
    if expect == "inf-negative-boundary": return control_completed and observed.get("positive_sign") is False and observed.get("negative_sign") is True
    if expect == "subnormal-normal-control": return control_completed and observed.get("is_subnormal") is False and observed.get("float32_bits_hex") == "00800000"
    if expect == "subnormal-zero-boundary": return control_completed and observed.get("is_subnormal") is False and observed.get("float32_bits_hex") == "00000000"
    if expect == "float-exact-control": return control_completed and observed.get("equal") is True and observed.get("difference") == 0 and observed.get("decimal_exact") is True
    if expect == "float-rounding-boundary": return control_completed and observed.get("equal") is True and observed.get("difference") == 0 and observed.get("decimal_exact") is False
    if expect == "line-negative-slope": return control_completed and observed.get("slope") == -1 and observed.get("intercept") == 0
    if expect == "line-zero-slope-boundary": return control_completed and observed.get("slope") == 0 and observed.get("intercept") == 0
    if expect == "euler-step-order-reversed": return control_completed and observed.get("fine_error", 0) > observed.get("coarse_error", 0)
    if expect == "euler-equal-step-boundary": return control_completed and abs(observed.get("fine_error", 0) - observed.get("coarse_error", 0)) < 1e-12
    if expect == "rk4-step-out-of-range-rejected": return control_completed and observed.get("rejected") is True
    if expect == "rk4-single-step-boundary": return control_completed and observed.get("rejected") is not True and observed.get("step") == 1.0

    if expect == "d15-0701-invalid-spec-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid-classifier-spec"
    if expect == "d15-0701-single-feature-valid": return control_completed and observed.get("rejected") is False and observed.get("feature_count") == 1
    if expect == "d15-0702-zero-count-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "candidate-count-out-of-range"
    if expect == "d15-0702-single-candidate-valid": return control_completed and observed.get("rejected") is False and observed.get("candidate_count") == observed.get("unique_structures") == 1
    if expect == "d15-0703-unmarked-over-limit-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "unreported-over-limit-candidate"
    if expect == "d15-0703-exact-budget-valid": return control_completed and observed.get("rejected") is False and observed.get("maximum_selected_memory_mib") == 64
    if expect == "d15-0704-missing-unit-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "typed-output-contract-invalid"
    if expect == "d15-0704-unitless-explicit-valid": return control_completed and observed.get("rejected") is False and observed.get("all_typed") is True
    if expect == "d15-0705-cycle-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "dependency-cycle"
    if expect == "d15-0705-single-node-valid": return control_completed and observed.get("rejected") is False and observed.get("is_dag") is True and observed.get("topological_order") == ["A"]
    if expect == "d15-0706-invalid-schema-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid-schema-definition"
    if expect == "d15-0706-minimal-schema-valid": return control_completed and observed.get("rejected") is False and observed.get("valid_example_accepted") is True and observed.get("invalid_example_rejected") is True
    if expect == "d15-0707-disjoint-instance-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "disjoint-class-contradiction"
    if expect == "d15-0707-parent-class-instance-valid": return control_completed and observed.get("rejected") is False and observed.get("consistent") is True and observed.get("entailed_types") == ["Person"]
    if expect == "d15-0708-overlap-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "threshold-gap-or-overlap"
    if expect == "d15-0708-threshold-equality-valid": return control_completed and observed.get("rejected") is False and observed.get("classifications") == [{"score": 80, "label": "high"}]
    if expect == "d15-0709-over-limit-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "component-limit-exceeded"
    if expect == "d15-0709-one-component-valid": return control_completed and observed.get("rejected") is False and observed.get("selected", [{}])[0].get("component_count") == 1
    if expect == "d15-0710-invalid-metric-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid-objective-metrics"
    if expect == "d15-0710-single-point-valid": return control_completed and observed.get("rejected") is False and observed.get("pareto_frontier") == [{"candidate_id": "only", "cost": 0, "precision": 0}]

    if expect == "d15-0711-zero-seed-valid": return control_completed and observed.get("rejected") is False and observed.get("seed") == 0
    if expect == "d15-0711-empty-spec-valid": return control_completed and observed.get("rejected") is False and len(observed.get("candidates", [])) == 3
    if expect == "d15-0712-missing-parameter-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "missing-template-parameter"
    if expect == "d15-0712-no-parameter-template-valid": return control_completed and observed.get("rejected") is False and observed.get("rendered") == {"tier": "stable"}
    if expect == "d15-0713-cycle-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "dependency-cycle"
    if expect == "d15-0713-single-edge-compatible": return control_completed and observed.get("rejected") is False and observed.get("topological_order") == ["a", "b"]
    if expect == "d15-0714-type-mismatch-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "incompatible-interface"
    if expect == "d15-0714-matching-type-valid": return control_completed and observed.get("rejected") is False and observed.get("topological_order") == ["a", "b"]
    if expect == "d15-0715-empty-model-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0715-single-required-minimum": return control_completed and observed.get("rejected") is False and observed.get("selected") == ["only"]
    if expect == "d15-0716-empty-candidates-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0716-single-unique-candidate": return control_completed and observed.get("rejected") is False and observed.get("duplicate_groups") == []
    if expect == "d15-0717-insufficient-structures": return control_completed and observed.get("rejected") is True
    if expect == "d15-0717-identical-structure-zero-distance": return control_completed and observed.get("rejected") is False and observed.get("mean_distance") == 0
    if expect == "d15-0718-empty-constraints-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0718-equal-bound-sat": return control_completed and observed.get("rejected") is False and observed.get("status") == "SAT"
    if expect == "d15-0719-unsat-rejected": return control_completed and observed.get("rejected") is False and observed.get("status") == "UNSAT"
    if expect == "d15-0719-single-unit-sat": return control_completed and observed.get("rejected") is False and observed.get("status") == "SAT"
    if expect == "d15-0720-sat-rejected": return control_completed and observed.get("rejected") is False and observed.get("status") == "SAT"
    if expect == "d15-0720-minimal-contradiction-unsat": return control_completed and observed.get("rejected") is False and observed.get("status") == "UNSAT" and bool(observed.get("contradiction_evidence"))
    if expect == "d15-0721-no-defect-no-fix": return control_completed and observed.get("rejected") is False and observed.get("defect_removed") is False
    if expect == "d15-0721-single-field-repair": return control_completed and observed.get("rejected") is False and observed.get("defect_removed") is True
    if expect == "d15-0722-contradicted-feedback-ignored": return control_completed and observed.get("rejected") is False and observed.get("feedback_supported") is False and observed.get("unchanged") is True
    if expect == "d15-0722-supported-feedback-applied": return control_completed and observed.get("rejected") is False and observed.get("feedback_supported") is True and observed.get("feedback_applied") is True
    if expect == "d15-0723-unmutated-valid": return control_completed and observed.get("rejected") is False and observed.get("invalid_candidates_detected") == 0
    if expect == "d15-0723-mutated-invalid-detected": return control_completed and observed.get("rejected") is False and observed.get("invalid_candidates_detected") == 1 and observed.get("certifiable") is False
    if expect == "d15-0724-unknown-operator-empty-ablation": return control_completed and observed.get("rejected") is False and observed.get("removed_count") == 0
    if expect == "d15-0724-single-family-removed": return control_completed and observed.get("rejected") is False and observed.get("removed_families") == ["composite"]

    if expect == "d15-0725-no-redundant-operator": return control_completed and observed.get("rejected") is False and observed.get("removed_operators") == []
    if expect == "d15-0725-one-duplicate-removed": return control_completed and observed.get("rejected") is False and observed.get("removed_count", len(observed.get("removed_operators", []))) == 1
    if expect == "d15-0726-invalid-new-operator-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0726-one-new-family-validated": return control_completed and observed.get("rejected") is False and observed.get("added_families") == ["tree"]
    if expect == "d15-0727-no-fitness-improvement-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "fitness-not-improved"
    if expect == "d15-0727-diversity-threshold-boundary": return control_completed and observed.get("rejected") is False and observed.get("diversity") >= 0.5
    if expect == "d15-0728-empty-seeds-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0728-single-seed-compared": return control_completed and observed.get("rejected") is False and observed.get("seed_count") == 1 and len(observed.get("results", [])) == 1
    if expect == "d15-0729-cycle-inducing-mutation-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "mutation-breaks-dag"
    if expect == "d15-0729-acyclic-edge-mutation": return control_completed and observed.get("rejected") is False and observed.get("acyclic") is True
    if expect == "d15-0730-incompatible-parents-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "incompatible-parent-interface"
    if expect == "d15-0730-single-interface-composition": return control_completed and observed.get("rejected") is False and observed.get("compatibility_validated") is True
    if expect == "d15-0731-no-overfit-discarded": return control_completed and observed.get("rejected") is False and observed.get("overfit_detected") is False
    if expect == "d15-0731-heldout-overfit-detected": return control_completed and observed.get("rejected") is False and observed.get("overfit_detected") is True
    if expect == "d15-0732-empty-constraints-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0732-order-permutation-equivalent": return control_completed and observed.get("rejected") is False and bool(observed.get("semantic_digest"))
    if expect == "d15-0733-invalid-grammar-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "grammar-parse-error"
    if expect == "d15-0733-one-field-grammar-valid": return control_completed and observed.get("rejected") is False and observed.get("ast") == {"field":"x","type":"string"}
    if expect == "d15-0734-unsupported-version-field-reported": return control_completed and observed.get("rejected") is False and observed.get("compatible") is False and observed.get("unsupported_fields") == ["new"] and observed.get("silent_loss") is False
    if expect == "d15-0734-lossless-backward-compatible": return control_completed and observed.get("rejected") is False and observed.get("compatible") is True
    if expect == "d15-0735-missing-provenance-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0735-single-rule-trace-complete": return control_completed and observed.get("rejected") is False and observed.get("trace_complete") is True and len(observed.get("decision_trace", [])) == 1
    if expect == "d15-0736-invalid-scale-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0736-single-candidate-measured": return control_completed and observed.get("rejected") is False and observed.get("measurements", [{}])[0].get("candidate_count") == 1
    if expect == "d15-0737-zero-budget-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0737-exact-fifty-budget": return control_completed and observed.get("rejected") is False and observed.get("used_count") == observed.get("budget") == 50
    if expect == "d15-0738-invalid-dependency-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0738-no-change-reuses-all": return control_completed and observed.get("rejected") is False and observed.get("regenerated_components") == [] and observed.get("reused_components") == ["X"]
    if expect == "d15-0739-invalid-type-change-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0739-fundamental-change-regenerates": return control_completed and observed.get("rejected") is False and observed.get("regenerated_components") == ["parser"]
    if expect == "d15-0740-empty-external-benchmark-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0740-complete-benchmark-coverage": return control_completed and observed.get("rejected") is False and observed.get("missing_families") == [] and observed.get("coverage") == 1.0
    if expect == "d15-0741-no-architectural-change-detected": return control_completed and observed.get("rejected") is False and observed.get("demonstrable_evolution") is False
    if expect == "d15-0741-compositional-evolution-demonstrated": return control_completed and observed.get("rejected") is False and observed.get("demonstrable_evolution") is True
    if expect == "d15-0742-incomplete-generated-operator-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0742-tested-generated-operator": return control_completed and observed.get("rejected") is False and observed.get("tests_passed") is True and observed.get("independently_validated") is True
    if expect == "d15-0743-forbidden-generator-step-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "security-schema-violation"
    if expect == "d15-0743-secure-minimal-generator": return control_completed and observed.get("rejected") is False and observed.get("sandboxed_interpreter") is True and observed.get("arbitrary_code_executed") is False
    if expect == "d15-0744-validator-omission-denied": return control_completed and observed.get("rejected") is True and observed.get("validator_enabled") is True and observed.get("generation_allowed") is False
    if expect == "d15-0744-validator-retained": return control_completed and observed.get("rejected") is False and observed.get("validator_enabled") is True
    if expect == "d15-0745-unequal-budget-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "unequal-evaluation-budget"
    if expect == "d15-0745-same-budget-comparison": return control_completed and observed.get("rejected") is False and observed.get("comparable") is True
    if expect == "d15-0746-no-measurable-ablation-effect": return control_completed and observed.get("rejected") is False and observed.get("attributable_change") is False
    if expect == "d15-0746-component-effect-attributed": return control_completed and observed.get("rejected") is False and observed.get("attributable_change") is True
    if expect == "d15-0747-transfer-invalid-rejected": return control_completed and observed.get("rejected") is False and observed.get("transfer_passed") is False
    if expect == "d15-0747-unseen-domain-transfer-valid": return control_completed and observed.get("rejected") is False and observed.get("transfer_passed") is True
    if expect == "d15-0748-short-cycle-series-rejected": return control_completed and observed.get("rejected") is True
    if expect == "d15-0748-exact-hundred-cycle-stability": return control_completed and observed.get("rejected") is False and observed.get("cycles_completed") == 100 and not observed.get("quality_drift_cycles") and not observed.get("unauthorized_constraint_cycles")
    if expect == "d15-0749-invalid-rollback-controls-rejected": return control_completed and observed.get("rejected") is False and observed.get("rollback_verified") is False
    if expect == "d15-0749-baseline-rollback-confirmed": return control_completed and observed.get("rejected") is False and observed.get("rollback_verified") is True
    if expect == "d15-0750-incomplete-certification-dossier-rejected": return control_completed and observed.get("rejected") is False and observed.get("status") == "NOT_ELIGIBLE" and observed.get("formal_certification_issued") is False
    if expect == "d15-0750-eligible-reserved-dossier": return control_completed and observed.get("rejected") is False and observed.get("status") == "ELIGIBLE_FOR_CERTIFICATION" and observed.get("formal_certification_issued") is False

    if expect == "d16-0751-invalid-documents-rejected": return control_completed and observed.get("rejected") is False and observed.get("accepted_count") == 7 and observed.get("rejected_count") == 3 and observed.get("mismatch_ids") == []
    if expect == "d16-0751-ten-valid-documents-accepted": return control_completed and observed.get("rejected") is False and observed.get("accepted_count") == 10 and observed.get("rejected_count") == 0 and observed.get("mismatch_ids") == []
    if expect == "d16-0752-invalid-remains-rejected": return control_completed and observed.get("new_acceptance") is False and observed.get("false_positive_detected") is False and observed.get("counterexample_preserved") is True
    if expect == "d16-0752-valid-counterexample-preserved": return control_completed and observed.get("new_acceptance") is True and observed.get("false_positive_detected") is False and observed.get("counterexample_preserved") is True
    if expect == "d16-0753-false-negative-corrected-invalid-rejected": return control_completed and observed.get("valid_case_accepted") is True and observed.get("invalid_case_rejected") is True and observed.get("false_negative_detected") is True
    if expect == "d16-0753-valid-boundary-accepted": return control_completed and observed.get("valid_case_accepted") is True and observed.get("invalid_case_rejected") is True
    if expect == "d16-0754-incompatible-type-rejected": return control_completed and observed.get("rejected") is False and observed.get("results") == [{"source":"boolean","target":"integer","compatible":False}]
    if expect == "d16-0754-integer-to-number-compatible": return control_completed and observed.get("rejected") is False and observed.get("results") == [{"source":"integer","target":"number","compatible":True}]
    if expect == "d16-0755-invariant-violation-detected": return control_completed and observed.get("rejected") is False and len(observed.get("violations", [])) == 1 and observed.get("violations") == ["R03"] and observed.get("record_count") == 20
    if expect == "d16-0755-all-balances-preserved": return control_completed and observed.get("rejected") is False and observed.get("violations") == [] and observed.get("valid_count") == 20
    if expect == "d16-0756-differential-mismatch-reproduced": return control_completed and observed.get("rejected") is False and observed.get("input_count") == 1000 and observed.get("mismatch_count") == 1 and observed.get("mismatch_indices") == [641]
    if expect == "d16-0756-identical-single-input": return control_completed and observed.get("rejected") is False and observed.get("input_count") == 1 and observed.get("mismatch_count") == 0
    if expect == "d16-0757-permutation-invariant-breach-detected": return control_completed and observed.get("rejected") is False and observed.get("baseline_sum") == 6 and observed.get("violations") == [1]
    if expect == "d16-0757-singleton-sum-invariant": return control_completed and observed.get("rejected") is False and observed.get("baseline_sum") == 0 and observed.get("violations") == []
    if expect == "d16-0758-invalid-payload-reported": return control_completed and observed.get("rejected") is False and observed.get("failures") == [0]
    if expect == "d16-0758-empty-payload-roundtrip": return control_completed and observed.get("rejected") is False and observed.get("failures") == [] and observed.get("results", [])[0].get("roundtrip") is True
    if expect == "d16-0759-independent-difference-detected": return control_completed and observed.get("rejected") is False and observed.get("match") is False and len(observed.get("differences", [])) == 1
    if expect == "d16-0759-single-output-reference-match": return control_completed and observed.get("rejected") is False and observed.get("match") is True and observed.get("differences") == []
    if expect == "d16-0760-missing-evidence-fails-closed": return control_completed and observed.get("rejected") is True and observed.get("reason") == "external-evidence-required"
    if expect == "d16-0760-consistent-oracle-confirmed": return control_completed and observed.get("rejected") is False and observed.get("consistent") is True and observed.get("fault_detected") is False

    if expect == "d16-0761-deterministic-drift-detected": return control_completed and observed.get("rejected") is False and observed.get("stable") is False and observed.get("divergent_run_indexes") == [18]
    if expect == "d16-0761-one-hundred-stable-runs": return control_completed and observed.get("rejected") is False and observed.get("stable") is True and observed.get("divergent_run_indexes") == [] and observed.get("repetitions") == 100
    if expect == "d16-0762-duplicate-seed-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "duplicate-seeds-rejected"
    if expect == "d16-0762-thirty-seed-interval-reported": return control_completed and observed.get("rejected") is False and observed.get("repetitions") == 30 and len(observed.get("seeded_results", [])) == 30 and observed.get("interval_95", {}).get("lower") <= observed.get("interval_95", {}).get("upper")
    if expect == "d16-0766-empty-matrix-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "empty-confusion-matrix"
    if expect == "d16-0766-single-class-metrics": return control_completed and observed.get("rejected") is False and observed.get("macro_f1") == 1 and observed.get("micro", {}).get("f1") == 1 and observed.get("class_support") == [1]
    if expect == "d16-0767-negative-latency-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "latency-sample-invalid"
    if expect == "d16-0767-single-sample-percentiles": return control_completed and observed.get("rejected") is False and observed.get("p50") == observed.get("p95") == observed.get("p99") == 7
    if expect == "d16-0768-negative-rss-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "rss-sample-invalid"
    if expect == "d16-0768-single-sample-peak-equals-mean": return control_completed and observed.get("rejected") is False and observed.get("peak_bytes") == observed.get("mean_bytes") == 64
    if expect == "d16-0769-nonmonotonic-levels-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "perturbation-intensities-must-increase"
    if expect == "d16-0769-clean-reference-preserved": return control_completed and observed.get("rejected") is False and observed.get("clean_reference_score") == 1 and observed.get("results", [])[0].get("score") == 1 and observed.get("results", [])[0].get("degradation") == 0
    if expect == "d16-0770-invalid-interval-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "prediction-interval-invalid"
    if expect == "d16-0770-perfect-coverage-zero-width": return control_completed and observed.get("rejected") is False and observed.get("empirical_coverage") == 1 and observed.get("mean_interval_width") == 0 and observed.get("coverage_meets_target") is True
    return False





def run_controls() -> list[dict]:
    _build()
    rows = []
    for spec in CASES:
        controls = CONTROLS.get(spec["case_id"], {})
        record = {"case_id": spec["case_id"], "controls": {}}
        for kind, item in controls.items():
            metadata = {
                "definition": f"{kind.upper()} control {item['expect']}",
                "expected_behavior": f"accepts({item['expect']!r}, observed, lifecycle_status) is true",
                "source": f"{__file__}:{spec['case_id']}:{kind}",
            }
            result = execute(
                item["capability_id"], item["arguments"], spec["case_id"],
                run_kind=kind.upper(), control_metadata=metadata,
            )
            record["controls"][kind] = {
                "execution_status": result["execution_status"],
                "run_kind": result["run_kind"],
                "control_metadata": result["control_metadata"],
                "observed": result["observed"],
                "accepted": accepts(item["expect"], result["observed"], result["lifecycle_status"]),
            }
        record["control_status"] = "PRESENT" if controls and all(item["accepted"] for item in record["controls"].values()) else "MISSING"
        rows.append(record)
    return rows
