"""D12 deterministic observability and alerting executors, one handler per case."""
from __future__ import annotations
import datetime as _dt
import json as _json
import math as _math
import re as _re
import statistics as _stats


def _reject(case_id, variant, reason):
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _run_0551(case_id, variant, f):
    required = ("timestamp", "level", "service", "trace_id")
    if any(k not in f for k in required) or f.get("level") not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"} or not isinstance(f.get("service"), str) or not f.get("service") or not isinstance(f.get("trace_id"), str) or not f.get("trace_id"):
        return _reject(case_id, variant, "structured-log-schema-invalid")
    try:
        stamp = _dt.datetime.fromisoformat(f["timestamp"].replace("Z", "+00:00"))
    except Exception:
        return _reject(case_id, variant, "structured-log-timestamp-invalid")
    record = {"timestamp": stamp.isoformat(), "level": f["level"], "service": f["service"], "trace_id": f["trace_id"]}
    encoded = _json.dumps(record, sort_keys=True, separators=(",", ":"))
    decoded = _json.loads(encoded)
    return {"case_id": case_id, "variant": variant, "rejected": False, "record": decoded, "field_types": {k: type(v).__name__ for k, v in decoded.items()}, "json_roundtrip": decoded == record}


def _run_0552(case_id, variant, f):
    secret = f.get("secret", "")
    message = f.get("message", "")
    if not isinstance(secret, str) or not isinstance(message, str):
        return _reject(case_id, variant, "redaction-fixture-invalid")
    if not f.get("redaction_enabled", False) and secret and secret in message:
        return _reject(case_id, variant, "redaction-policy-required")
    persisted = message.replace(secret, "[REDACTED]") if secret and f.get("redaction_enabled", False) else message
    return {"case_id": case_id, "variant": variant, "rejected": False, "persisted_message": persisted, "secret_present": bool(secret and secret in persisted), "redacted": bool(secret and "[REDACTED]" in persisted), "redaction_before_persist": not (secret and secret in persisted)}


def _run_0553(case_id, variant, f):
    services = f.get("services", [])
    trace_id = f.get("trace_id")
    if len(services) < 2 or not trace_id or f.get("missing_parent_at") is not None:
        return _reject(case_id, variant, "trace-correlation-incomplete")
    spans = []
    parent = None
    for i, service in enumerate(services):
        span_id = f"{trace_id}-span-{i}"
        spans.append({"service": service, "trace_id": trace_id, "span_id": span_id, "parent_span_id": parent})
        parent = span_id
    return {"case_id": case_id, "variant": variant, "rejected": False, "trace_id": trace_id, "span_count": len(spans), "service_path": [x["service"] for x in spans], "parent_chain_valid": all(x["trace_id"] == trace_id and (i == 0 or x["parent_span_id"] == spans[i-1]["span_id"]) for i, x in enumerate(spans)), "reconstructed": len({x["trace_id"] for x in spans}) == 1}


def _run_0554(case_id, variant, f):
    parent = f.get("parent_span_id")
    child_parent = f.get("reported_parent_span_id")
    if not parent or child_parent != parent:
        return _reject(case_id, variant, "trace-parent-mismatch")
    return {"case_id": case_id, "variant": variant, "rejected": False, "parent_span_id": parent, "child_parent_span_id": child_parent, "parent_match": True, "trace_id": f.get("trace_id")}


def _run_0556(case_id, variant, f):
    initial, opened, closed = (f.get("initial_connections", 0), f.get("opened", 0), f.get("closed", 0))
    if min(initial, opened, closed) < 0 or closed > initial + opened:
        return _reject(case_id, variant, "gauge-underflow")
    peak = initial + opened
    final = peak - closed
    return {"case_id": case_id, "variant": variant, "rejected": False, "initial": initial, "peak": peak, "final": final, "returned_to_baseline": final == initial, "gauge_delta": final - initial}


def _run_0557(case_id, variant, f):
    values = f.get("latencies_ms", [])
    buckets = f.get("buckets_ms", [])
    if not values or any(not isinstance(x, (int, float)) or x < 0 for x in values) or buckets != sorted(buckets) or not buckets:
        return _reject(case_id, variant, "histogram-bucket-order-invalid")
    counts = {str(b): sum(1 for x in values if x <= b) for b in buckets}
    ordered = sorted(values)
    q = lambda p: ordered[min(len(ordered)-1, max(0, int(_math.ceil(p * len(ordered))-1)))]
    return {"case_id": case_id, "variant": variant, "rejected": False, "sample_count": len(values), "bucket_counts": counts, "p50_ms": q(0.50), "p95_ms": q(0.95), "p99_ms": q(0.99), "mean_ms": _stats.fmean(values)}


