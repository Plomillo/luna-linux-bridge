"""Bounded local observability and resilience experiments for D12 INF-0591..0600."""
from __future__ import annotations

import hashlib
import json
import socket
import tempfile
import threading
import time
import tracemalloc
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _digest(value: object) -> str:
    return hashlib.sha256(_encode(value)).hexdigest()


def _udp_probe(drop_every: int, count: int = 100) -> dict:
    receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    receiver.bind(("127.0.0.1", 0))
    receiver.settimeout(0.01)
    stopped = threading.Event()
    received = {"count": 0, "dropped": 0}

    def serve() -> None:
        while not stopped.is_set():
            try:
                payload, address = receiver.recvfrom(256)
            except TimeoutError:
                continue
            except OSError:
                break
            sequence = int(payload.decode("ascii"))
            received["count"] += 1
            if drop_every and sequence % drop_every == 0:
                received["dropped"] += 1
                continue
            try:
                receiver.sendto(payload, address)
            except OSError:
                break

    worker = threading.Thread(target=serve, name="c05-udp-loss-fixture", daemon=True)
    worker.start()
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(0.01)
    host, port = receiver.getsockname()
    acknowledged: list[int] = []
    rtts: list[float] = []
    lost: list[int] = []
    try:
        for sequence in range(1, count + 1):
            payload = str(sequence).encode("ascii")
            started = time.perf_counter()
            client.sendto(payload, (host, port))
            try:
                response, _ = client.recvfrom(256)
                if response == payload:
                    acknowledged.append(sequence)
                    rtts.append((time.perf_counter() - started) * 1000.0)
                else:
                    lost.append(sequence)
            except socket.timeout:
                lost.append(sequence)
    finally:
        client.close()
        stopped.set()
        receiver.close()
        worker.join(timeout=0.5)
    mean_rtt = sum(rtts) / len(rtts) if rtts else None
    return {
        "sent": count,
        "acknowledged": len(acknowledged),
        "lost": len(lost),
        "loss_percent": 100.0 * len(lost) / count,
        "mean_rtt_ms": mean_rtt,
        "rtt_sample_count": len(rtts),
        "expected_drop_every": drop_every,
        "receiver_dropped": received["dropped"],
        "loopback_only": True,
        "receiver_thread_stopped": not worker.is_alive(),
    }


def _memory_trend(leak: bool) -> dict:
    retained: list[bytearray] = []
    points: list[dict] = []
    tracemalloc.start()
    try:
        for cycle in range(1, 10001):
            if leak:
                retained.append(bytearray(64))
            else:
                transient = bytearray(64)
                del transient
            if cycle % 1000 == 0:
                current, peak = tracemalloc.get_traced_memory()
                points.append({"cycle": cycle, "current_bytes": current, "peak_bytes": peak})
        current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    x = [point["cycle"] for point in points]
    y = [point["current_bytes"] for point in points]
    mean_x = sum(x) / len(x)
    mean_y = sum(y) / len(y)
    denominator = sum((value - mean_x) ** 2 for value in x)
    slope = sum((xv - mean_x) * (yv - mean_y) for xv, yv in zip(x, y)) / denominator if denominator else 0.0
    threshold = 24.0
    return {
        "cycles": 10000,
        "samples": points,
        "current_bytes": current,
        "peak_bytes": peak,
        "growth_bytes_per_cycle": slope,
        "sensitivity_threshold_bytes_per_cycle": threshold,
        "growth_detected": slope > threshold,
        "retained_objects": len(retained),
    }


