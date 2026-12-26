"""CUSTOSZ V12 campaign control layer, additive over the certified V11 store."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from custoszv11.crfu.durable_store import DurableMissionStore, DurableStoreError

CONTRACT_SHA256 = "81752b5d837b69a0e50fbb1ec3a6c4f8701cbcad0cbfdb1ebd16ab1efddf06a5"
TRAINING_PROGRAM_SHA256 = "f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"
CONDITION_COUNT = 26
MAX_INTENSIVE_TASKS = 2
CASE_RE = re.compile(r"^MGL5-INF-(\d{4})$")
CONDITION_STATES = {
    "NOT_STARTED", "IN_PROGRESS", "BLOCKED", "FAILED",
    "AWAITING_VALIDATION", "PASS", "REOPENED",
}
TASK_STATES = {"QUEUED", "RUNNING", "PAUSED", "BLOCKED", "COMPLETE", "FAILED"}
RUN_TYPES = {"NORMAL", "NEGATIVE", "BOUNDARY"}
RESULT_STATES = {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE", "NOT_RUN"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _connect(store: DurableMissionStore) -> sqlite3.Connection:
    db = sqlite3.connect(str(store.path), timeout=30, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=30000")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    return db


CONDITION_TITLES = (
    "ESTABLECIMIENTO DEL CONTRATO Y RAMA AISLADA",
    "VERIFICACIÓN FORENSE DE FUENTES Y REFERENCIAS",
    "MATERIALIZACIÓN DEL PROGRAMA DE ACREDITACIÓN",
    "CONSTRUCCIÓN Y DEPURACIÓN DEL ENTORNO DE ENTRENAMIENTO",
    "EJECUCIÓN INDIVIDUAL DE LOS 1.000 CASOS",
    "DEMOSTRACIÓN MATERIAL DE QUINTO ORDEN",
    "DIAGNÓSTICO FORENSE, DEPURACIÓN Y REPARACIÓN DE FALLOS",
    "REEJECUCIÓN Y CIERRE DE LOS 1.000 CASOS",
    "VALIDACIÓN INDEPENDIENTE DEL METAGENTE",
    "CERTIFICACIÓN Y CONGELACIÓN DEL AGENTE",
    "INCORPORACIÓN DEL AGENTE CERTIFICADO AL NÚCLEO DE LOUKSNA",
    "CONGELACIÓN DE REFERENCIAS Y RECONSTRUCCIÓN DEL PRODUCTO",
    "PRESERVACIÓN Y DEPURACIÓN DE LA INTERFAZ GRÁFICA DIRECTIVA V3 0.3.0",
    "IDENTIDAD ÚNICA, ORQUESTACIÓN, CONVERSACIÓN Y SESIONES CONCURRENTES",
    "TOKENIZADOR Y ADMINISTRADOR DE CONTEXTO",
    "GITHUB APP Y API REST/GRAPHQL",
    "GIT DATABASE API Y MOTOR GIT",
    "WEBHOOKS, ACTIONS Y PUENTE LOCAL-REMOTO",
    "RAZONAMIENTO REMOTO Y PRESUPUESTO LOCAL",
    "VOZ, STT, TTS Y VOICE ROUTER",
    "MEMORIA PERSISTENTE, ADJUNTOS, COLA DE TRABAJOS Y CONTINUIDAD",
    "PLANIFICACIÓN, APROBACIÓN DEL USUARIO, AUTONOMÍA, DETENCIÓN Y ORQUESTACIÓN CONVERSACIONAL",
    "SEGURIDAD, AUTORREPARACIÓN, DEPURACIÓN Y NO REGRESIÓN",
    "AUDITORÍA INTEGRAL, DEPURACIÓN FINAL Y PRUEBAS FUNCIONALES CORTAS",
    "CONSTRUCCIÓN DE LOS DOS INSTALADORES DESDE UN PAYLOAD CANÓNICO",
    "VALIDACIÓN INDEPENDIENTE, PRUEBAS FINALES, CERTIFICACIÓN Y ENTREGA",
)

REQUIRED_EVIDENCE = {
    1: ("mission_manifest", "isolated_branch", "approved_plan", "checkpoint"),
    2: ("source_inventory", "source_hashes", "reference_verification", "checkpoint"),
    3: ("training_manifest", "id_census", "source_hashes", "checkpoint"),
    4: ("environment_lock", "preflight", "reproducibility_report", "checkpoint"),
    5: ("case_population_manifest", "case_dossiers", "case_controls", "case_oracles", "execution_evidence", "independent_validation", "checkpoint"),
    6: ("m0_m1_m2_experiments", "ablation", "transfer_test", "independent_validation", "checkpoint"),
    7: ("defect_register", "root_cause", "repair_diff", "rerun", "regression", "independent_validation", "checkpoint"),
    8: ("case_population_manifest", "case_dossiers", "regression", "independent_validation", "checkpoint"),
    9: ("independent_validation", "sample_reproduction", "checkpoint"),
    10: ("agent_manifest", "frozen_hashes", "certification", "checkpoint"),
    11: ("integration_report", "runtime_tests", "identity_check", "checkpoint"),
    12: ("reference_manifest", "worktree_audit", "provenance", "checkpoint"),
    13: ("gui_reference_diff", "gui_functional_tests", "checkpoint"),
    14: ("session_tests", "two_task_concurrency", "isolation_tests", "checkpoint"),
    15: ("tokenizer_compatibility", "context_limit_tests", "no_truncation_evidence", "checkpoint"),
    16: ("github_app_auth", "rest_tests", "graphql_tests", "permission_tests", "checkpoint"),
    17: ("git_object_tests", "ref_update_tests", "concurrency_tests", "checkpoint"),
    18: ("webhook_signature_tests", "workflow_recovery", "artifact_recovery", "checkpoint"),
    19: ("remote_inference_tests", "resource_measurements", "checkpoint"),
    20: ("stt_tests", "tts_tests", "voice_router_tests", "voice_continuity", "checkpoint"),
    21: ("memory_tests", "attachment_tests", "persistent_queue_tests", "recovery_tests", "checkpoint"),
    22: ("plan_approval_tests", "stop_resume_tests", "authorization_log", "checkpoint"),
    23: ("security_tests", "repair_safety", "non_regression", "rollback", "checkpoint"),
    24: ("system_inventory", "smoke_tests", "defect_closure", "checkpoint"),
    25: ("deb_artifact", "sh_artifact", "payload_parity", "reproducible_build", "checkpoint"),
    26: ("independent_installer_tests", "g23", "g24", "release_manifest", "checkpoint"),
}


def _initialize(store: DurableMissionStore) -> None:
    with closing(_connect(store)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS v12_campaigns(
          campaign_id TEXT PRIMARY KEY, mission_id TEXT NOT NULL UNIQUE,
          contract_sha256 TEXT NOT NULL, program_sha256 TEXT NOT NULL,
          status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS v12_conditions(
          campaign_id TEXT NOT NULL REFERENCES v12_campaigns(campaign_id),
          condition_no INTEGER NOT NULL CHECK(condition_no BETWEEN 1 AND 26),
          condition_id TEXT NOT NULL, title TEXT NOT NULL, state TEXT NOT NULL,
          result_json TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL,
          PRIMARY KEY(campaign_id, condition_no), UNIQUE(campaign_id, condition_id)
        );
        CREATE TABLE IF NOT EXISTS v12_events(
          event_id INTEGER PRIMARY KEY AUTOINCREMENT, campaign_id TEXT NOT NULL,
          condition_id TEXT, event_type TEXT NOT NULL, payload_json TEXT NOT NULL,
          previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS v12_evidence(
          evidence_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, condition_id TEXT NOT NULL,
          evidence_type TEXT NOT NULL, artifact_path TEXT NOT NULL, artifact_sha256 TEXT NOT NULL,
          producer_id TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS v12_evidence_lookup
          ON v12_evidence(campaign_id, condition_id, evidence_type);
        CREATE TABLE IF NOT EXISTS v12_validations(
          validation_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, condition_id TEXT NOT NULL,
          evaluator_id TEXT NOT NULL, executor_id TEXT NOT NULL, verdict TEXT NOT NULL,
          evidence_sha256 TEXT NOT NULL, evaluator_sha256 TEXT NOT NULL,
          process_id INTEGER NOT NULL, report_json TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS v12_attempts(
          attempt_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, condition_id TEXT NOT NULL,
          case_id TEXT NOT NULL, run_type TEXT NOT NULL, repetition INTEGER NOT NULL,
          clean_state INTEGER NOT NULL, result TEXT NOT NULL, run_id TEXT NOT NULL,
          fixture_sha256 TEXT NOT NULL, evidence_sha256 TEXT NOT NULL,
          executor_id TEXT NOT NULL, oracle_id TEXT NOT NULL, oracle_verdict TEXT NOT NULL, created_at TEXT NOT NULL,
          UNIQUE(campaign_id, case_id, run_type, repetition, attempt_id), UNIQUE(campaign_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS v12_attempt_case
          ON v12_attempts(campaign_id, case_id, run_type, repetition);
        CREATE TABLE IF NOT EXISTS v12_tasks(
          task_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
          campaign_id TEXT NOT NULL, plan_sha256 TEXT NOT NULL, payload_json TEXT NOT NULL,
          state TEXT NOT NULL, owner_id TEXT, fencing_token INTEGER NOT NULL DEFAULT 0,
          lease_until TEXT, slot INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS v12_defects(
          defect_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, condition_id TEXT NOT NULL,
          case_id TEXT, status TEXT NOT NULL, severity TEXT NOT NULL,
          root_cause TEXT NOT NULL, original_evidence_sha256 TEXT NOT NULL,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS v12_repairs(
          repair_id TEXT PRIMARY KEY, defect_id TEXT NOT NULL REFERENCES v12_defects(defect_id),
          diff_sha256 TEXT NOT NULL, commit_sha TEXT NOT NULL, rerun_sha256 TEXT NOT NULL,
          regression_sha256 TEXT NOT NULL, independent_verdict TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS v12_checkpoints(
          checkpoint_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, condition_id TEXT NOT NULL,
          schema_version INTEGER NOT NULL, sequence INTEGER NOT NULL, payload_json TEXT NOT NULL,
          payload_sha256 TEXT NOT NULL, created_at TEXT NOT NULL,
          UNIQUE(campaign_id, condition_id, sequence)
        );
        CREATE TABLE IF NOT EXISTS v12_schema_version(
          version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL
        );
        INSERT OR IGNORE INTO v12_schema_version(version, applied_at) VALUES(1, '2026-12-26T00:00:00Z');
        """)


