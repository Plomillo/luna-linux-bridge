#!/usr/bin/env python3
"""Fail-closed validator for UF's certified-baseline declaration."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
EXPECTED_RELEASE = "9ff3a30cdb369b821b839a1d40ebbe0997b063d5"
EXPECTED_RUNS = {
    "producer_workflow_run": 46474822975,
    "independent_validation_workflow_run": 46475104701,
    "g24_certification_workflow_run": 46475307259,
}
EXPECTED_ARTIFACT = {
    "id": 15405166848,
    "name": "uf-g24-certified-release-chain",
    "sha256": "0cad3b33bbfbf1368fb8e89baaa80ad3b42e0956e248f212d120090bdee7f2b1",
}


def validate_manifest(data: dict) -> list[str]:
    errors: list[str] = []
    if data.get("certification_status") != "certified":
        errors.append("certification_status must be certified")
    evidence = data.get("certification_evidence")
    if not isinstance(evidence, dict):
        return errors + ["certification_evidence object is required"]
    scope = evidence.get("scope", "")
    if "baseline release only" not in scope or "does not propagate" not in scope:
        errors.append("certification scope must restrict status to baseline and forbid propagation")
    commit = evidence.get("release_commit", "")
    if not HEX40.fullmatch(commit):
        errors.append("release_commit must be a 40-character lowercase SHA")
    elif commit != EXPECTED_RELEASE:
        errors.append("release_commit differs from the certified baseline identity")
    for key, expected in EXPECTED_RUNS.items():
        if evidence.get(key) != expected:
            errors.append(f"{key} differs from recorded certification chain")

    artifact = evidence.get("g24_certified_artifact")
    if not isinstance(artifact, dict):
        errors.append("G24 certified artifact evidence is required")
    else:
        if not isinstance(artifact.get("id"), int) or artifact["id"] <= 0:
            errors.append("G24 artifact ID must be a positive integer")
        if artifact.get("name") != EXPECTED_ARTIFACT["name"]:
            errors.append("G24 artifact name mismatch")
        if not HEX64.fullmatch(artifact.get("sha256", "")):
            errors.append("G24 artifact SHA-256 malformed")
        if artifact != EXPECTED_ARTIFACT:
            errors.append("G24 artifact evidence differs from certified baseline record")
    if evidence.get("evidence_record") != "UNIVERSAL_TECHNOLOGY_FACTORY/uf.manifest.json":
        errors.append("evidence_record must bind to this canonical manifest")
    if "does not claim remote artifact retrieval" not in evidence.get("verification_policy", ""):
        errors.append("verification policy must disclose that remote artifact retrieval is not asserted")
    if data.get("implementation_status") != "in_progress":
        errors.append("implementation_status must remain independent of baseline certification")
    policies = data.get("policies", {})
    if policies.get("no_automatic_certification_propagation") is not True:
        errors.append("no_automatic_certification_propagation policy must be true")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("uf.manifest.json"))
    args = parser.parse_args()
    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"UF_CERTIFICATION_VALIDATION=FAIL: cannot read manifest: {exc}")
        return 2
    errors = validate_manifest(data)
    if errors:
        print("UF_CERTIFICATION_VALIDATION=FAIL")
        for error in errors:
            print(f"- {error}")
        return 1
    raw = args.manifest.read_bytes()
    print("UF_CERTIFICATION_VALIDATION=PASS")
    print(f"BASELINE_RELEASE={data['certification_evidence']['release_commit']}")
    print(f"MANIFEST_SHA256={hashlib.sha256(raw).hexdigest()}")
    print("SCOPE=BASELINE_ONLY; C05-C26_CERTIFICATION_NOT_PROPAGATED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