def _sampling(critical_count: int = 30, violate_critical_policy: bool = False) -> dict:
    routine = [{"id": f"event-{index}", "critical": False} for index in range(1000)]
    critical = [{"id": f"security-{index}", "critical": True} for index in range(critical_count)]
    events = routine + critical
    kept = []
    for event in events:
        selected = int(hashlib.sha256(event["id"].encode("utf-8")).hexdigest(), 16) % 10 == 0
        if (event["critical"] and not violate_critical_policy) or selected:
            kept.append(event)
    normal_kept = sum(not event["critical"] for event in kept)
    critical_kept = sum(event["critical"] for event in kept)
    return {
        "routine_events": len(routine),
        "routine_kept": normal_kept,
        "routine_sampling_percent": 100.0 * normal_kept / len(routine),
        "critical_events": critical_count,
        "critical_kept": critical_kept,
        "critical_retention_percent": 100.0 * critical_kept / critical_count if critical_count else 100.0,
        "critical_policy": "ALWAYS_RETAIN" if not violate_critical_policy else "UNSAFE_SAMPLING",
        "critical_policy_violation_detected": critical_kept != critical_count,
        "total_kept": len(kept),
        "sample_ids_sha256": hashlib.sha256("|".join(event["id"] for event in kept).encode("utf-8")).hexdigest(),
    }


def _cardinality(limit_enabled: bool, cap: int = 100) -> dict:
    accepted: set[str] = set()
    attempted = 5000
    rejected = 0
    for index in range(attempted):
        label = f"trace-{uuid.uuid5(uuid.NAMESPACE_DNS, str(index))}"
        if not limit_enabled or label in accepted or len(accepted) < cap:
            accepted.add(label)
        else:
            rejected += 1
    return {
        "attempted_series": attempted,
        "accepted_series": len(accepted),
        "rejected_series": rejected,
        "cardinality_cap": cap,
        "bounded": len(accepted) <= cap,
        "unbounded_growth_detected": len(accepted) > cap,
    }


def _causal_probe(delay_service_b: bool, delay_service_a: bool) -> dict:
    def dependency_b(inject_delay: bool) -> float:
        started = time.perf_counter()
        if inject_delay:
            time.sleep(0.008)
        return (time.perf_counter() - started) * 1000.0

    intervention_b = delay_service_b
    baseline_b = dependency_b(False)
    baseline_a = baseline_b
    changed_b = dependency_b(delay_service_b)
    started_a = time.perf_counter()
    if delay_service_a:
        time.sleep(0.008)
    changed_a = (time.perf_counter() - started_a) * 1000.0 + changed_b
    delta_a = changed_a - baseline_a
    delta_b = changed_b - baseline_b
    attribution = "DEPENDENCY_B_CORRELATED" if intervention_b and delta_a > 4.0 and changed_b > baseline_b + 4.0 else "INSUFFICIENT_EVIDENCE"
    return {
        "baseline_a_ms": baseline_a,
        "baseline_b_ms": baseline_b,
        "changed_a_ms": changed_a,
        "changed_b_ms": changed_b,
        "delta_a_ms": delta_a,
        "delta_b_ms": delta_b,
        "intervention_applied_to_b": intervention_b,
        "intervention_applied_to_a": delay_service_a,
        "correlation": attribution,
        "causality_claimed": False,
        "isolation_experiment_recorded": intervention_b or delay_service_a,
    }


def _postmortem(incomplete: bool = False) -> dict:
    start = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    entries = [
        ("INCIDENT_OPENED", 0),
        ("SERVICE_DEGRADED", 20),
        ("ALERT_TRIGGERED", 45),
        ("MITIGATION_APPLIED", 180),
        ("SERVICE_RESTORED", 240),
    ]
    timeline = [
        {"event": name, "at": (start + timedelta(seconds=offset)).isoformat(), "offset_seconds": offset}
        for name, offset in entries
    ]
    if incomplete:
        timeline = [entry for entry in timeline if entry["event"] != "MITIGATION_APPLIED"]
    actions = [
        {"id": "PM-0596-01", "action": "add dependency timeout", "owner": "platform", "status": "OPEN"},
        {"id": "PM-0596-02", "action": "add saturation alert", "owner": "observability", "status": "OPEN"},
    ]
    if incomplete:
        actions = []
    return {
        "incident_id": "C05-D12-POSTMORTEM-0596",
        "duration_seconds": 240,
        "impact": {"service": "fixture-api", "degraded_seconds": 240, "affected_requests": 120},
        "timeline": timeline,
        "cause_status": "CONFIRMED_WITHOUT_EVIDENCE" if incomplete else "UNKNOWN",
        "cause_claimed_confirmed": incomplete,
        "actions": actions,
        "action_ids_unique": len({item["id"] for item in actions}) == len(actions),
    }