class ConditionRegistry:
    """Immutable C01-C26 catalogue pinned to the two normative source digests."""

    def __init__(self, contract_sha256: str = CONTRACT_SHA256,
                 program_sha256: str = TRAINING_PROGRAM_SHA256):
        if contract_sha256 != CONTRACT_SHA256 or program_sha256 != TRAINING_PROGRAM_SHA256:
            raise ValueError("NORMATIVE_SOURCE_DIGEST_MISMATCH")
        self.contract_sha256 = contract_sha256
        self.program_sha256 = program_sha256

    def get(self, condition_id: str) -> dict[str, Any]:
        if not re.fullmatch(r"C(?:0[1-9]|1[0-9]|2[0-6])", condition_id):
            raise KeyError("UNKNOWN_CONDITION")
        number = int(condition_id[1:])
        return {
            "condition_id": condition_id,
            "condition_no": number,
            "title": CONDITION_TITLES[number - 1],
            "dependencies": [] if number == 1 else [f"C{number - 1:02d}"],
            "required_evidence": list(REQUIRED_EVIDENCE[number]),
            "specialized_validator_required": True,
        }

    def all(self) -> list[dict[str, Any]]:
        return [self.get(f"C{i:02d}") for i in range(1, CONDITION_COUNT + 1)]


