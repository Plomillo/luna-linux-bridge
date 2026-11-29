#!/usr/bin/env python3
"""Independent G24 review of a signed G23 report and its M17 verification receipt.

This program consumes evidence as data only. It never imports or executes the
candidate. A PASS is a recommendation for a separately controlled G24 signer;
it is not itself the signed certificate.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from pathlib import Path
from typing import Any


class G24ReviewError(ValueError):
    """Raised when G24 review prerequisites are not satisfied."""


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise G24ReviewError("non-canonical JSON values are prohibited") from exc


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise G24ReviewError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_json(path: Path, label: str) -> tuple[dict[str, Any], bytes]:
    if path.is_symlink() or not path.is_file():
        raise G24ReviewError(f"{label} must be a regular, non-symlink file")
    raw = path.read_bytes()
    if not raw or len(raw) > 10_000_000:
        raise G24ReviewError(f"{label} is empty or exceeds 10 MB")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise G24ReviewError(f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise G24ReviewError(f"{label} root must be an object")
    return value, raw


def verify_rsa_signed_object(value: dict[str, Any], trust_store: dict[str, Any],
                             signature_field: str, hash_field: str) -> str:
    signature_record = value.get(signature_field)
    if not isinstance(signature_record, dict) or set(signature_record) != {
        "algorithm", "key_id", "signature_base64"
    }:
        raise G24ReviewError(f"{signature_field} is incomplete")
    if signature_record.get("algorithm") != "RSA-PKCS1v1_5-SHA256":
        raise G24ReviewError("unsupported RSA signature algorithm")
    key_id = signature_record.get("key_id")
    if not isinstance(key_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", key_id):
        raise G24ReviewError("signature key ID is malformed")
    key = trust_store.get(key_id)
    if not isinstance(key, dict) or set(key) != {"n", "e"}:
        raise G24ReviewError(f"signer {key_id!r} is not present in the out-of-band trust store")
    modulus_hex, exponent = key.get("n"), key.get("e")
    if (not isinstance(modulus_hex, str) or not re.fullmatch(r"[0-9a-fA-F]+", modulus_hex)
            or isinstance(exponent, bool) or not isinstance(exponent, int)
            or exponent < 3 or exponent > 0xFFFFFFFF or exponent % 2 == 0):
        raise G24ReviewError("trusted RSA public key is malformed")
    modulus = int(modulus_hex, 16)
    bits = modulus.bit_length()
    if not 2048 <= bits <= 8192 or modulus % 2 == 0:
        raise G24ReviewError("trusted RSA modulus must be odd and 2048..8192 bits")
    stored_hash = value.get(hash_field)
    unhashed = dict(value)
    unhashed.pop(hash_field, None)
    unhashed.pop(signature_field, None)
    if not isinstance(stored_hash, str) or sha256(canonical(unhashed)) != stored_hash:
        raise G24ReviewError(f"{hash_field} does not verify")
    signed = dict(unhashed)
    signed[hash_field] = stored_hash
    try:
        signature = base64.b64decode(signature_record["signature_base64"], validate=True)
    except (ValueError, TypeError) as exc:
        raise G24ReviewError("signature is not valid base64") from exc
    width = (bits + 7) // 8
    if len(signature) != width:
        raise G24ReviewError("signature length does not match trusted RSA modulus")
    signature_integer = int.from_bytes(signature, "big")
    if signature_integer >= modulus:
        raise G24ReviewError("signature integer is outside RSA modulus")
    digest = hashlib.sha256(canonical(signed)).digest()
    digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + digest
    padding_length = width - len(digest_info) - 3
    if padding_length < 8:
        raise G24ReviewError("RSA modulus is too short for SHA-256")
    expected = b"\x00\x01" + b"\xff" * padding_length + b"\x00" + digest_info
    actual = pow(signature_integer, exponent, modulus).to_bytes(width, "big")
    if actual != expected:
        raise G24ReviewError("RSA signature verification failed")
    return key_id


def verify_g23(g23: dict[str, Any], g23_trust: dict[str, Any]) -> str:
    if g23.get("schema_version") != "1.0" or g23.get("validator") != "UF-INDEPENDENT-READBACK-V1":
        raise G24ReviewError("G23 report schema or validator is unsupported")
    if (g23.get("result") != "PASS" or g23.get("functional_result") != "PASS"
            or g23.get("attestation_status") != "ATTESTED"
            or g23.get("certification_status") != "NOT_CERTIFIED"
            or g23.get("candidate_code_executed") is not False
            or g23.get("write_access_to_candidate") is not False
            or g23.get("repair_allowed") is not False):
        raise G24ReviewError("G23 report is not a valid, read-only, attested PASS")
    if not g23.get("distinct_evaluator_identity"):
        raise G24ReviewError("G23 evaluator identity is missing")
    return verify_rsa_signed_object(g23, g23_trust, "report_signature", "report_sha256")


def verify_manifest_binding(manifest: dict[str, Any], manifest_raw: bytes,
                            g23: dict[str, Any]) -> str:
    if (manifest.get("schema_version") != "1.0"
            or manifest.get("manifest_type") != "UF_RELEASE_EVIDENCE_MANIFEST"
            or manifest.get("result") != "PASS"
            or manifest.get("certification_status") != "NOT_CERTIFIED"):
        raise G24ReviewError("release manifest is not PASS / NOT_CERTIFIED")
    if manifest.get("candidate_commit") != g23.get("candidate_commit"):
        raise G24ReviewError("G23 and release manifest candidate commits differ")
    if not re.fullmatch(r"[0-9a-f]{40}", str(manifest.get("candidate_commit", ""))):
        raise G24ReviewError("candidate commit is malformed")
    manifest_digest = manifest.get("manifest_sha256")
    unsigned = dict(manifest)
    unsigned.pop("manifest_sha256", None)
    if not isinstance(manifest_digest, str) or sha256(canonical(unsigned)) != manifest_digest:
        raise G24ReviewError("release manifest canonical digest does not verify")
    expected_raw_hash = sha256(manifest_raw)
    receipt = g23.get("functional_receipt", {})
    if (not isinstance(receipt, dict)
            or receipt.get("path") != "evidence/uf-release-evidence-manifest.json"
            or receipt.get("sha256") != expected_raw_hash
            or receipt.get("receipt_sha256") != expected_raw_hash):
        raise G24ReviewError("G23 report is not bound to the supplied raw release manifest")
    return expected_raw_hash


def verify_m17_receipt(receipt: dict[str, Any], g23: dict[str, Any],
                       manifest_sha256: str, g23_key_id: str) -> str:
    if (receipt.get("schema_version") != "1.0"
            or receipt.get("engine_id") != "M17"
            or receipt.get("mission_id") != g23.get("mission_id")
            or receipt.get("execution_authorized") is not True
            or receipt.get("certification_status") != "NOT_CERTIFIED"):
        raise G24ReviewError("M17 execution receipt identity/scope is invalid")
    result = receipt.get("result")
    if (not isinstance(result, dict)
            or result.get("engine_id") != "M17"
            or result.get("operation") != "EVIDENCE_GATE_EVALUATION"
            or result.get("certification_decision") != "ELIGIBLE_FOR_INDEPENDENT_REVIEW"
            or result.get("certification_status") != "NOT_CERTIFIED"
            or result.get("evidence_complete") is not True
            or result.get("functional_result") != "PASS"
            or result.get("independent_validation_report_hash_verified") is not True
            or result.get("independent_validation_report_signature_verified") is not True
            or result.get("independent_validation_trusted_key_id") != g23_key_id
            or result.get("independent_validation_report_sha256") != g23.get("report_sha256")):
        raise G24ReviewError("M17 receipt does not verify the exact signed G23 report as eligible")
    expected_evidence = json.dumps(
        {"candidate_commit": g23["candidate_commit"], "manifest_sha256": manifest_sha256},
        sort_keys=True, separators=(",", ":"),
    )
    payload = {
        "mission_id": g23["mission_id"],
        "claims": ["candidate_release_evidence_integrity"],
        "evidence": [{
            "claim": "candidate_release_evidence_integrity",
            "content": expected_evidence,
            "sha256": sha256(expected_evidence.encode("utf-8")),
        }],
        "independent_validation": g23,
    }
    if receipt.get("input_sha256") != sha256(canonical(payload)):
        raise G24ReviewError("M17 receipt input hash does not bind the reviewed G23 report and manifest")
    receipt_hash = receipt.get("receipt_sha256")
    unhashed = dict(receipt)
    unhashed.pop("receipt_sha256", None)
    if not isinstance(receipt_hash, str) or sha256(canonical(unhashed)) != receipt_hash:
        raise G24ReviewError("M17 execution receipt self-hash does not verify")
    return receipt_hash


def verify_m17_attestation(attestation: dict[str, Any], g23: dict[str, Any],
                           g23_trust: dict[str, Any], manifest_sha256: str,
                           g23_key_id: str) -> tuple[str, str]:
    if (attestation.get("schema_version") != "1.0"
            or attestation.get("attestation_type") != "UF_G23_ATTESTED_M17_RECEIPT"
            or attestation.get("attestation_status") != "ATTESTED"
            or attestation.get("certification_status") != "NOT_CERTIFIED"
            or attestation.get("candidate_commit") != g23.get("candidate_commit")
            or attestation.get("manifest_sha256") != manifest_sha256
            or attestation.get("g23_report_sha256") != g23.get("report_sha256")
            or attestation.get("attestor_identity") != g23.get("distinct_evaluator_identity")
            or attestation.get("attestor_key_id") != g23_key_id
            or attestation.get("attestor_public_key_sha256") != sha256(canonical(g23_trust[g23_key_id]))):
        raise G24ReviewError("M17 receipt attestation identity, candidate, manifest or G23 binding is invalid")
    verified_key = verify_rsa_signed_object(
        attestation, g23_trust, "attestation_signature", "attestation_sha256"
    )
    if verified_key != g23_key_id:
        raise G24ReviewError("M17 receipt attestation was not signed by the G23 evaluator key")
    m17 = attestation.get("m17_receipt")
    if not isinstance(m17, dict):
        raise G24ReviewError("M17 attestation does not contain a complete execution receipt")
    receipt_sha = verify_m17_receipt(m17, g23, manifest_sha256, g23_key_id)
    if attestation.get("m17_receipt_sha256") != receipt_sha:
        raise G24ReviewError("M17 attestation receipt digest does not match the embedded receipt")
    return receipt_sha, attestation["attestation_sha256"]


def create_review(g23_path: Path, g23_trust_path: Path, m17_attestation_path: Path,
                  manifest_path: Path, authority_identity: str,
                  authority_scope: str) -> dict[str, Any]:
    g23, _ = load_json(g23_path, "G23 signed report")
    g23_trust, _ = load_json(g23_trust_path, "G23 trust store")
    m17_attestation, _ = load_json(m17_attestation_path, "G23-attested M17 receipt")
    manifest, manifest_raw = load_json(manifest_path, "UF release manifest")
    if not isinstance(g23_trust, dict) or len(g23_trust) > 32:
        raise G24ReviewError("G23 trust store must contain at most 32 public keys")
    if not authority_identity or len(authority_identity) > 256:
        raise G24ReviewError("G24 authority identity is required")
    if not authority_scope or len(authority_scope) > 512:
        raise G24ReviewError("G24 certification scope is required")
    g23_key_id = verify_g23(g23, g23_trust)
    if authority_identity == g23.get("distinct_evaluator_identity"):
        raise G24ReviewError("G24 authority must be distinct from the G23 evaluator")
    manifest_sha = verify_manifest_binding(manifest, manifest_raw, g23)
    m17_receipt_sha, m17_attestation_sha = verify_m17_attestation(
        m17_attestation, g23, g23_trust, manifest_sha, g23_key_id
    )
    review: dict[str, Any] = {
        "schema_version": "1.0",
        "review_type": "UF_G24_CERTIFICATION_REVIEW",
        "review_status": "PASS",
        "recommendation": "CERTIFY_EXACT_CANDIDATE_SCOPE",
        "authority_identity": authority_identity,
        "authority_scope": authority_scope,
        "candidate_commit": g23["candidate_commit"],
        "manifest_sha256": manifest_sha,
        "g23_report_sha256": g23["report_sha256"],
        "g23_signer_key_id": g23_key_id,
        "g23_signer_public_key_sha256": sha256(canonical(g23_trust[g23_key_id])),
        "g23_evaluator_identity": g23["distinct_evaluator_identity"],
        "m17_receipt_sha256": m17_receipt_sha,
        "m17_receipt_attestation_sha256": m17_attestation_sha,
        "m17_attestor_key_id": g23_key_id,
        "m17_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW",
        "canonical_mutation": False,
        "automatic_certification_propagation": False,
        "activation_authorized": False,
        "certification_status": "NOT_CERTIFIED",
        "limitations": [
            "This is a G24 review recommendation; no certificate is issued until a separate G24 authority signs the exact decision.",
            "The decision scope is limited to the exact candidate commit and evidence manifest digests recorded above.",
            "No production deployment, activation, external provider behavior, hardware compatibility, or automatic certification propagation is authorized.",
        ],
    }
    review["review_sha256"] = sha256(canonical(review))
    return review


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--g23-report", type=Path, required=True)
    parser.add_argument("--g23-trust-store", type=Path, required=True)
    parser.add_argument("--m17-attestation", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--authority-identity", required=True)
    parser.add_argument("--authority-scope", default="UF_CANDIDATE_RELEASE")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    review = create_review(args.g23_report, args.g23_trust_store, args.m17_attestation,
                           args.manifest, args.authority_identity, args.authority_scope)
    if args.out.is_symlink():
        raise SystemExit("G24 review output path cannot be a symlink")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(review, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "review_status": review["review_status"],
        "candidate_commit": review["candidate_commit"],
        "manifest_sha256": review["manifest_sha256"],
        "g23_report_sha256": review["g23_report_sha256"],
        "m17_receipt_sha256": review["m17_receipt_sha256"],
        "recommendation": review["recommendation"],
        "certification_status": review["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
