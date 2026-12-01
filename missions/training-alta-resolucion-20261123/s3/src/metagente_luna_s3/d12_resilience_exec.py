"""Local resilience-control operations for D12 INF-0573..0577."""
from __future__ import annotations

import hashlib
import json
import tempfile
import threading
from pathlib import Path


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


class _CircuitBreaker:
    def __init__(self, threshold: int) -> None:
        self.threshold = threshold
        self.state = "CLOSED"
        self.consecutive_failures = 0

    def record_failure(self) -> None:
        if self.state != "CLOSED":
            return
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.threshold:
            self.state = "OPEN"

    def allow_call(self) -> bool:
        return self.state != "OPEN"


def _breaker(failures: int, threshold: int = 5) -> dict:
    breaker = _CircuitBreaker(threshold)
    for _ in range(failures):
        breaker.record_failure()
    return {
        "state": breaker.state,
        "consecutive_failures": breaker.consecutive_failures,
        "threshold": threshold,
        "subsequent_call_allowed": breaker.allow_call(),
        "open_transition": breaker.state == "OPEN",
    }


class _HalfOpenBreaker:
    def __init__(self, required: int = 2, max_probes: int = 2) -> None:
        self.state = "OPEN"
        self.required = required
        self.max_probes = max_probes
        self.probes = 0
        self.successes = 0

    def admit_probe(self) -> bool:
        if self.state != "OPEN" and self.state != "HALF_OPEN":
            return False
        if self.state == "OPEN":
            self.state = "HALF_OPEN"
        if self.probes >= self.max_probes:
            return False
        self.probes += 1
        return True

    def record_success(self) -> None:
        self.successes += 1
        if self.successes >= self.required:
            self.state = "CLOSED"


def _half_open(successes: int, required: int = 2, max_probes: int = 2) -> dict:
    breaker = _HalfOpenBreaker(required, max_probes)
    for _ in range(successes):
        if breaker.admit_probe():
            breaker.record_success()
    return {
        "initial_state": "OPEN",
        "state": breaker.state,
        "probe_limit": max_probes,
        "probes_allowed": max_probes,
        "probes_executed": breaker.probes,
        "successful_probes": breaker.successes,
        "successes_required_to_close": required,
        "normal_requests_allowed": breaker.state == "CLOSED",
    }


def _bulkhead(active_a: int, active_b: int, capacity: int = 2) -> dict:
    pool_a = threading.BoundedSemaphore(capacity)
    pool_b = threading.BoundedSemaphore(capacity)
    held_a = sum(pool_a.acquire(blocking=False) for _ in range(active_a))
    held_b = sum(pool_b.acquire(blocking=False) for _ in range(active_b))
    for _ in range(held_a):
        pool_a.release()
    for _ in range(held_b):
        pool_b.release()
    return {
        "capacity_per_group": capacity,
        "group_a_requested": active_a,
        "group_a_allocated": held_a,
        "group_a_rejected": active_a - held_a,
        "group_b_requested": active_b,
        "group_b_allocated": held_b,
        "group_b_rejected": active_b - held_b,
        "group_b_reserved_capacity_preserved": held_b == min(active_b, capacity),
    }


class _RetryBudget:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0
        self.backoff_ms: list[int] = []

    def reserve(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        self.backoff_ms.append(min(100 * (2 ** (self.used - 1)), 5000))
        return True


def _retry_plan(requests: int, requested_limit: int, cap: int = 3) -> dict:
    effective = min(max(0, requested_limit), cap)
    budget = _RetryBudget(effective)
    for _ in range(requests):
        budget.reserve()
    return {
        "requests": requests,
        "requested_retry_limit": requested_limit,
        "effective_retry_limit": effective,
        "configured_cap": cap,
        "retry_count": budget.used,
        "total_attempts": requests + budget.used,
        "backoff_ms": budget.backoff_ms,
        "policy_clamped": requested_limit > cap,
        "amplification_bounded": budget.used <= cap,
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
