#!/usr/bin/env python3
"""Prepare a G24 certificate for its distinct GitHub keyless attestation."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from tools.review_uf_g24_certification import canonical, create_review
except ModuleNotFoundError:
    from review_uf_g24_certification import canonical, create_review


G24_WORKFLOW_PATH = ".github/workflows/uf-g24-independent-certification.yml"


def load_review(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("G24 review must be a regular non-symlink file")
    review = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(review, dict):
        raise ValueError("G24 review root must be an object")
    if (review.get("schema_version") != "1.0"
            or review.get("review_type") != "UF_G24_CERTIFICATION_REVIEW"
            or review.get("review_status") != "PASS"
            or review.get("recommendation") != "CERTIFY_EXACT_CANDIDATE_SCOPE"
            or review.get("certification_status") != "NOT_CERTIFIED"
            or review.get("canonical_mutation") is not False
            or review.get("automatic_certification_propagation") is not False
            or review.get("activation_authorized") is not False
            or review.get("g24_attestation_workflow_path") != G24_WORKFLOW_PATH):
        raise ValueError("G24 review is not a passing keyless recommendation for this authority workflow")
    old_hash = review.get("review_sha256")
    unhashed = dict(review)
    unhashed.pop("review_sha256", None)
    if not isinstance(old_hash, str) or hashlib.sha256(canonical(unhashed)).hexdigest() != old_hash:
        raise ValueError("G24 review SHA-256 does not verify")
    return review


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--g23-report", type=Path, required=True)
    parser.add_argument("--m17-receipt", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--certificate-out", type=Path, required=True)
    args = parser.parse_args()
    if args.certificate_out.is_symlink():
        raise SystemExit("G24 certificate output cannot be a symlink")
    review = load_review(args.review)
    recomputed = create_review(
        args.g23_report, args.m17_receipt, args.manifest,
        review["authority_identity"], review["authority_scope"], args.repository,
    )
    if recomputed != review:
        raise SystemExit("G24 review does not match independent revalidation of G23, M17 and manifest evidence")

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
        "g23_attestation_identity": review["g23_attestation_identity"],
        "g23_evaluator_identity": review["g23_evaluator_identity"],
        "m17_receipt_sha256": review["m17_receipt_sha256"],
        "m17_attestation_identity": review["m17_attestation_identity"],
        "m17_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW",
        "g24_authority_identity": review["authority_identity"],
        "attestation_provider": "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS",
        "attestation_repository": args.repository,
        "attestation_workflow_path": G24_WORKFLOW_PATH,
        "g24_attestation_identity": f"{args.repository}/{G24_WORKFLOW_PATH}",
        "issued_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source_review_sha256": review["review_sha256"],
        "automatic_certification_propagation": False,
        "canonical_mutation": False,
        "activation_authorized": False,
        "limitations": [
            "Certification applies only to the exact UF candidate commit, release-manifest digest and stated scope.",
            "This certificate does not authorize production deployment, runtime activation, or external provider behavior.",
            "No certification is propagated to other products, branches, releases or canonical authorities.",
            "The GitHub Sigstore attestation of this exact certificate is mandatory for formal verification.",
        ],
    }
    certificate["certificate_sha256"] = hashlib.sha256(canonical(certificate)).hexdigest()
    args.certificate_out.parent.mkdir(parents=True, exist_ok=True)
    args.certificate_out.write_bytes(canonical(certificate))
    print(json.dumps({
        "decision_status": certificate["decision_status"],
        "certification_status": certificate["certification_status"],
        "candidate_commit": certificate["candidate_commit"],
        "manifest_sha256": certificate["manifest_sha256"],
        "g23_report_sha256": certificate["g23_report_sha256"],
        "m17_receipt_sha256": certificate["m17_receipt_sha256"],
        "g24_authority_identity": certificate["g24_authority_identity"],
        "attestation_required": True,
        "private_key_required": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
