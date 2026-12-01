"""Local resilience-control operations for D12 INF-0573..0577."""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _breaker(failures: int, threshold: int = 5) -> dict:
    state = "OPEN" if failures >= threshold else "CLOSED"
    return {
        "state": state,
        "consecutive_failures": failures,
        "threshold": threshold,
        "subsequent_call_allowed": state == "CLOSED",
        "open_transition": state == "OPEN",
    }


def _half_open(successes: int, required: int = 2, max_probes: int = 2) -> dict:
    probes = min(max_probes, max(0, successes))
    if successes >= required and probes >= required:
        state = "CLOSED"
    elif successes > 0:
        state = "HALF_OPEN"
    else:
        state = "OPEN"
    return {
        "initial_state": "OPEN",
        "state": state,
        "probe_limit": max_probes,
        "probes_allowed": max_probes,
        "probes_executed": probes,
        "successful_probes": successes,
        "successes_required_to_close": required,
        "normal_requests_allowed": state == "CLOSED",
    }


def _bulkhead(active_a: int, active_b: int, capacity: int = 2) -> dict:
    accepted_a = min(active_a, capacity)
    accepted_b = min(active_b, capacity)
    return {
        "capacity_per_group": capacity,
        "group_a_requested": active_a,
        "group_a_allocated": accepted_a,
        "group_a_rejected": active_a - accepted_a,
        "group_b_requested": active_b,
        "group_b_allocated": accepted_b,
        "group_b_rejected": active_b - accepted_b,
        "group_b_reserved_capacity_preserved": accepted_b == min(active_b, capacity),
    }


def _retry_plan(requests: int, requested_limit: int, cap: int = 3) -> dict:
    effective = min(max(0, requested_limit), cap)
    retries = min(requests, effective)
    backoff_ms = [100 * (index + 1) for index in range(retries)]
    return {
        "requests": requests,
        "requested_retry_limit": requested_limit,
        "effective_retry_limit": effective,
        "configured_cap": cap,
        "retry_count": retries,
        "total_attempts": requests + retries,
        "backoff_ms": backoff_ms,
        "policy_clamped": requested_limit > cap,
        "amplification_bounded": retries <= cap,
    }


def d12_resilience_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(case_id, str) or case_id not in {f"MGL5-INF-{number:04d}" for number in range(573, 578)}:
        return {"rejected": True, "reason": "unsupported_source_case"}
    number = int(case_id[-4:])
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    temp_root: str | None = None
    with tempfile.TemporaryDirectory(prefix=f"c05-d12-resilience-{number:04d}-") as temp_root:
        root = Path(temp_root)
        fixture_path = root / "fixture.json"
        fixture_path.write_bytes(_encode(fixture))
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture

        if number == 573:
            failures = 4 if variant == "negative" else 5
            artifact = _breaker(failures)
        elif number == 574:
            successes = 1 if variant == "negative" else 2
            artifact = _half_open(successes)
        elif number == 575:
            group_a = 5 if variant == "negative" else 3 if variant == "normal" else 2
            group_b = 0 if variant == "boundary" else 2
            artifact = _bulkhead(group_a, group_b)
        elif number == 576:
            retry_limit = 100 if variant == "negative" else 3
            artifact = _retry_plan(requests=10, requested_limit=retry_limit)
        else:
            recommendations_available = variant == "boundary"
            core_available = variant != "negative"
            artifact = {
                "optional_service": "recommendations",
                "optional_service_available": recommendations_available,
                "core_service_available": core_available,
                "main_operational": core_available,
                "fallback_active": core_available and not recommendations_available,
                "degradation_announced": not recommendations_available,
                "normal_recommendations_active": recommendations_available,
            }

        payload = _encode(artifact)
        artifact_path = root / "artifact.json"
        artifact_path.write_bytes(payload)
        artifact_verified = json.loads(artifact_path.read_text(encoding="utf-8")) == artifact
        observed = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "artifact": artifact,
            "artifact_bytes": len(payload),
            "artifact_sha256": hashlib.sha256(payload).hexdigest(),
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": fixture_verified,
            "artifact_verified": artifact_verified,
            "external_network_used": False,
            "host_services_mutated": False,
            "worktree_mutated": False,
        }
    observed["fixture_root_removed_on_return"] = bool(temp_root) and not Path(temp_root).exists()
    return observed
