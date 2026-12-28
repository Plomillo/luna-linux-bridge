"""Integrated product audit: state, source, evidence, persistence, and unresolved defects."""
from __future__ import annotations
import hashlib,json,pathlib,sqlite3,subprocess,time
from typing import Any
class IntegrationAuditor:
 def __init__(self,*,repo_root:str|pathlib.Path,db_path:str|pathlib.Path,expected_branch:str):
  self.repo=pathlib.Path(repo_root).resolve();self.db=pathlib.Path(db_path);self.branch=expected_branch
 def audit(self,*,component_paths:list[str],required_conditions:list[str],smoke_test_report:str|pathlib.Path|None=None)->dict:
  problems=[];components={}
  for rel in component_paths:
   p=(self.repo/rel).resolve()
   try:p.relative_to(self.repo)
   except ValueError:problems.append("COMPONENT_PATH_ESCAPE:"+rel);continue
   components[rel]={"present":p.is_file(),"sha256":hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None}
   if not p.is_file():problems.append("COMPONENT_MISSING:"+rel)
  env=osenv={}
  env["branch"]=subprocess.run(["git","-C",str(self.repo),"branch","--show-current"],text=True,capture_output=True,check=True).stdout.strip()
  env["commit"]=subprocess.run(["git","-C",str(self.repo),"rev-parse","HEAD"],text=True,capture_output=True,check=True).stdout.strip()
  if env["branch"]!=self.branch:problems.append("BRANCH_DRIFT")
  c=sqlite3.connect(self.db);c.row_factory=sqlite3.Row
  try:
   integrity=c.execute("PRAGMA integrity_check").fetchone()[0]
   cond={r["condition_id"]:r["state"] for r in c.execute("SELECT condition_id,state FROM v12_conditions WHERE campaign_id='LOUKSNA_METAGENTE_FIRST_20261123'")}
   failures=[dict(r) for r in c.execute("SELECT failure_id,condition_id,state FROM v12_failures WHERE campaign_id='LOUKSNA_METAGENTE_FIRST_20261123' AND state!='CLOSED'")]
   live=[dict(r) for r in c.execute("SELECT task_id,plan_id,state FROM v12_tasks WHERE campaign_id='LOUKSNA_METAGENTE_FIRST_20261123' AND state IN ('ACTIVE','PENDING','PAUSED')")]
   outbox={r["status"]:r["n"] for r in c.execute("SELECT status,COUNT(*) n FROM v11_outbox GROUP BY status")}
  finally:c.close()
  for cid in required_conditions:
   if cond.get(cid)!="PASS":problems.append("CONDITION_NOT_PASS:"+cid)
  if integrity!="ok":problems.append("SQLITE_INTEGRITY_FAILED")
  if failures:problems.append("OPEN_FAILURES")
  if live:problems.append("LIVE_TASKS_REQUIRE_RECONCILIATION")
  smoke=None
  if smoke_test_report:
   p=pathlib.Path(smoke_test_report)
   smoke=json.loads(p.read_text())
   if smoke.get("status")!="PASS":problems.append("SMOKE_TESTS_NOT_PASS")
  evidence={"components":components,"git":env,"conditions":cond,"failures":failures,"live_tasks":live,
    "outbox":outbox,"sqlite_integrity":integrity,"smoke_tests":smoke}
  digest=hashlib.sha256(json.dumps(evidence,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
  return {"schema":"louksna.c24.integrated-audit.v1","status":"PASS" if not problems else "HOLD",
    "condition_id":"C24","generated_at":time.time(),"branch":env["branch"],"commit":env["commit"],
    "component_count":len(components),"condition_states":cond,"open_failure_count":len(failures),
    "live_task_count":len(live),"sqlite_integrity":integrity,"problems":problems,
    "evidence_sha256":digest,"evidence":evidence}
