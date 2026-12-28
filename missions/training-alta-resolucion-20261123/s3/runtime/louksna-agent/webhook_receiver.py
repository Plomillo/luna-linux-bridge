"""Authenticated, idempotent GitHub webhook receiver; raw payload remains local."""
from __future__ import annotations
import hashlib,hmac,json,os,sqlite3,time,uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

@dataclass(frozen=True)
class WebhookReceipt:
    delivery_id:str
    event:str
    payload_sha256:str
    accepted:bool
    duplicate:bool
    received_at:float

class GitHubWebhookReceiver:
    EVENTS=frozenset({"push","pull_request","issues","workflow_run","check_suite","create","delete"})
    def __init__(self,db_path:str|Path,webhook_secret:bytes,*,max_payload_bytes:int=2_000_000,clock=time.time):
        if len(webhook_secret)<16:raise ValueError("WEBHOOK_SECRET_TOO_SHORT")
        if not 1024<=max_payload_bytes<=20_000_000:raise ValueError("WEBHOOK_MAX_PAYLOAD_INVALID")
        self.db=Path(db_path);self.secret=bytes(webhook_secret);self.max_bytes=max_payload_bytes;self.clock=clock
        self.db.parent.mkdir(parents=True,exist_ok=True)
        with self._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS github_webhook_deliveries(
              delivery_id TEXT PRIMARY KEY,event TEXT NOT NULL,payload_sha256 TEXT NOT NULL,
              payload_json BLOB NOT NULL,received_at REAL NOT NULL,processed INTEGER NOT NULL DEFAULT 0,
              processed_at REAL,error_code TEXT)""")
            c.execute("CREATE INDEX IF NOT EXISTS ix_github_webhook_pending ON github_webhook_deliveries(processed,received_at)")
    def _connect(self):
        c=sqlite3.connect(self.db,timeout=15,isolation_level=None)
        c.row_factory=sqlite3.Row;c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA synchronous=FULL");c.execute("PRAGMA foreign_keys=ON")
        return c
    def verify_signature(self,body:bytes,signature:str)->bool:
        if not isinstance(body,bytes) or len(body)>self.max_bytes:return False
        if not isinstance(signature,str) or not signature.startswith("sha256="):return False
        supplied=signature[7:]
        if len(supplied)!=64:return False
        expected=hmac.new(self.secret,body,hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected,supplied)
    def receive(self,body:bytes,headers:dict[str,str])->WebhookReceipt:
        normalized={str(k).lower():str(v) for k,v in headers.items()}
        delivery=normalized.get("x-github-delivery","")
        event=normalized.get("x-github-event","").lower()
        if not delivery or len(delivery)>128 or any(c.isspace() for c in delivery):raise ValueError("WEBHOOK_DELIVERY_ID_INVALID")
        if event not in self.EVENTS:raise ValueError("WEBHOOK_EVENT_UNSUPPORTED")
        if len(body)>self.max_bytes:raise ValueError("WEBHOOK_PAYLOAD_TOO_LARGE")
        if not self.verify_signature(body,normalized.get("x-hub-signature-256","")):raise PermissionError("WEBHOOK_SIGNATURE_INVALID")
        try:
            payload=json.loads(body.decode("utf-8"))
            if not isinstance(payload,dict):raise ValueError
        except (UnicodeDecodeError,json.JSONDecodeError,ValueError) as exc:raise ValueError("WEBHOOK_JSON_INVALID") from exc
        digest=hashlib.sha256(body).hexdigest();now=self.clock()
        c=self._connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT event,payload_sha256,received_at FROM github_webhook_deliveries WHERE delivery_id=?",(delivery,)).fetchone()
            if old:
                if old["event"]!=event or old["payload_sha256"]!=digest:raise RuntimeError("WEBHOOK_DELIVERY_ID_REPLAY_CONFLICT")
                c.commit()
                return WebhookReceipt(delivery,event,digest,True,True,old["received_at"])
            c.execute("INSERT INTO github_webhook_deliveries(delivery_id,event,payload_sha256,payload_json,received_at) VALUES(?,?,?,?,?)",
                      (delivery,event,digest,body,now))
            c.commit()
            return WebhookReceipt(delivery,event,digest,True,False,now)
        except Exception:
            if c.in_transaction:c.rollback()
            raise
        finally:c.close()
    def pending(self,limit:int=100)->list[dict[str,Any]]:
        if not 1<=limit<=1000:raise ValueError("WEBHOOK_PENDING_LIMIT_INVALID")
        with self._connect() as c:
            rows=c.execute("SELECT delivery_id,event,payload_sha256,received_at FROM github_webhook_deliveries WHERE processed=0 ORDER BY received_at LIMIT ?",(limit,)).fetchall()
        return [dict(x) for x in rows]
    def mark_processed(self,delivery_id:str,expected_sha256:str)->None:
        c=self._connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            cur=c.execute("UPDATE github_webhook_deliveries SET processed=1,processed_at=? WHERE delivery_id=? AND payload_sha256=? AND processed=0",
                          (self.clock(),delivery_id,expected_sha256))
            if cur.rowcount!=1:raise RuntimeError("WEBHOOK_PROCESSING_COMPARE_AND_SWAP_FAILED")
            c.commit()
        except Exception:
            if c.in_transaction:c.rollback()
            raise
        finally:c.close()
    def counts(self)->dict:
        with self._connect() as c:
            r=c.execute("SELECT COUNT(*) total,SUM(CASE WHEN processed=0 THEN 1 ELSE 0 END) pending FROM github_webhook_deliveries").fetchone()
        return {"total":r["total"],"pending":r["pending"] or 0}

class WebhookHTTPHandler:
    """Framework-neutral handler adapter; caller must map POST /github/webhooks."""
    def __init__(self,receiver:GitHubWebhookReceiver):self.receiver=receiver
    def handle(self,method:str,path:str,headers:dict[str,str],body:bytes)->tuple[int,dict]:
        if method.upper()!="POST" or path!="/github/webhooks":return 404,{"error":"NOT_FOUND"}
        try:
            receipt=self.receiver.receive(body,headers)
            return 202,{"delivery_id":receipt.delivery_id,"event":receipt.event,"payload_sha256":receipt.payload_sha256,"duplicate":receipt.duplicate}
        except PermissionError:return 401,{"error":"SIGNATURE_REJECTED"}
        except ValueError as exc:return 400,{"error":str(exc)}
        except RuntimeError as exc:return 409,{"error":str(exc)}
