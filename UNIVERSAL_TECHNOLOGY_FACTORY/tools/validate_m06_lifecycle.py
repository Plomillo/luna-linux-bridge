#!/usr/bin/env python3
"""Exercise M06 real artifact store, verify, restore, tombstone, purge and tamper detection."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from runtime.engine_execution import EngineExecutionError, execute_engine


def _artifact(name: str, data: bytes) -> dict[str, str]:
    return {
        "name": name,
        "content_base64": base64.b64encode(data).decode("ascii"),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _call(mission_id: str, authorization: dict, operation: str, store_id: str, **extra):
    return execute_engine(
        "M06", mission_id,
        {"operation": operation, "store_id": store_id, **extra},
        authorization,
    )


def run(evidence_out: Path) -> dict:
    mission_id = "UF-PROJ-9904"
    authorization = {
        "approved": True,
        "mission_id": mission_id,
        "engine_ids": ["M06"],
        "authorization_id": "UF-M06-CI-AUTH-001",
        "permissions": ["ARTIFACT_PURGE"],
    }
    with tempfile.TemporaryDirectory(prefix="uf-live-m06-") as temp:
        root = Path(temp) / "artifact-store"
        os.environ["UF_ARTIFACT_STORE_ROOT"] = str(root)

        main_store = "m06-main"
        source_a = b"UF M06 artifact lifecycle acceptance\n"
        source_b = b'{"status":"PASS","engine":"M06"}\n'
        stored = _call(
            mission_id, authorization, "STORE_ARTIFACTS", main_store,
            artifacts=[_artifact("bin/app.bin", source_a), _artifact("reports/test.json", source_b)],
        )
        if stored["result"].get("lifecycle_status") != "STORED" or stored["result"].get("artifact_count") != 2:
            raise RuntimeError("M06 STORE_ARTIFACTS failed")
        verified = _call(mission_id, authorization, "VERIFY_ARTIFACTS", main_store)
        if verified["result"].get("integrity_status") != "PASS":
            raise RuntimeError("M06 VERIFY_ARTIFACTS failed")
        listed = _call(mission_id, authorization, "LIST_ARTIFACTS", main_store)
        if listed["result"].get("tombstoned") is not False or len(listed["result"].get("artifacts", [])) != 2:
            raise RuntimeError("M06 LIST_ARTIFACTS failed")
        restored = _call(
            mission_id, authorization, "RESTORE_ARTIFACTS", main_store,
            restore_id="restore-001",
        )
        restored_file = root / "restores" / main_store / "restore-001" / "bin" / "app.bin"
        if restored["result"].get("lifecycle_status") != "RESTORED" or restored_file.read_bytes() != source_a:
            raise RuntimeError("M06 RESTORE_ARTIFACTS failed")
        tombstoned = _call(
            mission_id, authorization, "TOMBSTONE_ARTIFACTS", main_store,
            reason="M06 acceptance lifecycle cleanup",
        )
        if tombstoned["result"].get("lifecycle_status") != "TOMBSTONED":
            raise RuntimeError("M06 TOMBSTONE_ARTIFACTS failed")
        unauthorized = dict(authorization)
        unauthorized["permissions"] = []
        unauthorized_purge_denied = False
        try:
            _call(mission_id, unauthorized, "PURGE_ARTIFACTS", main_store, force=True)
        except EngineExecutionError:
            unauthorized_purge_denied = True
        if not unauthorized_purge_denied:
            raise RuntimeError("M06 allowed physical purge without ARTIFACT_PURGE permission")
        purged = _call(mission_id, authorization, "PURGE_ARTIFACTS", main_store, force=True)
        if (
            purged["result"].get("lifecycle_status") != "PURGED"
            or (root / "stores" / main_store).exists()
            or (root / "restores" / main_store).exists()
            or not (root / "tombstones" / f"{main_store}.json").is_file()
        ):
            raise RuntimeError("M06 PURGE_ARTIFACTS failed to remove original and restore copies")

        tamper_store = "m06-tamper"
        tamper_bytes = b"original-content"
        _call(
            mission_id, authorization, "STORE_ARTIFACTS", tamper_store,
            artifacts=[_artifact("payload.bin", tamper_bytes)],
        )
        (root / "stores" / tamper_store / "payload.bin").write_bytes(b"tampered-content")
        tamper_check = _call(mission_id, authorization, "VERIFY_ARTIFACTS", tamper_store)
        tamper_detected = (
            tamper_check["result"].get("lifecycle_status") == "INTEGRITY_FAILURE"
            and tamper_check["result"].get("integrity_status") == "FAIL"
        )
        if not tamper_detected:
            raise RuntimeError("M06 failed to detect modified artifact bytes")
        _call(mission_id, authorization, "TOMBSTONE_ARTIFACTS", tamper_store, reason="tamper-detection test cleanup")
        _call(mission_id, authorization, "PURGE_ARTIFACTS", tamper_store, force=True)

        report = {
            "schema_version": "1.0",
            "evidence_type": "UF-M06-ARTIFACT-LIFECYCLE-ACCEPTANCE-V1",
            "mission_id": mission_id,
            "acceptance_status": "PASS",
            "source_store_receipt_sha256": stored["receipt_sha256"],
            "verify_receipt_sha256": verified["receipt_sha256"],
            "list_receipt_sha256": listed["receipt_sha256"],
            "restore_receipt_sha256": restored["receipt_sha256"],
            "tombstone_receipt_sha256": tombstoned["receipt_sha256"],
            "purge_receipt_sha256": purged["receipt_sha256"],
            "manifest_sha256": stored["result"]["manifest_sha256"],
            "tamper_detection_receipt_sha256": tamper_check["receipt_sha256"],
            "tamper_detected": tamper_detected,
            "unauthorized_purge_denied": unauthorized_purge_denied,
            "lifecycle_operations": ["STORE_ARTIFACTS", "VERIFY_ARTIFACTS", "LIST_ARTIFACTS", "RESTORE_ARTIFACTS", "TOMBSTONE_ARTIFACTS", "PURGE_ARTIFACTS"],
            "certification_status": "NOT_CERTIFIED",
            "independent_validation": "NOT_PERFORMED",
        }
    encoded = json.dumps(report, sort_keys=True, indent=2) + "\n"
    evidence_out.parent.mkdir(parents=True, exist_ok=True)
    evidence_out.write_text(encoded, encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.evidence_out)
    print(json.dumps({
        "acceptance_status": report["acceptance_status"],
        "lifecycle_operations": report["lifecycle_operations"],
        "tamper_detected": report["tamper_detected"],
        "unauthorized_purge_denied": report["unauthorized_purge_denied"],
        "certification_status": report["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
