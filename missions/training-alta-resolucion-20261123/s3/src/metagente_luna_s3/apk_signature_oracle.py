"""Independent fixture-signature oracle for INF-0066; no executor imports."""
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


def _oracle_message(members: list[tuple[str, bytes]]) -> bytes:
    result = bytearray(b"APKTESTSIG1\n")
    for name, content in sorted(members, key=lambda item: item[0]):
        result.extend(name.encode("utf-8"))
        result.extend(b"\0")
        result.extend(content)
        result.extend(b"\n")
    return bytes(result)


def _input_digest(entries: list[dict]) -> str:
    encoded = json.dumps(entries, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def apk_signature_oracle(arguments: dict, observed: dict) -> dict:
    mode = arguments.get("signature_mode")
    if mode not in {"valid", "invalid", "absent"}:
        return {"ok": False, "method": "independent ZIP member and HMAC recomputation; unknown mode rejected"}
    try:
        raw = bytes.fromhex(observed.get("archive_hex", ""))
        archive_hash = hashlib.sha256(raw).hexdigest()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            names = [item.filename for item in infos]
            if len(names) != len(set(names)):
                return {"ok": False, "method": "independent ZIP duplicate-name rejection"}
            members = [(item.filename, archive.read(item)) for item in infos]
            actual_unsigned = sorted((name, data) for name, data in members if name != _SIG_MEMBER)
            expected_unsigned = sorted(
                (row["name"], bytes.fromhex(row["data_hex"]))
                for row in arguments.get("entries", []) if row["name"] != _SIG_MEMBER
            )
            if actual_unsigned != expected_unsigned:
                return {"ok": False, "method": "independent ZIP content-to-input reconciliation"}
            present = _SIG_MEMBER in names
            if not present:
                actual_status, actual_valid, actual_algorithm = "ABSENT", False, None
            else:
                envelope_bytes = archive.read(_SIG_MEMBER)
                envelope = json.loads(envelope_bytes.decode("utf-8"))
                actual_algorithm = envelope.get("algorithm")
                signature = bytes.fromhex(envelope.get("signature_hex", ""))
                recomputed = hmac.new(_TEST_KEY, _oracle_message(actual_unsigned), hashlib.sha256).digest()
                actual_valid = (
                    actual_algorithm == _ALGORITHM
                    and len(signature) == hashlib.sha256().digest_size
                    and hmac.compare_digest(signature, recomputed)
                )
                actual_status = "VALID" if actual_valid else "INVALID"
        expected_status = {"valid": "VALID", "invalid": "INVALID", "absent": "ABSENT"}[mode]
        input_digest = _input_digest(arguments.get("entries", []))
        ok = (
            observed.get("rejected") is False
            and actual_status == expected_status
            and observed.get("signature_present") is present
            and observed.get("signature_valid") is actual_valid
            and observed.get("status") == actual_status
            and observed.get("algorithm") == actual_algorithm
            and observed.get("member_count") == len(names)
            and observed.get("archive_sha256") == archive_hash
            and observed.get("archive_unchanged") is True
            and observed.get("input_entries_sha256") == input_digest
            and observed.get("input_entries_unchanged") is True
            and observed.get("verification_scope") == _SCOPE
        )
        return {
            "ok": ok,
            "expected_status": expected_status,
            "observed_status": actual_status,
            "method": "independent ZIP central-member read, input reconciliation, canonical HMAC recomputation and raw-byte SHA-256",
        }
    except (zipfile.BadZipFile, OSError, ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
        return {"ok": False, "method": "independent malformed-archive rejection"}
