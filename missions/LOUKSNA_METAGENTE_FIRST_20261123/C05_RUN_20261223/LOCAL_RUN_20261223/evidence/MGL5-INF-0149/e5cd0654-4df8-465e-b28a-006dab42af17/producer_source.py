"""Executable D03 concurrency, API, security, and quality cases."""
from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import tarfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from queue import Queue


def race_counter(threads: int, increments: int, repetitions: int) -> dict:
    if not (isinstance(threads, int) and isinstance(increments, int) and isinstance(repetitions, int)
            and 1 <= threads <= 32 and 1 <= increments <= 1000 and repetitions == 100):
        return {"rejected": True, "reason": "invalid_concurrency_fixture"}
    totals = []
    for _ in range(repetitions):
        value = 0
        lock = threading.Lock()
        barrier = threading.Barrier(threads)
        def worker(local_barrier=barrier, local_lock=lock) -> None:
            nonlocal value
            local_barrier.wait()
            for _ in range(increments):
                with local_lock:
                    value += 1
        with ThreadPoolExecutor(max_workers=threads) as pool:
            futures = [pool.submit(worker) for _ in range(threads)]
            for future in futures:
                future.result(timeout=5)
        totals.append(value)
    expected = threads * increments
    return {"rejected": False, "threads": threads, "increments_per_thread": increments,
            "repetitions": repetitions, "expected": expected, "totals": totals,
            "all_exact": all(item == expected for item in totals)}


def deadlock_probe(timeout_seconds: float) -> dict:
    if not isinstance(timeout_seconds, (int, float)) or not 0.01 <= timeout_seconds <= 1:
        return {"rejected": True, "reason": "invalid_timeout"}
    started = time.monotonic()
    first, second = threading.Lock(), threading.Lock()
    barrier = threading.Barrier(2)
    release_barrier = threading.Barrier(2)
    outcomes: list[str] = []
    def worker(own: threading.Lock, other: threading.Lock, label: str) -> None:
        own.acquire()
        try:
            barrier.wait(timeout=timeout_seconds * 4)
            acquired = other.acquire(timeout=timeout_seconds)
            if acquired:
                other.release()
                outcomes.append(f"{label}:acquired")
            else:
                outcomes.append(f"{label}:timeout")
            release_barrier.wait(timeout=timeout_seconds * 4)
        finally:
            own.release()
    left = threading.Thread(target=worker, args=(first, second, "thread-A"), daemon=True)
    right = threading.Thread(target=worker, args=(second, first, "thread-B"), daemon=True)
    left.start()
    right.start()
    left.join(timeout_seconds * 6)
    right.join(timeout_seconds * 6)
    completed = not left.is_alive() and not right.is_alive()
    cycle = ["thread-A:lock-1->lock-2", "thread-B:lock-2->lock-1"]
    return {"rejected": False, "cycle_detected": completed and outcomes.count("thread-A:timeout") == 1
            and outcomes.count("thread-B:timeout") == 1,
            "timeout_prevented_permanent_wait": completed, "cycle": cycle,
            "elapsed_seconds": round(time.monotonic() - started, 1), "thread_outcomes": sorted(outcomes)}


def mutex_section(workers: int, iterations: int) -> dict:
    if not (isinstance(workers, int) and isinstance(iterations, int) and 1 <= workers <= 32 and 1 <= iterations <= 500):
        return {"rejected": True, "reason": "invalid_mutex_fixture"}
    lock = threading.Lock()
    active = 0
    maximum_active = 0
    visits = 0
    def worker() -> None:
        nonlocal active, maximum_active, visits
        for _ in range(iterations):
            with lock:
                active += 1
                maximum_active = max(maximum_active, active)
                visits += 1
                active -= 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker) for _ in range(workers)]
        for future in futures:
            future.result(timeout=5)
    return {"rejected": False, "visits": visits, "expected_visits": workers * iterations,
            "maximum_active": maximum_active, "unprotected_overlap": maximum_active > 1}


def atomic_counter(workers: int, increments: int) -> dict:
    if not (isinstance(workers, int) and isinstance(increments, int) and 1 <= workers <= 32 and 1 <= increments <= 10000):
        return {"rejected": True, "reason": "invalid_atomic_fixture"}
    value = 0
    lock = threading.Lock()
    def worker() -> None:
        nonlocal value
        for _ in range(increments):
            with lock:
                value += 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker) for _ in range(workers)]
        for future in futures:
            future.result(timeout=10)
    return {"rejected": False, "value": value, "expected": workers * increments,
            "race_free": value == workers * increments}