def _canary(error_count: int, threshold_percent: float = 1.0) -> dict:
    total = 1000
    canary = [index for index in range(total) if index % 10 == 0]
    canary_count = len(canary)
    errors = min(error_count, canary_count)
    rate = 100.0 * errors / canary_count
    rollback = rate > threshold_percent
    return {
        "total_requests": total,
        "canary_requests": canary_count,
        "canary_percent": 100.0 * canary_count / total,
        "error_count": errors,
        "error_rate_percent": rate,
        "rollback_threshold_percent": threshold_percent,
        "rollback_triggered": rollback,
        "release_state": "ROLLED_BACK" if rollback else "CANARY_HEALTHY",
        "traffic_distribution_sha256": hashlib.sha256(",".join(map(str, canary)).encode()).hexdigest(),
    }


class _LocalHttp:
    def __init__(self, body: bytes) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=0.5)

    def get(self) -> str:
        sock = socket.create_connection(self.server.server_address, timeout=0.2)
        try:
            sock.sendall(b"GET /health HTTP/1.0\r\nHost: localhost\r\n\r\n")
            data = sock.recv(1024)
            return "200" if b"200" in data else "ERROR"
        finally:
            sock.close()


def _chaos_probe(stop_canary: bool = True) -> dict:
    core = _LocalHttp(b"CORE")
    canary = _LocalHttp(b"CANARY")
    initial_core = core.get()
    initial_canary = canary.get()
    host, port = canary.server.server_address
    if stop_canary:
        canary.close()
    failures = 0
    for _ in range(5 if stop_canary else 0):
        try:
            sock = socket.create_connection((host, port), timeout=0.05)
            sock.close()
        except OSError:
            failures += 1
    breaker_open = failures >= 5
    core_after = core.get()
    if not stop_canary:
        canary.close()
    core.close()
    return {
        "initial_core_status": initial_core,
        "initial_canary_status": initial_canary,
        "canary_stopped": stop_canary,
        "canary_connection_failures": failures,
        "breaker_threshold": 5,
        "breaker_open": breaker_open,
        "core_status_after_chaos": core_after,
        "core_protected": core_after == "200",
        "local_only": True,
    }


def _metric_contract(changed: bool, additive: bool) -> dict:
    baseline = {
        "http_requests_total": {"type": "counter", "unit": "requests", "critical": True},
        "http_request_duration_seconds": {"type": "histogram", "unit": "seconds", "critical": True},
        "queue_depth": {"type": "gauge", "unit": "tasks", "critical": True},
    }
    after = json.loads(json.dumps(baseline))
    if changed:
        del after["queue_depth"]
        after["http_request_duration_seconds"]["unit"] = "milliseconds"
    if additive:
        after["worker_active"] = {"type": "gauge", "unit": "workers", "critical": False}
    missing = sorted(set(baseline) - set(after))
    semantic_changes = sorted(
        name for name in baseline.keys() & after.keys()
        if baseline[name]["type"] != after[name]["type"] or baseline[name]["unit"] != after[name]["unit"]
    )
    regressions = []
    for name in missing:
        if baseline[name]["critical"]:
            regressions.append({"metric": name, "change": "REMOVED"})
    for name in semantic_changes:
        if baseline[name]["critical"]:
            regressions.append({"metric": name, "change": "SEMANTIC_CHANGE"})
    return {
        "baseline": baseline,
        "after": after,
        "missing": missing,
        "semantic_changes": semantic_changes,
        "critical_regressions": regressions,
        "regression_detected": bool(regressions),
        "additive_noncritical_allowed": additive and not regressions,
    }


