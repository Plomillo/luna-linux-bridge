"""CUSTOSZ V11 candidate CLI."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from . import ARTIFACT_ID, __version__, PARENT_V10_SHA256, PARENT_V10_SIZE
from .crfu.durable_store import DurableMissionStore


def main() -> int:
    args = sys.argv[1:]
    if args == ["--version"]:
        print(f"{ARTIFACT_ID} {__version__}")
        return 0
    if args == ["status"]:
        print(json.dumps({
            "artifact_id": ARTIFACT_ID, "version": __version__,
            "parent_v10_sha256": PARENT_V10_SHA256,
            "parent_v10_size_bytes": PARENT_V10_SIZE,
            "durable_store": "AVAILABLE",
            "atomic_outbox": True, "fencing_leases": True,
            "certification": "NOT_GRANTED",
            "operational_authorization": "NOT_GRANTED",
            "canonical_promotion": "NOT_AUTHORIZED",
        }, sort_keys=True, indent=2))
        return 0
    if len(args) == 3 and args[0] == "verify-db":
        result = DurableMissionStore(args[1]).verify_integrity()
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0 if result["status"] == "PASS" else 2
    print("usage: CUSTOSZV11.pyz [--version|status|verify-db DATABASE]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
