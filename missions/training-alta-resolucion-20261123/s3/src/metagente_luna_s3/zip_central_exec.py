"""Inspect ZIP local headers against central-directory metadata without extraction."""
from __future__ import annotations

import hashlib
import io
import struct
import zipfile


def inspect_archive(entries: list[dict]) -> dict:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for entry in entries:
            info = zipfile.ZipInfo(entry["name"], (2020, 1, 1, 0, 0, 0))
            archive.writestr(info, bytes.fromhex(entry["data_hex"]))
    raw = bytearray(buffer.getvalue())
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        central = list(archive.infolist())
        for entry, info in zip(entries, central):
            override = entry.get("local_name_override")
            if override is None:
                continue
            original = info.filename.encode("utf-8")
            replacement = override.encode("utf-8")
            if len(original) != len(replacement):
                return {"archive_opened": True, "entry_count": len(central), "mismatches": [], "discrepancy_detected": False, "extraction_performed": False, "outside_write": False, "rejected": True, "reason": "override_name_length_mismatch", "archive_sha256": hashlib.sha256(raw).hexdigest()}
            raw[info.header_offset + 30:info.header_offset + 30 + len(replacement)] = replacement
    rows = []
    invalid_local_headers = []
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for info in archive.infolist():
            offset = info.header_offset
            header = raw[offset:offset + 30]
            if len(header) != 30 or struct.unpack_from("<I", header)[0] != 0x04034B50:
                invalid_local_headers.append(info.filename)
                continue
            name_len = struct.unpack_from("<H", header, 26)[0]
            local_bytes = raw[offset + 30:offset + 30 + name_len]
            local_name = local_bytes.decode("utf-8", errors="replace")
            rows.append({"central_name": info.filename, "local_name": local_name, "mismatch": local_name != info.filename})
    mismatches = [{"central_name": row["central_name"], "local_name": row["local_name"]} for row in rows if row["mismatch"]]
    crc_ok = None
    if not mismatches and not invalid_local_headers:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            try:
                crc_ok = archive.testzip() is None
            except (zipfile.BadZipFile, OSError):
                crc_ok = False
    return {"archive_opened": True, "entry_count": len(rows), "entries": rows, "mismatches": mismatches, "discrepancy_detected": bool(mismatches or invalid_local_headers), "invalid_local_headers": invalid_local_headers, "crc_ok": crc_ok, "extraction_performed": False, "outside_write": False, "archive_sha256": hashlib.sha256(raw).hexdigest()}
