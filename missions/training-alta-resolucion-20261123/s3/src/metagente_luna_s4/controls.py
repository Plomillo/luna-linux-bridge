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
from metagente_luna_s4.batch7 import CASES as SEVENTH
from metagente_luna_s4.batch8 import CASES as EIGHTH
from metagente_luna_s4.d01_batch import CASES as FIRST
from metagente_luna_s4.d06_dns_batch import CASES as DNS_CASES
from metagente_luna_s4.d06_http_batch import CASES as HTTP_CASES
from metagente_luna_s4.d06_tls_batch import CASES as D06_TLS
from metagente_luna_s4.d07_database_batch import CASES as D07_CASES
from metagente_luna_s4.d08_batch import CASES as D08_SECURITY
from metagente_luna_s4.runner import execute

CASES = FIRST + SECOND + THIRD + FOURTH + FIFTH + SIXTH + SEVENTH + EIGHTH + DNS_CASES + HTTP_CASES + D06_TLS + D07_CASES + D08_SECURITY

D08_CONTROL_SOURCE_INDEX = {
    "MGL5-INF-0351:negative": "d08-0351-negative",
    "MGL5-INF-0351:boundary": "d08-0351-boundary",
    "MGL5-INF-0352:negative": "d08-0352-negative",
    "MGL5-INF-0352:boundary": "d08-0352-boundary",
    "MGL5-INF-0353:negative": "d08-0353-negative",
    "MGL5-INF-0353:boundary": "d08-0353-boundary",
    "MGL5-INF-0354:negative": "d08-0354-negative",
    "MGL5-INF-0354:boundary": "d08-0354-boundary",
    "MGL5-INF-0355:negative": "d08-0355-negative",
    "MGL5-INF-0355:boundary": "d08-0355-boundary",
    "MGL5-INF-0356:negative": "d08-0356-negative",
    "MGL5-INF-0356:boundary": "d08-0356-boundary",
    "MGL5-INF-0357:negative": "d08-0357-negative",
    "MGL5-INF-0357:boundary": "d08-0357-boundary",
    "MGL5-INF-0358:negative": "d08-0358-negative",
    "MGL5-INF-0358:boundary": "d08-0358-boundary",
    "MGL5-INF-0359:negative": "d08-0359-negative",
    "MGL5-INF-0359:boundary": "d08-0359-boundary",
    "MGL5-INF-0360:negative": "d08-0360-negative",
    "MGL5-INF-0360:boundary": "d08-0360-boundary",
    "MGL5-INF-0361:negative": "d08-0361-negative",
    "MGL5-INF-0361:boundary": "d08-0361-boundary",
    "MGL5-INF-0362:negative": "d08-0362-negative",
    "MGL5-INF-0362:boundary": "d08-0362-boundary",
    "MGL5-INF-0363:negative": "d08-0363-negative",
    "MGL5-INF-0363:boundary": "d08-0363-boundary",
    "MGL5-INF-0364:negative": "d08-0364-negative",
    "MGL5-INF-0364:boundary": "d08-0364-boundary",
    "MGL5-INF-0365:negative": "d08-0365-negative",
    "MGL5-INF-0365:boundary": "d08-0365-boundary",
    "MGL5-INF-0366:negative": "d08-0366-negative",
    "MGL5-INF-0366:boundary": "d08-0366-boundary",
    "MGL5-INF-0367:negative": "d08-0367-negative",
    "MGL5-INF-0367:boundary": "d08-0367-boundary",
    "MGL5-INF-0368:negative": "d08-0368-negative",
    "MGL5-INF-0368:boundary": "d08-0368-boundary",
    "MGL5-INF-0369:negative": "d08-0369-negative",
    "MGL5-INF-0369:boundary": "d08-0369-boundary",
    "MGL5-INF-0370:negative": "d08-0370-negative",
    "MGL5-INF-0370:boundary": "d08-0370-boundary",
    "MGL5-INF-0371:negative": "d08-0371-negative",
    "MGL5-INF-0371:boundary": "d08-0371-boundary",
    "MGL5-INF-0372:negative": "d08-0372-negative",
    "MGL5-INF-0372:boundary": "d08-0372-boundary",
    "MGL5-INF-0373:negative": "d08-0373-negative",
    "MGL5-INF-0373:boundary": "d08-0373-boundary",
    "MGL5-INF-0374:negative": "d08-0374-negative",
    "MGL5-INF-0374:boundary": "d08-0374-boundary",
    "MGL5-INF-0375:negative": "d08-0375-negative",
    "MGL5-INF-0375:boundary": "d08-0375-boundary",
    "MGL5-INF-0376:negative": "d08-0376-negative",
    "MGL5-INF-0376:boundary": "d08-0376-boundary",
    "MGL5-INF-0377:negative": "d08-0377-negative",
    "MGL5-INF-0377:boundary": "d08-0377-boundary",
    "MGL5-INF-0378:negative": "d08-0378-negative",
    "MGL5-INF-0378:boundary": "d08-0378-boundary",
}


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
    _add("MGL5-INF-0065", "negative", "apk_inventory", {"entries": [{"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"}, {"name": "resources.arsc", "data_hex": "00"}]}, "apk-dex-missing-detected")
    _add("MGL5-INF-0065", "boundary", "apk_inventory", {"entries": [{"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"}, {"name": "resources.arsc", "data_hex": ""}, {"name": "classes.dex", "data_hex": _DEX_HEX}]}, "apk-minimal-components-present")

    _add("MGL5-INF-0066", "negative", "apk_signature", {
        "case_id": "MGL5-INF-0066", "variant": "negative",
        "entries": [
            {"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"},
            {"name": "classes.dex", "data_hex": _DEX_HEX},
        ],
    }, "apk-signature-tampered-rejected")
    _add("MGL5-INF-0066", "boundary", "apk_signature", {
        "case_id": "MGL5-INF-0066", "variant": "boundary",
        "entries": [
            {"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"},
            {"name": "classes.dex", "data_hex": _DEX_HEX},
        ],
    }, "apk-signature-minimal-valid")
    _add("MGL5-INF-0069", "negative", "zip_central_directory", {"entries": [{"name": "central.bin", "local_name_override": "local__.bin", "data_hex": "78"}]}, "zip-central-local-mismatch-detected")
    _add("MGL5-INF-0069", "boundary", "zip_central_directory", {"entries": [{"name": "empty.txt", "data_hex": ""}]}, "zip-central-local-single-entry")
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

    _add("MGL5-INF-0033", "negative", "yaml_types", {"text": "name: Luna\n  broken: true\n"}, "yaml-rejected")
    _add("MGL5-INF-0033", "boundary", "yaml_types", {"text": "name: ''\nenabled: false\ncount: 0\nitems: []\n"}, "yaml-empty-boundary")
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

    _add("MGL5-INF-0257", "negative", "d06_dns_probe", {"case_id": "MGL5-INF-0257", "variant": "negative", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-257-negative")
    _add("MGL5-INF-0257", "boundary", "d06_dns_probe", {"case_id": "MGL5-INF-0257", "variant": "boundary", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-257-boundary")
    _add("MGL5-INF-0258", "negative", "d06_dns_probe", {"case_id": "MGL5-INF-0258", "variant": "negative", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-258-negative")
    _add("MGL5-INF-0258", "boundary", "d06_dns_probe", {"case_id": "MGL5-INF-0258", "variant": "boundary", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-258-boundary")
    _add("MGL5-INF-0259", "negative", "d06_dns_probe", {"case_id": "MGL5-INF-0259", "variant": "negative", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-259-negative")
    _add("MGL5-INF-0259", "boundary", "d06_dns_probe", {"case_id": "MGL5-INF-0259", "variant": "boundary", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-259-boundary")
    _add("MGL5-INF-0260", "negative", "d06_dns_probe", {"case_id": "MGL5-INF-0260", "variant": "negative", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-260-negative")
    _add("MGL5-INF-0260", "boundary", "d06_dns_probe", {"case_id": "MGL5-INF-0260", "variant": "boundary", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-260-boundary")
    _add("MGL5-INF-0261", "negative", "d06_dns_probe", {"case_id": "MGL5-INF-0261", "variant": "negative", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-261-negative")
    _add("MGL5-INF-0261", "boundary", "d06_dns_probe", {"case_id": "MGL5-INF-0261", "variant": "boundary", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-261-boundary")
    _add("MGL5-INF-0262", "negative", "d06_dns_probe", {"case_id": "MGL5-INF-0262", "variant": "negative", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-262-negative")
    _add("MGL5-INF-0262", "boundary", "d06_dns_probe", {"case_id": "MGL5-INF-0262", "variant": "boundary", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-262-boundary")
    _add("MGL5-INF-0263", "negative", "d06_dns_probe", {"case_id": "MGL5-INF-0263", "variant": "negative", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-263-negative")
    _add("MGL5-INF-0263", "boundary", "d06_dns_probe", {"case_id": "MGL5-INF-0263", "variant": "boundary", "fixture": {"timeout_seconds": 0.15}}, "d06-dns-263-boundary")

    _add("MGL5-INF-0272", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0272", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0272-negative")
    _add("MGL5-INF-0272", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0272", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0272-boundary")
    _add("MGL5-INF-0273", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0273", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0273-negative")
    _add("MGL5-INF-0273", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0273", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0273-boundary")
    _add("MGL5-INF-0274", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0274", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0274-negative")
    _add("MGL5-INF-0274", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0274", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0274-boundary")
    _add("MGL5-INF-0275", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0275", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0275-negative")
    _add("MGL5-INF-0275", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0275", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0275-boundary")
    _add("MGL5-INF-0276", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0276", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0276-negative")
    _add("MGL5-INF-0276", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0276", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0276-boundary")
    _add("MGL5-INF-0277", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0277", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0277-negative")
    _add("MGL5-INF-0277", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0277", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0277-boundary")
    _add("MGL5-INF-0278", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0278", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0278-negative")
    _add("MGL5-INF-0278", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0278", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0278-boundary")
    _add("MGL5-INF-0279", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0279", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0279-negative")
    _add("MGL5-INF-0279", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0279", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0279-boundary")
    _add("MGL5-INF-0280", "negative", "d06_http_probe", {"case_id": "MGL5-INF-0280", "variant": "negative", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0280-negative")
    _add("MGL5-INF-0280", "boundary", "d06_http_probe", {"case_id": "MGL5-INF-0280", "variant": "boundary", "fixture": {"timeout_seconds": 2.0}}, "d06-http-0280-boundary")

    _add("MGL5-INF-0301", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0301","variant":"negative","fixture":{"seed":301}}, "d07-db-0301-negative")
    _add("MGL5-INF-0301", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0301","variant":"boundary","fixture":{"seed":301}}, "d07-db-0301-boundary")
    _add("MGL5-INF-0302", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0302","variant":"negative","fixture":{"seed":302}}, "d07-db-0302-negative")
    _add("MGL5-INF-0302", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0302","variant":"boundary","fixture":{"seed":302}}, "d07-db-0302-boundary")
    _add("MGL5-INF-0303", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0303","variant":"negative","fixture":{"seed":303}}, "d07-db-0303-negative")
    _add("MGL5-INF-0303", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0303","variant":"boundary","fixture":{"seed":303}}, "d07-db-0303-boundary")
    _add("MGL5-INF-0304", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0304","variant":"negative","fixture":{"seed":304}}, "d07-db-0304-negative")
    _add("MGL5-INF-0304", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0304","variant":"boundary","fixture":{"seed":304}}, "d07-db-0304-boundary")
    _add("MGL5-INF-0305", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0305","variant":"negative","fixture":{"seed":305}}, "d07-db-0305-negative")
    _add("MGL5-INF-0305", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0305","variant":"boundary","fixture":{"seed":305}}, "d07-db-0305-boundary")
    _add("MGL5-INF-0306", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0306","variant":"negative","fixture":{"seed":306}}, "d07-db-0306-negative")
    _add("MGL5-INF-0306", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0306","variant":"boundary","fixture":{"seed":306}}, "d07-db-0306-boundary")
    _add("MGL5-INF-0307", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0307","variant":"negative","fixture":{"seed":307}}, "d07-db-0307-negative")
    _add("MGL5-INF-0307", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0307","variant":"boundary","fixture":{"seed":307}}, "d07-db-0307-boundary")
    _add("MGL5-INF-0309", "negative", "d07_database_probe", {"case_id":"MGL5-INF-0309","variant":"negative","fixture":{"seed":309}}, "d07-db-0309-negative")
    _add("MGL5-INF-0309", "boundary", "d07_database_probe", {"case_id":"MGL5-INF-0309","variant":"boundary","fixture":{"seed":309}}, "d07-db-0309-boundary")
    _add("MGL5-INF-0326", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0326","variant":"negative","fixture":{"seed":326}}, "d07-store-0326-negative")
    _add("MGL5-INF-0326", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0326","variant":"boundary","fixture":{"seed":326}}, "d07-store-0326-boundary")
    _add("MGL5-INF-0322", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0322","variant":"negative","fixture":{"seed":322}}, "d07-store-0322-negative")
    _add("MGL5-INF-0322", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0322","variant":"boundary","fixture":{"seed":322}}, "d07-store-0322-boundary")
    _add("MGL5-INF-0323", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0323","variant":"negative","fixture":{"seed":323}}, "d07-store-0323-negative")
    _add("MGL5-INF-0323", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0323","variant":"boundary","fixture":{"seed":323}}, "d07-store-0323-boundary")
    _add("MGL5-INF-0324", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0324","variant":"negative","fixture":{"seed":324}}, "d07-store-0324-negative")
    _add("MGL5-INF-0324", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0324","variant":"boundary","fixture":{"seed":324}}, "d07-store-0324-boundary")
    _add("MGL5-INF-0327", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0327","variant":"negative","fixture":{"seed":327,"rows":[10,20]}}, "d07-store-0327-negative")
    _add("MGL5-INF-0327", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0327","variant":"boundary","fixture":{"seed":327,"rows":[0]}}, "d07-store-0327-boundary")
    _add("MGL5-INF-0328", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0328","variant":"negative","fixture":{"seed":328}}, "d07-store-0328-negative")
    _add("MGL5-INF-0328", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0328","variant":"boundary","fixture":{"seed":328}}, "d07-store-0328-boundary")
    _add("MGL5-INF-0329", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0329","variant":"negative","fixture":{"seed":329}}, "d07-store-0329-negative")
    _add("MGL5-INF-0329", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0329","variant":"boundary","fixture":{"seed":329}}, "d07-store-0329-boundary")
    _add("MGL5-INF-0325", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0325","variant":"negative","fixture":{"seed":325}}, "d07-store-0325-negative")
    _add("MGL5-INF-0325", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0325","variant":"boundary","fixture":{"seed":325}}, "d07-store-0325-boundary")
    _add("MGL5-INF-0330", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0330","variant":"negative","fixture":{"seed":330}}, "d07-store-0330-negative")
    _add("MGL5-INF-0330", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0330","variant":"boundary","fixture":{"seed":330}}, "d07-store-0330-boundary")
    _add("MGL5-INF-0339", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0339","variant":"negative","fixture":{"seed":339}}, "d07-store-0339-negative")
    _add("MGL5-INF-0339", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0339","variant":"boundary","fixture":{"seed":339}}, "d07-store-0339-boundary")
    _add("MGL5-INF-0335", "negative", "d07_storage_probe", {"case_id":"MGL5-INF-0335","variant":"negative","fixture":{"seed":335}}, "d07-store-0335-negative")
    _add("MGL5-INF-0335", "boundary", "d07_storage_probe", {"case_id":"MGL5-INF-0335","variant":"boundary","fixture":{"seed":335}}, "d07-store-0335-boundary")
    _add("MGL5-INF-0310", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0310","variant":"negative","fixture":{"seed":310}}, "d07-adv-0310-negative")
    _add("MGL5-INF-0310", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0310","variant":"boundary","fixture":{"seed":310}}, "d07-adv-0310-boundary")
    _add("MGL5-INF-0311", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0311","variant":"negative","fixture":{"seed":311}}, "d07-adv-0311-negative")
    _add("MGL5-INF-0311", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0311","variant":"boundary","fixture":{"seed":311}}, "d07-adv-0311-boundary")
    _add("MGL5-INF-0312", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0312","variant":"negative","fixture":{"seed":312}}, "d07-adv-0312-negative")
    _add("MGL5-INF-0312", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0312","variant":"boundary","fixture":{"seed":312}}, "d07-adv-0312-boundary")
    _add("MGL5-INF-0313", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0313","variant":"negative","fixture":{"seed":313}}, "d07-adv-0313-negative")
    _add("MGL5-INF-0313", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0313","variant":"boundary","fixture":{"seed":313}}, "d07-adv-0313-boundary")
    _add("MGL5-INF-0314", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0314","variant":"negative","fixture":{"seed":314}}, "d07-adv-0314-negative")
    _add("MGL5-INF-0314", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0314","variant":"boundary","fixture":{"seed":314}}, "d07-adv-0314-boundary")
    _add("MGL5-INF-0315", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0315","variant":"negative","fixture":{"seed":315}}, "d07-adv-0315-negative")
    _add("MGL5-INF-0315", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0315","variant":"boundary","fixture":{"seed":315}}, "d07-adv-0315-boundary")
    _add("MGL5-INF-0316", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0316","variant":"negative","fixture":{"seed":316}}, "d07-adv-0316-negative")
    _add("MGL5-INF-0316", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0316","variant":"boundary","fixture":{"seed":316}}, "d07-adv-0316-boundary")
    _add("MGL5-INF-0317", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0317","variant":"negative","fixture":{"seed":317}}, "d07-adv-0317-negative")
    _add("MGL5-INF-0317", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0317","variant":"boundary","fixture":{"seed":317}}, "d07-adv-0317-boundary")
    _add("MGL5-INF-0318", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0318","variant":"negative","fixture":{"seed":318}}, "d07-adv-0318-negative")
    _add("MGL5-INF-0318", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0318","variant":"boundary","fixture":{"seed":318}}, "d07-adv-0318-boundary")
    _add("MGL5-INF-0319", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0319","variant":"negative","fixture":{"seed":319}}, "d07-adv-0319-negative")
    _add("MGL5-INF-0319", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0319","variant":"boundary","fixture":{"seed":319}}, "d07-adv-0319-boundary")
    _add("MGL5-INF-0320", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0320","variant":"negative","fixture":{"seed":320}}, "d07-adv-0320-negative")
    _add("MGL5-INF-0320", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0320","variant":"boundary","fixture":{"seed":320}}, "d07-adv-0320-boundary")
    _add("MGL5-INF-0321", "negative", "d07_advanced_probe", {"case_id":"MGL5-INF-0321","variant":"negative","fixture":{"seed":321}}, "d07-adv-0321-negative")
    _add("MGL5-INF-0321", "boundary", "d07_advanced_probe", {"case_id":"MGL5-INF-0321","variant":"boundary","fixture":{"seed":321}}, "d07-adv-0321-boundary")

    for spec in D08_SECURITY:
        case_id = spec["case_id"]
        if any(f"{case_id}:{kind}" not in D08_CONTROL_SOURCE_INDEX for kind in ("negative", "boundary")):
            raise ValueError(f"D08 control source index missing for {case_id}")
        fixture = spec["arguments"]["fixture"]
        negative = dict(fixture)
        boundary = dict(fixture)
        if case_id == "MGL5-INF-0351":
            negative["trust_boundaries"] = []
            boundary = {"assets": ["api"], "actors": ["user"], "trust_boundaries": ["client-api"]}
        elif case_id == "MGL5-INF-0352":
            negative["ports"] = [70000]
            negative["scope"] = "0.0.0.0"
            boundary["ports"] = [49504]
        elif case_id == "MGL5-INF-0353":
            negative["password"] = "wrong"
            boundary["password"] = ""
            boundary["users"] = {"synthetic-user": {"password": ""}}
        elif case_id == "MGL5-INF-0354":
            negative["password"] = "synthetic-correct"
            boundary["username"] = "missing-user"
        elif case_id == "MGL5-INF-0355":
            negative["users"] = {"synthetic-user": {"password": "synthetic-correct"}}
            boundary["users"] = {}
        elif case_id == "MGL5-INF-0356":
            negative["mfa_verified"] = False
            boundary["mfa_verified"] = True
        elif case_id == "MGL5-INF-0357":
            negative["token"] = {"signature_valid": True, "expires_at": 999}
            boundary["token"] = {"signature_valid": True, "expires_at": 1000}
        elif case_id == "MGL5-INF-0358":
            import hashlib as _hashlib
            import hmac as _hmac
            key = str(fixture.get("key", "synthetic-test-key")).encode()
            payload = str(fixture.get("payload", "synthetic-payload")).encode()
            negative["signature"] = "0" * 64
            boundary["signature"] = _hmac.new(key, payload, _hashlib.sha256).hexdigest()
        elif case_id == "MGL5-INF-0359":
            negative["token"] = {"signature_valid": True, "audience": "other"}
            boundary["token"] = {"signature_valid": True, "audience": fixture["expected_audience"]}
        elif case_id == "MGL5-INF-0360":
            negative["old_session"] = negative["new_session"] = "same-session"
            boundary["old_session"] = "old-session"
            boundary["new_session"] = "new-session"
        elif case_id == "MGL5-INF-0361":
            negative["actor_role"] = "user"
            boundary["actor_role"] = boundary["required_role"] = "administrator"
        elif case_id == "MGL5-INF-0362":
            negative["requester"] = "user-A"
            negative["resource_owner"] = "user-B"
            boundary["requester"] = boundary["resource_owner"] = "user-A"
        elif case_id == "MGL5-INF-0363":
            negative["permissions"] = ["read"]
            negative["operation"] = "write"
            boundary["permissions"] = ["read"]
            boundary["operation"] = "read"
        elif case_id == "MGL5-INF-0364":
            negative["files"] = {"safe.txt": "no credentials here"}
            boundary["files"] = {"one.txt": "key=SYNTHETIC_SECRET_BOUNDARY"}
        elif case_id == "MGL5-INF-0365":
            negative["log"] = "token=SYNTHETIC_TOKEN_NEGATIVE status=403"
            negative["token"] = "SYNTHETIC_TOKEN_NEGATIVE"
            boundary["log"] = "request=/health status=200"
            boundary["token"] = ""
        elif case_id == "MGL5-INF-0366":
            negative["hostname"] = "wrong.invalid"
            boundary["payload_hex"] = "00"
        elif case_id == "MGL5-INF-0367":
            negative["salt_hex"] = "invalid"
            boundary["plaintext_hex"] = ""
        elif case_id == "MGL5-INF-0368":
            negative["n"] = 1000
            boundary["password"] = ""
        elif case_id == "MGL5-INF-0369":
            negative["right"] = "different-secret"
            boundary["left"] = boundary["right"] = ""
        elif case_id == "MGL5-INF-0370":
            negative["hostname"] = "wrong.invalid"
            boundary["hostname"] = "localhost"
        elif case_id == "MGL5-INF-0371":
            negative["revoked_serials"] = []
            boundary["revocation_policy"] = "UNAVAILABLE"
        elif case_id == "MGL5-INF-0372":
            negative["tamper_signature"] = True
            boundary["payload_hex"] = ""  # Ed25519 empty-message boundary
        elif case_id == "MGL5-INF-0373":
            negative["mutation_offset"] = 999
            boundary["payload_hex"] = "00"
            boundary["mutation_offset"] = 0
        elif case_id == "MGL5-INF-0374":
            negative["components"] = [{"name": "lib-missing-version", "direct": True}]
            boundary["components"] = [{"name": "lib-single", "version": "0.0.1", "direct": True}]
        elif case_id == "MGL5-INF-0375":
            negative["dependencies"] = [{"name": "log4j-core", "version": "2.17.1"}]
            boundary["dependencies"] = []
        elif case_id == "MGL5-INF-0376":
            negative["requirements"] = ["lib-alpha==1.0.0"]
            boundary["requirements"] = []
        elif case_id == "MGL5-INF-0377":
            negative["lockfile"] = dict(fixture.get("manifest", {}))
            boundary["manifest"] = {}
            boundary["lockfile"] = {}
        elif case_id == "MGL5-INF-0378":
            negative["candidate"] = "requests"
            boundary["candidate"] = "numpy"
        for kind, data in (("negative", negative), ("boundary", boundary)):
            arguments = {"case_id": case_id, "variant": kind, "fixture": data}
            _add(case_id, kind, "d08_security_probe", arguments,
                 f"d08-{case_id[-4:]}-{kind}")
    _add("MGL5-INF-0281", "negative", "d06_tls_probe", {"fixture_id": "untrusted", "hostname": "localhost", "client_min_version": "TLS1.2", "client_max_version": "TLS1.3", "server_min_version": "TLS1.2", "server_max_version": "TLS1.3"}, "tls-untrusted-ca-rejected")
    _add("MGL5-INF-0281", "boundary", "d06_tls_probe", {"fixture_id": "valid", "hostname": "127.0.0.1", "client_min_version": "TLS1.2", "client_max_version": "TLS1.3", "server_min_version": "TLS1.2", "server_max_version": "TLS1.3"}, "tls-valid-trust")
    _add("MGL5-INF-0282", "negative", "d06_tls_probe", {"fixture_id": "valid", "hostname": "localhost", "client_min_version": "TLS1.2", "client_max_version": "TLS1.3", "server_min_version": "TLS1.2", "server_max_version": "TLS1.3"}, "tls-valid-trust")
    _add("MGL5-INF-0282", "boundary", "d06_tls_probe", {"fixture_id": "valid", "hostname": "127.0.0.1", "client_min_version": "TLS1.2", "client_max_version": "TLS1.2", "server_min_version": "TLS1.2", "server_max_version": "TLS1.2"}, "tls-version-12-negotiated")
    _add("MGL5-INF-0283", "negative", "d06_tls_probe", {"fixture_id": "valid", "hostname": "localhost", "client_min_version": "TLS1.2", "client_max_version": "TLS1.3", "server_min_version": "TLS1.2", "server_max_version": "TLS1.3"}, "tls-valid-trust")
    _add("MGL5-INF-0283", "boundary", "d06_tls_probe", {"fixture_id": "wildcard", "hostname": "node.lab.local", "client_min_version": "TLS1.2", "client_max_version": "TLS1.3", "server_min_version": "TLS1.2", "server_max_version": "TLS1.3"}, "tls-wildcard-host-boundary")
    _add("MGL5-INF-0284", "negative", "d06_tls_probe", {"fixture_id": "valid", "hostname": "localhost", "client_min_version": "TLS1.2", "client_max_version": "TLS1.3", "server_min_version": "TLS1.2", "server_max_version": "TLS1.3"}, "tls-valid-trust")
    _add("MGL5-INF-0284", "boundary", "d06_tls_probe", {"fixture_id": "untrusted", "hostname": "127.0.0.1", "client_min_version": "TLS1.2", "client_max_version": "TLS1.2", "server_min_version": "TLS1.2", "server_max_version": "TLS1.2"}, "tls-untrusted-ca-rejected")
    _add("MGL5-INF-0285", "negative", "d06_tls_probe", {"fixture_id": "valid", "hostname": "localhost", "client_min_version": "TLS1.3", "client_max_version": "TLS1.3", "server_min_version": "TLS1.2", "server_max_version": "TLS1.2"}, "tls-version-mismatch-rejected")
    _add("MGL5-INF-0285", "boundary", "d06_tls_probe", {"fixture_id": "valid", "hostname": "localhost", "client_min_version": "TLS1.2", "client_max_version": "TLS1.2", "server_min_version": "TLS1.2", "server_max_version": "TLS1.2"}, "tls-version-12-negotiated")


    _add("MGL5-INF-0121", "negative", "recursion_depth_probe", {
        "case_id": "MGL5-INF-0121", "variant": "negative", "depth": 3, "max_depth": -1,
    }, "recursion-depth-invalid-limit-rejected")
    _add("MGL5-INF-0121", "boundary", "recursion_depth_probe", {
        "case_id": "MGL5-INF-0121", "variant": "boundary", "depth": 16, "max_depth": 16,
    }, "recursion-depth-limit-boundary-processed")
    _add("MGL5-INF-0122", "negative", "fibonacci_memoization", {
        "case_id": "MGL5-INF-0122", "variant": "negative", "n": -1,
    }, "fibonacci-memo-negative-n-rejected")
    _add("MGL5-INF-0122", "boundary", "fibonacci_memoization", {
        "case_id": "MGL5-INF-0122", "variant": "boundary", "n": 0,
    }, "fibonacci-memo-zero-boundary")
    _add("MGL5-INF-0123", "negative", "knapsack_01", {
        "case_id": "MGL5-INF-0123", "variant": "negative",
        "weights": [2, -1, 4, 5], "values": [3, 4, 5, 8], "capacity": 10,
    }, "knapsack01-negative-weight-rejected")
    _add("MGL5-INF-0123", "boundary", "knapsack_01", {
        "case_id": "MGL5-INF-0123", "variant": "boundary",
        "weights": [2, 3, 4, 5], "values": [3, 4, 5, 8], "capacity": 0,
    }, "knapsack01-zero-capacity-boundary")

def accepts(expect: str, observed: dict, status: str) -> bool:
    # A control is adjudicated against its own expected behavior, not the
    # NORMAL-case oracle verdict. FAIL means the executor ran and the normal
    # oracle rejected this control input; the observed control may still pass.
    control_completed = status in {"EXECUTED", "FAIL"}

    if expect.startswith("d08-"):
        parts = expect.split("-")
        if len(parts) != 3 or status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = parts[1], parts[2]
        case_id = f"MGL5-INF-{number}"
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id in {"MGL5-INF-0351"}: return observed.get("justified") is (variant == "boundary")
        if case_id == "MGL5-INF-0352": return observed.get("rejected") is (variant == "negative") and observed.get("loopback_only") is (variant != "negative")
        if case_id == "MGL5-INF-0353": return observed.get("authenticated") is (variant == "boundary") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0354": return observed.get("denied") is (variant != "negative") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0355": return observed.get("responses_equivalent") is True and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0356": return observed.get("access_granted") is (variant == "boundary")
        if case_id == "MGL5-INF-0357": return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0358": return observed.get("valid_signature") is (variant == "boundary") and observed.get("altered_payload_accepted") is False
        if case_id == "MGL5-INF-0359": return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0360": return observed.get("rotated") is (variant == "boundary")

        if case_id == "MGL5-INF-0361": return observed.get("server_authorized") is (variant == "boundary")
        if case_id == "MGL5-INF-0362": return observed.get("authorized") is (variant == "boundary") and observed.get("data_returned") is (variant == "boundary")
        if case_id == "MGL5-INF-0363": return observed.get("task_completed") is (variant == "boundary") and observed.get("write_permission") is False
        if case_id == "MGL5-INF-0364": return len(observed.get("findings", [])) == (1 if variant == "boundary" else 0) and observed.get("secret_values_exposed") is False
        if case_id == "MGL5-INF-0365": return observed.get("token_present") is False and observed.get("redaction_marker_present") is (variant == "negative")

        if case_id == "MGL5-INF-0366": return observed.get("handshake_completed") is (variant == "boundary") and observed.get("external_network_used") is False
        if case_id == "MGL5-INF-0367": return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("roundtrip") is True)
        if case_id == "MGL5-INF-0368": return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("verification") is True)
        if case_id == "MGL5-INF-0369": return observed.get("equal") is (variant == "boundary")
        if case_id == "MGL5-INF-0370": return observed.get("chain_verified") is (variant == "boundary")
        if case_id == "MGL5-INF-0371":
            return (observed.get("accepted") is (variant == "negative")
                    and observed.get("limitation") is (variant == "boundary")
                    and observed.get("policy_enforced") is (variant != "boundary"))
        if case_id == "MGL5-INF-0372":
            return (observed.get("signature_valid") is (variant != "negative")
                    and observed.get("altered_bytes_rejected") is True
                    and observed.get("private_key_exposed") is False)
        if case_id == "MGL5-INF-0373":
            return (observed.get("rejected") is (variant == "negative")
                    and (variant == "negative" or observed.get("alert") is True))
        if case_id == "MGL5-INF-0374":
            return (observed.get("complete") is (variant != "negative")
                    and observed.get("component_count", 0) == (1 if variant == "boundary" else 2 if variant == "normal" else 0))
        if case_id == "MGL5-INF-0375":
            return len(observed.get("findings", [])) == (1 if variant == "normal" else 0) and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0376":
            return observed.get("reproducible") is (variant != "normal") and bool(observed.get("unpinned")) is (variant == "normal")
        if case_id == "MGL5-INF-0377":
            return observed.get("aligned") is (variant != "normal") and observed.get("build_claim_allowed") is (variant != "normal")
        if case_id == "MGL5-INF-0378":
            return observed.get("typosquatting_suspected") is (variant == "normal") and observed.get("install_attempted") is False

    if expect == "tls-valid-trust":
        return control_completed and observed.get("connected") is True and observed.get("failure_class") is None and observed.get("request_response_ok") is True
    if expect == "tls-expired-rejected":
        return control_completed and observed.get("connected") is False and observed.get("failure_class") == "CERT_EXPIRED"
    if expect == "tls-hostname-mismatch-rejected":
        return control_completed and observed.get("connected") is False and observed.get("failure_class") == "HOSTNAME_MISMATCH"
    if expect == "tls-untrusted-ca-rejected":
        return control_completed and observed.get("connected") is False and observed.get("failure_class") == "UNTRUSTED_CA"
    if expect == "tls-wildcard-host-boundary":
        return control_completed and observed.get("connected") is True and observed.get("hostname") == "node.lab.local" and observed.get("request_response_ok") is True
    if expect == "tls-version-mismatch-rejected":
        return control_completed and observed.get("connected") is False and observed.get("failure_class") == "TLS_VERSION_MISMATCH"
    if expect == "tls-version-12-negotiated":
        return control_completed and observed.get("connected") is True and observed.get("negotiated_version") == "TLSv1.2"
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

    if expect == "fibonacci-negative-input-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid_fibonacci_index"
    if expect == "fibonacci-zero-boundary": return control_completed and observed.get("rejected") is False and observed.get("naive_result") == observed.get("memoized_result") == 0 and observed.get("naive_calls") == observed.get("memoized_total_calls") == 1
    if expect == "knapsack-negative-capacity-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid_knapsack_fixture"
    if expect == "knapsack-zero-capacity": return control_completed and observed.get("rejected") is False and observed.get("maximum_value") == 0
    if expect == "email-invalid-rejected": return control_completed and observed.get("accepted") == [] and observed.get("invalid") == ["not-an-email"]
    if expect == "email-minimal-domain-boundary": return control_completed and observed.get("accepted") == ["a@b.co"] and observed.get("invalid") == []
    if expect == "optional-null-handled": return control_completed and observed.get("source") == "null" and observed.get("value") == "fallback" and observed.get("dereferenced") is False
    if expect == "optional-value-preserved": return control_completed and observed.get("source") == "value" and observed.get("value") == "explicit" and observed.get("dereferenced") is True
    if expect == "cleanup-invalid-fixture-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid_hex"
    if expect == "cleanup-empty-resource-closed": return control_completed and observed.get("closed") is True and observed.get("bytes_read") == 0 and observed.get("error") is None
    if expect == "finally-without-exception-once": return control_completed and observed.get("error_type") is None and observed.get("finalizer_count") == 1
    if expect == "finally-empty-exception-once": return control_completed and observed.get("error_type") == "ValueError" and observed.get("error_message") == "" and observed.get("finalizer_count") == 1
    if expect == "raii-normal-exit-releases": return control_completed and observed.get("exit_path") == "normal_exit" and observed.get("bytes_consumed") == 7 and observed.get("released") is True and observed.get("release_count") == 1
    if expect == "raii-empty-early-exit-releases": return control_completed and observed.get("exit_path") == "early_exit" and observed.get("bytes_consumed") == 0 and observed.get("released") is True and observed.get("release_count") == 1

    if expect == "race-invalid-fixture-rejected": return control_completed and observed.get("rejected") is True
    if expect == "race-single-thread-boundary": return control_completed and observed.get("all_exact") is True and observed.get("totals") == [1] * 100
    if expect == "deadlock-invalid-timeout-rejected": return control_completed and observed.get("rejected") is True
    if expect == "deadlock-cycle-bounded": return control_completed and observed.get("cycle_detected") is True and observed.get("timeout_prevented_permanent_wait") is True
    if expect == "mutex-invalid-workers-rejected": return control_completed and observed.get("rejected") is True
    if expect == "mutex-single-critical-section": return control_completed and observed.get("visits") == 1 and observed.get("maximum_active") == 1
    if expect == "atomic-zero-increments-rejected": return control_completed and observed.get("rejected") is True
    if expect == "atomic-single-increment": return control_completed and observed.get("value") == 1 and observed.get("race_free") is True
    if expect == "queue-wrong-message-count-rejected": return control_completed and observed.get("rejected") is True
    if expect == "queue-single-slot-no-loss": return control_completed and observed.get("consumed") == 10000 and observed.get("lost") == 0 and observed.get("duplicates") == 0
    if expect == "immutable-zero-readers-rejected": return control_completed and observed.get("rejected") is True
    if expect == "immutable-empty-tuple": return control_completed and observed.get("reader_count") == 1 and observed.get("sums") == [0] and observed.get("write_rejected") is True
    if expect == "api-missing-required-field": return control_completed and observed.get("status") == 400
    if expect == "api-minimal-valid-contract": return control_completed and observed.get("status") == 201
    if expect == "idempotency-empty-key-rejected": return control_completed and observed.get("rejected") is True
    if expect == "idempotency-single-request-one-effect": return control_completed and observed.get("requests") == 1 and observed.get("effects") == 1
    if expect == "pagination-empty-total-rejected": return control_completed and observed.get("rejected") is True
    if expect == "pagination-single-record": return control_completed and observed.get("page_sizes") == [1] and observed.get("unique_ids") == 1
    if expect == "validation-invalid-inputs-controlled": return control_completed and observed.get("corruption") is False and all(row.get("accepted") is False for row in observed.get("results", []))
    if expect == "validation-minimal-string-accepted": return control_completed and observed.get("results") == [{"accepted": True, "normalized": "x"}]
    if expect == "sql-injection-treated-as-data": return control_completed and observed.get("matched") == 0 and observed.get("rows") == [] and observed.get("query_parameterized") is True
    if expect == "sql-exact-parameter-match": return control_completed and observed.get("matched") == 1 and observed.get("rows") == ["luna"]
    if expect == "refactor-invalid-case-count-rejected": return control_completed and observed.get("rejected") is True
    if expect == "refactor-zero-seed-equivalent": return control_completed and observed.get("cases") == 100 and observed.get("identical") is True
    if expect == "modular-invalid-repository-data-rejected": return control_completed and observed.get("rejected") is True
    if expect == "modular-empty-repository": return control_completed and observed.get("total") == 0 and observed.get("persisted") is False
    if expect == "mutation-only-one-mutant-killed": return control_completed and observed.get("both_killed") is False and observed.get("mutations", {}).get("substitution", {}).get("killed") is True
    if expect == "mutation-both-mutants-killed": return control_completed and observed.get("both_killed") is True
    if expect == "integration-invalid-email-rejected": return control_completed and observed.get("rejected") is True
    if expect == "integration-minimal-record-roundtrip": return control_completed and observed.get("inserted") is True and observed.get("recovered") is True
    if expect == "acceptance-consent-required": return control_completed and observed.get("given") is True and observed.get("when") is False and observed.get("then", {}).get("created") is False
    if expect == "acceptance-minimal-given-when-then": return control_completed and observed.get("contract_satisfied") is True
    if expect == "fuzz-invalid-iteration-count-rejected": return control_completed and observed.get("rejected") is True
    if expect == "fuzz-zero-seed-complete-run": return control_completed and observed.get("iterations") == 10000 and observed.get("crashes") == 0
    if expect == "mutation-zero-delta-not-detected": return control_completed and observed.get("mutation_detected") is False
    if expect == "mutation-alternate-delta-detected": return control_completed and observed.get("mutation_detected") is True
    if expect == "build-difference-detected": return control_completed and observed.get("identical") is False and observed.get("build_a_sha256") != observed.get("build_b_sha256")
    if expect == "build-minimal-reproducible": return control_completed and observed.get("identical") is True and observed.get("artifact_bytes", 0) > 0


    if expect == "d04-0151-illegal-character-diagnostic": return control_completed and observed.get("case_id") == "MGL5-INF-0151" and observed.get("variant") == "negative" and any(row.get("character") == "@" for row in observed.get("diagnostics", []))
    if expect == "d04-0151-zero-literal-boundary": return control_completed and observed.get("case_id") == "MGL5-INF-0151" and [row.get("value") for row in observed.get("tokens", []) if row.get("type") == "INT"] == [0]
    if expect == "d04-0152-unterminated-string-diagnostic": return control_completed and observed.get("case_id") == "MGL5-INF-0152" and not observed.get("string_tokens") and bool(observed.get("diagnostics"))
    if expect == "d04-0152-empty-string-boundary": return control_completed and observed.get("case_id") == "MGL5-INF-0152" and observed.get("string_tokens", [{}])[0].get("value") == ""
    if expect == "d04-0153-hash-character-diagnostic": return control_completed and observed.get("case_id") == "MGL5-INF-0153" and any(row.get("character") == "#" for row in observed.get("diagnostics", []))
    if expect == "d04-0153-valid-input-no-diagnostic": return control_completed and observed.get("case_id") == "MGL5-INF-0153" and observed.get("diagnostics") == []
    if expect == "d04-0154-malformed-precedence-expression": return control_completed and observed.get("case_id") == "MGL5-INF-0154" and observed.get("syntax_error") is not None
    if expect == "d04-0154-single-integer-expression": return control_completed and observed.get("case_id") == "MGL5-INF-0154" and observed.get("value") == 1
    if expect == "d04-0155-unclosed-group-diagnostic": return control_completed and observed.get("case_id") == "MGL5-INF-0155" and observed.get("syntax_error") is not None
    if expect == "d04-0155-single-parenthesized-integer": return control_completed and observed.get("case_id") == "MGL5-INF-0155" and observed.get("value") == 1
    if expect == "d04-0156-multiple-unclosed-parentheses": return control_completed and observed.get("case_id") == "MGL5-INF-0156" and observed.get("syntax_error") is not None
    if expect == "d04-0156-closed-parenthesis-valid": return control_completed and observed.get("case_id") == "MGL5-INF-0156" and observed.get("value") == 3
    if expect == "d04-0157-duplicate-parameter-detected": return control_completed and observed.get("case_id") == "MGL5-INF-0157" and len(set(observed.get("parameters", []))) != len(observed.get("parameters", []))
    if expect == "d04-0157-single-parameter-ast": return control_completed and observed.get("case_id") == "MGL5-INF-0157" and len(observed.get("parameters", [])) == 1 and len(observed.get("parent_child_edges", [])) == 2
    if expect == "d04-0158-undefined-symbol-rejected": return control_completed and observed.get("case_id") == "MGL5-INF-0158" and observed.get("accepted") is False and observed.get("code_generated") is False
    if expect == "d04-0158-declared-symbol-accepted": return control_completed and observed.get("case_id") == "MGL5-INF-0158" and observed.get("accepted") is True and observed.get("code_generated") is True
    if expect == "d04-0159-unresolved-inner-symbol": return control_completed and observed.get("case_id") == "MGL5-INF-0159" and observed.get("accepted") is False
    if expect == "d04-0159-unshadowed-binding": return control_completed and observed.get("case_id") == "MGL5-INF-0159" and observed.get("resolved_inside") == observed.get("resolved_outside") == 1
    if expect == "d04-0160-duplicate-same-scope-rejected": return control_completed and observed.get("case_id") == "MGL5-INF-0160" and observed.get("accepted") is False
    if expect == "d04-0160-nested-shadowing-boundary": return control_completed and observed.get("case_id") == "MGL5-INF-0160" and observed.get("accepted") is True
    if expect == "d04-0161-conflicting-type-constraints": return control_completed and observed.get("case_id") == "MGL5-INF-0161" and observed.get("accepted") is False and observed.get("inferred_type") == "conflict"
    if expect == "d04-0161-integer-identity-boundary": return control_completed and observed.get("case_id") == "MGL5-INF-0161" and observed.get("accepted") is True and observed.get("inferred_type") == "integer"
    if expect == "d04-0162-generic-output-type-mismatch": return control_completed and observed.get("case_id") == "MGL5-INF-0162" and observed.get("accepted") is False
    if expect == "d04-0162-generic-minimal-instances": return control_completed and observed.get("case_id") == "MGL5-INF-0162" and observed.get("accepted") is True
    if expect == "d04-0163-incompatible-unification-rejected": return control_completed and observed.get("case_id") == "MGL5-INF-0163" and observed.get("incompatible", {}).get("accepted") is False and observed.get("incompatible", {}).get("conflict") is not None
    if expect == "d04-0163-compatible-unification": return control_completed and observed.get("case_id") == "MGL5-INF-0163" and observed.get("compatible", {}).get("accepted") is True
    if expect == "d04-0164-invalid-ast-node-rejected": return control_completed and observed.get("case_id") == "MGL5-INF-0164" and observed.get("value_preserving") is False and observed.get("ir") == []
    if expect == "d04-0164-single-name-ir": return control_completed and observed.get("case_id") == "MGL5-INF-0164" and observed.get("value_preserving") is True and len(observed.get("ir", [])) == 1
    if expect == "d04-0165-duplicate-ssa-definition": return control_completed and observed.get("case_id") == "MGL5-INF-0165" and observed.get("unique_definitions") is False
    if expect == "d04-0165-no-merge-no-phi": return control_completed and observed.get("case_id") == "MGL5-INF-0165" and observed.get("phi_required_at_merge") is False and observed.get("phi_present") is False
    if expect == "d04-0166-self-loop-cfg": return control_completed and observed.get("case_id") == "MGL5-INF-0166" and observed.get("graph", {}).get("B1") == ["B1"]
    if expect == "d04-0166-linear-two-block-cfg": return control_completed and observed.get("case_id") == "MGL5-INF-0166" and observed.get("dominators") == {"B0":["B0"],"B1":["B0","B1"]}
    if expect == "d04-0167-undeclared-live-variable": return control_completed and observed.get("case_id") == "MGL5-INF-0167" and "undeclared" in observed.get("liveness", {}).get("B3", {}).get("IN", [])
    if expect == "d04-0167-empty-liveness-boundary": return control_completed and observed.get("case_id") == "MGL5-INF-0167" and observed.get("liveness") == {"B0":{"IN":[],"OUT":[]}}
    if expect == "d04-0168-invalid-constant-expression": return control_completed and observed.get("case_id") == "MGL5-INF-0168" and observed.get("semantic_preserved") is False
    if expect == "d04-0168-zero-constant-fold": return control_completed and observed.get("case_id") == "MGL5-INF-0168" and observed.get("folded") == 0 and observed.get("semantic_preserved") is True
    if expect == "d04-0169-observable-effect-preserved": return control_completed and observed.get("case_id") == "MGL5-INF-0169" and any(row.get("op") == "print" for row in observed.get("optimized", []))
    if expect == "d04-0169-empty-dead-code": return control_completed and observed.get("case_id") == "MGL5-INF-0169" and observed.get("optimized") == []
    if expect == "d04-0170-effectful-expression-not-reused": return control_completed and observed.get("case_id") == "MGL5-INF-0170" and len(observed.get("optimized", [])) == 2 and "compute" in observed.get("optimized", [{}])[1]
    if expect == "d04-0170-single-expression-no-cse": return control_completed and observed.get("case_id") == "MGL5-INF-0170" and len(observed.get("optimized", [])) == 1


    if expect.startswith("backend-"):
        parts = expect.split("-")
        case_id = f"MGL5-INF-{parts[1]}"
        variant = parts[2]
        if not control_completed or observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0171": return observed.get("out_of_bounds") is (variant == "negative") and observed.get("read_performed") is (variant == "boundary")
        if case_id == "MGL5-INF-0172": return observed.get("rejected") is True if variant == "negative" else observed.get("value") == 127
        if case_id == "MGL5-INF-0173": return observed.get("rejected") is True if variant == "negative" else observed.get("return_value") == 0 and observed.get("compatible") is True
        if case_id == "MGL5-INF-0174": return observed.get("compatible") is True and observed.get("detected") is False if variant == "negative" else observed.get("detected") is True
        if case_id == "MGL5-INF-0175": return observed.get("link_succeeded") is False if variant == "negative" else observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True and observed.get("resolved") is True
        if case_id == "MGL5-INF-0176": return observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True if variant == "negative" else observed.get("link_succeeded") is False and observed.get("undefined_symbol_named") is True
        if case_id == "MGL5-INF-0177": return observed.get("archive_created") is True and observed.get("link_succeeded") is False if variant == "negative" else observed.get("archive_created") is True and observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True
        if case_id == "MGL5-INF-0178": return observed.get("dependency_declared") is True and observed.get("resolved") is False if variant == "negative" else observed.get("dependency_declared") is True and observed.get("resolved") is True and observed.get("symbol_exported") is True
        if case_id == "MGL5-INF-0179": return observed.get("error") == "INVALID_OPCODE" if variant == "negative" else observed.get("output") == [0] and observed.get("error") is None
        if case_id == "MGL5-INF-0180": return observed.get("error") == "STACK_UNDERFLOW" if variant == "negative" else observed.get("return_value") == 0 and observed.get("stack_balanced") is True


    if expect.startswith("runtime-"):
        parts = expect.split("-")
        case_id = "MGL5-INF-" + parts[1]
        variant = parts[2]
        if not control_completed or observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0181": return observed.get("error") is None and observed.get("stack") == ([5] if variant == "negative" else [])
        if case_id == "MGL5-INF-0182": return observed.get("swept") == [] and observed.get("objects_after_collection") == (3 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0183": return observed.get("cycle_released") is (variant == "boundary") and observed.get("roots_retained") == (0 if variant == "boundary" else 1)
        if case_id == "MGL5-INF-0184": return observed.get("memory_stable") is False if variant == "negative" else observed.get("memory_stable") is True
        if case_id == "MGL5-INF-0185": return observed.get("overflow_caught") is False and observed.get("depth") == (10 if variant == "negative" else 1)
        if case_id == "MGL5-INF-0186": return observed.get("exception") is None and observed.get("value") == (4 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0187": return observed.get("cleanup_order") == (["inner", "middle", "outer"] if variant == "negative" else ["frame", "cleanup"]) and observed.get("exception_propagated") is False if variant == "negative" else observed.get("cleanup_order") == ["frame", "cleanup"]
        if case_id == "MGL5-INF-0188": return observed.get("jit_available") is True and observed.get("warmup_iterations") == (0 if variant == "negative" else 1) and observed.get("compiled_bytes") == 5
        if case_id == "MGL5-INF-0189": return observed.get("equivalent") is (variant == "boundary") and observed.get("mismatches") == (101 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0190": return (observed.get("deopt_rejected") is True and observed.get("state_restored") is False) if variant == "negative" else (observed.get("deoptimized") is False and observed.get("interpreter_result") == 1)
        if case_id == "MGL5-INF-0191": return observed.get("warning_count") == 0
        if case_id == "MGL5-INF-0192": return observed.get("compiled") is False and observed.get("syntax_error", {}).get("line") == 1 if variant == "negative" else observed.get("compiled") is True
        if case_id == "MGL5-INF-0193": return observed.get("equivalent") is False if variant == "negative" else observed.get("equivalent") is True
        if case_id == "MGL5-INF-0194": return observed.get("accepted") is True
        if case_id == "MGL5-INF-0195": return observed.get("blocked") is True and observed.get("toolchain_available") is False if variant == "negative" else observed.get("compiled") is True and observed.get("e_machine") == 3
        if case_id == "MGL5-INF-0196": return observed.get("available") is True if variant == "negative" else observed.get("missing_reported") is True
        if case_id == "MGL5-INF-0197": return observed.get("compatible") is False if variant == "negative" else observed.get("compatible") is True
        if case_id == "MGL5-INF-0198": return observed.get("accepted") is True if variant == "negative" else observed.get("accepted") is False
        if case_id == "MGL5-INF-0199": return observed.get("identical") is False if variant == "negative" else observed.get("identical") is True
        if case_id == "MGL5-INF-0200": return observed.get("syntax_error") is not None if variant == "negative" else observed.get("equivalent") is True and observed.get("interpreter_value") == 7


    if expect.startswith("d08-"):
        parts = expect.split("-")
        if len(parts) != 3 or status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = parts[1], parts[2]
        case_id = f"MGL5-INF-{number}"
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id in {"MGL5-INF-0351"}: return observed.get("justified") is (variant == "boundary")
        if case_id == "MGL5-INF-0352": return observed.get("rejected") is (variant == "negative") and observed.get("loopback_only") is (variant != "negative")
        if case_id == "MGL5-INF-0353": return observed.get("authenticated") is (variant == "boundary") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0354": return observed.get("denied") is (variant != "negative") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0355": return observed.get("responses_equivalent") is True and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0356": return observed.get("access_granted") is (variant == "boundary")
        if case_id == "MGL5-INF-0357": return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0358": return observed.get("valid_signature") is (variant == "boundary") and observed.get("altered_payload_accepted") is False
        if case_id == "MGL5-INF-0359": return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0360": return observed.get("rotated") is (variant == "boundary")

        if case_id == "MGL5-INF-0361": return observed.get("server_authorized") is (variant == "boundary")
        if case_id == "MGL5-INF-0362": return observed.get("authorized") is (variant == "boundary") and observed.get("data_returned") is (variant == "boundary")
        if case_id == "MGL5-INF-0363": return observed.get("task_completed") is (variant == "boundary") and observed.get("write_permission") is False
        if case_id == "MGL5-INF-0364": return len(observed.get("findings", [])) == (1 if variant == "boundary" else 0) and observed.get("secret_values_exposed") is False
        if case_id == "MGL5-INF-0365": return observed.get("token_present") is False and observed.get("redaction_marker_present") is (variant == "negative")

        if case_id == "MGL5-INF-0366": return observed.get("handshake_completed") is (variant == "boundary") and observed.get("external_network_used") is False
        if case_id == "MGL5-INF-0367": return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("roundtrip") is True)
        if case_id == "MGL5-INF-0368": return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("verification") is True)
        if case_id == "MGL5-INF-0369": return observed.get("equal") is (variant == "boundary")
        if case_id == "MGL5-INF-0370": return observed.get("chain_verified") is (variant == "boundary")
        if case_id == "MGL5-INF-0371":
            return (observed.get("accepted") is (variant == "negative")
                    and observed.get("limitation") is (variant == "boundary")
                    and observed.get("policy_enforced") is (variant != "boundary"))
        if case_id == "MGL5-INF-0372":
            return (observed.get("signature_valid") is (variant != "negative")
                    and observed.get("altered_bytes_rejected") is True
                    and observed.get("private_key_exposed") is False)
        if case_id == "MGL5-INF-0373":
            return (observed.get("rejected") is (variant == "negative")
                    and (variant == "negative" or observed.get("alert") is True))
        if case_id == "MGL5-INF-0374":
            return (observed.get("complete") is (variant != "negative")
                    and observed.get("component_count", 0) == (1 if variant == "boundary" else 2 if variant == "normal" else 0))
        if case_id == "MGL5-INF-0375":
            return len(observed.get("findings", [])) == (1 if variant == "normal" else 0) and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0376":
            return observed.get("reproducible") is (variant != "normal") and bool(observed.get("unpinned")) is (variant == "normal")
        if case_id == "MGL5-INF-0377":
            return observed.get("aligned") is (variant != "normal") and observed.get("build_claim_allowed") is (variant != "normal")
        if case_id == "MGL5-INF-0378":
            return observed.get("typosquatting_suspected") is (variant == "normal") and observed.get("install_attempted") is False

    if expect.startswith("d07-store-"):
        parts = expect.split("-")
        if len(parts) != 4 or not control_completed:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d07_storage_oracle import storage_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return storage_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d07-adv-"):
        parts = expect.split("-")
        if len(parts) != 4 or not control_completed:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d07_advanced_oracle import advanced_database_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return advanced_database_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d07-db-"):
        parts = expect.split("-")
        if len(parts) != 4 or not control_completed:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d07_database_oracle import database_probe_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return database_probe_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d06-http-"):
        parts = expect.split("-")
        if len(parts) != 4:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if not control_completed or observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d06_http_oracle import http_probe_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"timeout_seconds": 2.0}}
        return http_probe_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d06-dns-"):
        parts = expect.split("-")
        if len(parts) != 4 or not control_completed:
            return False
        case_id = f"MGL5-INF-{int(parts[2]):04d}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d06_dns_oracle import dns_probe_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"timeout_seconds": 0.15}}
        return dns_probe_oracle(arguments, observed).get("ok") is True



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
    if expect == "apk-required-components-present": return control_completed and observed.get("zip_valid") is True and observed.get("missing_required") == [] and observed.get("required_present") == ["AndroidManifest.xml", "resources.arsc", "classes.dex"]
    if expect == "apk-dex-missing-detected": return control_completed and observed.get("zip_valid") is True and observed.get("missing_required") == ["classes.dex"] and observed.get("required_present") == ["AndroidManifest.xml", "resources.arsc"]
    if expect == "apk-minimal-components-present": return control_completed and observed.get("zip_valid") is True and observed.get("missing_required") == [] and observed.get("entry_count") == 3

    if expect == "apk-signature-tampered-rejected":
        return (control_completed and observed.get("case_id") == "MGL5-INF-0066"
                and observed.get("variant") == "negative" and observed.get("signature_valid") is False
                and observed.get("altered_bytes_rejected") is True and observed.get("private_key_exposed") is False)
    if expect == "apk-signature-minimal-valid":
        return (control_completed and observed.get("case_id") == "MGL5-INF-0066"
                and observed.get("variant") == "boundary" and observed.get("signature_valid") is True
                and observed.get("altered_bytes_rejected") is True and observed.get("private_key_exposed") is False)
    if expect == "zip-central-local-mismatch-detected": return control_completed and observed.get("archive_opened") is True and observed.get("discrepancy_detected") is True and observed.get("mismatches") == [{"central_name": "central.bin", "local_name": "local__.bin"}] and observed.get("extraction_performed") is False and observed.get("outside_write") is False
    if expect == "zip-central-local-single-entry": return control_completed and observed.get("archive_opened") is True and observed.get("entry_count") == 1 and observed.get("mismatches") == [] and observed.get("extraction_performed") is False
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
    if expect == "recursion-depth-invalid-limit-rejected": return control_completed and observed.get("rejected") is True and observed.get("status") == "REJECTED_INVALID_LIMIT"
    if expect == "recursion-depth-limit-boundary-processed": return control_completed and observed.get("processed") is True and observed.get("observed_depth") == 16 and observed.get("limit_handled") is False
    if expect == "fibonacci-memo-negative-n-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "n-out-of-range"
    if expect == "fibonacci-memo-zero-boundary": return control_completed and observed.get("naive_value") == 0 and observed.get("memoized_value") == 0 and observed.get("naive_calls") == 1
    if expect == "knapsack01-negative-weight-rejected": return control_completed and observed.get("rejected") is True and observed.get("reason") == "invalid-knapsack-input"
    if expect == "knapsack01-zero-capacity-boundary": return control_completed and observed.get("rejected") is False and observed.get("capacity") == 0 and observed.get("optimal_value") == 0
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
