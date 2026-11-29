#!/usr/bin/env python3
"""Create a UF G24 scope certificate from a passing, independently reviewed decision.

The private key must belong to a separately controlled G24 authority. It must
never be stored in the repository or producer CI.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from review_uf_g24_certification import create_review

try:
    from tools.uf_kms_rsa_signing import kms_public_key, sign_with_kms
except ModuleNotFoundError:
    from uf_kms_rsa_signing import kms_public_key, sign_with_kms
except ModuleNotFoundError:
    from uf_kms_rsa_signing import sign_with_kms


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_review(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("G24 review must be a regular non-symlink file")
    review = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    if not isinstance(review, dict):
        raise ValueError("G24 review root must be an object")
    if (review.get("schema_version") != "1.0"
            or review.get("review_type") != "UF_G24_CERTIFICATION_REVIEW"
            or review.get("review_status") != "PASS"
            or review.get("recommendation") != "CERTIFY_EXACT_CANDIDATE_SCOPE"
            or review.get("certification_status") != "NOT_CERTIFIED"
            or review.get("canonical_mutation") is not False
            or review.get("automatic_certification_propagation") is not False
            or review.get("activation_authorized") is not False):
        raise ValueError("G24 review is not a fail-closed passing recommendation")
    old_hash = review.get("review_sha256")
    unhashed = dict(review)
    unhashed.pop("review_sha256", None)
    if not isinstance(old_hash, str) or hashlib.sha256(canonical(unhashed)).hexdigest() != old_hash:
        raise ValueError("G24 review SHA-256 does not verify")
    if review.get("authority_identity") == review.get("g23_evaluator_identity"):
        raise ValueError("G24 authority identity must be distinct from G23 evaluator")
    if review.get("g23_signer_key_id") == review.get("authority_key_id"):
        raise ValueError("G24 signer key ID must be distinct from G23 signer key ID")
    if not re.fullmatch(r"[0-9a-f]{40}", str(review.get("candidate_commit", ""))):
        raise ValueError("G24 candidate commit is malformed")
    for field in ("manifest_sha256", "g23_report_sha256", "m17_receipt_sha256",
                  "m17_receipt_attestation_sha256", "g23_signer_public_key_sha256"):
        if not re.fullmatch(r"[0-9a-f]{64}", str(review.get(field, ""))):
            raise ValueError(f"G24 review {field} is malformed")
    return review


def run_openssl(args: list[str]) -> str:
    result = subprocess.run(args, check=True, capture_output=True, text=True, timeout=20)
    return result.stdout + result.stderr


def extract_public_key(private_key: Path) -> tuple[str, int]:
    if private_key.is_symlink() or not private_key.is_file():
        raise ValueError("G24 private key must be a regular non-symlink file")
    if os.name != "nt" and private_key.stat().st_mode & 0o077:
        raise ValueError("G24 private key permissions must be owner-only (0600)")
    modulus_output = run_openssl(["openssl", "rsa", "-in", str(private_key), "-noout", "-modulus"])
    match = re.search(r"Modulus=([0-9A-Fa-f]+)", modulus_output)
    if not match:
        raise ValueError("OpenSSL did not expose G24 RSA modulus")
    modulus_hex = match.group(1).lower().lstrip("0")
    detail = run_openssl(["openssl", "rsa", "-in", str(private_key), "-text", "-noout"])
    exponent_match = re.search(r"publicExponent:\s*(\d+)", detail)
    if not exponent_match:
        raise ValueError("OpenSSL did not expose G24 RSA public exponent")
    exponent = int(exponent_match.group(1))
    bits = int(modulus_hex, 16).bit_length()
    if not 2048 <= bits <= 8192 or exponent < 3 or exponent % 2 == 0:
        raise ValueError("G24 RSA key must be 2048..8192 bits with an odd exponent >= 3")
    return modulus_hex, exponent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--g23-report", type=Path, required=True)
    parser.add_argument("--g23-trust-store", type=Path, required=True)
    parser.add_argument("--m17-attestation", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    signing = parser.add_mutually_exclusive_group(required=True)
    signing.add_argument("--private-key", type=Path)
    signing.add_argument("--kms-key-id")
    parser.add_argument("--key-id", required=True)
    parser.add_argument("--certificate-out", type=Path, required=True)
    parser.add_argument("--trust-store-out", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", args.key_id):
        raise SystemExit("G24 key-id must use 1..128 ASCII letters, digits, dot, underscore or hyphen")
    review = load_review(args.review)
    recomputed = create_review(
        args.g23_report, args.g23_trust_store, args.m17_attestation, args.manifest,
        review["authority_identity"], review["authority_scope"],
    )
    if recomputed != review:
        raise SystemExit("G24 review does not match an independent revalidation of the supplied G23, M17 and manifest evidence")
    if args.key_id == review["g23_signer_key_id"]:
        raise SystemExit("G24 key ID must not reuse the G23 signer key ID")
    if args.kms_key_id:
        public_key, _ = kms_public_key(args.kms_key_id)
        modulus_hex, exponent = public_key["n"], public_key["e"]
    else:
        modulus_hex, exponent = extract_public_key(args.private_key)
        public_key = {"n": modulus_hex, "e": exponent}
    public_fingerprint = hashlib.sha256(canonical(public_key)).hexdigest()
    if public_fingerprint == review["g23_signer_public_key_sha256"]:
        raise SystemExit("G24 must use a distinct RSA public key from G23")

    certificate: dict[str, Any] = {
        "schema_version": "1.0",
        "certificate_type": "UF_G24_SCOPE_CERTIFICATE",
        "decision_status": "PASS",
        "certification_status": "CERTIFIED",
        "scope": review["authority_scope"],
        "certified_object": "UF_CANDIDATE_RELEASE",
        "candidate_commit": review["candidate_commit"],
        "manifest_sha256": review["manifest_sha256"],
        "g23_report_sha256": review["g23_report_sha256"],
        "g23_signer_key_id": review["g23_signer_key_id"],
        "g23_signer_public_key_sha256": review["g23_signer_public_key_sha256"],
        "g23_evaluator_identity": review["g23_evaluator_identity"],
        "m17_receipt_sha256": review["m17_receipt_sha256"],
        "m17_receipt_attestation_sha256": review["m17_receipt_attestation_sha256"],
        "m17_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW",
        "g24_authority_identity": review["authority_identity"],
        "g24_signer_key_id": args.key_id,
        "g24_signer_public_key_sha256": public_fingerprint,
        "issued_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source_review_sha256": review["review_sha256"],
        "automatic_certification_propagation": False,
        "canonical_mutation": False,
        "activation_authorized": False,
        "limitations": [
            "Certification applies only to the exact UF candidate commit, release-manifest digest and stated scope.",
            "This certificate does not authorize production deployment, runtime activation, or external provider behavior.",
            "No certification is propagated to other products, branches, releases or canonical authorities.",
        ],
    }
    certificate["certificate_sha256"] = hashlib.sha256(canonical(certificate)).hexdigest()
    if args.kms_key_id:
        _, signature = sign_with_kms(canonical(certificate), args.kms_key_id)
    else:
        with tempfile.TemporaryDirectory(prefix="uf-g24-sign-") as temporary:
            message = Path(temporary) / "certificate.json"
            signature_path = Path(temporary) / "certificate.sig"
            message.write_bytes(canonical(certificate))
            subprocess.run(
                ["openssl", "dgst", "-sha256", "-sign", str(args.private_key),
                 "-out", str(signature_path), str(message)],
                check=True, capture_output=True, timeout=30,
            )
            signature = signature_path.read_bytes()
    certificate["certificate_signature"] = {
        "algorithm": "RSA-PKCS1v1_5-SHA256",
        "key_id": args.key_id,
        "signature_base64": base64.b64encode(signature).decode("ascii"),
    }
    for target in (args.certificate_out, args.trust_store_out):
        if target.is_symlink():
            raise SystemExit(f"output path cannot be a symlink: {target}")
    args.certificate_out.parent.mkdir(parents=True, exist_ok=True)
    args.trust_store_out.parent.mkdir(parents=True, exist_ok=True)
    args.certificate_out.write_text(
        json.dumps(certificate, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    trust_store = {args.key_id: public_key}
    args.trust_store_out.write_text(json.dumps(trust_store, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({
        "decision_status": certificate["decision_status"],
        "certification_status": certificate["certification_status"],
        "candidate_commit": certificate["candidate_commit"],
        "manifest_sha256": certificate["manifest_sha256"],
        "g23_report_sha256": certificate["g23_report_sha256"],
        "m17_receipt_sha256": certificate["m17_receipt_sha256"],
        "g23_key_id": certificate["g23_signer_key_id"],
        "g24_key_id": args.key_id,
        "key_separation_verified": True,
        "automatic_certification_propagation": False,
        "activation_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
