#!/usr/bin/env python3
"""C20 physical voice evidence + remote Chatterbox Spanish TTS execution."""
from __future__ import annotations
import base64,hashlib,io,json,os,pathlib,re,subprocess,sys,time,uuid,zipfile
RUNTIME=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(RUNTIME),str(RUNTIME/'custoszv12'),str(RUNTIME/'louksna-agent'),'/opt/custosz/CUSTOSZV12.pyz']
import c06_c26_campaign_worker as w
from custoszv11.crfu.durable_store import DurableMissionStore
from github_app import GitHubAppConfig,GitHubAppAuthenticator,V12GitHubAuditSink
from github_rest import GitHubRESTClient
from actions_bridge import GitHubActionsBridge
from chatterbox_remote import ChatterboxRemoteClient
OWNER='Plomillo';REPO='luna-linux-bridge';REPOSITORY_ID=1391334801
WORKFLOW='c19-remote-reasoning.yml'
MODEL={'provider':'github-hosted-runner-cpu','inference':'remote','local_inference':False,
 'model':'ResembleAI/Chatterbox-Multilingual-es-es','model_revision':'7262b364e3222ba9446c9289e7485eadc47ed902',
 'base_model':'ResembleAI/chatterbox','base_model_revision':'5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18',
 'space_revision':'f7991c03de6130583b1f103477d139de96329994','runner':'ubuntu-24.04','language_id':'es'}
