"""Independent ZIP local/central comparison oracle for INF-0069."""
from __future__ import annotations

import hashlib
import io
import struct
import zipfile


def independent_oracle(arguments: dict, observed: dict) -> dict:
    raw_buffer = io.BytesIO()
    with zipfile.ZipFile(raw_buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for row in arguments["entries"]:
            info = zipfile.ZipInfo(row["name"], (2020, 1, 1, 0, 0, 0))
            archive.writestr(info, bytes.fromhex(row["data_hex"]))
    raw = bytearray(raw_buffer.getvalue())
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        central_entries = archive.infolist()
        for row, info in zip(arguments["entries"], central_entries):
            local_override = row.get("local_name_override")
            if local_override is not None:
                name_bytes = info.filename.encode("utf-8")
                replacement = local_override.encode("utf-8")
                if len(name_bytes) != len(replacement):
                    return {"ok": False, "reason": "fixture-override-length-invalid", "method": "independent raw-header parse"}
                raw[info.header_offset + 30:info.header_offset + 30 + len(replacement)] = replacement
    discrepancies = []
    invalid_headers = []
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for info in archive.infolist():
            offset = info.header_offset
            header = bytes(raw[offset:offset + 30])
            if len(header) < 30 or struct.unpack_from("<I", header)[0] != 0x04034B50:
                invalid_headers.append(info.filename)
                continue
            filename_length = struct.unpack_from("<H", header, 26)[0]
            local_name = bytes(raw[offset + 30:offset + 30 + filename_length]).decode("utf-8", errors="replace")
            if local_name != info.filename:
                discrepancies.append({"central_name": info.filename, "local_name": local_name})
    expected_sha = hashlib.sha256(raw).hexdigest()
    ok = (observed.get("archive_opened") is True and observed.get("entry_count") == len(central_entries) and observed.get("mismatches") == discrepancies and observed.get("discrepancy_detected") is bool(discrepancies or invalid_headers) and observed.get("invalid_local_headers") == invalid_headers and observed.get("extraction_performed") is False and observed.get("outside_write") is False and observed.get("archive_sha256") == expected_sha)
    return {"ok": ok, "expected_mismatches": discrepancies, "invalid_local_headers": invalid_headers, "archive_sha256": expected_sha, "method": "independent raw local-header/central-directory comparison; no extraction"}