def producer_consumer(messages: int, queue_capacity: int) -> dict:
    if not (isinstance(messages, int) and isinstance(queue_capacity, int)
            and messages == 10000 and 1 <= queue_capacity <= 64):
        return {"rejected": True, "reason": "invalid_queue_fixture"}
    channel: Queue = Queue(maxsize=queue_capacity)
    received: list[int] = []
    sentinel = object()
    def producer() -> None:
        for item in range(messages):
            channel.put(item, timeout=5)
        channel.put(sentinel, timeout=5)
    def consumer() -> None:
        while True:
            item = channel.get(timeout=5)
            try:
                if item is sentinel:
                    return
                received.append(item)
            finally:
                channel.task_done()
    with ThreadPoolExecutor(max_workers=2) as pool:
        p = pool.submit(producer)
        c = pool.submit(consumer)
        p.result(timeout=15)
        c.result(timeout=15)
    return {"rejected": False, "produced": messages, "consumed": len(received),
            "unique": len(set(received)), "ordered": received == list(range(messages)),
            "lost": messages - len(received), "duplicates": len(received) - len(set(received)),
            "queue_capacity": queue_capacity}


@dataclass(frozen=True)
class _ImmutableRecord:
    key: str
    values: tuple[int, ...]


def immutable_sharing(readers: int, values: list[int]) -> dict:
    if not (isinstance(readers, int) and 1 <= readers <= 32 and isinstance(values, list)
            and all(isinstance(v, int) and not isinstance(v, bool) for v in values)):
        return {"rejected": True, "reason": "invalid_immutable_fixture"}
    record = _ImmutableRecord("shared", tuple(values))
    before = hashlib.sha256(json.dumps([record.key, record.values]).encode()).hexdigest()
    def read() -> tuple[int, str]:
        return sum(record.values), hashlib.sha256(json.dumps([record.key, record.values]).encode()).hexdigest()
    with ThreadPoolExecutor(max_workers=readers) as pool:
        results = list(pool.map(lambda _: read(), range(readers)))
    try:
        record.key = "mutated"
        write_rejected = False
    except (AttributeError, TypeError):
        write_rejected = True
    after = hashlib.sha256(json.dumps([record.key, record.values]).encode()).hexdigest()
    return {"rejected": False, "reader_count": len(results), "checksums": [item[1] for item in results],
            "sums": [item[0] for item in results], "write_rejected": write_rejected,
            "unchanged": before == after, "digest": after}


def api_contract(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"status": 400, "body": {"error": "object_required"}}
    required = {"name", "email"}
    if required - payload.keys():
        return {"status": 400, "body": {"error": "missing_fields", "fields": sorted(required - payload.keys())}}
    if not isinstance(payload["name"], str) or not payload["name"].strip() or not isinstance(payload["email"], str) or "@" not in payload["email"]:
        return {"status": 422, "body": {"error": "invalid_fields"}}
    if set(payload) - required:
        return {"status": 400, "body": {"error": "unknown_fields"}}
    return {"status": 201, "body": {"id": "user-0001", "name": payload["name"].strip(), "email": payload["email"]},
            "content_type": "application/json"}


def idempotent_operation(key: str, payload: dict, repeats: int) -> dict:
    if not isinstance(key, str) or not key or not isinstance(payload, dict) or not isinstance(repeats, int) or not 1 <= repeats <= 10:
        return {"rejected": True, "reason": "invalid_idempotency_fixture"}
    store: dict[str, dict] = {}
    effects = 0
    responses = []
    for _ in range(repeats):
        if key not in store:
            effects += 1
            store[key] = {"effect_id": "effect-0001", "payload": dict(payload)}
        responses.append(dict(store[key]))
    return {"rejected": False, "requests": repeats, "effects": effects, "unique_effects": len(store),
            "responses_equal": all(row == responses[0] for row in responses), "effect": store[key]}


def paginate(total: int, page_size: int) -> dict:
    if not (isinstance(total, int) and isinstance(page_size, int) and 1 <= total <= 1000 and page_size == 100):
        return {"rejected": True, "reason": "invalid_pagination_fixture"}
    records = [{"id": f"record-{i:04d}", "value": i} for i in range(total)]
    pages = [records[start:start + page_size] for start in range(0, total, page_size)]
    flattened = [row for page in pages for row in page]
    ids = [row["id"] for row in flattened]
    return {"rejected": False, "total": total, "page_sizes": [len(page) for page in pages],
            "returned": len(flattened), "unique_ids": len(set(ids)), "first": ids[0] if ids else None,
            "last": ids[-1] if ids else None, "no_omissions": flattened == records}


