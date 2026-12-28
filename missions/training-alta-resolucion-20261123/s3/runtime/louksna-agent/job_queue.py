"""Persistent worklist facade over the authoritative V12 bounded scheduler."""
from __future__ import annotations
import hashlib,json
class PersistentJobQueue:
 def __init__(self,scheduler,*,owner_id:str):
  if not owner_id:raise ValueError("JOB_QUEUE_OWNER_REQUIRED")
  self.scheduler=scheduler;self.owner=owner_id
 def enqueue(self,plan:dict,*,intensity:str="INTENSIVE")->dict:
  if not isinstance(plan,dict) or not plan.get("title") or not plan.get("description"):raise ValueError("JOB_PLAN_REQUIRED")
  raw=json.dumps(plan,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
  sha=hashlib.sha256(raw).hexdigest();pid=str(plan.get("plan_id") or hashlib.sha256((plan["title"]+sha).encode()).hexdigest())
  task=self.scheduler.enqueue(pid,sha,intensity=intensity)
  return {"task_id":task,"plan_id":pid,"plan_sha256":sha,"state":"PENDING","approved":False}
 def approve(self,task_id:str,plan_sha256:str,*,user_id:str)->None:
  if not user_id:raise PermissionError("JOB_USER_APPROVAL_REQUIRED")
  self.scheduler.approve(task_id,user_id,plan_sha256)
 def claim(self):return self.scheduler.claim_next()
 def finish(self,task_id:str,state:str):self.scheduler.finish(task_id,state)
 def snapshot(self):return self.scheduler.snapshot()