class CheckpointSchema:
    """Versioned semantic checkpoint; digest alone is never treated as completeness."""

    VERSION = 1
    REQUIRED = (
        "campaign_id", "condition_id", "task_id", "plan_id", "plan_version",
        "source_commit", "source_sha256", "execution_state", "last_result",
        "next_operation", "evidence_ids",
    )

    @classmethod
    def validate(cls, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("CHECKPOINT_OBJECT_REQUIRED")
        missing = [key for key in cls.REQUIRED if key not in payload]
        if missing:
            raise ValueError("CHECKPOINT_FIELDS_MISSING:" + ",".join(missing))
        if payload["condition_id"] not in {f"C{i:02d}" for i in range(1, 27)}:
            raise ValueError("CHECKPOINT_CONDITION_INVALID")
        if not isinstance(payload["evidence_ids"], list):
            raise ValueError("CHECKPOINT_EVIDENCE_IDS_MUST_BE_LIST")
        if not re.fullmatch(r"[0-9a-f]{40}", str(payload["source_commit"])):
            raise ValueError("CHECKPOINT_SOURCE_COMMIT_INVALID")
        if not re.fullmatch(r"[0-9a-f]{64}", str(payload["source_sha256"])):
            raise ValueError("CHECKPOINT_SOURCE_SHA_INVALID")
        return {"schema_version": cls.VERSION, **payload}

    @classmethod
    def encode(cls, payload: dict[str, Any]) -> tuple[str, str]:
        checked = cls.validate(payload)
        encoded = _canonical(checked)
        return encoded, _sha(encoded.encode("utf-8"))


class AcceptanceGate:
    """Fail-closed evidence gate. Domain-specific validators must be explicitly registered."""

    def __init__(self, store: DurableMissionStore,
                 validators: dict[str, Callable[[str, str], dict[str, Any]]] | None = None):
        self.store = store
        self.validators = validators or {}
        _initialize(store)

    def register_validator(self, condition_id: str,
                           validator: Callable[[str, str], dict[str, Any]]) -> None:
        ConditionRegistry().get(condition_id)
        if not callable(validator):
            raise TypeError("VALIDATOR_CALLABLE_REQUIRED")
        self.validators[condition_id] = validator

    def add_evidence(self, campaign_id: str, condition_id: str, evidence_type: str,
                     artifact_path: str | Path, producer_id: str) -> str:
        ConditionRegistry().get(condition_id)
        path = Path(artifact_path)
        if path.is_symlink() or not path.is_file():
            raise ValueError("EVIDENCE_ARTIFACT_MISSING_OR_UNSAFE")
        digest = _sha(path.read_bytes())
        evidence_id = str(uuid.uuid4())
        with closing(_connect(self.store)) as db:
            db.execute(
                "INSERT INTO v12_evidence VALUES(?,?,?,?,?,?,?,?)",
                (evidence_id, campaign_id, condition_id, evidence_type,
                 str(path.resolve()), digest, producer_id, _now()),
            )
        return evidence_id

    def record_validation(self, campaign_id: str, condition_id: str, evaluator_id: str,
                          executor_id: str, verdict: str, evidence_sha256: str,
                          evaluator_sha256: str, process_id: int, report: dict[str, Any]) -> str:
        if evaluator_id == executor_id:
            raise ValueError("EXECUTOR_CANNOT_VALIDATE_OWN_RESULT")
        if verdict not in {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}:
            raise ValueError("INVALID_VALIDATION_VERDICT")
        if process_id == os.getpid():
            raise ValueError("INDEPENDENT_VALIDATOR_MUST_USE_SEPARATE_PROCESS")
        if not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
            raise ValueError("VALIDATION_EVIDENCE_DIGEST_INVALID")
        if not re.fullmatch(r"[0-9a-f]{64}", evaluator_sha256):
            raise ValueError("EVALUATOR_DIGEST_INVALID")
        validation_id = str(uuid.uuid4())
        with closing(_connect(self.store)) as db:
            db.execute(
                "INSERT INTO v12_validations VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (validation_id, campaign_id, condition_id, evaluator_id, executor_id,
                 verdict, evidence_sha256, evaluator_sha256, process_id,
                 _canonical(report), _now()),
            )
        return validation_id

    def evaluate(self, campaign_id: str, condition_id: str) -> dict[str, Any]:
        spec = ConditionRegistry().get(condition_id)
        with closing(_connect(self.store)) as db:
            evidence = db.execute(
                "SELECT evidence_type,artifact_path,artifact_sha256 FROM v12_evidence "
                "WHERE campaign_id=? AND condition_id=?",
                (campaign_id, condition_id),
            ).fetchall()
            validations = db.execute(
                "SELECT verdict,evaluator_id,executor_id FROM v12_validations "
                "WHERE campaign_id=? AND condition_id=? ORDER BY created_at DESC",
                (campaign_id, condition_id),
            ).fetchall()
        present = set()
        corrupt = []
        for row in evidence:
            path = Path(row["artifact_path"])
            if not path.is_file() or path.is_symlink() or _sha(path.read_bytes()) != row["artifact_sha256"]:
                corrupt.append(row["artifact_path"])
            else:
                present.add(row["evidence_type"])
        missing = sorted(set(spec["required_evidence"]) - present)
        if missing:
            return {"verdict": "BLOCKED", "reason": "REQUIRED_EVIDENCE_MISSING", "missing": missing}
        if corrupt:
            return {"verdict": "BLOCKED", "reason": "EVIDENCE_DIGEST_MISMATCH", "corrupt": corrupt}
        if not validations or validations[0]["verdict"] != "PASS":
            return {"verdict": "AWAITING_VALIDATION", "reason": "INDEPENDENT_PASS_REQUIRED"}
        if condition_id not in self.validators:
            return {"verdict": "BLOCKED", "reason": "SPECIALIZED_ACCEPTANCE_VALIDATOR_NOT_REGISTERED"}
        result = self.validators[condition_id](campaign_id, condition_id)
        if not isinstance(result, dict) or result.get("verdict") != "PASS":
            return {"verdict": "BLOCKED", "reason": "SPECIALIZED_VALIDATOR_REJECTED", "detail": result}
        return {"verdict": "PASS", "evidence_count": len(evidence), "validation_count": len(validations)}


class AttemptRegistry:
    """Append-only per-case/per-attempt ledger with the training program's five-run contract."""

    def __init__(self, store: DurableMissionStore):
        self.store = store
        _initialize(store)

    def record(self, campaign_id: str, case_id: str, run_type: str, repetition: int,
               clean_state: bool, result: str, run_id: str, fixture_sha256: str,
               evidence_sha256: str, executor_id: str, oracle_id: str, oracle_verdict: str) -> str:
        match = CASE_RE.fullmatch(case_id)
        if not match or not 1 <= int(match.group(1)) <= 1000:
            raise ValueError("CASE_ID_OUTSIDE_INF_POPULATION")
        if run_type not in RUN_TYPES or result not in {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}:
            raise ValueError("ATTEMPT_STATE_INVALID")
        if run_type == "NORMAL" and repetition not in {1, 2, 3}:
            raise ValueError("NORMAL_REPETITION_MUST_BE_1_TO_3")
        if run_type != "NORMAL" and repetition != 1:
            raise ValueError("CONTROL_REPETITION_MUST_BE_ONE")
        if not clean_state:
            raise ValueError("EVERY_CASE_RUN_MUST_START_FROM_CLEAN_STATE")
        if not executor_id.strip() or not oracle_id.strip() or executor_id == oracle_id:
            raise ValueError("INDEPENDENT_ORACLE_ID_REQUIRED")
        for value in (fixture_sha256, evidence_sha256):
            if not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError("ATTEMPT_DIGEST_INVALID")
        if not run_id.strip() or not oracle_id.strip():
            raise ValueError("RUN_ID_AND_ORACLE_ID_REQUIRED")
        attempt_id = str(uuid.uuid4())
        with closing(_connect(self.store)) as db:
            db.execute(
                "INSERT INTO v12_attempts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (attempt_id, campaign_id, "C05", case_id, run_type, repetition,
                 int(clean_state), result, run_id, fixture_sha256, evidence_sha256,
                 executor_id, oracle_id, oracle_verdict, _now()),
            )
        return attempt_id

    def validate_case(self, campaign_id: str, case_id: str) -> dict[str, Any]:
        with closing(_connect(self.store)) as db:
            rows = db.execute(
                "SELECT run_type,repetition,clean_state,result,run_id,executor_id,oracle_id,oracle_verdict "
                "FROM v12_attempts WHERE campaign_id=? AND case_id=?",
                (campaign_id, case_id),
            ).fetchall()
        normal = [r for r in rows if r["run_type"] == "NORMAL"]
        negative = [r for r in rows if r["run_type"] == "NEGATIVE"]
        boundary = [r for r in rows if r["run_type"] == "BOUNDARY"]
        failures = []
        if sorted(r["repetition"] for r in normal) != [1, 2, 3]:
            failures.append("THREE_NORMAL_REPETITIONS_REQUIRED")
        if len(negative) != 1:
            failures.append("ONE_NEGATIVE_CONTROL_REQUIRED")
        if len(boundary) != 1:
            failures.append("ONE_BOUNDARY_CONTROL_REQUIRED")
        for row in rows:
            if row["result"] != "PASS" or row["oracle_verdict"] != "PASS":
                failures.append("ATTEMPT_OR_ORACLE_NOT_PASS")
            if row["executor_id"] == row["oracle_id"]:
                failures.append("ORACLE_NOT_INDEPENDENT_FROM_EXECUTOR")
            if not row["clean_state"]:
                failures.append("ATTEMPT_NOT_FROM_CLEAN_STATE")
            if not row["run_id"] or not row["oracle_id"]:
                failures.append("RUN_OR_ORACLE_ID_MISSING")
        if len({r["run_id"] for r in rows}) != len(rows):
            failures.append("RUN_ID_DUPLICATION")
        return {"verdict": "PASS" if not failures else "BLOCKED",
                "attempt_count": len(rows), "failures": sorted(set(failures))}

    def validate_population(self, campaign_id: str) -> dict[str, Any]:
        passed = 0
        missing = []
        failed = []
        for number in range(1, 1001):
            case_id = f"MGL5-INF-{number:04d}"
            result = self.validate_case(campaign_id, case_id)
            if result["verdict"] == "PASS":
                passed += 1
            else:
                missing.append(case_id)
                if result["attempt_count"]:
                    failed.append({"case_id": case_id, "failures": result["failures"]})
        return {"verdict": "PASS" if passed == 1000 else "BLOCKED",
                "expected": 1000, "passed": passed, "pending": 1000 - passed,
                "missing_case_ids": missing, "failed_cases": failed}


class FailureRegistry:
    """Defects and repairs are append-only; a repair cannot erase the original failure."""

    def __init__(self, store: DurableMissionStore):
        self.store = store
        _initialize(store)

    def register(self, campaign_id: str, condition_id: str, severity: str,
                 root_cause: str, original_evidence_sha256: str,
                 case_id: str | None = None) -> str:
        ConditionRegistry().get(condition_id)
        if severity not in {"CRITICAL", "HIGH", "MEDIUM", "LOW"}:
            raise ValueError("DEFECT_SEVERITY_INVALID")
        if not re.fullmatch(r"[0-9a-f]{64}", original_evidence_sha256):
            raise ValueError("ORIGINAL_FAILURE_EVIDENCE_DIGEST_REQUIRED")
        defect_id = str(uuid.uuid4())
        with closing(_connect(self.store)) as db:
            db.execute(
                "INSERT INTO v12_defects VALUES(?,?,?,?,?,?,?,?,?,?)",
                (defect_id, campaign_id, condition_id, case_id, "OPEN", severity,
                 root_cause, original_evidence_sha256, _now(), _now()),
            )
        return defect_id

    def record_repair(self, defect_id: str, diff_sha256: str, commit_sha: str,
                      rerun_sha256: str, regression_sha256: str,
                      independent_verdict: str) -> str:
        for value in (diff_sha256, rerun_sha256, regression_sha256):
            if not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError("REPAIR_EVIDENCE_DIGEST_INVALID")
        if not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
            raise ValueError("REPAIR_COMMIT_SHA_INVALID")
        if independent_verdict not in {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}:
            raise ValueError("REPAIR_VALIDATION_VERDICT_INVALID")
        repair_id = str(uuid.uuid4())
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            defect = db.execute("SELECT status FROM v12_defects WHERE defect_id=?", (defect_id,)).fetchone()
            if not defect:
                db.rollback()
                raise KeyError("DEFECT_NOT_FOUND")
            db.execute(
                "INSERT INTO v12_repairs VALUES(?,?,?,?,?,?,?,?)",
                (repair_id, defect_id, diff_sha256, commit_sha, rerun_sha256,
                 regression_sha256, independent_verdict, _now()),
            )
            if independent_verdict == "PASS":
                db.execute("UPDATE v12_defects SET status='REPAIRED',updated_at=? WHERE defect_id=?",
                           (_now(), defect_id))
            db.commit()
        return repair_id


class CampaignController:
    """C01-C26 ordered state machine; counter is derived from contiguous accepted PASS states."""

    def __init__(self, store: DurableMissionStore, gate: AcceptanceGate | None = None):
        self.store = store
        self.registry = ConditionRegistry()
        self.gate = gate or AcceptanceGate(store)
        _initialize(store)

    def create_campaign(self, campaign_id: str) -> dict[str, Any]:
        if not campaign_id.strip():
            raise ValueError("CAMPAIGN_ID_REQUIRED")
        payload = {"kind": "CUSTOSZV12_CAMPAIGN", "contract_sha256": CONTRACT_SHA256,
                   "training_program_sha256": TRAINING_PROGRAM_SHA256, "condition_count": 26}
        self.store.submit(campaign_id, payload)
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT campaign_id FROM v12_campaigns WHERE campaign_id=?",
                                  (campaign_id,)).fetchone()
            if existing:
                db.commit()
                return self.status(campaign_id)
            now = _now()
            db.execute("INSERT INTO v12_campaigns VALUES(?,?,?,?,?,?,?)",
                       (campaign_id, campaign_id, CONTRACT_SHA256, TRAINING_PROGRAM_SHA256,
                        "ACTIVE", now, now))
            for spec in self.registry.all():
                db.execute("INSERT INTO v12_conditions VALUES(?,?,?,?,?,?,?)",
                           (campaign_id, spec["condition_no"], spec["condition_id"],
                            spec["title"], "NOT_STARTED", "{}", now))
            self._event(db, campaign_id, None, "CAMPAIGN_CREATED", payload)
            db.commit()
        return self.status(campaign_id)

    def _event(self, db: sqlite3.Connection, campaign_id: str, condition_id: str | None,
               event_type: str, payload: dict[str, Any]) -> None:
        prev = db.execute("SELECT event_hash FROM v12_events WHERE campaign_id=? "
                          "ORDER BY event_id DESC LIMIT 1", (campaign_id,)).fetchone()
        previous_hash = prev["event_hash"] if prev else "0" * 64
        material = {"campaign_id": campaign_id, "condition_id": condition_id,
                    "event_type": event_type, "payload": payload,
                    "previous_hash": previous_hash}
        digest = _sha(_canonical(material).encode("utf-8"))
        db.execute("INSERT INTO v12_events(campaign_id,condition_id,event_type,payload_json,"
                   "previous_hash,event_hash,created_at) VALUES(?,?,?,?,?,?,?)",
                   (campaign_id, condition_id, event_type, _canonical(payload),
                    previous_hash, digest, _now()))

    def status(self, campaign_id: str) -> dict[str, Any]:
        with closing(_connect(self.store)) as db:
            campaign = db.execute("SELECT * FROM v12_campaigns WHERE campaign_id=?",
                                   (campaign_id,)).fetchone()
            if not campaign:
                raise KeyError("CAMPAIGN_NOT_FOUND")
            rows = db.execute("SELECT condition_id,title,state FROM v12_conditions "
                              "WHERE campaign_id=? ORDER BY condition_no", (campaign_id,)).fetchall()
        counter = 0
        for row in rows:
            if row["state"] != "PASS":
                break
            counter += 1
        return {"campaign_id": campaign_id, "status": campaign["status"],
                "condition_counter": f"{counter}/26",
                "conditions": [dict(r) for r in rows]}

    def transition(self, campaign_id: str, condition_id: str, new_state: str,
                   reason: str = "") -> dict[str, Any]:
        if new_state not in CONDITION_STATES:
            raise ValueError("CONDITION_STATE_INVALID")
        spec = self.registry.get(condition_id)
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",
                             (campaign_id, condition_id)).fetchone()
            if not row:
                db.rollback()
                raise KeyError("CAMPAIGN_OR_CONDITION_NOT_FOUND")
            old = row["state"]
            if new_state == "PASS":
                if spec["condition_no"] > 1:
                    prior = db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? "
                                       "AND condition_no=?", (campaign_id, spec["condition_no"] - 1)).fetchone()
                    if not prior or prior["state"] != "PASS":
                        db.rollback()
                        raise DurableStoreError("SEQUENTIAL_DEPENDENCY_NOT_PASSED")
                gate_result = self.gate.evaluate(campaign_id, condition_id)
                if gate_result["verdict"] != "PASS":
                    db.rollback()
                    raise DurableStoreError("ACCEPTANCE_GATE_DENIED:" + gate_result["reason"])
            allowed = {
                "NOT_STARTED": {"IN_PROGRESS", "BLOCKED"},
                "IN_PROGRESS": {"BLOCKED", "FAILED", "AWAITING_VALIDATION"},
                "BLOCKED": {"IN_PROGRESS", "FAILED"},
                "FAILED": {"IN_PROGRESS", "BLOCKED"},
                "AWAITING_VALIDATION": {"IN_PROGRESS", "BLOCKED", "FAILED", "PASS"},
                "PASS": set(),
                "REOPENED": {"IN_PROGRESS", "BLOCKED"},
            }
            if new_state not in allowed[old]:
                db.rollback()
                raise DurableStoreError(f"ILLEGAL_CONDITION_TRANSITION:{old}->{new_state}")
            db.execute("UPDATE v12_conditions SET state=?,result_json=?,updated_at=? "
                       "WHERE campaign_id=? AND condition_id=?",
                       (new_state, _canonical({"reason": reason}), _now(), campaign_id, condition_id))
            self._event(db, campaign_id, condition_id, "CONDITION_TRANSITION",
                        {"from": old, "to": new_state, "reason": reason})
            db.commit()
        return self.status(campaign_id)

    def reopen_condition(self, campaign_id: str, condition_id: str,
                         regression_evidence_id: str, reason: str) -> dict[str, Any]:
        if not regression_evidence_id or not reason:
            raise ValueError("REGRESSION_EVIDENCE_AND_REASON_REQUIRED")
        number = self.registry.get(condition_id)["condition_no"]
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",
                             (campaign_id, condition_id)).fetchone()
            if not row or row["state"] != "PASS":
                db.rollback()
                raise DurableStoreError("ONLY_PASSED_CONDITION_CAN_BE_REOPENED")
            db.execute("UPDATE v12_conditions SET state=CASE "
                       "WHEN condition_no=? OR state='PASS' THEN 'REOPENED' "
                       "WHEN state IN ('IN_PROGRESS','AWAITING_VALIDATION') THEN 'BLOCKED' "
                       "ELSE state END,updated_at=? "
                       "WHERE campaign_id=? AND condition_no>=?",
                       (number, _now(), campaign_id, number))
            self._event(db, campaign_id, condition_id, "CONDITION_REOPENED",
                        {"regression_evidence_id": regression_evidence_id, "reason": reason,
                         "downstream_reopened_from": condition_id})
            db.commit()
        return self.status(campaign_id)

    def save_checkpoint(self, campaign_id: str, condition_id: str,
                        sequence: int, payload: dict[str, Any]) -> str:
        checked = CheckpointSchema.validate(payload)
        if checked["campaign_id"] != campaign_id or checked["condition_id"] != condition_id:
            raise ValueError("CHECKPOINT_SCOPE_MISMATCH")
        encoded, digest = CheckpointSchema.encode(checked)
        checkpoint_id = str(uuid.uuid4())
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT MAX(sequence) AS seq FROM v12_checkpoints "
                                  "WHERE campaign_id=? AND condition_id=?",
                                  (campaign_id, condition_id)).fetchone()["seq"]
            if previous is not None and sequence <= previous:
                db.rollback()
                raise DurableStoreError("CHECKPOINT_SEQUENCE_NOT_MONOTONIC")
            db.execute("INSERT INTO v12_checkpoints VALUES(?,?,?,?,?,?,?,?)",
                       (checkpoint_id, campaign_id, condition_id, CheckpointSchema.VERSION,
                        sequence, encoded, digest, _now()))
            self._event(db, campaign_id, condition_id, "SEMANTIC_CHECKPOINT_SAVED",
                        {"checkpoint_id": checkpoint_id, "sequence": sequence, "sha256": digest})
            db.commit()
        return checkpoint_id


