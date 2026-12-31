#!/usr/bin/env python3
"""Concrete C01-C05 adapters used by the CUSTOSZ V12 campaign owner.

C01-C04 consume previously executed, independently signed historical evidence.
C05 executes a source-bound case through the restricted Docker runner and asks
an OS-isolated validator identity to independently adjudicate the result.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(os.environ.get(
    "CUSTOSZ_REPO_ROOT",
    "/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222",
)).resolve()
S3 = ROOT / "missions/training-alta-resolucion-20261123/s3"
RECEIPTS = Path(os.environ.get("CUSTOSZ_RECEIPT_DIR", "/var/lib/custosz/receipts"))
PUBLIC = Path(os.environ.get("CUSTOSZ_VALIDATOR_PUBLIC_DIR", "/etc/custosz-validator/public"))
V12_PYZ = Path(os.environ.get(
    "CUSTOSZV12_PYZ",
    "/home/diegoignacionorambuenamiranda/Luna R4/Ingeniería/CUSTOSZ/CUSTOSZV12.pyz",
))


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _verify_signature(receipt: dict) -> bool:
    try:
        validator_id = receipt["validator_id"]
        public_key = PUBLIC / f"{validator_id}.pem"
        if not public_key.is_file():
            return False
        material = {k: v for k, v in receipt.items() if k not in {"receipt_sha256", "signature"}}
        payload = _canonical(material)
        if _sha(payload) != receipt.get("receipt_sha256"):
            return False
        signature = base64.b64decode(receipt["signature"], validate=True)
        import tempfile
        with tempfile.TemporaryDirectory(prefix="custosz-adapter-verify-") as td:
            raw = Path(td) / "payload.bin"
            sig = Path(td) / "signature.bin"
            raw.write_bytes(payload)
            sig.write_bytes(signature)
            result = subprocess.run([
                "openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
                "-rawin", "-in", str(raw), "-sigfile", str(sig),
            ], capture_output=True, timeout=15, check=False)
            return result.returncode == 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def execute_historical_evidence(condition_id: str) -> dict:
    """Load immutable historical evidence; this does not rerun C01-C04 operations."""
    if condition_id not in {"C01", "C02", "C03", "C04"}:
        raise ValueError("HISTORICAL_CONDITION_NOT_SUPPORTED")
    path = RECEIPTS / f"{condition_id}.json"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    if receipt.get("executor_id") != f"CUSTOSZ_V12_{condition_id}_EXECUTOR_V1":
        raise ValueError("HISTORICAL_EXECUTOR_IDENTITY_MISMATCH")
    if receipt.get("validator_id") != f"CUSTOSZ_V12_{condition_id}_VALIDATOR_V1":
        raise ValueError("HISTORICAL_VALIDATOR_IDENTITY_MISMATCH")
    if receipt.get("verdict") != "PASS" or receipt.get("independent_validation") is not True:
        raise ValueError("HISTORICAL_RECEIPT_NOT_PASS")
    return receipt


def validate_historical_evidence(condition_id: str, receipt: dict) -> dict:
    if condition_id not in {"C01", "C02", "C03", "C04"}:
        raise ValueError("HISTORICAL_CONDITION_NOT_SUPPORTED")
    if not _verify_signature(receipt):
        raise ValueError("HISTORICAL_RECEIPT_SIGNATURE_INVALID")
    return {"status": "PASS", "condition_id": condition_id, "receipt_sha256": receipt["receipt_sha256"]}


def execute_c05_case(plan: dict, case_id: str, evidence_root: Path, timeout_seconds: int, sandbox_image: str) -> dict:
    sys.path.insert(0, str(S3 / "src"))
    sys.path.insert(0, str(S3 / "scripts"))
    from execute_c05_population import execute_plan, plan_errors
    errors = plan_errors(plan, case_id)
    if errors:
        raise ValueError("C05_SOURCE_BOUND_PLAN_REJECTED:" + ",".join(errors))
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", sandbox_image):
        raise ValueError("C05_SANDBOX_IMAGE_ID_INVALID")
    return execute_plan(plan, case_id, evidence_root, timeout_seconds, sandbox_image)


def validate_c05_case(case_id: str, ledger_path: Path, evidence_root: Path) -> dict:
    request = {
        "case_id": case_id,
        "repo": str(ROOT),
        "ledger": str(ledger_path),
        "evidence_root": str(evidence_root),
        "pyz": str(V12_PYZ),
    }
    validator_script = S3 / "runtime" / "custoszv12" / "c05_validator_cli.py"
    command = ["sudo", "-n", "-u", "custosz-validator", "--", sys.executable,
               str(validator_script), "--stdin-request"]
    result = subprocess.run(command, input=json.dumps(request), capture_output=True,
                            text=True, timeout=180, check=False)
    if result.returncode != 0:
        raise RuntimeError("C05_INDEPENDENT_VALIDATOR_FAILED:" + (result.stderr or result.stdout)[-4000:])
    receipt = json.loads(result.stdout)
    if receipt.get("verdict") != "PASS" or receipt.get("executor_id") == receipt.get("validator_id"):
        raise RuntimeError("C05_INDEPENDENT_VALIDATOR_RECEIPT_INVALID")
    if not _verify_signature(receipt):
        raise RuntimeError("C05_INDEPENDENT_VALIDATOR_SIGNATURE_INVALID")
    return receipt