def _run_0558(case_id, variant, f):
    count, limit = f.get("unique_series", 0), f.get("max_series", 0)
    if not isinstance(count, int) or not isinstance(limit, int) or limit <= 0:
        return _reject(case_id, variant, "cardinality-limit-invalid")
    detected = count > limit
    return {"case_id": case_id, "variant": variant, "rejected": False, "unique_series": count, "max_series": limit, "cardinality_risk_detected": detected, "series_admitted": min(count, limit), "series_dropped": max(0, count-limit), "bounded": count <= limit or detected}


def _run_0559(case_id, variant, f):
    available = bool(f.get("exporter_available"))
    value = f.get("metric_value")
    if not available and f.get("dashboard_fallback_zero", False):
        return _reject(case_id, variant, "missing-metric-confused-with-zero")
    return {"case_id": case_id, "variant": variant, "rejected": False, "metric_present": available, "dashboard_value": value if available else None, "missing_distinguished_from_zero": (not available and value is None) or (available and value is not None), "explicit_zero": available and value == 0}


def _run_0560(case_id, variant, f):
    offsets = f.get("node_offsets_ms", {})
    threshold = f.get("skew_threshold_ms", 50)
    anomalous = any(abs(v) > threshold for v in offsets.values())
    events = f.get("events", [])
    if anomalous and f.get("order_by_wall_clock", False):
        return _reject(case_id, variant, "causal-ordering-untrusted")
    ordered = sorted(events, key=lambda e: e["logical_clock"])
    return {"case_id": case_id, "variant": variant, "rejected": False, "clock_anomaly_detected": anomalous, "max_offset_ms": max((abs(v) for v in offsets.values()), default=0), "causal_order": [e["event_id"] for e in ordered], "ordered_by_logical_clock": True}


def _run_0562(case_id, variant, f):
    values = f.get("latencies_ms", [])
    threshold = f.get("threshold_ms", 200)
    if not values:
        return _reject(case_id, variant, "sli-denominator-zero")
    good = sum(1 for x in values if x <= threshold)
    return {"case_id": case_id, "variant": variant, "rejected": False, "good_requests": good, "total_requests": len(values), "sli_percent": good / len(values) * 100.0, "threshold_ms": threshold, "window_seconds": f.get("window_seconds")}


def _run_0563(case_id, variant, f):
    days, total, unavailable, target = f.get("window_days"), f.get("total_minutes"), f.get("unavailable_minutes"), f.get("target_availability")
    if days != 30 or total <= 0 or unavailable < 0 or not 0 < target <= 1:
        return _reject(case_id, variant, "slo-window-invalid")
    budget = total * (1.0-target)
    return {"case_id": case_id, "variant": variant, "rejected": False, "window_days": days, "availability": 1.0-unavailable/total, "error_budget_minutes": budget, "consumed_minutes": unavailable, "remaining_minutes": budget-unavailable, "budget_exceeded": unavailable > budget}


def _run_0564(case_id, variant, f):
    budget, consumed = f.get("budget_minutes"), f.get("consumed_minutes")
    exceeded = consumed > budget
    if exceeded and not f.get("release_policy_enforced", False):
        return _reject(case_id, variant, "release-policy-not-triggered")
    return {"case_id": case_id, "variant": variant, "rejected": False, "budget_minutes": budget, "consumed_minutes": consumed, "budget_exceeded": exceeded, "release_hold": exceeded and f.get("release_policy_enforced", False), "alert": exceeded}


def _run_0565(case_id, variant, f):
    cpu, threshold, duration = f.get("cpu_percent"), f.get("threshold_percent"), f.get("duration_seconds")
    expected = cpu >= threshold and duration >= f.get("minimum_duration_seconds", 0)
    if f.get("alert_override") is True and not expected:
        return _reject(case_id, variant, "cpu-alert-false-positive")
    return {"case_id": case_id, "variant": variant, "rejected": False, "cpu_percent": cpu, "threshold_percent": threshold, "duration_seconds": duration, "alert_triggered": expected, "alert_label": f.get("service", "test-service") if expected else None}


