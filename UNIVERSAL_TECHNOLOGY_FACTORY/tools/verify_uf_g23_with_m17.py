#!/usr/bin/env python3
"""Run M17 against an externally signed G23 report and persist its full receipt.

Execute this in the authorized UF verifier environment with the G23 public
trust store provided out-of-band. It does not perform G23 itself and never
promotes certification beyond ELIGIBLE_FOR_INDEPENDENT_REVIEW.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import sys
from typing import Any

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import execute_engine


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


def verify_g23_with_m17(report: dict[str, Any], trust_store: dict[str, Any]) -> dict[str, Any]:
    if (report.get("schema_version") != "1.0"
            or report.get("validator") != "UF-INDEPENDENT-READBACK-V1"
            or report.get("result") != "PASS"
            or report.get("functional_result") != "PASS"
            or report.get("attestation_status") != "ATTESTED"
            or report.get("certification_status") != "NOT_CERTIFIED"):
        raise ValueError("G23 report must be a passing ATTESTED readback, not a certificate")
    mission_id = report.get("mission_id")
    if not isinstance(mission_id, str) or not re.fullmatch(r"UF-PROJ-[0-9]{4,}", mission_id):
        raise ValueError("G23 report mission ID is malformed")
    key_id = report.get("report_signature", {}).get("key_id")
    if not isinstance(key_id, str) or key_id not in trust_store:
        raise ValueError("G23 signer key is absent from the supplied M17 trust store")
    os.environ["UF_M17_TRUSTED_RSA_KEYS"] = json.dumps(trust_store, sort_keys=True, separators=(",", ":"))
    manifest_sha = report.get("functional_receipt", {}).get("sha256")
    candidate = report.get("candidate_commit")
    if not isinstance(manifest_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", manifest_sha):
        raise ValueError("G23 report has no manifest digest")
    if not isinstance(candidate, str) or not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise ValueError("G23 report has no candidate commit")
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
    }
    authorization = {
        "approved": True,
        "mission_id": mission_id,
        "engine_ids": ["M17"],
        "authorization_id": "UF-G23-EXTERNAL-ATTESTATION-VERIFY",
    }
    receipt = execute_engine("M17", mission_id, payload, authorization)
    result = receipt.get("result", {})
    if (result.get("certification_decision") != "ELIGIBLE_FOR_INDEPENDENT_REVIEW"
            or result.get("certification_status") != "NOT_CERTIFIED"
            or result.get("independent_validation_report_signature_verified") is not True
            or result.get("independent_validation_trusted_key_id") != key_id
            or result.get("independent_validation_report_sha256") != report.get("report_sha256")):
        raise ValueError("M17 did not verify the exact G23 attestation for independent review")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--g23-report", type=Path, required=True)
    parser.add_argument("--g23-trust-store", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = load_object(args.g23_report, "G23 report")
    trust_store = load_object(args.g23_trust_store, "G23 trust store")
    if len(trust_store) > 32:
        raise SystemExit("G23 trust store may contain at most 32 keys")
    receipt = verify_g23_with_m17(report, trust_store)
    if args.out.is_symlink():
        raise SystemExit("M17 receipt output cannot be a symlink")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "engine_id": receipt["engine_id"],
        "mission_id": receipt["mission_id"],
        "result": receipt["result"]["result"],
        "certification_decision": receipt["result"]["certification_decision"],
        "trusted_g23_key_id": receipt["result"]["independent_validation_trusted_key_id"],
        "receipt_sha256": receipt["receipt_sha256"],
        "certification_status": receipt["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
