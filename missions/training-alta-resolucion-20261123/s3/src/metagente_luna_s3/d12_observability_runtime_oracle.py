"""Independent source-criterion oracle for D12 runtime observability cases 0551..0560."""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _quantile(values: list[int], q: float) -> int:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * q) - 1))
    return ordered[index]


def observability_runtime_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-05(?:5[1-9]|60)", case_id):
        return {"ok": False, "method": "source case binding"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"ok": False, "method": "source case binding"}
    if (variant not in {"normal", "negative", "boundary"}
            or not isinstance(fixture, dict) or fixture.get("seed") != number):
        return {"ok": False, "method": "variant and fixture binding"}
    if observed.get("case_id") != case_id or observed.get("variant") != variant or observed.get("seed") != number:
        return {"ok": False, "method": "observed identity binding"}
    if (observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("real_secrets_used") is not False
            or observed.get("worktree_mutated") is not False):
        return {"ok": False, "method": "side-effect and secret isolation"}
    if (observed.get("fixture_is_disposable") is not True
            or observed.get("fixture_written") is not True
            or observed.get("fixture_verified") is not True
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("artifact_verified") is not True):
        return {"ok": False, "method": "disposable evidence lifecycle"}
    artifact = observed.get("artifact")
    if not isinstance(artifact, dict):
        return {"ok": False, "method": "artifact schema"}
    artifact_bytes = _canonical(artifact)
    if (observed.get("artifact_sha256") != hashlib.sha256(artifact_bytes).hexdigest()
            or observed.get("artifact_bytes") != len(artifact_bytes)):
        return {"ok": False, "method": "artifact digest recomputation"}

    ok = False
    if number == 551:
        line = artifact.get("jsonl", "")
        record = artifact.get("record")
        if variant == "negative":
            ok = (artifact.get("written_records") == 0 and artifact.get("rejected_records") == 1
                  and line == "" and record is None)
        else:
            try:
                parsed = json.loads(line)
                timestamp = datetime.fromisoformat(parsed["timestamp"].replace("Z", "+00:00"))
                valid = (
                    isinstance(parsed.get("level"), str)
                    and isinstance(parsed.get("service"), str)
                    and bool(re.fullmatch(r"[0-9a-f]{32}", parsed.get("trace_id", "")))
                    and timestamp.tzinfo is not None
                    and parsed == record
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                valid = False
            ok = (valid and artifact.get("written_records") == 1 and artifact.get("rejected_records") == 0)
    elif number == 552:
        line = artifact.get("jsonl", "")
        marker = artifact.get("synthetic_secret_marker")
        try:
            record = json.loads(line)
        except (TypeError, ValueError, json.JSONDecodeError):
            record = None
        expected_redactions = 0 if variant == "boundary" else 2 if variant == "negative" else 1
        ok = (
            isinstance(record, dict)
            and isinstance(marker, str)
            and marker not in line
            and artifact.get("redacted_fields") == expected_redactions
            and record.get("password") == ("" if variant == "boundary" else "***")
            and (variant != "negative" or record.get("nested", {}).get("credential") == "***")
        )
    elif number == 553:
        spans = artifact.get("spans", [])
        ids = [item.get("trace_id") for item in spans if isinstance(item, dict)]
        service_path = [item.get("service") for item in spans if isinstance(item, dict)]
        valid_chain = (
            len(spans) == 3
            and service_path == ["A", "B", "C"]
            and spans[0].get("parent_span_id") is None
            and spans[1].get("parent_span_id") == spans[0].get("span_id")
            and spans[2].get("parent_span_id") == spans[1].get("span_id")
        )
        correlated = len(set(ids)) == 1
        ok = (valid_chain and (
            correlated and artifact.get("broken_correlation_detected") is False
            if variant != "negative"
            else not correlated and artifact.get("broken_correlation_detected") is True
        ))
    elif number == 554:
        context = artifact.get("extracted")
        if variant == "negative":
            ok = context is None and artifact.get("rejected_invalid_context") is True and artifact.get("parent_link_valid") is False
        else:
            child = artifact.get("child_span", {})
            ok = (
                isinstance(context, dict)
                and bool(re.fullmatch(r"[0-9a-f]{32}", context.get("trace_id", "")))
                and bool(re.fullmatch(r"[0-9a-f]{16}", context.get("parent_span_id", "")))
                and child.get("parent_span_id") == context.get("parent_span_id")
                and child.get("trace_id") == context.get("trace_id")
                and artifact.get("parent_link_valid") is True
                and context.get("flags") == ("00" if variant == "boundary" else "01")
            )
    elif number == 555:
        successes = artifact.get("successful_operations")
        counter = artifact.get("counter_value")
        expected = 0 if variant == "boundary" else 100
        ok = (
            counter == successes
            and artifact.get("expected_value") == expected
            and artifact.get("counter_exact") is (variant != "negative")
            and artifact.get("mismatch_detected") is (variant == "negative")
            and successes == (99 if variant == "negative" else expected)
        )
    elif number == 556:
        expected_leak = 1 if variant == "negative" else 0
        ok = (
            artifact.get("gauge_after_close") == expected_leak
            and artifact.get("leaked_connections") == expected_leak
            and artifact.get("returned_to_baseline") is (variant != "negative")
            and artifact.get("connections_closed") == (0 if variant == "negative" else artifact.get("connections_opened"))
            and artifact.get("maximum_gauge", 0) >= artifact.get("gauge_after_close", 0)
        )
    elif number == 557:
        samples = artifact.get("latencies_ms", [])
        if samples:
            bounds = [50, 100, 200, 500, 1000]
            expected_buckets = {str(bound): sum(value <= bound for value in samples) for bound in bounds}
            expected_buckets["+Inf"] = len(samples)
            quantiles = {f"p{int(q * 100)}": _quantile(samples, q) for q in (0.50, 0.90, 0.99)}
            ok = (
                artifact.get("sample_count") == len(samples)
                and artifact.get("bucket_counts") == expected_buckets
                and artifact.get("quantiles_ms") == quantiles
                and all(isinstance(value, int) and value > 0 for value in samples)
                and (len(samples) == 1 if variant == "boundary" else len(samples) == 1000)
            )
    elif number == 558:
        attempted = artifact.get("attempted_series")
        accepted = artifact.get("accepted_series")
        rejected = artifact.get("rejected_series")
        ok = (
            isinstance(attempted, int) and isinstance(accepted, int) and isinstance(rejected, int)
            and accepted == 100 and accepted + rejected == attempted
            and artifact.get("series_limit") == 100 and artifact.get("bounded") is True
            and (rejected == 0 if variant == "boundary" else rejected > 0)
        )
    elif number == 559:
        ok = (
            artifact.get("exporter_running") is False
            and artifact.get("missing_metric_value") is None
            and artifact.get("zero_metric_value") == 0
            and artifact.get("missing_dashboard_value") == "NO_DATA"
            and artifact.get("zero_dashboard_value") == "0"
            and artifact.get("missing_distinguished_from_zero") is True
        )
    elif number == 560:
        events = artifact.get("events", [])
        order_is_logical = [item.get("node") for item in sorted(events, key=lambda item: item.get("sequence", -1))] == ["A", "B", "C"]
        offset = artifact.get("clock_offset_seconds")
        threshold = artifact.get("skew_threshold_seconds")
        expected_anomaly = variant != "boundary"
        ok = (
            len(events) == 3
            and order_is_logical
            and artifact.get("causal_order") == ["A", "B", "C"]
            and artifact.get("causality_uses_sequence") is True
            and artifact.get("clock_anomaly_detected") is expected_anomaly
            and (offset > threshold if expected_anomaly else offset == threshold)
        )
    return {"ok": bool(ok), "method": "independent recomputation from raw JSONL, trace, metric and timing artifacts"}
