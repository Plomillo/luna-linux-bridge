#!/usr/bin/env python3
"""Attest an M17 receipt after execution using the already trusted G23 identity.

Run this signer only after M17 has completed, in a separate controlled signing
step. The M17 runtime must not have access to this private key.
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
from pathlib import Path
from typing import Any
import sys

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

try:
    from tools.uf_kms_rsa_signing import kms_public_key, sign_with_kms
except ModuleNotFoundError:
    from uf_kms_rsa_signing import kms_public_key, sign_with_kms

from tools.review_uf_g24_certification import (
    canonical, load_json, sha256, verify_g23, verify_manifest_binding, verify_m17_receipt,
)


def openssl(args: list[str]) -> str:
    result = subprocess.run(["openssl", *args], check=True, capture_output=True, text=True, timeout=20)
    return result.stdout + result.stderr


def private_key_public(private_key: Path) -> dict[str, Any]:
    if private_key.is_symlink() or not private_key.is_file():
        raise ValueError("G23 M17-attestation private key must be a regular non-symlink file")
    if os.name != "nt" and private_key.stat().st_mode & 0o077:
        raise ValueError("G23 M17-attestation private key permissions must be 0600")
    modulus_output = openssl(["rsa", "-in", str(private_key), "-noout", "-modulus"])
    match = re.search(r"Modulus=([0-9A-Fa-f]+)", modulus_output)
    if not match:
        raise ValueError("OpenSSL did not expose G23 RSA modulus")
    modulus = match.group(1).lower().lstrip("0")
    detail = openssl(["rsa", "-in", str(private_key), "-text", "-noout"])
    exponent_match = re.search(r"publicExponent:\s*(\d+)", detail)
    if not exponent_match:
        raise ValueError("OpenSSL did not expose G23 RSA exponent")
    exponent = int(exponent_match.group(1))
    bits = int(modulus, 16).bit_length()
    if not 2048 <= bits <= 8192 or exponent < 3 or exponent % 2 == 0:
        raise ValueError("G23 RSA key must be 2048..8192 bits with an odd exponent >= 3")
    return {"n": modulus, "e": exponent}


def attest(g23_path: Path, trust_path: Path, m17_path: Path, manifest_path: Path,
           private_key: Path | None = None, kms_key_id: str | None = None) -> dict[str, Any]:
    g23, _ = load_json(g23_path, "signed G23 report")
    trust, _ = load_json(trust_path, "G23 public trust store")
    m17, _ = load_json(m17_path, "M17 execution receipt")
    manifest, manifest_raw = load_json(manifest_path, "UF release manifest")
    if not isinstance(trust, dict) or len(trust) > 32:
        raise ValueError("G23 trust store must contain at most 32 keys")
    g23_key_id = verify_g23(g23, trust)
    manifest_sha = verify_manifest_binding(manifest, manifest_raw, g23)
    receipt_sha = verify_m17_receipt(m17, g23, manifest_sha, g23_key_id)
    if bool(private_key) == bool(kms_key_id):
        raise ValueError("provide exactly one G23 private-key file or KMS key identifier")
    if kms_key_id:
        public_key, _ = kms_public_key(kms_key_id)
    else:
        public_key = private_key_public(private_key)
    if public_key != trust[g23_key_id]:
        raise ValueError("M17 receipt attestation private key does not match the G23 trusted public key")
    attestation: dict[str, Any] = {
        "schema_version": "1.0",
        "attestation_type": "UF_G23_ATTESTED_M17_RECEIPT",
        "attestation_status": "ATTESTED",
        "candidate_commit": g23["candidate_commit"],
        "manifest_sha256": manifest_sha,
        "g23_report_sha256": g23["report_sha256"],
        "m17_receipt_sha256": receipt_sha,
        "attestor_identity": g23["distinct_evaluator_identity"],
        "attestor_key_id": g23_key_id,
        "attestor_public_key_sha256": sha256(canonical(public_key)),
        "m17_receipt": m17,
        "certification_status": "NOT_CERTIFIED",
    }
    attestation["attestation_sha256"] = sha256(canonical(attestation))
    if kms_key_id:
        _, signature = sign_with_kms(canonical(attestation), kms_key_id)
    else:
        with tempfile.TemporaryDirectory(prefix="uf-m17-attest-") as temporary:
            message = Path(temporary) / "m17-attestation.json"
            signature_path = Path(temporary) / "m17-attestation.sig"
            message.write_bytes(canonical(attestation))
            subprocess.run(
                ["openssl", "dgst", "-sha256", "-sign", str(private_key),
                 "-out", str(signature_path), str(message)],
                check=True, capture_output=True, timeout=30,
            )
            signature = signature_path.read_bytes()
    attestation["attestation_signature"] = {
        "algorithm": "RSA-PKCS1v1_5-SHA256",
        "key_id": g23_key_id,
        "signature_base64": base64.b64encode(signature).decode("ascii"),
    }
    return attestation


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--g23-report", type=Path, required=True)
    parser.add_argument("--g23-trust-store", type=Path, required=True)
    parser.add_argument("--m17-receipt", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    signing = parser.add_mutually_exclusive_group(required=True)
    signing.add_argument("--private-key", type=Path)
    signing.add_argument("--kms-key-id")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    attestation = attest(args.g23_report, args.g23_trust_store, args.m17_receipt,
                         args.manifest, args.private_key, args.kms_key_id)
    if args.out.is_symlink():
        raise SystemExit("M17 receipt attestation output cannot be a symlink")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(attestation, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "attestation_status": attestation["attestation_status"],
        "candidate_commit": attestation["candidate_commit"],
        "g23_key_id": attestation["attestor_key_id"],
        "m17_receipt_sha256": attestation["m17_receipt_sha256"],
        "attestation_sha256": attestation["attestation_sha256"],
        "certification_status": attestation["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
