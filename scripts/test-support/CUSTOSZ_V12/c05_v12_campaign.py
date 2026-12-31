#!/usr/bin/env python3
"""C05 campaign bootstrap and durable queue adapter for the certified CUSTOSZ V12 runtime."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import asdict, is_dataclass

REPO = pathlib.Path(os.environ.get(
    "CUSTOSZ_REPO_ROOT",
    "/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222"
))
S3 = REPO / "missions/training-alta-resolucion-20261123/s3"
REPORTS = S3 / "reports"
V12_PYZ = pathlib.Path(os.environ.get(
    "CUSTOSZV12_PYZ",
    "/home/diegoignacionorambuenamiranda/Luna R4/Ingeniería/CUSTOSZ/CUSTOSZV12.pyz"
))
DB_PATH = pathlib.Path(os.environ.get("CUSTOSZ_DB", "/var/lib/custosz/custoszv12.sqlite3"))
RECEIPT_DIR = pathlib.Path(os.environ.get("CUSTOSZ_RECEIPT_DIR", "/var/lib/custosz/receipts"))
PUBLIC_KEY_DIR = pathlib.Path(os.environ.get("CUSTOSZ_VALIDATOR_PUBLIC_DIR", "/etc/custosz-validator/public"))
OUTPUT_REPORT_DIR = pathlib.Path(os.environ.get("CUSTOSZ_REPORT_DIR", "/var/lib/custosz/reports"))
MISSION_ID = "LOUKSNA_METAGENTE_FIRST_20261123"
CAMPAIGN_ID = MISSION_ID
OWNER_ID = os.environ.get("CUSTOSZ_OWNER_ID", "custoszv12-worker@LOUKSNA")
LEASE_SECONDS = int(os.environ.get("CUSTOSZ_LEASE_SECONDS", "120"))
AUTHORIZATION_REF = "EXPLICIT_CHAT_AUTHORIZATION_2026-12-27"
PENDING_FILE = REPORTS / "C05_PENDING_INDIVIDUAL_CASE_IDS_20261222_V4.json"
PASS_INDEX_FILE = REPORTS / "C05_VERIFIED_PASS_INDEX_649_20261226_V2.jsonl"
IMPORT_INDEX_FILE = REPORTS / "C05_V12_IMPORT_INDEX_649_20261226_V3.jsonl"
PLAN_FILE = REPORTS / "C05_EXECUTABLE_PLANS_V12_BOOTSTRAP_20261227_V16.jsonl"
IMPORT_PREFLIGHT_FILE = REPORTS / "C05_V12_HISTORICAL_IMPORT_PREFLIGHT_20261226_V2.json"
POPULATION_RECONCILIATION_FILE = REPORTS / "C05_POPULATION_RECONCILIATION_20261226_V2.json"
PLAN_COVERAGE_FILE = REPORTS / "C05_PLAN_COVERAGE_351_V16_20261227.json"
SOURCE_PLAN_FILE = REPORTS / "C05_SOURCE_BOUND_PLANS_351_V12_20261226.jsonl"
ADAPTER_REGISTRY_FILE = S3 / "runtime/custoszv12/condition_adapters.json"
EXECUTOR_HELPER = pathlib.Path("/usr/local/libexec/custoszv12-c05-runner")
REPAIR_REPORT_FILE = REPORTS / "C05_0266_TOPOLOGY_REPAIR_VALIDATION_20261226.json"
EXPECTED_V12_SHA256 = "21391d4c46ee419b43b9c6238342d150ffc0712d353d353870fed23b2f1c77d9"
EXPECTED_CONTRACT_SHA256 = "81752b5d837b69a0e50fbb1ec3a6c4f8701cbcad0cbfdb1ebd16ab1efddf06a5"
EXPECTED_CURRENT_PROGRAM_SHA256 = "c2416b992791749020acb7bf8bee64aac2a94b7f3773c70902b50f1fccc64626"
EXPECTED_PENDING_COUNT = 351
EXPECTED_PASS_COUNT = 649
EXPECTED_CASE_COUNT = 1000

# The 50 completed theological cases are MGL5-TEO-0001..0050 and are
# excluded by the INF-only pending manifest itself. Do not suppress INF IDs:
# INF-0802..0850 are 49 still-unexecuted D17 cases and must run individually.
NO_RERUN_CASE_IDS = {f"MGL5-TEO-{n:04d}" for n in range(1, 51)}

sys.path.insert(0, str(V12_PYZ))
sys.path.insert(0, str(S3 / "runtime"))
sys.path.insert(0, str(S3 / "runtime" / "custoszv12"))
sys.path.insert(0, str(S3 / "src"))
sys.path.insert(0, str(S3 / "scripts"))

from custoszv12.campaign_runtime import (  # noqa: E402
    AcceptanceGate,
    AttemptRegistry,
    BoundedMissionScheduler,
    CampaignController,
    ConditionRegistry,
    IndependentValidationAdapter,
    SCHEMA_VERSION,
)
from custoszv12.service import StartupService  # noqa: E402
from custoszv11.crfu.durable_store import DurableMissionStore  # noqa: E402
from c05_population_import import import_case, existing_case_attempts
from condition_adapters import validate_c05_case  # noqa: E402
from execute_c05_population import execute_plan, plan_errors, read_jsonl as read_plan_jsonl  # noqa: E402


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: pathlib.Path) -> str:
    return sha_bytes(path.read_bytes())


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def jsonable(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if hasattr(value, "__dict__"):
        return jsonable(value.__dict__)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def load_sources():
    if not V12_PYZ.is_file() or sha_file(V12_PYZ) != EXPECTED_V12_SHA256:
        raise RuntimeError("V12_ARTIFACT_HASH_MISMATCH")
    zf = zipfile.ZipFile(V12_PYZ)
    contract = zf.read("custoszv12/contracts/PROTODEFINITIVO.txt").decode()
    contract_sha = sha_bytes(contract.encode())
    if contract_sha != EXPECTED_CONTRACT_SHA256:
        raise RuntimeError("V12_CONTRACT_HASH_MISMATCH")
    program_path = REPO / "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    program = program_path.read_text()
    program_sha = sha_bytes(program.encode())
    if program_sha != EXPECTED_CURRENT_PROGRAM_SHA256:
        raise RuntimeError("TRAINING_PROGRAM_HASH_MISMATCH")
    adapters = {}
    if ADAPTER_REGISTRY_FILE.is_file():
        import importlib
        adapter_document = json.loads(ADAPTER_REGISTRY_FILE.read_text())
        if adapter_document.get("schema") != "custoszv12.condition-adapters.v1":
            raise RuntimeError("CONDITION_ADAPTER_REGISTRY_SCHEMA_INVALID")
        for item in adapter_document.get("adapters", []):
            cid = item.get("condition_id")
            if not isinstance(cid, str) or not re.fullmatch(r"C(?:0[1-9]|1[0-9]|2[0-6])", cid):
                raise RuntimeError("CONDITION_ADAPTER_ID_INVALID")
            required = ("executor_key", "validator_key", "executor_entrypoint", "validator_entrypoint", "implementation_sha256", "validator_sha256")
            if any(not isinstance(item.get(k), str) or not item[k] for k in required):
                raise RuntimeError("CONDITION_ADAPTER_IMPLEMENTATION_BINDING_INCOMPLETE:" + cid)
            for field in ("implementation_sha256", "validator_sha256"):
                if not re.fullmatch(r"[0-9a-f]{64}", item[field]):
                    raise RuntimeError("CONDITION_ADAPTER_IMPLEMENTATION_HASH_INVALID:" + cid)
            resolved_entrypoints = {}
            for role, field, digest_field in (
                ("executor", "executor_entrypoint", "implementation_sha256"),
                ("validator", "validator_entrypoint", "validator_sha256"),
            ):
                entrypoint = item[field]
                if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*:[a-zA-Z_][a-zA-Z0-9_]*", entrypoint):
                    raise RuntimeError("CONDITION_ADAPTER_ENTRYPOINT_INVALID:" + cid + ":" + role)
                module_name, function_name = entrypoint.split(":", 1)
                module = importlib.import_module(module_name)
                module_path = pathlib.Path(module.__file__).resolve()
                try:
                    module_path.relative_to((S3 / "runtime" / "custoszv12").resolve())
                except ValueError as exc:
                    raise RuntimeError("CONDITION_ADAPTER_MODULE_OUTSIDE_RUNTIME:" + cid + ":" + role) from exc
                if sha_file(module_path) != item[digest_field]:
                    raise RuntimeError("CONDITION_ADAPTER_IMPLEMENTATION_HASH_MISMATCH:" + cid + ":" + role)
                if not callable(getattr(module, function_name, None)):
                    raise RuntimeError("CONDITION_ADAPTER_FUNCTION_NOT_CALLABLE:" + cid + ":" + role)
                resolved_entrypoints[role] = entrypoint
            if resolved_entrypoints["executor"] == resolved_entrypoints["validator"]:
                raise RuntimeError("CONDITION_ADAPTER_EXECUTOR_VALIDATOR_FUNCTION_COLLISION:" + cid)
            if cid in adapters:
                raise RuntimeError("DUPLICATE_CONDITION_ADAPTER:" + cid)
            if item["executor_key"] == item["validator_key"]:
                raise RuntimeError("EXECUTOR_VALIDATOR_IDENTITY_COLLISION:" + cid)
            adapters[cid] = {"executor_key": item["executor_key"], "validator_key": item["validator_key"]}
    registry = ConditionRegistry.from_contract(
        contract,
        contract_sha,
        adapters=adapters,
        training_program_text=program,
        training_program_sha256=program_sha,
    )
    if len(registry.training_by_id) != EXPECTED_CASE_COUNT:
        raise RuntimeError("TRAINING_CASE_COUNT_MISMATCH")
    return zf, contract, contract_sha, program, program_sha, registry


def verify_receipt_signature(receipt: dict) -> bool:
    try:
        validator_id = receipt["validator_id"]
        public_key = PUBLIC_KEY_DIR / f"{validator_id}.pem"
        if not public_key.is_file():
            return False
        material = {k: v for k, v in receipt.items() if k not in ("receipt_sha256", "signature")}
        payload = canonical(material)
        if sha_bytes(payload) != receipt.get("receipt_sha256"):
            return False
        signature = base64.b64decode(receipt["signature"], validate=True)
        with tempfile.TemporaryDirectory(prefix="custoszv12-receipt-") as td:
            payload_path = pathlib.Path(td) / "payload.bin"
            signature_path = pathlib.Path(td) / "signature.bin"
            payload_path.write_bytes(payload)
            signature_path.write_bytes(signature)
            result = subprocess.run(
                [
                    "openssl", "pkeyutl", "-verify", "-pubin",
                    "-inkey", str(public_key), "-rawin",
                    "-in", str(payload_path), "-sigfile", str(signature_path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            return result.returncode == 0
    except Exception:
        return False


def read_jsonl(path: pathlib.Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def preflight() -> dict:
    _, _, contract_sha, program, program_sha, registry = load_sources()
    pending = json.load(open(PENDING_FILE))
    pass_rows = read_jsonl(PASS_INDEX_FILE)
    import_rows = read_jsonl(IMPORT_INDEX_FILE)
    plans = read_jsonl(PLAN_FILE)
    source_plans = read_jsonl(SOURCE_PLAN_FILE)
    import_check = json.load(open(IMPORT_PREFLIGHT_FILE))
    population_check = json.load(open(POPULATION_RECONCILIATION_FILE))
    coverage = json.load(open(PLAN_COVERAGE_FILE))
    repair = json.load(open(REPAIR_REPORT_FILE))
    pending_ids = {r["case_id"] for r in pending["records"]}
    pass_ids = {r["case_id"] for r in pass_rows}
    import_ids = {r["case_id"] for r in import_rows}
    plan_ids = {r["CASE_ID"] for r in plans}
    errors = []
    if len(pending_ids) != EXPECTED_PENDING_COUNT:
        errors.append("PENDING_COUNT_MISMATCH")
    if len(pass_ids) != EXPECTED_PASS_COUNT or len(import_ids) != EXPECTED_PASS_COUNT:
        errors.append("PASS_OR_IMPORT_INDEX_COUNT_MISMATCH")
    if pass_ids != import_ids:
        errors.append("PASS_IMPORT_INDEX_SET_MISMATCH")
    if pass_ids & pending_ids:
        errors.append("PASS_PENDING_OVERLAP")
    if len(pass_ids | pending_ids) != EXPECTED_CASE_COUNT:
        errors.append("POPULATION_UNION_MISMATCH")
    if import_check.get("status") != "PASS_IMPORT_PREFLIGHT" or import_check.get("integrity_error_count") != 0:
        errors.append("HISTORICAL_IMPORT_PREFLIGHT_NOT_PASS")
    if population_check.get("pass_pending_overlap") or population_check.get("population_union_count") != EXPECTED_CASE_COUNT:
        errors.append("POPULATION_RECONCILIATION_NOT_PASS")
    source_plan_ids = {r.get("case_id") for r in source_plans}
    if (len(source_plan_ids) != EXPECTED_PENDING_COUNT or source_plan_ids != pending_ids
            or coverage.get("source_bound_individual_workplans") != EXPECTED_PENDING_COUNT
            or coverage.get("source_bound_workplans_missing") != 0
            or coverage.get("source_sections_hash_verified") != EXPECTED_PENDING_COUNT):
        errors.append("SOURCE_BOUND_WORKPLAN_INVENTORY_INVALID")
    typed_pending_ids = pending_ids & plan_ids
    untyped_pending_ids = pending_ids - plan_ids
    if (
        coverage.get("pending_with_typed_executable_plan") != len(typed_pending_ids)
        or coverage.get("pending_without_typed_executable_plan") != len(untyped_pending_ids)
        or coverage.get("typed_plan_file") != PLAN_FILE.name
        or coverage.get("typed_plan_file_sha256") != sha_file(PLAN_FILE)
        or coverage.get("source_plan_file_sha256") != sha_file(SOURCE_PLAN_FILE)
    ):
        errors.append("TYPED_EXECUTION_PLAN_COVERAGE_OR_PROVENANCE_MISMATCH")
    expected_conditions = {f"C{i:02d}" for i in range(1, 27)}
    registered_conditions = set(registry.adapters)
    missing_conditions = sorted(expected_conditions - registered_conditions)
    if missing_conditions:
        errors.append("CONDITION_EXECUTOR_VALIDATOR_ADAPTERS_MISSING:" + ",".join(missing_conditions))
    dispatch_callable = callable(globals().get("dispatch_one_c05_task"))
    dispatch_ready = dispatch_callable
    privileged_executor = pathlib.Path(os.environ.get("CUSTOSZ_C05_PRIVILEGED_EXECUTOR", "/usr/local/libexec/custoszv12-c05-executor"))
    privileged_executor_ready = privileged_executor.is_file() and os.access(privileged_executor, os.X_OK)
    c05_validator_cli = S3 / "runtime/custoszv12/c05_validator_cli.py"
    condition_validator_cli = S3 / "runtime/custoszv12/condition_validator_cli.py"
    validator_runtime_ready = c05_validator_cli.is_file() and condition_validator_cli.is_file()
    validator_public_keys = {
        f"C{i:02d}": (PUBLIC_KEY_DIR / f"CUSTOSZ_V12_C{i:02d}_VALIDATOR_V1.pem").is_file()
        for i in range(1, 27)
    }
    missing_validator_public_keys = sorted(cid for cid, present in validator_public_keys.items() if not present)
    if not dispatch_callable:
        errors.append("PERSISTENT_V12_DISPATCH_HANDLER_NOT_REGISTERED")
    if not privileged_executor_ready:
        errors.append("PRIVILEGED_C05_EXECUTOR_NOT_INSTALLED_OR_NOT_EXECUTABLE")
    if not validator_runtime_ready:
        errors.append("INDEPENDENT_VALIDATOR_RUNTIME_MISSING")
    if missing_validator_public_keys:
        errors.append("INDEPENDENT_VALIDATOR_PUBLIC_KEYS_MISSING:" + ",".join(missing_validator_public_keys))
    if "MGL5-INF-0266" not in plan_ids or "MGL5-INF-0265" not in plan_ids:
        errors.append("EXPECTED_CASE_PLANS_MISSING")
    if repair.get("tests_total") != 27 or repair.get("tests_failures") != 0 or repair.get("execution_performed") is not False:
        errors.append("0266_REPAIR_TEST_REPORT_INVALID")
    receipts = {}
    for cid in ("C01", "C02", "C03", "C04"):
        rp = RECEIPT_DIR / f"{cid}.json"
        pp = PUBLIC_KEY_DIR / f"CUSTOSZ_V12_{cid}_VALIDATOR_V1.pem"
        receipts[cid] = {"receipt_present": rp.is_file(), "public_key_present": pp.is_file()}
    receipt_ready = all(v["receipt_present"] and v["public_key_present"] for v in receipts.values())
    return {
        "schema": "custoszv12.c05.preflight.v1",
        "status": "PASS" if not errors and receipt_ready else "HOLD",
        "errors": errors,
        "receipt_status": receipts,
        "receipts_ready": receipt_ready,
        "contract_sha256": contract_sha,
        "training_program_sha256": program_sha,
        "pending_count": len(pending_ids),
        "verified_pass_count": len(pass_ids),
        "import_index_count": len(import_ids),
        "population_union_count": len(pass_ids | pending_ids),
        "plan_count": len(plans),
        "source_bound_workplans": len(source_plan_ids),
        "source_bound_workplans_missing": len(pending_ids - source_plan_ids),
        "pending_with_typed_executable_plan": coverage.get("pending_with_typed_executable_plan"),
        "pending_without_typed_executable_plan": coverage.get("pending_without_typed_executable_plan"),
        "condition_adapter_count": len(registered_conditions),
        "missing_condition_adapters": missing_conditions,
        "persistent_executor_handler_installed": dispatch_ready,
        "persistent_executor_handler_sha256": sha_file(pathlib.Path(__file__)),
        "held_inconclusive_case_ids": [],
        "first_eligible_case": "MGL5-INF-0551",
        "adapter_bindings": len(registry.adapters),
        "database_mutated": False,
        "production_worker_started": False,
        "c05_certification": "NOT_PASSED",
    }


def condition_state(store, cid: str):
    with store._connect() as db:
        row = db.execute(
            "SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id=?",
            (CAMPAIGN_ID, cid),
        ).fetchone()
    return row["state"] if row else "NOT_STARTED"


def checkpoint_exists(store, cid: str) -> bool:
    with store._connect() as db:
        row = db.execute(
            "SELECT MAX(sequence) AS seq FROM v12_checkpoints WHERE campaign_id=? AND condition_id=?",
            (CAMPAIGN_ID, cid),
        ).fetchone()
    return bool(row and row["seq"])


def checkpoint_payload(cid: str, evidence_sha: str, next_operation: str, task_id: str, plan_id: str,
                       contract_sha: str, program_sha: str, pending_sha: str, import_sha: str, plan_sha: str,
                       commit_sha: str, branch: str) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "campaign_id": CAMPAIGN_ID,
        "condition_id": cid,
        "task_id": task_id,
        "attempt_id": None,
        "plan_id": plan_id,
        "plan_version": "1",
        "commit_sha": commit_sha,
        "branch": branch,
        "source_hashes": {
            "contract": contract_sha,
            "training_program": program_sha,
            "pending_manifest": pending_sha,
            "historical_import_index": import_sha,
            "executable_plan_set": plan_sha,
        },
        "execution_state": "HISTORICAL_EVIDENCE_VALIDATED" if cid != "C05" else "C05_IN_PROGRESS",
        "last_result": {"verdict": "PASS", "phase": "C05_BOOTSTRAP"},
        "remote_operation": None,
        "workflow_run_id": None,
        "artifacts": [],
        "evidence": [{"sha256": evidence_sha}],
        "next_operation": next_operation,
    }


def bootstrap() -> dict:
    check = preflight()
    if check["status"] != "PASS":
        raise RuntimeError("PREFLIGHT_HOLD:" + json.dumps(check, ensure_ascii=False))
    _, _, contract_sha, program, program_sha, registry = load_sources()
    pending = json.load(open(PENDING_FILE))
    import_rows = read_jsonl(IMPORT_INDEX_FILE)
    plans = read_jsonl(PLAN_FILE)
    plan_by_id = {r["CASE_ID"]: r for r in plans}
    pending_ids = [r["case_id"] for r in pending["records"]]
    head = os.environ.get("CUSTOSZ_SOURCE_COMMIT") or subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()
    branch = os.environ.get("CUSTOSZ_SOURCE_BRANCH") or subprocess.check_output(["git", "-C", str(REPO), "branch", "--show-current"], text=True).strip()
    pending_sha = sha_file(PENDING_FILE)
    import_sha = sha_file(IMPORT_INDEX_FILE)
    plan_sha = sha_file(PLAN_FILE)
    store = DurableMissionStore(str(DB_PATH))
    controller = CampaignController.bootstrap(
        store, CAMPAIGN_ID, MISSION_ID, OWNER_ID, registry,
        program_sha256=program_sha, lease_seconds=LEASE_SECONDS
    )
    gate = AcceptanceGate(controller, IndependentValidationAdapter(verify_receipt_signature))
    for cid in ("C01", "C02", "C03", "C04"):
        state = condition_state(store, cid)
        if state == "PASS":
            continue
        from condition_adapters import execute_historical_evidence, validate_historical_evidence
        receipt_path = RECEIPT_DIR / f"{cid}.json"
        receipt = execute_historical_evidence(cid)
        historical_validation = validate_historical_evidence(cid, receipt)
        if historical_validation.get("status") != "PASS":
            raise RuntimeError("HISTORICAL_ADAPTER_VALIDATION_NOT_PASS:" + cid)
        if state != "IN_PROGRESS":
            controller.begin_condition(cid)
        if not checkpoint_exists(store, cid):
            controller.checkpoint(
                cid, 1,
                checkpoint_payload(
                    cid, receipt["evidence_sha256"], f"ACCEPT_{cid}",
                    f"{cid}_HISTORICAL", f"{cid}_HISTORICAL_EVIDENCE",
                    contract_sha, program_sha, pending_sha, import_sha, plan_sha, head, branch
                )
            )
        gate.accept(cid, receipt, f"CUSTOSZ_V12_{cid}_EXECUTOR_V1")
    if condition_state(store, "C05") != "IN_PROGRESS":
        controller.begin_condition("C05")
    if not checkpoint_exists(store, "C05"):
        controller.checkpoint(
            "C05", 1,
            checkpoint_payload(
                "C05", pending_sha, "IMPORT_649_AND_QUEUE_351",
                "C05-351-QUEUE", "C05-351-QUEUE-PLAN",
                contract_sha, program_sha, pending_sha, import_sha, plan_sha, head, branch
            )
        )
    attempts = AttemptRegistry(controller)
    with store._connect() as db:
        existing = {
            row["case_id"]: row["n"]
            for row in db.execute(
                "SELECT case_id,COUNT(*) AS n FROM v12_attempts WHERE campaign_id=? AND condition_id='C05' GROUP BY case_id",
                (CAMPAIGN_ID,),
            )
        }
        attempt_rows = {}
        for row in db.execute(
            "SELECT case_id,attempt_id,state,supersedes_attempt_id FROM v12_attempts WHERE campaign_id=? AND condition_id='C05'",
            (CAMPAIGN_ID,),
        ):
            attempt_rows.setdefault(row["case_id"], []).append(dict(row))
    completed_case_ids = []
    for case_id, rows in attempt_rows.items():
        superseded = {row["supersedes_attempt_id"] for row in rows if row.get("supersedes_attempt_id")}
        leaves = [row for row in rows if row["attempt_id"] not in superseded]
        if len(leaves) == 5 and all(row["state"] == "PASS" for row in leaves):
            completed_case_ids.append(case_id)
    completed_case_ids.sort()
    importer = __import__("c05_population_import")
    ledger_cache = {}
    imported = 0
    for ent in import_rows:
        cid = ent["case_id"]
        if cid in existing:
            if existing[cid] != 5:
                raise RuntimeError(f"PARTIAL_HISTORICAL_IMPORT:{cid}:{existing[cid]}")
            continue
        lp = S3 / ent["ledger_path"]
        evidence_root = S3 / ent["evidence_root"]
        if lp not in ledger_cache:
            if lp.suffix == ".jsonl":
                ledger_cache[lp] = read_jsonl(lp)
            else:
                obj = json.load(open(lp))
                ledger_cache[lp] = obj if isinstance(obj, list) else obj.get("records", obj.get("cases", [obj]))
        case_row = next(
            r for r in ledger_cache[lp]
            if r.get("CASE_ID") == ent.get("ledger_case_id", cid) or r.get("case_id") == ent.get("ledger_case_id", cid)
        )
        match = re.search(r"(?:ARTIFACT_|RUN_)(\d+)", ent.get("evidence_root", ""))
        source_run_id = match.group(1) if match else str(ent.get("workflow_run_id") or "HISTORICAL_EVIDENCE_IMPORT")
        importer.import_case(
            controller=controller,
            attempts=attempts,
            store=store,
            registry=registry,
            case_row=case_row,
            evidence_root=evidence_root,
            state="PASS",
            executor_id="CUSTOSZ_V12_C05_EXECUTOR_V1",
            source_run_id=source_run_id,
        )
        imported += 1
    # MGL5-INF-0265 has five preserved legacy runs but is intentionally absent
    # from the 649 PASS import index. Import those exact historical artifacts as
    # INCONCLUSIVE V12 parents, then let the current V12 worker create linked
    # reexecutions and obtain its own signed independent-validation receipt.
    legacy_0265_imported = False
    legacy_0265_count = existing.get("MGL5-INF-0265", 0)
    if "MGL5-INF-0265" in pending_ids:
        if legacy_0265_count not in (0, 5, 10):
            raise RuntimeError(f"PARTIAL_LEGACY_0265_IMPORT:{legacy_0265_count}")
        if legacy_0265_count == 0:
            legacy_ledger_path = REPORTS / "C05_GITHUB_ARTIFACT_51145963852/C05_POPULATION_LEDGER.jsonl"
            legacy_evidence_root = REPORTS / "C05_GITHUB_ARTIFACT_51145963852/C05_POPULATION_EVIDENCE"
            legacy_rows = read_jsonl(legacy_ledger_path)
            legacy_case = next(
                row for row in legacy_rows
                if row.get("CASE_ID") == "MGL5-INF-0265"
            )
            current_plan = plan_by_id["MGL5-INF-0265"]
            legacy_source = legacy_case.get("source_metadata") or {}
            current_source = current_plan.get("source_metadata") or {}
            for field in ("excerpt_sha256", "line_start", "line_end", "operation", "acceptance_criterion"):
                if legacy_source.get(field) != current_source.get(field):
                    raise RuntimeError("LEGACY_0265_SOURCE_SECTION_MISMATCH:" + field)
            if (
                legacy_case.get("execution_status") != "PASS"
                or legacy_case.get("contract_status") != "PASS"
                or len(legacy_case.get("repetitions", [])) != 3
                or len(legacy_case.get("controls", [])) != 2
                or any(run.get("execution_status") != "PASS" for run in legacy_case.get("repetitions", []) + legacy_case.get("controls", []))
            ):
                raise RuntimeError("LEGACY_0265_EVIDENCE_NOT_COMPLETE")
            importer.import_case(
                controller=controller,
                attempts=attempts,
                store=store,
                registry=registry,
                case_row=legacy_case,
                evidence_root=legacy_evidence_root,
                state="INCONCLUSIVE",
                executor_id="CUSTOSZ_V12_C05_EXECUTOR_V1",
                source_run_id="51145963852",
                inconclusive_reason=(
                    "LEGACY_EVIDENCE_PRESERVED_AS_INCONCLUSIVE_PARENT: five historical runs and "
                    "legacy independent recomputation are retained; the source file digest differs "
                    "from the current program revision, although the exact source excerpt and line "
                    "range match. V12-linked reexecution and V12 validator receipt are required."
                ),
            )
            existing["MGL5-INF-0265"] = 5
            imported += 1
            legacy_0265_imported = True
    scheduler = BoundedMissionScheduler(controller)
    with store._connect() as db:
        existing_tasks = {}
        for row in db.execute(
            "SELECT * FROM v12_tasks WHERE campaign_id=? ORDER BY created_at,task_id",
            (CAMPAIGN_ID,),
        ):
            existing_tasks.setdefault(row["plan_id"], []).append(dict(row))
    queued = 0
    approved = []
    held_no_plan = []
    held_no_rerun = []
    for cid in pending_ids:
        if cid in completed_case_ids:
            continue
        if cid in NO_RERUN_CASE_IDS:
            held_no_rerun.append(cid)
            continue
        plan = plan_by_id.get(cid)
        if plan is None:
            # Keep source-bound workplans visible, but never enqueue a task that
            # has no typed executor/controls. Materialization is a prerequisite.
            held_no_plan.append(cid)
            continue
        case_plan_sha = plan.get("base_plan_sha256") or sha_bytes(canonical(plan))
        canonical_plan_id = f"C05_CASE:{cid}:{case_plan_sha[:12]}"
        task_rows = existing_tasks.get(canonical_plan_id, [])
        task = next((row for row in reversed(task_rows) if row["state"] == "PENDING"), None)

        # A prior terminal dispatch must never be silently reused. The repaired
        # 0266 execution receives one distinct, auditable retry task identity;
        # its five original attempts remain immutable and linked by the importer.
        retryable_plan_repair_cases = (
            {"MGL5-INF-0265", "MGL5-INF-0266", "MGL5-INF-0577", "MGL5-INF-0693", "MGL5-INF-0694",
             "MGL5-INF-0853", "MGL5-INF-0855", "MGL5-INF-0857", "MGL5-INF-0887",
             "MGL5-INF-0952", "MGL5-INF-0963"}
            | {f"MGL5-INF-{n:04d}" for n in range(802, 851)}
            | {f"MGL5-INF-{n:04d}" for n in range(671, 691)}
            | {f"MGL5-INF-{n:04d}" for n in (470, 471, 479, *range(480, 501),
                603, 604, 605, 606, 610, 612, 613, 614, 615, 617, 619, 622, 624, 625,
                628, 630, 631, 634, 635, 636, 637, 640, 641, 642, 643, 644, 645, 646,
                647, 648, 649, 650)}
        )
        if cid in retryable_plan_repair_cases and task is None:
            # REPAIRn tasks are append-only. If the latest repair task is
            # terminal (FAILED/BLOCKED), create one bounded successor. Never
            # mutate the previous task or its five attempt records.
            repair_rows = []
            for repair_no in range(1, 4):
                repair_plan_id = canonical_plan_id + f":REPAIR{repair_no}"
                rows = existing_tasks.get(repair_plan_id, [])
                repair_rows.append((repair_no, repair_plan_id, rows))
                pending_row = next((row for row in reversed(rows) if row["state"] == "PENDING"), None)
                if pending_row is not None:
                    task = pending_row
                    break
                if rows:
                    latest = rows[-1]
                    if latest["state"] in {"COMPLETED", "RUNNING"}:
                        break
                    if latest["state"] not in {"FAILED", "BLOCKED"}:
                        break
                    continue
                # Do not create REPAIR2 until REPAIR1 has a terminal failure.
                if repair_no > 1:
                    previous_rows = existing_tasks.get(canonical_plan_id + ":REPAIR1", [])
                    if not previous_rows or previous_rows[-1]["state"] not in {"FAILED", "BLOCKED"}:
                        break
                task_id = scheduler.enqueue(repair_plan_id, case_plan_sha, intensity="INTENSIVE")
                task = {
                    "task_id": task_id, "plan_id": repair_plan_id,
                    "state": "PENDING", "approved_by": None,
                    "plan_sha256": case_plan_sha,
                }
                existing_tasks.setdefault(repair_plan_id, []).append(task)
                queued += 1
                break
        elif task is None and not task_rows:
            task_id = scheduler.enqueue(canonical_plan_id, case_plan_sha, intensity="INTENSIVE")
            task = {
                "task_id": task_id, "plan_id": canonical_plan_id,
                "state": "PENDING", "approved_by": None,
                "plan_sha256": case_plan_sha,
            }
            existing_tasks.setdefault(canonical_plan_id, []).append(task)
            queued += 1

        # The campaign authorization covers every typed, source-bound C05
        # executable plan. Source-only placeholders remain unqueued and unapproved.
        if task and task["state"] == "PENDING" and not task.get("approved_by"):
            scheduler.approve(task["task_id"], AUTHORIZATION_REF, case_plan_sha)
            task["approved_by"] = AUTHORIZATION_REF
            approved.append(cid)
    audit = attempts.audit_c05_population()
    snapshot = scheduler.snapshot()
    integrity = jsonable(store.verify_integrity())
    report = {
        "schema": "custoszv12.c05.production-bootstrap.v1",
        "test_only": os.environ.get("CUSTOSZ_TEST_MODE") == "1",
        "mission_id": MISSION_ID,
        "campaign_id": CAMPAIGN_ID,
        "c05_state": condition_state(store, "C05"),
        "historical_pass_cases": len(import_rows),
        "historical_cases_imported_this_run": imported,
        "pending_cases": len(pending_ids),
        "tasks_queued_this_run": queued,
        "approved_case_ids": approved,
        "held_inconclusive_case_ids": [],
        "legacy_0265_history_imported_this_run": legacy_0265_imported,
        "completed_case_ids": completed_case_ids,
        "completed_pending_case_count": sum(1 for cid in completed_case_ids if cid in pending_ids),
        "held_no_plan_count": len(held_no_plan),
        "held_no_plan_sample": held_no_plan[:20],
        "held_no_rerun_case_ids": sorted(held_no_rerun),
        "held_no_rerun_count": len(held_no_rerun),
        "scheduler": snapshot,
        "population_audit": jsonable(audit),
        "integrity": integrity,
        "contract_sha256": contract_sha,
        "training_program_sha256": program_sha,
        "pending_manifest_sha256": pending_sha,
        "historical_import_index_sha256": import_sha,
        "plan_set_sha256": plan_sha,
        "production_worker_started": False,
        "case_execution_started": False,
        "c05_certification": "NOT_PASSED",
    }
    OUTPUT_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUTPUT_REPORT_DIR / "CUSTOSZV12_C05_PRODUCTION_BOOTSTRAP_20261226.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report




def latest_checkpoint_sequence(store, cid: str) -> int:
    with store._connect() as db:
        row = db.execute(
            "SELECT MAX(sequence) AS seq FROM v12_checkpoints WHERE campaign_id=? AND condition_id=?",
            (CAMPAIGN_ID, cid),
        ).fetchone()
    return int(row["seq"] or 0) if row else 0


def dispatch_one_c05_task(controller, store, registry, scheduler, pending_ids: set[str]) -> dict | None:
    """Claim and execute one approved C05 case under the V12 campaign owner."""
    task = scheduler.claim_next()
    if task is None:
        return None
    task_id = task["task_id"]
    plan_id = task["plan_id"]
    match = re.fullmatch(r"C05_CASE:(MGL5-INF-\d{4}):([0-9a-f]{12})(?::REPAIR[1-9]\d*)?", plan_id)
    if not match:
        scheduler.finish(task_id, "BLOCKED")
        return {"task_id": task_id, "status": "BLOCKED", "reason": "TASK_PLAN_ID_NOT_C05_CASE"}
    case_id = match.group(1)
    if case_id not in pending_ids:
        scheduler.finish(task_id, "BLOCKED")
        return {"task_id": task_id, "case_id": case_id, "status": "BLOCKED", "reason": "CASE_NOT_IN_PENDING_MANIFEST"}

    plan_rows = read_plan_jsonl(PLAN_FILE)
    matches = [row for row in plan_rows if row.get("CASE_ID") == case_id]
    if len(matches) != 1:
        scheduler.finish(task_id, "BLOCKED")
        return {"task_id": task_id, "case_id": case_id, "status": "BLOCKED", "reason": "CASE_PLAN_CARDINALITY_INVALID"}
    plan = matches[0]
    plan_sha = plan.get("base_plan_sha256") or sha_bytes(canonical(plan))
    if plan_sha != task["plan_sha256"] or plan_sha[:12] != match.group(2):
        scheduler.finish(task_id, "BLOCKED")
        return {"task_id": task_id, "case_id": case_id, "status": "BLOCKED", "reason": "APPROVED_PLAN_HASH_MISMATCH"}
    errors = plan_errors(plan, case_id)
    if errors:
        scheduler.finish(task_id, "BLOCKED")
        return {"task_id": task_id, "case_id": case_id, "status": "BLOCKED", "reason": "SOURCE_BOUND_PLAN_REJECTED", "plan_errors": errors}

    run_root = OUTPUT_REPORT_DIR / "C05_CASE_EXECUTIONS" / case_id / task_id
    evidence_root = run_root / "evidence"
    ledger_path = run_root / "ledger.json"
    report_path = run_root / "result.json"
    if run_root.exists() or run_root.is_symlink():
        scheduler.finish(task_id, "BLOCKED")
        return {"task_id": task_id, "case_id": case_id, "status": "BLOCKED", "reason": "CASE_OUTPUT_ALREADY_EXISTS_NO_OVERWRITE"}
    started = time.time()
    try:
        privileged_request = {
            "case_id": case_id,
            "task_id": task_id,
            "plan_sha256": plan_sha,
        }
        helper = os.environ.get("CUSTOSZ_C05_PRIVILEGED_EXECUTOR", "/usr/local/libexec/custoszv12-c05-executor")
        completed = subprocess.run(
            ["sudo", "-n", helper], input=json.dumps(privileged_request),
            capture_output=True, text=True, timeout=900, check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                "PRIVILEGED_C05_EXECUTOR_FAILED:"
                f"exit={completed.returncode};"
                f"stderr={(completed.stderr or '')[-3000:]};"
                f"stdout={(completed.stdout or '')[-1000:]}"
            )
        helper_result = json.loads(completed.stdout)
        if helper_result.get("case_id") != case_id or helper_result.get("task_id") != task_id or helper_result.get("plan_sha256") != plan_sha:
            raise RuntimeError("PRIVILEGED_C05_EXECUTOR_RESULT_BINDING_MISMATCH")
        run_root = pathlib.Path(helper_result["ledger_path"]).parent
        evidence_root = pathlib.Path(helper_result["evidence_root"])
        ledger_path = pathlib.Path(helper_result["ledger_path"])
        report_path = run_root / "result.json"
        row = json.loads(ledger_path.read_text())
        run_status = row.get("execution_status")
        contract_status = row.get("contract_status")
        independent_status = (row.get("independent_validation") or {}).get("status")
        receipt = None
        if run_status == "PASS" and contract_status == "PASS":
            request = {
                "case_id": case_id,
                "repo": str(REPO),
                "ledger": str(ledger_path),
                "evidence_root": str(evidence_root),
                "pyz": str(V12_PYZ),
            }
            try:
                receipt = validate_c05_case(case_id, ledger_path, evidence_root)
                independent_status = "PASS_SEPARATE_VALIDATOR_PROCESS_AND_IDENTITY"
            except Exception:
                receipt = None
            if receipt is None:
                run_status = "INCONCLUSIVE"
                contract_status = "NOT_A_PASS"
                independent_status = "HOLD_SEPARATE_VALIDATOR_UNAVAILABLE_OR_INVALID"
        state = "PASS" if receipt is not None else (
            "FAIL" if run_status == "FAIL" or contract_status == "FAIL" else "INCONCLUSIVE"
        )
        binding = registry.require_adapter("C05")
        attempts = AttemptRegistry(controller)
        source_run_id = str((row.get("repetitions") or [{}])[0].get("run_id") or task_id)
        # Preserve the original five attempts. Existing failures are retried
        # as linked V12 REEXECUTION children, never as duplicate root attempts.
        retry_parents = None
        existing_attempt_rows = existing_case_attempts(store, CAMPAIGN_ID, case_id)
        if existing_attempt_rows:
            rows_by_id = {item["attempt_id"]: item for item in existing_attempt_rows}
            superseded = {item["supersedes_attempt_id"] for item in existing_attempt_rows
                          if item.get("supersedes_attempt_id")}
            leaves = [item for item in existing_attempt_rows if item["attempt_id"] not in superseded]
            if len(leaves) != 5:
                raise RuntimeError(f"C05_REEXECUTION_FRONTIER_MUST_HAVE_FIVE_LEAVES:{len(leaves)}")
            role_leaves = {}
            for leaf in leaves:
                current = leaf
                seen = set()
                while current.get("supersedes_attempt_id"):
                    parent_id = current["supersedes_attempt_id"]
                    if parent_id in seen or parent_id not in rows_by_id:
                        raise RuntimeError("C05_REEXECUTION_LINEAGE_INVALID")
                    seen.add(parent_id)
                    current = rows_by_id[parent_id]
                kind = current.get("execution_kind")
                if kind == "NORMAL_REPETITION" and current.get("repetition_index") in (1, 2, 3):
                    role = f"NORMAL_{current['repetition_index']}"
                elif kind == "NEGATIVE_CONTROL":
                    role = "NEGATIVE"
                elif kind == "BOUNDARY_CONTROL":
                    role = "BOUNDARY"
                else:
                    raise RuntimeError("C05_REEXECUTION_ROOT_KIND_INVALID")
                if role in role_leaves:
                    raise RuntimeError("C05_REEXECUTION_FRONTIER_ROLE_DUPLICATE:" + role)
                if leaf.get("state") not in {"FAIL", "BLOCKED", "INCONCLUSIVE"}:
                    raise RuntimeError("C05_REEXECUTION_PARENT_NOT_FAILED_OR_INCONCLUSIVE:" + role)
                role_leaves[role] = leaf["attempt_id"]
            required_roles = ["NORMAL_1", "NORMAL_2", "NORMAL_3", "NEGATIVE", "BOUNDARY"]
            if set(role_leaves) != set(required_roles):
                raise RuntimeError("C05_REEXECUTION_FRONTIER_ROLE_SET_INVALID")
            retry_parents = [role_leaves[role] for role in required_roles]
        attempt_ids = import_case(
            controller=controller, attempts=attempts, store=store, registry=registry,
            case_row=row, evidence_root=evidence_root, state=state,
            executor_id=binding["executor_key"], source_run_id=source_run_id,
            independent_receipt=receipt, retry_parents=retry_parents,
        )
        evidence_digest = (row.get("independent_validation") or {}).get("evidence_digest")
        if not isinstance(evidence_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", evidence_digest):
            evidence_digest = sha_bytes(canonical(row.get("repetitions", []) + row.get("controls", [])))
        sequence = latest_checkpoint_sequence(store, "C05") + 1
        checkpoint = checkpoint_payload(
            "C05", evidence_digest, "CLAIM_NEXT_APPROVED_C05_CASE",
            task_id, plan_id, EXPECTED_CONTRACT_SHA256, EXPECTED_CURRENT_PROGRAM_SHA256,
            sha_file(PENDING_FILE), sha_file(IMPORT_INDEX_FILE), sha_file(PLAN_FILE),
            subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip(),
            subprocess.check_output(["git", "-C", str(REPO), "branch", "--show-current"], text=True).strip(),
        )
        checkpoint["attempt_ids"] = attempt_ids
        checkpoint["execution_state"] = "CASE_PASS" if state == "PASS" else "CASE_NOT_PASS"
        checkpoint["last_result"] = {"case_id": case_id, "verdict": state, "independent_status": independent_status}
        checkpoint["evidence"] = [{"sha256": evidence_digest}]
        checkpoint_hash = controller.checkpoint("C05", sequence, checkpoint)
        scheduler.finish(task_id, "COMPLETED" if state == "PASS" else "FAILED")
        result = {
            "schema": "custoszv12.c05.case-dispatch-result.v1",
            "task_id": task_id,
            "case_id": case_id,
            "state": state,
            "execution_status": run_status,
            "contract_status": contract_status,
            "independent_status": independent_status,
            "attempt_ids": attempt_ids,
            "checkpoint_sequence": sequence,
            "checkpoint_sha256": checkpoint_hash,
            "evidence_root": str(evidence_root),
            "ledger_sha256": sha_file(ledger_path),
            "started_at": started,
            "ended_at": time.time(),
        }
        report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        return result
    except Exception as exc:
        try:
            scheduler.finish(task_id, "BLOCKED")
        except Exception:
            pass
        result = {
            "schema": "custoszv12.c05.case-dispatch-result.v1",
            "task_id": task_id,
            "case_id": case_id,
            "state": "BLOCKED",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "started_at": started,
            "ended_at": time.time(),
        }
        try:
            report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        except OSError:
            pass
        return result


def service_loop(poll_seconds: int = 20):
    stopping = {"value": False}
    def stop_signal(_signum, _frame):
        stopping["value"] = True
    signal.signal(signal.SIGTERM, stop_signal)
    signal.signal(signal.SIGINT, stop_signal)
    OUTPUT_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    heartbeat_path = OUTPUT_REPORT_DIR / "CUSTOSZV12_C05_WORKER_HEARTBEAT.json"
    while not stopping["value"]:
        try:
            check = preflight()
            if check["status"] != "PASS":
                heartbeat = {
                    "schema": "custoszv12.worker.heartbeat.v1",
                    "worker": "CUSTOSZV12_C05",
                    "status": "WAITING_EXTERNAL",
                    "reason": "PREFLIGHT_HOLD",
                    "preflight": check,
                    "timestamp": time.time(),
                    "worker_process_active": True,
                    "production_worker_started": False,
                    "case_execution_started": False,
                }
                heartbeat_path.write_text(json.dumps(heartbeat, ensure_ascii=False, indent=2) + "\n")
                print(json.dumps(heartbeat, ensure_ascii=False), flush=True)
                time.sleep(poll_seconds)
                continue
            bootstrap_report = bootstrap()
            _, _, _, _, _, registry = load_sources()
            store = DurableMissionStore(str(DB_PATH))
            controller = CampaignController.bootstrap(
                store, CAMPAIGN_ID, MISSION_ID, OWNER_ID, registry,
                program_sha256=EXPECTED_CURRENT_PROGRAM_SHA256,
                lease_seconds=LEASE_SECONDS,
            )
            startup = StartupService(store)
            def resume_handler(_recovery_report):
                ready = callable(globals().get("dispatch_one_c05_task"))
                status = "RESUMED" if ready else "HOLD"
                reason = "V12_IN_PROCESS_C05_DISPATCHER_REGISTERED" if ready else "V12_DISPATCHER_NOT_REGISTERED"
                return {
                    "owner_id": controller.owner_id,
                    "fencing_token": controller.fencing_token,
                    "status": status,
                    "reason": reason,
                }
            recovery = startup.recover_on_startup(CAMPAIGN_ID, resume_handler=resume_handler)
            dispatch_result = None
            if recovery.get("status") == "RESUMED":
                pending_manifest = json.load(open(PENDING_FILE))
                pending_ids = {r["case_id"] for r in pending_manifest["records"]}
                scheduler = BoundedMissionScheduler(controller)
                dispatch_result = dispatch_one_c05_task(controller, store, registry, scheduler, pending_ids)
            active_dispatch = isinstance(dispatch_result, dict) and dispatch_result.get("state") in {"PASS", "FAIL", "INCONCLUSIVE", "BLOCKED"}
            heartbeat = {
                "schema": "custoszv12.worker.heartbeat.v1",
                "worker": "CUSTOSZ_V12_C05",
                "status": "RUNNING" if active_dispatch else ("WAITING_EXTERNAL" if recovery.get("status") == "RESUMED" else recovery.get("status")),
                "recovery": jsonable(recovery),
                "bootstrap": bootstrap_report,
                "dispatch": jsonable(dispatch_result),
                "timestamp": time.time(),
                "worker_process_active": True,
                "production_worker_started": active_dispatch,
                "case_execution_started": active_dispatch,
            }
            heartbeat_path.write_text(json.dumps(heartbeat, ensure_ascii=False, indent=2) + "\n")
            print(json.dumps(heartbeat, ensure_ascii=False), flush=True)
        except Exception as exc:
            heartbeat = {
                "schema": "custoszv12.worker.heartbeat.v1",
                "worker": "CUSTOSZV12_C05",
                "status": "HOLD",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "timestamp": time.time(),
                "worker_process_active": True,
                "production_worker_started": False,
                "case_execution_started": False,
            }
            heartbeat_path.write_text(json.dumps(heartbeat, ensure_ascii=False, indent=2) + "\n")
            print(json.dumps(heartbeat, ensure_ascii=False), flush=True)
        time.sleep(poll_seconds)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--bootstrap", action="store_true")
    parser.add_argument("--service", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=20)
    args = parser.parse_args()
    if args.service:
        service_loop(max(5, args.poll_seconds))
        return
    if args.bootstrap:
        result = bootstrap()
    else:
        result = preflight()
    print(json.dumps(jsonable(result), ensure_ascii=False, indent=2))
    if result.get("status") == "HOLD":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
