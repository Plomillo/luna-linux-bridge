#!/usr/bin/env python3
"""Verify the exact G24 certificate using GitHub's keyless Sigstore attestation."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

try:
    from tools.review_uf_g24_certification import canonical, load_json
    from tools.verify_github_artifact_attestation import verify_github_artifact_attestation
except ModuleNotFoundError:
    from review_uf_g24_certification import canonical, load_json
    from verify_github_artifact_attestation import verify_github_artifact_attestation


class G24CertificateError(ValueError):
    pass


G23_WORKFLOW_PATH = ".github/workflows/uf-g23-m17-authority.yml"
G24_WORKFLOW_PATH = ".github/workflows/uf-g24-independent-certification.yml"


def verify_certificate(certificate: dict[str, Any], expected_commit: str | None = None,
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
    if (certificate.get("attestation_provider") != "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS"
            or certificate.get("attestation_workflow_path") != G24_WORKFLOW_PATH):
        raise G24CertificateError("G24 certificate does not declare the pinned keyless authority workflow")
    scope = certificate.get("scope")
    if not isinstance(scope, str) or not scope.strip():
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
    for field in ("g23_report_sha256", "m17_receipt_sha256", "source_review_sha256"):
        if not isinstance(certificate.get(field), str) or not re.fullmatch(r"[0-9a-f]{64}", certificate[field]):
            raise G24CertificateError(f"G24 certificate {field} is malformed")
    if certificate.get("g23_evaluator_identity") == certificate.get("g24_authority_identity"):
        raise G24CertificateError("G24 authority is not distinct from G23 evaluator")
    repository = certificate.get("attestation_repository")
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise G24CertificateError("G24 attestation repository is missing or malformed")
    expected_g23_identity = f"{repository}/{G23_WORKFLOW_PATH}"
    expected_g24_identity = f"{repository}/{G24_WORKFLOW_PATH}"
    if (certificate.get("g23_attestation_identity") != expected_g23_identity
            or certificate.get("m17_attestation_identity") != expected_g23_identity
            or certificate.get("g24_attestation_identity") != expected_g24_identity):
        raise G24CertificateError("G23, M17 and G24 signer workflow identities are not distinct and correctly bound")
    stored_hash = certificate.get("certificate_sha256")
    unhashed = dict(certificate)
    unhashed.pop("certificate_sha256", None)
    if not isinstance(stored_hash, str) or hashlib.sha256(canonical(unhashed)).hexdigest() != stored_hash:
        raise G24CertificateError("G24 certificate canonical SHA-256 does not verify")
    if any(key in certificate for key in ("certificate_signature", "g23_signer_key_id", "g24_signer_key_id")):
        raise G24CertificateError("legacy RSA key/signature fields are prohibited")
    return {
        "verification_status": "CONTENT_VALID",
        "certification_status": "CERTIFIED",
        "scope": scope,
        "candidate_commit": candidate,
        "manifest_sha256": manifest_sha,
        "g23_report_sha256": certificate["g23_report_sha256"],
        "m17_receipt_sha256": certificate["m17_receipt_sha256"],
        "g23_attestation_identity": expected_g23_identity,
        "g24_attestation_identity": expected_g24_identity,
        "g24_attestation_required": True,
        "automatic_certification_propagation": False,
        "canonical_mutation": False,
        "activation_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--certificate", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--signer-workflow", default=G24_WORKFLOW_PATH)
    parser.add_argument("--expected-candidate-commit")
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    certificate, _ = load_json(args.certificate, "G24 certificate")
    if certificate.get("attestation_repository") != args.repository:
        raise SystemExit("G24 certificate repository does not match the verification repository")
    result = verify_certificate(certificate, args.expected_candidate_commit,
                                args.expected_manifest_sha256)
    proof = verify_github_artifact_attestation(
        args.certificate, args.repository, args.signer_workflow
    )
    if (proof["signer_workflow"] != certificate["g24_attestation_identity"]
            or proof["subject_sha256"] != hashlib.sha256(args.certificate.read_bytes()).hexdigest()):
        raise SystemExit("G24 Sigstore attestation does not bind the exact certificate and authority workflow")
    result.update({
        "verification_status": "PASS",
        "certification_status": "CERTIFIED",
        "g24_attestation_identity": proof["signer_workflow"],
        "g24_certificate_subject_sha256": proof["subject_sha256"],
        "attestation_provider": proof["provider"],
    })
    if args.out:
        if args.out.is_symlink():
            raise SystemExit("G24 verification output cannot be a symlink")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
