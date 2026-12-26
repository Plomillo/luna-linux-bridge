"""Transactional V11 persistence, outbox, fencing leases and verified recovery.

This module is additive. It does not edit or replace the embedded V10/V9/V8 code.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _time(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
    return result.astimezone(timezone.utc)


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class DurableStoreError(RuntimeError):
    pass


class LeaseConflict(DurableStoreError):
    pass


class StaleFencingToken(DurableStoreError):
    pass


class IdempotencyConflict(DurableStoreError):
    pass


class DurableMissionStore:
    """One SQLite database owns state, hash-chained events, outbox and leases."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS v11_missions(
                    mission_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    state TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS v11_events(
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mission_id TEXT NOT NULL REFERENCES v11_missions(mission_id),
                    sequence INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    from_state TEXT,
                    to_state TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(mission_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS v11_outbox(
                    event_id INTEGER PRIMARY KEY REFERENCES v11_events(event_id),
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    delivered_at TEXT
                );
                CREATE TABLE IF NOT EXISTS v11_leases(
                    mission_id TEXT PRIMARY KEY REFERENCES v11_missions(mission_id),
                    owner_id TEXT NOT NULL,
                    fencing_token INTEGER NOT NULL,
                    lease_until TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS v11_checkpoints(
                    mission_id TEXT NOT NULL REFERENCES v11_missions(mission_id),
                    sequence INTEGER NOT NULL,
                    payload BLOB NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    event_id INTEGER NOT NULL REFERENCES v11_events(event_id),
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(mission_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS v11_effects(
                    idempotency_key TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL REFERENCES v11_missions(mission_id),
                    effect_id TEXT NOT NULL,
                    effect_sha256 TEXT NOT NULL,
                    state TEXT NOT NULL,
                    remote_id TEXT,
                    result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS v11_artifacts(
                    mission_id TEXT NOT NULL REFERENCES v11_missions(mission_id),
                    artifact_id TEXT NOT NULL,
                    source_uri TEXT NOT NULL,
                    artifact_sha256 TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    local_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(mission_id, artifact_id)
                );
                CREATE INDEX IF NOT EXISTS v11_events_mission_sequence
                    ON v11_events(mission_id, sequence);
                CREATE INDEX IF NOT EXISTS v11_outbox_pending
                    ON v11_outbox(status, event_id);
            """)

    def _assert_fence(self, db: sqlite3.Connection, mission_id: str,
                      owner_id: str, fencing_token: int) -> None:
        row = db.execute(
            "SELECT owner_id,fencing_token,lease_until FROM v11_leases WHERE mission_id=?",
            (mission_id,),
        ).fetchone()
        if not row or row["owner_id"] != owner_id or row["fencing_token"] != fencing_token:
            raise StaleFencingToken("FENCING_OWNER_OR_TOKEN_MISMATCH")
        if _time(row["lease_until"]) <= datetime.now(timezone.utc):
            raise StaleFencingToken("FENCING_LEASE_EXPIRED")

    def assert_fence(self, mission_id: str, owner_id: str, fencing_token: int) -> None:
        with closing(self._connect()) as db:
            self._assert_fence(db, mission_id, owner_id, fencing_token)

    def _insert_event(self, db: sqlite3.Connection, mission_id: str, event_type: str,
                      from_state: str | None, to_state: str, payload: dict[str, Any]) -> int:
        previous = db.execute(
            "SELECT sequence,event_hash FROM v11_events WHERE mission_id=? ORDER BY sequence DESC LIMIT 1",
            (mission_id,),
        ).fetchone()
        sequence = int(previous["sequence"]) + 1 if previous else 1
        previous_hash = previous["event_hash"] if previous else "0" * 64
        created = utc_now()
        material = {
            "mission_id": mission_id, "sequence": sequence, "event_type": event_type,
            "from_state": from_state, "to_state": to_state, "payload": payload,
            "previous_hash": previous_hash, "created_at": created,
        }
        event_hash = sha256(canonical(material).encode("utf-8"))
        cursor = db.execute(
            """INSERT INTO v11_events(
                mission_id,sequence,event_type,from_state,to_state,payload_json,
                previous_hash,event_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
            (mission_id, sequence, event_type, from_state, to_state,
             canonical(payload), previous_hash, event_hash, created),
        )
        event_id = int(cursor.lastrowid)
        outbox_payload = {**material, "event_id": event_id, "event_hash": event_hash}
        db.execute(
            "INSERT INTO v11_outbox(event_id,payload_json,status,attempts,created_at) VALUES(?,?,'PENDING',0,?)",
            (event_id, canonical(outbox_payload), created),
        )
        return event_id

    def submit(self, mission_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(mission_id, str) or not mission_id.strip() or not isinstance(payload, dict):
            raise ValueError("MISSION_ID_AND_OBJECT_PAYLOAD_REQUIRED")
        encoded = canonical(payload)
        now = utc_now()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT payload_json,state,version FROM v11_missions WHERE mission_id=?",
                (mission_id,),
            ).fetchone()
            if existing:
                if existing["payload_json"] != encoded:
                    raise IdempotencyConflict("MISSION_ID_REUSED_WITH_DIFFERENT_PAYLOAD")
                db.commit()
                return dict(existing)
            db.execute(
                "INSERT INTO v11_missions VALUES(?,?, 'RECEIVED',1,?,?)",
                (mission_id, encoded, now, now),
            )
            self._insert_event(db, mission_id, "MISSION_SUBMITTED", None, "RECEIVED",
                               {"payload_sha256": sha256(encoded.encode())})
            db.commit()
            return {"mission_id": mission_id, "state": "RECEIVED", "version": 1}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def get_mission(self, mission_id: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM v11_missions WHERE mission_id=?", (mission_id,)).fetchone()
        if not row:
            raise KeyError("MISSION_NOT_FOUND")
        result = dict(row)
        result["payload"] = json.loads(result.pop("payload_json"))
        return result

    def claim_lease(self, mission_id: str, owner_id: str, lease_seconds: int = 30) -> dict[str, Any] | None:
        if not owner_id or isinstance(lease_seconds, bool) or lease_seconds < 1:
            raise ValueError("LEASE_OWNER_AND_POSITIVE_DURATION_REQUIRED")
        now = datetime.now(timezone.utc)
        now_s = now.isoformat(timespec="microseconds").replace("+00:00", "Z")
        until = (now + timedelta(seconds=min(lease_seconds, 3600))).isoformat(timespec="microseconds").replace("+00:00", "Z")
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM v11_missions WHERE mission_id=?", (mission_id,)).fetchone():
                raise KeyError("MISSION_NOT_FOUND")
            row = db.execute("SELECT * FROM v11_leases WHERE mission_id=?", (mission_id,)).fetchone()
            if row and _time(row["lease_until"]) > now and row["owner_id"] != owner_id:
                db.rollback()
                return None
            if row and _time(row["lease_until"]) > now and row["owner_id"] == owner_id:
                token = int(row["fencing_token"])
            else:
                token = int(row["fencing_token"]) + 1 if row else 1
            db.execute(
                """INSERT INTO v11_leases(mission_id,owner_id,fencing_token,lease_until,updated_at)
                   VALUES(?,?,?,?,?) ON CONFLICT(mission_id) DO UPDATE SET
                   owner_id=excluded.owner_id,fencing_token=excluded.fencing_token,
                   lease_until=excluded.lease_until,updated_at=excluded.updated_at""",
                (mission_id, owner_id, token, until, now_s),
            )
            db.commit()
            return {"mission_id": mission_id, "owner_id": owner_id,
                    "fencing_token": token, "lease_until": until}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def renew_lease(self, mission_id: str, owner_id: str, fencing_token: int,
                    lease_seconds: int = 30) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        until = (now + timedelta(seconds=min(max(1, lease_seconds), 3600))).isoformat(timespec="microseconds").replace("+00:00", "Z")
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            db.execute("UPDATE v11_leases SET lease_until=?,updated_at=? WHERE mission_id=?",
                       (until, utc_now(), mission_id))
            db.commit()
            return {"mission_id": mission_id, "owner_id": owner_id,
                    "fencing_token": fencing_token, "lease_until": until}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def release_lease(self, mission_id: str, owner_id: str, fencing_token: int) -> bool:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            expired = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(timespec="microseconds").replace("+00:00", "Z")
            db.execute("UPDATE v11_leases SET lease_until=?,updated_at=? WHERE mission_id=?",
                       (expired, utc_now(), mission_id))
            db.commit()
            return True
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def transition(self, mission_id: str, expected_state: str, new_state: str,
                   event_type: str, payload: dict[str, Any], *,
                   owner_id: str, fencing_token: int) -> dict[str, Any]:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            row = db.execute("SELECT state,version FROM v11_missions WHERE mission_id=?",
                             (mission_id,)).fetchone()
            if not row:
                raise KeyError("MISSION_NOT_FOUND")
            if row["state"] != expected_state:
                raise DurableStoreError("MISSION_STATE_COMPARE_AND_SWAP_FAILED")
            version = int(row["version"]) + 1
            db.execute("UPDATE v11_missions SET state=?,version=?,updated_at=? WHERE mission_id=?",
                       (new_state, version, utc_now(), mission_id))
            self._insert_event(db, mission_id, event_type, expected_state, new_state, payload)
            db.commit()
            return {"mission_id": mission_id, "state": new_state, "version": version}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def save_checkpoint(self, mission_id: str, sequence: int, payload: bytes, *,
                        owner_id: str, fencing_token: int) -> dict[str, Any]:
        if isinstance(sequence, bool) or sequence < 1 or not isinstance(payload, bytes):
            raise ValueError("POSITIVE_SEQUENCE_AND_BYTES_REQUIRED")
        digest = sha256(payload)
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            row = db.execute("SELECT MAX(sequence) AS n FROM v11_checkpoints WHERE mission_id=?",
                             (mission_id,)).fetchone()
            if row["n"] is not None and sequence <= int(row["n"]):
                raise DurableStoreError("CHECKPOINT_SEQUENCE_MUST_INCREASE")
            event_id = self._insert_event(db, mission_id, "CHECKPOINT_COMMITTED",
                                          None, self.get_mission(mission_id)["state"],
                                          {"sequence": sequence, "sha256": digest, "size_bytes": len(payload)})
            db.execute("INSERT INTO v11_checkpoints VALUES(?,?,?,?,?,?)",
                       (mission_id, sequence, payload, digest, event_id, utc_now()))
            db.commit()
            return {"mission_id": mission_id, "sequence": sequence,
                    "sha256": digest, "size_bytes": len(payload)}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def latest_checkpoint(self, mission_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT sequence,payload,payload_sha256,created_at FROM v11_checkpoints WHERE mission_id=? ORDER BY sequence DESC LIMIT 1",
                (mission_id,),
            ).fetchone()
        if not row:
            return None
        payload = bytes(row["payload"])
        actual = sha256(payload)
        if actual != row["payload_sha256"]:
            raise DurableStoreError("CHECKPOINT_DIGEST_MISMATCH")
        return {"sequence": row["sequence"], "payload": payload,
                "sha256": actual, "created_at": row["created_at"]}

    def prepare_effect(self, mission_id: str, idempotency_key: str, effect_id: str,
                       payload: bytes, *, owner_id: str, fencing_token: int) -> dict[str, Any]:
        digest = sha256(payload)
        now = utc_now()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            old = db.execute("SELECT * FROM v11_effects WHERE idempotency_key=?",
                             (idempotency_key,)).fetchone()
            if old:
                if old["mission_id"] != mission_id or old["effect_id"] != effect_id or old["effect_sha256"] != digest:
                    raise IdempotencyConflict("IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_EFFECT")
                db.commit()
                return dict(old)
            db.execute("INSERT INTO v11_effects VALUES(?,?,?,?, 'PREPARED',NULL,NULL,?,?)",
                       (idempotency_key, mission_id, effect_id, digest, now, now))
            self._insert_event(db, mission_id, "EFFECT_PREPARED", None, "EFFECT_PENDING",
                               {"idempotency_key": idempotency_key, "effect_id": effect_id, "effect_sha256": digest})
            db.commit()
            return {"idempotency_key": idempotency_key, "mission_id": mission_id,
                    "effect_id": effect_id, "effect_sha256": digest, "state": "PREPARED"}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def adopt_effect(self, mission_id: str, idempotency_key: str, remote_id: str,
                     result: dict[str, Any], *, owner_id: str, fencing_token: int) -> dict[str, Any]:
        if not remote_id:
            raise ValueError("REMOTE_ID_REQUIRED")
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            row = db.execute("SELECT * FROM v11_effects WHERE idempotency_key=?",
                             (idempotency_key,)).fetchone()
            if not row or row["mission_id"] != mission_id:
                raise KeyError("PREPARED_EFFECT_NOT_FOUND")
            if row["state"] == "ACCEPTED":
                if row["remote_id"] != remote_id:
                    raise IdempotencyConflict("REMOTE_EFFECT_ID_CONFLICT")
                db.commit()
                return dict(row)
            if row["state"] != "PREPARED":
                raise DurableStoreError("EFFECT_NOT_ADOPTABLE")
            encoded = canonical(result)
            db.execute("UPDATE v11_effects SET state='ACCEPTED',remote_id=?,result_json=?,updated_at=? WHERE idempotency_key=?",
                       (remote_id, encoded, utc_now(), idempotency_key))
            self._insert_event(db, mission_id, "REMOTE_EFFECT_ADOPTED", "EFFECT_PENDING", "EFFECT_ACCEPTED",
                               {"idempotency_key": idempotency_key, "remote_id": remote_id,
                                "result_sha256": sha256(encoded.encode())})
            db.commit()
            return {"idempotency_key": idempotency_key, "remote_id": remote_id,
                    "state": "ACCEPTED", "result": result}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def record_v10_evidence(self, mission_id: str, evidence_event: dict[str, Any], *,
                            owner_id: str, fencing_token: int) -> int:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            rows = db.execute(
                "SELECT event_id,payload_json FROM v11_events WHERE mission_id=? AND event_type='V10_EVIDENCE' ORDER BY sequence",
                (mission_id,),
            ).fetchall()
            for existing in rows:
                old = json.loads(existing["payload_json"])
                if (old.get("operation_id") == evidence_event.get("operation_id")
                    and old.get("status") == evidence_event.get("status")
                    and old.get("output_hash_and_size") == evidence_event.get("output_hash_and_size")
                    and old.get("validation_result") == evidence_event.get("validation_result")):
                    db.commit()
                    return int(existing["event_id"])
            event_id = self._insert_event(
                db, mission_id, "V10_EVIDENCE", None,
                str(evidence_event.get("status", "EVIDENCE_RECORDED")), evidence_event,
            )
            db.commit()
            return event_id
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def list_v10_evidence(self, mission_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT payload_json FROM v11_events WHERE mission_id=? AND event_type='V10_EVIDENCE' ORDER BY sequence",
                (mission_id,),
            ).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def verify_integrity(self) -> dict[str, Any]:
        failures: list[str] = []
        with closing(self._connect()) as db:
            check = db.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                failures.append("SQLITE_INTEGRITY_CHECK_FAILED")
            missions = db.execute("SELECT mission_id FROM v11_missions ORDER BY mission_id").fetchall()
            event_count = 0
            for mission in missions:
                rows = db.execute("SELECT * FROM v11_events WHERE mission_id=? ORDER BY sequence",
                                  (mission["mission_id"],)).fetchall()
                previous = "0" * 64
                for expected, row in enumerate(rows, 1):
                    event_count += 1
                    material = {
                        "mission_id": row["mission_id"], "sequence": row["sequence"],
                        "event_type": row["event_type"], "from_state": row["from_state"],
                        "to_state": row["to_state"], "payload": json.loads(row["payload_json"]),
                        "previous_hash": row["previous_hash"], "created_at": row["created_at"],
                    }
                    if row["sequence"] != expected or row["previous_hash"] != previous:
                        failures.append("EVENT_SEQUENCE_OR_CHAIN_GAP:" + row["mission_id"])
                        break
                    if sha256(canonical(material).encode()) != row["event_hash"]:
                        failures.append("EVENT_HASH_MISMATCH:" + row["mission_id"])
                        break
                    outbox = db.execute("SELECT payload_json,status FROM v11_outbox WHERE event_id=?",
                                        (row["event_id"],)).fetchone()
                    expected_outbox = canonical({**material, "event_id": row["event_id"],
                                                  "event_hash": row["event_hash"]})
                    if not outbox or outbox["payload_json"] != expected_outbox:
                        failures.append("OUTBOX_EVENT_PAYLOAD_MISMATCH:" + str(row["event_id"]))
                        break
                    if outbox["status"] not in {"PENDING", "DELIVERED"}:
                        failures.append("OUTBOX_STATUS_INVALID:" + str(row["event_id"]))
                        break
                    previous = row["event_hash"]
            missing = db.execute(
                "SELECT COUNT(*) FROM v11_events e LEFT JOIN v11_outbox o ON o.event_id=e.event_id WHERE o.event_id IS NULL"
            ).fetchone()[0]
            if missing:
                failures.append("CONFIRMED_EVENT_MISSING_OUTBOX")
            checkpoints = db.execute("SELECT mission_id,sequence,payload,payload_sha256 FROM v11_checkpoints").fetchall()
            for row in checkpoints:
                if sha256(bytes(row["payload"])) != row["payload_sha256"]:
                    failures.append("CHECKPOINT_HASH_MISMATCH:" + row["mission_id"] + ":" + str(row["sequence"]))
        return {"status": "PASS" if not failures else "FAIL",
                "failures": failures, "event_count": event_count}

    def rebuild_projection(self, journal_path: str | Path) -> dict[str, Any]:
        """Rebuild projection atomically from SQLite; repeat calls cannot duplicate events."""
        target = Path(journal_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            rows = db.execute(
                """SELECT e.event_id,o.payload_json FROM v11_events e
                   JOIN v11_outbox o ON o.event_id=e.event_id ORDER BY e.event_id"""
            ).fetchall()
        body = b"".join((row["payload_json"] + "\n").encode("utf-8") for row in rows)
        fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, target)
            dir_fd = os.open(str(target.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""UPDATE v11_outbox SET
                           attempts=CASE WHEN status='PENDING' THEN attempts+1 ELSE attempts END,
                           status='DELIVERED',delivered_at=COALESCE(delivered_at,?)""",
                       (utc_now(),))
            db.commit()
        return {"status": "PASS", "events_projected": len(rows),
                "sha256": sha256(body), "path": str(target)}

    def recover(self, journal_path: str | Path | None = None) -> dict[str, Any]:
        integrity = self.verify_integrity()
        if integrity["status"] != "PASS":
            return {"status": "HOLD", "integrity": integrity}
        projection = self.rebuild_projection(journal_path) if journal_path else None
        return {"status": "PASS", "integrity": integrity, "projection": projection}

    def backup_to(self, destination: str | Path) -> dict[str, Any]:
        target = Path(destination)
        if target.exists():
            raise FileExistsError("BACKUP_DESTINATION_ALREADY_EXISTS")
        target.parent.mkdir(parents=True, exist_ok=True)
        source = self._connect()
        backup = sqlite3.connect(str(target))
        try:
            source.backup(backup)
            backup.execute("PRAGMA integrity_check")
            backup.commit()
        finally:
            backup.close()
            source.close()
        restored = DurableMissionStore(target)
        integrity = restored.verify_integrity()
        if integrity["status"] != "PASS":
            target.unlink(missing_ok=True)
            raise DurableStoreError("BACKUP_POSTVALIDATION_FAILED")
        return {"status": "PASS", "path": str(target),
                "size_bytes": target.stat().st_size, "integrity": integrity}

    @classmethod
    def restore_from(cls, source_path: str | Path, destination: str | Path) -> "DurableMissionStore":
        source_path, destination = Path(source_path), Path(destination)
        if not source_path.is_file() or destination.exists():
            raise FileNotFoundError("RESTORE_SOURCE_MISSING_OR_DESTINATION_EXISTS")
        destination.parent.mkdir(parents=True, exist_ok=True)
        src = sqlite3.connect(str(source_path))
        dst = sqlite3.connect(str(destination))
        try:
            src.backup(dst)
            result = dst.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise DurableStoreError("RESTORE_SQLITE_INTEGRITY_FAILED")
            dst.commit()
        finally:
            dst.close()
            src.close()
        restored = cls(destination)
        if restored.verify_integrity()["status"] != "PASS":
            destination.unlink(missing_ok=True)
            raise DurableStoreError("RESTORE_POSTVALIDATION_FAILED")
        return restored

    def recover_artifact(self, mission_id: str, artifact_id: str, source_uri: str,
                         data: bytes, expected_sha256: str, destination: str | Path, *,
                         owner_id: str, fencing_token: int) -> dict[str, Any]:
        if not artifact_id or not source_uri or not isinstance(data, bytes):
            raise ValueError("ARTIFACT_ID_SOURCE_AND_BYTES_REQUIRED")
        if len(expected_sha256) != 64 or any(c not in "0123456789abcdef" for c in expected_sha256):
            raise ValueError("ARTIFACT_SHA256_INVALID")
        verified = self.verify_artifact(data, expected_sha256)
        if verified["status"] != "PASS":
            raise DurableStoreError("REMOTE_ARTIFACT_DIGEST_MISMATCH")
        target = Path(destination).absolute()
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            raise DurableStoreError("ARTIFACT_DESTINATION_SYMLINK_FORBIDDEN")
        now = utc_now()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            old = db.execute(
                "SELECT * FROM v11_artifacts WHERE mission_id=? AND artifact_id=?",
                (mission_id, artifact_id),
            ).fetchone()
            if old:
                if (old["source_uri"] != source_uri or old["artifact_sha256"] != expected_sha256
                        or int(old["size_bytes"]) != len(data)):
                    raise IdempotencyConflict("ARTIFACT_ID_REUSED_WITH_DIFFERENT_CONTENT")
                if old["status"] == "RECOVERED":
                    existing = Path(old["local_path"])
                    if not existing.is_file() or existing.is_symlink() or sha256(existing.read_bytes()) != expected_sha256:
                        raise DurableStoreError("RECOVERED_ARTIFACT_MISSING_OR_TAMPERED")
                    db.commit()
                    return dict(old)
            else:
                db.execute(
                    "INSERT INTO v11_artifacts VALUES(?,?,?,?,?,?, 'PENDING',?,?)",
                    (mission_id, artifact_id, source_uri, expected_sha256, len(data),
                     str(target), now, now),
                )
                self._insert_event(
                    db, mission_id, "ARTIFACT_RECOVERY_PREPARED", None, "ARTIFACT_PENDING",
                    {"artifact_id": artifact_id, "source_uri": source_uri,
                     "sha256": expected_sha256, "size_bytes": len(data)},
                )
            db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

        if target.exists():
            if target.is_symlink() or not target.is_file() or sha256(target.read_bytes()) != expected_sha256:
                raise DurableStoreError("ARTIFACT_DESTINATION_CONFLICT")
        else:
            fd, temporary = tempfile.mkstemp(prefix="." + target.name + ".", dir=str(target.parent))
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, target)
                directory_fd = os.open(str(target.parent), os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)

        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._assert_fence(db, mission_id, owner_id, fencing_token)
            db.execute(
                """UPDATE v11_artifacts SET status='RECOVERED',local_path=?,updated_at=?
                   WHERE mission_id=? AND artifact_id=? AND artifact_sha256=? AND size_bytes=?""",
                (str(target), utc_now(), mission_id, artifact_id, expected_sha256, len(data)),
            )
            self._insert_event(
                db, mission_id, "ARTIFACT_RECOVERED", "ARTIFACT_PENDING", "ARTIFACT_VERIFIED",
                {"artifact_id": artifact_id, "sha256": expected_sha256,
                 "size_bytes": len(data), "local_path": str(target)},
            )
            db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()
        return self.get_artifact(mission_id, artifact_id)

    def get_artifact(self, mission_id: str, artifact_id: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM v11_artifacts WHERE mission_id=? AND artifact_id=?",
                (mission_id, artifact_id),
            ).fetchone()
        if not row:
            raise KeyError("ARTIFACT_NOT_FOUND")
        result = dict(row)
        if result["status"] == "RECOVERED":
            path = Path(result["local_path"])
            if not path.is_file() or path.is_symlink() or sha256(path.read_bytes()) != result["artifact_sha256"]:
                raise DurableStoreError("RECOVERED_ARTIFACT_MISSING_OR_TAMPERED")
        return result

    @staticmethod
    def verify_artifact(data: bytes, expected_sha256: str) -> dict[str, Any]:
        actual = sha256(data)
        return {"status": "PASS" if actual == expected_sha256 else "FAIL",
                "expected_sha256": expected_sha256, "actual_sha256": actual,
                "size_bytes": len(data)}
