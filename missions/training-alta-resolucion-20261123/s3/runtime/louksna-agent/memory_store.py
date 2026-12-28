"""Versioned 15-layer persistent memory with source provenance and optional encryption."""
from __future__ import annotations
import hashlib,json,os,pathlib,sqlite3,time,uuid
from dataclasses import dataclass
from typing import Any
try:
 from cryptography.fernet import Fernet
except ImportError:Fernet=None
LAYERS=tuple(f"L{i:02d}" for i in range(1,16))
def _canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def _sha(b):return hashlib.sha256(b).hexdigest()
@dataclass(frozen=True)
class MemoryReceipt:
 record_id:str;version:int;layer:str;content_sha256:str;encrypted:bool;source_id:str;created_at:float
class MemoryStore:
 def __init__(self,path:str|pathlib.Path,*,encryption_key_file:str|pathlib.Path|None=None,clock=time.time):
  self.path=pathlib.Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.clock=clock
  self.fernet=None
  key_path=pathlib.Path(encryption_key_file) if encryption_key_file else None
  if key_path:
   import stat
   st=key_path.stat()
   if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077:raise PermissionError("MEMORY_KEY_PERMISSIONS_INVALID")
   key=key_path.read_bytes()
   if Fernet is None:raise RuntimeError("MEMORY_ENCRYPTION_PROVIDER_UNAVAILABLE")
   self.fernet=Fernet(key)
  with self._connect() as c:
   c.execute("""CREATE TABLE IF NOT EXISTS memory_records(
      record_id TEXT NOT NULL,version INTEGER NOT NULL,layer TEXT NOT NULL,identity TEXT NOT NULL,
      scope TEXT NOT NULL,sensitivity TEXT NOT NULL,content BLOB NOT NULL,content_sha256 TEXT NOT NULL,
      encrypted INTEGER NOT NULL,source_id TEXT NOT NULL,source_sha256 TEXT NOT NULL,
      session_id TEXT,task_id TEXT,created_at REAL NOT NULL,PRIMARY KEY(record_id,version))""")
   c.execute("CREATE INDEX IF NOT EXISTS ix_memory_record_latest ON memory_records(record_id,version DESC)")
   c.execute("""CREATE TABLE IF NOT EXISTS memory_audit(
      event_id TEXT PRIMARY KEY,record_id TEXT NOT NULL,version INTEGER NOT NULL,event_type TEXT NOT NULL,
      source_id TEXT NOT NULL,content_sha256 TEXT NOT NULL,created_at REAL NOT NULL)""")
 def _connect(self):
  c=sqlite3.connect(self.path,timeout=15,isolation_level=None);c.row_factory=sqlite3.Row
  c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA foreign_keys=ON");return c
 def write(self,*,layer:str,content:dict[str,Any],source_id:str,source_sha256:str,record_id:str|None=None,
           scope:str="PRIVATE",sensitivity:str="NORMAL",session_id:str|None=None,task_id:str|None=None)->MemoryReceipt:
  if layer not in LAYERS or not source_id or len(source_sha256)!=64:raise ValueError("MEMORY_LAYER_AND_PROVENANCE_REQUIRED")
  if scope not in {"PRIVATE","SESSION_SHARED","TASK_SHARED"} or sensitivity not in {"NORMAL","SENSITIVE"}:raise ValueError("MEMORY_SCOPE_INVALID")
  raw=_canonical(content);digest=_sha(raw);encrypted=False
  if sensitivity=="SENSITIVE":
   if self.fernet is None:raise RuntimeError("SENSITIVE_MEMORY_ENCRYPTION_KEY_REQUIRED")
   raw=self.fernet.encrypt(raw);encrypted=True
  rid=record_id or str(uuid.uuid4());now=self.clock()
  c=self._connect()
  try:
   c.execute("BEGIN IMMEDIATE")
   row=c.execute("SELECT MAX(version) v FROM memory_records WHERE record_id=?",(rid,)).fetchone()
   version=int(row["v"] or 0)+1
   c.execute("INSERT INTO memory_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
     (rid,version,layer,"LUNA",scope,sensitivity,raw,digest,int(encrypted),source_id,source_sha256,session_id,task_id,now))
   c.execute("INSERT INTO memory_audit VALUES(?,?,?,?,?,?,?)",(str(uuid.uuid4()),rid,version,"MEMORY_VERSION_WRITTEN",source_id,digest,now))
   c.commit()
  except Exception:
   if c.in_transaction:c.rollback()
   raise
  finally:c.close()
  return MemoryReceipt(rid,version,layer,digest,encrypted,source_id,now)
 def read(self,record_id:str,*,session_id:str|None=None,task_id:str|None=None,version:int|None=None)->dict:
  with self._connect() as c:
   if version is None:row=c.execute("SELECT * FROM memory_records WHERE record_id=? ORDER BY version DESC LIMIT 1",(record_id,)).fetchone()
   else:row=c.execute("SELECT * FROM memory_records WHERE record_id=? AND version=?",(record_id,version)).fetchone()
  if not row:raise KeyError("MEMORY_RECORD_NOT_FOUND")
  if row["scope"]=="SESSION_SHARED" and row["session_id"]!=session_id:raise PermissionError("MEMORY_SESSION_SCOPE_DENIED")
  if row["scope"]=="TASK_SHARED" and row["task_id"]!=task_id:raise PermissionError("MEMORY_TASK_SCOPE_DENIED")
  data=bytes(row["content"])
  if row["encrypted"]:
   if self.fernet is None:raise PermissionError("MEMORY_DECRYPTION_KEY_REQUIRED")
   data=self.fernet.decrypt(data)
  if _sha(data)!=row["content_sha256"]:raise RuntimeError("MEMORY_CONTENT_HASH_MISMATCH")
  return {"record_id":row["record_id"],"version":row["version"],"layer":row["layer"],"identity":row["identity"],
    "scope":row["scope"],"sensitivity":row["sensitivity"],"source_id":row["source_id"],"source_sha256":row["source_sha256"],
    "content":json.loads(data),"content_sha256":row["content_sha256"],"created_at":row["created_at"]}
 def history(self,record_id:str)->list[dict]:
  with self._connect() as c:
   rows=c.execute("SELECT version,layer,content_sha256,encrypted,source_id,source_sha256,created_at FROM memory_records WHERE record_id=? ORDER BY version",(record_id,)).fetchall()
  return [dict(x) for x in rows]
 def verify_integrity(self)->dict:
  with self._connect() as c:
   check=c.execute("PRAGMA integrity_check").fetchone()[0]
   count=c.execute("SELECT COUNT(*) FROM memory_records").fetchone()[0]
   audits=c.execute("SELECT COUNT(*) FROM memory_audit").fetchone()[0]
   missing=c.execute("SELECT COUNT(*) FROM memory_records r LEFT JOIN memory_audit a ON a.record_id=r.record_id AND a.version=r.version WHERE a.event_id IS NULL").fetchone()[0]
  return {"status":"PASS" if check=="ok" and missing==0 else "FAIL","records":count,"audit_records":audits,"missing_audit":missing}