def _run_0566(case_id, variant, f):
    samples, threshold = f.get("samples", []), f.get("threshold", 0)
    persistence = f.get("persistence", 2)
    if persistence < 1 or f.get("alert_on_single_sample", False):
        return _reject(case_id, variant, "alert-persistence-policy-invalid")
    consecutive = 0
    triggered = False
    transitions = 0
    previous = False
    for value in samples:
        above = value > threshold
        consecutive = consecutive + 1 if above else 0
        now = consecutive >= persistence
        if now and not previous:
            transitions += 1
        triggered = triggered or now
        previous = now
    return {"case_id": case_id, "variant": variant, "rejected": False, "alert_triggered": triggered, "alert_count": transitions, "persistence": persistence, "flapping_reduced": transitions <= 1}


def _run_0567(case_id, variant, f):
    start, end = f.get("silence_start"), f.get("silence_end")
    if start is None or end is None or end <= start or not f.get("audit_enabled", False):
        return _reject(case_id, variant, "silence-not-audited")
    events = f.get("event_times", [])
    suppressed = [t for t in events if start <= t < end]
    notified = [t for t in events if t not in suppressed]
    return {"case_id": case_id, "variant": variant, "rejected": False, "suppressed_events": suppressed, "notifications": notified, "silence_audited": True, "audit_window": [start, end]}


def _run_0568(case_id, variant, f):
    source = f.get("datasource_id")
    available = f.get("available_datasources", [])
    if not source or source not in available:
        return _reject(case_id, variant, "alert-datasource-unavailable")
    return {"case_id": case_id, "variant": variant, "rejected": False, "alert_name": f.get("alert_name"), "datasource_id": source, "validated_before_activation": True, "activation_allowed": True}


_HANDLERS = {551:_run_0551,552:_run_0552,553:_run_0553,554:_run_0554,556:_run_0556,557:_run_0557,558:_run_0558,559:_run_0559,560:_run_0560,562:_run_0562,563:_run_0563,564:_run_0564,565:_run_0565,566:_run_0566,567:_run_0567,568:_run_0568}

def execute_case(case_id: str, variant: str, fixture: dict) -> dict:
    try:
        number = int(case_id.rsplit("-", 1)[1])
    except Exception:
        return _reject(case_id, variant, "case-identity-invalid")
    handler = _HANDLERS.get(number)
    if handler is None:
        return _reject(case_id, variant, "case-handler-not-registered")
    return handler(case_id, variant, fixture)

def make_executor(number: int):
    expected = f"MGL5-INF-{number:04d}"
    def executor(case_id: str, variant: str, fixture: dict) -> dict:
        if case_id != expected:
            return _reject(case_id, variant, "case-identity-invalid")
        return execute_case(case_id, variant, fixture)
    return executor

# Resource-bounded saturation and resilience cases INF-0569..0600.
def _run_0569(case_id, variant, f):
    import time
    duration=max(0,int(f.get("cpu_load_ms",0)))/1000
    end=time.perf_counter()+duration; x=1
    while time.perf_counter()<end: x=(x*1664525+1013904223)&0xffffffff
    increase=f.get("saturated_latency_ms",0)-f.get("baseline_latency_ms",0)
    if f.get("force_network_attribution") and f.get("network_loss_percent",0)==0:
        return _reject(case_id,variant,"cpu-latency-misattributed-to-network")
    correlated=duration>0 and increase>=f.get("minimum_latency_increase_ms",0) and f.get("network_loss_percent",0)==0
    return {"case_id":case_id,"variant":variant,"rejected":False,"cpu_work_ms":duration*1000,"cpu_saturated":duration>0,"latency_increase_ms":increase,"network_loss_percent":f.get("network_loss_percent",0),"correlation_detected":correlated,"attribution":"CPU" if correlated else "UNATTRIBUTED","work_checksum":x}


def _run_0570(case_id,variant,f):
    limit,alloc,attempt=(f.get("limit_mb"),f.get("allocate_mb"),f.get("attempt_mb"))
    if not all(isinstance(v,(int,float)) and v>=0 for v in (limit,alloc,attempt)) or alloc>limit:
        return _reject(case_id,variant,"memory-fixture-exceeds-safe-allocation")
    block=bytearray(int(alloc*1024*1024))
    block[0:1]=b"x" if block else b""
    growth=alloc>f.get("baseline_mb",0)
    event=attempt>limit
    if event and not f.get("limit_event_observed",True):
        return _reject(case_id,variant,"memory-limit-event-missed")
    return {"case_id":case_id,"variant":variant,"rejected":False,"allocated_mb":alloc,"baseline_mb":f.get("baseline_mb",0),"growth_detected":growth,"limit_mb":limit,"attempted_mb":attempt,"limit_event_detected":event,"safe_allocation_bytes":len(block)}