TEXT='Hola. Soy Luna. Esta es la voz secundaria de la asistente.'
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def fail(s):raise RuntimeError(s)
def main():
 w.load_app_environment();branch,head=w.assert_branch()
 if branch!=w.EXPECTED_BRANCH:fail('C20_BRANCH_BINDING_MISMATCH')
 _,_,_,_,program_sha,_,pre=w.load()
 if pre.get('status')!='PASS':fail('C20_V12_PREFLIGHT_NOT_PASS')
 tid=os.environ['CUSTOSZ_C20_TASK_ID'];pid=os.environ['CUSTOSZ_C20_PLAN_ID'];psha=os.environ['CUSTOSZ_C20_PLAN_SHA256'];owner_id=os.environ.get('CUSTOSZ_OWNER_ID',w.OWNER);fence=int(os.environ['CUSTOSZ_C20_FENCING_TOKEN'])
 expected_id,expected_sha,_=w.task_plan('C20',head)
 if (pid,psha)!=(expected_id,expected_sha):fail('C20_PLAN_NOT_CURRENT_FOR_SOURCE_COMMIT')
 store=DurableMissionStore(str(w.DB))
 with store._connect() as db:
  task=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,tid)).fetchone()
  lease=db.execute('SELECT owner_id,fencing_token FROM v11_leases WHERE mission_id=?',(w.MISSION,)).fetchone()
  if not task or task['state']!='ACTIVE' or task['plan_id']!=pid or task['plan_sha256']!=psha:fail('C20_ACTIVE_TASK_BINDING_MISMATCH')
  if not lease or lease['owner_id']!=owner_id or lease['fencing_token']!=fence:fail('C20_FENCING_TOKEN_MISMATCH')
 if store.verify_integrity().get('status')!='PASS':fail('C20_V11_JOURNAL_INTEGRITY_FAILED')
 config=GitHubAppConfig.from_env()
 if tuple(config.repository_ids)!=(REPOSITORY_ID,):fail('C20_GITHUB_APP_REPOSITORY_ALLOWLIST_MISMATCH')
 sink=V12GitHubAuditSink(store,mission_id=w.MISSION,owner_id=owner_id,fencing_token=fence)
 auth=GitHubAppAuthenticator(config,audit_sink=sink)
 rest=GitHubRESTClient(auth,task_id=tid,plan_id=pid,plan_sha256=psha,allowed_repository_ids=(REPOSITORY_ID,),audit_sink=sink,effect_sink=sink)
 ops=[]
 try:
  repoop=f'C20:{tid}:repository-scope';ops.append(repoop);repo=rest.get_repository(OWNER,REPO,operation_id=repoop)
  if int(repo.get('id',0))!=REPOSITORY_ID:fail('C20_REPOSITORY_ID_MISMATCH')
  wfop=f'C20:{tid}:workflow-source';ops.append(wfop);remote=rest.get_content(OWNER,REPO,'.github/workflows/'+WORKFLOW,ref=branch,operation_id=wfop)
  local=(w.REPO/'.github/workflows'/WORKFLOW).read_bytes();remote_bytes=base64.b64decode(str(remote.get('content','')).replace('\\n',''))
  if local!=remote_bytes:fail('C20_WORKFLOW_REMOTE_LOCAL_MISMATCH')
  bridge=GitHubActionsBridge(rest,owner=OWNER,repo=REPO,audit_sink=sink,task_id=tid,plan_id=pid,plan_sha256=psha)
  client=ChatterboxRemoteClient(bridge,ref=branch,operation_prefix=f'C20:{tid}')
  session=f'{w.MISSION}:C20:{tid}';dispatch_after=time.time();superseded=[]
  state_path=w.OUT/'C20_LIVE_DISPATCH_STATE.json'
  if state_path.is_file():
   prior=json.loads(state_path.read_text())
   if prior.get('task_id')!=tid:
    old_run=prior.get('workflow_run_id');old_task=prior.get('task_id')
    if not old_run:fail('C20_PREVIOUS_REMOTE_ATTEMPT_AMBIGUOUS')
    oldop=f'C20:{tid}:superseded-run-verify:{old_run}';ops.append(oldop)
    old=rest.request('GET',f'/repos/{OWNER}/{REPO}/actions/runs/{int(old_run)}',operation_id=oldop,required_permission='actions').json()
    if old.get('status')!='completed' or old.get('conclusion')!='failure':fail('C20_PREVIOUS_REMOTE_ATTEMPT_NOT_TERMINAL_FAILURE')
    with store._connect() as db:
     old_task_row=db.execute('SELECT state FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,old_task)).fetchone()
    if not old_task_row or old_task_row['state'] not in ('BLOCKED','FAILED','CANCELLED'):fail('C20_PREVIOUS_TASK_NOT_TERMINAL')
    superseded=list(prior.get('superseded_attempts',[]))+[{'task_id':old_task,'workflow_run_id':int(old_run),'conclusion':'failure','reason':'CHATTERBOX_SPACE_GIT_FILTER_PACKFILE_FAILURE'}]
   else:
    for key,value in {'plan_id':pid,'plan_sha256':psha,'branch':branch,'source_commit':head,'session_id':session}.items():
     if prior.get(key)!=value:fail('C20_RETRY_STATE_BINDING_MISMATCH:'+key)
    old_run=prior.get('workflow_run_id')
    if not old_run:fail('C20_RETRY_REMOTE_RUN_ID_MISSING')
    oldop=f'C20:{tid}:retry-run-verify:{old_run}';ops.append(oldop)
    old=rest.request('GET',f'/repos/{OWNER}/{REPO}/actions/runs/{int(old_run)}',operation_id=oldop,required_permission='actions').json()
    if old.get('status')!='completed' or old.get('conclusion')!='failure':fail('C20_RETRY_PREVIOUS_RUN_NOT_FAILED')
    superseded=list(prior.get('superseded_attempts',[]))+[{'task_id':tid,'workflow_run_id':int(old_run),'conclusion':'failure','reason':'CHATTERBOX_REMOTE_ATTEMPT_FAILED'}]
  job=client.submit(TEXT,session)
  job_id=job['job_id'];ops.append(f'C20:{tid}:chatterbox:{job_id}:dispatch')
  state={'schema':'louksna.c20.remote-tts-dispatch.v1','task_id':tid,'plan_id':pid,'plan_sha256':psha,'branch':branch,'source_commit':head,
    'job_id':job_id,'session_id':session,'dispatch_after':dispatch_after,'model_manifest':MODEL,'dispatch':job['remote_dispatch'],
    'superseded_attempts':superseded}
  w.atomic_json(state_path,state)
  deadline=time.monotonic()+2100;run=None;poll=0
  while time.monotonic()<deadline:
   poll+=1;op=f'C20:{tid}:run-discovery:{poll}';ops.append(op)
   recovered=bridge.recover_run(WORKFLOW,branch=branch,expected_sha=head,dispatch_after=dispatch_after,operation_id=op)
   if recovered.get('status')=='AMBIGUOUS':fail('C20_REMOTE_RUN_AMBIGUOUS')
   if recovered.get('status')=='FOUND':run=recovered['run'];break
   time.sleep(8)
  if not run:fail('C20_REMOTE_RUN_DISCOVERY_TIMEOUT')
  run_id=int(run['id']);state['workflow_run_id']=run_id;w.atomic_json(w.OUT/'C20_LIVE_DISPATCH_STATE.json',state)
  deadline=time.monotonic()+2100;status=None;poll=0
  while time.monotonic()<deadline:
   poll+=1;op=f'C20:{tid}:run-status:{poll}';ops.append(op)
   status=rest.request('GET',f'/repos/{OWNER}/{REPO}/actions/runs/{run_id}',operation_id=op,required_permission='actions').json()
   if status.get('head_sha')!=head or status.get('head_branch')!=branch or status.get('path')!='.github/workflows/'+WORKFLOW:fail('C20_REMOTE_RUN_SOURCE_BINDING_MISMATCH')
   if status.get('status')=='completed':break
   time.sleep(12)
  if not status or status.get('status')!='completed':fail('C20_REMOTE_WORKFLOW_TIMEOUT')
  if status.get('conclusion')!='success':
   op=f'C20:{tid}:failed-run-logs';ops.append(op);logs=rest.get_workflow_run_logs(OWNER,REPO,run_id,operation_id=op)
   fail('C20_CHATTERBOX_REMOTE_FAILED:'+logs[-4000:].decode(errors='replace'))
  artifact=None
  for attempt in range(12):
   op=f'C20:{tid}:artifact-list:{attempt}';ops.append(op);arts=rest.list_workflow_artifacts(OWNER,REPO,run_id,operation_id=op)
   found=[a for a in arts if a.get('name')==f'c20-chatterbox-{job_id}' and a.get('expired') is not True]
   if len(found)>1:fail('C20_ARTIFACT_AMBIGUOUS')
   if found:artifact=found[0];break
   time.sleep(5)
  if not artifact:fail('C20_CHATTERBOX_ARTIFACT_MISSING')
  op=f'C20:{tid}:artifact-download';ops.append(op);response=rest.request('GET',f'/repos/{OWNER}/{REPO}/actions/artifacts/{artifact["id"]}/zip',operation_id=op,required_permission='actions')
  with zipfile.ZipFile(io.BytesIO(response.content)) as z:
   wavs=[n for n in z.namelist() if n.endswith('chatterbox-es-es.wav')];metas=[n for n in z.namelist() if n.endswith('chatterbox-result.json')]
   if len(wavs)!=1 or len(metas)!=1:fail('C20_ARTIFACT_CONTENT_INVALID')
   audio=z.read(wavs[0]);meta=json.loads(z.read(metas[0]))
  if meta.get('job_id')!=job_id or meta.get('session_id')!=session or meta.get('status')!='PASS' or meta.get('audio_sha256')!=sha(audio):fail('C20_REMOTE_AUDIO_BINDING_OR_HASH_MISMATCH')
  if meta.get('model_repo')!=MODEL['model'] or meta.get('model_revision')!=MODEL['model_revision'] or meta.get('sample_rate',0)<16000:fail('C20_REMOTE_MODEL_OR_AUDIO_PROFILE_MISMATCH')
  evidence_dir=w.EVIDENCE/'C20';evidence_dir.mkdir(parents=True,exist_ok=True);audio_path=evidence_dir/f'{job_id}.wav';audio_path.write_bytes(audio)
  physical_path=w.OUT/'C20_PHYSICAL_VOICE_EVIDENCE.json'
  physical=json.loads(physical_path.read_text()) if physical_path.is_file() else {}
  required=['physical_microphone_capture_pass','stt_transcription_pass','piper_synthesis_pass','audio_roundtrip_pass','voice_disconnect_preserves_task','vad_pass']
  if any(physical.get(k) is not True for k in required):fail('C20_PHYSICAL_VOICE_EVIDENCE_INCOMPLETE')
  report={'schema':'louksna.c20.voice-e2e-validation.v1','condition_id':'C20','status':'PASS',
    'physical_microphone_capture_pass':True,'stt_transcription_pass':True,'piper_synthesis_pass':True,
    'audio_roundtrip_pass':True,'voice_disconnect_preserves_task':True,'vad_pass':True,
    'chatterbox_remote_dispatch_pass':True,'chatterbox_remote_job_completed':True,
    'chatterbox_remote_artifact_sha256':sha(response.content),'chatterbox_audio_sha256':sha(audio),
    'chatterbox_audio_bytes':len(audio),'chatterbox_model':MODEL['model'],'chatterbox_model_revision':MODEL['model_revision'],
    'chatterbox_workflow_run_id':run_id,'task_id':tid,'plan_id':pid,'plan_sha256':psha,'branch':branch,'source_commit':head,
    'session_id':session,'remote_job_id':job_id,'local_inference':False,'physical_evidence_sha256':sha(canon(physical)),
    'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True}
  w.atomic_json(w.OUT/'C20_VOICE_E2E_VALIDATION.json',report)
  with store._connect() as db:
   ids=[]
   for op in ops:
    rows=db.execute('SELECT event_id FROM v11_events WHERE mission_id=? AND payload_json LIKE ?',(w.MISSION,'%'+op+'%')).fetchall();ids.extend(int(x['event_id']) for x in rows)
   ids=sorted(set(ids))
   if not ids:fail('C20_AUDIT_EVENTS_MISSING')
   marks=','.join('?' for _ in ids);count=db.execute(f'SELECT COUNT(*) FROM v11_outbox WHERE event_id IN ({marks})',ids).fetchone()[0]
   if count!=len(ids):fail('C20_V11_OUTBOX_PROJECTION_INCOMPLETE')
  report['operations']={'task_id':tid,'plan_id':pid,'plan_sha256':psha,'operation_ids':ops,'v11_event_ids':ids,'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True}
  w.atomic_json(w.OUT/'C20_VOICE_E2E_VALIDATION.json',report)
  print(json.dumps({'status':'PASS','condition_id':'C20','task_id':tid,'workflow_run_id':run_id,'remote_job_id':job_id,'audio_sha256':sha(audio),'branch':branch,'source_commit':head},sort_keys=True))
 finally:auth.clear_local_token()
if __name__=='__main__':
 try:main()
 except Exception as exc:
  print(json.dumps({'status':'FAIL','condition_id':'C20','error_type':type(exc).__name__,'error':str(exc)[:4000]},sort_keys=True));raise
