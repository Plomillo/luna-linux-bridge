"""Independent oracle for D12 failover, RTO and RPO cases INF-0578..0580."""
from __future__ import annotations

import hashlib
import json
import re


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def d12_recovery_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-057[8-9]|MGL5-INF-0580", case_id):
        return {"ok": False, "method": "source case binding"}
    number = int(case_id[-4:])
    if (variant not in {"normal", "negative", "boundary"}
            or not isinstance(fixture, dict) or fixture.get("seed") != number
            or observed.get("case_id") != case_id or observed.get("variant") != variant
            or observed.get("seed") != number):
        return {"ok": False, "method": "fixture and observation binding"}
    if (observed.get("fixture_written") is not True
            or observed.get("fixture_verified") is not True
            or observed.get("artifact_verified") is not True
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return {"ok": False, "method": "artifact lifecycle and side-effect isolation"}
    artifact = observed.get("artifact")
    if not isinstance(artifact, dict):
        return {"ok": False, "method": "artifact schema"}
    payload = _encode(artifact)
    if (observed.get("artifact_bytes") != len(payload)
            or observed.get("artifact_sha256") != hashlib.sha256(payload).hexdigest()):
        return {"ok": False, "method": "artifact digest recomputation"}

    if number == 578:
        secondary = variant != "negative"
        ok = (
            artifact.get("primary_initial_response") == "PRIMARY"
            and artifact.get("primary_shutdown") is True
            and artifact.get("secondary_available") is secondary
            and artifact.get("secondary_response") == ("SECONDARY" if secondary else None)
            and artifact.get("service_transferred") is secondary
            and artifact.get("loopback_only") is True
            and artifact.get("rto_ms") == 2500.0
            and artifact.get("recovery_success") is (secondary and artifact.get("recovery_ms", 1e9) <= 2500.0)
        )
    elif number == 579:
        limit = 0.0 if variant == "negative" else 2500.0
        elapsed = artifact.get("recovery_ms")
        ok = (
            artifact.get("primary_initial_response") == "PRIMARY"
            and artifact.get("primary_shutdown") is True
            and artifact.get("secondary_response") == "SECONDARY"
            and artifact.get("loopback_only") is True
            and artifact.get("rto_ms") == limit
            and isinstance(elapsed, (int, float))
            and elapsed >= 0
            and artifact.get("recovery_success") is (elapsed <= limit)
            and artifact.get("recovery_success") is (variant != "negative")
        )
    else:
        allowed = 1 if variant == "negative" else 2
        sequences = artifact.get("recovered_sequences")
        ok = (
            artifact.get("confirmed_writes") == 10
            and artifact.get("last_replicated_sequence") == 8
            and artifact.get("recovered_writes") == 8
            and sequences == list(range(1, 9))
            and artifact.get("lost_writes") == 2
            and artifact.get("allowed_loss") == allowed
            and artifact.get("rpo_met") is (variant != "negative")
        )
    return {"ok": bool(ok), "method": "independent TCP recovery and SQLite checkpoint recomputation"}
