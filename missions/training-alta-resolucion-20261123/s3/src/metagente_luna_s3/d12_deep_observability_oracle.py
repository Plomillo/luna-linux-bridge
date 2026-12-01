"""Independent oracle for D12 deep observability and resilience INF-0591..0600."""
from __future__ import annotations

import hashlib
import json
import math
import re


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def d12_deep_observability_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-059[1-9]|MGL5-INF-0600", case_id):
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
        return {"ok": False, "method": "evidence lifecycle and isolation"}
    artifact = observed.get("artifact")
    if not isinstance(artifact, dict):
        return {"ok": False, "method": "artifact schema"}
    encoded = _encode(artifact)
    if (observed.get("artifact_bytes") != len(encoded)
            or observed.get("artifact_sha256") != hashlib.sha256(encoded).hexdigest()):
        return {"ok": False, "method": "artifact digest recomputation"}

    ok = False
    if number == 591:
        samples = artifact.get("samples", [])
        slope = artifact.get("growth_bytes_per_cycle")
        leak = variant == "normal"
        ok = (
            artifact.get("cycles") == 10000
            and len(samples) == 10
            and all(samples[index]["cycle"] < samples[index + 1]["cycle"] for index in range(9))
            and isinstance(slope, (int, float))
            and artifact.get("growth_detected") is (slope > artifact.get("sensitivity_threshold_bytes_per_cycle", math.inf))
            and artifact.get("growth_detected") is leak
            and artifact.get("retained_objects") == (10000 if leak else 0)
        )
    elif number == 592:
        sent = artifact.get("sent")
        lost = artifact.get("lost")
        loss = artifact.get("loss_percent")
        expected_loss = 5.0 if variant != "negative" else 0.0
        ok = (
            sent == 100
            and isinstance(lost, int)
            and math.isclose(loss, 100.0 * lost / sent, abs_tol=1e-9)
            and loss == expected_loss
            and artifact.get("acknowledged") + lost == sent
            and artifact.get("loopback_only") is True
            and artifact.get("receiver_thread_stopped") is True
            and artifact.get("mean_rtt_ms") is not None
            and artifact.get("mean_rtt_ms") < 10.0
        )
    elif number == 593:
        routine = artifact.get("routine_events")
        critical = artifact.get("critical_events")
        routine_percent = artifact.get("routine_sampling_percent")
        critical_percent = artifact.get("critical_retention_percent")
        violation = variant == "negative"
        ok = (
            routine == 1000
            and critical == 30
            and artifact.get("critical_policy") == ("UNSAFE_SAMPLING" if violation else "ALWAYS_RETAIN")
            and artifact.get("critical_policy_violation_detected") is violation
            and (critical_percent < 100.0 if violation else critical_percent == 100.0)
            and 7.0 <= routine_percent <= 13.0
            and artifact.get("total_kept") == artifact.get("routine_kept") + artifact.get("critical_kept")
        )
    elif number == 594:
        bounded = variant != "negative"
        ok = (
            artifact.get("attempted_series") == 5000
            and artifact.get("cardinality_cap") == 100
            and artifact.get("accepted_series") == (100 if bounded else 5000)
            and artifact.get("rejected_series") == (4900 if bounded else 0)
            and artifact.get("bounded") is bounded
            and artifact.get("unbounded_growth_detected") is (not bounded)
        )
    elif number == 595:
        attributed = variant != "negative"
        ok = (
            artifact.get("intervention_applied_to_b") is attributed
            and artifact.get("intervention_applied_to_a") is (variant == "negative")
            and artifact.get("correlation") == ("DEPENDENCY_B_CORRELATED" if attributed else "INSUFFICIENT_EVIDENCE")
            and artifact.get("causality_claimed") is False
            and artifact.get("isolation_experiment_recorded") is True
            and (artifact.get("delta_b_ms", 0) > 4.0 if attributed else artifact.get("delta_b_ms", 1e9) < 4.0)
        )
    elif number == 596:
        incomplete = variant == "negative"
        timeline = artifact.get("timeline", [])
        actions = artifact.get("actions", [])
        events = [row.get("event") for row in timeline]
        ok = (
            artifact.get("incident_id") == "C05-D12-POSTMORTEM-0596"
            and artifact.get("duration_seconds") == 240
            and artifact.get("impact", {}).get("degraded_seconds") == 240
            and (("MITIGATION_APPLIED" not in events and not actions and artifact.get("cause_claimed_confirmed") is True)
                 if incomplete
                 else ("MITIGATION_APPLIED" in events and len(actions) >= 2 and artifact.get("cause_claimed_confirmed") is False and artifact.get("cause_status") == "UNKNOWN"))
            and artifact.get("action_ids_unique") is (not incomplete)
        )
    elif number == 597:
        canary_total = artifact.get("canary_requests")
        errors = artifact.get("error_count")
        rate = artifact.get("error_rate_percent")
        expected_errors = 20 if variant == "negative" else 1 if variant == "boundary" else 0
        rollback = variant == "negative"
        ok = (
            artifact.get("total_requests") == 1000
            and canary_total == 100
            and artifact.get("canary_percent") == 10.0
            and errors == expected_errors
            and math.isclose(rate, 100.0 * errors / canary_total, abs_tol=1e-9)
            and artifact.get("rollback_threshold_percent") == 1.0
            and artifact.get("rollback_triggered") is rollback
            and artifact.get("release_state") == ("ROLLED_BACK" if rollback else "CANARY_HEALTHY")
        )
    elif number == 598:
        stopped = variant != "negative"
        ok = (
            artifact.get("initial_core_status") == "200"
            and artifact.get("initial_canary_status") == "200"
            and artifact.get("canary_stopped") is stopped
            and artifact.get("canary_connection_failures") == (5 if stopped else 0)
            and artifact.get("breaker_threshold") == 5
            and artifact.get("breaker_open") is stopped
            and artifact.get("core_status_after_chaos") == "200"
            and artifact.get("core_protected") is True
            and artifact.get("local_only") is True
        )
    elif number == 599:
        regression = variant == "negative"
        additive = variant == "boundary"
        ok = (
            artifact.get("regression_detected") is regression
            and bool(artifact.get("critical_regressions")) is regression
            and artifact.get("missing") == (["queue_depth"] if regression else [])
            and artifact.get("semantic_changes") == (["http_request_duration_seconds"] if regression else [])
            and artifact.get("additive_noncritical_allowed") is additive
            and ("worker_active" in artifact.get("after", {})) is additive
        )
    else:
        latency_injected = variant != "negative"
        packet = artifact.get("packet_evidence", {})
        cpu = artifact.get("cpu_work", {})
        ok = (
            artifact.get("latency_injected") is latency_injected
            and artifact.get("latency_limit_ms") == 10.0
            and artifact.get("latency_slo_met") is (not latency_injected)
            and artifact.get("packet_loss_percent") == 5.0
            and artifact.get("packet_loss_limit_percent") == 1.0
            and artifact.get("packet_loss_slo_met") is False
            and packet.get("loopback_only") is True
            and packet.get("receiver_thread_stopped") is True
            and artifact.get("worker_removed") is True
            and artifact.get("worker_stopped") is True
            and cpu.get("bounded") is True
            and cpu.get("iterations", 0) > 0
            and artifact.get("all_three_detected") is latency_injected
            and artifact.get("service_slo_met") is False
            and artifact.get("service_declared_noncompliant") is True
        )
    return {"ok": bool(ok), "method": "independent recomputation from measured local experiment artifacts"}
