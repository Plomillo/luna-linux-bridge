#!/usr/bin/env python3
"""Reconcile V4 C01-C04 gates against the authoritative append-only checkpoint branch."""
from __future__ import annotations
import argparse, hashlib, json, subprocess
from pathlib import Path

MISSION = "missions/LOUKSNA_METAGENTE_FIRST_20261123"
CONTRACT_REF = "refs/remotes/origin/contract/louksna-metagente-26-20261123"
TRAINING_REF = "refs/remotes/origin/training/metagente-luna-alta-resolucion-20261123"
SOURCE_REF = "refs/remotes/origin/feat/metagente-luna-1000-casos-alta-resolucion"
GUI_REF = "refs/remotes/origin/work/louksna-zona-directiva-v0.3-functional-20261006"
MOTHER_REF = "refs/remotes/origin/automation/mtls-evidence-gate-20261013"
PRODUCT_REF = "refs/remotes/origin/work/luna-v3-reconstruction-20261119"
TAG_BRANCH_REF = "refs/remotes/origin/work/luna-v3-phase0-reference-freeze-20261119"
EXPECTED_C01_C03 = "7608be11b7d3feadb81f6863e3b00c8d4576b11b"
EXPECTED_M0 = "5876962e97629520aaf8aa180b53387432ab0b19"
EXPECTED_M1 = "4c16104e3ec4565e1b0cd0896b9ba7e7675a0161"
EXPECTED_C04_EVIDENCE = "ef9a003ab1285f39b9c324858df250e5ad92197a"
EXPECTED_PROTOCOL_BLOB = "c40ca28ef8e515b25c8d8c6b035d4e0a8eebe2bf"
EXPECTED_PROGRAM_BLOB = "c259b6bca37fdfc9711ffda07b3e388e3b9774ff"
EXPECTED_PROGRAM_SHA256 = "f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"

def run_git(*args: str, check: bool = True) -> str:
    result = subprocess.run(["git", *args], check=False, capture_output=True)
    if check and result.returncode:
        raise SystemExit("GIT_EVIDENCE_FAILURE: " + result.stderr.decode("utf-8", "replace").strip())
    return result.stdout.decode("utf-8", "replace").strip()

def git_bytes(spec: str) -> bytes:
    result = subprocess.run(["git", "show", spec], check=False, capture_output=True)
    if result.returncode:
        raise SystemExit("MISSING_GIT_EVIDENCE: " + spec)
    return result.stdout