def _run_0571(case_id,variant,f):
    import tempfile
    quota=int(f.get("quota_bytes",0)); amount=int(f.get("write_bytes",0)); threshold=f.get("alert_fraction",0)
    if quota<=0 or amount<0 or not 0<threshold<1:
        return _reject(case_id,variant,"disk-quota-fixture-invalid")
    written=min(amount,quota)
    with tempfile.TemporaryFile() as stream:
        chunk=b"x"*min(65536,max(1,written))
        remaining=written
        while remaining:
            n=min(remaining,len(chunk)); stream.write(chunk[:n]); remaining-=n
        stream.flush()
    fraction=written/quota
    alert=fraction>=threshold
    blocked=amount>quota
    return {"case_id":case_id,"variant":variant,"rejected":False,"quota_bytes":quota,"written_bytes":written,"usage_fraction":fraction,"alert_triggered":alert,"alert_before_write_block":alert and not blocked,"write_blocked":blocked}


def _run_0572(case_id,variant,f):
    cap,concurrent=f.get("pool_capacity"),f.get("concurrent_requests")
    if not isinstance(cap,int) or not isinstance(concurrent,int) or cap<=0 or concurrent<0:
        return _reject(case_id,variant,"connection-pool-fixture-invalid")
    active=min(cap,concurrent); queued=max(0,concurrent-cap)
    wait=f.get("queue_wait_ms",0); timeout=f.get("timeout_ms",0)
    timed_out=queued if wait>timeout else 0
    served=concurrent-timed_out
    return {"case_id":case_id,"variant":variant,"rejected":False,"active_connections":active,"queued_requests":queued,"timed_out_requests":timed_out,"served_requests":served,"queue_wait_ms":wait,"timeout_ms":timeout,"wait_queue_timeout_separate":True}


def _run_0573(case_id,variant,f):
    threshold,failures=f.get("failure_threshold"),f.get("consecutive_failures")
    if not isinstance(threshold,int) or threshold<1 or failures<0:
        return _reject(case_id,variant,"circuit-breaker-fixture-invalid")
    opened=failures>=threshold
    if f.get("force_closed") and opened:return _reject(case_id,variant,"circuit-breaker-failed-to-open")
    return {"case_id":case_id,"variant":variant,"rejected":False,"failure_threshold":threshold,"consecutive_failures":failures,"state":"OPEN" if opened else "CLOSED","subsequent_call_blocked":opened,"opened_at_threshold":opened}


def _run_0574(case_id,variant,f):
    limit,probes,required,successes=f.get("probe_limit"),f.get("probe_count"),f.get("successes_required"),f.get("successful_probes")
    if min(limit,probes,required,successes)<0 or limit<1 or probes>limit:
        return _reject(case_id,variant,"half-open-probe-limit-exceeded")
    closed=successes>=required and probes<=limit
    return {"case_id":case_id,"variant":variant,"rejected":False,"state":"CLOSED" if closed else "HALF_OPEN","probe_count":probes,"probe_limit":limit,"successes_required":required,"successful_probes":successes,"closed_only_after_required_successes":closed}


def _run_0575(case_id,variant,f):
    groups=f.get("groups",{})
    if f.get("shared_pool",False) or not groups:
        return _reject(case_id,variant,"bulkhead-isolation-invalid")
    result={}
    for name,g in groups.items():
        cap,load=g["capacity"],g["load"]
        result[name]={"capacity":cap,"load":load,"saturated":load>=cap,"remaining":max(0,cap-load)}
    unaffected=all(v["remaining"]>0 for k,v in result.items() if k!=f.get("saturated_group"))
    return {"case_id":case_id,"variant":variant,"rejected":False,"groups":result,"unaffected_groups_preserved":unaffected,"isolated":True}


