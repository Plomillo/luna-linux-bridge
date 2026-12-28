"""Local CPU-only whisper.cpp STT with physical microphone capture kept local."""
from __future__ import annotations
import hashlib,json,os,pathlib,subprocess,tempfile,wave
from dataclasses import dataclass
from typing import Sequence

@dataclass(frozen=True)
class STTResult:
 text:str
 language:str|None
 audio_sha256:str
 model_sha256:str
 sample_rate:int
 segments:int
 engine:str="whisper.cpp"
 execution:str="LOCAL_CPU"

@dataclass(frozen=True)
class VADResult:
 speech_detected:bool
 segments:int
 audio_sha256:str
 vad_model_sha256:str
 speech_intervals:tuple[tuple[int,int],...]
 engine:str="whisper.cpp-silero-vad"
 execution:str="LOCAL_CPU"

class WhisperCppSTT:
 def __init__(self,model:str|pathlib.Path,*,binary:str="whisper-cli",language:str="auto",max_audio_bytes:int=100_000_000):
  self.model=pathlib.Path(model);self.binary=binary;self.language=language;self.max_audio_bytes=max_audio_bytes
  if not self.model.is_file():raise FileNotFoundError("WHISPER_MODEL_NOT_AVAILABLE")
  if not 1<=max_audio_bytes<=500_000_000:raise ValueError("WHISPER_AUDIO_LIMIT_INVALID")
 def capture_microphone(self,destination:str|pathlib.Path,*,seconds:int=8,device:str="default",rate:int=16000,channels:int=1)->pathlib.Path:
  if not 1<=seconds<=60 or rate not in {16000,24000,44100,48000} or channels not in {1,2}:raise ValueError("MIC_CAPTURE_PARAMETERS_INVALID")
  output=pathlib.Path(destination).resolve();output.parent.mkdir(parents=True,exist_ok=True)
  cmd=["arecord","-D",device,"-f","S16_LE","-r",str(rate),"-c",str(channels),"-d",str(seconds),str(output)]
  p=subprocess.run(cmd,text=True,capture_output=True,timeout=seconds+20,check=False)
  if p.returncode!=0:raise RuntimeError("PHYSICAL_MICROPHONE_CAPTURE_FAILED:"+p.stderr[-1000:])
  self._inspect_wav(output);return output
 def _inspect_wav(self,path:pathlib.Path)->int:
  if not path.is_file() or path.stat().st_size>self.max_audio_bytes:raise ValueError("STT_AUDIO_FILE_INVALID")
  with wave.open(str(path),"rb") as f:
   if f.getsampwidth()!=2 or f.getnchannels() not in {1,2}:raise ValueError("STT_AUDIO_FORMAT_UNSUPPORTED")
   rate=f.getframerate()
   if rate not in {16000,24000,44100,48000}:raise ValueError("STT_SAMPLE_RATE_UNSUPPORTED")
  return rate
 def detect_voice_activity(self,audio:str|pathlib.Path,vad_model:str|pathlib.Path,*,threshold:float=0.5)->VADResult:
  path=pathlib.Path(audio).resolve();self._inspect_wav(path)
  vad=pathlib.Path(vad_model).resolve()
  if not vad.is_file():raise FileNotFoundError("WHISPER_VAD_MODEL_NOT_AVAILABLE")
  if not 0.1<=threshold<=0.9:raise ValueError("VAD_THRESHOLD_INVALID")
  with tempfile.TemporaryDirectory(prefix="louksna-vad-") as td:
   prefix=pathlib.Path(td)/"vad"
   cmd=[self.binary,"-m",str(self.model),"-f",str(path),"-l",self.language,"-ng","--vad","--vad-model",str(vad),"--vad-threshold",str(threshold),"--output-json","--output-file",str(prefix),"-np"]
   p=subprocess.run(cmd,text=True,capture_output=True,timeout=180,check=False)
   if p.returncode!=0:raise RuntimeError("WHISPER_CPP_VAD_FAILED:"+p.stderr[-1000:])
   data=json.loads(pathlib.Path(str(prefix)+".json").read_text())
   rows=data.get("transcription",[]) or data.get("segments",[])
   intervals=[]
   for row in rows:
    offsets=row.get("offsets",{})
    start=int(offsets.get("from",0));end=int(offsets.get("to",0))
    if end>start:intervals.append((start,end))
   return VADResult(bool(intervals),len(intervals),hashlib.sha256(path.read_bytes()).hexdigest(),
    hashlib.sha256(vad.read_bytes()).hexdigest(),tuple(intervals))

 def transcribe_file(self,audio:str|pathlib.Path)->STTResult:
  path=pathlib.Path(audio).resolve();rate=self._inspect_wav(path)
  with tempfile.TemporaryDirectory(prefix="louksna-whisper-") as td:
   prefix=pathlib.Path(td)/"transcript"
   cmd=[self.binary,"-m",str(self.model),"-f",str(path),"-l",self.language,"-ng","--output-json","--output-file",str(prefix)]
   p=subprocess.run(cmd,text=True,capture_output=True,timeout=180,check=False)
   if p.returncode!=0:raise RuntimeError("WHISPER_CPP_TRANSCRIPTION_FAILED:"+p.stderr[-1000:])
   json_path=pathlib.Path(str(prefix)+".json")
   data=json.loads(json_path.read_text()) if json_path.is_file() else {}
   segments=data.get("transcription",[]) or data.get("segments",[])
   text=" ".join(str(x.get("text","")).strip() for x in segments).strip()
   if not text:text=p.stdout.strip()
   if not text:raise RuntimeError("WHISPER_EMPTY_TRANSCRIPTION")
   lang=data.get("result",{}).get("language") or data.get("language")
   return STTResult(text,lang,hashlib.sha256(path.read_bytes()).hexdigest(),
     hashlib.sha256(self.model.read_bytes()).hexdigest(),rate,len(segments))
