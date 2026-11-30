#!/usr/bin/env python3
"""Verify the G23 keyless attestation and execute M17 with trusted UF code."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
import sys
from typing import Any

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import execute_engine
from tools.verify_github_artifact_attestation import verify_github_artifact_attestation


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


def load_object(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular non-symlink file")
    obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    if not isinstance(obj, dict):
        raise ValueError(f"{label} must be a JSON object")
    return obj


def verify_g23_with_m17(report_path: Path, repository: str, signer_workflow: str) -> dict[str, Any]:
    report = load_object(report_path, "G23 report")
    if (report.get("schema_version") != "1.0"
            or report.get("validator") != "UF-INDEPENDENT-READBACK-V1"
            or report.get("result") != "PASS"
            or report.get("functional_result") != "PASS"
            or report.get("attestation_status") != "ATTESTED"
            or report.get("attestation_provider") != "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS"
            or report.get("attestation_workflow_path") != signer_workflow
            or report.get("certification_status") != "NOT_CERTIFIED"):
        raise ValueError("G23 report must be a passing, keylessly attested readback and not a certificate")
    mission_id = report.get("mission_id")
    if not isinstance(mission_id, str) or not re.fullmatch(r"UF-PROJ-[0-9]{4,}", mission_id):
        raise ValueError("G23 report mission ID is malformed")
    candidate = report.get("candidate_commit")
    manifest_sha = report.get("functional_receipt", {}).get("sha256")
    if not isinstance(candidate, str) or not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise ValueError("G23 report has no valid candidate commit")
    if not isinstance(manifest_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", manifest_sha):
        raise ValueError("G23 report has no valid manifest digest")
    unhashed = dict(report)
    stored_hash = unhashed.pop("report_sha256", None)
    if not isinstance(stored_hash, str) or hashlib.sha256(canonical(unhashed)).hexdigest() != stored_hash:
        raise ValueError("G23 report canonical SHA-256 does not verify")
    if "report_signature" in report:
        raise ValueError("legacy embedded RSA signatures are prohibited")
    proof = verify_github_artifact_attestation(
        report_path, repository, signer_workflow, "refs/heads/main"
    )
    evidence_content = json.dumps(
        {"candidate_commit": candidate, "manifest_sha256": manifest_sha},
        sort_keys=True, separators=(",", ":"),
    )
    payload = {
        "mission_id": mission_id,
        "claims": ["candidate_release_evidence_integrity"],
        "evidence": [{
            "claim": "candidate_release_evidence_integrity",
            "content": evidence_content,
            "sha256": hashlib.sha256(evidence_content.encode("utf-8")).hexdigest(),
        }],
        "independent_validation": report,
        "github_attestation_verification": proof,
    }
    authorization = {
        "approved": True,
        "mission_id": mission_id,
        "engine_ids": ["M17"],
        "authorization_id": "UF-G23-KEYLESS-ATTESTATION-VERIFY",
    }
    receipt = execute_engine("M17", mission_id, payload, authorization)
    result = receipt.get("result", {})
    if (result.get("certification_decision") != "ELIGIBLE_FOR_INDEPENDENT_REVIEW"
            or result.get("certification_status") != "NOT_CERTIFIED"
            or result.get("independent_validation_report_hash_verified") is not True
            or result.get("independent_validation_report_attestation_verified") is not True
            or result.get("independent_validation_attestation_identity") != proof["signer_workflow"]
            or result.get("independent_validation_report_sha256") != report.get("report_sha256")):
        raise ValueError("M17 did not validate the exact G23 GitHub attestation")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--g23-report", type=Path, required=True)
    parser.add_argument("--repository", default=None)
    parser.add_argument("--signer-workflow", default=".github/workflows/uf-g23-m17-authority.yml")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    repository = args.repository or __import__("os").environ.get("GITHUB_REPOSITORY", "")
    receipt = verify_g23_with_m17(args.g23_report, repository, args.signer_workflow)
    if args.out.is_symlink():
        raise SystemExit("M17 receipt output cannot be a symlink")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "engine_id": receipt["engine_id"],
        "mission_id": receipt["mission_id"],
        "result": receipt["result"]["result"],
        "certification_decision": receipt["result"]["certification_decision"],
        "verified_signer_workflow": receipt["result"]["independent_validation_attestation_identity"],
        "receipt_sha256": receipt["receipt_sha256"],
        "certification_status": receipt["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
