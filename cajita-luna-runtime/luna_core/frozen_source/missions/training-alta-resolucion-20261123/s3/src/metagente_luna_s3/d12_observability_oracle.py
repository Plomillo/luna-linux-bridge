"""Independent D12 observability oracles; deliberately separate from executors."""
from __future__ import annotations
import datetime as _dt
import math as _math


def _verdict(ok, reason=None):
    return {"ok": bool(ok), "reason": reason or ("independent-observation-matched" if ok else "independent-observation-mismatch")}


def _oracle(number, arguments, observed):
    f = arguments.get("fixture", {})
    if observed.get("rejected") is True:
        return _verdict(False, observed.get("reason", "executor-rejected"))
    if number == 551:
        try:
            record = observed["record"]
            _dt.datetime.fromisoformat(record["timestamp"])
            ok = record["level"] in {"DEBUG","INFO","WARNING","ERROR","CRITICAL"} and isinstance(record["service"],str) and bool(record["service"]) and bool(record["trace_id"]) and observed.get("json_roundtrip") is True
            ok = ok and observed.get("field_types") == {"timestamp":"str","level":"str","service":"str","trace_id":"str"}
            return _verdict(ok)
        except Exception: return _verdict(False,"structured-log-independent-parse-failed")
    if number == 552:
        secret=f.get("secret",""); msg=observed.get("persisted_message","")
        return _verdict((not secret or secret not in msg) and observed.get("redaction_before_persist") is True)
    if number == 553:
        services=f.get("services",[]); path=observed.get("service_path",[])
        return _verdict(path==services and observed.get("span_count")==len(services) and observed.get("parent_chain_valid") is True and observed.get("reconstructed") is True)
    if number == 554:
        return _verdict(observed.get("parent_span_id")==f.get("parent_span_id") and observed.get("child_parent_span_id")==f.get("reported_parent_span_id") and observed.get("parent_match") is True)
    if number == 556:
        expected=f.get("initial_connections",0)+f.get("opened",0)-f.get("closed",0)
        return _verdict(observed.get("final")==expected and observed.get("gauge_delta")==expected-f.get("initial_connections",0))
    if number == 557:
        values=sorted(f.get("latencies_ms",[])); buckets=f.get("buckets_ms",[])
        if not values:return _verdict(False,"empty-histogram")
        q=lambda p: values[min(len(values)-1,max(0,int(_math.ceil(p*len(values))-1)))]
        counts={str(b):sum(1 for x in values if x<=b) for b in buckets}
        return _verdict(observed.get("sample_count")==len(values) and observed.get("bucket_counts")==counts and observed.get("p50_ms")==q(.5) and observed.get("p95_ms")==q(.95) and observed.get("p99_ms")==q(.99))
    if number == 558:
        count,limit=f.get("unique_series"),f.get("max_series")
        return _verdict(observed.get("unique_series")==count and observed.get("max_series")==limit and observed.get("cardinality_risk_detected")== (count>limit) and observed.get("series_admitted")==min(count,limit))
    if number == 559:
        available=bool(f.get("exporter_available")); value=f.get("metric_value")
        return _verdict(observed.get("metric_present")==available and observed.get("dashboard_value")== (value if available else None) and observed.get("missing_distinguished_from_zero") is True)
    if number == 560:
        offsets=f.get("node_offsets_ms",{}); anomaly=any(abs(v)>f.get("skew_threshold_ms",50) for v in offsets.values())
        order=[e["event_id"] for e in sorted(f.get("events",[]),key=lambda e:e["logical_clock"])]
        return _verdict(observed.get("clock_anomaly_detected")==anomaly and observed.get("causal_order")==order and observed.get("ordered_by_logical_clock") is True)
    if number == 562:
        values=f.get("latencies_ms",[]); threshold=f.get("threshold_ms",200)
        if not values:return _verdict(False,"zero-denominator")
        good=sum(1 for x in values if x<=threshold)
        return _verdict(observed.get("good_requests")==good and observed.get("total_requests")==len(values) and abs(observed.get("sli_percent",0)-(100*good/len(values)))<1e-12)
    if number == 563:
        total=f.get("total_minutes"); unavailable=f.get("unavailable_minutes"); target=f.get("target_availability")
        budget=total*(1-target)
        return _verdict(observed.get("error_budget_minutes")==budget and observed.get("consumed_minutes")==unavailable and observed.get("remaining_minutes")==budget-unavailable and observed.get("budget_exceeded")== (unavailable>budget))
    if number == 564:
        exceeded=f.get("consumed_minutes")>f.get("budget_minutes")
        return _verdict(observed.get("budget_exceeded")==exceeded and observed.get("release_hold")== (exceeded and f.get("release_policy_enforced",False)))
    if number == 565:
        expected=f.get("cpu_percent")>=f.get("threshold_percent") and f.get("duration_seconds")>=f.get("minimum_duration_seconds",0)
        return _verdict(observed.get("alert_triggered")==expected and observed.get("cpu_percent")==f.get("cpu_percent"))
    if number == 566:
        samples=f.get("samples",[]); threshold=f.get("threshold",0); persistence=f.get("persistence",2)
        count=0; consecutive=0; prev=False
        for v in samples:
            consecutive=consecutive+1 if v>threshold else 0
            active=consecutive>=persistence
            if active and not prev: count+=1
            prev=active
        return _verdict(observed.get("alert_count")==count and observed.get("alert_triggered")== (count>0) and observed.get("flapping_reduced") is True)
    if number == 567:
        start,end=f.get("silence_start"),f.get("silence_end"); events=f.get("event_times",[])
        suppressed=[t for t in events if start<=t<end]; notified=[t for t in events if t not in suppressed]
        return _verdict(observed.get("suppressed_events")==suppressed and observed.get("notifications")==notified and observed.get("silence_audited") is True)
    if number == 568:
        valid=f.get("datasource_id") in f.get("available_datasources",[])
        return _verdict(valid and observed.get("validated_before_activation") is True and observed.get("activation_allowed") is True)
    if number == 569:
        increase=f.get("saturated_latency_ms",0)-f.get("baseline_latency_ms",0)
        expected=f.get("cpu_load_ms",0)>0 and increase>=f.get("minimum_latency_increase_ms",0) and f.get("network_loss_percent",0)==0
        return _verdict(observed.get("correlation_detected")==expected and (not expected or observed.get("attribution")=="CPU"))
    if number == 570:
        return _verdict(observed.get("growth_detected")== (f.get("allocate_mb")>f.get("baseline_mb",0)) and observed.get("limit_event_detected")== (f.get("attempt_mb")>f.get("limit_mb")) and observed.get("safe_allocation_bytes")==int(f.get("allocate_mb")*1024*1024))
    if number == 571:
        fraction=min(f.get("write_bytes"),f.get("quota_bytes"))/f.get("quota_bytes")
        return _verdict(observed.get("usage_fraction")==fraction and observed.get("alert_triggered")== (fraction>=f.get("alert_fraction")) and observed.get("alert_before_write_block")== (fraction>=f.get("alert_fraction") and f.get("write_bytes")<=f.get("quota_bytes")))
    if number == 572:
        cap,concurrent=f.get("pool_capacity"),f.get("concurrent_requests")
        queue=max(0,concurrent-cap); timeout=queue if f.get("queue_wait_ms",0)>f.get("timeout_ms",0) else 0
        return _verdict(observed.get("active_connections")==min(cap,concurrent) and observed.get("queued_requests")==queue and observed.get("timed_out_requests")==timeout and observed.get("wait_queue_timeout_separate") is True)
    if number == 573:
        opened=f.get("consecutive_failures")>=f.get("failure_threshold")
        return _verdict(observed.get("state")==("OPEN" if opened else "CLOSED") and observed.get("subsequent_call_blocked")==opened)
    if number == 574:
        closed=f.get("successful_probes")>=f.get("successes_required") and f.get("probe_count")<=f.get("probe_limit")
        return _verdict(observed.get("state")==("CLOSED" if closed else "HALF_OPEN") and observed.get("closed_only_after_required_successes")==closed)
    if number == 575:
        groups=f.get("groups",{})
        ok=all(observed.get("groups",{}).get(k,{}).get("capacity")==v.get("capacity") and observed.get("groups",{}).get(k,{}).get("load")==v.get("load") for k,v in groups.items())
        return _verdict(ok and observed.get("unaffected_groups_preserved") is True and observed.get("isolated") is True)
    if number == 576:
        allowed=min(f.get("failed_calls"),f.get("retry_rate_limit")*f.get("window_seconds"))
        return _verdict(observed.get("retries_allowed")==allowed and observed.get("retries_suppressed")==f.get("failed_calls")-allowed and observed.get("storm_bounded") is True)
    if number == 577:
        core=bool(f.get("core_service_available")); optional=bool(f.get("recommendations_available"))
        return _verdict(core and observed.get("primary_function_operational") is True and observed.get("status")==("HEALTHY" if optional else "DEGRADED") and observed.get("degradation_announced")==bool(f.get("degradation_announced")))
    if number == 578:
        primary=bool(f.get("primary_available")); delay=f.get("failover_seconds")
        return _verdict(observed.get("active_node")==("primary" if primary else "secondary") and observed.get("within_rto")== (primary or delay<=f.get("rto_seconds")))
    if number == 579:
        elapsed=f.get("recovery_timestamp")-f.get("failure_timestamp")
        return _verdict(observed.get("measured_rto_seconds")==elapsed and observed.get("within_rto")== (elapsed<=f.get("rto_seconds")))
    if number == 580:
        lost=f.get("last_committed_sequence")-f.get("recovered_sequence")
        return _verdict(observed.get("lost_records")==lost and observed.get("within_rpo") is True and lost<=f.get("rpo_max_records"))
    if number == 581:
        stale=f.get("elapsed_seconds",0)>=f.get("progress_timeout_seconds",0) and f.get("progress_before")==f.get("progress_after")
        return _verdict(observed.get("stalled_worker_detected")== (bool(f.get("pid_alive")) and stale) and observed.get("liveness_healthy")== (bool(f.get("pid_alive")) and not stale))
    if number == 582:
        ready=bool(f.get("required_dependency_available")) and bool(f.get("local_health",True))
        return _verdict(observed.get("readiness")==ready and observed.get("traffic_routed")==bool(f.get("traffic_routed",ready)) and (ready or observed.get("removed_from_routing") is True))
    if number == 583:
        graph=f.get("wait_graph",{}); visiting=set(); visited=set(); cycle=False
        def visit(node):
            nonlocal cycle
            if node in visiting:cycle=True;return
            if node in visited:return
            visiting.add(node)
            for nxt in graph.get(node,[]):visit(nxt)
            visiting.remove(node);visited.add(node)
        for node in graph:visit(node)
        return _verdict(observed.get("deadlock_detected")==cycle and observed.get("cycle_alert")==cycle)
    if number == 584:
        age=f.get("now_seconds")-f.get("last_heartbeat_seconds")
        return _verdict(observed.get("heartbeat_age_seconds")==age and observed.get("worker_suspect")== (age>=f.get("heartbeat_timeout_seconds")))
    if number == 585:
        recent=f.get("heartbeat_age_seconds",0)<=f.get("heartbeat_timeout_seconds",0)
        stalled=f.get("processed_task_delta",0)==0 and f.get("backlog",0)>f.get("backlog_threshold",0)
        return _verdict(observed.get("false_progress_detected")== (recent and stalled) and observed.get("queue_stalled")==stalled)
    if number == 586:
        alert=f.get("backlog_count")>=f.get("backlog_threshold") and f.get("oldest_task_age_seconds")>=f.get("age_threshold_seconds")
        return _verdict(observed.get("stalled_queue_alert")==alert and observed.get("growth_and_age_measured") is True)
    if number == 587:
        graph=f.get("dependency_graph",{}); visiting=set(); visited=set(); cycle=False
        def visit(node):
            nonlocal cycle
            if node in visiting:cycle=True;return
            if node in visited:return
            visiting.add(node)
            for nxt in graph.get(node,[]):visit(nxt)
            visiting.remove(node);visited.add(node)
        for node in graph:visit(node)
        stopped=cycle or f.get("activation_count",0)>f.get("max_activations",0)
        return _verdict(observed.get("cycle_detected")==cycle and observed.get("retry_loop_stopped")==stopped)
    if number == 588:
        expected=bool(f.get("infinite_loop"))
        return _verdict(observed.get("watchdog_terminated")==expected and observed.get("process_alive_after_watchdog") is False and observed.get("evidence_preserved") is True)
    if number == 589:
        boosted=f.get("low_priority_wait_seconds")>=f.get("fairness_wait_limit_seconds")
        scheduled=boosted or bool(f.get("low_priority_selected",False))
        return _verdict(observed.get("priority_boosted")==boosted and observed.get("low_priority_task_scheduled")==scheduled and observed.get("sla_breached")== (not scheduled))
    if number == 590:
        exhausted=f.get("blocked_threads")>=f.get("pool_capacity") and f.get("queued_tasks")>0
        return _verdict(observed.get("pool_exhausted")==exhausted and observed.get("stack_capture_count",0)>=min(f.get("blocked_threads"),f.get("pool_capacity")) and observed.get("relevant_stack_evidence") is True)
    if number == 591:
        slope=f.get("growth_mb_per_cycle"); significant=slope>f.get("slope_threshold_mb_per_cycle")
        return _verdict(observed.get("sample_count")==f.get("sample_count") and observed.get("memory_slope_mb_per_cycle")==slope and observed.get("leak_detected")==significant)
    if number == 592:
        seq=f.get("sequence_numbers",[]); missing=[]
        for a,b in zip(seq,seq[1:]):
            if b>a+1:missing.extend(range(a+1,b))
        return _verdict(observed.get("missing_sequences")==missing and observed.get("log_loss_detected")==bool(missing) and observed.get("observability_complete")== (not missing))
    if number == 593:
        total=f.get("total_traces"); rate=f.get("sampling_rate"); critical=f.get("critical_trace_ids",[])
        stride=max(1,round(1/rate)); sampled={i for i in range(total) if i%stride==0};sampled.update(critical)
        return _verdict(observed.get("sampled_count")==len(sampled) and observed.get("critical_traces_retained")==all(i in sampled for i in critical) and observed.get("observed_sampling_rate")==len(sampled)/total)
    if number == 594:
        count,limit=f.get("unique_label_values"),f.get("max_cardinality")
        return _verdict(observed.get("backend_series")==min(count,limit) and observed.get("overflow_values_aggregated")==max(0,count-limit) and observed.get("backend_bounded")== (count<=limit or f.get("overflow_aggregation",False)))
    if number == 595:
        intervention=f.get("dependency_b_injected_ms")>f.get("dependency_b_baseline_ms") and f.get("service_a_after_b_isolated_ms")<f.get("service_a_observed_ms")
        return _verdict(observed.get("intervention_confirmed")==intervention and observed.get("causal_dependency")==("B" if intervention else None))
    if number == 596:
        actions=f.get("actions",[])
        valid=f.get("impact_minutes",0)>=0 and len(f.get("timeline",[]))>=2 and f.get("root_cause_status") in {"CONFIRMED","UNKNOWN"} and all(a.get("owner") and a.get("verification_evidence") for a in actions)
        return _verdict(valid and observed.get("postmortem_complete") is True and observed.get("actions_verifiable") is True)
    if number == 597:
        steps=f.get("steps",[]); valid=bool(steps) and any(x.get("decision_gate") for x in steps) and bool(f.get("rollback_procedure")) and bool(f.get("recovery_verified"))
        return _verdict(observed.get("runbook_executable")==valid and observed.get("safe_recovery")==valid)
    if number == 598:
        safe=f.get("window_approved") and f.get("canary_percent")<=f.get("blast_radius_limit_percent") and f.get("instance_stopped") and f.get("restoration_completed")
        return _verdict(observed.get("safe_chaos_test")==bool(safe) and observed.get("restoration_completed") is True)
    if number == 599:
        before,after=f.get("metrics_before",{}),f.get("metrics_after",{})
        same=set(before)==set(after) and all(before[k].get("unit")==after[k].get("unit") and before[k].get("semantic_version")==after[k].get("semantic_version") for k in before)
        return _verdict(same and observed.get("no_regression") is True and observed.get("critical_metrics_preserved") is True)
    if number == 600:
        failures=[]
        if f.get("latency_ms")>f.get("latency_threshold_ms"):failures.append("LATENCY")
        if f.get("packet_loss_percent")>f.get("packet_loss_threshold_percent"):failures.append("PACKET_LOSS")
        if not f.get("worker_available"):failures.append("WORKER_FAILURE")
        return _verdict(observed.get("failures_detected")==failures and observed.get("all_three_failures_detected")== (len(failures)==3) and observed.get("data_complete") is True)
    return _verdict(False,"oracle-not-registered")


def make_oracle(number: int):
    expected=f"MGL5-INF-{number:04d}"
    def oracle(arguments: dict, observed: dict) -> dict:
        if arguments.get("case_id") != expected:
            return _verdict(False,"case-identity-mismatch")
        return _oracle(number,arguments,observed)
    return oracle