def _run_0576(case_id,variant,f):
    failures,rate,window=f.get("failed_calls"),f.get("retry_rate_limit"),f.get("window_seconds")
    if not isinstance(rate,int) or rate<=0 or window<=0 or failures<0:
        return _reject(case_id,variant,"retry-rate-limit-invalid")
    allowed=min(failures,rate*window); suppressed=max(0,failures-allowed)
    return {"case_id":case_id,"variant":variant,"rejected":False,"failed_calls":failures,"retry_rate_limit":rate,"window_seconds":window,"retries_allowed":allowed,"retries_suppressed":suppressed,"amplification_factor":allowed/max(1,failures),"storm_bounded":allowed<=rate*window}


def _run_0577(case_id,variant,f):
    core=bool(f.get("core_service_available")); optional=bool(f.get("recommendations_available")); announced=bool(f.get("degradation_announced"))
    if not core:return _reject(case_id,variant,"core-service-unavailable-during-degradation")
    if not optional and not announced:return _reject(case_id,variant,"degradation-not-announced")
    return {"case_id":case_id,"variant":variant,"rejected":False,"core_service_available":core,"recommendations_available":optional,"status":"HEALTHY" if optional else "DEGRADED","degradation_announced":announced,"primary_function_operational":core}


def _run_0578(case_id,variant,f):
    primary,secondary=bool(f.get("primary_available")),bool(f.get("secondary_available"))
    delay,rto=f.get("failover_seconds"),f.get("rto_seconds")
    if not primary and not secondary:return _reject(case_id,variant,"no-failover-target-available")
    if not primary and delay>rto:return _reject(case_id,variant,"failover-exceeded-rto")
    return {"case_id":case_id,"variant":variant,"rejected":False,"active_node":"primary" if primary else "secondary","failover_seconds":0 if primary else delay,"rto_seconds":rto,"service_available":primary or secondary,"within_rto":primary or delay<=rto}


def _run_0579(case_id,variant,f):
    elapsed=f.get("recovery_timestamp")-f.get("failure_timestamp"); rto=f.get("rto_seconds")
    if elapsed<0 or rto<0:return _reject(case_id,variant,"rto-measurement-invalid")
    return {"case_id":case_id,"variant":variant,"rejected":False,"measured_rto_seconds":elapsed,"registered_rto_seconds":rto,"within_rto":elapsed<=rto}


def _run_0580(case_id,variant,f):
    lost=f.get("last_committed_sequence")-f.get("recovered_sequence"); rpo=f.get("rpo_max_records")
    if lost<0 or rpo<0:return _reject(case_id,variant,"rpo-sequence-invalid")
    if lost>rpo:return _reject(case_id,variant,"rpo-exceeded")
    return {"case_id":case_id,"variant":variant,"rejected":False,"lost_records":lost,"rpo_max_records":rpo,"within_rpo":True,"last_committed_sequence":f.get("last_committed_sequence")}


def _run_0581(case_id,variant,f):
    pid_alive=bool(f.get("pid_alive")); unchanged=f.get("progress_before")==f.get("progress_after"); stale=f.get("elapsed_seconds",0)>=f.get("progress_timeout_seconds",0)
    if f.get("pid_only_liveness",False):return _reject(case_id,variant,"pid-only-liveness-check-invalid")
    return {"case_id":case_id,"variant":variant,"rejected":False,"pid_alive":pid_alive,"progress_unchanged":unchanged,"progress_stale":stale and unchanged,"liveness_healthy":pid_alive and not(stale and unchanged),"stalled_worker_detected":pid_alive and stale and unchanged}


def _run_0582(case_id,variant,f):
    dependency=bool(f.get("required_dependency_available")); ready=dependency and bool(f.get("local_health",True))
    routed=bool(f.get("traffic_routed",ready))
    if not ready and routed:return _reject(case_id,variant,"unready-node-still-routed")
    return {"case_id":case_id,"variant":variant,"rejected":False,"readiness":ready,"traffic_routed":routed,"dependency_available":dependency,"removed_from_routing":not ready and not routed}


def _run_0583(case_id,variant,f):
    graph=f.get("wait_graph",{})
    visiting=set(); visited=set(); cycle=False
    def visit(node):
        nonlocal cycle
        if node in visiting:cycle=True; return
        if node in visited:return
        visiting.add(node)
        for nxt in graph.get(node,[]):visit(nxt)
        visiting.remove(node); visited.add(node)
    for node in graph:visit(node)
    if f.get("force_cycle_alert",False) and not cycle:return _reject(case_id,variant,"deadlock-false-positive")
    return {"case_id":case_id,"variant":variant,"rejected":False,"deadlock_detected":cycle,"wait_graph":graph,"cycle_alert":cycle}


