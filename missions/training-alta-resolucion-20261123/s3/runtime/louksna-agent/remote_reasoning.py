"""Asynchronous GitHub-hosted reasoning client with hash-bound task envelopes."""
from __future__ import annotations
import hashlib,json,re,time,uuid
from dataclasses import dataclass
from typing import Any,Callable
from actions_bridge import GitHubActionsBridge

_SHA=re.compile(r"^[0-9a-f]{64}$")
@dataclass(frozen=True)
class RemoteTaskEnvelope:
    schema:str
    task_id:str
    session_id:str
    plan_id:str
    plan_sha256:str
    model_manifest_sha256:str
    prompt_sha256:str
    payload_sha256:str
    created_at:float

class RemoteReasoningClient:
    SCHEMA="louksna.remote-reasoning.request.v1"
    def __init__(self,bridge:GitHubActionsBridge,*,workflow_id:str,ref:str,model_manifest:dict[str,Any],max_payload_bytes:int=500_000,clock=time.time):
        if not workflow_id or not ref:raise ValueError("REMOTE_REASONING_WORKFLOW_BINDING_REQUIRED")
        if not isinstance(model_manifest,dict) or not model_manifest:raise ValueError("REMOTE_MODEL_MANIFEST_REQUIRED")
        if not 1024<=max_payload_bytes<=5_000_000:raise ValueError("REMOTE_REASONING_SIZE_BOUND_INVALID")
        self.bridge,self.workflow_id,self.ref=bridge,workflow_id,ref
        self.manifest=model_manifest;self.manifest_sha=hashlib.sha256(self._canonical(model_manifest)).hexdigest()
        self.max_bytes=max_payload_bytes;self.clock=clock
    @staticmethod
    def _canonical(value:Any)->bytes:return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    def create_envelope(self,*,session_id:str,prompt:str,context:dict[str,Any],task_id:str|None=None)->tuple[RemoteTaskEnvelope,dict]:
        if not session_id or not isinstance(prompt,str) or not prompt.strip():raise ValueError("REMOTE_REASONING_SESSION_AND_PROMPT_REQUIRED")
        ident=task_id or str(uuid.uuid4())
        payload={"schema":self.SCHEMA,"task_id":ident,"session_id":session_id,"plan_id":self.bridge.plan_id,
            "plan_sha256":self.bridge.plan_sha,"model_manifest":self.manifest,"model_manifest_sha256":self.manifest_sha,
            "prompt":prompt,"context":context,"created_at":self.clock()}
        raw=self._canonical(payload)
        if len(raw)>self.max_bytes:raise ValueError("REMOTE_REASONING_PAYLOAD_TOO_LARGE")
        envelope=RemoteTaskEnvelope(self.SCHEMA,ident,session_id,self.bridge.plan_id,self.bridge.plan_sha,
            self.manifest_sha,hashlib.sha256(prompt.encode()).hexdigest(),hashlib.sha256(raw).hexdigest(),payload["created_at"])
        return envelope,payload
    def dispatch(self,*,session_id:str,prompt:str,context:dict[str,Any],operation_id:str)->dict:
        envelope,payload=self.create_envelope(session_id=session_id,prompt=prompt,context=context)
        result=self.bridge.dispatch(self.workflow_id,self.ref,
            {"task_id":envelope.task_id,"payload_b64":__import__("base64").b64encode(self._canonical(payload)).decode()},
            operation_id=operation_id)
        return {"envelope":envelope.__dict__,"dispatch":result,"local_inference":False,"workflow_run_id":None}
    def validate_result(self,result:dict,*,expected_task_id:str,expected_plan_sha256:str)->dict:
        required={"schema","task_id","plan_sha256","model_manifest_sha256","result","result_sha256","workflow_run_id"}
        if not isinstance(result,dict) or required-set(result):raise ValueError("REMOTE_REASONING_RESULT_FIELDS_MISSING")
        if result["schema"]!="louksna.remote-reasoning.result.v1" or result["task_id"]!=expected_task_id or result["plan_sha256"]!=expected_plan_sha256:
            raise RuntimeError("REMOTE_REASONING_RESULT_BINDING_MISMATCH")
        if result["model_manifest_sha256"]!=self.manifest_sha:raise RuntimeError("REMOTE_REASONING_MODEL_MANIFEST_MISMATCH")
        digest=hashlib.sha256(self._canonical(result["result"])).hexdigest()
        if not _SHA.fullmatch(result["result_sha256"]) or digest!=result["result_sha256"]:raise RuntimeError("REMOTE_REASONING_RESULT_HASH_MISMATCH")
        if not isinstance(result["workflow_run_id"],int) or result["workflow_run_id"]<1:raise ValueError("REMOTE_REASONING_RUN_ID_INVALID")
        return {"status":"VALIDATED","task_id":expected_task_id,"workflow_run_id":result["workflow_run_id"],
            "result_sha256":digest,"result":result["result"],"local_inference":False}
