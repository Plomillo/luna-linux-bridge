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


def test_piper_speaker_id_uses_numeric_metadata_values(tmp_path):
 import json
 from tts import PiperTTS
 model=tmp_path/"es_ES-sharvard-medium.onnx";model.write_bytes(b"fixture")
 config=tmp_path/"es_ES-sharvard-medium.onnx.json"
 config.write_text(json.dumps({"audio":{"sample_rate":22050},"speaker_id_map":{"M":0,"F":1},"language":{"code":"es_ES"}}))
 voice=PiperTTS(model,config,speaker_id=1)
 assert voice.speaker_id==1 and voice.metadata["speaker_id_map"]["F"]==1


def test_whisper_vad_uses_real_silero_model_and_detects_speech():
 import os
 from pathlib import Path
 from stt import WhisperCppSTT
 audio=Path(os.environ.get("C20_VAD_TEST_AUDIO","/tmp/louksna-c20-physical/response-yeti-captured.wav"))
 model=Path(os.environ.get("C20_VAD_MODEL","/opt/louksna-voice/whisper.cpp/models/ggml-silero-v5.1.2.bin"))
 try:
  fixtures_ready=audio.is_file() and model.is_file()
 except OSError:
  # The hardware capture may be present but intentionally inaccessible to the
  # unprivileged test runner; the signed physical-evidence record is validated
  # separately by the C20 semantic gate.
  fixtures_ready=False
 if not fixtures_ready:
  import pytest;pytest.skip("physical C20 VAD fixtures are provisioned only on the hardware runner")
 stt=WhisperCppSTT("/opt/louksna-voice/whisper.cpp/models/ggml-tiny.bin",binary="whisper-cli",language="es")
 result=stt.detect_voice_activity(audio,model)
 assert result.speech_detected and result.segments>=1 and result.speech_intervals


def test_chatterbox_secondary_dispatches_asynchronous_remote_job():
 from chatterbox_remote import ChatterboxRemoteClient
 class Bridge:
  def __init__(self): self.calls=[]
  def dispatch(self,workflow,ref,inputs,*,operation_id):
   self.calls.append((workflow,ref,inputs,operation_id))
   return {"dispatch_requested":True,"status":"DISPATCHED_AWAITING_RUN_DISCOVERY"}
 bridge=Bridge();client=ChatterboxRemoteClient(bridge,ref="work/c05-v4-d15-control-repair-20261202",operation_prefix="C20:test")
 r=VoiceRouter(None,secondary_remote=client.submit);r.open_session("voice-session","persistent-task")
 out=r.synthesize("voice-session","Hola. Soy Luna.","/tmp/not-used.wav")
 assert out.provider=="CHATTERBOX_MULTILINGUAL" and out.state=="QUEUED" and out.audio_path is None
 assert out.remote_job_id and bridge.calls[0][2]["voice_job"]=="true"
 assert bridge.calls[0][2]["session_id"]=="voice-session"
 assert bridge.calls[0][2]["text_b64"]

def test_chatterbox_client_rejects_unbounded_text():
 from chatterbox_remote import ChatterboxRemoteClient
 class Bridge: pass
 client=ChatterboxRemoteClient(Bridge(),ref="work/c05-v4-d15-control-repair-20261202",operation_prefix="C20:test")
 import pytest
 with pytest.raises(ValueError,match="TEXT_INVALID"):client.submit("x"*301,"session")


def test_completed_c20_task_is_terminal_for_controlled_revalidation():
 from c20_live_executor import _is_terminal_task_state
 assert _is_terminal_task_state("COMPLETED")
 assert _is_terminal_task_state("BLOCKED")
 assert _is_terminal_task_state("FAILED")
 assert _is_terminal_task_state("CANCELLED")
 assert not _is_terminal_task_state("ACTIVE")
 assert not _is_terminal_task_state("PENDING")
