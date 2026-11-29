"""Append-only, hash-chained operational telemetry for UF workspaces."""
from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

MAX_LEDGER_BYTES = 5_000_000
MAX_LEDGER_EVENTS = 10_000
ZERO_HASH = "0" * 64
EVENT_TYPES = {
    "pipeline.started",
    "pipeline.functional_completed",
    "pipeline.readback_validated",
    "pipeline.integrity_validated",
}


class TelemetryError(ValueError):
    """Raised when operational telemetry cannot be safely recorded or verified."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise TelemetryError("telemetry record is not canonical JSON data") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise TelemetryError(f"duplicate telemetry JSON key: {key}")
        result[key] = value
    return result


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or len(value) > 64:
        raise TelemetryError(f"{label} must be an RFC3339 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TelemetryError(f"{label} must be an RFC3339 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TelemetryError(f"{label} must include a timezone")
    return parsed


def _validate_record(record: Any, expected_sequence: int, previous_hash: str) -> dict[str, Any]:
    fields = {
        "schema_version", "sequence", "timestamp", "trace_id", "event_type",
        "mission_id", "operation", "authorization_id", "result", "duration_ms",
        "metadata", "previous_event_sha256", "event_sha256",
    }
    if not isinstance(record, dict) or set(record) != fields:
        raise TelemetryError("telemetry event schema is malformed")
    if (record["schema_version"] != "1.0"
            or isinstance(record["sequence"], bool) or not isinstance(record["sequence"], int)
            or record["sequence"] != expected_sequence
            or not isinstance(record["trace_id"], str) or not re.fullmatch(r"[0-9a-f]{32}", record["trace_id"])
            or not isinstance(record["event_type"], str) or record["event_type"] not in EVENT_TYPES
            or not isinstance(record["mission_id"], str) or not re.fullmatch(r"UF-PROJ-[0-9]{4,}", record["mission_id"])
            or not isinstance(record["operation"], str) or not record["operation"]
            or len(record["operation"]) > 128
            or not isinstance(record["authorization_id"], str) or not record["authorization_id"]
            or len(record["authorization_id"]) > 256
            or not isinstance(record["result"], str)
            or record["result"] not in {"STARTED", "PASS", "FAIL", "REVIEW_REQUIRED", "DUPLICATE_SKIPPED"}
            or not isinstance(record["metadata"], dict)
            or len(_canonical(record["metadata"])) > 16_384
            or record["previous_event_sha256"] != previous_hash
            or not isinstance(record["event_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["event_sha256"])):
        raise TelemetryError(f"telemetry event {expected_sequence} has invalid identity or fields")
    _timestamp(record["timestamp"], f"event {expected_sequence} timestamp")
    duration = record["duration_ms"]
    if duration is not None and (
        isinstance(duration, bool) or not isinstance(duration, (int, float))
        or not math.isfinite(duration) or duration < 0 or duration > 86_400_000
    ):
        raise TelemetryError(f"telemetry event {expected_sequence} duration is invalid")
    unhashed = dict(record)
    unhashed.pop("event_sha256")
    if _digest(unhashed) != record["event_sha256"]:
        raise TelemetryError(f"telemetry event {expected_sequence} SHA-256 does not verify")
    return record


def verify_events(events: Any) -> dict[str, Any]:
    if not isinstance(events, list) or not 1 <= len(events) <= MAX_LEDGER_EVENTS:
        raise TelemetryError(f"telemetry events must contain 1..{MAX_LEDGER_EVENTS} records")
    previous_hash = ZERO_HASH
    previous_time: datetime | None = None
    traces: dict[str, dict[str, Any]] = {}
    counts_by_type: dict[str, int] = {}
    counts_by_result: dict[str, int] = {}
    durations: list[float] = []
    for index, record in enumerate(events, start=1):
        current = _validate_record(record, index, previous_hash)
        current_time = _timestamp(current["timestamp"], f"event {index} timestamp")
        if previous_time is not None and current_time < previous_time:
            raise TelemetryError("telemetry timestamps must be nondecreasing")
        previous_time = current_time
        previous_hash = current["event_sha256"]
        event_type = current["event_type"]
        counts_by_type[event_type] = counts_by_type.get(event_type, 0) + 1
        result = current["result"]
        counts_by_result[result] = counts_by_result.get(result, 0) + 1
        if current["duration_ms"] is not None:
            durations.append(float(current["duration_ms"]))
        trace = traces.setdefault(current["trace_id"], {"events": [], "state": "INVALID_ORDER", "failed": False})
        trace["events"].append(current)
        kinds = [item["event_type"] for item in trace["events"]]
        allowed_orders = [
            ["pipeline.started"],
            ["pipeline.started", "pipeline.functional_completed"],
            ["pipeline.started", "pipeline.functional_completed", "pipeline.readback_validated"],
            ["pipeline.started", "pipeline.functional_completed", "pipeline.readback_validated", "pipeline.integrity_validated"],
        ]
        if kinds not in allowed_orders:
            raise TelemetryError(f"telemetry trace {current['trace_id']} violates lifecycle event order")
        if any(item["mission_id"] != current["mission_id"]
               or item["operation"] != current["operation"]
               or item["authorization_id"] != current["authorization_id"]
               for item in trace["events"]):
            raise TelemetryError(f"telemetry trace {current['trace_id']} changes mission or authorization identity")
        state = {
            1: "RUNNING",
            2: "FUNCTIONAL_COMPLETED",
            3: "READBACK_VALIDATED",
            4: "INTEGRITY_VALIDATED",
        }[len(kinds)]
        if event_type != "pipeline.started" and current["result"] != "PASS":
            trace["failed"] = True
        # Lifecycle completeness and functional outcome are separate dimensions.
        trace["state"] = state
    durations.sort()
    trace_summaries = []
    for trace_id, trace in sorted(traces.items()):
        trace_summaries.append({
            "trace_id": trace_id,
            "mission_id": trace["events"][0]["mission_id"],
            "operation": trace["events"][0]["operation"],
            "event_count": len(trace["events"]),
            "state": trace["state"],
            "outcome": "FAILED" if trace["failed"] else ("PASS" if trace["state"] == "INTEGRITY_VALIDATED" else "INCOMPLETE"),
            "last_event_sha256": trace["events"][-1]["event_sha256"],
        })
    percentile = lambda p: durations[min(len(durations) - 1, max(0, int((len(durations) - 1) * p)))] if durations else None
    complete = sum(item["state"] == "INTEGRITY_VALIDATED" for item in trace_summaries)
    interrupted = sum(item["state"] in {"RUNNING", "FUNCTIONAL_COMPLETED", "READBACK_VALIDATED"} for item in trace_summaries)
    failed = sum(item["outcome"] == "FAILED" for item in trace_summaries)
    return {
        "schema_version": "1.0",
        "event_count": len(events),
        "trace_count": len(trace_summaries),
        "complete_trace_count": complete,
        "incomplete_trace_count": interrupted,
        "failed_trace_count": failed,
        "counts_by_event_type": dict(sorted(counts_by_type.items())),
        "counts_by_result": dict(sorted(counts_by_result.items())),
        "duration_ms": {
            "count": len(durations), "min": durations[0] if durations else None,
            "max": durations[-1] if durations else None, "p50": percentile(0.50), "p95": percentile(0.95),
        },
        "traces": trace_summaries,
        "head_sha256": previous_hash,
        "ledger_sha256": _digest(events),
        "verification_status": "PASS",
        "operational_alerts": [
            {"code": "INCOMPLETE_PIPELINE_TRACE", "count": interrupted}
            for _ in [0] if interrupted
        ] + [
            {"code": "FAILED_PIPELINE_TRACE", "count": failed}
            for _ in [0] if failed
        ],
    }


def _ledger_path(workspace: Path) -> tuple[Path, Path]:
    root = workspace.expanduser().resolve()
    if not root.is_dir() or root.is_symlink():
        raise TelemetryError("telemetry workspace root is missing or unsafe")
    state = root / "state"
    if state.exists() and (state.is_symlink() or not state.is_dir()):
        raise TelemetryError("telemetry state path is unsafe")
    state.mkdir(parents=True, exist_ok=True)
    path = state / "operational-telemetry.jsonl"
    if path.is_symlink():
        raise TelemetryError("refusing symlinked operational telemetry ledger")
    return root, path


def read_ledger(workspace: Path) -> list[dict[str, Any]]:
    _root, path = _ledger_path(workspace)
    if not path.exists():
        return []
    if not path.is_file() or path.stat().st_size > MAX_LEDGER_BYTES:
        raise TelemetryError("operational telemetry ledger is not a regular bounded file")
    raw = path.read_bytes()
    if not raw.endswith(b"\n"):
        raise TelemetryError("operational telemetry ledger has an incomplete trailing record")
    events: list[dict[str, Any]] = []
    for index, line in enumerate(raw.splitlines(), start=1):
        if not line or len(line) > 32_768:
            raise TelemetryError(f"operational telemetry line {index} is empty or oversized")
        try:
            record = json.loads(line.decode("utf-8"), object_pairs_hook=_strict_object)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TelemetryError(f"operational telemetry line {index} is invalid JSON") from exc
        events.append(record)
        if len(events) > MAX_LEDGER_EVENTS:
            raise TelemetryError("operational telemetry event count exceeds limit")
    if events:
        verify_events(events)
    return events


def append_event(
    workspace: Path,
    event_type: str,
    mission_id: str,
    operation: str,
    authorization_id: str,
    result: str,
    trace_id: str | None = None,
    duration_ms: float | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root, path = _ledger_path(workspace)
    if event_type not in EVENT_TYPES:
        raise TelemetryError(f"unsupported operational telemetry event type: {event_type}")
    if trace_id is None:
        trace_id = uuid4().hex
    if not isinstance(trace_id, str) or not re.fullmatch(r"[0-9a-f]{32}", trace_id):
        raise TelemetryError("telemetry trace_id must be a UUID hex string")
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise TelemetryError("telemetry metadata must be an object")
    lock_path = root / "state" / ".operational-telemetry.lock"
    if lock_path.is_symlink():
        raise TelemetryError("refusing symlinked telemetry lock")
    flags = os.O_CREAT | os.O_RDWR
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    lock_fd = os.open(lock_path, flags, 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        events = read_ledger(root)
        previous_hash = events[-1]["event_sha256"] if events else ZERO_HASH
        body = {
            "schema_version": "1.0",
            "sequence": len(events) + 1,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "trace_id": trace_id,
            "event_type": event_type,
            "mission_id": mission_id,
            "operation": operation,
            "authorization_id": authorization_id,
            "result": result,
            "duration_ms": duration_ms,
            "metadata": metadata,
            "previous_event_sha256": previous_hash,
        }
        record = {**body, "event_sha256": _digest(body)}
        _validate_record(record, len(events) + 1, previous_hash)
        encoded = _canonical(record) + b"\n"
        current_size = path.stat().st_size if path.exists() else 0
        if current_size + len(encoded) > MAX_LEDGER_BYTES:
            raise TelemetryError("operational telemetry ledger byte limit would be exceeded")
        write_flags = os.O_CREAT | os.O_APPEND | os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            write_flags |= os.O_NOFOLLOW
        descriptor = os.open(path, write_flags, 0o600)
        try:
            view = memoryview(encoded)
            while view:
                written = os.write(descriptor, view)
                view = view[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return record
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)


def new_trace_id() -> str:
    return uuid4().hex


def verify_workspace_ledger(workspace: Path) -> dict[str, Any]:
    return verify_events(read_ledger(workspace))
