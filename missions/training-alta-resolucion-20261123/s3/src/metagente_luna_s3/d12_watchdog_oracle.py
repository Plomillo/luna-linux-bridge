"""Independent oracle for D12 liveness and starvation cases INF-0581..0590."""
from __future__ import annotations

import hashlib
import json
import re


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _has_cycle(graph: dict[str, list[str]]) -> bool:
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        if any(visit(target) for target in graph.get(node, [])):
            return True
        visiting.remove(node)
        visited.add(node)
        return False

    return any(visit(node) for node in graph)


def d12_watchdog_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-058[1-9]|MGL5-INF-0590", case_id):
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

    if number == 581:
        stalled = variant != "negative"
        ok = (
            artifact.get("pid_alive") is True
            and artifact.get("thread_alive_during_probe") is stalled
            and artifact.get("liveness_stalled") is stalled
            and artifact.get("progress_count") == (8 if variant == "negative" else 0)
            and artifact.get("threshold_ms") == 5.0
            and artifact.get("pid_only_would_miss_stall") is stalled
        )
    elif number == 582:
        ready = variant == "boundary"
        missing = [] if ready else ["queue"]
        ok = (
            artifact.get("required_dependencies") == ["database", "queue"]
            and artifact.get("available_dependencies") == (["database", "queue"] if ready else ["database"])
            and artifact.get("missing_dependencies") == missing
            and artifact.get("readiness") is ready
            and artifact.get("traffic_routed") is ready
        )
    elif number == 583:
        graph = artifact.get("wait_for_graph", {})
        cycle = _has_cycle(graph)
        expected = variant != "negative"
        ok = (
            artifact.get("cycle_detected") is cycle
            and cycle is expected
            and artifact.get("threads_released_after_probe") is True
            and artifact.get("bounded_lock_wait_seconds") == 0.5
            and artifact.get("both_waiters_observed") is expected
            and artifact.get("barrier_errors", []) == ([] if expected else [])
        )
    elif number == 584:
        suspected = variant != "negative"
        age_ms = artifact.get("heartbeat_age_ms", 1e9)
        age_valid = age_ms > 8.0 if suspected else age_ms <= 8.0
        ok = (
            artifact.get("heartbeat_count", 0) > 0
            and artifact.get("timeout_ms") == 8.0
            and artifact.get("worker_suspected") is suspected
            and age_valid
        )
    elif number == 585:
        stalled = variant != "negative"
        ok = (
            artifact.get("heartbeat_alive") is True
            and artifact.get("heartbeat_count") == 10
            and artifact.get("progress_count") == (10 if not stalled else 0)
            and artifact.get("queue_age_ms") == 50.0
            and artifact.get("progress_timeout_ms") == 20.0
            and artifact.get("progress_stalled") is stalled
            and artifact.get("false_health_prevented") is True
        )
    elif number == 586:
        drained = variant == "negative"
        ok = (
            artifact.get("enqueued") == 500
            and artifact.get("consumed") == (500 if drained else 0)
            and artifact.get("backlog") == (0 if drained else 500)
            and artifact.get("age_threshold_ms") == 0.0
            and artifact.get("backlog_alert") is (not drained)
        )
    elif number == 587:
        graph = artifact.get("reactivation_graph", {})
        cycle = _has_cycle(graph)
        stopped = variant == "boundary"
        ok = (
            cycle is (variant != "negative")
            and artifact.get("activation_count") == (12 if stopped else 2)
            and artifact.get("activation_limit") == 10
            and artifact.get("limit_stopped_reactivation") is stopped
            and artifact.get("runaway_prevented") is (cycle or stopped)
        )
    elif number == 588:
        timed_out = variant != "negative"
        ok = (
            artifact.get("timed_out") is timed_out
            and artifact.get("terminated") is True
            and artifact.get("started_marker_preserved") is True
            and artifact.get("exit_code") is not None
            and (artifact.get("stdout", "").strip() == "completed" if not timed_out else artifact.get("stdout") == "")
            and artifact.get("timeout_seconds") == (1.0 if not timed_out else 0.02)
        )
    elif number == 589:
        breached = variant == "negative"
        ok = (
            artifact.get("aging_interval_dispatches") == (1000 if breached else 10)
            and artifact.get("sla_dispatch_limit") == 20
            and artifact.get("low_priority_dispatched_at") == (None if breached else 10)
            and artifact.get("sla_breached") is breached
            and artifact.get("fairness_action") == ("SLA_BREACH_DECLARED" if breached else "LOW_PRIORITY_SCHEDULED")
        )
    else:
        starved = variant != "negative"
        ok = (
            artifact.get("max_workers") == 2
            and artifact.get("started_workers") == (2 if starved else 1)
            and artifact.get("queued_task_completed_before_release") is (not starved)
            and artifact.get("pool_starved") is starved
            and (not starved or "wait" in artifact.get("stack_evidence", "").lower())
            and len(artifact.get("released_tasks", [])) == (3 if starved else 2)
        )
    return {"ok": bool(ok), "method": "independent recomputation of watchdog, dependency, queue, fairness and pool invariants"}
