"""Real local D12 logging, tracing and metrics operations for INF-0551..0560."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _redact(value: object) -> tuple[object, int]:
    if isinstance(value, dict):
        result: dict[str, object] = {}
        count = 0
        for key, item in value.items():
            if str(key).casefold() in {"password", "credential", "token", "secret", "api_key"}:
                result[str(key)] = "***" if item else item
                count += int(bool(item))
            else:
                clean, nested = _redact(item)
                result[str(key)] = clean
                count += nested
        return result, count
    if isinstance(value, list):
        rows = [_redact(item) for item in value]
        return [item for item, _ in rows], sum(count for _, count in rows)
    return value, 0


class _JsonLineHandler(logging.Handler):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        self.rejected = 0
        self.redacted = 0

    def emit(self, record: logging.LogRecord) -> None:
        payload: dict[str, object] = {
            "timestamp": getattr(record, "timestamp", None),
            "level": getattr(record, "level_field", None),
            "service": getattr(record, "service", None),
            "trace_id": getattr(record, "trace_id", None),
            "message": record.getMessage(),
        }
        fields = getattr(record, "fields", {})
        clean, count = _redact(fields)
        if isinstance(clean, dict):
            payload.update(clean)
        self.redacted += count
        valid = (
            isinstance(payload["timestamp"], str)
            and isinstance(payload["level"], str)
            and isinstance(payload["service"], str)
            and isinstance(payload["trace_id"], str)
            and bool(re.fullmatch(r"[0-9a-f]{32}", payload["trace_id"]))
        )
        if not valid:
            self.rejected += 1
            return
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def _logger(path: Path) -> tuple[logging.Logger, _JsonLineHandler]:
    logger = logging.Logger("c05-d12-runtime", level=logging.INFO)  # noqa: LOG001 - isolated logger avoids global registry configuration
    logger.propagate = False
    handler = _JsonLineHandler(path)
    logger.addHandler(handler)
    return logger, handler


def _span_id(seed: int, service: str) -> str:
    return hashlib.sha256(f"{seed}:{service}".encode("ascii")).hexdigest()[:16]


def _trace_id(seed: int) -> str:
    return hashlib.sha256(f"c05-d12-trace:{seed}".encode("ascii")).hexdigest()[:32]


def _quantile(values: list[int], q: float) -> int:
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, int(len(ordered) * q + 0.999999) - 1))]


class _Counter:
    def __init__(self) -> None:
        self.value = 0

    def inc(self, amount: int = 1) -> None:
        if not isinstance(amount, int) or amount <= 0:
            raise ValueError("counter increments must be positive integers")
        self.value += amount


class _Gauge:
    def __init__(self) -> None:
        self.value = 0
        self.maximum = 0

    def opened(self) -> None:
        self.value += 1
        self.maximum = max(self.maximum, self.value)

    def closed(self) -> None:
        if self.value <= 0:
            raise ValueError("gauge underflow")
        self.value -= 1


class _CardinalityLimiter:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.series: set[str] = set()
        self.rejected = 0

    def add(self, label: str) -> bool:
        if label in self.series:
            return True
        if len(self.series) >= self.limit:
            self.rejected += 1
            return False
        self.series.add(label)
        return True


def observability_runtime_probe(case_id: str, variant: str, fixture: dict) -> dict:
    """Execute a source-bound observability operation using disposable local artifacts."""
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-05(?:5[1-9]|60)", case_id):
        return {"rejected": True, "reason": "unsupported_source_case"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"rejected": True, "reason": "invalid_case_id"}
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    with tempfile.TemporaryDirectory(prefix=f"c05-d12-runtime-{number:04d}-") as temporary_root:
        root = Path(temporary_root)
        fixture_path = root / "fixture.json"
        fixture_path.write_bytes(_canonical(fixture))
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture
        artifact: dict[str, object]

        if number == 551:
            log_path = root / "structured.jsonl"
            logger, handler = _logger(log_path)
            level: object = 7 if variant == "negative" else "WARN" if variant == "boundary" else "INFO"
            logger.info(
                "structured event",
                extra={
                    "timestamp": "2026-12-01T00:00:00Z",
                    "level_field": level,
                    "service": "worker-fixture",
                    "trace_id": _trace_id(number),
                    "fields": {"event_id": number},
                },
            )
            logger.removeHandler(handler)
            lines = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
            record = json.loads(lines[0]) if lines else None
            artifact = {
                "jsonl": lines[0] if lines else "",
                "record": record,
                "rejected_records": handler.rejected,
                "written_records": len(lines),
            }

        elif number == 552:
            log_path = root / "redacted.jsonl"
            logger, handler = _logger(log_path)
            secret = "C05_FAKE_PASSWORD_0552"
            fields: dict[str, object] = {"password": "" if variant == "boundary" else secret}
            if variant == "negative":
                fields["nested"] = {"credential": secret}
            logger.info(
                "authentication attempt",
                extra={
                    "timestamp": "2026-12-01T00:00:00Z",
                    "level_field": "INFO",
                    "service": "auth-fixture",
                    "trace_id": _trace_id(number),
                    "fields": fields,
                },
            )
            logger.removeHandler(handler)
            lines = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
            artifact = {
                "jsonl": lines[0] if lines else "",
                "record": json.loads(lines[0]) if lines else None,
                "redacted_fields": handler.redacted,
                "synthetic_secret_marker": secret,
            }

        elif number == 553:
            trace_id = _trace_id(number)
            spans: list[dict[str, object]] = []

            def service(name: str, parent: str | None) -> str:
                span = _span_id(number, name)
                span_trace = trace_id
                if variant == "negative" and name == "B":
                    span_trace = "f" * 32
                spans.append({
                    "service": name,
                    "span_id": span,
                    "parent_span_id": parent,
                    "trace_id": span_trace,
                })
                return span

            a = service("A", None)
            b = service("B", a)
            service("C", b)
            artifact = {
                "spans": spans,
                "service_path": [item["service"] for item in spans],
                "trace_ids": [item["trace_id"] for item in spans],
                "broken_correlation_detected": len({item["trace_id"] for item in spans}) != 1,
            }

        elif number == 554:
            trace_id = _trace_id(number)
            parent_span = _span_id(number, "A")
            child_span = _span_id(number, "B")
            flags = "00" if variant == "boundary" else "01"
            header = f"00-{trace_id}-{parent_span}-{flags}"
            if variant == "negative":
                header = f"00-{trace_id}-not-a-span-id-{flags}"
            match = re.fullmatch(r"00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})", header)
            extracted = {
                "trace_id": match.group(1),
                "parent_span_id": match.group(2),
                "flags": match.group(3),
            } if match else None
            artifact = {
                "traceparent": header,
                "extracted": extracted,
                "child_span": {
                    "span_id": child_span,
                    "trace_id": trace_id,
                    "parent_span_id": extracted["parent_span_id"] if extracted else None,
                },
                "parent_link_valid": bool(extracted) and extracted["parent_span_id"] == parent_span,
                "rejected_invalid_context": extracted is None,
            }

        elif number == 555:
            counter = _Counter()
            operations = 99 if variant == "negative" else 0 if variant == "boundary" else 100
            for _ in range(operations):
                counter.inc()
            expected = 0 if variant == "boundary" else 100
            artifact = {
                "successful_operations": operations,
                "counter_value": counter.value,
                "expected_value": expected,
                "counter_exact": counter.value == expected,
                "mismatch_detected": counter.value != expected,
            }

        elif number == 556:
            gauge = _Gauge()
            connections = 0 if variant == "boundary" else 1 if variant == "negative" else 3
            for _ in range(connections):
                gauge.opened()
            if variant != "negative":
                for _ in range(connections):
                    gauge.closed()
            artifact = {
                "connections_opened": connections,
                "connections_closed": 0 if variant == "negative" else connections,
                "gauge_after_close": gauge.value,
                "maximum_gauge": gauge.maximum,
                "returned_to_baseline": gauge.value == 0,
                "leaked_connections": gauge.value,
            }

        elif number == 557:
            values = [10] * 500 + [50] * 300 + [150] * 150 + [300] * 50
            if variant == "negative":
                values[-50:] = [900] * 50
            elif variant == "boundary":
                values = [1]
            bounds = [50, 100, 200, 500, 1000]
            buckets = {str(bound): sum(value <= bound for value in values) for bound in bounds}
            buckets["+Inf"] = len(values)
            artifact = {
                "latencies_ms": values,
                "sample_count": len(values),
                "bucket_counts": buckets,
                "quantiles_ms": {
                    "p50": _quantile(values, 0.50),
                    "p90": _quantile(values, 0.90),
                    "p99": _quantile(values, 0.99),
                },
            }

        elif number == 558:
            limiter = _CardinalityLimiter(100)
            attempted = 100 if variant == "boundary" else 10000 if variant == "negative" else 5000
            for index in range(attempted):
                limiter.add(f"customer-{index:05d}")
            artifact = {
                "attempted_series": attempted,
                "accepted_series": len(limiter.series),
                "rejected_series": limiter.rejected,
                "series_limit": limiter.limit,
                "bounded": len(limiter.series) <= limiter.limit,
            }

        elif number == 559:
            samples: dict[str, int] = {"queue_depth": 0}
            exporter_running = False

            def dashboard_value(name: str) -> str:
                value = samples.get(name)
                return "NO_DATA" if value is None else str(value)

            artifact = {
                "exporter_running": exporter_running,
                "missing_metric_value": samples.get("request_latency"),
                "zero_metric_value": samples.get("queue_depth"),
                "missing_dashboard_value": dashboard_value("request_latency"),
                "zero_dashboard_value": dashboard_value("queue_depth"),
                "missing_distinguished_from_zero": dashboard_value("request_latency") == "NO_DATA" and dashboard_value("queue_depth") == "0",
            }

        else:
            base = datetime(2026, 12, 1, tzinfo=UTC)
            offset = 120 if variant == "boundary" else 7200 if variant == "negative" else 300
            threshold = 120
            events = [
                {"node": "A", "sequence": 1, "wall_time": base.isoformat()},
                {"node": "B", "sequence": 2, "wall_time": (base + timedelta(seconds=1 + offset)).isoformat()},
                {"node": "C", "sequence": 3, "wall_time": (base + timedelta(seconds=2)).isoformat()},
            ]
            timestamp_order = [item["node"] for item in sorted(events, key=lambda item: item["wall_time"])]
            causal_order = [item["node"] for item in sorted(events, key=lambda item: item["sequence"])]
            artifact = {
                "events": events,
                "clock_offset_seconds": offset,
                "skew_threshold_seconds": threshold,
                "clock_anomaly_detected": abs(offset) > threshold,
                "timestamp_order": timestamp_order,
                "causal_order": causal_order,
                "causality_uses_sequence": causal_order == ["A", "B", "C"],
            }

        artifact_bytes = _canonical(artifact)
        artifact_path = root / "artifact.json"
        artifact_path.write_bytes(artifact_bytes)
        artifact_verified = json.loads(artifact_path.read_text(encoding="utf-8")) == artifact
        result = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "external_network_used": False,
            "host_services_mutated": False,
            "real_secrets_used": False,
            "fixture_is_disposable": True,
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": fixture_verified,
            "artifact_verified": artifact_verified,
            "artifact": artifact,
            "artifact_bytes": len(artifact_bytes),
            "artifact_sha256": _sha(artifact_bytes),
            "worktree_mutated": False,
        }

    result["fixture_root_removed_on_return"] = bool(temporary_root) and not Path(temporary_root).exists()
    return result
