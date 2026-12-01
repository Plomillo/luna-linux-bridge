"""Independent D12 observability and resilience adjudicator."""
from __future__ import annotations

import hashlib
import json
import math
import statistics


def _quantile(values: list[int], q: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(q * len(ordered)) - 1)]


def _slope(values: list[float]) -> float:
    count = len(values)
    mean_x = (count - 1) / 2
    mean_y = statistics.fmean(values)
    numerator = sum((index - mean_x) * (value - mean_y) for index, value in enumerate(values))
    denominator = sum((index - mean_x) ** 2 for index in range(count))
    return numerator / denominator if denominator else 0.0


def observability_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        return {"ok": False, "method": "source identifier"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"ok": False, "method": "source identifier"}
    if not 551 <= number <= 600 or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"ok": False, "method": "source seed binding"}
    if observed.get("case_id") != case_id or observed.get("variant") != variant or observed.get("seed") != number:
        return {"ok": False, "method": "case and variant binding"}
    if (observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("real_secrets_used") is not False):
        return {"ok": False, "method": "external-effect and secret isolation"}
    if (observed.get("fixture_is_disposable") is not True
            or observed.get("fixture_written") is not True
            or observed.get("fixture_verified") is not True
            or observed.get("fixture_root_removed_on_return") is not True):
        return {"ok": False, "method": "disposable fixture lifecycle"}
    digest_payload = {
        key: value for key, value in observed.items()
        if key not in {"fixture_sha256", "worktree_mutated", "fixture_root_removed_on_return"}
    }
    expected_digest = hashlib.sha256(
        json.dumps(digest_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if observed.get("fixture_sha256") != expected_digest:
        return {"ok": False, "method": "fixture output digest recomputation"}
    if observed.get("worktree_mutated") is not False:
        return {"ok": False, "method": "no persistent repository mutation"}

    ok = False
    if number == 551:
        record = observed.get("record", {})
        expected_invalid = ["level"] if variant == "negative" else []
        ok = (observed.get("json_valid") is True and observed.get("invalid_fields") == expected_invalid
              and observed.get("types_valid") is (variant != "negative")
              and observed.get("accepted") is (variant != "negative")
              and set(record) == {"timestamp", "level", "service", "trace_id"})
    elif number == 552:
        ok = (observed.get("secret_is_synthetic") is True
              and observed.get("secret_persisted") is False
              and bool(observed.get("persisted_sha256"))
              and (observed.get("redaction_applied") is True if variant != "boundary" else True))
    elif number == 553:
        ok = (observed.get("span_count") == 3
              and observed.get("single_trace") is (variant != "negative")
              and observed.get("missing_services") == [])
    elif number == 554:
        ok = (observed.get("parent_links_valid") is (variant != "negative")
              and bool(observed.get("orphan_children")) is (variant == "negative")
              and (len(observed.get("spans", [])) == 1 if variant == "boundary" else True))
    elif number == 555:
        expected = 99 if variant == "negative" else 100
        ok = (observed.get("successful_operations") == expected
              and observed.get("counter_value") == expected
              and observed.get("counter_exact") is (variant != "negative")
              and observed.get("mismatch_detected") is (variant == "negative"))
    elif number == 556:
        expected = 1 if variant == "negative" else 0
        ok = (observed.get("gauge_after_close") == expected
              and observed.get("returned_to_baseline") is (variant != "negative")
              and observed.get("leaked_connections") == expected)
    elif number == 557:
        samples = [10] * 500 + [50] * 300 + [150] * 150 + [300] * 50
        if variant == "negative":
            samples[-50:] = [900] * 50
        elif variant == "boundary":
            samples = [1]
        buckets = [50, 100, 200, 500]
        counts = {str(bound): sum(value <= bound for value in samples) for bound in buckets}
        counts["+Inf"] = len(samples)
        ok = (observed.get("sample_count") == len(samples)
              and observed.get("bucket_counts") == counts
              and observed.get("p50") == _quantile(samples, 0.5)
              and observed.get("p95") == _quantile(samples, 0.95)
              and observed.get("p99") == _quantile(samples, 0.99))
    elif number in {558, 594}:
        limit = 100
        expected = 10_000 if variant == "negative" else (1 if variant == "boundary" else 5_000)
        ok = (observed.get("attempted_cardinality") == expected
              and observed.get("accepted_series") == min(expected, limit)
              and observed.get("rejected_series") == max(0, expected - limit)
              and observed.get("cardinality_limit_enforced") is True
              and observed.get("explosion_prevented") is (variant != "boundary"))
    elif number == 559:
        expected_state = "ABSENT" if variant == "normal" else "PRESENT_ZERO"
        ok = (observed.get("metric_state") == expected_state
              and observed.get("dashboard_value") == ("NO_DATA" if expected_state == "ABSENT" else "0")
              and observed.get("missing_distinguished_from_zero") is True)
    elif number == 560:
        ok = (observed.get("clock_offset_seconds") == (3600 if variant == "negative" else 0 if variant == "boundary" else 300)
              and observed.get("causal_order") == ["A", "B", "C"]
              and observed.get("causality_uses_untrusted_wall_clock") is False
              and observed.get("clock_anomaly_detected") is (variant != "boundary"))
    elif number == 561:
        successes, failures = (98, 2) if variant == "negative" else ((1, 0) if variant == "boundary" else (99, 1))
        total = successes + failures
        ok = (observed.get("denominator") == total
              and observed.get("availability_percent") == successes / total * 100)
    elif number == 562:
        expected = 50 if variant == "negative" else (1 if variant == "boundary" else 75)
        ok = (observed.get("threshold_ms") == 200 and observed.get("sample_count") == (1 if variant == "boundary" else 100)
              and observed.get("within_threshold") == expected
              and observed.get("percentage_within_threshold") == expected / (1 if variant == "boundary" else 100) * 100
              and observed.get("window_defined") is True)
    elif number == 563:
        window = 43_200
        budget = window * 0.001
        outage = 50 if variant == "negative" else (43 if variant == "boundary" else 40)
        ok = (observed.get("window_minutes") == window
              and observed.get("error_budget_minutes") == budget
              and observed.get("outage_minutes") == outage
              and observed.get("budget_exceeded") is (outage > budget)
              and abs(observed.get("availability_percent", 0) - ((window - outage) / window * 100)) < 1e-12)
    elif number == 564:
        consumed = 50 if variant == "normal" else (43.2 if variant == "boundary" else 40)
        exceeded = consumed > 43.2
        ok = (observed.get("consumed_minutes") == consumed
              and observed.get("budget_exceeded") is exceeded
              and observed.get("alert_fired") is exceeded
              and observed.get("release_frozen") is exceeded)
    elif number == 565:
        duration = 4 if variant == "negative" else (5 if variant == "boundary" else 6)
        value = 90 if variant != "boundary" else 80
        fired = value >= 80 and duration >= 5
        ok = (observed.get("observed_percent") == value
              and observed.get("duration_minutes") == duration
              and observed.get("alert_fired") is fired
              and (bool(observed.get("alert_labels")) is fired))
    elif number == 566:
        expected_notifications = 2 if variant == "normal" else 0
        expected_transitions = 3 if variant == "normal" else 0
        expected_state = "FIRING" if variant == "normal" else "NORMAL"
        ok = (observed.get("notification_count") == expected_notifications
              and observed.get("state_transitions") == expected_transitions
              and observed.get("final_state") == expected_state)
    elif number == 567:
        event_minute = 21 if variant == "negative" else (20 if variant == "boundary" else 15)
        suppressed = 10 <= event_minute < 20
        ok = (observed.get("event_minute") == event_minute
              and observed.get("notification_suppressed") is suppressed
              and observed.get("silence_audited") is True
              and observed.get("audit_actor") == "fixture-operator")
    elif number == 568:
        orphan = variant != "boundary"
        ok = (observed.get("orphan_detected") is orphan
              and observed.get("activation_blocked") is orphan
              and observed.get("alert_activated") is (not orphan))
    elif number == 569:
        cpu = 99 if variant != "boundary" else 50
        diagnosis = "AMBIGUOUS" if variant == "negative" else ("CPU_SATURATION" if variant == "normal" else "NOT_SATURATED")
        ok = (observed.get("cpu_percent") == cpu
              and observed.get("diagnosis") == diagnosis
              and observed.get("network_causality_unproven") is (variant == "negative"))
    elif number == 570:
        requested = 80 if variant == "negative" else (64 if variant == "boundary" else 60)
        blocked_before_overrun = requested >= 64 and variant != "negative"
        ok = (observed.get("requested_mb") == requested
              and observed.get("memory_limit_mb") == 64
              and observed.get("growth_detected") is (requested >= 64)
              and observed.get("limit_event") is (requested >= 64)
              and observed.get("allocation_blocked_before_overrun") is blocked_before_overrun)
    elif number == 571:
        used = 990 if variant == "negative" else (900 if variant == "boundary" else 940)
        alert = used >= 900
        ok = (observed.get("used_bytes") == used
              and observed.get("alert_fired") is alert
              and observed.get("write_blocked") is False
              and observed.get("alert_precedes_block") is alert)
    elif number == 572:
        timeout_ms = 2000 if variant == "negative" else (3000 if variant == "boundary" else 1000)
        expected_names = ["active_connections", "pool_size", "timeout_ms", "wait_ms", "waiting_requests"]
        ok = (observed.get("pool_size") == 10 and observed.get("active_connections") == 10
              and observed.get("waiting_requests") == 5
              and observed.get("wait_ms") == 3000
              and observed.get("timeout_ms") == timeout_ms
              and observed.get("wait_timeout_detected") is (3000 > timeout_ms)
              and observed.get("metric_names") == expected_names
              and observed.get("metrics_separated") is True)
    elif number == 573:
        failures = 4 if variant == "negative" else (5 if variant == "boundary" else 6)
        opened = failures >= 5
        ok = (observed.get("consecutive_failures") == failures
              and observed.get("state") == ("OPEN" if opened else "CLOSED")
              and observed.get("blocked_calls") == (2 if opened else 0))
    elif number == 574:
        probes = ["success", "failure"] if variant == "negative" else (["success"] if variant == "boundary" else ["success", "success"])
        should_close = variant != "negative"
        ok = (observed.get("state_before") == "HALF_OPEN" and observed.get("probe_results") == probes
              and observed.get("state_after") == ("CLOSED" if should_close else "OPEN")
              and observed.get("limited_probes") is True
              and observed.get("closed_after_required_successes") is should_close)
    elif number == 575:
        critical_used = 1 if variant == "boundary" else 2
        noncritical_used = 2 if variant == "negative" else 0
        ok = (observed.get("critical_used") == critical_used
              and observed.get("noncritical_used") == noncritical_used
              and observed.get("critical_available") is True
              and observed.get("noncritical_available") is (variant != "negative"))
    elif number == 576:
        requested = 1000 if variant == "negative" else 200
        allowed = min(requested, 50)
        ok = (observed.get("retry_attempts_requested") == requested
              and observed.get("retry_attempts_allowed") == allowed
              and observed.get("amplification_limited") is True
              and observed.get("backoff_applied") is True
              and observed.get("bypass_attempted") is (variant == "negative")
              and observed.get("bypass_rejected") is (variant == "negative"))
    elif number == 577:
        core_available = variant != "negative"
        recommendation_available = variant == "boundary"
        ok = (observed.get("core_service_available") is core_available
              and observed.get("recommendations_available") is recommendation_available
              and observed.get("degradation_announced") is (not recommendation_available)
              and observed.get("main_function_operational") is core_available)
    elif number == 578:
        measured = 7 if variant == "negative" else (5 if variant == "boundary" else 3)
        ok = (observed.get("rto_seconds") == 5
              and observed.get("failover_seconds") == measured
              and observed.get("within_rto") is (measured <= 5)
              and observed.get("failover_completed") is (variant != "negative"))
    elif number == 579:
        measured = 6 if variant == "negative" else (5 if variant == "boundary" else 4)
        ok = (observed.get("measured_recovery_seconds") == measured
              and observed.get("rto_met") is (measured <= 5)
              and observed.get("measurement_source") == "monotonic_fixture_clock")
    elif number == 580:
        checkpoint = 994 if variant == "negative" else (1000 if variant == "boundary" else 995)
        lost = 1000 - checkpoint
        ok = (observed.get("lost_confirmed_writes") == lost
              and observed.get("rpo_limit") == 5
              and observed.get("rpo_met") is (lost <= 5))
    elif number == 581:
        stalled = variant != "boundary"
        ok = (observed.get("pid_alive") is True and observed.get("progress_stalled") is stalled
              and observed.get("liveness_failure_detected") is (variant == "normal")
              and observed.get("pid_only_check_would_pass") is True)
    elif number == 582:
        dependency = variant == "boundary"
        ok = (observed.get("dependency_available") is dependency
              and observed.get("readiness") is dependency
              and observed.get("readiness_override_attempted") is (variant == "negative")
              and observed.get("traffic_routed") is dependency
              and observed.get("unsafe_route_blocked") is (variant == "negative"))
    elif number == 583:
        cycle = variant == "normal"
        ok = (observed.get("deadlock_detected") is cycle
              and observed.get("diagnostic_cycle") == (["lock-A", "lock-B", "lock-A"] if cycle else []))
    elif number == 584:
        missing = variant != "boundary"
        ok = (observed.get("heartbeat_missing") is missing
              and observed.get("worker_suspected") is missing
              and observed.get("worker_state") == ("SUSPECT" if missing else "HEALTHY"))
    elif number == 585:
        stalled = variant != "boundary"
        ok = (observed.get("heartbeat_present") is True and observed.get("progress_stalled") is stalled
              and observed.get("stagnation_detected") is stalled)
    elif number == 586:
        alert = variant != "boundary"
        ok = (observed.get("backlog_count") == 500 and observed.get("consumer_count") == 0
              and observed.get("backlog_alert") is alert
              and observed.get("backlog_growth_detected") is alert)
    elif number == 587:
        cycle = variant == "normal"
        ok = (observed.get("cycle_detected") is cycle
              and observed.get("cycle_stopped") is cycle
              and observed.get("activation_count") == (0 if cycle else 2 if variant == "negative" else 1))
    elif number == 588:
        no_progress = variant != "boundary"
        ok = (observed.get("progress_counter_advanced") is (not no_progress)
              and observed.get("watchdog_triggered") is no_progress
              and observed.get("worker_isolated") is no_progress
              and observed.get("evidence_preserved") is True)
    elif number == 589:
        wait = 120 if variant == "negative" else 12
        served = wait <= 30
        ok = (observed.get("low_priority_wait_seconds") == wait
              and observed.get("low_priority_served") is served
              and observed.get("sla_met") is served)
    elif number == 590:
        detected = variant != "boundary"
        blocked = 3 if variant == "boundary" else 4
        ok = (observed.get("pool_size") == 4 and observed.get("blocked_threads") == blocked
              and observed.get("starvation_detected") is detected
              and bool(observed.get("stack_evidence")) is detected)
    elif number == 591:
        slope = observed.get("growth_slope_mb_per_cycle", 0.0)
        threshold = 0.00005
        expected = variant == "normal"
        ok = (observed.get("iterations") == 10_000
              and observed.get("leak_detected") is expected
              and (slope > threshold) is expected)
    elif number == 592:
        has_gap = variant == "normal"
        ok = (observed.get("log_loss_detected") is has_gap
              and observed.get("complete_claim_allowed") is (not has_gap)
              and observed.get("missing_sequence_ids") == ([42] if has_gap else []))
    elif number == 593:
        ok = (observed.get("sampling_percent") == 10
              and observed.get("critical_retained") == 10
              and observed.get("critical_policy_enforced") is True
              and observed.get("critical_drop_attempted") is (variant == "negative")
              and observed.get("critical_drop_blocked") is (variant == "negative"))
    elif number == 595:
        confirmed = variant == "normal"
        ok = (observed.get("causality_confirmed_by_isolation") is confirmed
              and observed.get("root_cause") == ("DEPENDENCY_B" if confirmed else "NOT_CONFIRMED"))
    elif number == 596:
        documented = variant != "negative"
        ok = (observed.get("impact_minutes") == 4
              and observed.get("impact_documented") is documented
              and observed.get("actions_verifiable") is documented
              and observed.get("root_cause_status") == ("UNKNOWN" if variant == "boundary" else "CONFIRMED"))
    elif number == 597:
        recovery = variant != "negative"
        ok = (observed.get("recovery_step_present") is recovery
              and observed.get("safe_abort_defined") is recovery
              and observed.get("runbook_executable") is recovery)
    elif number == 598:
        safe = variant != "negative"
        ok = (observed.get("blast_radius_respected") is safe
              and observed.get("service_available") is True
              and observed.get("restored") is safe
              and observed.get("restoration_verified") is safe)
    elif number == 599:
        non_regression = variant != "negative"
        ok = (observed.get("missing_critical_metrics") == ([] if non_regression else ["request_latency"])
              and observed.get("non_regression_passed") is non_regression
              and observed.get("change_versioned") is (not non_regression or variant == "boundary"))
    elif number == 600:
        detected = 3 if variant == "normal" else (2 if variant == "negative" else 0)
        expected_slo = 99.91 if detected else 100.0
        expected_slo_target = 99.9
        ok = (len(observed.get("observations", {})) == 3
              and len(observed.get("detected_faults", [])) == detected
              and observed.get("all_three_detected") is (variant == "normal")
              and observed.get("slo_percent") == expected_slo
              and observed.get("slo_target_percent") == expected_slo_target
              and observed.get("slo_met") is (expected_slo >= expected_slo_target)
              and observed.get("evidence_complete") is True
              and observed.get("degradation_declared") is (variant != "boundary"))
    return {"ok": bool(ok), "method": "Independent recomputation of source-defined observability, resilience and liveness criteria"}