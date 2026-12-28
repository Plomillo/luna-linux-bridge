"""Durable GitHub Actions bridge; dispatches are plan-bound and status is polled."""
from __future__ import annotations
import hashlib,json,time
from typing import Any

class GitHubActionsBridge:
    def __init__(self,rest,*,owner:str,repo:str,audit_sink,task_id:str,plan_id:str,plan_sha256:str):
        if not task_id or not plan_id or len(plan_sha256)!=64:raise ValueError("ACTIONS_TASK_PLAN_BINDING_REQUIRED")
        if audit_sink is None:raise ValueError("ACTIONS_DURABLE_AUDIT_REQUIRED")
        self.rest,self.owner,self.repo=rest,owner,repo
        self.audit,self.task_id,self.plan_id,self.plan_sha= audit_sink,task_id,plan_id,plan_sha256
    def dispatch(self,workflow_id:str|int,ref:str,inputs:dict[str,str],*,operation_id:str)->dict:
        if not workflow_id or not ref or not operation_id:raise ValueError("ACTIONS_DISPATCH_INPUT_INVALID")
        if any(not isinstance(k,str) or not isinstance(v,str) or len(k)>100 or len(v)>10000 for k,v in inputs.items()):raise ValueError("ACTIONS_INPUT_INVALID")
        # Dispatch is only valid for a workflow on the authorized repository.
        self.audit({"schema":"louksna.actions.audit.v1","phase":"PREPARE","task_id":self.task_id,
          "plan_id":self.plan_id,"plan_sha256":self.plan_sha,"operation_id":operation_id,
          "workflow_id":str(workflow_id),"ref":ref,"inputs_sha256":hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest(),
          "credential_material_included":False,"outcome":"WORKFLOW_DISPATCH_REQUESTED"})
        self.rest.dispatch_workflow(self.owner,self.repo,workflow_id,ref=ref,inputs=inputs,operation_id=operation_id)
        return {"task_id":self.task_id,"plan_id":self.plan_id,"workflow_id":str(workflow_id),"ref":ref,
          "dispatch_requested":True,"remote_run_id":None,"status":"DISPATCHED_AWAITING_RUN_DISCOVERY"}
    def discover_runs(self,workflow_id:str|int,*,branch:str|None=None,event:str="workflow_dispatch",operation_id:str)->list[dict]:
        runs=self.rest.list_workflow_runs(self.owner,self.repo,operation_id=operation_id,branch=branch)
        out=[]
        for r in runs or []:
            if str(r.get("path","")).endswith(str(workflow_id)) is False and str(r.get("workflow_id",""))!=str(workflow_id):
                continue
            if event and r.get("event")!=event: continue
            out.append({"id":r.get("id"),"run_number":r.get("run_number"),"status":r.get("status"),
              "conclusion":r.get("conclusion"),"head_sha":r.get("head_sha"),"head_branch":r.get("head_branch"),
              "created_at":r.get("created_at"),"html_url":r.get("html_url")})
        return out
    def recover_run(self,workflow_id:str|int,*,branch:str,expected_sha:str,dispatch_after:float,operation_id:str)->dict:
        runs=[x for x in self.discover_runs(workflow_id,branch=branch,operation_id=operation_id)
              if x.get("head_sha")==expected_sha and x.get("created_at")]
        recent=[]
        for x in runs:
            try:
                from datetime import datetime
                ts=datetime.fromisoformat(x["created_at"].replace("Z","+00:00")).timestamp()
                if ts>=dispatch_after-5:recent.append(x)
            except (ValueError,TypeError):continue
        if len(recent)==1:return {"status":"FOUND","run":recent[0],"redispatch":False}
        if len(recent)>1:return {"status":"AMBIGUOUS","candidates":recent,"redispatch":False}
        return {"status":"NOT_FOUND_CONFIRMED_BY_QUERY","candidates":[],"redispatch":False}
    def fetch_logs(self,run_id:int,*,operation_id:str)->bytes:
        return self.rest.get_workflow_run_logs(self.owner,self.repo,run_id,operation_id=operation_id)
    def fetch_artifacts(self,run_id:int,*,operation_id:str)->list[dict]:
        return self.rest.list_workflow_artifacts(self.owner,self.repo,run_id,operation_id=operation_id)
