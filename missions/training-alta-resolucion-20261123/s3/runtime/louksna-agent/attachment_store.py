"""Private content-addressed attachment persistence. Publication/transfer is never automatic."""
from __future__ import annotations
import hashlib,mimetypes,os,pathlib,shutil,sqlite3,time,uuid
from typing import Any
class AttachmentStore:
 def __init__(self,root:str|pathlib.Path,*,max_bytes:int=100_000_000,clock=time.time):
  self.root=pathlib.Path(root).resolve();self.root.mkdir(mode=0o700,parents=True,exist_ok=True);os.chmod(self.root,0o700)
  self.db=self.root/"attachments.sqlite3";self.files=self.root/"objects";self.files.mkdir(mode=0o700,exist_ok=True)
  self.max_bytes=max_bytes;self.clock=clock
  with self._connect() as c:
   c.execute("""CREATE TABLE IF NOT EXISTS attachments(
     attachment_id TEXT PRIMARY KEY,sha256 TEXT NOT NULL,size INTEGER NOT NULL,mime TEXT NOT NULL,
     filename TEXT NOT NULL,storage_path TEXT NOT NULL,owner_scope TEXT NOT NULL,source_path TEXT NOT NULL,
     created_at REAL NOT NULL,UNIQUE(sha256,owner_scope))""")
 def _connect(self):
  c=sqlite3.connect(self.db,timeout=15,isolation_level=None);c.row_factory=sqlite3.Row
  c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA synchronous=FULL");return c
 def add(self,source:str|pathlib.Path,*,owner_scope:str,allow_root:str|pathlib.Path|None=None)->dict[str,Any]:
  src=pathlib.Path(source)
  if src.is_symlink() or not src.is_file():raise ValueError("ATTACHMENT_SOURCE_MUST_BE_REGULAR_FILE")
  resolved=src.resolve(strict=True)
  if allow_root is not None:
   try:resolved.relative_to(pathlib.Path(allow_root).resolve())
   except ValueError as e:raise PermissionError("ATTACHMENT_SOURCE_OUTSIDE_AUTHORIZED_ROOT") from e
  size=resolved.stat().st_size
  if size<0 or size>self.max_bytes:raise ValueError("ATTACHMENT_SIZE_LIMIT_EXCEEDED")
  raw=resolved.read_bytes();digest=hashlib.sha256(raw).hexdigest()
  if hashlib.sha256(raw).hexdigest()!=digest:raise RuntimeError("ATTACHMENT_HASH_RECHECK_FAILED")
  suffix=pathlib.Path(src.name).suffix[:16];dest=self.files/digest[:2]/(digest+suffix)
  dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  if not dest.exists():
   tmp=dest.with_name(dest.name+"."+uuid.uuid4().hex+".tmp")
   fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
   try:
    with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
    os.replace(tmp,dest);os.chmod(dest,0o600)
   finally:
    if tmp.exists():tmp.unlink()
  now=self.clock();aid=str(uuid.uuid4());mime=mimetypes.guess_type(src.name)[0] or "application/octet-stream"
  with self._connect() as c:
   c.execute("INSERT OR IGNORE INTO attachments VALUES(?,?,?,?,?,?,?,?,?)",(aid,digest,size,mime,src.name,str(dest),owner_scope,str(resolved),now))
   row=c.execute("SELECT * FROM attachments WHERE sha256=? AND owner_scope=?",(digest,owner_scope)).fetchone()
  return {"attachment_id":row["attachment_id"],"sha256":digest,"size":size,"mime":mime,"filename":src.name,
    "persistent_path":row["storage_path"],"owner_scope":owner_scope,"automatic_publication":False}
 def get(self,attachment_id:str,*,owner_scope:str)->dict:
  with self._connect() as c:row=c.execute("SELECT * FROM attachments WHERE attachment_id=? AND owner_scope=?",(attachment_id,owner_scope)).fetchone()
  if not row:raise KeyError("ATTACHMENT_NOT_FOUND_OR_SCOPE_DENIED")
  path=pathlib.Path(row["storage_path"]);raw=path.read_bytes()
  if len(raw)!=row["size"] or hashlib.sha256(raw).hexdigest()!=row["sha256"]:raise RuntimeError("ATTACHMENT_INTEGRITY_FAILURE")
  return {"attachment_id":attachment_id,"sha256":row["sha256"],"size":row["size"],"mime":row["mime"],"filename":row["filename"],"content":raw}
 def list(self,owner_scope:str)->list[dict]:
  with self._connect() as c:rows=c.execute("SELECT attachment_id,sha256,size,mime,filename,created_at FROM attachments WHERE owner_scope=? ORDER BY created_at",(owner_scope,)).fetchall()
  return [dict(x) for x in rows]
