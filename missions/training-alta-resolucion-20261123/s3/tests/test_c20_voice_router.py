import pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from voice_router import VoiceRouter,VoiceResponse
class FakePiper:
 def synthesize(self,text,destination):return type("R",(),{"audio_path":destination})()
def test_voice_session_does_not_cancel_persistent_task_on_disconnect():
 r=VoiceRouter(FakePiper());r.open_session("voice-1","task-1")
 status=r.close_session("voice-1")
 assert status["task_cancelled"] is False and status["task_id"]=="task-1"
def test_primary_piper_is_selected_and_task_remains_bound():
 r=VoiceRouter(FakePiper());r.open_session("v","t")
 out=r.synthesize("v","hola","/tmp/a.wav")
 assert out.provider=="PIPER" and out.task_id=="t" and out.state=="COMPLETED"
def test_secondary_chatterbox_is_remote_async_only():
 def submit(text,session):return {"job_id":"remote-7"}
 class Broken:
  def synthesize(self,*a):raise RuntimeError("piper unavailable")
 r=VoiceRouter(Broken(),secondary_remote=submit);r.open_session("v")
 out=r.synthesize("v","hola","/tmp/a.wav")
 assert out.provider=="CHATTERBOX_MULTILINGUAL" and out.state=="QUEUED" and out.audio_path is None
def test_voice_router_requires_connected_session():
 r=VoiceRouter(None);r.open_session("v");r.close_session("v")
 with pytest.raises(RuntimeError,match="NOT_CONNECTED"):r.synthesize("v","hola","/tmp/a.wav")
