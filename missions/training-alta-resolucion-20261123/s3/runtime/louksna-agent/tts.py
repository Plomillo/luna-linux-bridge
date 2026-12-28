"""Piper primary local TTS with exact voice/speaker binding and WAV validation."""
from __future__ import annotations
import hashlib,json,pathlib,subprocess,wave
from dataclasses import dataclass
@dataclass(frozen=True)
class TTSResult:
 audio_path:str
 audio_sha256:str
 model_sha256:str
 config_sha256:str
 speaker_id:int
 locale:str
 sample_rate:int
 duration_seconds:float
 engine:str="piper"
 execution:str="LOCAL_CPU"
class PiperTTS:
 REQUIRED_MODEL="es_ES-sharvard-medium.onnx"
 REQUIRED_CONFIG="es_ES-sharvard-medium.onnx.json"
 def __init__(self,model:str|pathlib.Path,config:str|pathlib.Path,*,speaker_id:int=1,binary:str="piper"):
  self.model=pathlib.Path(model);self.config=pathlib.Path(config);self.speaker_id=speaker_id;self.binary=binary
  if self.model.name!=self.REQUIRED_MODEL or self.config.name!=self.REQUIRED_CONFIG:raise ValueError("PIPER_VOICE_PROFILE_MISMATCH")
  if speaker_id!=1:raise ValueError("PIPER_SPEAKER_ID_MISMATCH")
  if not self.model.is_file() or not self.config.is_file():raise FileNotFoundError("PIPER_VOICE_ASSET_MISSING")
  self.metadata=json.loads(self.config.read_text())
  if self.metadata.get("audio",{}).get("sample_rate") not in {22050,24000}:raise ValueError("PIPER_MODEL_SAMPLE_RATE_UNVERIFIED")
  speakers=self.metadata.get("speaker_id_map",{})
  if speakers:
   declared=set()
   for key,value in speakers.items():
    try: declared.add(int(value))
    except (TypeError,ValueError):
     try: declared.add(int(key))
     except (TypeError,ValueError): pass
   if speaker_id not in declared:raise ValueError("PIPER_SPEAKER_NOT_IN_MODEL_METADATA")
  self.sample_rate=int(self.metadata["audio"]["sample_rate"])
 def synthesize(self,text:str,destination:str|pathlib.Path)->TTSResult:
  if not isinstance(text,str) or not text.strip() or len(text)>10000:raise ValueError("PIPER_TEXT_INVALID")
  output=pathlib.Path(destination).resolve();output.parent.mkdir(parents=True,exist_ok=True)
  p=subprocess.run([self.binary,"--model",str(self.model),"--config",str(self.config),"--speaker",str(self.speaker_id),"--output_file",str(output)],
    input=text,text=True,capture_output=True,timeout=180,check=False)
  if p.returncode!=0:raise RuntimeError("PIPER_SYNTHESIS_FAILED:"+p.stderr[-1000:])
  if not output.is_file():raise RuntimeError("PIPER_OUTPUT_MISSING")
  with wave.open(str(output),"rb") as f:
   if f.getnchannels()!=1 or f.getsampwidth()!=2 or f.getframerate()!=self.sample_rate:raise RuntimeError("PIPER_OUTPUT_FORMAT_MISMATCH")
   frames=f.getnframes();duration=frames/f.getframerate()
  return TTSResult(str(output),hashlib.sha256(output.read_bytes()).hexdigest(),
   hashlib.sha256(self.model.read_bytes()).hexdigest(),hashlib.sha256(self.config.read_bytes()).hexdigest(),
   self.speaker_id,"es_ES",self.sample_rate,duration)
