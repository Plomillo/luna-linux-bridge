"""Explicit-stop protocol that checkpoints tasks without coupling them to session disconnect."""
from __future__ import annotations
import hashlib,json,sqlite3,time,uuid
from pathlib import Path
class StopResumeController:
 STOP_COMMANDS=frozenset({"detener tarea","detén la tarea","pausa tarea","stop task","pause task"})
 def __init__(self,db_path:str|Path,*,checkpoint_writer,clock=time.time):
  if checkpoint_writer is None:raise ValueError("CHECKPOINT_WRITER_REQUIRED")
  self.path=Path(db_path);self.path.parent.mkdir(parents=True,exist_ok=True);self.checkpoint_writer=checkpoint_writer;self.clock=clock
  with self._connect() as c:
   c.execute("""CREATE TABLE IF NOT EXISTS task_control(
     task_id TEXT PRIMARY KEY,state TEXT NOT NULL,checkpoint_sha256 TEXT,updated_at REAL NOT NULL,
     stop_reason TEXT,execution_version INTEGER NOT NULL)""")
   c.execute("""CREATE TABLE IF NOT EXISTS task_control_events(
     event_id TEXT PRIMARY KEY,task_id TEXT NOT NULL,event TEXT NOT NULL,checkpoint_sha256 TEXT,created_at REAL NOT NULL)""")
 def _connect(self):
  c=sqlite3.connect(self.path,timeout=15,isolation_level=None);c.row_factory=sqlite3.Row
  c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA synchronous=FULL");return c
 def register(self,task_id:str,checkpoint_sha256:str)->None:
  if not task_id or len(checkpoint_sha256)!=64:raise ValueError("TASK_CHECKPOINT_BINDING_REQUIRED")
  with self._connect() as c:
   c.execute("INSERT OR IGNORE INTO task_control VALUES(?,?,?,?,?,?)",(task_id,"RUNNING",checkpoint_sha256,self.clock(),None,1))
 def disconnect_session(self,session_id:str,task_id:str)->dict:
  if not session_id or not task_id:raise ValueError("SESSION_TASK_BINDING_REQUIRED")
  return {"session_id":session_id,"task_id":task_id,"task_state":self.status(task_id)["state"],"task_cancelled":False}
 def explicit_stop(self,task_id:str,command:str,*,reason:str)->dict:
  norm=" ".join(command.casefold().split())
  if norm not in self.STOP_COMMANDS:raise PermissionError("EXPLICIT_STOP_COMMAND_NOT_RECOGNIZED")
  if not reason.strip():raise ValueError("STOP_REASON_REQUIRED")
  state=self.status(task_id)
  if state["state"] not in {"RUNNING","RESUMED"}:raise RuntimeError("TASK_NOT_RUNNING")
  checkpoint=self.checkpoint_writer(task_id)
  if not isinstance(checkpoint,dict) or not checkpoint.get("sha256"):raise RuntimeError("STOP_CHECKPOINT_FAILED")
  c=self._connect()
  try:
   c.execute("BEGIN IMMEDIATE")
   cur=c.execute("UPDATE task_control SET state='PAUSED',checkpoint_sha256=?,stop_reason=?,updated_at=? WHERE task_id=? AND state IN ('RUNNING','RESUMED')",
     (checkpoint["sha256"],reason,self.clock(),task_id))
   if cur.rowcount!=1:raise RuntimeError("STOP_COMPARE_AND_SWAP_FAILED")
   c.execute("INSERT INTO task_control_events VALUES(?,?,?,?,?)",(str(uuid.uuid4()),task_id,"EXPLICIT_STOP",checkpoint["sha256"],self.clock()))
   c.commit()
  except Exception:
   if c.in_transaction:c.rollback()
   raise
  finally:c.close()
  return {"task_id":task_id,"state":"PAUSED","checkpoint_sha256":checkpoint["sha256"]}
 def resume(self,task_id:str,*,checkpoint_sha256:str)->dict:
  c=self._connect()
  try:
   c.execute("BEGIN IMMEDIATE")
   cur=c.execute("UPDATE task_control SET state='RESUMED',updated_at=?,execution_version=execution_version+1 WHERE task_id=? AND state='PAUSED' AND checkpoint_sha256=?",
    (self.clock(),task_id,checkpoint_sha256))
   if cur.rowcount!=1:raise RuntimeError("RESUME_CHECKPOINT_OR_STATE_MISMATCH")
   c.execute("INSERT INTO task_control_events VALUES(?,?,?,?,?)",(str(uuid.uuid4()),task_id,"RESUMED",checkpoint_sha256,self.clock()))
   c.commit()
  except Exception:
   if c.in_transaction:c.rollback()
   raise
  finally:c.close()
  return self.status(task_id)
 def status(self,task_id:str)->dict:
  with self._connect() as c:r=c.execute("SELECT * FROM task_control WHERE task_id=?",(task_id,)).fetchone()
  if not r:raise KeyError("TASK_CONTROL_NOT_FOUND")
  return dict(r)
