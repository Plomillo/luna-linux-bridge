"""Versioned task plans and single-use explicit approvals."""
from __future__ import annotations
import hashlib,json,pathlib,sqlite3,time,uuid
from typing import Any
PLAN_FIELDS=("repository","branches","commit","objective","interpretation","architecture","diagnosis","scope","files","dependencies","tools","operations","tests","acceptance_criteria","checkpoints","resources","risks","repair_plan","recovery","termination")
def _canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
class ApprovalGate:
 def __init__(self,db_path:str|pathlib.Path,*,clock=time.time):
  self.path=pathlib.Path(db_path);self.path.parent.mkdir(parents=True,exist_ok=True);self.clock=clock
  with self._connect() as c:
   c.execute("""CREATE TABLE IF NOT EXISTS execution_plans(
    plan_id TEXT NOT NULL,version INTEGER NOT NULL,plan_json BLOB NOT NULL,plan_sha256 TEXT NOT NULL,
    state TEXT NOT NULL,created_at REAL NOT NULL,approved_by TEXT,approved_at REAL,execution_id TEXT,
    started_at REAL,finished_at REAL,result_sha256 TEXT,PRIMARY KEY(plan_id,version))""")
   c.execute("""CREATE TABLE IF NOT EXISTS plan_approval_events(
    event_id TEXT PRIMARY KEY,plan_id TEXT NOT NULL,version INTEGER NOT NULL,event TEXT NOT NULL,
    user_id TEXT NOT NULL,plan_sha256 TEXT NOT NULL,created_at REAL NOT NULL)""")
 def _connect(self):
  c=sqlite3.connect(self.path,timeout=15,isolation_level=None);c.row_factory=sqlite3.Row
  c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA synchronous=FULL");return c
 def create_plan(self,plan:dict[str,Any],*,plan_id:str|None=None,version:int=1)->dict:
  missing=[x for x in PLAN_FIELDS if x not in plan]
  if missing:raise ValueError("PLAN_FIELDS_MISSING:"+",".join(missing))
  if version<1:raise ValueError("PLAN_VERSION_INVALID")
  pid=plan_id or str(uuid.uuid4());raw=_canon(plan);digest=hashlib.sha256(raw).hexdigest()
  with self._connect() as c:
   c.execute("BEGIN IMMEDIATE")
   if c.execute("SELECT 1 FROM execution_plans WHERE plan_id=? AND version=?",(pid,version)).fetchone():
    c.rollback();raise RuntimeError("PLAN_VERSION_ALREADY_EXISTS")
   c.execute("INSERT INTO execution_plans(plan_id,version,plan_json,plan_sha256,state,created_at) VALUES(?,?,?,?,?,?)",
    (pid,version,raw,digest,"AWAITING_APPROVAL",self.clock()))
   c.commit()
  return {"plan_id":pid,"version":version,"plan_sha256":digest,"state":"AWAITING_APPROVAL","missing_fields":[]}
 def approve(self,plan_id:str,version:int,plan_sha256:str,*,user_id:str)->dict:
  if not user_id:raise PermissionError("USER_APPROVAL_ID_REQUIRED")
  c=self._connect()
  try:
   c.execute("BEGIN IMMEDIATE")
   row=c.execute("SELECT * FROM execution_plans WHERE plan_id=? AND version=?",(plan_id,version)).fetchone()
   if not row or row["plan_sha256"]!=plan_sha256:raise RuntimeError("PLAN_APPROVAL_HASH_MISMATCH")
   if row["state"]!="AWAITING_APPROVAL":raise RuntimeError("PLAN_NOT_AWAITING_APPROVAL")
   c.execute("UPDATE execution_plans SET state='APPROVED',approved_by=?,approved_at=? WHERE plan_id=? AND version=? AND state='AWAITING_APPROVAL'",
    (user_id,self.clock(),plan_id,version))
   c.execute("INSERT INTO plan_approval_events VALUES(?,?,?,?,?,?,?)",(str(uuid.uuid4()),plan_id,version,"APPROVED",user_id,plan_sha256,self.clock()))
   c.commit()
  except Exception:
   if c.in_transaction:c.rollback()
   raise
  finally:c.close()
  return {"plan_id":plan_id,"version":version,"approved_by":user_id,"state":"APPROVED"}
 def start_once(self,plan_id:str,version:int,plan_sha256:str)->dict:
  execution_id=str(uuid.uuid4());c=self._connect()
  try:
   c.execute("BEGIN IMMEDIATE")
   cur=c.execute("UPDATE execution_plans SET state='RUNNING',execution_id=?,started_at=? WHERE plan_id=? AND version=? AND plan_sha256=? AND state='APPROVED'",
    (execution_id,self.clock(),plan_id,version,plan_sha256))
   if cur.rowcount!=1:raise PermissionError("PLAN_NOT_APPROVED_OR_ALREADY_EXECUTED")
   c.commit()
  except Exception:
   if c.in_transaction:c.rollback()
   raise
  finally:c.close()
  return {"plan_id":plan_id,"version":version,"execution_id":execution_id,"state":"RUNNING"}
 def finish(self,plan_id:str,version:int,execution_id:str,result:dict)->dict:
  digest=hashlib.sha256(_canon(result)).hexdigest();c=self._connect()
  try:
   cur=c.execute("UPDATE execution_plans SET state='COMPLETED',finished_at=?,result_sha256=? WHERE plan_id=? AND version=? AND execution_id=? AND state='RUNNING'",
    (self.clock(),digest,plan_id,version,execution_id))
   if cur.rowcount!=1:raise RuntimeError("PLAN_FINISH_COMPARE_AND_SWAP_FAILED")
  finally:c.close()
  return {"plan_id":plan_id,"state":"COMPLETED","result_sha256":digest}
 def get(self,plan_id:str,version:int)->dict:
  with self._connect() as c:r=c.execute("SELECT plan_id,version,plan_sha256,state,approved_by,execution_id,created_at,started_at,finished_at,result_sha256 FROM execution_plans WHERE plan_id=? AND version=?",(plan_id,version)).fetchone()
  if not r:raise KeyError("PLAN_NOT_FOUND")
  return dict(r)