def is_ancestor(ancestor: str, descendant: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", ancestor, descendant], check=False).returncode == 0

def validate_checkpoint_records(manifest: dict, counter: dict, checkpoints: dict, cp_files: dict, ancestry: dict) -> dict:
    required = ["C01", "C02", "C03", "C04"]
    if manifest.get("mission_id") != "LOUKSNA_METAGENTE_FIRST_20261123":
        raise ValueError("contract mission identity mismatch")
    if manifest.get("authority", {}).get("git_blob_sha") != EXPECTED_PROTOCOL_BLOB:
        raise ValueError("normative protocol blob mismatch")
    if counter.get("counter") != "4/26" or counter.get("passed") != required:
        raise ValueError("append-only counter does not record C01-C04 as the first four PASS conditions")
    if counter.get("evidence_commit") != EXPECTED_C01_C03:
        raise ValueError("counter evidence commit mismatch")
    for condition in required[:3]:
        record = cp_files.get(condition)
        checkpoint = checkpoints.get("CP-" + condition, {})
        if not isinstance(record, dict) or record.get("state") != "PASS":
            raise ValueError(condition + " checkpoint file is not PASS")
        if checkpoint.get("state") != "PASS" or checkpoint.get("evidence_commit") != EXPECTED_C01_C03:
            raise ValueError(condition + " ledger checkpoint does not bind the recorded PASS")
        if record.get("evidence_commit") != EXPECTED_C01_C03 or not ancestry.get(condition, False):
            raise ValueError(condition + " checkpoint commit is not bound to the current contract ref")
    c04 = cp_files.get("C04-DESIGNATION")
    latest = checkpoints.get("CP-C04-DESIGNATION", {})
    if not isinstance(c04, dict) or c04.get("state") != "PASS" or latest.get("state") != "PASS":
        raise ValueError("C04 lacks its later PASS designation checkpoint")
    if latest.get("evidence_commit") != EXPECTED_C04_EVIDENCE or c04.get("evidence_commit") != EXPECTED_C04_EVIDENCE:
        raise ValueError("C04 designation evidence commit mismatch")
    if c04.get("m1_commit") != EXPECTED_M1:
        raise ValueError("C04 designated M1 commit mismatch")
    preserved = c04.get("keeps", [])
    if not {"CP-C04", "CP-C04-REOPEN", "CP-C04-REVALIDATION", "CP-C04-BLOCKED"}.issubset(set(preserved)):
        raise ValueError("C04 designation does not preserve historical reopen/revalidation/block records")
    for key, expected in (("CP-C04-REOPEN", "REOPENED"), ("CP-C04-REVALIDATION", "PASS"), ("CP-C04-BLOCKED", "BLOCKED")):
        if checkpoints.get(key, {}).get("state") != expected:
            raise ValueError("historical C04 record missing or altered: " + key)
    if not ancestry.get("C04_M0_TO_M1", False) or not ancestry.get("C04_M1_TO_TRAINING", False) or not ancestry.get("C04_DESIGNATION_EVIDENCE_TO_M1", False):
        raise ValueError("C04 M0/M1 execution lineage is not proven on the training ref")
    return {condition: {"status":"PASS","checkpoint":"CP-"+condition if condition!="C04" else "CP-C04-DESIGNATION",
                        "evidence_commit":EXPECTED_C01_C03 if condition!="C04" else EXPECTED_C04_EVIDENCE}
            for condition in required}

def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument("--contract-ref",default=CONTRACT_REF); p.add_argument("--main-ref",default="refs/remotes/origin/main")
    p.add_argument("--training-ref",default=TRAINING_REF); p.add_argument("--training-source-ref",default=SOURCE_REF)
    p.add_argument("--gui-ref",default=GUI_REF); p.add_argument("--mother-ref",default=MOTHER_REF)
    p.add_argument("--product-ref",default=PRODUCT_REF); p.add_argument("--tag-branch-ref",default=TAG_BRANCH_REF)
    p.add_argument("--output",required=True,type=Path); a=p.parse_args()
    def read_json(ref,path): return json.loads(git_bytes(f"{ref}:{path}").decode("utf-8"))
    prefix=MISSION+"/"
    manifest=read_json(a.contract_ref,prefix+"MANIFEST.json")
    counter=read_json(a.contract_ref,prefix+"COUNTER.json")
    checkpoints=read_json(a.contract_ref,prefix+"CHECKPOINTS.json")
    cp_files={k:read_json(a.contract_ref,prefix+v) for k,v in {
        "C01":"CP-C01.json","C02":"CP-C02.json","C03":"CP-C03.json","C04-DESIGNATION":"CP-C04-DESIGNATION.json"}.items()}
    inventory=read_json(a.contract_ref,prefix+"SOURCE_INVENTORY.json")
    contract_blob=run_git("rev-parse",f"{a.contract_ref}:PROTODEFINITIVO.txt")
    main_blob=run_git("rev-parse",f"{a.main_ref}:PROTODEFINITIVO.txt")
    if contract_blob!=EXPECTED_PROTOCOL_BLOB or main_blob!=EXPECTED_PROTOCOL_BLOB:
        raise SystemExit("NORMATIVE_PROTOCOL_DRIFT: contract and main must retain the frozen protocol blob")
    program_path="PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    program=git_bytes(f"{a.training_source_ref}:{program_path}")
    program_blob=run_git("rev-parse",f"{a.training_source_ref}:{program_path}")
    if program_blob!=EXPECTED_PROGRAM_BLOB or hashlib.sha256(program).hexdigest()!=EXPECTED_PROGRAM_SHA256:
        raise SystemExit("TRAINING_SOURCE_DRIFT: source program blob/hash mismatch")
    refs={name:run_git("rev-parse",ref) for name,ref in {
        "contract":a.contract_ref,"main":a.main_ref,"training_source":a.training_source_ref,
        "training_execution":a.training_ref,"gui":a.gui_ref,"mother":a.mother_ref,
        "product":a.product_ref,"tag_branch":a.tag_branch_ref}.items()}
    declared_mother=next((x.get("declared") for x in inventory.get("references",[]) if x.get("name")=="MOTHER"),None)
    if not declared_mother or not is_ancestor(declared_mother,a.mother_ref):
        raise SystemExit("C02_MOTHER_LINEAGE_INVALID: declared mother SHA is not an ancestor of current branch")
    ancestry={"C01":is_ancestor(EXPECTED_C01_C03,a.contract_ref),
        "C02":is_ancestor(EXPECTED_C01_C03,a.contract_ref),"C03":is_ancestor(EXPECTED_C01_C03,a.contract_ref),
        "C04_M0_TO_M1":is_ancestor(EXPECTED_M0,EXPECTED_M1),
        "C04_M1_TO_TRAINING":is_ancestor(EXPECTED_M1,a.training_ref),
        "C04_DESIGNATION_EVIDENCE_TO_M1":is_ancestor(EXPECTED_C04_EVIDENCE,EXPECTED_M1)}
    for commit in (EXPECTED_C01_C03,EXPECTED_M0,EXPECTED_M1,EXPECTED_C04_EVIDENCE,declared_mother):
        run_git("cat-file","-e",commit+"^{commit}")
    statuses=validate_checkpoint_records(manifest,counter,checkpoints,cp_files,ancestry)
    checkpoint_sha={k:hashlib.sha256(git_bytes(f"{a.contract_ref}:{prefix+path}")).hexdigest()
        for k,path in {"C01":"CP-C01.json","C02":"CP-C02.json","C03":"CP-C03.json","C04":"CP-C04-DESIGNATION.json"}.items()}
    report={"schema":"louksna.uf.v4.prerequisite-reconciliation.v1","result":"PASS",
        "authority":"contract/louksna-metagente-26-20261123","contract_branch_head":refs["contract"],
        "protocol_blob":contract_blob,"training_program_blob":program_blob,"training_program_sha256":EXPECTED_PROGRAM_SHA256,
        "source_refs":refs,"source_inventory_mother_declared_sha":declared_mother,"ancestry":ancestry,
        "prerequisites":statuses,"checkpoint_sha256":checkpoint_sha,
        "C04_scope_note":"C04 PASS is environment/agent baseline designation only; M0 remains 20 PASS / 980 FAIL and this does not accredit the agent or certify C08.",
        "historical_c05_run":{"run_id":46523281622,"url":"https://github.com/Plomillo/luna-linux-bridge/actions/runs/46523281622",
            "conclusion":"success","artifact_id":15429425063,"artifact_sha256":"49f6a3a500da15c4d0c2c5f3a6f7aa0d7c60aac6be33452f039f8668f42df4e2",
            "authentic_results":163,"not_run":837,"C05":"NOT_PASSED"},
        "resume_import_required_before_dispatch":True,"certification":"NOT_GRANTED"}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.output.exists(): raise SystemExit("APPEND_ONLY_VIOLATION: refusing to overwrite prerequisite report")
    a.output.write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"result":"PASS","prerequisites":{k:v["status"] for k,v in statuses.items()},
        "source_refs":refs,"historical_C05":"163_PASS_837_NOT_RUN","resume_import_required":True,
        "certification":"NOT_GRANTED"},sort_keys=True))
if __name__=="__main__": main()
