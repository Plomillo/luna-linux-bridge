#!/usr/bin/env python3
"""Prepare a G23 report for GitHub keyless artifact attestation.

The workflow's Sigstore certificate, not a stored private key, supplies the
cryptographic attestation. This tool validates and canonicalizes the report;
the caller must run actions/attest on the exact output bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def strict_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key: {key}")
        out[key] = value
    return out


def load_report(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("G23 report must be a regular non-symlink file")
    report = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    if not isinstance(report, dict):
        raise ValueError("G23 report root must be an object")
    if report.get("schema_version") != "1.0" or report.get("validator") != "UF-INDEPENDENT-READBACK-V1":
        raise ValueError("G23 report schema or validator identity is unsupported")
    if (report.get("result") != "PASS" or report.get("functional_result") != "PASS"
            or report.get("attestation_status") != "UNATTESTED"
            or report.get("certification_status") != "NOT_CERTIFIED"
            or report.get("candidate_code_executed") is not False
            or report.get("write_access_to_candidate") is not False
            or report.get("repair_allowed") is not False):
        raise ValueError("G23 report is not an eligible read-only, unattested PASS")
    if not report.get("distinct_evaluator_identity"):
        raise ValueError("G23 report must identify a distinct evaluator")
    if not re.fullmatch(r"[0-9a-f]{40}", str(report.get("candidate_commit", ""))):
        raise ValueError("G23 candidate commit is malformed")
    if not re.fullmatch(r"[0-9a-f]{64}", str(report.get("validator_trust_root_sha", ""))):
        raise ValueError("G23 validator trust-root digest is malformed")
    outputs = report.get("checked_outputs")
    if not isinstance(outputs, list) or len(outputs) < 2:
        raise ValueError("G23 checked-output readback is incomplete")
    old_hash = report.get("report_sha256")
    unhashed = dict(report)
    unhashed.pop("report_sha256", None)
    unhashed.pop("report_signature", None)
    if old_hash != hashlib.sha256(canonical(unhashed)).hexdigest():
        raise ValueError("unsigned G23 report hash does not verify")
    if "report_signature" in report:
        raise ValueError("legacy embedded RSA signatures are prohibited in the keyless authority chain")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--attested-report-out", type=Path, required=True)
    parser.add_argument("--workflow-path", default=".github/workflows/uf-g23-m17-authority.yml")
    args = parser.parse_args()
    if args.attested_report_out.is_symlink():
        raise SystemExit("G23 attested report output cannot be a symlink")
    if args.workflow_path != ".github/workflows/uf-g23-m17-authority.yml":
        raise SystemExit("G23 signer workflow path is not the pinned authority workflow")
    report = load_report(args.report)
    report["attestation_status"] = "ATTESTED"
    report["attestation_provider"] = "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS"
    report["attestation_workflow_path"] = args.workflow_path
    report.pop("report_sha256", None)
    report.pop("report_signature", None)
    report["report_sha256"] = hashlib.sha256(canonical(report)).hexdigest()
    args.attested_report_out.parent.mkdir(parents=True, exist_ok=True)
    args.attested_report_out.write_bytes(canonical(report))
    print(json.dumps({
        "result": "PASS",
        "attestation_status": report["attestation_status"],
        "attestation_provider": report["attestation_provider"],
        "candidate_commit": report["candidate_commit"],
        "report_sha256": report["report_sha256"],
        "subject_sha256": hashlib.sha256(canonical(report)).hexdigest(),
        "attestation_required": True,
        "certification_status": "NOT_CERTIFIED",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
