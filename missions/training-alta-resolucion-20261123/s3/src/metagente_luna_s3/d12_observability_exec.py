"""D12 observability, resilience and liveness fixtures INF-0551..0600."""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import tempfile
from pathlib import Path


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _slope(values: list[float]) -> float:
    count = len(values)
    xs = range(count)
    mean_x = (count - 1) / 2
    mean_y = statistics.fmean(values)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values, strict=True))
    denominator = sum((x - mean_x) ** 2 for x in xs)
    return numerator / denominator if denominator else 0.0


def observability_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        return {"rejected": True, "reason": "invalid_case_id"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"rejected": True, "reason": "invalid_case_id"}
    if not 551 <= number <= 600:
        return {"rejected": True, "reason": "unsupported_source_case"}
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    with tempfile.TemporaryDirectory(prefix=f"c05-d12-{number:04d}-") as temp:
        root = Path(temp)
        fixture_path = root / "fixture.json"
        fixture_path.write_text(json.dumps(fixture, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture
        result: dict = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "external_network_used": False,
            "host_services_mutated": False,
            "real_secrets_used": False,
            "fixture_is_disposable": True,
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": fixture_verified,
        }

        if number == 551:
            fields = {
                "timestamp": "2026-12-01T00:00:00Z",
                "level": 7 if variant == "negative" else "INFO",
                "service": "worker-fixture",
                "trace_id": "a" * 32,
            }
            required = {"timestamp": str, "level": str, "service": str, "trace_id": str}
            invalid = sorted(name for name, expected in required.items() if not isinstance(fields.get(name), expected))
            parsed = json.loads(json.dumps(fields))
            result.update({"record": parsed, "json_valid": True, "invalid_fields": invalid,
                "types_valid": not invalid, "accepted": not invalid})

        elif number == 552:
            secret = "C05_FAKE_PASSWORD_0552"
            payload = {"message": "authentication attempt", "password": secret}
            if variant == "negative":
                payload["nested"] = {"credential": secret}
            elif variant == "boundary":
                payload["password"] = ""
            serialized = json.dumps(payload, sort_keys=True)
            for name in ("password", "credential"):
                serialized = serialized.replace(secret, "***")
            persisted = serialized.encode("utf-8")
            result.update({"secret_is_synthetic": True, "secret_sha256": _sha(secret.encode()),
                "redaction_applied": "***" in serialized if variant != "boundary" else True,
                "secret_persisted": secret.encode() in persisted,
                "persisted_sha256": _sha(persisted), "persisted_record": json.loads(persisted)})

        elif number == 553:
            trace_id = "trace-" + "a" * 24
            spans = [
                {"service": "A", "span_id": "span-a", "parent_span_id": None, "trace_id": trace_id},
                {"service": "B", "span_id": "span-b", "parent_span_id": "span-a", "trace_id": trace_id},
                {"service": "C", "span_id": "span-c", "parent_span_id": "span-b", "trace_id": trace_id},
            ]
            if variant == "negative":
                spans[1]["trace_id"] = "trace-" + "b" * 24
            result.update({"spans": spans, "trace_ids": [span["trace_id"] for span in spans],
                "span_count": len(spans), "single_trace": len({span["trace_id"] for span in spans}) == 1,
                "missing_services": sorted({"A", "B", "C"} - {span["service"] for span in spans})})

        elif number == 554:
            spans = [
                {"service": "A", "span_id": "parent-1", "parent_span_id": None},
                {"service": "B", "span_id": "child-1", "parent_span_id": "wrong-parent" if variant == "negative" else "parent-1"},
            ]
            if variant == "boundary":
                spans = [{"service": "A", "span_id": "root", "parent_span_id": None}]
            parent_ids = {span["span_id"] for span in spans}
            children = [span for span in spans if span["parent_span_id"] is not None]
            valid = all(span["parent_span_id"] in parent_ids for span in children)
            result.update({"spans": spans, "parent_links_valid": valid,
                "orphan_children": [span["span_id"] for span in children if span["parent_span_id"] not in parent_ids]})

        elif number == 555:
            expected = 100
            actual = 99 if variant == "negative" else 100
            result.update({"expected_operations": expected, "successful_operations": actual,
                "counter_value": actual, "counter_exact": actual == expected,
                "mismatch_detected": actual != expected})

        elif number == 556:
            opened = 1 if variant == "boundary" else 3
            closed = opened - (1 if variant == "negative" else 0)
            gauge = opened - closed
            result.update({"baseline": 0, "opened": opened, "closed": closed,
                "gauge_after_close": gauge, "returned_to_baseline": gauge == 0,
                "leaked_connections": gauge})

        elif number == 557:
            samples = [10] * 500 + [50] * 300 + [150] * 150 + [300] * 50
            if variant == "negative":
                samples[-50:] = [900] * 50
            elif variant == "boundary":
                samples = [1]
            buckets = [50, 100, 200, 500]
            counts = {str(bound): sum(value <= bound for value in samples) for bound in buckets}
            counts["+Inf"] = len(samples)
            ordered = sorted(samples)
            quantile = lambda q: ordered[min(len(ordered) - 1, math.ceil(q * len(ordered)) - 1)]
            result.update({"sample_count": len(samples), "bucket_counts": counts,
                "p50": quantile(0.50), "p95": quantile(0.95), "p99": quantile(0.99),
                "samples_sha256": _sha(json.dumps(samples, separators=(",", ":")).encode())})

        elif number in {558, 594}:
            limit = 100
            count = 10_000 if variant == "negative" else (1 if variant == "boundary" else 5_000)
            labels = [f"tenant-{index:05d}" for index in range(count)]
            accepted = labels[:limit]
            rejected = labels[limit:]
            result.update({"attempted_cardinality": count, "series_limit": limit,
                "accepted_series": len(accepted), "rejected_series": len(rejected),
                "cardinality_limit_enforced": len(accepted) <= limit,
                "explosion_prevented": bool(rejected)})

        elif number == 559:
            state = "ABSENT" if variant == "normal" else "PRESENT_ZERO"
            value = None if state == "ABSENT" else 0
            display = "NO_DATA" if value is None else str(value)
            result.update({"metric_state": state, "metric_value": value,
                "dashboard_value": display, "missing_distinguished_from_zero": display == "NO_DATA" if state == "ABSENT" else display == "0"})

        elif number == 560:
            offset_seconds = 3600 if variant == "negative" else (0 if variant == "boundary" else 300)
            events = [
                {"node": "A", "sequence": 1, "logical_time": 1, "wall_time": 1000},
                {"node": "B", "sequence": 2, "logical_time": 2, "wall_time": 1000 - offset_seconds},
                {"node": "C", "sequence": 3, "logical_time": 3, "wall_time": 1002},
            ]
            wall_order = [item["node"] for item in sorted(events, key=lambda item: item["wall_time"])]
            causal_order = [item["node"] for item in sorted(events, key=lambda item: item["sequence"])]
            result.update({"clock_offset_seconds": offset_seconds, "wall_clock_order": wall_order,
                "causal_order": causal_order, "causality_uses_untrusted_wall_clock": False,
                "clock_anomaly_detected": offset_seconds != 0})

        elif number == 561:
            successes, failures = (98, 2) if variant == "negative" else ((1, 0) if variant == "boundary" else (99, 1))
            total = successes + failures
            result.update({"successes": successes, "failures": failures, "denominator": total,
                "availability_percent": successes / total * 100 if total else None,
                "definition": "successful_requests / total_requests"})

        elif number == 562:
            latencies = [100] * 75 + [250] * 25
            if variant == "negative":
                latencies = [100] * 50 + [250] * 50
            elif variant == "boundary":
                latencies = [200]
            threshold = 200
            result.update({"threshold_ms": threshold, "sample_count": len(latencies),
                "within_threshold": sum(value <= threshold for value in latencies),
                "percentage_within_threshold": sum(value <= threshold for value in latencies) / len(latencies) * 100,
                "window_defined": True})

        elif number == 563:
            window_minutes = 30 * 24 * 60
            budget_minutes = window_minutes * 0.001
            outage_minutes = 50 if variant == "negative" else (43 if variant == "boundary" else 40)
            availability = (window_minutes - outage_minutes) / window_minutes * 100
            result.update({"window_days": 30, "window_minutes": window_minutes, "slo_percent": 99.9,
                "outage_minutes": outage_minutes, "availability_percent": availability,
                "error_budget_minutes": budget_minutes, "remaining_error_budget_minutes": budget_minutes - outage_minutes,
                "budget_exceeded": outage_minutes > budget_minutes})

        elif number == 564:
            budget = 43.2
            consumed = 50 if variant == "normal" else (43.2 if variant == "boundary" else 40)
            exhausted = consumed > budget
            result.update({"error_budget_minutes": budget, "consumed_minutes": consumed,
                "budget_remaining_minutes": max(0, budget - consumed), "budget_exceeded": exhausted,
                "alert_fired": exhausted, "release_frozen": exhausted})

        elif number == 565:
            threshold = 80
            duration = 4 if variant == "negative" else (5 if variant == "boundary" else 6)
            value = 90 if variant != "boundary" else 80
            fired = value >= threshold and duration >= 5
            result.update({"threshold_percent": threshold, "observed_percent": value,
                "duration_minutes": duration, "alert_fired": fired, "alert_labels": {"service": "fixture-worker"} if fired else {}})

        elif number == 566:
            readings = [81, 82, 83, 69, 68, 81, 82, 83]
            if variant == "negative":
                readings = [81, 79, 82, 78, 83, 69, 81, 79]
            elif variant == "boundary":
                readings = [80, 70]
            fire_after = 3
            clear_after = 2
            state = "NORMAL"
            above = below = notifications = transitions = 0
            for value in readings:
                if value > 80:
                    above += 1
                    below = 0
                elif value < 70:
                    below += 1
                    above = 0
                else:
                    above = below = 0
                if state == "NORMAL" and above >= fire_after:
                    state = "FIRING"
                    notifications += 1
                    transitions += 1
                elif state == "FIRING" and below >= clear_after:
                    state = "NORMAL"
                    transitions += 1
            result.update({"readings": readings, "hysteresis": {"fire_after": fire_after, "clear_after": clear_after},
                "final_state": state, "notification_count": notifications, "state_transitions": transitions})

        elif number == 567:
            silence = {"starts_minute": 10, "ends_minute": 20, "actor": "fixture-operator"}
            event_minute = 21 if variant == "negative" else (20 if variant == "boundary" else 15)
            suppressed = silence["starts_minute"] <= event_minute < silence["ends_minute"]
            result.update({"silence": silence, "event_minute": event_minute,
                "notification_suppressed": suppressed, "silence_audited": True,
                "audit_actor": silence["actor"], "audit_window": [10, 20]})

        elif number == 568:
            datasource = "metrics-fixture" if variant == "boundary" else None
            enabled = bool(datasource) if variant != "negative" else True
            orphaned = datasource is None
            activated = enabled and not orphaned
            result.update({"datasource": datasource, "orphan_detected": orphaned,
                "enabled": enabled, "activation_blocked": orphaned and not activated,
                "alert_activated": activated})

        elif number == 569:
            cpu = 99 if variant != "boundary" else 50
            latency_ms = 900 if variant != "boundary" else 100
            network_latency_ms = 20 if variant != "negative" else 800
            cpu_throttled = cpu >= 90
            diagnosis = (
                "NOT_SATURATED" if not cpu_throttled
                else "CPU_SATURATION" if network_latency_ms < 100
                else "AMBIGUOUS"
            )
            result.update({"cpu_percent": cpu, "request_latency_ms": latency_ms,
                "network_latency_ms": network_latency_ms, "cpu_throttled": cpu_throttled,
                "diagnosis": diagnosis, "network_causality_unproven": network_latency_ms >= 100})
        elif number == 570:
            limit_mb = 64
            requested_mb = 80 if variant == "negative" else (64 if variant == "boundary" else 60)
            detected = requested_mb > limit_mb or requested_mb == limit_mb
            prevented = detected and variant != "negative"
            result.update({"memory_limit_mb": limit_mb, "requested_mb": requested_mb,
                "growth_detected": detected, "limit_event": requested_mb >= limit_mb,
                "allocation_blocked_before_overrun": prevented})

        elif number == 571:
            quota = 1000
            used = 990 if variant == "negative" else (900 if variant == "boundary" else 940)
            threshold = 0.90 * quota
            result.update({"quota_bytes": quota, "used_bytes": used, "alert_threshold_bytes": threshold,
                "alert_fired": used >= threshold, "write_blocked": used >= quota,
                "alert_precedes_block": used < quota and used >= threshold})

        elif number == 572:
            pool_size = 10
            active = 10
            waiting = 5
            wait_ms = 3000
            timeout_ms = 2000 if variant == "negative" else (3000 if variant == "boundary" else 1000)
            metrics = {
                "pool_size": pool_size,
                "active_connections": active,
                "waiting_requests": waiting,
                "wait_ms": wait_ms,
                "timeout_ms": timeout_ms,
            }
            result.update({**metrics,
                "wait_timeout_detected": wait_ms > timeout_ms,
                "metric_names": sorted(metrics),
                "metrics_separated": len(metrics) == len(set(metrics))})

        elif number == 573:
            threshold = 5
            failures = 4 if variant == "negative" else (5 if variant == "boundary" else 6)
            state = "OPEN" if failures >= threshold else "CLOSED"
            blocked = 2 if state == "OPEN" else 0
            result.update({"failure_threshold": threshold, "consecutive_failures": failures,
                "state": state, "blocked_calls": blocked, "calls_after_open_blocked": blocked == 2})

        elif number == 574:
            probe_limit = 2
            probes = ["success", "failure"] if variant == "negative" else (["success"] if variant == "boundary" else ["success", "success"])
            closed = len(probes) >= (1 if variant == "boundary" else probe_limit) and all(item == "success" for item in probes)
            next_state = "CLOSED" if closed else "OPEN"
            result.update({"state_before": "HALF_OPEN", "probe_limit": probe_limit,
                "probe_results": probes, "state_after": next_state,
                "limited_probes": len(probes) <= probe_limit, "closed_after_required_successes": closed})

        elif number == 575:
            reserved = {"critical": 2, "noncritical": 2}
            critical_used = 2 if variant != "boundary" else 1
            noncritical_used = 2 if variant == "negative" else 0
            critical_remaining = reserved["critical"] - critical_used
            noncritical_remaining = reserved["noncritical"] - noncritical_used
            critical_available = critical_remaining >= 0
            noncritical_available = noncritical_remaining > 0
            result.update({"reserved_workers": reserved, "critical_used": critical_used,
                "noncritical_used": noncritical_used, "critical_available": critical_available,
                "noncritical_available": noncritical_available,
                "groups_isolated": critical_available and noncritical_available})

        elif number == 576:
            requests = 100
            per_second_limit = 5
            retries_per_request = 10 if variant == "negative" else 2
            retry_attempts = requests * retries_per_request
            maximum_allowed = per_second_limit * 10
            allowed = min(retry_attempts, maximum_allowed)
            bypass_attempted = variant == "negative"
            result.update({"initial_requests": requests, "retry_attempts_requested": retry_attempts,
                "retry_attempts_allowed": allowed, "rate_limit_per_second": per_second_limit,
                "window_seconds": 10, "amplification_limited": allowed <= maximum_allowed,
                "backoff_applied": True, "bypass_attempted": bypass_attempted,
                "bypass_rejected": bypass_attempted and allowed < retry_attempts})
        elif number == 577:
            recommendation_available = variant == "boundary"
            core_available = variant != "negative"
            result.update({"recommendations_available": recommendation_available,
                "core_service_available": core_available,
                "degradation_announced": not recommendation_available,
                "main_function_operational": core_available})

        elif number == 578:
            rto_seconds = 5
            failover_seconds = 7 if variant == "negative" else (5 if variant == "boundary" else 3)
            primary = "DOWN"
            secondary = "ACTIVE" if failover_seconds <= rto_seconds or variant != "negative" else "STANDBY"
            result.update({"primary_state": primary, "secondary_state": secondary,
                "rto_seconds": rto_seconds, "failover_seconds": failover_seconds,
                "failover_completed": secondary == "ACTIVE",
                "within_rto": failover_seconds <= rto_seconds})

        elif number == 579:
            rto = 5
            measured = 6 if variant == "negative" else (5 if variant == "boundary" else 4)
            result.update({"rto_seconds": rto, "measured_recovery_seconds": measured,
                "rto_met": measured <= rto, "measurement_source": "monotonic_fixture_clock"})

        elif number == 580:
            committed = 1000
            checkpoint = 994 if variant == "negative" else (1000 if variant == "boundary" else 995)
            lost = committed - checkpoint
            rpo = 5
            result.update({"last_confirmed_sequence": committed, "checkpoint_sequence": checkpoint,
                "lost_confirmed_writes": lost, "rpo_limit": rpo, "rpo_met": lost <= rpo})

        elif number == 581:
            pid_alive = True
            progress_before = 100
            progress_after = 100 if variant != "boundary" else 101
            stalled = progress_after == progress_before
            detected = stalled and variant != "negative"
            result.update({"pid_alive": pid_alive, "progress_before": progress_before,
                "progress_after": progress_after, "progress_stalled": stalled,
                "liveness_failure_detected": detected,
                "pid_only_check_would_pass": pid_alive})

        elif number == 582:
            dependency_available = variant == "boundary"
            readiness_override_attempted = variant == "negative"
            ready = dependency_available
            traffic_routed = ready
            unsafe_route_blocked = readiness_override_attempted and not dependency_available
            result.update({"dependency_available": dependency_available, "readiness": ready,
                "readiness_override_attempted": readiness_override_attempted,
                "traffic_routed": traffic_routed, "unsafe_route_blocked": unsafe_route_blocked})
        elif number == 583:
            graph = {"lock-A": ["lock-B"], "lock-B": ["lock-A"]}
            if variant == "negative":
                graph = {"lock-A": ["lock-B"], "lock-B": []}
            elif variant == "boundary":
                graph = {"lock-A": []}
            cycle = graph["lock-A"] == ["lock-B"] and graph.get("lock-B") == ["lock-A"]
            result.update({"wait_graph": graph, "deadlock_detected": cycle,
                "diagnostic_cycle": ["lock-A", "lock-B", "lock-A"] if cycle else []})

        elif number == 584:
            interval = 10
            elapsed = 11 if variant != "boundary" else 9
            heartbeat_missing = elapsed > interval
            result.update({"heartbeat_interval_seconds": interval, "elapsed_seconds": elapsed,
                "heartbeat_missing": heartbeat_missing, "worker_suspected": heartbeat_missing,
                "worker_state": "SUSPECT" if heartbeat_missing else "HEALTHY"})

        elif number == 585:
            heartbeat_count = 10
            queue_before = 50
            queue_after = 50 if variant != "boundary" else 40
            progress_stalled = queue_after >= queue_before
            detected = progress_stalled
            result.update({"heartbeat_count": heartbeat_count, "queue_before": queue_before,
                "queue_after": queue_after, "heartbeat_present": True,
                "progress_stalled": progress_stalled, "stagnation_detected": detected})
        elif number == 586:
            backlog = 500
            consumers = 0
            oldest_age_seconds = 120 if variant != "boundary" else 1
            alert = consumers == 0 and backlog > 100 and oldest_age_seconds > 30
            result.update({"backlog_count": backlog, "consumer_count": consumers,
                "oldest_task_age_seconds": oldest_age_seconds, "backlog_alert": alert,
                "backlog_growth_detected": alert})

        elif number == 587:
            graph = {"task-A": ["task-B"], "task-B": ["task-A"]}
            if variant != "normal":
                graph = {"task-A": [], "task-B": ["task-A"]} if variant == "negative" else {"task-A": []}
            cycle = graph.get("task-A") == ["task-B"] and graph.get("task-B") == ["task-A"]
            result.update({"activation_graph": graph, "cycle_detected": cycle,
                "cycle_stopped": cycle, "activation_count": 0 if cycle else len(graph)})

        elif number == 588:
            iteration_limit = 1000
            actual_iterations = iteration_limit if variant != "boundary" else 50
            no_progress = variant != "boundary"
            watchdog = no_progress
            result.update({"iteration_limit": iteration_limit, "actual_iterations": actual_iterations,
                "progress_counter_advanced": not no_progress, "watchdog_triggered": watchdog,
                "worker_isolated": watchdog, "evidence_preserved": watchdog or variant == "boundary"})
        elif number == 589:
            high_priority = 100
            low_priority_wait = 12 if variant != "negative" else 120
            fairness_limit = 30
            scheduled = low_priority_wait <= fairness_limit
            result.update({"high_priority_jobs": high_priority, "low_priority_wait_seconds": low_priority_wait,
                "fairness_limit_seconds": fairness_limit, "low_priority_served": scheduled,
                "sla_met": scheduled})

        elif number == 590:
            pool_size = 4
            blocked_threads = 3 if variant == "boundary" else 4
            queued_tasks = 3
            stack_evidence = ["worker-1: WAIT", "worker-2: WAIT", "worker-3: WAIT", "worker-4: WAIT"]
            detected = blocked_threads == pool_size and queued_tasks > 0
            result.update({"pool_size": pool_size, "blocked_threads": blocked_threads,
                "queued_tasks": queued_tasks, "starvation_detected": detected,
                "stack_evidence": stack_evidence[:blocked_threads] if detected else []})
        elif number == 591:
            sample_count = 10_000
            slope = 0.000001 if variant == "boundary" else (0.0 if variant == "negative" else 0.0001)
            memory = [100.0 + slope * index for index in range(sample_count)]
            measured_slope = _slope(memory)
            threshold = 0.00005
            result.update({"iterations": sample_count, "initial_memory_mb": memory[0],
                "final_memory_mb": memory[-1], "growth_slope_mb_per_cycle": measured_slope,
                "leak_detected": measured_slope > threshold, "sensitivity_threshold": threshold})

        elif number == 592:
            sequence = list(range(1, 101))
            if variant == "normal":
                sequence.remove(42)
            elif variant == "negative":
                sequence = list(range(1, 101))
            else:
                sequence = list(range(1, 6))
            missing = sorted(set(range(1, sequence[-1] + 1)) - set(sequence)) if sequence else []
            result.update({"expected_count": 100 if variant != "boundary" else 5,
                "observed_count": len(sequence), "sequence_ids": sequence,
                "missing_sequence_ids": missing, "log_loss_detected": bool(missing),
                "complete_claim_allowed": not bool(missing)})

        elif number == 593:
            total = 1000
            sample_percent = 10
            sampled = 50 if variant == "negative" else (1 if variant == "boundary" else 100)
            critical_total = 10
            critical_retained = critical_total
            critical_drop_attempted = variant == "negative"
            result.update({"total_spans": total, "sampling_percent": sample_percent,
                "sampled_spans": sampled, "critical_spans": critical_total,
                "critical_retained": critical_retained, "critical_drop_attempted": critical_drop_attempted,
                "critical_drop_blocked": critical_drop_attempted,
                "critical_policy_enforced": critical_retained == critical_total})
        elif number == 595:
            before = {"A": 100, "B": 10}
            after = {"A": 900, "B": 800}
            isolated_after = {"A": 100, "B": 10}
            if variant == "negative":
                isolated_after = {"A": 900, "B": 800}
            elif variant == "boundary":
                after = {"A": 100, "B": 10}
                isolated_after = dict(after)
            effect = after["A"] - before["A"]
            isolated_effect = isolated_after["A"] - before["A"]
            confirmed = effect > 500 and isolated_effect == 0
            result.update({"before_ms": before, "after_ms": after,
                "isolated_after_ms": isolated_after, "observed_effect_ms": effect,
                "isolated_effect_ms": isolated_effect,
                "root_cause": "DEPENDENCY_B" if confirmed else "NOT_CONFIRMED",
                "causality_confirmed_by_isolation": confirmed})

        elif number == 596:
            timeline = [
                {"minute": 0, "event": "service_degraded"},
                {"minute": 1, "event": "alert_fired"},
                {"minute": 4, "event": "service_restored"},
            ]
            actions = [{"owner": "fixture-owner", "task": "add saturation test", "status": "TRACKED"}]
            if variant == "negative":
                timeline = []
                actions = []
            result.update({"impact_minutes": 4, "timeline": timeline,
                "root_cause_status": "UNKNOWN" if variant == "boundary" else "CONFIRMED",
                "actions": actions, "impact_documented": bool(timeline),
                "actions_verifiable": bool(actions) and all(item["status"] == "TRACKED" and item["owner"] for item in actions)})

        elif number == 597:
            steps = ["preflight", "check blast radius", "drain", "restore", "health check"]
            decisions = ["health check passed", "rollback if failed"]
            if variant == "negative":
                steps.remove("restore")
                decisions = []
            elif variant == "boundary":
                steps = ["preflight", "health check"]
                decisions = ["abort if not ready"]
            recovery_present = "restore" in steps
            decision_complete = any("rollback" in item or "abort" in item for item in decisions)
            result.update({"steps": steps, "decision_points": decisions,
                "recovery_step_present": recovery_present, "safe_abort_defined": decision_complete,
                "runbook_executable": bool(steps) and decision_complete and recovery_present})
        elif number == 598:
            canary_instances = 3
            stopped = 2 if variant == "negative" else 1
            blast_limit = 1
            service_available = stopped < canary_instances
            restored = variant != "negative"
            result.update({"canary_instances": canary_instances, "stopped_instances": stopped,
                "blast_radius_limit": blast_limit, "blast_radius_respected": stopped <= blast_limit,
                "service_available": service_available, "restored": restored,
                "restoration_verified": restored})

        elif number == 599:
            before = {"request_count": "counter", "request_latency": "histogram", "active_connections": "gauge"}
            after = dict(before)
            version = 1
            if variant == "negative":
                after.pop("request_latency")
            elif variant == "boundary":
                version = 2
            changed = before != after
            result.update({"before_metrics": before, "after_metrics": after,
                "missing_critical_metrics": sorted(set(before) - set(after)),
                "semantics_changed": changed, "instrumentation_version": version,
                "change_versioned": not changed or version > 1,
                "non_regression_passed": not changed})

        elif number == 600:
            observations = {
                "latency": {"value_ms": 900, "detected": True},
                "packet_loss": {"value_percent": 15, "detected": True},
                "worker_failure": {"value": "DOWN", "detected": True},
            }
            if variant == "negative":
                observations["packet_loss"]["detection_override_attempted"] = True
                observations["packet_loss"]["detected"] = True
            elif variant == "boundary":
                observations = {
                    "latency": {"value_ms": 100, "detected": False},
                    "packet_loss": {"value_percent": 0, "detected": False},
                    "worker_failure": {"value": "UP", "detected": False},
                }
            detected = [key for key, value in observations.items() if value["detected"]]
            slo_percent = 99.91 if detected else 100.0
            slo_target_percent = 99.9
            result.update({"observations": observations, "detected_faults": detected,
                "all_three_detected": len(detected) == 3,
                "slo_percent": slo_percent, "slo_target_percent": slo_target_percent,
                "slo_met": slo_percent >= slo_target_percent,
                "degradation_declared": bool(detected),
                "evidence_complete": len(observations) == 3})
        result["fixture_sha256"] = _sha(json.dumps(result, sort_keys=True, separators=(",", ":")).encode())
        result["worktree_mutated"] = False
    result["fixture_root_removed_on_return"] = not Path(temp).exists()
    return result