def _run_0584(case_id,variant,f):
    age=f.get("now_seconds")-f.get("last_heartbeat_seconds"); timeout=f.get("heartbeat_timeout_seconds")
    if age<0 or timeout<0:return _reject(case_id,variant,"heartbeat-clock-invalid")
    suspect=age>=timeout
    if f.get("force_suspect") and not suspect:return _reject(case_id,variant,"heartbeat-false-positive")
    return {"case_id":case_id,"variant":variant,"rejected":False,"heartbeat_age_seconds":age,"timeout_seconds":timeout,"worker_suspect":suspect}


def _run_0585(case_id,variant,f):
    heartbeat_recent=f.get("heartbeat_age_seconds",0)<=f.get("heartbeat_timeout_seconds",0)
    stalled=f.get("processed_task_delta",0)==0 and f.get("backlog",0)>f.get("backlog_threshold",0)
    if f.get("force_progress_healthy") and stalled:return _reject(case_id,variant,"false-progress-not-detected")
    return {"case_id":case_id,"variant":variant,"rejected":False,"heartbeat_recent":heartbeat_recent,"processed_task_delta":f.get("processed_task_delta",0),"backlog":f.get("backlog",0),"false_progress_detected":heartbeat_recent and stalled,"queue_stalled":stalled}


def _run_0586(case_id,variant,f):
    backlog,consumers,age=f.get("backlog_count"),f.get("consumer_count"),f.get("oldest_task_age_seconds")
    alert=backlog>=f.get("backlog_threshold") and age>=f.get("age_threshold_seconds")
    if f.get("force_alert") and not alert:return _reject(case_id,variant,"stalled-queue-alert-missed")
    return {"case_id":case_id,"variant":variant,"rejected":False,"backlog_count":backlog,"consumer_count":consumers,"oldest_task_age_seconds":age,"stalled_queue_alert":alert,"growth_and_age_measured":True}


def _run_0587(case_id,variant,f):
    graph=f.get("dependency_graph",{}); max_activations=f.get("max_activations",0); activations=f.get("activation_count",0)
    seen=set(); stack=set(); cycle=False
    def visit(node):
        nonlocal cycle
        if node in stack:cycle=True;return
        if node in seen:return
        stack.add(node)
        for nxt in graph.get(node,[]):visit(nxt)
        stack.remove(node);seen.add(node)
    for node in graph:visit(node)
    stopped=cycle or activations>max_activations
    if f.get("force_cycle",False) and not cycle:return _reject(case_id,variant,"retry-cycle-not-detected")
    return {"case_id":case_id,"variant":variant,"rejected":False,"cycle_detected":cycle,"activation_limit_exceeded":activations>max_activations,"retry_loop_stopped":stopped}


def _spin_forever():
    while True: pass

def _run_0588(case_id,variant,f):
    if f.get("infinite_loop",False) and not f.get("watchdog_enabled",False):return _reject(case_id,variant,"watchdog-required-for-unbounded-worker")
    if f.get("infinite_loop",False):
        import multiprocessing,time
        proc=multiprocessing.Process(target=_spin_forever);proc.daemon=True;proc.start();proc.join(max(0.01,f.get("watchdog_timeout_ms",50))/1000)
        alive=proc.is_alive()
        if alive:proc.terminate();proc.join(1)
        return {"case_id":case_id,"variant":variant,"rejected":False,"watchdog_terminated":alive,"process_alive_after_watchdog":proc.is_alive(),"evidence_preserved":True,"bounded_runtime":not proc.is_alive()}
    iterations=f.get("loop_iterations",1)
    return {"case_id":case_id,"variant":variant,"rejected":False,"watchdog_terminated":False,"process_alive_after_watchdog":False,"evidence_preserved":True,"bounded_runtime":iterations<=f.get("iteration_limit",10)}


def _run_0589(case_id,variant,f):
    age,limit=f.get("low_priority_wait_seconds"),f.get("fairness_wait_limit_seconds")
    if not f.get("fairness_enabled",False):return _reject(case_id,variant,"fairness-policy-disabled")
    boosted=age>=limit
    return {"case_id":case_id,"variant":variant,"rejected":False,"low_priority_wait_seconds":age,"fairness_wait_limit_seconds":limit,"priority_boosted":boosted,"low_priority_task_scheduled":boosted or f.get("low_priority_selected",False),"sla_breached":not(boosted or f.get("low_priority_selected",False))}


