#!/usr/bin/env python3
"""G24 independent review of keyless G23 and M17 GitHub attestations."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

try:
    from tools.verify_github_artifact_attestation import verify_github_artifact_attestation
except ModuleNotFoundError:
    from verify_github_artifact_attestation import verify_github_artifact_attestation


class G24ReviewError(ValueError):
    pass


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


def verify_g23(g23: dict[str, Any], g23_path: Path, repository: str,
               signer_workflow: str) -> dict[str, Any]:
    if g23.get("schema_version") != "1.0" or g23.get("validator") != "UF-INDEPENDENT-READBACK-V1":
        raise G24ReviewError("G23 report schema or validator is unsupported")
    if (g23.get("result") != "PASS" or g23.get("functional_result") != "PASS"
            or g23.get("attestation_status") != "ATTESTED"
            or g23.get("attestation_provider") != "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS"
            or g23.get("attestation_workflow_path") != signer_workflow
            or g23.get("certification_status") != "NOT_CERTIFIED"
            or g23.get("candidate_code_executed") is not False
            or g23.get("write_access_to_candidate") is not False
            or g23.get("repair_allowed") is not False):
        raise G24ReviewError("G23 report is not a valid, read-only, keylessly attested PASS")
    if not g23.get("distinct_evaluator_identity"):
        raise G24ReviewError("G23 evaluator identity is missing")
    if "report_signature" in g23:
        raise G24ReviewError("legacy embedded RSA signatures are prohibited")
    stored_hash = g23.get("report_sha256")
    unhashed = dict(g23)
    unhashed.pop("report_sha256", None)
    if not isinstance(stored_hash, str) or sha256(canonical(unhashed)) != stored_hash:
        raise G24ReviewError("G23 canonical report SHA-256 does not verify")
    return verify_github_artifact_attestation(g23_path, repository, signer_workflow)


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
                       manifest_sha256: str, g23_identity: str,
                       g23_proof: dict[str, Any], repository: str) -> str:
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
            or result.get("independent_validation_report_attestation_verified") is not True
            or result.get("independent_validation_attestation_identity") != g23_identity
            or result.get("independent_validation_report_sha256") != g23.get("report_sha256")):
        raise G24ReviewError("M17 receipt does not verify the exact G23 attestation as eligible")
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
        "github_attestation_verification": g23_proof,
    }
    if receipt.get("input_sha256") != sha256(canonical(payload)):
        raise G24ReviewError("M17 receipt input hash does not bind the G23 attestation and manifest")
    receipt_hash = receipt.get("receipt_sha256")
    unhashed = dict(receipt)
    unhashed.pop("receipt_sha256", None)
    if not isinstance(receipt_hash, str) or sha256(canonical(unhashed)) != receipt_hash:
        raise G24ReviewError("M17 execution receipt self-hash does not verify")
    return receipt_hash


def create_review(g23_path: Path, m17_receipt_path: Path, manifest_path: Path,
                  authority_identity: str, authority_scope: str, repository: str,
                  g23_workflow_path: str = ".github/workflows/uf-g23-m17-authority.yml") -> dict[str, Any]:
    g23, _ = load_json(g23_path, "G23 readback report")
    m17, _ = load_json(m17_receipt_path, "M17 verification receipt")
    manifest, manifest_raw = load_json(manifest_path, "UF release manifest")
    if not authority_identity or len(authority_identity) > 256:
        raise G24ReviewError("G24 authority identity is required")
    if not authority_scope or len(authority_scope) > 512:
        raise G24ReviewError("G24 certification scope is required")
    if not repository or "/" not in repository:
        raise G24ReviewError("GitHub repository identity is required")
    g23_proof = verify_g23(g23, g23_path, repository, g23_workflow_path)
    if authority_identity == g23.get("distinct_evaluator_identity"):
        raise G24ReviewError("G24 authority must be distinct from the G23 evaluator")
    manifest_sha = verify_manifest_binding(manifest, manifest_raw, g23)
    m17_receipt_sha = verify_m17_receipt(
        m17, g23, manifest_sha, g23_proof["signer_workflow"], g23_proof, repository
    )
    m17_proof = verify_github_artifact_attestation(
        m17_receipt_path, repository, g23_workflow_path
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
        "g23_attestation_identity": g23_proof["signer_workflow"],
        "g23_attestation_subject_sha256": g23_proof["subject_sha256"],
        "g23_evaluator_identity": g23["distinct_evaluator_identity"],
        "m17_receipt_sha256": m17_receipt_sha,
        "m17_attestation_subject_sha256": m17_proof["subject_sha256"],
        "m17_attestation_identity": m17_proof["signer_workflow"],
        "m17_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW",
        "g24_attestation_workflow_path": ".github/workflows/uf-g24-independent-certification.yml",
        "canonical_mutation": False,
        "automatic_certification_propagation": False,
        "activation_authorized": False,
        "certification_status": "NOT_CERTIFIED",
        "limitations": [
            "This is a G24 review recommendation; the G24 workflow must attest the exact certificate after independent revalidation.",
            "The decision is limited to the exact candidate commit and evidence manifest digests recorded above.",
            "No production deployment, runtime activation, external provider behavior, or automatic certification propagation is authorized.",
        ],
    }
    review["review_sha256"] = sha256(canonical(review))
    return review


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--g23-report", type=Path, required=True)
    parser.add_argument("--m17-receipt", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--authority-identity", required=True)
    parser.add_argument("--authority-scope", default="UF_CANDIDATE_RELEASE")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    review = create_review(args.g23_report, args.m17_receipt, args.manifest,
                           args.authority_identity, args.authority_scope, args.repository)
    if args.out.is_symlink():
        raise SystemExit("G24 review output path cannot be a symlink")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(canonical(review) + b"\n")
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