class BoundedMissionScheduler:
    """Durable FIFO scheduler with two fenced intensive-task slots and no third active task."""

    def __init__(self, store: DurableMissionStore, max_active: int = MAX_INTENSIVE_TASKS):
        if max_active != MAX_INTENSIVE_TASKS:
            raise ValueError("CONTRACTUAL_INTENSIVE_TASK_LIMIT_IS_TWO")
        self.store = store
        self.max_active = max_active
        _initialize(store)

    def enqueue(self, task_id: str, campaign_id: str, idempotency_key: str,
                plan_sha256: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not all((task_id, campaign_id, idempotency_key)):
            raise ValueError("TASK_IDENTITIES_REQUIRED")
        if not re.fullmatch(r"[0-9a-f]{64}", plan_sha256):
            raise ValueError("APPROVED_PLAN_DIGEST_REQUIRED")
        self.store.submit(task_id, {"kind": "CUSTOSZV12_TASK", "campaign_id": campaign_id,
                                    "plan_sha256": plan_sha256, "payload": payload})
        now = _now()
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM v12_tasks WHERE idempotency_key=?",
                                  (idempotency_key,)).fetchone()
            if existing:
                if existing["task_id"] != task_id or existing["plan_sha256"] != plan_sha256:
                    db.rollback()
                    raise DurableStoreError("TASK_IDEMPOTENCY_CONFLICT")
                db.commit()
                return dict(existing)
            db.execute("INSERT INTO v12_tasks(task_id,idempotency_key,campaign_id,plan_sha256,"
                       "payload_json,state,created_at,updated_at) VALUES(?,?,?,?,?,'QUEUED',?,?)",
                       (task_id, idempotency_key, campaign_id, plan_sha256, _canonical(payload), now, now))
            db.commit()
        return {"task_id": task_id, "state": "QUEUED"}

    def claim(self, owner_id: str, lease_seconds: int = 60) -> dict[str, Any] | None:
        if not owner_id or lease_seconds < 5:
            raise ValueError("OWNER_AND_VALID_LEASE_REQUIRED")
        now_dt = datetime.now(timezone.utc)
        now = _now()
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE v12_tasks SET state='QUEUED',owner_id=NULL,lease_until=NULL,slot=NULL,"
                       "updated_at=? WHERE state='RUNNING' AND lease_until<=?", (now, now))
            active = db.execute("SELECT COUNT(*) AS n FROM v12_tasks WHERE state='RUNNING' "
                                "AND lease_until>?", (now,)).fetchone()["n"]
            if active >= self.max_active:
                db.commit()
                return None
            row = db.execute("SELECT task_id FROM v12_tasks WHERE state='QUEUED' "
                             "ORDER BY created_at,task_id LIMIT 1").fetchone()
            if not row:
                db.commit()
                return None
            slots = {r["slot"] for r in db.execute("SELECT slot FROM v12_tasks WHERE state='RUNNING'")}
            slot = next(x for x in (1, 2) if x not in slots)
            current = db.execute("SELECT fencing_token FROM v12_tasks WHERE task_id=?",
                                  (row["task_id"],)).fetchone()["fencing_token"]
            token = int(current) + 1
            until = (now_dt + timedelta(seconds=lease_seconds)).isoformat(timespec="microseconds").replace("+00:00", "Z")
            db.execute("UPDATE v12_tasks SET state='RUNNING',owner_id=?,fencing_token=?,lease_until=?,"
                       "slot=?,updated_at=? WHERE task_id=? AND state='QUEUED'",
                       (owner_id, token, until, slot, now, row["task_id"]))
            claimed = db.execute("SELECT * FROM v12_tasks WHERE task_id=?", (row["task_id"],)).fetchone()
            db.commit()
            return dict(claimed)

    def heartbeat(self, task_id: str, owner_id: str, fencing_token: int,
                  lease_seconds: int = 60) -> None:
        now_dt = datetime.now(timezone.utc)
        until = (now_dt + timedelta(seconds=lease_seconds)).isoformat(timespec="microseconds").replace("+00:00", "Z")
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT owner_id,fencing_token,lease_until,state FROM v12_tasks WHERE task_id=?",
                             (task_id,)).fetchone()
            if not row or row["state"] != "RUNNING" or row["owner_id"] != owner_id \
                    or row["fencing_token"] != fencing_token or row["lease_until"] <= _now():
                db.rollback()
                raise DurableStoreError("STALE_TASK_FENCE")
            db.execute("UPDATE v12_tasks SET lease_until=?,updated_at=? WHERE task_id=?",
                       (until, _now(), task_id))
            db.commit()

    def finish(self, task_id: str, owner_id: str, fencing_token: int,
               terminal_state: str = "COMPLETE") -> None:
        if terminal_state not in {"COMPLETE", "FAILED", "BLOCKED", "PAUSED"}:
            raise ValueError("TASK_TERMINAL_STATE_INVALID")
        with closing(_connect(self.store)) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT owner_id,fencing_token,state,lease_until FROM v12_tasks WHERE task_id=?",
                             (task_id,)).fetchone()
            if not row or row["state"] != "RUNNING" or row["owner_id"] != owner_id \
                    or row["fencing_token"] != fencing_token or not row["lease_until"] or row["lease_until"] <= _now():
                db.rollback()
                raise DurableStoreError("STALE_TASK_FENCE")
            db.execute("UPDATE v12_tasks SET state=?,owner_id=NULL,lease_until=NULL,slot=NULL,updated_at=? "
                       "WHERE task_id=?", (terminal_state, _now(), task_id))
            db.commit()

    def assert_task_fence(self, task_id: str, owner_id: str, fencing_token: int) -> None:
        with closing(_connect(self.store)) as db:
            row = db.execute("SELECT owner_id,fencing_token,state,lease_until FROM v12_tasks WHERE task_id=?",
                             (task_id,)).fetchone()
        if not row or row["state"] != "RUNNING" or row["owner_id"] != owner_id \
                or row["fencing_token"] != fencing_token or not row["lease_until"] or row["lease_until"] <= _now():
            raise DurableStoreError("STALE_TASK_FENCE")

    def queue_status(self) -> dict[str, Any]:
        with closing(_connect(self.store)) as db:
            rows = db.execute("SELECT task_id,state,slot,owner_id,fencing_token,lease_until "
                              "FROM v12_tasks ORDER BY created_at,task_id").fetchall()
        active = [dict(r) for r in rows if r["state"] == "RUNNING"]
        return {"active_count": len(active), "limit": self.max_active,
                "active": active, "pending": [dict(r) for r in rows if r["state"] == "QUEUED"]}