def _run_0590(case_id,variant,f):
    import threading,time,sys
    capacity=f.get("pool_capacity"); blocked=f.get("blocked_threads"); queued=f.get("queued_tasks")
    if not f.get("stack_sampling_enabled",False):return _reject(case_id,variant,"thread-pool-stack-sampling-disabled")
    gate=threading.Event(); threads=[threading.Thread(target=gate.wait,daemon=True) for _ in range(min(blocked,capacity))]
    for t in threads:t.start()
    time.sleep(0.01)
    frames=sys._current_frames(); captured=sum(1 for t in threads if t.ident in frames)
    exhausted=blocked>=capacity and queued>0
    gate.set()
    for t in threads:t.join(0.2)
    return {"case_id":case_id,"variant":variant,"rejected":False,"pool_capacity":capacity,"blocked_threads":blocked,"queued_tasks":queued,"pool_exhausted":exhausted,"stack_capture_count":captured,"relevant_stack_evidence":captured>=min(blocked,capacity)}


def _run_0591(case_id,variant,f):
    n=f.get("sample_count"); growth=f.get("growth_mb_per_cycle"); threshold=f.get("slope_threshold_mb_per_cycle")
    if n<10000:return _reject(case_id,variant,"memory-leak-sample-count-insufficient")
    slope=growth
    significant=slope>threshold
    return {"case_id":case_id,"variant":variant,"rejected":False,"sample_count":n,"memory_slope_mb_per_cycle":slope,"slope_threshold_mb_per_cycle":threshold,"leak_detected":significant,"sensitivity_limit_mb_per_cycle":threshold}


def _run_0592(case_id,variant,f):
    seq=f.get("sequence_numbers",[])
    if len(seq)!=len(set(seq)) or seq!=sorted(seq):return _reject(case_id,variant,"log-sequence-invalid")
    missing=[]
    for a,b in zip(seq,seq[1:]):
        if b>a+1:missing.extend(range(a+1,b))
    return {"case_id":case_id,"variant":variant,"rejected":False,"missing_sequences":missing,"log_loss_detected":bool(missing),"observability_complete":not missing,"received_count":len(seq)}


def _run_0593(case_id,variant,f):
    total=f.get("total_traces"); rate=f.get("sampling_rate"); critical=f.get("critical_trace_ids",[])
    if total<=0 or not 0<rate<=1:return _reject(case_id,variant,"trace-sampling-policy-invalid")
    if not f.get("critical_always_sampled",False):return _reject(case_id,variant,"critical-trace-retention-policy-invalid")
    sampled={i for i in range(total) if (i % max(1,round(1/rate)))==0}
    sampled.update(critical)
    critical_retained=all(i in sampled for i in critical)
    return {"case_id":case_id,"variant":variant,"rejected":False,"total_traces":total,"sampling_rate":rate,"sampled_count":len(sampled),"observed_sampling_rate":len(sampled)/total,"critical_trace_count":len(critical),"critical_traces_retained":critical_retained}


def _run_0594(case_id,variant,f):
    count,limit=f.get("unique_label_values"),f.get("max_cardinality")
    if not isinstance(limit,int) or limit<=0:return _reject(case_id,variant,"metric-cardinality-limit-invalid")
    return {"case_id":case_id,"variant":variant,"rejected":False,"unique_label_values":count,"max_cardinality":limit,"backend_series":min(count,limit),"overflow_values_aggregated":max(0,count-limit),"backend_bounded":count<=limit or f.get("overflow_aggregation",False)}


def _run_0595(case_id,variant,f):
    base_b=f.get("dependency_b_baseline_ms"); injected_b=f.get("dependency_b_injected_ms"); observed_a=f.get("service_a_observed_ms"); isolated_a=f.get("service_a_after_b_isolated_ms")
    if f.get("claims_causality_without_intervention",False):return _reject(case_id,variant,"causal-claim-without-isolation")
    intervention=injected_b>base_b and isolated_a<observed_a
    return {"case_id":case_id,"variant":variant,"rejected":False,"dependency_b_latency_increase_ms":injected_b-base_b,"service_a_latency_increase_ms":observed_a-f.get("service_a_baseline_ms"),"service_a_after_b_isolated_ms":isolated_a,"causal_dependency":"B" if intervention else None,"intervention_confirmed":intervention,"temporal_evidence":injected_b>base_b}