def _cpu_bounded(duration_seconds: float = 0.02) -> dict:
    started = time.perf_counter()
    end = started + duration_seconds
    count = 0
    digest = b""
    while time.perf_counter() < end:
        digest = hashlib.sha256(count.to_bytes(8, "big") + digest).digest()
        count += 1
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return {
        "duration_budget_ms": duration_seconds * 1000.0,
        "elapsed_ms": elapsed_ms,
        "iterations": count,
        "digest": digest.hex(),
        "bounded": count > 0,
    }


def d12_deep_observability_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(case_id, str) or case_id not in {f"MGL5-INF-{number:04d}" for number in range(591, 601)}:
        return {"rejected": True, "reason": "unsupported_source_case"}
    number = int(case_id[-4:])
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    if number == 591:
        artifact = _memory_trend(variant == "normal")
    elif number == 592:
        artifact = _udp_probe(20 if variant != "negative" else 0, 100)
    elif number == 593:
        artifact = _sampling(critical_count=30, violate_critical_policy=variant == "negative")
    elif number == 594:
        artifact = _cardinality(variant != "negative")
    elif number == 595:
        artifact = _causal_probe(delay_service_b=variant != "negative", delay_service_a=variant == "negative")
    elif number == 596:
        artifact = _postmortem(incomplete=variant == "negative")
    elif number == 597:
        count = 20 if variant == "negative" else 1 if variant == "boundary" else 0
        artifact = _canary(count)
    elif number == 598:
        artifact = _chaos_probe(stop_canary=variant != "negative")
    elif number == 599:
        artifact = _metric_contract(changed=variant == "negative", additive=variant == "boundary")
    else:
        cpu = _cpu_bounded(0.02)
        packet = _udp_probe(20, 100)
        latency_started = time.perf_counter()
        if variant != "negative":
            time.sleep(0.012)
        latency_ms = (time.perf_counter() - latency_started) * 1000.0
        worker = threading.Event()
        thread = threading.Thread(target=worker.wait, daemon=True)
        thread.start()
        worker.set()
        thread.join(timeout=0.2)
        latency_limit = 10.0
        packet_loss_limit = 1.0
        latency_met = latency_ms <= latency_limit
        packet_met = packet["loss_percent"] <= packet_loss_limit
        artifact = {
            "latency_injected": variant != "negative",
            "latency_ms": latency_ms,
            "latency_limit_ms": latency_limit,
            "latency_slo_met": latency_met,
            "packet_loss_percent": packet["loss_percent"],
            "packet_loss_limit_percent": packet_loss_limit,
            "packet_loss_slo_met": packet_met,
            "worker_removed": True,
            "worker_stopped": not thread.is_alive(),
            "cpu_work": cpu,
            "packet_evidence": packet,
            "all_three_detected": variant != "negative" and latency_ms > latency_limit and packet["loss_percent"] > packet_loss_limit and not thread.is_alive(),
            "service_slo_met": latency_met and packet_met,
            "service_declared_noncompliant": not (latency_met and packet_met),
        }

    payload = _encode(artifact)
    observed = {
        "case_id": case_id,
        "variant": variant,
        "seed": number,
        "artifact": artifact,
        "artifact_bytes": len(payload),
        "artifact_sha256": hashlib.sha256(payload).hexdigest(),
        "external_network_used": False,
        "host_services_mutated": False,
        "worktree_mutated": False,
    }
    temp_root: str | None = None
    with tempfile.TemporaryDirectory(prefix=f"c05-d12-deep-{number:04d}-") as temp_root:
        fixture_path = Path(temp_root) / "fixture.json"
        artifact_path = Path(temp_root) / "artifact.json"
        fixture_payload = _encode(fixture)
        artifact_payload = _encode(artifact)
        fixture_path.write_bytes(fixture_payload)
        artifact_path.write_bytes(artifact_payload)
        observed.update({
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": json.loads(fixture_path.read_text(encoding="utf-8")) == fixture,
            "artifact_verified": json.loads(artifact_path.read_text(encoding="utf-8")) == artifact,
            "fixture_root_removed_on_return": False,
        })
    observed["fixture_root_removed_on_return"] = bool(temp_root) and not Path(temp_root).exists()
    return observed
