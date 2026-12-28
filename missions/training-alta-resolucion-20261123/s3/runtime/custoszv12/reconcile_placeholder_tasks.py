#!/usr/bin/env python3
"""Audited cancellation of obsolete, unapproved pre-plan placeholder tasks."""
from __future__ import annotations
import argparse, collections, hashlib, json, os, pathlib, re, sqlite3, sys, datetime
REPO=pathlib.Path(os.environ.get("CUSTOSZ_REPO_ROOT","/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222")).resolve()
S3=REPO/"missions/training-alta-resolucion-20261123/s3"
sys.path.insert(0,str(S3/"runtime")); sys.path.insert(0,str(S3/"runtime/custoszv12")); sys.path.insert(0,str(S3/"src")); sys.path.insert(0,str(S3/"scripts"))
import c05_v12_campaign as worker
from custoszv11.crfu.durable_store import DurableMissionStore
from custoszv12.campaign_runtime import CampaignController, AttemptRegistry
DB=pathlib.Path(os.environ.get("CUSTOSZ_DB","/var/lib/custosz/custoszv12.sqlite3"))
def sha(b:bytes)->str: return hashlib.sha256(b).hexdigest()
def canonical(v)->bytes: return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--apply",action="store_true")
    args=p.parse_args()
    zf,contract,contract_sha,program,program_sha,registry=worker.load_sources()
    preflight=worker.preflight()
    if preflight.get("status")!="PASS": raise RuntimeError("C05_PREFLIGHT_NOT_PASS")
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row
    lease=dict(con.execute("SELECT * FROM v11_leases WHERE mission_id=?",(worker.MISSION_ID,)).fetchone())
    con.close()
    store=DurableMissionStore(str(DB))
    ctrl=CampaignController(store,worker.CAMPAIGN_ID,worker.MISSION_ID,lease["owner_id"],int(lease["fencing_token"]),registry)
    states={r["condition_id"]:r["state"] for r in ctrl.status()["conditions"]}
    if states.get("C05")!="PASS" or states.get("C16")!="BLOCKED":
        raise RuntimeError("SEQUENTIAL_CONDITION_STATE_GUARD_FAILED")
    audit=AttemptRegistry(ctrl).audit_c08_closure()
    if audit.get("closure_complete") is not True or audit.get("all_cases_pass") is not True:
        raise RuntimeError("C05_ATTEMPT_CHAIN_NOT_CLOSED")
    reports=S3/"reports"
    pending=json.loads((reports/"C05_PENDING_INDIVIDUAL_CASE_IDS_20261222_V4.json").read_text())
    pending_ids={x["case_id"] for x in pending["records"]}
    plans={x["CASE_ID"]:x for x in worker.read_jsonl(worker.PLAN_FILE)}
    source={x["case_id"]:x for x in worker.read_jsonl(worker.SOURCE_PLAN_FILE)}
    plan_sha=worker.sha_file(worker.PLAN_FILE); source_sha=worker.sha_file(worker.SOURCE_PLAN_FILE)
    coverage_sha=worker.sha_file(worker.PLAN_COVERAGE_FILE)
    with store._connect() as db:
        tasks=[dict(x) for x in db.execute("SELECT * FROM v12_tasks WHERE campaign_id=? AND state='PENDING' ORDER BY created_at,task_id",(worker.CAMPAIGN_ID,))]
        attempts=[dict(x) for x in db.execute("SELECT attempt_id,case_id,state,supersedes_attempt_id FROM v12_attempts WHERE campaign_id=? AND condition_id='C05'",(worker.CAMPAIGN_ID,))]
    # Reconstruct the unique terminal leaf for each case.
    children=collections.defaultdict(list)
    roots=collections.defaultdict(list)
    for x in attempts:
        if x["supersedes_attempt_id"]: children[x["supersedes_attempt_id"]].append(x)
        else: roots[x["case_id"]].append(x)
    leaves={}
    for case_id, chain_roots in roots.items():
        if len(chain_roots)!=5: raise RuntimeError("C05_ATTEMPT_ROOT_COUNT_INVALID:"+case_id)
        terminal_states=[]
        for root in chain_roots:
            cur=root; seen=set()
            while children.get(cur["attempt_id"]):
                if cur["attempt_id"] in seen or len(children[cur["attempt_id"]])!=1: raise RuntimeError("C05_ATTEMPT_CHAIN_INVALID:"+case_id)
                seen.add(cur["attempt_id"]); cur=children[cur["attempt_id"]][0]
            terminal_states.append(cur["state"])
        leaves[case_id]="PASS" if terminal_states and all(x=="PASS" for x in terminal_states) else "NONPASS"
    targets=[]
    for task in tasks:
        if not task["plan_id"].startswith("HOLD_SOURCE_PLAN_REQUIRED:"):
            raise RuntimeError("UNEXPECTED_PENDING_TASK_PRESENT:"+task["task_id"])
        parts=task["plan_id"].split(":")
        if len(parts)!=3: raise RuntimeError("PLACEHOLDER_PLAN_ID_INVALID")
        case_id=parts[1]
        if not task["plan_sha256"] or parts[2]!=task["plan_sha256"][:12]:
            raise RuntimeError("PLACEHOLDER_TASK_PLAN_HASH_BINDING_INVALID:"+task["task_id"])
        if case_id not in pending_ids or case_id not in plans or case_id not in source:
            raise RuntimeError("PLACEHOLDER_CASE_PLAN_BINDING_MISSING:"+case_id)
        if leaves.get(case_id)!="PASS":
            raise RuntimeError("PLACEHOLDER_CASE_NOT_CLOSED_PASS:"+case_id)
        typed_plan_sha=hashlib.sha256(canonical(plans[case_id])).hexdigest()
        # Preserve the old placeholder identity and separately bind its replacement
        # source-backed typed plan to the reconciliation event.
        evidence=sha(canonical({"task_id":task["task_id"],"old_plan_id":task["plan_id"],
            "old_plan_sha256":task["plan_sha256"],"case_id":case_id,"terminal_attempt_state":leaves[case_id],
            "typed_plan_sha256":typed_plan_sha,"plan_file_sha256":plan_sha,
            "source_plan_file_sha256":source_sha,"coverage_sha256":coverage_sha}))
        targets.append((task,case_id,evidence))
    if len(targets)!=349 or len({x[1] for x in targets})!=349:
        raise RuntimeError("PLACEHOLDER_POPULATION_COUNT_OR_UNIQUENESS_MISMATCH")
    if not args.apply:
        print(json.dumps({"status":"DRY_RUN_PASS","pending_placeholders":len(targets),"unique_cases":len({x[1] for x in targets}),"all_case_chains_pass":True,"plan_file_sha256":plan_sha,"source_plan_file_sha256":source_sha,"coverage_sha256":coverage_sha},ensure_ascii=False))
        return
    db=ctrl._tx()
    try:
        for task,case_id,evidence in targets:
            row=db.execute("SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE task_id=? AND campaign_id=?",(task["task_id"],worker.CAMPAIGN_ID)).fetchone()
            if not row or row["state"]!="PENDING" or row["plan_id"]!=task["plan_id"] or row["plan_sha256"]!=task["plan_sha256"]:
                raise RuntimeError("PLACEHOLDER_TASK_COMPARE_AND_SWAP_FAILED:"+task["task_id"])
            payload={"task_id":task["task_id"],"plan_id":task["plan_id"],"plan_sha256":task["plan_sha256"],
                "case_id":case_id,"reason":"SUPERSEDED_BY_SOURCE_BOUND_TYPED_PLAN_V16_AND_C05_C08_CLOSURE_PASS",
                "evidence_sha256":evidence,"typed_plan_file_sha256":plan_sha,
                "source_plan_file_sha256":source_sha,"coverage_sha256":coverage_sha}
            db.execute("UPDATE v12_tasks SET state='CANCELLED',slot=NULL,updated_at=? WHERE task_id=? AND state='PENDING'",
                (datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z"),task["task_id"]))
            store._insert_event(db,worker.MISSION_ID,"V12_OBSOLETE_TASK_CANCELLED","PENDING","CANCELLED",payload)
        db.commit()
    except Exception:
        db.rollback(); raise
    finally: db.close()
    integrity=store.verify_integrity()
    with store._connect() as db:
        remain=db.execute("SELECT COUNT(*) FROM v12_tasks WHERE campaign_id=? AND state='PENDING'",(worker.CAMPAIGN_ID,)).fetchone()[0]
        cancelled=db.execute("SELECT COUNT(*) FROM v12_tasks WHERE campaign_id=? AND plan_id LIKE 'HOLD_SOURCE_PLAN_REQUIRED:%' AND state='CANCELLED'",(worker.CAMPAIGN_ID,)).fetchone()[0]
    if integrity.get("status")!="PASS" or remain!=0 or cancelled!=349:
        raise RuntimeError("POST_RECONCILIATION_VALIDATION_FAILED")
    print(json.dumps({"status":"RECONCILED","cancelled_obsolete_placeholders":cancelled,"pending_tasks_remaining":remain,"journal_integrity":integrity["status"],"c05_closure":audit["closure_complete"]},ensure_ascii=False))
if __name__=="__main__": main()
