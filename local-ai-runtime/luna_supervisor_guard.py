"""Fail-closed supervisor recovery and user-session-aware read-only observation.

This module is deliberately independent of systemd and the model server so its
recovery rules can be tested without starting/stopping either model.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import pwd
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterator

RECOVERABLE_STATES = {"DISPATCHING", "REQUEST_SENT", "RECEIVED", "RUNNING"}
ACTIVE_STATES = RECOVERABLE_STATES | {"QUEUED", "AUTHORIZED"}
DEFAULT_STALE_AFTER = 120.0
MAX_TASK_BYTES = 256 * 1024


def _task_id(value: str) -> str:
    if not isinstance(value, str) or not value or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in value
    ):
        raise ValueError("invalid task id")
    return value


def _last_activity(task: dict[str, Any]) -> float:
    values = [task.get("created_at", 0)]
    for key in ("inference_request", "last_receipt", "receipt", "checkpoint"):
        item = task.get(key)
        if isinstance(item, dict):
            values.append(item.get("at", 0))
    for item in task.get("tool_call_history", []):
        if isinstance(item, dict):
            values.append(item.get("settled_at", item.get("at", 0)))
    valid = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0]
    return max(valid, default=0.0)


@contextlib.contextmanager
def task_lease(state_dir: Path, task_id: str, *, blocking: bool = False) -> Iterator[bool]:
    """Acquire an exclusive per-task lease; the OS releases it after process death."""
    task_id = _task_id(task_id)
    leases = state_dir / "leases"
    if leases.is_symlink():
        raise RuntimeError("symlinked lease directory rejected")
    leases.mkdir(parents=True, exist_ok=True, mode=0o700)
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(leases / (task_id + ".lock"), flags, 0o600)
    acquired = False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            acquired = True
        except BlockingIOError:
            acquired = False
        yield acquired
    finally:
        if acquired:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _atomic_task_write(path: Path, task: dict[str, Any]) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".recovery-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(task, stream, ensure_ascii=False, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _matching_inference_is_live(task: dict[str, Any], slots: list[dict[str, Any]]) -> bool:
    processing = [slot for slot in slots if isinstance(slot, dict) and slot.get("is_processing") is True]
    if not processing:
        return False
    receipt = task.get("last_receipt") or task.get("receipt") or {}
    server_task_id = receipt.get("server_task_id") if isinstance(receipt, dict) else None
    for slot in processing:
        observed_id = slot.get("id_task")
        if server_task_id is None or observed_id is None or observed_id == server_task_id:
            return True
    return False


def recover_stale_tasks(
    queue_dir: Path,
    state_dir: Path,
    *,
    slots: list[dict[str, Any]] | None,
    now: float | None = None,
    stale_after: float = DEFAULT_STALE_AFTER,
    event: Callable[[str, dict[str, Any]], Any] | None = None,
) -> list[dict[str, Any]]:
    """Mark only proven orphaned active tasks FAILED; never infer completion or replay."""
    if stale_after <= 0:
        raise ValueError("stale_after must be positive")
    if slots is None:
        return []
    now = time.time() if now is None else now
    recovered: list[dict[str, Any]] = []
    if queue_dir.is_symlink() or not queue_dir.is_dir():
        raise RuntimeError("unsafe task queue directory")
    for path in sorted(queue_dir.glob("*.json")):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_TASK_BYTES:
            continue
        task_id = _task_id(path.stem)
        with task_lease(state_dir, task_id, blocking=False) as acquired:
            if not acquired:
                continue
            # Re-read after acquiring the lease; another worker may have finalized it.
            task = json.loads(path.read_text(encoding="utf-8"))
            if task.get("task_id") != task_id or task.get("state") not in RECOVERABLE_STATES:
                continue
            last_activity = _last_activity(task)
            age = now - last_activity
            if age < stale_after or age < 0:
                continue
            if _matching_inference_is_live(task, slots):
                continue
            previous = task["state"]
            task["state"] = "FAILED"
            task["error"] = "ORPHANED_TASK_RECOVERED: no worker lease or matching live inference"
            task["recovery"] = {
                "at": now,
                "from_state": previous,
                "last_activity_at": last_activity,
                "age_seconds": round(age, 3),
                "checkpoint_preserved": bool(task.get("checkpoint")),
                "action": "FAILED_REQUIRES_VERIFIED_CHECKPOINT_BEFORE_RETRY",
            }
            _atomic_task_write(path, task)
            item = {"task_id": task_id, "from_state": previous, "state": "FAILED",
                    "age_seconds": round(age, 3), "checkpoint_preserved": bool(task.get("checkpoint"))}
            recovered.append(item)
            if event:
                event("TASK_ORPHAN_RECOVERED", item)
    return recovered


def queue_snapshot(queue_dir: Path, *, now: float | None = None,
                   stale_after: float = DEFAULT_STALE_AFTER) -> dict[str, Any]:
    """Read metadata only. Recorded RUNNING is not reported as live execution."""
    now = time.time() if now is None else now
    counts = {"recorded_active": 0, "stale_candidates": 0, "queued": 0,
              "authorized": 0, "running": 0, "completed": 0, "failed": 0, "other": 0}
    records = []
    if queue_dir.is_symlink() or not queue_dir.is_dir():
        return {"available": False, "reason": "UNSAFE_QUEUE_DIRECTORY", "counts": counts}
    for path in sorted(queue_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:500]:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_TASK_BYTES:
            return {"available": False, "reason": "UNSAFE_TASK_RECORD", "counts": counts}
        item = json.loads(path.read_text(encoding="utf-8"))
        if item.get("task_id") != path.stem or not isinstance(item.get("state"), str):
            return {"available": False, "reason": "TASK_IDENTITY_INVALID", "counts": counts}
        state = item["state"].upper()
        age = max(0.0, now - _last_activity(item))
        record = {"task_id": path.stem, "state": state, "age_seconds": round(age, 3)}
        records.append(record)
        if state in ACTIVE_STATES:
            counts["recorded_active"] += 1
            if state == "RUNNING":
                counts["running"] += 1
            if state == "AUTHORIZED":
                counts["authorized"] += 1
            if state == "QUEUED":
                counts["queued"] += 1
            if age >= stale_after:
                counts["stale_candidates"] += 1
        elif state == "COMPLETED":
            counts["completed"] += 1
        elif state == "FAILED":
            counts["failed"] += 1
        else:
            counts["other"] += 1
    return {"available": True, "counts": counts,
            "latest_task": records[0] if records else None,
            "stale_candidates": [r for r in records if r["state"] in ACTIVE_STATES and r["age_seconds"] >= stale_after]}


def run_user_systemctl(uid: int, arguments: list[str], *,
                       runner: Callable[..., Any] = subprocess.run) -> subprocess.CompletedProcess[str] | None:
    """Run systemctl in the owning user's D-Bus session; unknown identity stays unknown."""
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return None
    if os.geteuid() == uid:
        runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{uid}"
        command = ["systemctl", "--user", *arguments]
        env = os.environ.copy()
        # Remote/user-scoped invocations may not inherit the desktop session bus.
        # Resolve it explicitly rather than reporting a healthy unit as UNKNOWN.
        env.setdefault("XDG_RUNTIME_DIR", runtime)
        env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={runtime}/bus")
    elif os.geteuid() == 0:
        try:
            account = pwd.getpwuid(uid)
        except KeyError:
            return None
        runtime = f"/run/user/{uid}"
        command = ["runuser", "-u", account.pw_name, "--", "env",
                   f"HOME={account.pw_dir}", f"XDG_RUNTIME_DIR={runtime}",
                   f"DBUS_SESSION_BUS_ADDRESS=unix:path={runtime}/bus",
                   "systemctl", "--user", *arguments]
        env = os.environ.copy()
    else:
        return None
    try:
        return runner(command, stdin=subprocess.DEVNULL, capture_output=True,
                      text=True, timeout=4, env=env, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def service_state(uid: int, unit: str, *,
                  runner: Callable[..., Any] = subprocess.run) -> str:
    result = run_user_systemctl(uid, ["is-active", unit], runner=runner)
    if result is None:
        return "UNKNOWN"
    output = (result.stdout or "").strip().lower()
    if result.returncode == 0 and output == "active":
        return "ACTIVE"
    if result.returncode == 3 and output in {"inactive", "failed", "deactivating", "activating"}:
        return output.upper()
    return "UNKNOWN"


def probe_model(endpoint: str = "http://127.0.0.1:9931", *,
                opener: Callable[..., Any] = urllib.request.urlopen) -> dict[str, Any]:
    result: dict[str, Any] = {"healthy": False, "busy": None, "slots": None}
    try:
        with opener(endpoint.rstrip("/") + "/health", timeout=1.5) as response:
            result["healthy"] = response.status == 200
        with opener(endpoint.rstrip("/") + "/slots", timeout=1.5) as response:
            slots = json.loads(response.read(1_000_000))
        if not isinstance(slots, list):
            raise ValueError("slots response is not a list")
        result["slots"] = slots
        result["busy"] = any(isinstance(slot, dict) and slot.get("is_processing") is True for slot in slots)
    except Exception as exc:
        result["error"] = type(exc).__name__
    return result


def read_only_snapshot(queue_dir: Path, uid: int, *,
                       endpoint: str = "http://127.0.0.1:9931",
                       unit: str = "luna-model-qwen4.service",
                       systemctl_reader: Callable[[int, str], str] | None = None,
                       model_reader: Callable[[str], dict[str, Any]] = probe_model,
                       now: float | None = None) -> dict[str, Any]:
    """Observe queue, correct user service, and model endpoint without side effects."""
    observed = time.time() if now is None else now
    state_reader = systemctl_reader or (lambda target_uid, target_unit: service_state(target_uid, target_unit))
    service = state_reader(uid, unit)
    model = model_reader(endpoint)
    queue = queue_snapshot(queue_dir, now=observed)
    if model.get("healthy"):
        if model.get("busy") is True:
            inference_state = "PROCESSING"
        elif model.get("busy") is False:
            inference_state = "IDLE"
        else:
            inference_state = "UNKNOWN"
        if service in {"INACTIVE", "FAILED"}:
            overall = "MODEL_ENDPOINT_HEALTHY_SERVICE_INACTIVE"
        elif service == "UNKNOWN":
            overall = "MODEL_ENDPOINT_HEALTHY_SERVICE_STATE_UNKNOWN"
        else:
            overall = "ACTIVE"
    elif service == "INACTIVE":
        inference_state = "DORMANT"
        overall = "DORMANT"
    elif service == "FAILED":
        inference_state = "UNKNOWN"
        overall = "SERVICE_FAILED"
    else:
        inference_state = "UNKNOWN"
        overall = "UNKNOWN"
    return {
        "observation_mode": "READ_ONLY",
        "observed_at": observed,
        "service_state": service,
        "overall_state": overall,
        "inference": {"state": inference_state, "busy": model.get("busy"),
                      "healthy": model.get("healthy"), "slots": model.get("slots"),
                      "error": model.get("error")},
        "queue": queue,
        "task_progress_percent": None,
        "task_progress_percent_reason": "NO_VERIFIED_TASK_COMPLETION_METER",
    }
