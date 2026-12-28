"""Evidence-bound repair loop with mandatory checkpoint, regression and rollback hooks."""
from __future__ import annotations
import hashlib,json,time,uuid
from dataclasses import dataclass
from typing import Callable,Any
@dataclass(frozen=True)
class RepairReceipt:
 failure_id:str
 classification:str
 root_cause:str
 repair_plan_sha256:str
 checkpoint_sha256:str
 repair_result_sha256:str|None
 regression_passed:bool
 rollback_performed:bool
 state:str
class RepairController:
 def __init__(self,*,checkpoint:Callable,apply_repair:Callable,run_regressions:Callable,rollback:Callable,audit:Callable):
  if any(x is None for x in (checkpoint,apply_repair,run_regressions,rollback,audit)):raise ValueError("REPAIR_HOOKS_REQUIRED")
  self.checkpoint,self.apply_repair,self.run_regressions,self.rollback,self.audit=checkpoint,apply_repair,run_regressions,rollback,audit
 def repair(self,*,failure_id:str,classification:str,root_cause:str,repair_plan:dict,approval:dict,task_id:str)->RepairReceipt:
  if not failure_id or not classification or not root_cause.strip():raise ValueError("ROOT_CAUSE_AND_FAILURE_REQUIRED")
  if approval.get("approved") is not True or approval.get("task_id")!=task_id or not approval.get("plan_sha256"):raise PermissionError("REPAIR_PLAN_APPROVAL_REQUIRED")
  plan_raw=json.dumps(repair_plan,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
  plan_sha=hashlib.sha256(plan_raw).hexdigest()
  if approval["plan_sha256"]!=plan_sha:raise PermissionError("REPAIR_PLAN_HASH_MISMATCH")
  cp=self.checkpoint(task_id)
  if not isinstance(cp,dict) or not cp.get("sha256"):raise RuntimeError("PRE_REPAIR_CHECKPOINT_REQUIRED")
  self.audit({"event":"REPAIR_CHECKPOINTED","task_id":task_id,"failure_id":failure_id,"checkpoint_sha256":cp["sha256"],"repair_plan_sha256":plan_sha})
  result=None;regression=False;rolled=False;state="FAILED"
  try:
   result=self.apply_repair(repair_plan,task_id)
   if not isinstance(result,dict) or result.get("status")!="PASS":raise RuntimeError("REPAIR_EXECUTION_FAILED")
   tests=self.run_regressions(repair_plan,task_id)
   if not isinstance(tests,dict) or tests.get("status")!="PASS" or tests.get("failed",1)!=0:raise RuntimeError("REPAIR_REGRESSION_FAILED")
   regression=True;state="REPAIRED"
  except Exception as exc:
   rb=self.rollback(task_id,cp)
   if not isinstance(rb,dict) or rb.get("status")!="PASS":state="HOLD_ROLLBACK_FAILED"
   else:rolled=True;state="ROLLED_BACK"
   self.audit({"event":"REPAIR_FAILED","task_id":task_id,"failure_id":failure_id,"error_code":type(exc).__name__,"rollback":rolled})
  result_sha=hashlib.sha256(json.dumps(result,sort_keys=True,default=str).encode()).hexdigest() if result else None
  self.audit({"event":"REPAIR_FINISHED","task_id":task_id,"failure_id":failure_id,"repair_plan_sha256":plan_sha,"repair_result_sha256":result_sha,"regression_passed":regression,"rollback_performed":rolled,"state":state})
  return RepairReceipt(failure_id,classification,root_cause,plan_sha,cp["sha256"],result_sha,regression,rolled,state)
