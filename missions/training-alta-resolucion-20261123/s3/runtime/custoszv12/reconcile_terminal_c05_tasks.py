#!/usr/bin/env python3
"""Close only superseded failed/blocked C05 task records after proven PASS leaf chains."""
from __future__ import annotations
import argparse,collections,hashlib,json,os,pathlib,sqlite3,datetime,sys
ROOT=pathlib.Path(os.environ.get("CUSTOSZ_REPO_ROOT","/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222"))
S3=ROOT/"missions/training-alta-resolucion-20261123/s3"
sys.path.insert(0,str(S3/"runtime"));sys.path.insert(0,str(S3/"runtime/custoszv12"));sys.path.insert(0,str(S3/"src"));sys.path.insert(0,str(S3/"scripts"))
import c05_v12_campaign as worker
from custoszv11.crfu.durable_store import DurableMissionStore
from custoszv12.campaign_runtime import CampaignController,AttemptRegistry
DB=pathlib.Path(os.environ.get("CUSTOSZ_DB","/var/lib/custosz/custoszv12.sqlite3"))
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def main():
 p=argparse.ArgumentParser();p.add_argument("--apply",action="store_true");a=p.parse_args()
 _,_,_,_,_,registry=worker.load_sources()
 con=sqlite3.connect(DB);con.row_factory=sqlite3.Row
 lease=dict(con.execute("select * from v11_leases where mission_id=?",(worker.MISSION_ID,)).fetchone())
 tasks=[dict(x) for x in con.execute("select * from v12_tasks where campaign_id=? and state in ('BLOCKED','FAILED') and plan_id like 'C05_CASE:%' order by created_at",(worker.CAMPAIGN_ID,))]
 atts=[dict(x) for x in con.execute("select attempt_id,case_id,state,execution_kind,supersedes_attempt_id from v12_attempts where campaign_id=? and condition_id='C05'",(worker.CAMPAIGN_ID,))]
 con.close()
 store=DurableMissionStore(str(DB))
 ctrl=CampaignController(store,worker.CAMPAIGN_ID,worker.MISSION_ID,lease["owner_id"],int(lease["fencing_token"]),registry)
 audit=AttemptRegistry(ctrl).audit_c08_closure()
 if audit.get("closure_complete") is not True:raise RuntimeError("C05_C08_CLOSURE_NOT_PASS")
 by={}
 for x in atts:by.setdefault(x["case_id"],[]).append(x)
 for task in tasks:
  parts=task["plan_id"].split(":")
  if len(parts)<3:raise RuntimeError("C05_TASK_PLAN_ID_INVALID:"+task["task_id"])
  case_id=parts[1]
  rows=by.get(case_id,[])
  if not rows:raise RuntimeError("C05_TASK_CASE_HAS_NO_ATTEMPT:"+case_id)
  children=collections.defaultdict(list)
  for x in rows:
   if x["supersedes_attempt_id"]:children[x["supersedes_attempt_id"]].append(x)
  roots=[x for x in rows if not x["supersedes_attempt_id"]]
  if len(roots)!=5:raise RuntimeError("C05_TASK_CASE_ROOTS_INVALID:"+case_id)
  leaves=[]
  for root in roots:
   cur=root;seen=set()
   while children.get(cur["attempt_id"]):
    if cur["attempt_id"] in seen or len(children[cur["attempt_id"]])!=1:raise RuntimeError("C05_TASK_CASE_CHAIN_INVALID:"+case_id)
    seen.add(cur["attempt_id"]);cur=children[cur["attempt_id"]][0]
   leaves.append(cur)
  if not all(x["state"]=="PASS" for x in leaves):raise RuntimeError("C05_TASK_CASE_NOT_CLOSED:"+case_id)
  task["_evidence_sha256"]=sha(canon({"task_id":task["task_id"],"case_id":case_id,"state":task["state"],"plan_sha256":task["plan_sha256"],"case_chain_terminal_states":[x["state"] for x in leaves],"c05_closure":True}))
 if len(tasks)!=49:raise RuntimeError("C05_TERMINAL_TASK_COUNT_MISMATCH:"+str(len(tasks)))
 if not a.apply:
  print(json.dumps({"status":"DRY_RUN_PASS","tasks":len(tasks),"cases":len({x["plan_id"].split(":")[1] for x in tasks}),"c05_closure":True},ensure_ascii=False));return
 db=ctrl._tx()
 try:
  for task in tasks:
   cur=db.execute("select state,plan_id,plan_sha256 from v12_tasks where task_id=? and campaign_id=?",(task["task_id"],worker.CAMPAIGN_ID)).fetchone()
   if not cur or cur["state"]!=task["state"] or cur["plan_id"]!=task["plan_id"] or cur["plan_sha256"]!=task["plan_sha256"]:
    raise RuntimeError("C05_TASK_COMPARE_AND_SWAP_FAILED:"+task["task_id"])
   db.execute("update v12_tasks set state='CANCELLED',slot=NULL,updated_at=? where task_id=? and state=?",
      (datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z"),task["task_id"],task["state"]))
   store._insert_event(db,worker.MISSION_ID,"V12_C05_TASK_SUPERSEDED_AFTER_CLOSURE",task["state"],"CANCELLED",
      {"task_id":task["task_id"],"plan_id":task["plan_id"],"plan_sha256":task["plan_sha256"],"case_id":task["plan_id"].split(":")[1],"reason":"ALL_FIVE_REQUIRED_ATTEMPT_CHAINS_TERMINATE_PASS","evidence_sha256":task["_evidence_sha256"]})
  db.commit()
 except Exception:
  db.rollback();raise
 finally:db.close()
 integrity=store.verify_integrity()
 with store._connect() as db:
  remain=db.execute("select count(*) from v12_tasks where campaign_id=? and state in ('BLOCKED','FAILED') and plan_id like 'C05_CASE:%'",(worker.CAMPAIGN_ID,)).fetchone()[0]
 if integrity.get("status")!="PASS" or remain:raise RuntimeError("C05_TASK_CLOSURE_POSTCONDITION_FAILED")
 print(json.dumps({"status":"CLOSED","superseded_c05_tasks":len(tasks),"remaining_nonterminal_c05_case_tasks":remain,"journal_integrity":integrity["status"]},ensure_ascii=False))
if __name__=="__main__":main()
