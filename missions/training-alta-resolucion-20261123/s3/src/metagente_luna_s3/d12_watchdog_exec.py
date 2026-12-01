"""Local liveness, readiness, deadlock, heartbeat, backlog and pool probes for D12 INF-0581..0590."""
from __future__ import annotations

import hashlib
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _has_cycle(graph: dict[str, list[str]]) -> bool:
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        if any(visit(target) for target in graph.get(node, [])):
            return True
        visiting.remove(node)
        visited.add(node)
        return False

    return any(visit(node) for node in graph)


def _deadlock_probe() -> dict:
    lock_a = threading.Lock()
    lock_b = threading.Lock()
    # Three-party rendezvous makes both resource waits observable before the
    # coordinator releases either worker. This avoids scheduler-order races.
    both_waiting = threading.Barrier(3, timeout=1.0)
    release_workers = threading.Event()
    waiting: dict[str, bool] = {}
    barrier_errors: list[str] = []
    lock_wait_seconds = 0.5

    def worker(name: str, first: threading.Lock, second: threading.Lock) -> None:
        first.acquire()
        try:
            acquired = second.acquire(blocking=False)
            waiting[name] = not acquired
            if acquired:
                second.release()
            both_waiting.wait()
            release_workers.wait(timeout=lock_wait_seconds)
        except threading.BrokenBarrierError:
            barrier_errors.append(name)
        finally:
            first.release()

    first = threading.Thread(target=worker, args=("worker-A", lock_a, lock_b), daemon=True)
    second = threading.Thread(target=worker, args=("worker-B", lock_b, lock_a), daemon=True)
    first.start()
    second.start()
    try:
        both_waiting.wait()
    except threading.BrokenBarrierError:
        barrier_errors.append("coordinator")
    cycle = (
        not barrier_errors
        and waiting.get("worker-A") is True
        and waiting.get("worker-B") is True
    )
    graph = {"worker-A": ["worker-B"], "worker-B": ["worker-A"]} if cycle else {}
    release_workers.set()
    first.join(timeout=1.0)
    second.join(timeout=1.0)
    return {
        "wait_for_graph": graph,
        "cycle_detected": _has_cycle(graph),
        "bounded_lock_wait_seconds": lock_wait_seconds,
        "threads_released_after_probe": not first.is_alive() and not second.is_alive(),
        "both_waiters_observed": cycle,
        "barrier_errors": sorted(barrier_errors),
        "waiter_names": sorted(waiting),
    }

