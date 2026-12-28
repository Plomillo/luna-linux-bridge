"""Verify the per-task Win32 compatibility attestation issued by the V12 host boundary.

The Windows-compatible workload remains inside the restricted Docker container.
The host performs only a Wine version/Win32 canary and exports a hash-bound receipt.
This does not claim a native Windows kernel.
"""
from __future__ import annotations
import hashlib
import json
import os
import pathlib


def _canonical(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def probe_runtime(case_id: str) -> dict:
    path_text = os.environ.get("CUSTOSZ_D18_WINDOWS_RUNTIME_RECEIPT")
    expected_task = os.environ.get("CUSTOSZ_D18_WINDOWS_RUNTIME_TASK_ID")
    if not path_text or not expected_task:
        return {"available": False, "runtime_kind": "UNAVAILABLE", "reason": "v12-host-wine-receipt-or-task-binding-missing"}
    path = pathlib.Path(path_text)
    try:
        attestation = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        return {"available": False, "runtime_kind": "UNAVAILABLE", "reason": f"host-wine-receipt-unreadable:{type(exc).__name__}"}
    if not isinstance(attestation, dict):
        return {"available": False, "runtime_kind": "UNAVAILABLE", "reason": "host-wine-receipt-not-object"}
    supplied = attestation.get("receipt_sha256")
    unsigned = {k: v for k, v in attestation.items() if k != "receipt_sha256"}
    calculated = hashlib.sha256(_canonical(unsigned)).hexdigest()
    checks = {
        "schema": attestation.get("schema") == "custoszv12.d18.host-win32-attestation.v1",
        "case_id": attestation.get("case_id") == case_id == "MGL5-INF-0855",
        "task_id": attestation.get("task_id") == expected_task,
        "runtime_kind": attestation.get("runtime_kind") == "WINE_WIN32_COMPATIBILITY",
        "version_exit_code": attestation.get("version_exit_code") == 0,
        "version_output": isinstance(attestation.get("version_output"), str) and "Microsoft Windows" in attestation.get("version_output", ""),
        "marker_exit_code": attestation.get("marker_exit_code") == 0,
        "marker_output": "LOUKSNA_WINDOWS_RUNTIME_OK" in str(attestation.get("marker_output", "")),
        "native_windows_claim": attestation.get("native_windows_kernel") is False,
        "digest": isinstance(supplied, str) and supplied == calculated,
    }
    available = all(checks.values())
    return {
        "available": available,
        "runtime_kind": "WINE_WIN32_COMPATIBILITY" if available else "UNAVAILABLE",
        "reason": None if available else "host-win32-attestation-check-failed",
        "checks": checks,
        "receipt_sha256": calculated,
        "attestation": attestation,
        "scope_notice": "Wine Win32 compatibility validated on LOUKSNA host; not a native Windows kernel.",
    }