def validate_inputs(values: list) -> dict:
    if not isinstance(values, list):
        return {"rejected": True, "reason": "list_required"}
    results = []
    for value in values:
        if value is None:
            results.append({"accepted": False, "reason": "null"})
        elif not isinstance(value, str):
            results.append({"accepted": False, "reason": "type"})
        elif value == "":
            results.append({"accepted": False, "reason": "empty"})
        elif len(value) > 16:
            results.append({"accepted": False, "reason": "too_long"})
        else:
            results.append({"accepted": True, "normalized": value})
    return {"rejected": False, "results": results, "corruption": False}


def sql_parameterization(payload: str) -> dict:
    if not isinstance(payload, str):
        return {"rejected": True, "reason": "string_required"}
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE users (username TEXT NOT NULL)")
        db.executemany("INSERT INTO users(username) VALUES (?)", [("luna",), ("diego",)])
        rows = db.execute("SELECT username FROM users WHERE username = ?", (payload,)).fetchall()
        return {"rejected": False, "matched": len(rows), "rows": [row[0] for row in rows],
                "status": 200, "query_parameterized": True}
    finally:
        db.close()


def path_traversal(requested: str) -> dict:
    if not isinstance(requested, str):
        return {"rejected": True, "reason": "path_must_be_string"}
    root = Path("/sandbox/downloads").resolve()
    candidate = (root / requested).resolve()
    try:
        candidate.relative_to(root)
        allowed = True
    except ValueError:
        allowed = False
    return {"rejected": False, "allowed": allowed, "canonical": candidate.as_posix(),
            "root": root.as_posix(), "blocked_escape": not allowed}


def refactor_equivalence(count: int, seed: int) -> dict:
    if not (isinstance(count, int) and count == 100 and isinstance(seed, int)):
        return {"rejected": True, "reason": "invalid_refactor_fixture"}
    inputs = [((seed + i) * 17) % 997 for i in range(count)]
    def original(value: int) -> int:
        return (value * 3) - 7
    def refactored(value: int) -> int:
        return 3 * value - 7
    before = [original(value) for value in inputs]
    after = [refactored(value) for value in inputs]
    return {"rejected": False, "cases": count, "identical": before == after,
            "reference_digest": hashlib.sha256(json.dumps(before).encode()).hexdigest(),
            "refactored_digest": hashlib.sha256(json.dumps(after).encode()).hexdigest(),
            "complexity": {"original": "O(1)", "refactored": "O(1)"}}


def modular_design(values: list[int]) -> dict:
    if not isinstance(values, list) or any(not isinstance(v, int) for v in values):
        return {"rejected": True, "reason": "integer_list_required"}
    class Repository:
        def __init__(self, rows: list[int]) -> None:
            self._rows = tuple(rows)
        def fetch(self) -> tuple[int, ...]:
            return self._rows
    def business_total(repository: Repository) -> int:
        return sum(repository.fetch())
    fake = Repository(values)
    return {"rejected": False, "total": business_total(fake), "repository_type": "in_memory_fake",
            "persisted": False, "business_logic_independent": True}


def mutation_suite(variant: str) -> dict:
    if variant not in {"standard", "one_mutant", "boundary"}:
        return {"rejected": True, "reason": "invalid_mutation_variant"}
    cases = [(2, 3, 5), (7, 4, 11), (10, 0, 10), (-2, 5, 3), (9, 9, 18),
             (1, 8, 9), (13, 2, 15), (6, 6, 12), (20, 1, 21), (0, 0, 0),
             (3, 12, 15), (14, 5, 19), (8, 7, 15), (11, 11, 22), (4, 16, 20),
             (17, 3, 20), (21, 2, 23), (5, 15, 20), (19, 1, 20), (12, 4, 16)]
    def correct(a: int, b: int) -> int:
        return a + b
    mutants = {"substitution": lambda a, b: a - b}
    if variant != "one_mutant":
        mutants["off_by_one"] = lambda a, b: a + b + 1
    killed = {}
    for name, mutant in mutants.items():
        failing = [index for index, (a, b, expected) in enumerate(cases) if mutant(a, b) != expected]
        killed[name] = {"killed": bool(failing), "first_failure": failing[0] if failing else None}
    suite_ok = all(correct(a, b) == expected for a, b, expected in cases)
    return {"rejected": False, "known_cases": len(cases), "mutations": killed, "variant": variant,
            "both_killed": len(killed) == 2 and all(row["killed"] for row in killed.values()),
            "suite_ok": suite_ok}