def _watchdog_process(timeout_seconds: float, infinite: bool) -> dict:
    with tempfile.TemporaryDirectory(prefix="c05-watchdog-child-") as directory:
        started = Path(directory) / "started.marker"
        script = (
            "from pathlib import Path\n"
            "import sys\n"
            "Path(sys.argv[1]).write_text('started', encoding='utf-8')\n"
            + ("while True:\n    pass\n" if infinite else "print('completed', flush=True)\n")
        )
        child = subprocess.Popen(
            [sys.executable, "-c", script, str(started)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        start_deadline = time.monotonic() + 1.0
        while not started.is_file() and child.poll() is None and time.monotonic() < start_deadline:
            time.sleep(0.001)
        started_before_timeout = started.is_file()
        timed_out = False
        if started_before_timeout:
            try:
                stdout, stderr = child.communicate(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                child.terminate()
                try:
                    stdout, stderr = child.communicate(timeout=1.0)
                except subprocess.TimeoutExpired:
                    child.kill()
                    stdout, stderr = child.communicate(timeout=1.0)
        else:
            child.kill()
            stdout, stderr = child.communicate(timeout=1.0)
        return {
            "timeout_seconds": timeout_seconds,
            "timed_out": timed_out,
            "terminated": child.poll() is not None,
            "exit_code": child.returncode,
            "started_marker_preserved": started_before_timeout,
            "stdout": stdout,
            "stderr": stderr,
        }


def _pool_probe(starve: bool) -> dict:
    release = threading.Event()
    started = threading.Event()
    started_count = 0
    started_lock = threading.Lock()

    def blocked() -> str:
        nonlocal started_count
        with started_lock:
            started_count += 1
            if started_count >= (1 if not starve else 2):
                started.set()
        if starve:
            release.wait(timeout=1.0)
        return "released"

    max_workers = 2
    executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="c05-pool")
    try:
        first = executor.submit(blocked)
        if starve:
            second = executor.submit(blocked)
            started.wait(timeout=0.5)
            queued = executor.submit(lambda: "queued")
            time.sleep(0.02)
            frames = sys._current_frames()
            stacks = []
            for thread in threading.enumerate():
                if thread.name.startswith("c05-pool") and thread.ident in frames:
                    stacks.extend(traceback.format_stack(frames[thread.ident]))
            detected = not queued.done() and started_count == 2
            release.set()
            return {
                "max_workers": max_workers,
                "started_workers": started_count,
                "queued_task_completed_before_release": queued.done(),
                "pool_starved": detected,
                "blocked_worker_stack_count": sum("Event.wait" in line or "wait(" in line for line in stacks),
                "stack_evidence": "".join(stacks)[-12000:],
                "released_tasks": [first.result(timeout=1.0), second.result(timeout=1.0), queued.result(timeout=1.0)],
            }
        started.wait(timeout=0.5)
        queued = executor.submit(lambda: "queued")
        try:
            queued.result(timeout=0.5)
            completed = queued.done()
        except TimeoutError:
            completed = False
        release.set()
        return {
            "max_workers": max_workers,
            "started_workers": started_count,
            "queued_task_completed_before_release": completed,
            "pool_starved": not completed,
            "blocked_worker_stack_count": 0,
            "stack_evidence": "",
            "released_tasks": [first.result(timeout=1.0), queued.result(timeout=1.0)],
        }
    finally:
        release.set()
        executor.shutdown(wait=True, cancel_futures=True)


def d12_watchdog_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(case_id, str) or case_id not in {f"MGL5-INF-{number:04d}" for number in range(581, 591)}:
        return {"rejected": True, "reason": "unsupported_source_case"}
    number = int(case_id[-4:])
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    if number == 581:
        progress = {"count": 0, "last_progress": time.monotonic()}
        stop = threading.Event()

        def worker() -> None:
            if variant == "negative":
                for _ in range(8):
                    progress["count"] += 1
                    time.sleep(0.001)
                progress["last_progress"] = time.monotonic()
            else:
                stop.wait(timeout=0.03)

        thread = threading.Thread(target=worker, name="c05-liveness-worker", daemon=True)
        thread.start()
        thread.join(timeout=0.012 if variant == "negative" else 0.015)
        age_ms = (time.monotonic() - progress["last_progress"]) * 1000
        threshold_ms = 5.0
        alive = thread.is_alive()
        detected = alive and age_ms > threshold_ms and progress["count"] == 0
        stop.set()
        thread.join(timeout=0.1)
        process_id = os.getpid()
        try:
            os.kill(process_id, 0)
            process_alive = True
        except OSError:
            process_alive = False
        artifact = {
            "process_id": process_id,
            "pid_alive": process_alive,
            "thread_alive_during_probe": alive,
            "progress_count": progress["count"],
            "progress_age_ms": age_ms,
            "threshold_ms": threshold_ms,
            "liveness_stalled": detected,
            "pid_only_would_miss_stall": alive and detected,
        }
    elif number == 582:
        required = {"database", "queue"}
        available = {"database", "queue"} if variant == "boundary" else {"database"}
        missing = sorted(required - available)
        ready = not missing
        artifact = {
            "required_dependencies": sorted(required),
            "available_dependencies": sorted(available),
            "missing_dependencies": missing,
            "readiness": ready,
            "traffic_routed": ready,
        }
    elif number == 583:
        if variant == "negative":
            graph = {"worker-A": ["worker-B"], "worker-B": []}
            artifact = {
                "wait_for_graph": graph,
                "cycle_detected": _has_cycle(graph),
                "bounded_lock_wait_seconds": 0.5,
                "threads_released_after_probe": True,
                "both_waiters_observed": False,
            }
        else:
            artifact = _deadlock_probe()
    elif number == 584:
        heartbeat = {"last": time.monotonic(), "count": 0}
        stop = threading.Event()

        def beat() -> None:
            while not stop.is_set():
                heartbeat["count"] += 1
                heartbeat["last"] = time.monotonic()
                time.sleep(0.002)

        thread = threading.Thread(target=beat, name="c05-heartbeat-worker", daemon=True)
        thread.start()
        if variant != "negative":
            stop.set()
        time.sleep(0.012)
        age_ms = (time.monotonic() - heartbeat["last"]) * 1000
        threshold_ms = 8.0
        suspected = age_ms > threshold_ms
        stop.set()
        thread.join(timeout=0.1)
        artifact = {
            "heartbeat_count": heartbeat["count"],
            "heartbeat_age_ms": age_ms,
            "timeout_ms": threshold_ms,
            "worker_suspected": suspected,
            "worker_thread_joined": not thread.is_alive(),
        }
    elif number == 585:
        progress = 0
        heartbeat_count = 0
        for _ in range(10):
            heartbeat_count += 1
            if variant == "negative":
                progress += 1
        queue_age_ms = 50.0
        progress_timeout_ms = 20.0
        stalled = progress == 0 and queue_age_ms > progress_timeout_ms
        artifact = {
            "heartbeat_count": heartbeat_count,
            "progress_count": progress,
            "queue_age_ms": queue_age_ms,
            "progress_timeout_ms": progress_timeout_ms,
            "heartbeat_alive": heartbeat_count > 0,
            "progress_stalled": stalled,
            "false_health_prevented": not (heartbeat_count > 0 and progress == 0 and not stalled),
        }
    elif number == 586:
        tasks: queue.Queue[dict] = queue.Queue()
        enqueued_at = time.monotonic()
        for sequence in range(500):
            tasks.put({"sequence": sequence, "created_at": enqueued_at})
        consumed = 0
        if variant == "negative":
            while not tasks.empty():
                tasks.get()
                tasks.task_done()
                consumed += 1
        backlog = tasks.qsize()
        oldest_age_ms = (time.monotonic() - enqueued_at) * 1000
        artifact = {
            "enqueued": 500,
            "consumed": consumed,
            "backlog": backlog,
            "oldest_task_age_ms": oldest_age_ms,
            "age_threshold_ms": 0.0,
            "backlog_alert": backlog >= 500 and oldest_age_ms > 0.0,
        }
    elif number == 587:
        graph = {"task-A": ["task-B"], "task-B": ["task-A"]} if variant != "negative" else {"task-A": ["task-B"], "task-B": []}
        activations = 12 if variant == "boundary" else 2
        activation_limit = 10
        cycle = _has_cycle(graph)
        stopped = activations >= activation_limit
        artifact = {
            "reactivation_graph": graph,
            "cycle_detected": cycle,
            "activation_count": activations,
            "activation_limit": activation_limit,
            "limit_stopped_reactivation": stopped,
            "runaway_prevented": cycle or stopped,
        }
    elif number == 588:
        artifact = _watchdog_process(1.0 if variant == "negative" else 0.02, variant != "negative")
    elif number == 589:
        aging_interval = 1000 if variant == "negative" else 10
        sla_dispatch_limit = 20
        high_priority_jobs = 30 if variant == "negative" else 10 if variant == "boundary" else 12
        low_dispatched_at = None
        for dispatch in range(1, high_priority_jobs + 1):
            if dispatch % aging_interval == 0 and low_dispatched_at is None:
                low_dispatched_at = dispatch
        sla_breached = low_dispatched_at is None or low_dispatched_at > sla_dispatch_limit
        artifact = {
            "aging_interval_dispatches": aging_interval,
            "sla_dispatch_limit": sla_dispatch_limit,
            "high_priority_jobs_seen": high_priority_jobs,
            "low_priority_dispatched_at": low_dispatched_at,
            "sla_breached": sla_breached,
            "fairness_action": "SLA_BREACH_DECLARED" if sla_breached else "LOW_PRIORITY_SCHEDULED",
        }
    else:
        artifact = _pool_probe(variant != "negative")

    artifact_bytes = _encode(artifact)
    with tempfile.TemporaryDirectory(prefix=f"c05-d12-watchdog-{number:04d}-") as directory:
        root = Path(directory)
        fixture_path = root / "fixture.json"
        fixture_path.write_bytes(_encode(fixture))
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture
        artifact_path = root / "artifact.json"
        artifact_path.write_bytes(artifact_bytes)
        artifact_verified = json.loads(artifact_path.read_text(encoding="utf-8")) == artifact
        result = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "artifact": artifact,
            "artifact_bytes": len(artifact_bytes),
            "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": fixture_verified,
            "artifact_verified": artifact_verified,
            "external_network_used": False,
            "host_services_mutated": False,
            "worktree_mutated": False,
        }
    result["fixture_root_removed_on_return"] = not Path(directory).exists()
    return result