class RecoverySupervisor:
    """Startup reconciliation. Ambiguous remote effects remain HOLD; never blind-redispatch."""

    def __init__(self, store: DurableMissionStore):
        self.store = store
        _initialize(store)

    def recover(self) -> dict[str, Any]:
        integrity = self.store.verify_integrity()
        if integrity.get("status") != "PASS":
            return {"status": "HOLD", "reason": "V11_STORE_INTEGRITY_FAILED", "integrity": integrity}
        with closing(_connect(self.store)) as db:
            missions = db.execute("SELECT mission_id,state FROM v11_missions "
                                  "WHERE state NOT IN ('COMPLETE','FAILED','CANCELLED')").fetchall()
            effects = db.execute("SELECT mission_id,idempotency_key,state,remote_id FROM v11_effects "
                                 "WHERE state IN ('PREPARED','AMBIGUOUS')").fetchall()
            tasks = db.execute("SELECT task_id,state,lease_until FROM v12_tasks "
                               "WHERE state IN ('QUEUED','RUNNING','PAUSED','BLOCKED')").fetchall()
        effect_map = {}
        for row in effects:
            effect_map.setdefault(row["mission_id"], []).append(dict(row))
        resumable = []
        hold = []
        for mission in missions:
            pending = effect_map.get(mission["mission_id"], [])
            item = {"mission_id": mission["mission_id"], "state": mission["state"],
                    "pending_effects": pending}
            if pending:
                item["recovery_state"] = "RECONCILE_REQUIRED"
                hold.append(item)
            else:
                item["recovery_state"] = "RESUME_ELIGIBLE"
                resumable.append(item)
        return {"status": "PASS", "integrity": integrity, "resumable": resumable,
                "reconcile_or_hold": hold, "tasks": [dict(r) for r in tasks]}