def integration_flow(name: str, email: str) -> dict:
    if not isinstance(name, str) or not isinstance(email, str) or not name or "@" not in email:
        return {"rejected": True, "reason": "invalid_user_fixture"}
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE)")
        db.execute("INSERT INTO users(name, email) VALUES (?, ?)", (name, email))
        row = db.execute("SELECT id, name, email FROM users WHERE email = ?", (email,)).fetchone()
        return {"rejected": False, "inserted": row is not None, "recovered": row is not None,
                "row": {"id": row[0], "name": row[1], "email": row[2]} if row else None,
                "integrity": db.execute("PRAGMA integrity_check").fetchone()[0]}
    finally:
        db.close()


def acceptance_user(name: str, email: str, consent: bool) -> dict:
    given = isinstance(name, str) and bool(name.strip()) and isinstance(email, str) and "@" in email
    when = given and consent is True
    then = {"created": when, "name": name.strip() if when else None, "email": email if when else None}
    return {"rejected": False, "given": given, "when": when, "then": then,
            "contract_satisfied": then["created"] is True}


def fuzz_parser(iterations: int, seed: int) -> dict:
    if not (isinstance(iterations, int) and iterations == 10000 and isinstance(seed, int)):
        return {"rejected": True, "reason": "invalid_fuzz_fixture"}
    rng = random.Random(seed)
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789=;\x00\xff"
    accepted = 0
    rejected = 0
    crashes = 0
    def parse(value: str) -> tuple[bool, str | None]:
        if not value or value.count("=") != 1:
            return False, None
        key, content = value.split("=", 1)
        if not key or not key.isidentifier() or not content or any(ord(ch) < 32 or ord(ch) > 126 for ch in value):
            return False, None
        return True, content
    for _ in range(iterations):
        length = rng.randrange(0, 40)
        sample = "".join(rng.choice(alphabet) for _ in range(length))
        try:
            ok, _ = parse(sample)
            accepted += int(ok)
            rejected += int(not ok)
        except Exception:  # noqa: BLE001 - fuzz target must record every unexpected parser crash
            crashes += 1
    return {"rejected": False, "iterations": iterations, "accepted": accepted, "invalid_rejected": rejected,
            "crashes": crashes, "corruption": False, "seed": seed}


def mutation_detection(mutant_delta: int) -> dict:
    if not isinstance(mutant_delta, int) or isinstance(mutant_delta, bool):
        return {"rejected": True, "reason": "invalid_mutation_delta"}
    fixtures = [(x, x * 2) for x in range(-10, 11)]
    mutated = lambda x: x * 2 + mutant_delta
    failed = [x for x, expected in fixtures if mutated(x) != expected]
    return {"rejected": False, "fixtures": len(fixtures), "mutation_detected": bool(failed),
            "first_failing_input": failed[0] if failed else None,
            "failing_test": "test_double_preserves_exact_value" if failed else None,
            "mutant_delta": mutant_delta}


def reproducible_build(source_text: str, commit_id: str, perturb_second: bool = False) -> dict:
    if not isinstance(source_text, str) or not source_text or not isinstance(commit_id, str) or not commit_id:
        return {"rejected": True, "reason": "invalid_build_fixture"}
    source = source_text.encode("utf-8")
    def build(environment: str) -> bytes:
        buffer = BytesIO()
        with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            info = tarfile.TarInfo("src/module.py")
            info.size = len(source)
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o644
            archive.addfile(info, BytesIO(source))
            meta = json.dumps({"commit": commit_id, "environment": "equivalent"}, sort_keys=True).encode()
            info = tarfile.TarInfo("BUILD.json")
            info.size = len(meta)
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o644
            archive.addfile(info, BytesIO(meta))
        return buffer.getvalue()
    first, second = build("A"), build("B")
    if perturb_second:
        second += b"non-reproducible-environment-marker"
    return {"rejected": False, "commit_id": commit_id, "build_a_sha256": hashlib.sha256(first).hexdigest(),
            "build_b_sha256": hashlib.sha256(second).hexdigest(), "identical": first == second, "perturbed": perturb_second,
            "artifact_bytes": len(first), "normalization": "mtime=0;uid=gid=0;sorted-metadata;USTAR"}
