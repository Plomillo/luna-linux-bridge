"""V11 fencing and durable-effect integration around the preserved V10 GitHub lifecycle."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from custoszv10.crfu.github_lifecycle import (
    HeaderAwareGitHubBridge,
    PersistentGitHubMissionRuntime,
    _sha,
    utc_now,
)
from custoszv9.crfu.event_queue import PersistentMissionQueue
from custoszv9.crfu.evidence import append_event, verify_journal
from custoszv9.crfu.model import canonical_json
from .durable_store import DurableMissionStore, DurableStoreError, canonical


class FencedPersistentMissionQueue(PersistentMissionQueue):
    """V9 queue with V11 fencing enforced inside every queue write path."""

    def __init__(self, database_path, store: DurableMissionStore, mission_id: str,
                 owner_id: str, fencing_token: int, lease_seconds: int):
        super().__init__(database_path)
        self._v11_store = store
        self._v11_mission_id = mission_id
        self._v11_owner_id = owner_id
        self._v11_fencing_token = fencing_token
        self._v11_lease_seconds = lease_seconds

    def _connect(self):
        db = super()._connect()
        db.execute("PRAGMA busy_timeout=30000")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _guard(self, mission_id: str, db=None) -> None:
        if mission_id != self._v11_mission_id:
            raise DurableStoreError("V11_FENCED_RUNTIME_CANNOT_MUTATE_ANOTHER_MISSION")
        if db is not None:
            self._v11_store._assert_fence(db, mission_id, self._v11_owner_id, self._v11_fencing_token)
        else:
            self._v11_store.renew_lease(
                mission_id, self._v11_owner_id, self._v11_fencing_token,
                lease_seconds=self._v11_lease_seconds,
            )

    def _append(self, db, mission_id: str, *args, **kwargs):
        self._guard(mission_id, db=db)
        event_type = args[0] if len(args) > 0 else kwargs.get("event_type", "UNKNOWN")
        from_state = args[1] if len(args) > 1 else kwargs.get("from_state")
        to_state = args[2] if len(args) > 2 else kwargs.get("to_state", "UNKNOWN")
        payload = args[3] if len(args) > 3 else kwargs.get("payload", {})
        result = super()._append(db, mission_id, *args, **kwargs)
        self._v11_store._insert_event(
            db, mission_id, "V10_QUEUE_EVENT", from_state, to_state,
            {"queue_event_type": event_type, "payload": payload},
        )
        return result

    def submit(self, task_value):
        mission_id = task_value.get("task_id") or task_value.get("mission_id")
        self._guard(str(mission_id))
        return super().submit(task_value)

    def transition(self, mission_id: str, *args, **kwargs):
        self._guard(mission_id)
        return super().transition(mission_id, *args, **kwargs)

    def claim_next_ready(self):
        raise DurableStoreError("V11_SINGLE_MISSION_RUNTIME_CANNOT_CLAIM_GLOBAL_QUEUE")

    def emit_signal(self, signal_key: str):
        raise DurableStoreError("V11_SINGLE_MISSION_RUNTIME_CANNOT_SIGNAL_GLOBAL_QUEUE")


class FencedHeaderAwareGitHubBridge(HeaderAwareGitHubBridge):
    """Durably prepare each non-idempotent POST and fence it immediately before send."""

    def __init__(self, store: DurableMissionStore, mission_id: str, owner_id: str,
                 fencing_token: int, *, token: str | None = None, lease_seconds: int = 3600):
        super().__init__(token=token)
        self._v11_store = store
        self._v11_mission_id = mission_id
        self._v11_owner_id = owner_id
        self._v11_fencing_token = fencing_token
        self._v11_lease_seconds = lease_seconds

    def _request(self, method: str, route: str, payload: dict[str, Any] | None = None,
                 authorization_ref: str | None = None) -> dict[str, Any]:
        self._v11_store.renew_lease(
            self._v11_mission_id, self._v11_owner_id, self._v11_fencing_token,
            lease_seconds=self._v11_lease_seconds,
        )
        if method == "POST":
            inputs = payload.get("inputs", {}) if isinstance(payload, dict) else {}
            key = inputs.get("custosz_operation_key") if isinstance(inputs, dict) else None
            if not isinstance(key, str) or not key:
                raise DurableStoreError("V11_NON_IDEMPOTENT_POST_REQUIRES_STABLE_OPERATION_KEY")
            self._v11_store.prepare_effect(
                self._v11_mission_id, key, route, canonical(payload).encode("utf-8"),
                owner_id=self._v11_owner_id, fencing_token=self._v11_fencing_token,
            )
        return super()._request(method, route, payload, authorization_ref)


class V11PersistentGitHubMissionRuntime(PersistentGitHubMissionRuntime):
    """V10 coordinator/Actions lifecycle with V11 transactional persistence and fencing."""

    @classmethod
    def acquire(cls, database_path: str, task_raw: dict[str, Any], owner_id: str,
                *, lease_seconds: int = 3600, api_token: str | None = None,
                journal_path: str | None = None):
        mission_id = task_raw.get("task_id") or task_raw.get("mission_id")
        if not isinstance(mission_id, str) or not mission_id:
            raise ValueError("V11_TASK_MISSION_ID_REQUIRED")
        store = DurableMissionStore(database_path)
        store.submit(mission_id, task_raw)
        lease = store.claim_lease(mission_id, owner_id, lease_seconds)
        if lease is None:
            return None
        return cls(database_path, store, mission_id, lease, lease_seconds=lease_seconds,
                   api_token=api_token, journal_path=journal_path)

    def __init__(self, database_path: str, store: DurableMissionStore,
                 mission_id: str, lease: dict[str, Any], *,
                 lease_seconds: int = 3600, api_token: str | None = None,
                 journal_path: str | None = None):
        self.v11_store = store
        self.v11_mission_id = mission_id
        self.v11_owner_id = lease["owner_id"]
        self.v11_fencing_token = lease["fencing_token"]
        self._v11_lease_seconds = lease_seconds
        bridge = FencedHeaderAwareGitHubBridge(
            store, mission_id, self.v11_owner_id, self.v11_fencing_token,
            token=api_token, lease_seconds=lease_seconds
        )
        super().__init__(database_path, journal_path=journal_path, bridge=bridge)
        self.queue = FencedPersistentMissionQueue(
            database_path, store, mission_id, self.v11_owner_id, self.v11_fencing_token,
            lease_seconds
        )
        self._closed = False
        self._ensure_v10_journal_contains_all()

    def execute_coordinated_mission(self, task_raw: dict[str, Any], *args, **kwargs) -> dict[str, Any]:
        if (task_raw.get("task_id") or task_raw.get("mission_id")) != self.v11_mission_id:
            raise DurableStoreError("V11_RUNTIME_MISSION_ID_MISMATCH")
        self.v11_store.renew_lease(
            self.v11_mission_id, self.v11_owner_id, self.v11_fencing_token,
            lease_seconds=self._v11_lease_seconds
        )
        mission = self.v11_store.get_mission(self.v11_mission_id)
        if mission["payload"] != task_raw:
            raise DurableStoreError("V11_MISSION_PAYLOAD_IDENTITY_MISMATCH")
        state = mission["state"]
        if state == "RECEIVED":
            self.v11_store.transition(
                self.v11_mission_id, "RECEIVED", "RUNNING", "V11_WORKER_ACQUIRED",
                {"owner_id": self.v11_owner_id, "fencing_token": self.v11_fencing_token},
                owner_id=self.v11_owner_id, fencing_token=self.v11_fencing_token,
            )
        elif state == "WAITING_FOR_EVENT":
            self.v11_store.transition(
                self.v11_mission_id, "WAITING_FOR_EVENT", "RUNNING", "V11_MISSION_RESUMED",
                {"owner_id": self.v11_owner_id, "fencing_token": self.v11_fencing_token},
                owner_id=self.v11_owner_id, fencing_token=self.v11_fencing_token,
            )
        elif state in {"COMPLETED", "FAILED", "HOLD"}:
            return {"status": state, "mission_id": self.v11_mission_id, "terminal": True}
        elif state != "RUNNING":
            raise DurableStoreError("V11_MISSION_STATE_NOT_EXECUTABLE:" + state)

        outcome = super().execute_coordinated_mission(task_raw, *args, **kwargs)
        self.v11_store.assert_fence(
            self.v11_mission_id, self.v11_owner_id, self.v11_fencing_token
        )
        operation = self.operation_for_mission(self.v11_mission_id)
        if operation and operation.get("remote_run_id"):
            remote_result = json.loads(operation.get("remote_run_json") or "{}")
            self.v11_store.adopt_effect(
                self.v11_mission_id, operation["idempotency_key"],
                str(operation["remote_run_id"]), remote_result,
                owner_id=self.v11_owner_id, fencing_token=self.v11_fencing_token,
            )
        current = self.v11_store.get_mission(self.v11_mission_id)["state"]
        desired = {
            "COMPLETED": "COMPLETED",
            "WAITING_FOR_EVENT": "WAITING_FOR_EVENT",
            "FAILED": "FAILED",
            "HOLD": "HOLD",
            "DENIED": "HOLD",
        }.get(outcome.get("status"))
        if desired and current == "RUNNING":
            self.v11_store.transition(
                self.v11_mission_id, "RUNNING", desired, "V11_EXECUTION_RESULT",
                {"v10_status": outcome.get("status"),
                 "operation_id": operation.get("operation_id") if operation else None},
                owner_id=self.v11_owner_id, fencing_token=self.v11_fencing_token,
            )
        return {**outcome, "v11_durability": {
            "mission_state": self.v11_store.get_mission(self.v11_mission_id)["state"],
            "fencing_token": self.v11_fencing_token,
            "integrity": self.v11_store.verify_integrity()["status"],
        }}

    def _ensure_v10_journal_contains_all(self) -> None:
        target = Path(self.journal_path)
        checked = verify_journal(target)
        if checked.get("status") != "PASS":
            raise DurableStoreError("V10_EVIDENCE_JOURNAL_INTEGRITY_FAILURE")
        existing = set()
        if target.is_file():
            for line in target.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                row.pop("previous_event_hash", None)
                row.pop("current_event_hash", None)
                existing.add(canonical_json(row))
        for event in self.v11_store.list_v10_evidence(self.v11_mission_id):
            encoded = canonical_json(event)
            if encoded not in existing:
                append_event(target, event)
                existing.add(encoded)

    def _append_evidence(self, operation: dict[str, Any], status: str,
                         result: dict[str, Any]) -> None:
        request_bytes = operation["inputs_json"].encode("utf-8")
        output_bytes = canonical_json(result).encode("utf-8")
        checked = verify_journal(self.journal_path)
        event = {
            "operation_id": operation["operation_id"],
            "mission_id": operation["mission_id"],
            "sequence_id": checked["event_count"] + 1,
            "timestamp_utc": utc_now(),
            "actor": "CUSTOSZV11",
            "tool_and_version": "FencedHeaderAwareGitHubBridge/11.0.0-candidate",
            "source_identity": f"github:{operation['owner']}/{operation['repo']}:{operation['workflow_id']}",
            "input_hash_and_size": {"sha256": _sha(request_bytes), "size_bytes": len(request_bytes)},
            "output_hash_and_size": {"sha256": _sha(output_bytes), "size_bytes": len(output_bytes)},
            "validation_result": result,
            "authorization_evidence_reference": operation["authorization_ref"],
            "dependency_context": {
                "workflow_ref": operation["ref"],
                "idempotency_key": operation["idempotency_key"],
                "attempt_count": operation["attempt_count"],
            },
            "rollback_pointer": None,
            "status": status,
        }
        self.v11_store.record_v10_evidence(
            self.v11_mission_id, event,
            owner_id=self.v11_owner_id, fencing_token=self.v11_fencing_token,
        )
        self._ensure_v10_journal_contains_all()

    def _save_action_result(
        self, mission_id: str, action_id: str, action_sha: str, result: dict[str, Any]
    ) -> None:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self.v11_store._assert_fence(
                db, mission_id, self.v11_owner_id, self.v11_fencing_token
            )
            existing = db.execute(
                "SELECT action_sha256,result_json FROM github_action_results WHERE mission_id=? AND action_id=?",
                (mission_id, action_id),
            ).fetchone()
            if existing and existing["action_sha256"] != action_sha:
                raise DurableStoreError("ACTION_ID_REUSED_WITH_DIFFERENT_DEFINITION")
            cursor = db.execute(
                """INSERT OR IGNORE INTO github_action_results(
                mission_id,action_id,action_sha256,result_json,created_at) VALUES(?,?,?,?,?)""",
                (mission_id, action_id, action_sha, canonical_json(result), utc_now()),
            )
            if cursor.rowcount:
                self.v11_store._insert_event(
                    db, mission_id, "V10_ACTION_RESULT", None, "ACTION_RESULT_RECORDED",
                    {"action_id": action_id, "action_sha256": action_sha,
                     "result_sha256": _sha(canonical_json(result).encode("utf-8"))},
                )
            db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def run_worker_once(self, *args, **kwargs):
        raise DurableStoreError("V11_USE_EXPLICIT_SINGLE_MISSION_EXECUTION")

    def run_forever(self, *args, **kwargs):
        raise DurableStoreError("V11_NO_BACKGROUND_OR_SECOND_WORKER")

    def close(self) -> None:
        if not self._closed:
            self.v11_store.release_lease(
                self.v11_mission_id, self.v11_owner_id, self.v11_fencing_token
            )
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False
