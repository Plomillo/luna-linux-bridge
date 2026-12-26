"""Persistent GitHub Actions lifecycle integrated with the certified V9 CRFU components.

This module is an additive V10 layer. It subclasses the bundled V8 GitHubBridge,
uses the existing V9 SQLite mission queue, coordinator, retry policy, checkpoint
validator and evidence journal. It never retries an uncertain workflow_dispatch.
"""
from __future__ import annotations

import hashlib
import json
import email.utils
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from custoszv8.core import GitHubBridge
from custoszv9.crfu.anti_paralysis import retry_decision
from custoszv9.crfu.coordinator import run_bounded_mission
from custoszv9.crfu.event_queue import PersistentMissionQueue
from custoszv9.crfu.evidence import append_event, verify_journal
from custoszv9.crfu.model import TaskContract, canonical_json, sha256_bytes
from custoszv9.crfu.planner import ActionSpec
from custoszv9.crfu.recovery import checkpoint_record, verify_restoration

BASELINE_V9_SHA256 = "667ceac7d7e59682292c864777ec3e1c228074716dc5dba17fe150e4d826ccf3"
BASELINE_V9_SIZE = 236326
VERSION = "10.0.0-candidate"
ACTIVE_STATES = {
    "DISPATCHING", "DISPATCH_ACCEPTED", "RECONCILIATION_REQUIRED",
    "REMOTE_RUNNING", "SAFE_RETRY_WAIT", "SAFE_RETRY_READY",
}
TERMINAL_REMOTE = {"REMOTE_SUCCEEDED", "REMOTE_FAILED", "REMOTE_REJECTED"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
    return parsed.astimezone(timezone.utc)


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class GitHubRequestError(RuntimeError):
    def __init__(
        self,
        status_code: int | None,
        message: str,
        headers: dict[str, str] | None = None,
        *,
        ambiguous_effect: bool = False,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.headers = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
        self.ambiguous_effect = ambiguous_effect
        self.rate_limited = (
            status_code in (403, 429)
            and (
                self.headers.get("x-ratelimit-remaining") == "0"
                or "retry-after" in self.headers
                or status_code == 429
            )
        )

    def retry_after_seconds(self, attempt: int = 1) -> int:
        raw = self.headers.get("retry-after")
        if raw:
            try:
                return max(1, int(raw))
            except ValueError:
                try:
                    target = email.utils.parsedate_to_datetime(raw)
                    if target.tzinfo is None:
                        target = target.replace(tzinfo=timezone.utc)
                    return max(1, int((target - datetime.now(timezone.utc)).total_seconds()))
                except (ValueError, OverflowError, OSError):
                    pass
        reset = self.headers.get("x-ratelimit-reset")
        if reset:
            try:
                return max(1, int(float(reset) - time.time()))
            except (ValueError, OverflowError):
                pass
        return max(1, min(300, 2 ** max(0, min(attempt, 8))))


class HeaderAwareGitHubBridge(GitHubBridge):
    """Same V8 bridge contract, with response headers and paginated read endpoints."""

    def _request(
        self,
        method: str,
        route: str,
        payload: dict[str, Any] | None = None,
        authorization_ref: str | None = None,
    ) -> dict[str, Any]:
        if not route.startswith("/") or ".." in route.split("/") or method not in {"GET", "POST"}:
            raise GitHubRequestError(None, "GITHUB_REQUEST_INVALID")
        if method != "GET" and (not self.token or not authorization_ref):
            raise GitHubRequestError(403, "GITHUB_WRITE_REQUIRES_TOKEN_AND_AUTHORIZATION")
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "CUSTOSZV10/10.0.0-candidate",
        }
        body = None if payload is None else canonical_json(payload).encode("utf-8")
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(
            self.API + route, data=body, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read(2 * 1024 * 1024 + 1)
                if len(raw) > 2 * 1024 * 1024:
                    raise GitHubRequestError(response.status, "GITHUB_RESPONSE_EXCEEDS_2MIB")
                parsed = None
                if raw:
                    try:
                        parsed = json.loads(raw.decode("utf-8"))
                    except (UnicodeError, json.JSONDecodeError) as exc:
                        raise GitHubRequestError(response.status, "GITHUB_RESPONSE_INVALID_JSON") from exc
                return {
                    "status_code": response.status,
                    "body": parsed,
                    "headers": dict(response.headers.items()),
                }
        except urllib.error.HTTPError as exc:
            response_headers = dict(exc.headers.items()) if exc.headers else {}
            detail = exc.read(4000).decode("utf-8", "replace")
            raise GitHubRequestError(
                exc.code,
                f"GITHUB_HTTP_{exc.code}:{detail[:1000]}",
                response_headers,
                ambiguous_effect=(method == "POST" and exc.code >= 500),
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise GitHubRequestError(
                None,
                f"GITHUB_TRANSPORT_FAILURE:{type(exc).__name__}",
                {},
                ambiguous_effect=(method == "POST"),
            ) from exc

    def workflow_runs_page(
        self, owner: str, repo: str, *, page: int = 1, per_page: int = 100, branch: str | None = None
    ) -> dict[str, Any]:
        self._validate_repo(owner, repo)
        if page < 1 or not 1 <= per_page <= 100:
            raise GitHubRequestError(None, "GITHUB_PAGINATION_INVALID")
        query = {"page": str(page), "per_page": str(per_page)}
        if branch:
            query["branch"] = branch
        route = f"/repos/{owner}/{repo}/actions/runs?{urllib.parse.urlencode(query)}"
        return self._request("GET", route)["body"] or {}

    def workflow_run_details(self, owner: str, repo: str, run_id: int) -> dict[str, Any]:
        self._validate_repo(owner, repo)
        if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id < 1:
            raise GitHubRequestError(None, "GITHUB_RUN_ID_INVALID")
        return self._request("GET", f"/repos/{owner}/{repo}/actions/runs/{run_id}")["body"] or {}

    def workflow_run_jobs_page(
        self, owner: str, repo: str, run_id: int, *, page: int = 1, per_page: int = 100
    ) -> dict[str, Any]:
        self._validate_repo(owner, repo)
        if page < 1 or not 1 <= per_page <= 100:
            raise GitHubRequestError(None, "GITHUB_PAGINATION_INVALID")
        query = urllib.parse.urlencode({"page": str(page), "per_page": str(per_page)})
        route = f"/repos/{owner}/{repo}/actions/runs/{run_id}/jobs?{query}"
        return self._request("GET", route)["body"] or {}


class PersistentGitHubMissionRuntime:
    """One CUSTOSZ worker lifecycle; durable dispatch, observation, recovery and closure."""

    def __init__(
        self,
        database_path: str | Path,
        *,
        journal_path: str | Path | None = None,
        bridge: HeaderAwareGitHubBridge | None = None,
        max_pages: int = 20,
        max_reconciliation_seconds: int = 1800,
        max_dispatch_attempts: int = 3,
    ):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.journal_path = Path(journal_path or (str(self.database_path) + ".evidence.jsonl"))
        self.queue = PersistentMissionQueue(self.database_path)
        self.bridge = bridge or HeaderAwareGitHubBridge()
        self.max_pages = max(1, min(int(max_pages), 100))
        self.max_reconciliation_seconds = max(60, min(int(max_reconciliation_seconds), 86400))
        self.max_dispatch_attempts = max(1, min(int(max_dispatch_attempts), 5))
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.database_path), timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS github_operations(
                operation_id TEXT PRIMARY KEY, mission_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL UNIQUE, owner TEXT NOT NULL, repo TEXT NOT NULL,
                workflow_id TEXT NOT NULL, ref TEXT NOT NULL, inputs_json TEXT NOT NULL,
                authorization_ref TEXT NOT NULL, state TEXT NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0, dispatch_started_at TEXT,
                retry_after_utc TEXT, remote_run_id INTEGER, remote_run_json TEXT,
                jobs_json TEXT, last_error_json TEXT, request_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS github_action_results(
                mission_id TEXT NOT NULL, action_id TEXT NOT NULL, action_sha256 TEXT NOT NULL,
                result_json TEXT NOT NULL, created_at TEXT NOT NULL,
                PRIMARY KEY(mission_id,action_id))"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS github_checkpoints(
                operation_id TEXT PRIMARY KEY, record_json TEXT NOT NULL,
                payload BLOB NOT NULL, created_at TEXT NOT NULL)"""
            )

    def _append_queue_event(
        self, mission_id: str, event_type: str, state: str, payload: dict[str, Any]
    ) -> None:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self.queue._append(db, mission_id, event_type, state, state, payload)
            db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def _append_evidence(self, operation: dict[str, Any], status: str, result: dict[str, Any]) -> None:
        request_bytes = operation["inputs_json"].encode("utf-8")
        output_bytes = canonical_json(result).encode("utf-8")
        checked = verify_journal(self.journal_path)
        event = {
            "operation_id": operation["operation_id"],
            "mission_id": operation["mission_id"],
            "sequence_id": checked["event_count"] + 1,
            "timestamp_utc": utc_now(),
            "actor": "CUSTOSZV10",
            "tool_and_version": "HeaderAwareGitHubBridge/10.0.0-candidate",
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
        append_event(self.journal_path, event)

    def _get_operation(self, operation_id: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM github_operations WHERE operation_id=?", (operation_id,)
            ).fetchone()
        if not row:
            raise KeyError("GITHUB_OPERATION_NOT_FOUND")
        return dict(row)

    def operation_for_mission(self, mission_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM github_operations WHERE mission_id=? ORDER BY created_at DESC LIMIT 1",
                (mission_id,),
            ).fetchone()
        return dict(row) if row else None

    def _set_operation(
        self,
        operation_id: str,
        state: str,
        *,
        retry_after_utc: str | None = None,
        dispatch_started_at: str | None = None,
        remote_run_id: int | None = None,
        remote_run: dict[str, Any] | None = None,
        jobs: list[dict[str, Any]] | None = None,
        error: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM github_operations WHERE operation_id=?", (operation_id,)
            ).fetchone()
            if not row:
                raise KeyError("GITHUB_OPERATION_NOT_FOUND")
            db.execute(
                """UPDATE github_operations SET state=?, retry_after_utc=?,
                dispatch_started_at=COALESCE(?,dispatch_started_at),
                remote_run_id=COALESCE(?,remote_run_id),
                remote_run_json=COALESCE(?,remote_run_json),
                jobs_json=COALESCE(?,jobs_json),
                last_error_json=?, updated_at=? WHERE operation_id=?""",
                (
                    state, retry_after_utc, dispatch_started_at, remote_run_id,
                    canonical_json(remote_run) if remote_run is not None else None,
                    canonical_json(jobs) if jobs is not None else None,
                    canonical_json(error) if error is not None else None, now, operation_id,
                ),
            )
            self.queue._append(
                db, row["mission_id"], "GITHUB_OPERATION_STATE",
                row["state"], row["state"],
                {"operation_id": operation_id, "from_operation_state": row["state"],
                 "to_operation_state": state, "retry_after_utc": retry_after_utc,
                 "dispatch_started_at": dispatch_started_at,
                 "remote_run_id": remote_run_id, "error": error},
            )
            db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()
        updated = self._get_operation(operation_id)
        self._append_evidence(updated, state, {
            "operation_state": state, "dispatch_started_at": updated["dispatch_started_at"],
            "remote_run_id": updated["remote_run_id"],
            "retry_after_utc": retry_after_utc, "error": error,
        })
        return updated

    def _operation_identity(self, mission_id: str, operation: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
        owner = operation.get("owner")
        repo = operation.get("repo")
        workflow_id = str(operation.get("workflow_id", ""))
        ref = operation.get("ref")
        authorization_ref = operation.get("authorization_ref")
        inputs = operation.get("inputs", {})
        if not all(isinstance(x, str) and x.strip() for x in (owner, repo, workflow_id, ref, authorization_ref)):
            raise ValueError("GITHUB_OPERATION_IDENTITY_INCOMPLETE")
        if not isinstance(inputs, dict) or any(
            not isinstance(k, str) or not isinstance(v, str) for k, v in inputs.items()
        ):
            raise ValueError("GITHUB_WORKFLOW_INPUTS_MUST_BE_STRING_MAP")
        if "custosz_operation_key" in inputs:
            raise ValueError("RESERVED_IDEMPOTENCY_INPUT_MUST_NOT_BE_SUPPLIED")
        material = {
            "mission_id": mission_id, "owner": owner, "repo": repo,
            "workflow_id": workflow_id, "ref": ref,
            "inputs": dict(sorted(inputs.items())),
            "authorization_ref": authorization_ref,
        }
        key = _sha(canonical_json(material).encode("utf-8"))
        marker_inputs = dict(inputs)
        marker_inputs["custosz_operation_key"] = key
        return key, _sha(("CUSTOSZV10:" + key).encode("utf-8")), marker_inputs

    def _create_operation(
        self, mission_id: str, operation: dict[str, Any], marker_inputs: dict[str, str],
        key: str, operation_id: str,
    ) -> dict[str, Any]:
        now = utc_now()
        inputs_json = canonical_json(marker_inputs)
        request_sha = _sha(inputs_json.encode("utf-8"))
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM github_operations WHERE operation_id=?", (operation_id,)
            ).fetchone()
            if existing:
                if existing["request_sha256"] != request_sha:
                    raise RuntimeError("IDEMPOTENCY_KEY_REQUEST_CONFLICT")
                db.commit()
                return dict(existing)
            db.execute(
                """INSERT INTO github_operations(
                operation_id,mission_id,idempotency_key,owner,repo,workflow_id,ref,
                inputs_json,authorization_ref,state,attempt_count,request_sha256,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,'PREPARED',0,?,?,?)""",
                (
                    operation_id, mission_id, key, operation["owner"], operation["repo"],
                    str(operation["workflow_id"]), operation["ref"], inputs_json,
                    operation["authorization_ref"], request_sha, now, now,
                ),
            )
            self.queue._append(
                db, mission_id, "GITHUB_OPERATION_PREPARED", None,
                "RUNNING", {"operation_id": operation_id, "idempotency_key": key,
                            "request_sha256": request_sha},
            )
            payload = canonical_json({
                "operation_id": operation_id, "mission_id": mission_id,
                "idempotency_key": key, "owner": operation["owner"],
                "repo": operation["repo"], "workflow_id": str(operation["workflow_id"]),
                "ref": operation["ref"], "inputs_json": inputs_json,
                "authorization_ref": operation["authorization_ref"],
            }).encode("utf-8")
            record = checkpoint_record(
                payload, checkpoint_id="pre-dispatch-" + operation_id[:16],
                state_identity=operation_id, dependency_fingerprint=_sha(inputs_json.encode("utf-8")),
            )
            db.execute(
                "INSERT INTO github_checkpoints(operation_id,record_json,payload,created_at) VALUES(?,?,?,?)",
                (operation_id, canonical_json(record), payload, now),
            )
            db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()
        created = self._get_operation(operation_id)
        self._append_evidence(created, "PREPARED", {"checkpoint": record, "request_sha256": request_sha})
        return created

    def _validate_checkpoint(self, operation: dict[str, Any]) -> dict[str, Any]:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT record_json,payload FROM github_checkpoints WHERE operation_id=?",
                (operation["operation_id"],),
            ).fetchone()
        if not row:
            return {"status": "HOLD", "reason": "CHECKPOINT_MISSING", "restoration_proven": False}
        record = json.loads(row["record_json"])
        payload = bytes(row["payload"])
        queue_chain = self.queue.verify_event_chain()
        journal = verify_journal(self.journal_path)
        return verify_restoration(
            record, payload,
            expected_state_identity=operation["operation_id"],
            expected_dependency_fingerprint=_sha(operation["inputs_json"].encode("utf-8")),
            invariants_pass=queue_chain.get("status") == "PASS",
            journal_valid=journal.get("status") == "PASS",
        )

    def _authorize_scope(
        self, scope: dict[str, Any], operation: dict[str, Any]
    ) -> bool:
        expected = {
            "owner": operation["owner"], "repo": operation["repo"],
            "workflow_id": str(operation["workflow_id"]), "ref": operation["ref"],
            "authorization_ref": operation["authorization_ref"],
        }
        if not isinstance(scope, dict) or scope.get("status") != "PASS":
            return False
        if any(scope.get(key) != value for key, value in expected.items()):
            return False
        return "workflow_dispatch" in scope.get("allowed_operations", [])

    def _queue_running(self, mission_id: str) -> dict[str, Any]:
        row = self.queue.get(mission_id)
        state = row["state"]
        if state == "RECEIVED":
            row = self.queue.transition(
                mission_id, "RECEIVED", "PREFLIGHT", event_type="CRFU_PREFLIGHT_STARTED",
                payload={"preflight": "V9_COORDINATOR_PASSED_AUTH_RESOURCE_AND_PLAN"},
            )
            state = row["state"]
        if state == "PREFLIGHT":
            row = self.queue.transition(
                mission_id, "PREFLIGHT", "READY", event_type="CRFU_PREFLIGHT_PASSED",
                payload={"preflight": "PASS"},
            )
            state = row["state"]
        if state == "READY":
            row = self.queue.transition(
                mission_id, "READY", "RUNNING", event_type="CRFU_MISSION_CLAIMED",
                payload={"worker": "CUSTOSZV10_SINGLE_PERSISTENT_WORKER"},
            )
        elif state != "RUNNING":
            raise RuntimeError("MISSION_NOT_READY_FOR_ACTION:" + state)
        return self.queue.get(mission_id)

    def _queue_waiting(self, mission_id: str, operation_id: str, deadline: str) -> None:
        row = self.queue.get(mission_id)
        if row["state"] == "RUNNING":
            self.queue.transition(
                mission_id, "RUNNING", "WAITING_FOR_EVENT",
                event_type="GITHUB_REMOTE_OPERATION_PENDING",
                payload={"operation_id": operation_id, "idempotency_key": self._get_operation(operation_id)["idempotency_key"]},
                fields={
                    "wait_condition": "github-operation:" + operation_id,
                    "wait_deadline_utc": deadline,
                    "next_action": "RECONCILE_GITHUB_REMOTE_STATE",
                },
            )

    def _queue_failed(self, mission_id: str, reason: str) -> None:
        row = self.queue.get(mission_id)
        if row["state"] == "WAITING_FOR_EVENT":
            self.queue.transition(
                mission_id, "WAITING_FOR_EVENT", "FAILED", event_type="GITHUB_REMOTE_FAILED",
                payload={"reason": reason},
            )
        elif row["state"] == "RUNNING":
            self.queue.transition(
                mission_id, "RUNNING", "FAILED", event_type="GITHUB_REMOTE_FAILED",
                payload={"reason": reason},
            )

    def _save_action_result(
        self, mission_id: str, action_id: str, action_sha: str, result: dict[str, Any]
    ) -> None:
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT action_sha256,result_json FROM github_action_results WHERE mission_id=? AND action_id=?",
                (mission_id, action_id),
            ).fetchone()
            if existing and existing["action_sha256"] != action_sha:
                db.rollback()
                raise RuntimeError("ACTION_ID_REUSED_WITH_DIFFERENT_DEFINITION")
            db.execute(
                """INSERT OR IGNORE INTO github_action_results(
                mission_id,action_id,action_sha256,result_json,created_at) VALUES(?,?,?,?,?)""",
                (mission_id, action_id, action_sha, canonical_json(result), utc_now()),
            )
            db.commit()

    def _get_action_result(self, mission_id: str, action_id: str, action_sha: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT action_sha256,result_json FROM github_action_results WHERE mission_id=? AND action_id=?",
                (mission_id, action_id),
            ).fetchone()
        if not row:
            return None
        if row["action_sha256"] != action_sha:
            raise RuntimeError("ACTION_ID_REUSED_WITH_DIFFERENT_DEFINITION")
        return json.loads(row["result_json"])

    def _retry_deadline(self, exc: GitHubRequestError, attempts: int) -> str:
        return (datetime.now(timezone.utc) + timedelta(seconds=exc.retry_after_seconds(attempts))).isoformat().replace("+00:00", "Z")

    def _send_once(self, operation: dict[str, Any]) -> dict[str, Any]:
        """Prove remote absence before every non-idempotent dispatch attempt.

        The scan is complete only when GitHub reports that all pages have been
        examined. A capped or failed scan is not proof of absence and therefore
        blocks POST. This also protects recovery when local SQLite was lost but
        the deterministic remote run marker still exists.
        """
        checked = self._validate_checkpoint(operation)
        if checked.get("status") != "PASS" or checked.get("restoration_proven") is not True:
            return self._set_operation(
                operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                error={"reason": "CHECKPOINT_OR_JOURNAL_REHYDRATION_FAILED_BEFORE_DISPATCH",
                       "checkpoint": checked},
            )

        try:
            existing_runs = self._find_matching_runs(operation)
        except GitHubRequestError as exc:
            return self._set_operation(
                operation["operation_id"], "RECONCILIATION_REQUIRED",
                retry_after_utc=self._retry_deadline(exc, operation["attempt_count"]),
                error={"reason": "REMOTE_ABSENCE_NOT_PROVEN",
                       "detail": str(exc), "status_code": exc.status_code,
                       "rate_limited": exc.rate_limited,
                       "dispatch_blocked": True},
            )

        if len(existing_runs) > 1:
            return self._set_operation(
                operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                error={"reason": "MULTIPLE_REMOTE_RUNS_FOUND_BEFORE_DISPATCH",
                       "run_ids": [x.get("id") for x in existing_runs],
                       "dispatch_blocked": True},
            )

        if len(existing_runs) == 1:
            existing = existing_runs[0]
            created_at = existing.get("created_at")
            run_id = existing.get("id")
            if not isinstance(created_at, str) or isinstance(run_id, bool) or not isinstance(run_id, int) or run_id < 1:
                return self._set_operation(
                    operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                    error={"reason": "EXISTING_REMOTE_RUN_IDENTITY_INCOMPLETE",
                           "dispatch_blocked": True},
                )
            adopted = self._set_operation(
                operation["operation_id"], "RECONCILIATION_REQUIRED",
                dispatch_started_at=created_at,
                remote_run_id=run_id,
                remote_run=existing,
                error={"reason": "EXISTING_REMOTE_RUN_ADOPTED_BEFORE_REDISPATCH",
                       "dispatch_blocked": True},
            )
            return self._reconcile(adopted)

        absence_evidence = {
            "operation_id": operation["operation_id"],
            "idempotency_key": operation["idempotency_key"],
            "owner": operation["owner"],
            "repo": operation["repo"],
            "workflow_id": operation["workflow_id"],
            "ref": operation["ref"],
            "remote_matches": 0,
            "pagination_complete": True,
            "pages_limit": self.max_pages,
            "remote_absence_proven": True,
            "dispatch_blocked": False,
        }
        self._append_queue_event(
            operation["mission_id"], "GITHUB_REMOTE_ABSENCE_VERIFIED", "RUNNING",
            absence_evidence,
        )
        self._append_evidence(
            self._get_operation(operation["operation_id"]),
            "REMOTE_ABSENCE_VERIFIED",
            absence_evidence,
        )

        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state,attempt_count FROM github_operations WHERE operation_id=?",
                (operation["operation_id"],),
            ).fetchone()
            if not row or row["state"] not in {"PREPARED", "SAFE_RETRY_READY"}:
                db.rollback()
                return self._get_operation(operation["operation_id"])
            attempts = int(row["attempt_count"]) + 1
            started = utc_now()
            db.execute(
                """UPDATE github_operations SET state='DISPATCHING',attempt_count=?,
                dispatch_started_at=?,retry_after_utc=NULL,updated_at=? WHERE operation_id=?""",
                (attempts, started, started, operation["operation_id"]),
            )
            self.queue._append(
                db, operation["mission_id"], "GITHUB_DISPATCH_ATTEMPT",
                "RUNNING", "RUNNING",
                {"operation_id": operation["operation_id"], "attempt": attempts,
                 "idempotency_key": operation["idempotency_key"],
                 "remote_absence_proven": True},
            )
            db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

        try:
            response = self.bridge.dispatch_workflow(
                operation["owner"], operation["repo"], operation["workflow_id"],
                operation["ref"], json.loads(operation["inputs_json"]),
                operation["authorization_ref"],
            )
            if response.get("status_code") != 204:
                updated = self._set_operation(
                    operation["operation_id"], "RECONCILIATION_REQUIRED",
                    error={"reason": "DISPATCH_RESPONSE_NOT_204", "status_code": response.get("status_code")},
                )
            else:
                updated = self._set_operation(operation["operation_id"], "DISPATCH_ACCEPTED")
        except GitHubRequestError as exc:
            if exc.rate_limited and attempts < self.max_dispatch_attempts:
                updated = self._set_operation(
                    operation["operation_id"], "SAFE_RETRY_WAIT",
                    retry_after_utc=self._retry_deadline(exc, attempts),
                    error={"status_code": exc.status_code, "reason": str(exc), "rate_limited": True},
                )
            elif exc.status_code is not None and 400 <= exc.status_code < 500 and not exc.rate_limited:
                updated = self._set_operation(
                    operation["operation_id"], "REMOTE_REJECTED",
                    error={"status_code": exc.status_code, "reason": str(exc),
                           "ambiguous_effect": False, "rate_limited": False},
                )
            else:
                updated = self._set_operation(
                    operation["operation_id"], "RECONCILIATION_REQUIRED",
                    error={"status_code": exc.status_code, "reason": str(exc),
                           "ambiguous_effect": exc.ambiguous_effect, "rate_limited": exc.rate_limited},
                )
        return self._reconcile(updated)

    def _find_matching_runs(self, operation: dict[str, Any]) -> list[dict[str, Any]]:
        """Return every remote run with this stable key, or raise if the scan is incomplete."""
        matches: list[dict[str, Any]] = []
        for page in range(1, self.max_pages + 1):
            payload = self.bridge.workflow_runs_page(
                operation["owner"], operation["repo"], page=page, per_page=100,
                branch=operation["ref"],
            )
            if not isinstance(payload, dict):
                raise GitHubRequestError(None, "GITHUB_RUN_LIST_MALFORMED")
            rows = payload.get("workflow_runs", [])
            if not isinstance(rows, list):
                raise GitHubRequestError(None, "GITHUB_RUN_LIST_MALFORMED")
            for run in rows:
                if not isinstance(run, dict):
                    continue
                if run.get("display_title") != "CUSTOSZ:" + operation["idempotency_key"]:
                    continue
                if run.get("event") != "workflow_dispatch" or run.get("head_branch") != operation["ref"]:
                    continue
                path = str(run.get("path", ""))
                workflow_id = str(operation["workflow_id"])
                if workflow_id.isdigit():
                    if run.get("workflow_id") != int(workflow_id):
                        continue
                elif workflow_id not in path:
                    continue
                matches.append(run)
            total = payload.get("total_count", len(rows))
            if isinstance(total, bool) or not isinstance(total, int) or total < 0:
                raise GitHubRequestError(None, "GITHUB_RUN_TOTAL_COUNT_INVALID")
            if len(rows) < 100 or page * 100 >= total:
                break
            if page == self.max_pages and page * 100 < total:
                raise GitHubRequestError(None, "GITHUB_RUN_RECONCILIATION_PAGINATION_LIMIT_REACHED")
        return matches

    def _collect_jobs(self, operation: dict[str, Any], run_id: int) -> list[dict[str, Any]]:
        jobs: list[dict[str, Any]] = []
        for page in range(1, self.max_pages + 1):
            payload = self.bridge.workflow_run_jobs_page(
                operation["owner"], operation["repo"], run_id, page=page, per_page=100
            )
            rows = payload.get("jobs", [])
            if not isinstance(rows, list):
                raise GitHubRequestError(None, "GITHUB_JOB_LIST_MALFORMED")
            jobs.extend(x for x in rows if isinstance(x, dict))
            total = int(payload.get("total_count", len(rows)))
            if len(rows) < 100 or page * 100 >= total:
                break
            if page == self.max_pages and page * 100 < total:
                raise GitHubRequestError(None, "GITHUB_JOB_RECONCILIATION_PAGINATION_LIMIT_REACHED")
        return jobs

    def _reconcile(self, operation: dict[str, Any]) -> dict[str, Any]:
        checked = self._validate_checkpoint(operation)
        if checked.get("status") != "PASS" or checked.get("restoration_proven") is not True:
            return self._set_operation(
                operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                error={"reason": "CHECKPOINT_OR_JOURNAL_REHYDRATION_FAILED", "checkpoint": checked},
            )
        try:
            matches = self._find_matching_runs(operation)
        except GitHubRequestError as exc:
            return self._set_operation(
                operation["operation_id"], operation["state"],
                retry_after_utc=self._retry_deadline(exc, operation["attempt_count"]),
                error={"reason": str(exc), "status_code": exc.status_code, "rate_limited": exc.rate_limited},
            )
        if len(matches) > 1:
            return self._set_operation(
                operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                error={"reason": "MULTIPLE_REMOTE_RUNS_MATCH_IDEMPOTENCY_KEY", "run_ids": [x.get("id") for x in matches]},
            )
        if not matches:
            started = operation.get("dispatch_started_at")
            if started and datetime.now(timezone.utc) - parse_utc(started) > timedelta(seconds=self.max_reconciliation_seconds):
                return self._set_operation(
                    operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                    error={"reason": "REMOTE_EFFECT_NOT_RESOLVED_WITHIN_RECONCILIATION_WINDOW"},
                )
            if operation["state"] == "SAFE_RETRY_WAIT":
                retry_at = operation.get("retry_after_utc")
                if retry_at and datetime.now(timezone.utc) >= parse_utc(retry_at):
                    decision = retry_decision(
                        idempotency_class="NON_IDEMPOTENT",
                        retries_used=max(0, int(operation["attempt_count"]) - 1),
                        max_retries=max(0, self.max_dispatch_attempts - 1),
                        transient_failure=True, authorization_valid=True,
                        idempotency_key=operation["idempotency_key"],
                        effects_reconciled=True, wait_seconds=0,
                    )
                    if decision["decision"] == "RETRY_ADMISSIBLE":
                        return self._set_operation(operation["operation_id"], "SAFE_RETRY_READY")
                    return self._set_operation(
                        operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                        error={"reason": decision["reason"]},
                    )
                return operation
            return self._set_operation(
                operation["operation_id"], "RECONCILIATION_REQUIRED",
                error={"reason": "REMOTE_RUN_NOT_VISIBLE_YET_NO_AUTOMATIC_REDISPATCH"},
            )

        run = matches[0]
        run_id = run.get("id")
        if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id < 1:
            return self._set_operation(
                operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                error={"reason": "REMOTE_RUN_ID_MISSING"},
            )
        try:
            details = self.bridge.workflow_run_details(operation["owner"], operation["repo"], run_id)
            jobs = self._collect_jobs(operation, run_id) if details.get("status") == "completed" else []
        except GitHubRequestError as exc:
            return self._set_operation(
                operation["operation_id"], "REMOTE_RUNNING",
                remote_run_id=run_id, remote_run=run,
                retry_after_utc=self._retry_deadline(exc, operation["attempt_count"]),
                error={"reason": str(exc), "status_code": exc.status_code},
            )
        status = details.get("status")
        conclusion = details.get("conclusion")
        if status != "completed":
            return self._set_operation(
                operation["operation_id"], "REMOTE_RUNNING",
                remote_run_id=run_id, remote_run=details,
            )
        if not jobs or any(
            job.get("status") != "completed" or job.get("conclusion") not in {"success", "skipped"}
            for job in jobs
        ):
            return self._set_operation(
                operation["operation_id"], "MANUAL_RECONCILIATION_REQUIRED",
                remote_run_id=run_id, remote_run=details, jobs=jobs,
                error={"reason": "REMOTE_JOB_EVIDENCE_INCOMPLETE_OR_FAILED"},
            )
        if conclusion == "success":
            return self._set_operation(
                operation["operation_id"], "REMOTE_SUCCEEDED",
                remote_run_id=run_id, remote_run=details, jobs=jobs,
            )
        return self._set_operation(
            operation["operation_id"], "REMOTE_FAILED",
            remote_run_id=run_id, remote_run=details, jobs=jobs,
            error={"reason": "REMOTE_WORKFLOW_CONCLUSION_NOT_SUCCESS", "conclusion": conclusion},
        )

    def _ensure_operation(
        self, mission_id: str, operation: dict[str, Any], scope: dict[str, Any]
    ) -> dict[str, Any]:
        if not self._authorize_scope(scope, operation):
            return {"status": "DENIED", "reason": "GITHUB_SCOPE_AUTHORIZATION_INVALID"}
        key, operation_id, marker_inputs = self._operation_identity(mission_id, operation)
        current = self.operation_for_mission(mission_id)
        if current and current["operation_id"] != operation_id:
            return {"status": "DENIED", "reason": "MISSION_ALREADY_BINDED_TO_DIFFERENT_GITHUB_OPERATION"}
        if not current:
            current = self._create_operation(mission_id, operation, marker_inputs, key, operation_id)
        if current["request_sha256"] != _sha(canonical_json(marker_inputs).encode("utf-8")):
            return {"status": "DENIED", "reason": "IDEMPOTENCY_KEY_REQUEST_CONFLICT"}
        if current["state"] in {"PREPARED", "SAFE_RETRY_READY"}:
            current = self._send_once(current)
        elif current["state"] in ACTIVE_STATES:
            current = self._reconcile(current)
        if current["state"] == "REMOTE_SUCCEEDED":
            return {
                "status": "PASS", "operation_id": operation_id,
                "remote_run_id": current["remote_run_id"],
                "result_state_hash": _sha((current["remote_run_json"] or "").encode("utf-8")),
            }
        if current["state"] in {"REMOTE_FAILED", "REMOTE_REJECTED"}:
            return {"status": "FAIL", "operation_id": operation_id, "reason": current.get("last_error_json")}
        if current["state"] == "MANUAL_RECONCILIATION_REQUIRED":
            return {"status": "HOLD", "operation_id": operation_id, "reason": current.get("last_error_json")}
        return {
            "status": "WAITING", "operation_id": operation_id,
            "operation_state": current["state"], "retry_after_utc": current.get("retry_after_utc"),
        }

    def _resume_waiting_mission(self, mission_id: str) -> dict[str, Any] | None:
        op = self.operation_for_mission(mission_id)
        if not op:
            return {"status": "HOLD", "reason": "WAITING_MISSION_HAS_NO_GITHUB_OPERATION"}
        if op["state"] in ACTIVE_STATES:
            op = self._reconcile(op)
        row = self.queue.get(mission_id)
        if op["state"] == "REMOTE_SUCCEEDED":
            if row["state"] == "WAITING_FOR_EVENT":
                self.queue.transition(
                    mission_id, "WAITING_FOR_EVENT", "READY",
                    event_type="GITHUB_REMOTE_SUCCESS_RECONCILED",
                    payload={"operation_id": op["operation_id"], "remote_run_id": op["remote_run_id"]},
                )
            return None
        if op["state"] in {"REMOTE_FAILED", "REMOTE_REJECTED", "MANUAL_RECONCILIATION_REQUIRED"}:
            self._queue_failed(mission_id, op["state"])
            return {"status": "FAILED" if op["state"] != "MANUAL_RECONCILIATION_REQUIRED" else "HOLD",
                    "operation_state": op["state"], "operation_id": op["operation_id"]}
        if op["state"] == "SAFE_RETRY_READY":
            if row["state"] == "WAITING_FOR_EVENT":
                self.queue.transition(
                    mission_id, "WAITING_FOR_EVENT", "READY",
                    event_type="GITHUB_RATE_LIMIT_WINDOW_ELAPSED",
                    payload={"operation_id": op["operation_id"], "retry_after_utc": op["retry_after_utc"]},
                )
            return None
        return {
            "status": "WAITING_FOR_EVENT", "operation_id": op["operation_id"],
            "operation_state": op["state"], "retry_after_utc": op.get("retry_after_utc"),
        }

    def execute_coordinated_mission(
        self,
        task_raw: dict[str, Any],
        actions: list[ActionSpec],
        snapshot: Any,
        *,
        available_capabilities: set[str],
        admissible_effects: set[str],
        authorization_verifier: Callable[[dict[str, Any]], dict[str, Any]],
        github_scope_verifier: Callable[[dict[str, Any]], dict[str, Any]],
        github_operation: dict[str, Any],
        github_action_id: str,
        fallback_action_runner: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        maximum_steps: int = 32,
        planning_budget: int = 32,
    ) -> dict[str, Any]:
        task, issues = TaskContract.validate(task_raw)
        if issues or task is None:
            return {"status": "DENIED", "stage": "TASK_VALIDATION", "reasons": issues}
        mission_id = task.task_id
        try:
            self.queue.submit(task_raw)
        except Exception as exc:
            return {"status": "DENIED", "stage": "QUEUE_SUBMISSION", "reason": type(exc).__name__}
        queue_row = self.queue.get(mission_id)
        if queue_row["state"] in {"COMPLETED", "FAILED", "DENIED", "BLOCKED"}:
            return {"status": queue_row["state"], "mission_id": mission_id, "terminal": True}
        if queue_row["state"] == "WAITING_FOR_EVENT":
            resumed = self._resume_waiting_mission(mission_id)
            if resumed is not None:
                return resumed

        github_auth: dict[str, Any] = {}

        def combined_authorizer(raw_task: dict[str, Any]) -> dict[str, Any]:
            base = authorization_verifier(raw_task)
            if not isinstance(base, dict) or base.get("status") != "PASS" or base.get("task_id") != mission_id:
                return {"status": "DENIED", "task_id": mission_id, "reason": "BASE_AUTHORIZATION_NOT_VALID"}
            if raw_task.get("authorization_evidence_reference") != github_operation.get("authorization_ref"):
                return {"status": "DENIED", "task_id": mission_id, "reason": "AUTHORIZATION_REFERENCE_MISMATCH"}
            scope = github_scope_verifier({
                "task": raw_task, "operation": dict(github_operation),
                "base_authorization": base,
            })
            if not isinstance(scope, dict) or scope.get("status") != "PASS":
                return {"status": "DENIED", "task_id": mission_id, "reason": "GITHUB_SCOPE_NOT_AUTHORIZED"}
            github_auth.update(scope)
            return {"status": "PASS", "task_id": mission_id, "github_scope": scope}

        def integrated_action_runner(envelope: dict[str, Any]) -> dict[str, Any]:
            step = envelope.get("action", {})
            action_id = step.get("action_id")
            action_sha = _sha(canonical_json(step).encode("utf-8"))
            cached = self._get_action_result(mission_id, action_id, action_sha)
            if cached is not None:
                return cached
            self._queue_running(mission_id)
            if action_id == github_action_id:
                outcome = self._ensure_operation(mission_id, github_operation, github_auth)
                if outcome["status"] == "PASS":
                    result = {
                        "status": "PASS", "result_state_hash": outcome["result_state_hash"],
                        "operation_id": outcome["operation_id"], "remote_run_id": outcome["remote_run_id"],
                    }
                    self._save_action_result(mission_id, action_id, action_sha, result)
                    return result
                if outcome["status"] == "FAIL":
                    self._queue_failed(mission_id, str(outcome.get("reason")))
                    return outcome
                if outcome["status"] == "DENIED":
                    return outcome
                op_id = outcome["operation_id"]
                deadline = task_raw["execution_deadline"]
                self._queue_waiting(mission_id, op_id, deadline)
                return {"status": "WAITING", "operation_id": op_id, "reason": outcome["operation_state"]}
            if fallback_action_runner is None:
                return {"status": "HOLD", "reason": "NO_GOVERNED_FALLBACK_ACTION_RUNNER"}
            result = fallback_action_runner(envelope)
            if isinstance(result, dict) and result.get("status") == "PASS":
                self._save_action_result(mission_id, action_id, action_sha, result)
            return result

        coordinated = run_bounded_mission(
            task_raw, actions, snapshot,
            available_capabilities=available_capabilities,
            admissible_effects=admissible_effects,
            authorization_verifier=combined_authorizer,
            action_runner=integrated_action_runner,
            maximum_steps=maximum_steps,
            planning_budget=planning_budget,
        )
        final_queue = self.queue.get(mission_id)
        if final_queue["state"] == "WAITING_FOR_EVENT":
            return {
                "status": "WAITING_FOR_EVENT", "mission_id": mission_id,
                "coordinator": coordinated,
                "operation": self.operation_for_mission(mission_id),
                "completion_claim": False,
            }
        if final_queue["state"] == "FAILED":
            return {"status": "FAILED", "mission_id": mission_id, "coordinator": coordinated}
        if coordinated.get("status") == "COMPLETED" and final_queue["state"] == "RUNNING":
            self.queue.transition(
                mission_id, "RUNNING", "VALIDATING",
                event_type="CRFU_ACTION_PLAN_VALIDATING",
                payload={"coordinator_status": coordinated["status"]},
            )
            self.queue.transition(
                mission_id, "VALIDATING", "COMPLETED",
                event_type="CRFU_MISSION_COMPLETED",
                payload={"coordinator_status": coordinated["status"], "github_remote_verified": True},
            )
            return {
                "status": "COMPLETED", "mission_id": mission_id,
                "coordinator": coordinated,
                "operation": self.operation_for_mission(mission_id),
                "completion_claim": True,
            }
        if coordinated.get("status") == "DENIED":
            return {"status": "DENIED", "mission_id": mission_id, "coordinator": coordinated}
        if final_queue["state"] == "RUNNING":
            self.queue.transition(
                mission_id, "RUNNING", "BLOCKED",
                event_type="CRFU_MISSION_BLOCKED",
                payload={"coordinator_status": coordinated.get("status")},
            )
        return {"status": coordinated.get("status", "HOLD"), "mission_id": mission_id, "coordinator": coordinated}

    def run_worker_once(
        self,
        mission_resolver: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any]:
        """Recover remote effects, then resume pending CRFU missions in this process.

        mission_resolver must return trusted runtime adapters for the persisted task.
        It is called again after restart; credentials/authorization are not persisted.
        """
        if not callable(mission_resolver):
            return {"status": "HOLD", "reason": "TRUSTED_MISSION_RESOLVER_REQUIRED"}
        recovery = self.resume_pending()
        if recovery.get("status") != "PASS":
            return {"status": "HOLD", "reason": "RECOVERY_GATE_NOT_PASSED", "recovery": recovery}
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT mission_id,task_json,state FROM missions "
                "WHERE state IN ('RECEIVED','PREFLIGHT','READY','RUNNING','WAITING_FOR_EVENT') "
                "ORDER BY updated_at,mission_id"
            ).fetchall()
        results = []
        allowed = {
            "actions", "snapshot", "available_capabilities", "admissible_effects",
            "authorization_verifier", "github_scope_verifier", "github_operation",
            "github_action_id", "fallback_action_runner", "maximum_steps", "planning_budget",
        }
        for row in rows:
            task = json.loads(row["task_json"])
            try:
                adapters = mission_resolver(task)
                if not isinstance(adapters, dict) or set(adapters) - allowed:
                    results.append({"mission_id": row["mission_id"], "status": "HOLD",
                                    "reason": "MISSION_RESOLVER_OUTPUT_INVALID"})
                    continue
                required = allowed - {"fallback_action_runner", "maximum_steps", "planning_budget"}
                if not required.issubset(adapters):
                    results.append({"mission_id": row["mission_id"], "status": "HOLD",
                                    "reason": "MISSION_RESOLVER_ADAPTERS_INCOMPLETE"})
                    continue
                outcome = self.execute_coordinated_mission(task, **adapters)
                results.append({"mission_id": row["mission_id"], "status": outcome.get("status"),
                                "outcome": outcome})
            except Exception as exc:
                results.append({"mission_id": row["mission_id"], "status": "HOLD",
                                "reason": "MISSION_RESOLVER_OR_EXECUTION_EXCEPTION:" + type(exc).__name__})
        return {
            "status": "PASS" if all(x["status"] in {"COMPLETED", "WAITING_FOR_EVENT"} for x in results) else ("PASS" if not results else "HOLD"),
            "worker": "CUSTOSZV10_SINGLE_PROCESS",
            "missions_seen": len(rows),
            "results": results,
            "recovery": recovery,
        }

    def run_forever(
        self,
        mission_resolver: Callable[[dict[str, Any]], dict[str, Any]],
        stop_event: Any,
        *,
        poll_interval_seconds: float = 5.0,
    ) -> None:
        """Run the single CUSTOSZ lifecycle until stop_event is signalled."""
        if not callable(mission_resolver) or not hasattr(stop_event, "wait"):
            raise ValueError("TRUSTED_RESOLVER_AND_STOP_EVENT_REQUIRED")
        interval = max(1.0, min(float(poll_interval_seconds), 300.0))
        while not stop_event.is_set():
            self.run_worker_once(mission_resolver)
            stop_event.wait(interval)

    def resume_pending(self) -> dict[str, Any]:
        integrity = self.queue.verify_event_chain()
        journal = verify_journal(self.journal_path)
        if integrity.get("status") != "PASS" or journal.get("status") != "PASS":
            return {"status": "HOLD", "reason": "PERSISTENT_EVIDENCE_INTEGRITY_FAILURE",
                    "queue_journal": integrity, "evidence_journal": journal}
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT operation_id,mission_id,state FROM github_operations ORDER BY created_at"
            ).fetchall()
        results = []
        for row in rows:
            if row["state"] not in ACTIVE_STATES:
                continue
            operation = self._get_operation(row["operation_id"])
            state = self._reconcile(operation)
            mission = self.queue.get(row["mission_id"])
            if mission["state"] == "WAITING_FOR_EVENT":
                if state["state"] == "REMOTE_SUCCEEDED":
                    self.queue.transition(
                        row["mission_id"], "WAITING_FOR_EVENT", "READY",
                        event_type="GITHUB_REMOTE_SUCCESS_RECONCILED",
                        payload={"operation_id": row["operation_id"], "remote_run_id": state["remote_run_id"]},
                    )
                elif state["state"] == "SAFE_RETRY_READY":
                    self.queue.transition(
                        row["mission_id"], "WAITING_FOR_EVENT", "READY",
                        event_type="GITHUB_RATE_LIMIT_WINDOW_ELAPSED",
                        payload={"operation_id": row["operation_id"], "retry_after_utc": state["retry_after_utc"]},
                    )
                elif state["state"] in {"REMOTE_FAILED", "REMOTE_REJECTED", "MANUAL_RECONCILIATION_REQUIRED"}:
                    self._queue_failed(row["mission_id"], state["state"])
            results.append({
                "mission_id": row["mission_id"], "operation_id": row["operation_id"],
                "operation_state": state["state"], "remote_run_id": state["remote_run_id"],
            })
        return {
            "status": "PASS" if all(x["operation_state"] not in {"MANUAL_RECONCILIATION_REQUIRED"} for x in results) else "HOLD",
            "reconciled_operations": results,
            "queue_journal": integrity,
            "evidence_journal": journal,
        }