class IndependentValidationAdapter:
    """Runs a separately identified evaluator process over hash-bound evidence."""

    def __init__(self, evaluator_id: str, evaluator_sha256: str, evaluator_path: str | Path,
                 command: list[str], timeout_seconds: int = 120):
        if not evaluator_id or not re.fullmatch(r"[0-9a-f]{64}", evaluator_sha256):
            raise ValueError("PINNED_EVALUATOR_ID_AND_DIGEST_REQUIRED")
        if not command or not all(isinstance(x, str) for x in command):
            raise ValueError("EVALUATOR_COMMAND_REQUIRED")
        self.evaluator_path = Path(evaluator_path)
        if self.evaluator_path.is_symlink() or not self.evaluator_path.is_file() \
                or _sha(self.evaluator_path.read_bytes()) != evaluator_sha256:
            raise ValueError("EVALUATOR_BINARY_DIGEST_MISMATCH")
        self.evaluator_id = evaluator_id
        self.evaluator_sha256 = evaluator_sha256
        self.command = command
        self.timeout_seconds = timeout_seconds

    def validate(self, evidence_path: str | Path, executor_id: str) -> dict[str, Any]:
        path = Path(evidence_path)
        if path.is_symlink() or not path.is_file():
            raise ValueError("VALIDATION_EVIDENCE_MISSING_OR_UNSAFE")
        if executor_id == self.evaluator_id:
            raise ValueError("EXECUTOR_CANNOT_VALIDATE_OWN_RESULT")
        digest = _sha(path.read_bytes())
        process = subprocess.Popen(
            [*self.command, str(path), digest], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env={"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"},
        )
        try:
            stdout, stderr = process.communicate(timeout=self.timeout_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
            return {"verdict": "BLOCKED", "reason": "EVALUATOR_TIMEOUT", "process_id": process.pid}
        if process.returncode != 0:
            return {"verdict": "BLOCKED", "reason": "EVALUATOR_PROCESS_FAILED",
                    "exit_code": process.returncode, "process_id": process.pid, "stderr": stderr[-4000:]}
        try:
            report = json.loads(stdout)
        except json.JSONDecodeError:
            return {"verdict": "BLOCKED", "reason": "EVALUATOR_OUTPUT_NOT_JSON"}
        if report.get("evidence_sha256") != digest or report.get("evaluator_id") != self.evaluator_id:
            return {"verdict": "BLOCKED", "reason": "EVALUATOR_BINDING_MISMATCH"}
        if report.get("verdict") not in {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}:
            return {"verdict": "BLOCKED", "reason": "EVALUATOR_VERDICT_INVALID"}
        return {"verdict": report["verdict"], "evidence_sha256": digest,
                "evaluator_id": self.evaluator_id, "evaluator_sha256": self.evaluator_sha256,
                "process_id": process.pid, "report": report}

    def validate_and_record(self, gate: AcceptanceGate, campaign_id: str, condition_id: str,
                            evidence_path: str | Path, executor_id: str) -> dict[str, Any]:
        result = self.validate(evidence_path, executor_id)
        if result.get("verdict") not in {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}:
            return result
        validation_id = gate.record_validation(
            campaign_id, condition_id, self.evaluator_id, executor_id, result["verdict"],
            result["evidence_sha256"], self.evaluator_sha256, result["process_id"],
            result.get("report", result),
        )
        return {**result, "validation_id": validation_id}


class StartupService:
    """System-start hook that verifies and reconciles; it does not invent completion."""

    def __init__(self, store: DurableMissionStore):
        self.store = store
        self.recovery = RecoverySupervisor(store)
        self.scheduler = BoundedMissionScheduler(store)

    def start(self) -> dict[str, Any]:
        result = self.recovery.recover()
        if result["status"] != "PASS":
            return {"service_state": "HOLD", "recovery": result}
        return {"service_state": "READY", "recovery": result,
                "queue": self.scheduler.queue_status()}

    def stop(self) -> dict[str, Any]:
        return {"service_state": "STOPPED", "tasks_preserved": True,
                "note": "No task is cancelled by service stop; explicit task cancellation requires user authorization."}


def _unresolved_defects(store: DurableMissionStore, campaign_id: str) -> int:
    with closing(_connect(store)) as db:
        row = db.execute("SELECT COUNT(*) AS n FROM v12_defects WHERE campaign_id=? AND status!='REPAIRED'",
                         (campaign_id,)).fetchone()
    return int(row["n"])


def open_runtime(database_path: str | Path) -> dict[str, Any]:
    """Public constructor used by the V12 CLI and integration tests."""
    store = DurableMissionStore(database_path)
    _initialize(store)
    attempts = AttemptRegistry(store)
    failures = FailureRegistry(store)
    acceptance = AcceptanceGate(store)
    acceptance.register_validator("C05", lambda campaign_id, _cid: attempts.validate_population(campaign_id))
    acceptance.register_validator("C08", lambda campaign_id, _cid: attempts.validate_population(campaign_id))
    acceptance.register_validator("C07", lambda campaign_id, _cid: {
        "verdict": "PASS" if _unresolved_defects(store, campaign_id) == 0 else "BLOCKED",
        "unresolved_defects": _unresolved_defects(store, campaign_id),
    })
    return {
        "store": store,
        "campaigns": CampaignController(store, acceptance),
        "conditions": ConditionRegistry(),
        "attempts": attempts,
        "checkpoints": CheckpointSchema,
        "recovery": RecoverySupervisor(store),
        "scheduler": BoundedMissionScheduler(store),
        "failures": failures,
        "acceptance": acceptance,
        "independent_validation": IndependentValidationAdapter,
        "startup": StartupService(store),
    }
