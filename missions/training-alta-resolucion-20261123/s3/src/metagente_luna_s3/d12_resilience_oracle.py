"""Independent oracle for D12 resilience cases INF-0573..0577."""
from __future__ import annotations

import hashlib
import json
import re


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def d12_resilience_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-057[3-7]", case_id):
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
        return {"ok": False, "method": "evidence lifecycle and side-effect isolation"}
    artifact = observed.get("artifact")
    if not isinstance(artifact, dict):
        return {"ok": False, "method": "artifact schema"}
    payload = _encode(artifact)
    if (observed.get("artifact_bytes") != len(payload)
            or observed.get("artifact_sha256") != hashlib.sha256(payload).hexdigest()):
        return {"ok": False, "method": "artifact digest recomputation"}

    if number == 573:
        failures = artifact.get("consecutive_failures")
        expected = 4 if variant == "negative" else 5
        opened = isinstance(failures, int) and failures >= 5
        ok = (
            failures == expected
            and artifact.get("threshold") == 5
            and artifact.get("state") == ("OPEN" if opened else "CLOSED")
            and artifact.get("open_transition") is opened
            and artifact.get("subsequent_call_allowed") is (not opened)
        )
    elif number == 574:
        successes = 1 if variant == "negative" else 2
        state = "CLOSED" if successes >= 2 else "HALF_OPEN"
        ok = (
            artifact.get("initial_state") == "OPEN"
            and artifact.get("probe_limit") == 2
            and artifact.get("probes_allowed") == 2
            and artifact.get("probes_executed") == successes
            and artifact.get("successful_probes") == successes
            and artifact.get("successes_required_to_close") == 2
            and artifact.get("state") == state
            and artifact.get("normal_requests_allowed") is (state == "CLOSED")
        )
    elif number == 575:
        a_requested = 5 if variant == "negative" else 3 if variant == "normal" else 2
        b_requested = 0 if variant == "boundary" else 2
        a_allocated, b_allocated = min(a_requested, 2), min(b_requested, 2)
        ok = (
            artifact.get("capacity_per_group") == 2
            and artifact.get("group_a_requested") == a_requested
            and artifact.get("group_a_allocated") == a_allocated
            and artifact.get("group_a_rejected") == a_requested - a_allocated
            and artifact.get("group_b_requested") == b_requested
            and artifact.get("group_b_allocated") == b_allocated
            and artifact.get("group_b_rejected") == b_requested - b_allocated
            and artifact.get("group_b_reserved_capacity_preserved") is (b_allocated == b_requested)
        )
    elif number == 576:
        retry_limit = 100 if variant == "negative" else 3
        effective = min(retry_limit, 3)
        retries = min(10, effective)
        expected_backoff = [min(100 * (2 ** index), 5000) for index in range(retries)]
        ok = (
            artifact.get("requests") == 10
            and artifact.get("requested_retry_limit") == retry_limit
            and artifact.get("effective_retry_limit") == effective
            and artifact.get("configured_cap") == 3
            and artifact.get("retry_count") == retries
            and artifact.get("total_attempts") == 10 + retries
            and artifact.get("backoff_ms") == expected_backoff
            and artifact.get("policy_clamped") is (retry_limit > 3)
            and artifact.get("amplification_bounded") is True
        )
    else:
        optional_up = variant == "boundary"
        core_up = variant != "negative"
        degraded = core_up and not optional_up
        ok = (
            artifact.get("optional_service") == "recommendations"
            and artifact.get("optional_service_available") is optional_up
            and artifact.get("core_service_available") is core_up
            and artifact.get("main_operational") is core_up
            and artifact.get("fallback_active") is degraded
            and artifact.get("degradation_announced") is (not optional_up)
            and artifact.get("normal_recommendations_active") is optional_up
        )
    return {"ok": bool(ok), "method": "independent recomputation of breaker, probe, bulkhead, retry and degradation invariants"}
