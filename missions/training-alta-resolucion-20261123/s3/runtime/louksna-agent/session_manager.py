#!/usr/bin/env python3
"""Durable, isolated LUNA chat/voice/task session metadata; never owns task execution."""
from __future__ import annotations
import json, os, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

IDENTITY = "LUNA"
SESSION_KINDS = {"CHAT", "VOICE", "TASK"}

def _now(): return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
def default_db_path():
    raw=os.environ.get("LOUKSNA_SESSION_DB")
    if raw: return Path(raw).expanduser()
    return Path.home()/".local/state/louksna/sessions.sqlite3"

class SessionManager:
    def __init__(self, db_path=None):
        self.path=Path(db_path or default_db_path()).expanduser().resolve()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self._connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS sessions(
              session_id TEXT PRIMARY KEY, identity TEXT NOT NULL, kind TEXT NOT NULL,
              status TEXT NOT NULL, context_json TEXT NOT NULL, linked_task_id TEXT,
              created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session_messages(
              message_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL,
              content TEXT NOT NULL, metadata_json TEXT NOT NULL, created_at TEXT NOT NULL,
              FOREIGN KEY(session_id) REFERENCES sessions(session_id)
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_session_messages ON session_messages(session_id,created_at);
            ''')
    @contextmanager
    def _connect(self):
        db=sqlite3.connect(self.path,timeout=15,isolation_level=None)
        db.row_factory=sqlite3.Row; db.execute('PRAGMA journal_mode=WAL'); db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA busy_timeout=15000')
        try: yield db
        finally: db.close()
    def create_session(self, kind, context=None, linked_task_id=None):
        kind=str(kind).upper()
        if kind not in SESSION_KINDS: raise ValueError('SESSION_KIND_INVALID')
        sid=str(uuid.uuid4()); now=_now(); payload=json.dumps(context or {},ensure_ascii=False,sort_keys=True)
        with self._connect() as db:
            db.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?,?,?)',(sid,IDENTITY,kind,'ACTIVE',payload,linked_task_id,now,now))
        return self.get_session(sid)
    def append_message(self, session_id, role, content, metadata=None):
        if not str(content).strip() or role not in {'user','assistant','system','tool'}: raise ValueError('SESSION_MESSAGE_INVALID')
        mid=str(uuid.uuid4()); now=_now()
        with self._connect() as db:
            row=db.execute('SELECT status FROM sessions WHERE session_id=?',(session_id,)).fetchone()
            if not row or row['status']!='ACTIVE': raise ValueError('SESSION_NOT_ACTIVE')
            db.execute('INSERT INTO session_messages VALUES(?,?,?,?,?,?)',(mid,session_id,role,str(content),json.dumps(metadata or {},ensure_ascii=False,sort_keys=True),now))
            db.execute('UPDATE sessions SET updated_at=? WHERE session_id=?',(now,session_id))
        return mid
    def link_task(self, session_id, task_id):
        now=_now()
        with self._connect() as db:
            cur=db.execute("UPDATE sessions SET linked_task_id=?,updated_at=? WHERE session_id=? AND status='ACTIVE'",(task_id,now,session_id))
            if cur.rowcount!=1: raise ValueError('SESSION_NOT_ACTIVE')
        return self.get_session(session_id)
    def close_session(self, session_id):
        with self._connect() as db:
            cur=db.execute("UPDATE sessions SET status='CLOSED',updated_at=? WHERE session_id=? AND status='ACTIVE'",(_now(),session_id))
            if cur.rowcount!=1: raise ValueError('SESSION_NOT_ACTIVE')
        return self.get_session(session_id)
    def reconnect_session(self, session_id):
        with self._connect() as db:
            cur=db.execute("UPDATE sessions SET status='ACTIVE',updated_at=? WHERE session_id=?",(_now(),session_id))
            if cur.rowcount!=1: raise ValueError('SESSION_NOT_FOUND')
        return self.get_session(session_id)
    def get_session(self, session_id):
        with self._connect() as db:
            row=db.execute('SELECT * FROM sessions WHERE session_id=?',(session_id,)).fetchone()
            if not row: raise KeyError('SESSION_NOT_FOUND')
            out=dict(row); out['context']=json.loads(out.pop('context_json'))
            out['messages']=[dict(x) for x in db.execute('SELECT message_id,role,content,metadata_json,created_at FROM session_messages WHERE session_id=? ORDER BY created_at,message_id',(session_id,))]
            for x in out['messages']: x['metadata']=json.loads(x.pop('metadata_json'))
            return out
    def list_sessions(self, include_closed=False):
        query='SELECT session_id,identity,kind,status,linked_task_id,created_at,updated_at,(SELECT COUNT(*) FROM session_messages m WHERE m.session_id=s.session_id) AS message_count FROM sessions s'
        if not include_closed: query+=" WHERE status='ACTIVE'"
        query+=' ORDER BY updated_at DESC,session_id'
        with self._connect() as db: return [dict(x) for x in db.execute(query)]
    def snapshot(self):
        rows=self.list_sessions(include_closed=True)
        return {'identity':IDENTITY,'session_count':len(rows),'active_count':sum(x['status']=='ACTIVE' for x in rows),'sessions':rows,'task_state_authority':'CUSTOSZ_V12'}

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('action',choices=['list','create','reconnect','close']); ap.add_argument('--kind',default='CHAT'); ap.add_argument('--session-id'); ap.add_argument('--db'); a=ap.parse_args(); sm=SessionManager(a.db)
    if a.action=='list': result=sm.snapshot()
    elif a.action=='create': result=sm.create_session(a.kind)
    elif a.action=='reconnect': result=sm.reconnect_session(a.session_id)
    else: result=sm.close_session(a.session_id)
    print(json.dumps(result,ensure_ascii=False,indent=2))
