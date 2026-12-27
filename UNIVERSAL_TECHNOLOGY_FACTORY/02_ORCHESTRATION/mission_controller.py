#!/usr/bin/env python3
"""Recoverable C05-C26 mission controller (stdlib only).

The controller separates anticipatory preparation from condition execution:
- PREFLIGHT/PREPARE work may be registered for later conditions without opening them.
- EXECUTE is released only for the first non-PASS condition whose predecessor is PASS.
- A BLOCKED task is local; independent tasks remain schedulable.
- Journal events are append-only, hash chained, fsynced, and checked on every load.
- State snapshots are atomically replaced and can be reconstructed from the journal.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

CONDITIONS = tuple(f"C{i:02d}" for i in range(5, 27))
TERMINAL = {"PASS", "FAILED", "BLOCKED"}
TASK_STATES = {"PENDING", "READY", "RUNNING", "BLOCKED", "FAILED", "PASS"}
ZERO_HASH = "0" * 64
SCHEMA = "louksna.uf.mission-state.v1"


class MissionError(RuntimeError):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


class MissionController:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.snapshot = self.root / "mission-state.json"
        self.journal = self.root / "mission-events.jsonl"
        self.lockfile = self.root / ".mission.lock"

    def _locked(self):
        return self.lockfile.open("a+b")

    def _append(self, event: dict[str, Any]) -> None:
        previous = ZERO_HASH
        if self.journal.exists():
            for row in self.journal.read_text(encoding="utf-8").splitlines():
                if row.strip():
                    previous = json.loads(row)["event_hash"]
        body = {"sequence": sum(1 for x in self.journal.read_text(encoding="utf-8").splitlines() if x.strip()) + 1 if self.journal.exists() else 1,
                "previous_hash": previous, "event": event}
        record = {**body, "event_hash": digest(body)}
        with self.journal.open("ab") as stream:
            stream.write(canonical(record) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())

    def _events(self) -> list[dict[str, Any]]:
        if not self.journal.exists():
            return []
        rows = []
        previous = ZERO_HASH
        for expected, line in enumerate(self.journal.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            record = json.loads(line)
            body = {k: record[k] for k in ("sequence", "previous_hash", "event")}
            if record["sequence"] != expected or record["previous_hash"] != previous or record["event_hash"] != digest(body):
                raise MissionError(f"journal integrity failure at event {expected}")
            previous = record["event_hash"]
            rows.append(record)
        return rows

    def _derive(self) -> dict[str, Any]:
        state = {"schema": SCHEMA, "mission_id": "UF-C05-C26-V4-20261130",
                 "prerequisites": {f"C{i:02d}": {"status": "NOT_VERIFIED", "evidence": None} for i in range(1, 5)},
                 "conditions": {c: {"status": "NOT_STARTED", "generation": 0, "tasks": {}} for c in CONDITIONS},
                 "event_count": 0, "journal_head": ZERO_HASH}
        for record in self._events():
            e = record["event"]
            if e["kind"] == "mission_initialized":
                state["plan_path"] = e["plan_path"]
                state["plan_sha256"] = e["plan_sha256"]
                state["authorization"] = e.get("authorization", "USER_AUTHORIZED_V4_EXECUTION")
            if e["kind"] == "prerequisite_status":
                state["prerequisites"][e["condition"]] = {"status": e["status"], "evidence": e.get("evidence")}
                continue
            c = e.get("condition")
            if c not in state["conditions"]:
                continue
            condition = state["conditions"][c]
            if e["kind"] == "task_registered":
                condition["tasks"][e["task_id"]] = {"mode": e["mode"], "status": "PENDING", "depends_on": e["depends_on"], "idempotent": e.get("idempotent", False), "generation": e.get("generation", 0)}
            elif e["kind"] == "task_status":
                condition["tasks"][e["task_id"]]["status"] = e["status"]
                condition["tasks"][e["task_id"]]["evidence"] = e.get("evidence")
            elif e["kind"] == "condition_status":
                condition["status"] = e["status"]
                condition["evidence"] = e.get("evidence")
                if e["status"] == "REOPENED":
                    condition["generation"] += 1
        rows = self._events()
        state["event_count"] = len(rows)
        state["journal_head"] = rows[-1]["event_hash"] if rows else ZERO_HASH
        self._write_snapshot(state)
        return state

    def _write_snapshot(self, state: dict[str, Any]) -> None:
        payload = canonical(state) + b"\n"
        fd, name = tempfile.mkstemp(prefix=".mission-state.", dir=self.root)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.snapshot)
            directory = os.open(self.root, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def initialize(self, plan_path: str, plan_sha256: str) -> dict[str, Any]:
        with self._locked() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.journal.exists() and self._events():
                state = self._derive()
                if state.get("plan_sha256") not in (None, plan_sha256):
                    raise MissionError("plan hash mismatch; refusing silent rebind")
                return state
            self._append({"kind": "mission_initialized", "mission_id": "UF-C05-C26-V4-20261130",
                          "plan_path": plan_path, "plan_sha256": plan_sha256,
                          "authorization": "USER_AUTHORIZED_V4_EXECUTION", "condition_order": list(CONDITIONS), "created_at": int(time.time())})
            state = self._derive()
            state["plan_path"] = plan_path
            state["plan_sha256"] = plan_sha256
            self._write_snapshot(state)
            return state

    def register_task(self, condition: str, task_id: str, mode: str, depends_on: list[str] | None = None, idempotent: bool = False) -> dict[str, Any]:
        if condition not in CONDITIONS or mode not in {"PREFLIGHT", "PREPARE", "EXECUTE"} or not task_id.strip():
            raise MissionError("invalid task registration")
        with self._locked() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self._derive()
            tasks = state["conditions"][condition]["tasks"]
            generation = state["conditions"][condition]["generation"]
            if task_id in tasks:
                if tasks[task_id]["mode"] != mode or tasks[task_id]["depends_on"] != (depends_on or []) or tasks[task_id]["idempotent"] != idempotent or tasks[task_id]["generation"] != generation:
                    raise MissionError("idempotency conflict for existing task")
                return state
            self._append({"kind": "task_registered", "condition": condition, "task_id": task_id,
                          "mode": mode, "depends_on": depends_on or [], "idempotent": idempotent, "generation": generation})
            return self._derive()

    def set_task_status(self, condition: str, task_id: str, status: str, evidence: str | None = None) -> dict[str, Any]:
        if status not in TASK_STATES:
            raise MissionError("invalid task state")
        with self._locked() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self._derive()
            task = state["conditions"][condition]["tasks"].get(task_id)
            if not task:
                raise MissionError("unknown task")
            if task["status"] == "PASS" and status != "PASS":
                raise MissionError("PASS is immutable; reopen through a new audited mission event")
            if status == "PASS" and not evidence:
                raise MissionError("PASS requires an evidence reference")
            self._append({"kind": "task_status", "condition": condition, "task_id": task_id,
                          "status": status, "evidence": evidence})
            return self._derive()


    def reconcile_task_status(self, condition: str, task_id: str, status: str, evidence: str) -> dict[str, Any]:
        """Reconcile an interrupted EXECUTE lease only against a GitHub run census."""
        if condition not in CONDITIONS or status not in {"RUNNING", "PENDING", "BLOCKED"}:
            raise MissionError("invalid execution reconciliation target")
        if not isinstance(evidence, str) or not evidence.startswith("github-actions-reconciliation:"):
            raise MissionError("execution reconciliation requires GitHub run evidence")
        if status == "RUNNING" and ":active-run:" not in evidence:
            raise MissionError("RUNNING reconciliation requires an active GitHub run")
        if status == "PENDING" and ":no-active-run:" not in evidence:
            raise MissionError("PENDING reconciliation requires proof that no worker is active")
        if status == "BLOCKED" and ":completed-run:" not in evidence:
            raise MissionError("BLOCKED reconciliation requires a completed worker run")
        with self._locked() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self._derive()
            task = state["conditions"][condition]["tasks"].get(task_id)
            if not task or task["mode"] != "EXECUTE":
                raise MissionError("reconciliation target must be a registered EXECUTE task")
            if task["status"] not in {"RUNNING", "PENDING", "BLOCKED"}:
                raise MissionError("task state is not eligible for execution reconciliation")
            self._append({"kind": "task_status", "condition": condition, "task_id": task_id,
                          "status": status, "evidence": evidence})
            reconciled = self._derive()
            self._write_snapshot(reconciled)
            return reconciled

    def set_condition_status(self, condition: str, status: str, evidence: str | None = None) -> dict[str, Any]:
        if condition not in CONDITIONS or status not in {"IN_PROGRESS", "BLOCKED", "FAILED", "AWAITING_VALIDATION", "PASS", "REOPENED"}:
            raise MissionError("invalid condition transition")
        with self._locked() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self._derive()
            index = CONDITIONS.index(condition)
            current_status = state["conditions"][condition]["status"]
            if current_status == "PASS" and status != "REOPENED":
                raise MissionError("PASS is immutable; use an evidence-backed REOPENED transition")
            if status == "REOPENED" and not evidence:
                raise MissionError("REOPENED requires a recorded regression/invalidating-evidence reference")
            if condition == "C05" and status in {"IN_PROGRESS", "PASS"} and any(v["status"] != "PASS" for v in state["prerequisites"].values()):
                raise MissionError("C05 execution gate closed: C01-C04 prerequisite evidence is not PASS")
            if status == "IN_PROGRESS" and index and state["conditions"][CONDITIONS[index-1]]["status"] != "PASS":
                raise MissionError(f"{condition} execution gate closed: predecessor not PASS")
            if status == "PASS":
                if current_status != "AWAITING_VALIDATION":
                    raise MissionError("condition PASS requires prior AWAITING_VALIDATION")
                if not evidence or not __import__("re").fullmatch(r"sha256:[0-9a-f]{64}", evidence):
                    raise MissionError("condition PASS requires SHA-256-bound checkpoint evidence")
                tasks = state["conditions"][condition]["tasks"]
                required = [t for t in tasks.values() if t["mode"] == "EXECUTE" and t["generation"] == state["conditions"][condition]["generation"]]
                if not evidence or not required or any(t["status"] != "PASS" for t in required):
                    raise MissionError("condition PASS requires evidence and all EXECUTE tasks PASS")
                if index and state["conditions"][CONDITIONS[index-1]]["status"] != "PASS":
                    raise MissionError("predecessor condition not PASS")
            self._append({"kind": "condition_status", "condition": condition, "status": status, "evidence": evidence})
            if status == "REOPENED":
                for downstream in CONDITIONS[index + 1:]:
                    downstream_state = self._derive()["conditions"][downstream]["status"]
                    if downstream_state == "PASS":
                        self._append({"kind": "condition_status", "condition": downstream, "status": "REOPENED",
                                      "evidence": f"dependency {condition} reopened: {evidence}"})
                    elif downstream_state != "BLOCKED":
                        self._append({"kind": "condition_status", "condition": downstream, "status": "BLOCKED",
                                      "evidence": f"dependency {condition} reopened: {evidence}"})
            return self._derive()

    def schedulable(self) -> list[dict[str, str]]:
        state = self._derive()
        ready = []
        for condition in CONDITIONS:
            item = state["conditions"][condition]
            for task_id, task in item["tasks"].items():
                if task["status"] != "PENDING" or task["generation"] != item["generation"]:
                    continue
                if any(dep not in item["tasks"] or item["tasks"][dep]["status"] != "PASS" for dep in task["depends_on"]):
                    continue
                if task["mode"] == "EXECUTE":
                    preparation_id = f"prepare-v4-dag-g{item['generation']}"
                    preparation = item["tasks"].get(preparation_id)
                    if preparation is not None and preparation["status"] != "PASS":
                        continue
                if task["mode"] in {"PREFLIGHT", "PREPARE"}:
                    ready.append({"condition": condition, "task_id": task_id, "mode": task["mode"]})
                elif task["mode"] == "EXECUTE":
                    idx = CONDITIONS.index(condition)
                    predecessor_ok = idx == 0 or state["conditions"][CONDITIONS[idx-1]]["status"] == "PASS"
                    prerequisites_ok = condition != "C05" or all(v["status"] == "PASS" for v in state["prerequisites"].values())
                    if predecessor_ok and prerequisites_ok and item["status"] in {"NOT_STARTED", "IN_PROGRESS", "REOPENED"}:
                        ready.append({"condition": condition, "task_id": task_id, "mode": "EXECUTE"})
        return ready

    def record_prerequisite(self, condition: str, status: str, evidence: str) -> dict[str, Any]:
        if condition not in {"C01", "C02", "C03", "C04"} or status not in {"IN_PROGRESS", "BLOCKED", "FAILED", "PASS", "REOPENED"}:
            raise MissionError("invalid prerequisite status")
        if status == "PASS" and (not evidence or not __import__("re").fullmatch(r"sha256:[0-9a-f]{64}", evidence)):
            raise MissionError("prerequisite PASS requires SHA-256-bound checkpoint evidence")
        with self._locked() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self._derive()
            current = state["prerequisites"][condition]["status"]
            if current == "PASS" and status not in {"PASS", "REOPENED"}:
                raise MissionError("prerequisite PASS is immutable; use an evidence-backed REOPENED transition")
            if status == "REOPENED" and not evidence:
                raise MissionError("prerequisite REOPENED requires regression evidence")
            self._append({"kind": "prerequisite_status", "condition": condition, "status": status, "evidence": evidence})
            if status == "REOPENED":
                for downstream in CONDITIONS:
                    downstream_state = self._derive()["conditions"][downstream]["status"]
                    next_status = "REOPENED" if downstream_state == "PASS" else "BLOCKED"
                    if downstream_state != next_status:
                        self._append({"kind": "condition_status", "condition": downstream, "status": next_status,
                                      "evidence": f"prerequisite {condition} reopened: {evidence}"})
            return self._derive()

    def recover_interrupted(self) -> dict[str, Any]:
        """Recover RUNNING tasks conservatively after process/session loss."""
        with self._locked() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self._derive()
            for condition, item in state["conditions"].items():
                for task_id, task in item["tasks"].items():
                    if task["status"] != "RUNNING":
                        continue
                    target = "PENDING" if task.get("idempotent") else "BLOCKED"
                    evidence = "recovery://idempotent-replay" if target == "PENDING" else "recovery://manual-reconciliation-required"
                    self._append({"kind": "task_status", "condition": condition, "task_id": task_id,
                                  "status": target, "evidence": evidence})
                    state = self._derive()
            return state

    def status(self) -> dict[str, Any]:
        return self._derive()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-dir", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--plan", required=True)
    init.add_argument("--plan-sha256", required=True)
    sub.add_parser("status")
    sub.add_parser("recover")
    ready = sub.add_parser("ready")
    reconcile = sub.add_parser("reconcile-task")
    reconcile.add_argument("--condition", required=True)
    reconcile.add_argument("--task-id", required=True)
    reconcile.add_argument("--status", required=True, choices=["RUNNING", "PENDING", "BLOCKED"])
    reconcile.add_argument("--evidence", required=True)
    args = parser.parse_args()
    controller = MissionController(args.state_dir)
    if args.command == "init":
        result = controller.initialize(args.plan, args.plan_sha256)
    elif args.command == "status":
        result = controller.status()
    elif args.command == "recover":
        result = controller.recover_interrupted()
    elif args.command == "reconcile-task":
        result = controller.reconcile_task_status(args.condition, args.task_id, args.status, args.evidence)
    else:
        result = {"schedulable": controller.schedulable()}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
