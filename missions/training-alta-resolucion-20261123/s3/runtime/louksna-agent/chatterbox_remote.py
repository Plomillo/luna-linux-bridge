"""Asynchronous Chatterbox Spanish (Spain) secondary TTS via GitHub Actions."""
from __future__ import annotations
import base64,re,uuid
from typing import Any

class ChatterboxRemoteClient:
    WORKFLOW_ID="c19-remote-reasoning.yml"
    MODEL="ResembleAI/Chatterbox-Multilingual-es-es"
    MODEL_REVISION="7262b364e3222ba9446c9289e7485eadc47ed902"
    def __init__(self,bridge,*,ref:str,operation_prefix:str):
        if not ref or not operation_prefix: raise ValueError("CHATTERBOX_REMOTE_BINDING_REQUIRED")
        self.bridge,self.ref,self.operation_prefix=bridge,ref,operation_prefix
    def submit(self,text:str,session_id:str)->dict[str,Any]:
        if not isinstance(text,str) or not text.strip() or len(text)>300: raise ValueError("CHATTERBOX_TEXT_INVALID")
        if not isinstance(session_id,str) or not session_id or len(session_id)>200: raise ValueError("CHATTERBOX_SESSION_ID_INVALID")
        job_id=str(uuid.uuid4())
        result=self.bridge.dispatch(self.WORKFLOW_ID,self.ref,{
            "task_id":job_id,"payload_b64":"","voice_job":"true","session_id":session_id,
            "text_b64":base64.b64encode(text.encode("utf-8")).decode("ascii")},
            operation_id=f"{self.operation_prefix}:chatterbox:{job_id}:dispatch")
        return {"job_id":job_id,"status":"QUEUED","provider":"CHATTERBOX_MULTILINGUAL",
            "model":self.MODEL,"model_revision":self.MODEL_REVISION,"session_id":session_id,
            "remote_dispatch":result,"local_inference":False}
