#!/usr/bin/env python3
"""Independent C05 case validator. Runs only as the isolated custosz-validator identity."""
from __future__ import annotations
import argparse, base64, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

def load_case_row(ledger_path: Path, case_id: str) -> dict:
    if ledger_path.suffix == ".jsonl":
        rows = [json.loads(line) for line in ledger_path.read_text().splitlines() if line.strip()]
        matches = [row for row in rows if row.get("CASE_ID") == case_id or row.get("case_id") == case_id]
    else:
        value = json.loads(ledger_path.read_text())
        if isinstance(value, dict) and value.get("CASE_ID", value.get("case_id")) == case_id:
            matches = [value]
        elif isinstance(value, dict):
            matches = [value]
        else:
            matches = []
    if len(matches) != 1:
        raise ValueError("C05_CASE_LEDGER_CARDINALITY_INVALID")
    return matches[0]

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stdin-request", action="store_true")
    ap.add_argument("--private-dir", default=os.environ.get("CUSTOSZ_VALIDATOR_PRIVATE_DIR", "/var/lib/custosz-validator/private"))
    args = ap.parse_args()
    request = json.load(sys.stdin) if args.stdin_request else {}
    case_id = request.get("case_id")
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        raise ValueError("C05_CASE_ID_INVALID")
    repo = Path(request["repo"]).resolve()
    ledger_path = Path(request["ledger"]).resolve()
    evidence_root = Path(request["evidence_root"]).resolve()
    if not repo.is_dir() or not ledger_path.is_file() or not evidence_root.is_dir():
        raise FileNotFoundError("C05_VALIDATION_INPUT_MISSING")
    sys.path.insert(0, str(repo / "missions/training-alta-resolucion-20261123/s3/src"))
    from metagente_luna_s4.independent_validator import independently_validate_case
    row = load_case_row(ledger_path, case_id)
    row_case_id = row.get("CASE_ID", row.get("case_id"))
    if row_case_id != case_id:
        raise ValueError("C05_LEDGER_CASE_ID_MISMATCH")
    result = independently_validate_case(row, evidence_root)
    if result.get("status") != "PASS" or result.get("findings"):
        raise ValueError("C05_INDEPENDENT_VALIDATION_NOT_PASS:" + json.dumps(result.get("findings", []), sort_keys=True))
    runs = row.get("repetitions", []) + row.get("controls", [])
    if len(runs) != 5:
        raise ValueError("C05_EXACTLY_FIVE_RUNS_REQUIRED")
    kinds = [run.get("kind") for run in runs]
    if kinds.count("NORMAL") != 3 or kinds.count("NEGATIVE") != 1 or kinds.count("BOUNDARY") != 1:
        raise ValueError("C05_REPETITION_AND_CONTROL_SET_INVALID")
    if row.get("contract_status") != "PASS":
        raise ValueError("C05_CONTRACT_STATUS_NOT_PASS")
    evaluation = row.get("contract_evaluation", {})
    controls = evaluation.get("control_checks", [])
    if len(controls) != 2 or not all(item.get("accepted") is True for item in controls):
        raise ValueError("C05_NEGATIVE_OR_BOUNDARY_CONTROL_NOT_ACCEPTED")
    if evaluation.get("normal_repetitions_pass") is not True:
        raise ValueError("C05_NORMAL_REPETITIONS_NOT_PASS")
    v12_pyz = Path(request["pyz"]).resolve()
    import zipfile
    with zipfile.ZipFile(v12_pyz) as z:
        contract = z.read("custoszv12/contracts/PROTODEFINITIVO.txt")
        program = z.read("custoszv12/contracts/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt")
    contract_sha = sha(contract)
    program_sha = sha(program)
    from custoszv12.campaign_runtime import ConditionRegistry
    registry = ConditionRegistry.from_contract(contract.decode(), contract_sha,
        training_program_text=program.decode(), training_program_sha256=program_sha)
    condition = registry.get("C05")
    definition = registry.training_by_id.get(case_id)
    if definition is None:
        raise ValueError("C05_CASE_NOT_IN_HASH_BOUND_TRAINING_PROGRAM")
    evidence_digest = result["evidence_digest"]
    material = {
        "schema": "custoszv12.c05.case-validation.v1",
        "case_id": case_id,
        "condition_id": "C05",
        "executor_id": "CUSTOSZ_V12_C05_EXECUTOR_V1",
        "validator_id": "CUSTOSZ_V12_C05_VALIDATOR_V1",
        "verdict": "PASS",
        "acceptance_sha256": condition.acceptance_sha256,
        "contract_section_sha256": definition.section_sha256,
        "training_program_sha256": program_sha,
        "evidence_sha256": evidence_digest,
        "independent_validation": True,
        "checked_run_count": result["checked_run_count"],
        "checked_artifact_count": result["checked_artifact_count"],
        "criteria_coverage_complete": True,
        "criteria_results": [{"criterion_id": "C05_CASE:" + case_id, "verdict": "PASS"}],
    }
    payload = canonical(material)
    receipt_sha = sha(payload)
    key = Path(args.private_dir) / "C05.pem"
    if not key.is_file():
        raise FileNotFoundError("C05_VALIDATOR_PRIVATE_KEY_MISSING")
    with tempfile.TemporaryDirectory(prefix="custosz-c05-validator-") as td:
        raw = Path(td) / "receipt.json"
        sig = Path(td) / "receipt.sig"
        raw.write_bytes(payload)
        subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", str(key), "-rawin", "-in", str(raw), "-out", str(sig)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        signature = base64.b64encode(sig.read_bytes()).decode("ascii")
    receipt = dict(material)
    receipt["receipt_sha256"] = receipt_sha
    receipt["signature"] = signature
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"verdict": "HOLD", "error": type(exc).__name__ + ":" + str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise
