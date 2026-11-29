#!/usr/bin/env python3
"""Apply an external RSA attestation to a UF independent-readback report.

Run this only in a separately controlled signer environment after a human or
independent service has reviewed the unsigned report. The UF runtime never
receives the private key.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Any


class AttestationError(ValueError):
    """Raised when report signing preconditions fail."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise AttestationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def attest_report(report_path: Path, private_key_path: Path, key_id: str) -> None:
    report_path = report_path.expanduser().absolute()
    private_key_path = private_key_path.expanduser().absolute()
    if report_path.is_symlink() or not report_path.is_file():
        raise AttestationError("report must be a regular non-symlink file")
    if private_key_path.is_symlink() or not private_key_path.is_file():
        raise AttestationError("private key must be a regular non-symlink file")
    if private_key_path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise AttestationError("private key permissions must deny all group/other access")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", key_id):
        raise AttestationError("key_id must contain 1..128 safe identifier characters")
    openssl = shutil.which("openssl")
    if not openssl:
        raise AttestationError("OpenSSL CLI is required")
    try:
        report = json.loads(
            report_path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(AttestationError(f"invalid JSON constant: {value}")),
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AttestationError("report is unreadable or invalid JSON") from exc
    if not isinstance(report, dict):
        raise AttestationError("report root must be an object")
    if report.get("validator") != "UF-INDEPENDENT-READBACK-V1":
        raise AttestationError("report validator identity is not the UF independent readback validator")
    if report.get("result") != "PASS" or report.get("certification_status") != "NOT_CERTIFIED":
        raise AttestationError("only passing NOT_CERTIFIED reports may be attested")
    if report.get("attestation_status") != "UNATTESTED":
        raise AttestationError("report must be explicitly UNATTESTED before signing")
    if "report_signature" in report:
        raise AttestationError("refusing to overwrite an existing report signature")
    report.pop("report_sha256", None)
    report["attestation_status"] = "ATTESTED"
    report["report_sha256"] = hashlib.sha256(_canonical(report)).hexdigest()
    signed_bytes = _canonical(report)

    with tempfile.TemporaryDirectory(prefix="uf-m17-attest-") as temporary:
        root = Path(temporary)
        message_path = root / "report.json"
        signature_path = root / "report.sig"
        message_path.write_bytes(signed_bytes)
        try:
            subprocess.run(
                [openssl, "dgst", "-sha256", "-sign", str(private_key_path),
                 "-out", str(signature_path), str(message_path)],
                check=True, capture_output=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise AttestationError("OpenSSL could not sign the report") from exc
        signature = signature_path.read_bytes()
    report["report_signature"] = {
        "algorithm": "RSA-PKCS1v1_5-SHA256",
        "key_id": key_id,
        "signature_base64": __import__("base64").b64encode(signature).decode("ascii"),
    }
    encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    fd, temporary_path = tempfile.mkstemp(prefix=".uf-attested-report-", dir=report_path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, report_path)
    except Exception:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--private-key", required=True, type=Path)
    parser.add_argument("--key-id", required=True)
    args = parser.parse_args()
    try:
        attest_report(args.report, args.private_key, args.key_id)
    except AttestationError as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
