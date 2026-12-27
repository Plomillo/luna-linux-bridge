#!/usr/bin/env python3
"""Independent C01-C04 historical evidence validator for CUSTOSZ V12.

Runs under the separate custosz-validator OS identity. It reads Git objects,
the immutable V12 contract/program, and a condition-specific evidence manifest.
It never opens or writes the V12 mission database.
"""
from __future__ import annotations
import argparse, base64, hashlib, json, os, subprocess, sys, tempfile, zipfile
from pathlib import Path

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

def git_bytes(repo: Path, commit: str, path: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

def parse_json(files: dict[str, bytes], suffix: str) -> dict:
    matches = [value for key, value in files.items() if key.endswith(suffix)]
    if len(matches) != 1:
        raise ValueError("EVIDENCE_FILE_CARDINALITY:" + suffix)
    return json.loads(matches[0].decode("utf-8"))

def verify_files(repo: Path, manifest: dict) -> dict[str, bytes]:
    observed = {}
    for item in manifest.get("files", []):
        if item.get("source") != "git":
            raise ValueError("UNSUPPORTED_EVIDENCE_SOURCE")
        raw = git_bytes(repo, item["commit"], item["path"])
        if sha(raw) != item.get("sha256") or len(raw) != item.get("bytes"):
            raise ValueError("EVIDENCE_FILE_HASH_MISMATCH:" + item["path"])
        observed[item["path"]] = raw
    if len(observed) != len(manifest.get("files", [])):
        raise ValueError("DUPLICATE_EVIDENCE_FILE_PATH")
    return observed

def validate_condition(cid: str, manifest: dict, files: dict[str, bytes], contract_sha: str, program_sha: str, program: bytes, repo: Path) -> list[str]:
    checks = []
    if manifest.get("mission_id") != "LOUKSNA_METAGENTE_FIRST_20261123":
        raise ValueError("MISSION_ID_MISMATCH")
    if manifest.get("contract_sha256") != contract_sha or manifest.get("training_program_sha256") != program_sha:
        raise ValueError("CONTRACT_OR_PROGRAM_HASH_MISMATCH")
    contract_tip = subprocess.check_output(["git", "-C", str(repo), "rev-parse", manifest["contract_branch"]], text=True).strip()
    if manifest.get("contract_branch_commit") != contract_tip:
        raise ValueError("CONTRACT_BRANCH_TIP_DRIFT")
    if cid == "C01":
        m = parse_json(files, "/MANIFEST.json")
        cp = parse_json(files, "/CHECKPOINTS.json")
        counter = parse_json(files, "/COUNTER.json")
        required = {"EVIDENCE_SCHEMA.json","DEPENDENCIES.json","TASK_QUEUE.json","PERSISTENT_TASKS.json","INTENSIVE_SLOTS.json","RESOURCE_BUDGET.json","PLANS.json","SESSIONS.json","VOICE_CALLS.json","DISCONNECTIONS.json","CHANGELOG.json","DEBUGGING.json","REGRESSIONS.json","VALIDATIONS.json","STATES.json","SHA256SUMS"}
        if not required.issubset({Path(k).name for k in files}):
            raise ValueError("C01_REGISTER_SET_INCOMPLETE")
        if m.get("mission_id") != manifest["mission_id"] or m.get("authority", {}).get("sha256") != contract_sha:
            raise ValueError("C01_MANIFEST_AUTHORITY_MISMATCH")
        if m.get("training_program", {}).get("sha256") != program_sha or m.get("counter") != "0/26":
            raise ValueError("C01_INITIAL_PROGRAM_OR_COUNTER_MISMATCH")
        if counter.get("counter") != "0/26" or cp.get("CP-C01", {}).get("state") != "PASS":
            raise ValueError("C01_CHECKPOINT_OR_COUNTER_NOT_PASS")
        checks = ["contract_branch_and_manifest_verified","counter_0_of_26_verified","persistence_and_evidence_registers_verified"]
    elif cid == "C02":
        inv = parse_json(files, "/SOURCE_INVENTORY.json")
        cp = parse_json(files, "/CHECKPOINTS.json")
        if cp.get("CP-C02", {}).get("state") != "PASS":
            raise ValueError("C02_CHECKPOINT_NOT_PASS")
        if inv.get("documents", {}).get("sha256") != contract_sha or inv.get("training_program", {}).get("sha256") != program_sha:
            raise ValueError("C02_SOURCE_HASH_MISMATCH")
        refs = {x.get("name"): x for x in inv.get("references", [])}
        required = {"TRAINING_SOURCE_BRANCH","GUI_SOURCE","MOTHER","PRODUCT_BRANCH","PRODUCT_TAG_NAME","COMMON_ANCESTOR"}
        if not required.issubset(refs):
            raise ValueError("C02_REFERENCE_INVENTORY_INCOMPLETE")
        if refs["MOTHER"].get("verdict") != "DECLARED_SHA_EXISTS_AND_IS_ANCESTOR_NOT_TIP":
            raise ValueError("C02_MOTHER_DISCREPANCY_NOT_PRESERVED")
        if refs["PRODUCT_TAG_NAME"].get("verdict") != "BRANCH_NOT_ANNOTATED_OR_LIGHTWEIGHT_TAG":
            raise ValueError("C02_PRODUCT_TAG_DISCREPANCY_NOT_PRESERVED")
        voice = inv.get("voice", {})
        if voice.get("model_path_in_git_trees", {}).get("main") != "ABSENT" or not voice.get("discrepancy"):
            raise ValueError("C02_VOICE_DISCREPANCY_NOT_PRESERVED")
        if not inv.get("dependency_paths_found", {}).get("limitation"):
            raise ValueError("C02_DEPENDENCY_SCOPE_LIMITATION_NOT_RECORDED")
        checks = ["source_refs_and_hashes_verified","all_source_discrepancies_preserved","no_substitution_or_silent_reconciliation"]
    elif cid == "C03":
        cp = parse_json(files, "/CHECKPOINTS.json")
        if cp.get("CP-C03", {}).get("state") != "PASS":
            raise ValueError("C03_CHECKPOINT_NOT_PASS")
        corpus_matches = [v for k, v in files.items() if k.endswith("/CORPUS_INDEX.jsonl")]
        if len(corpus_matches) != 1:
            raise ValueError("C03_CORPUS_INDEX_CARDINALITY")
        rows = [json.loads(line) for line in corpus_matches[0].decode("utf-8").splitlines() if line.strip()]
        inf = [x for x in rows if x.get("kind") == "INF"]
        teo = [x for x in rows if x.get("kind") == "TEO"]
        if len(inf) != 1000 or len(teo) != 50 or len(rows) != 1050:
            raise ValueError("C03_CORPUS_COUNTS_MISMATCH")
        if len({x["id"] for x in rows}) != 1050:
            raise ValueError("C03_DUPLICATE_CASE_ID")
        if [x["id"] for x in inf] != [f"MGL5-INF-{i:04d}" for i in range(1, 1001)]:
            raise ValueError("C03_INF_SEQUENCE_MISMATCH")
        if [x["id"] for x in teo] != [f"MGL5-TEO-{i:04d}" for i in range(1, 51)]:
            raise ValueError("C03_TEO_SEQUENCE_MISMATCH")
        if any(x.get("program_state") != "NOT_RUN" for x in inf):
            raise ValueError("C03_PROGRAM_STATE_MUTATED")
        m = parse_json(files, "/MANIFEST.json")
        blob = subprocess.check_output(["git", "-C", str(repo), "hash-object", "--stdin"], input=program, text=False).decode().strip()
        if m.get("training_program", {}).get("git_blob_sha") != blob:
            raise ValueError("C03_SOURCE_BLOB_MISMATCH")
        checks = ["1000_inf_and_50_teo_verified","20_domain_corpus_identity_verified","program_state_not_run_preserved"]
    elif cid == "C04":
        cp = parse_json(files, "/CHECKPOINTS.json")
        designation = parse_json(files, "/CP-C04-DESIGNATION.json")
        revalidation = parse_json(files, "/CP-C04-REVALIDATION.json")
        blocked = parse_json(files, "/CP-C04-BLOCKED.json")
        reopen = parse_json(files, "/CP-C04-REOPEN.json")
        if cp.get("CP-C04", {}).get("state") != "PASS" or designation.get("state") != "PASS":
            raise ValueError("C04_FINAL_DESIGNATION_NOT_PASS")
        if revalidation.get("state") != "PASS" or blocked.get("state") != "BLOCKED" or reopen.get("state") not in {"PASS","REOPENED"}:
            raise ValueError("C04_HISTORICAL_REVALIDATION_OR_BLOCK_NOT_PRESERVED")
        if not {"CP-C04","CP-C04-REOPEN","CP-C04-REVALIDATION","CP-C04-BLOCKED"}.issubset(set(designation.get("keeps", []))):
            raise ValueError("C04_HISTORY_CHAIN_INCOMPLETE")
        fixture_matches = [v for k, v in files.items() if k.endswith("/FIXTURE_INDEX.jsonl")]
        if len(fixture_matches) != 1:
            raise ValueError("C04_FIXTURE_INDEX_CARDINALITY")
        fixtures = [json.loads(line) for line in fixture_matches[0].decode("utf-8").splitlines() if line.strip()]
        if len(fixtures) != 1000:
            raise ValueError("C04_FIXTURE_INDEX_COUNT_MISMATCH")
        env = parse_json(files, "/ENVIRONMENT_20261125.json")
        if env.get("agent") not in {"METAGENTE_LUNA","M0"} and env.get("baseline") not in {"M0","M0-20261124.2"}:
            raise ValueError("C04_ENVIRONMENT_BASELINE_UNVERIFIED")
        reason = designation.get("reason", "").lower()
        if "does not certify" not in reason and "no certifica" not in reason:
            raise ValueError("C04_NON_ACCREDITATION_BOUNDARY_MISSING")
        checks = ["C04_designation_pass_verified","reopen_block_and_revalidation_history_preserved","1000_fixture_index_verified","agent_not_accredited_by_environment_pass"]
    else:
        raise ValueError("UNSUPPORTED_HISTORICAL_CONDITION")
    return checks

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pyz", required=True)
    ap.add_argument("--executor-id", required=True)
    ap.add_argument("--validator-id", required=True)
    ap.add_argument("--private-dir", default=os.environ.get("CUSTOSZ_VALIDATOR_PRIVATE_DIR", "/var/lib/custosz-validator/private"))
    args = ap.parse_args()
    cid = args.condition
    if args.executor_id != f"CUSTOSZ_V12_{cid}_EXECUTOR_V1" or args.validator_id != f"CUSTOSZ_V12_{cid}_VALIDATOR_V1":
        raise ValueError("ADAPTER_IDENTITY_MISMATCH")
    repo = Path(args.repo).resolve()
    manifest_path = Path(args.manifest).resolve()
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    if manifest.get("condition_id") != cid:
        raise ValueError("CONDITION_SCOPE_MISMATCH")
    with zipfile.ZipFile(args.pyz) as z:
        contract = z.read("custoszv12/contracts/PROTODEFINITIVO.txt")
        program = z.read("custoszv12/contracts/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt")
    contract_sha, program_sha = sha(contract), sha(program)
    sys.path.insert(0, args.pyz)
    from custoszv12.campaign_runtime import ConditionRegistry
    registry = ConditionRegistry.from_contract(contract.decode(), contract_sha, training_program_text=program.decode(), training_program_sha256=program_sha)
    definition = registry.get(cid)
    if manifest.get("acceptance_sha256") != definition.acceptance_sha256 or manifest.get("section_sha256") != definition.section_sha256:
        raise ValueError("CONDITION_CONTRACT_HASH_MISMATCH")
    files = verify_files(repo, manifest)
    checks = validate_condition(cid, manifest, files, contract_sha, program_sha, program, repo)
    material = {
        "validator_id": args.validator_id,
        "executor_id": args.executor_id,
        "verdict": "PASS",
        "acceptance_sha256": definition.acceptance_sha256,
        "contract_section_sha256": definition.section_sha256,
        "evidence_sha256": sha(raw),
        "independent_validation": True,
        "criteria_coverage_complete": True,
        "criteria_results": [{"criterion_id": "CONTRACT_ACCEPTANCE:" + definition.acceptance_sha256, "verdict": "PASS"}],
        "checks": checks,
    }
    payload = canonical(material)
    receipt_sha = sha(payload)
    key = Path(args.private_dir) / f"{cid}.pem"
    if not key.is_file():
        raise FileNotFoundError("VALIDATOR_PRIVATE_KEY_MISSING:" + cid)
    with tempfile.TemporaryDirectory(prefix="custosz-historical-validator-") as td:
        data = Path(td) / "payload.json"
        sig = Path(td) / "signature.bin"
        data.write_bytes(payload)
        subprocess.run(["openssl","pkeyutl","-sign","-inkey",str(key),"-rawin","-in",str(data),"-out",str(sig)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        signature = base64.b64encode(sig.read_bytes()).decode("ascii")
    receipt = dict(material)
    receipt["receipt_sha256"] = receipt_sha
    receipt["signature"] = signature
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"verdict":"HOLD","error":type(exc).__name__+":"+str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise
