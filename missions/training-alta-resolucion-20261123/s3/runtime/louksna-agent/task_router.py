#!/usr/bin/env python3
"""Task routing over CUSTOSZ V12's durable scheduler; no parallel task-state store."""
from __future__ import annotations
import sqlite3
from datetime import datetime,timezone
from custoszv12.campaign_runtime import BoundedMissionScheduler

MAX_CONCURRENT_INTENSIVE=2

class TaskRouter:
    def __init__(self, controller, session_manager=None):
        self.controller=controller; self.scheduler=BoundedMissionScheduler(controller); self.sessions=session_manager
    def enqueue_task(self, plan_id, plan_sha256, intensity='INTENSIVE', session_id=None):
        task_id=self.scheduler.enqueue(plan_id,plan_sha256,intensity)
        if session_id and self.sessions: self.sessions.link_task(session_id,task_id)
        return task_id
    def approve_task(self, task_id, user_id, plan_sha256):
        self.scheduler.approve(task_id,user_id,plan_sha256); return {'task_id':task_id,'state':'APPROVED','approved_by':user_id}
    def claim_next(self): return self.scheduler.claim_next()
    def finish_task(self, task_id, state='COMPLETED'): self.scheduler.finish(task_id,state); return {'task_id':task_id,'state':state}
    def pause_task(self, task_id): return self.finish_task(task_id,'PAUSED')
    def resume_task(self, task_id, user_id, plan_sha256):
        if not user_id or len(plan_sha256)!=64: raise ValueError('RESUME_APPROVAL_REQUIRED')
        db=self.controller._tx()
        try:
            row=db.execute('SELECT state,plan_sha256 FROM v12_tasks WHERE task_id=? AND campaign_id=?',(task_id,self.controller.campaign_id)).fetchone()
            if not row or row['state']!='PAUSED' or row['plan_sha256']!=plan_sha256: raise ValueError('TASK_NOT_PAUSED_OR_PLAN_CHANGED')
            now=datetime.now(timezone.utc).isoformat(timespec='milliseconds')
            db.execute("UPDATE v12_tasks SET state='PENDING',approved_by=NULL,approval_sha256=NULL,slot=NULL,updated_at=? WHERE task_id=?",(now,task_id))
            self.controller.store._insert_event(db,self.controller.mission_id,'V12_TASK_RESUMED','PAUSED','PENDING',{'task_id':task_id,'user_id':user_id,'plan_sha256':plan_sha256})
            db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
        return {'task_id':task_id,'state':'PENDING','requires_reapproval':True}
    def cancel_task(self, task_id, user_id):
        if not user_id: raise ValueError('CANCEL_APPROVAL_REQUIRED')
        snap=self.scheduler.snapshot(); row=next((x for x in snap['tasks'] if x['task_id']==task_id),None)
        if not row: raise KeyError('TASK_NOT_FOUND')
        if row['state']=='ACTIVE': return self.finish_task(task_id,'CANCELLED')
        if row['state'] not in {'PENDING','PAUSED','APPROVED'}: raise ValueError('TASK_NOT_CANCELLABLE')
        db=self.controller._tx()
        try:
            db.execute("UPDATE v12_tasks SET state='CANCELLED',slot=NULL,updated_at=? WHERE task_id=?",(datetime.now(timezone.utc).isoformat(timespec='milliseconds'),task_id))
            self.controller.store._insert_event(db,self.controller.mission_id,'V12_TASK_CANCELLED',row['state'],'CANCELLED',{'task_id':task_id,'user_id':user_id}); db.commit()
        except Exception: db.rollback(); raise
        finally: db.close()
        return {'task_id':task_id,'state':'CANCELLED'}
    def snapshot(self):
        result=self.scheduler.snapshot(); result['max_concurrent_intensive']=MAX_CONCURRENT_INTENSIVE
        if result['limit']!=MAX_CONCURRENT_INTENSIVE: raise RuntimeError('V12_SCHEDULER_LIMIT_DRIFT')
        return result

__all__=['TaskRouter','MAX_CONCURRENT_INTENSIVE']
