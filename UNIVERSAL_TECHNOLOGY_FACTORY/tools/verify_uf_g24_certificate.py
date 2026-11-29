#!/usr/bin/env python3
"""Verify a UF G24 certificate using an out-of-band G24 public trust store."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import os
from pathlib import Path
from typing import Any


class G24CertificateError(ValueError):
    pass


def reject_symlink_components(path: Path, label: str) -> Path:
    """Reject symlinks in the supplied path and every existing parent."""
    absolute = Path(os.path.abspath(path))
    for component in (absolute, *absolute.parents):
        if component.is_symlink():
            raise G24CertificateError(f"{label} contains a symlink path component: {component}")
    return absolute


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise G24CertificateError("certificate contains non-canonical JSON values") from exc


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise G24CertificateError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_object(path: Path, label: str) -> dict[str, Any]:
    path = reject_symlink_components(path, label)
    if not path.is_file():
        raise G24CertificateError(f"{label} must be a regular non-symlink file")
    raw = path.read_bytes()
    if not raw or len(raw) > 2_000_000:
        raise G24CertificateError(f"{label} is empty or exceeds 2 MB")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise G24CertificateError(f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise G24CertificateError(f"{label} root must be an object")
    return value


def verify_certificate(certificate: dict[str, Any], trust_store: dict[str, Any],
                       expected_commit: str | None = None,
                       expected_manifest_sha256: str | None = None) -> dict[str, Any]:
    if (certificate.get("schema_version") != "1.0"
            or certificate.get("certificate_type") != "UF_G24_SCOPE_CERTIFICATE"
            or certificate.get("decision_status") != "PASS"
            or certificate.get("certification_status") != "CERTIFIED"):
        raise G24CertificateError("G24 certificate is not a passing scoped certification")
    if (certificate.get("automatic_certification_propagation") is not False
            or certificate.get("canonical_mutation") is not False
            or certificate.get("activation_authorized") is not False):
        raise G24CertificateError("G24 certificate violates non-propagation, immutability or activation controls")
    if certificate.get("m17_decision") != "ELIGIBLE_FOR_INDEPENDENT_REVIEW":
        raise G24CertificateError("G24 certificate lacks an eligible M17 decision")
    if not isinstance(certificate.get("scope"), str) or not certificate["scope"].strip():
        raise G24CertificateError("G24 certificate scope is missing")
    candidate = certificate.get("candidate_commit")
    manifest_sha = certificate.get("manifest_sha256")
    if not isinstance(candidate, str) or not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise G24CertificateError("G24 candidate commit is malformed")
    if not isinstance(manifest_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", manifest_sha):
        raise G24CertificateError("G24 manifest SHA-256 is malformed")
    if expected_commit is not None and candidate != expected_commit:
        raise G24CertificateError("G24 certificate is for a different candidate commit")
    if expected_manifest_sha256 is not None and manifest_sha != expected_manifest_sha256:
        raise G24CertificateError("G24 certificate is for a different release manifest")
    for field in ("g23_report_sha256", "m17_receipt_sha256", "m17_receipt_attestation_sha256",
                  "source_review_sha256", "g23_signer_public_key_sha256", "g24_signer_public_key_sha256"):
        if not isinstance(certificate.get(field), str) or not re.fullmatch(r"[0-9a-f]{64}", certificate[field]):
            raise G24CertificateError(f"G24 certificate {field} is malformed")
    if certificate.get("g23_evaluator_identity") == certificate.get("g24_authority_identity"):
        raise G24CertificateError("G24 authority is not distinct from G23 evaluator")
    g23_key_id = certificate.get("g23_signer_key_id")
    g24_key_id = certificate.get("g24_signer_key_id")
    if (not isinstance(g23_key_id, str) or not isinstance(g24_key_id, str)
            or g23_key_id == g24_key_id):
        raise G24CertificateError("G23 and G24 signer key IDs must be distinct")

    stored_hash = certificate.get("certificate_sha256")
    unsigned = dict(certificate)
    signature_record = unsigned.pop("certificate_signature", None)
    unsigned.pop("certificate_sha256", None)
    if not isinstance(stored_hash, str) or sha256(canonical(unsigned)) != stored_hash:
        raise G24CertificateError("G24 certificate canonical SHA-256 does not verify")
    if not isinstance(signature_record, dict) or set(signature_record) != {
        "algorithm", "key_id", "signature_base64"
    }:
        raise G24CertificateError("G24 certificate signature record is incomplete")
    if signature_record.get("algorithm") != "RSA-PKCS1v1_5-SHA256" or signature_record.get("key_id") != g24_key_id:
        raise G24CertificateError("G24 certificate signature algorithm or key ID is invalid")
    key = trust_store.get(g24_key_id)
    if not isinstance(key, dict) or set(key) != {"n", "e"}:
        raise G24CertificateError("G24 signer is not in the out-of-band G24 trust store")
    modulus_hex, exponent = key.get("n"), key.get("e")
    if (not isinstance(modulus_hex, str) or not re.fullmatch(r"[0-9a-fA-F]+", modulus_hex)
            or isinstance(exponent, bool) or not isinstance(exponent, int)
            or exponent < 3 or exponent > 0xFFFFFFFF or exponent % 2 == 0):
        raise G24CertificateError("G24 trusted RSA key is malformed")
    modulus = int(modulus_hex, 16)
    bits = modulus.bit_length()
    if not 2048 <= bits <= 8192 or modulus % 2 == 0:
        raise G24CertificateError("G24 RSA modulus must be odd and 2048..8192 bits")
    if sha256(canonical(key)) != certificate["g24_signer_public_key_sha256"]:
        raise G24CertificateError("G24 certificate public-key fingerprint does not match trust store")
    if certificate["g24_signer_public_key_sha256"] == certificate["g23_signer_public_key_sha256"]:
        raise G24CertificateError("G24 certificate reuses the G23 public key")
    try:
        signature = base64.b64decode(signature_record["signature_base64"], validate=True)
    except (ValueError, TypeError) as exc:
        raise G24CertificateError("G24 signature is not valid base64") from exc
    width = (bits + 7) // 8
    if len(signature) != width:
        raise G24CertificateError("G24 signature length does not match the trusted RSA modulus")
    signature_integer = int.from_bytes(signature, "big")
    if signature_integer >= modulus:
        raise G24CertificateError("G24 signature integer is outside RSA modulus")
    signed = dict(unsigned)
    signed["certificate_sha256"] = stored_hash
    digest = hashlib.sha256(canonical(signed)).digest()
    digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + digest
    padding_length = width - len(digest_info) - 3
    if padding_length < 8:
        raise G24CertificateError("G24 RSA modulus is too short for SHA-256")
    expected = b"\x00\x01" + b"\xff" * padding_length + b"\x00" + digest_info
    actual = pow(signature_integer, exponent, modulus).to_bytes(width, "big")
    if actual != expected:
        raise G24CertificateError("G24 certificate signature verification failed")
    return {
        "verification_status": "PASS",
        "certification_status": "CERTIFIED",
        "scope": certificate["scope"],
        "candidate_commit": candidate,
        "manifest_sha256": manifest_sha,
        "g23_report_sha256": certificate["g23_report_sha256"],
        "m17_receipt_sha256": certificate["m17_receipt_sha256"],
        "m17_receipt_attestation_sha256": certificate["m17_receipt_attestation_sha256"],
        "g23_signer_key_id": g23_key_id,
        "g24_signer_key_id": g24_key_id,
        "key_separation_verified": True,
        "automatic_certification_propagation": False,
        "canonical_mutation": False,
        "activation_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--certificate", type=Path, required=True)
    parser.add_argument("--trust-store", type=Path, required=True)
    parser.add_argument("--expected-trust-store-sha256", required=True)
    parser.add_argument("--expected-candidate-commit")
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{64}", args.expected_trust_store_sha256):
        raise SystemExit("expected G24 trust-store SHA-256 must be a full lowercase 64-character digest pinned out-of-band")
    args.certificate = reject_symlink_components(args.certificate, "G24 certificate")
    args.trust_store = reject_symlink_components(args.trust_store, "G24 trust store")
    if args.out:
        args.out = reject_symlink_components(args.out, "G24 verification output")
    trust_store_raw = args.trust_store.read_bytes()
    if sha256(trust_store_raw) != args.expected_trust_store_sha256:
        raise SystemExit("G24 trust-store digest does not match the out-of-band pinned SHA-256")
    certificate = load_object(args.certificate, "G24 certificate")
    trust_store = load_object(args.trust_store, "G24 trust store")
    if len(trust_store) > 32:
        raise SystemExit("G24 trust store may contain at most 32 keys")
    result = verify_certificate(certificate, trust_store, args.expected_candidate_commit,
                                args.expected_manifest_sha256)
    result["g24_trust_store_sha256"] = args.expected_trust_store_sha256
    result["g24_trust_store_pin_verified"] = True
    if args.out:
        if args.out.exists() and not args.out.is_file():
            raise SystemExit("G24 verification output must be a regular file")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
