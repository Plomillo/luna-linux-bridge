"""Deny TEO dossier rematerialization before any compiler or executor runs."""
from __future__ import annotations

import json

DENIAL = {
    "incident_id": "TEO-REMATERIALIZATION-20261202",
    "decision": "DENIED",
    "executor_invoked": False,
    "dossiers_written": False,
    "historical_mutation": False,
    "reason": "TEO rematerialization, re-execution and resubmission are forbidden. Historical dossiers stay read-only.",
}


def main() -> int:
    print(json.dumps(DENIAL, sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
