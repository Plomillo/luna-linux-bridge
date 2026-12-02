"""Test-fixture APK signature verification for source case MGL5-INF-0066.

This probe uses a fixture-only HMAC-SHA256 envelope. It is NOT Android APK
Signature Scheme v1/v2/v3/v4 verification and must not be used for real APKs.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import zipfile

_TEST_KEY = bytes.fromhex("c05a11f066d20b7e4a9308b5d3f0e2a1")
_SIG_MEMBER = "META-INF/LUNA.TESTSIG"
_ALGORITHM = "HMAC-SHA256-TEST-FIXTURE"
_SCOPE = "TEST_FIXTURE_ONLY"


def _canonical(entries: list[dict]) -> bytes:
    out = bytearray(b"APKTESTSIG1\n")
    for row in sorted(entries, key=lambda item: item["name"]):
        if row["name"] == _SIG_MEMBER:
            continue
        out.extend(row["name"].encode("utf-8"))
        out.extend(b"\0")
        out.extend(bytes.fromhex(row["data_hex"]))
        out.extend(b"\n")
    return bytes(out)


def _fixture_signature(entries: list[dict]) -> bytes:
    return hmac.new(_TEST_KEY, _canonical(entries), hashlib.sha256).digest()


def _snapshot(entries: list[dict]) -> str:
    encoded = json.dumps(entries, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def apk_signature_verify(entries: list[dict], signature_mode: str = "valid") -> dict:
    if signature_mode not in {"valid", "invalid", "absent"}:
        return {"rejected": True, "reason": "signature_mode_invalid"}
    original_snapshot = _snapshot(entries)
    fixture_entries = [dict(row) for row in entries if row["name"] != _SIG_MEMBER]
    if len({row["name"] for row in fixture_entries}) != len(fixture_entries):
        return {"rejected": True, "reason": "duplicate_fixture_member"}
    signature = _fixture_signature(fixture_entries)
    if signature_mode == "invalid":
        signature = bytes([signature[0] ^ 1]) + signature[1:]
    if signature_mode != "absent":
        fixture_entries.append({
            "name": _SIG_MEMBER,
            "data_hex": json.dumps(
                {"algorithm": _ALGORITHM, "signature_hex": signature.hex()},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8").hex(),
        })

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for row in sorted(fixture_entries, key=lambda item: item["name"]):
            info = zipfile.ZipInfo(row["name"], (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, bytes.fromhex(row["data_hex"]))
    raw = buffer.getvalue()
    raw_after = buffer.getvalue()
    archive_sha256 = hashlib.sha256(raw).hexdigest()

    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                return {"rejected": True, "reason": "duplicate_archive_member", "archive_sha256": archive_sha256}
            if _SIG_MEMBER not in names:
                status = "ABSENT"
                signature_present = False
                signature_valid = False
                algorithm = None
            else:
                envelope = json.loads(archive.read(_SIG_MEMBER).decode("utf-8"))
                signature_bytes = bytes.fromhex(envelope["signature_hex"])
                signed_entries = [
                    {"name": info.filename, "data_hex": archive.read(info).hex()}
                    for info in infos if info.filename != _SIG_MEMBER
                ]
                expected = _fixture_signature(signed_entries)
                signature_present = True
                algorithm = envelope.get("algorithm")
                signature_valid = (
                    algorithm == _ALGORITHM
                    and len(signature_bytes) == hashlib.sha256().digest_size
                    and hmac.compare_digest(signature_bytes, expected)
                )
                status = "VALID" if signature_valid else "INVALID"
            return {
                "rejected": False,
                "signature_present": signature_present,
                "signature_valid": signature_valid,
                "status": status,
                "algorithm": algorithm,
                "member_count": len(names),
                "archive_sha256": archive_sha256,
                "archive_hex": raw.hex(),
                "archive_unchanged": raw_after == raw and hashlib.sha256(raw_after).hexdigest() == archive_sha256,
                "input_entries_sha256": original_snapshot,
                "input_entries_unchanged": _snapshot(entries) == original_snapshot,
                "verification_scope": _SCOPE,
            }
    except (zipfile.BadZipFile, OSError, ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
        return {"rejected": True, "reason": "signature_fixture_malformed", "archive_sha256": archive_sha256}