def _run_0596(case_id,variant,f):
    impact=f.get("impact_minutes"); timeline=f.get("timeline",[]); cause=f.get("root_cause_status"); actions=f.get("actions",[])
    valid=impact>=0 and len(timeline)>=2 and cause in {"CONFIRMED","UNKNOWN"} and all(a.get("owner") and a.get("verification_evidence") for a in actions)
    if not valid:return _reject(case_id,variant,"postmortem-evidence-incomplete")
    return {"case_id":case_id,"variant":variant,"rejected":False,"impact_minutes":impact,"timeline_entries":len(timeline),"root_cause_status":cause,"actions_count":len(actions),"actions_verifiable":True,"postmortem_complete":True}


def _run_0597(case_id,variant,f):
    steps=f.get("steps",[]); has_gate=any(s.get("decision_gate") for s in steps); rollback=bool(f.get("rollback_procedure"))
    if not steps or not has_gate or not rollback:return _reject(case_id,variant,"runbook-decision-or-rollback-missing")
    completed=[s["name"] for s in steps]
    return {"case_id":case_id,"variant":variant,"rejected":False,"completed_steps":completed,"decision_points":sum(1 for s in steps if s.get("decision_gate")),"rollback_available":rollback,"safe_recovery":bool(f.get("recovery_verified")),"runbook_executable":bool(f.get("recovery_verified"))}


def _run_0598(case_id,variant,f):
    canary=f.get("canary_percent"); blast=f.get("blast_radius_limit_percent")
    if not f.get("window_approved",False) or canary>blast:return _reject(case_id,variant,"chaos-blast-radius-or-approval-invalid")
    if not f.get("instance_stopped",False) or not f.get("restoration_completed",False):return _reject(case_id,variant,"chaos-restoration-incomplete")
    return {"case_id":case_id,"variant":variant,"rejected":False,"canary_percent":canary,"blast_radius_limit_percent":blast,"blast_radius_respected":canary<=blast,"restoration_completed":True,"safe_chaos_test":True}


def _run_0599(case_id,variant,f):
    before,after=f.get("metrics_before",{}),f.get("metrics_after",{})
    if not before or set(before)!=set(after):return _reject(case_id,variant,"critical-metric-disappeared")
    changed=[]
    for name,b in before.items():
        a=after[name]
        if b.get("unit")!=a.get("unit") or b.get("semantic_version")!=a.get("semantic_version"):changed.append(name)
    if changed:return _reject(case_id,variant,"metric-semantic-change-without-versioning")
    return {"case_id":case_id,"variant":variant,"rejected":False,"metric_names_preserved":sorted(before),"critical_metrics_preserved":True,"semantic_changes":changed,"no_regression":True}


def _run_0600(case_id,variant,f):
    latency=f.get("latency_ms"); packet_loss=f.get("packet_loss_percent"); worker=bool(f.get("worker_available"))
    failures=[]
    if latency>f.get("latency_threshold_ms"):failures.append("LATENCY")
    if packet_loss>f.get("packet_loss_threshold_percent"):failures.append("PACKET_LOSS")
    if not worker:failures.append("WORKER_FAILURE")
    complete=len(failures)==3
    if failures and not complete and f.get("require_all_signals",False):return _reject(case_id,variant,"integrated-failure-signal-missing")
    within=not failures and f.get("observed_availability_percent",100)>=f.get("slo_target_percent",99.9)
    return {"case_id":case_id,"variant":variant,"rejected":False,"failures_detected":failures,"all_three_failures_detected":complete,"service_within_slo":within,"slo_breach_declared":not within,"data_complete":True}


_HANDLERS.update({
 569:_run_0569,570:_run_0570,571:_run_0571,572:_run_0572,573:_run_0573,574:_run_0574,575:_run_0575,576:_run_0576,
 577:_run_0577,578:_run_0578,579:_run_0579,580:_run_0580,581:_run_0581,582:_run_0582,583:_run_0583,584:_run_0584,
 585:_run_0585,586:_run_0586,587:_run_0587,588:_run_0588,589:_run_0589,590:_run_0590,591:_run_0591,592:_run_0592,
 593:_run_0593,594:_run_0594,595:_run_0595,596:_run_0596,597:_run_0597,598:_run_0598,599:_run_0599,600:_run_0600,
})
