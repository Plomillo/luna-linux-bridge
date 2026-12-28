"""Single-local-voice-model router; chat, voice and durable tasks have independent lifetimes."""
from __future__ import annotations
import threading
from dataclasses import dataclass
from typing import Callable,Any
from tts import PiperTTS

@dataclass(frozen=True)
class VoiceResponse:
 provider:str
 state:str
 audio_path:str|None
 remote_job_id:str|None
 task_id:str|None
 session_id:str

class VoiceRouter:
 def __init__(self,primary:PiperTTS|None,*,secondary_remote:Callable[[str,str],dict]|None=None):
  self.primary=primary;self.secondary=secondary_remote;self._lock=threading.RLock();self._active=False
  self._sessions:dict[str,dict[str,Any]]={}
 def open_session(self,session_id:str,task_id:str|None=None)->dict:
  if not session_id:raise ValueError("VOICE_SESSION_ID_REQUIRED")
  self._sessions.setdefault(session_id,{"task_id":task_id,"connected":True,"messages":0})
  if task_id and self._sessions[session_id]["task_id"] not in (None,task_id):raise RuntimeError("VOICE_TASK_BINDING_CONFLICT")
  self._sessions[session_id]["task_id"]=task_id;self._sessions[session_id]["connected"]=True
  return dict(self._sessions[session_id])
 def close_session(self,session_id:str)->dict:
  if session_id not in self._sessions:raise KeyError("VOICE_SESSION_NOT_FOUND")
  self._sessions[session_id]["connected"]=False
  # Deliberately does not signal or cancel the associated task.
  return {"session_id":session_id,"connected":False,"task_id":self._sessions[session_id]["task_id"],"task_cancelled":False}
 def synthesize(self,session_id:str,text:str,destination:str)->VoiceResponse:
  session=self._sessions.get(session_id)
  if not session or not session["connected"]:raise RuntimeError("VOICE_SESSION_NOT_CONNECTED")
  with self._lock:
   if self._active:raise RuntimeError("VOICE_LOCAL_MODEL_CONCURRENCY_LIMIT")
   self._active=True
   try:
    if self.primary is not None:
     try:
      result=self.primary.synthesize(text,destination)
      session["messages"]+=1
      return VoiceResponse("PIPER","COMPLETED",result.audio_path,None,session["task_id"],session_id)
     except Exception:
      if self.secondary is None:raise
    if self.secondary is None:raise RuntimeError("VOICE_PROVIDER_UNAVAILABLE")
    result=self.secondary(text,session_id)
    if not result.get("job_id"):raise RuntimeError("CHATTERBOX_REMOTE_JOB_ID_MISSING")
    session["messages"]+=1
    return VoiceResponse("CHATTERBOX_MULTILINGUAL","QUEUED",None,str(result["job_id"]),session["task_id"],session_id)
   finally:self._active=False
 def status(self,session_id:str)->dict:
  if session_id not in self._sessions:raise KeyError("VOICE_SESSION_NOT_FOUND")
  return {**self._sessions[session_id],"session_id":session_id,"local_model_active":self._active}
