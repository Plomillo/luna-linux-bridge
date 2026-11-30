#!/usr/bin/env python3
"""Verify GitHub Actions keyless artifact attestations with the GitHub CLI.

No AWS account, KMS key, repository secret, or persistent signing key is used.
The signer workflow is pinned by path and the subject digest is recomputed from
the exact bytes being evaluated.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

PREDICATE_TYPE = "https://slsa.dev/provenance/v1"


class GitHubAttestationError(ValueError):
    pass


def verify_github_artifact_attestation(
    artifact: Path,
    repository: str,
    signer_workflow: str,
    source_ref: str = "refs/heads/main",
) -> dict[str, Any]:
    artifact = Path(artifact)
    if artifact.is_symlink() or not artifact.is_file():
        raise GitHubAttestationError("attested subject must be a regular non-symlink file")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise GitHubAttestationError("repository must be owner/name")
    if not signer_workflow or signer_workflow.startswith("/") or ".." in Path(signer_workflow).parts:
        raise GitHubAttestationError("signer workflow path is invalid")
    if source_ref != "refs/heads/main":
        raise GitHubAttestationError("authority attestations must originate from refs/heads/main")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise GitHubAttestationError("GH_TOKEN or GITHUB_TOKEN is required for attestation verification")
    subject_sha256 = hashlib.sha256(artifact.read_bytes()).hexdigest()
    expected_signer = f"{repository}/{signer_workflow}"
    command = [
        "gh", "attestation", "verify", str(artifact),
        "--repo", repository,
        "--signer-workflow", expected_signer,
        "--source-ref", source_ref,
        "--predicate-type", PREDICATE_TYPE,
        "--format", "json",
    ]
    try:
        completed = subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=120,
            env={**os.environ, "GH_TOKEN": token},
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise GitHubAttestationError(
            f"GitHub attestation verification failed ({type(exc).__name__})"
        ) from exc
    try:
        records = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise GitHubAttestationError("gh attestation verify returned invalid JSON") from exc
    if not isinstance(records, list) or not records:
        raise GitHubAttestationError("gh attestation verify returned no verified attestations")
    matched = False
    for record in records:
        verification = record.get("verificationResult") if isinstance(record, dict) else None
        if not isinstance(verification, dict):
            continue
        statement = verification.get("statement")
        if not isinstance(statement, dict) or statement.get("predicateType") != PREDICATE_TYPE:
            continue
        subjects = statement.get("subject")
        if not isinstance(subjects, list):
            continue
        for subject in subjects:
            digests = subject.get("digest") if isinstance(subject, dict) else None
            if isinstance(digests, dict) and digests.get("sha256") == subject_sha256:
                signature = verification.get("signature")
                if not isinstance(signature, dict) or not isinstance(signature.get("certificate"), dict):
                    raise GitHubAttestationError("verified attestation has no Sigstore signing certificate readback")
                matched = True
                break
        if matched:
            break
    if not matched:
        raise GitHubAttestationError("verified attestation does not bind the exact artifact SHA-256")
    return {
        "schema_version": "1.0",
        "verification_status": "VERIFIED",
        "provider": "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS",
        "repository": repository,
        "signer_workflow": expected_signer,
        "source_ref": source_ref,
        "predicate_type": PREDICATE_TYPE,
        "subject_sha256": subject_sha256,
    }
