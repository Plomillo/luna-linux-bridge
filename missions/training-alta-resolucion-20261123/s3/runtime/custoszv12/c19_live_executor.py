#!/usr/bin/env python3
"""C19 live remote-reasoning executor; local host only dispatches and verifies."""
from __future__ import annotations
import base64,hashlib,io,json,os,pathlib,re,subprocess,sys,time,zipfile
from dataclasses import asdict

RUNTIME=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(RUNTIME),str(RUNTIME/'custoszv12'),str(RUNTIME/'louksna-agent'),'/opt/custosz/CUSTOSZV12.pyz']
import c06_c26_campaign_worker as w
from custoszv11.crfu.durable_store import DurableMissionStore
from github_app import GitHubAppConfig,GitHubAppAuthenticator,V12GitHubAuditSink
from github_rest import GitHubRESTClient
from actions_bridge import GitHubActionsBridge
from remote_reasoning import RemoteReasoningClient
from resource_budget import ResourceBudget

OWNER='Plomillo';REPO='luna-linux-bridge';REPOSITORY_ID=1391334801
WORKFLOW_PATH='.github/workflows/c19-remote-reasoning.yml'
MODEL_MANIFEST={
 'provider':'github-hosted-runner-cpu','inference':'remote','local_inference':False,
 'copilot':False,'paid_ai_inference':False,'runner':'ubuntu-24.04',
 'model':'bartowski/SmolLM2-360M-Instruct-GGUF',
 'model_file':'SmolLM2-360M-Instruct-Q4_K_M.gguf',
 'model_revision':'7be6f65f1db715fe5dc5a4634c0d459b4eed42ec',
 'model_sha256':'2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2',
 'quantization':'Q4_K_M','llama_cpp_commit':'7b923e60af99239b876f33c192b736623ab573cf'}
PROMPT='Compute 6 * 7. Return one JSON object with an integer field answer and a short field reasoning. Do not include markdown.'

def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def digest(data):return hashlib.sha256(data).hexdigest()
def atomic(path,value):w.atomic_json(path,value)
def fail(code):raise RuntimeError(code)

def main():
 w.load_app_environment()
 branch,head=w.assert_branch()
 if branch!=w.EXPECTED_BRANCH:fail('C19_BRANCH_BINDING_MISMATCH')
 _,_,_,_,program_sha,_,pre=w.load()
 if pre.get('status')!='PASS':fail('C19_V12_PREFLIGHT_NOT_PASS')
 task_id=os.environ.get('CUSTOSZ_C19_TASK_ID','')
 plan_id=os.environ.get('CUSTOSZ_C19_PLAN_ID','')
 plan_sha=os.environ.get('CUSTOSZ_C19_PLAN_SHA256','')
 owner_id=os.environ.get('CUSTOSZ_OWNER_ID',w.OWNER)
 fence=int(os.environ.get('CUSTOSZ_C19_FENCING_TOKEN','0'))
 if not task_id or not plan_id or not re.fullmatch(r'[0-9a-f]{64}',plan_sha) or fence<1:fail('C19_TASK_PLAN_FENCE_BINDING_REQUIRED')
 expected_id,expected_sha,_=w.task_plan('C19',head)
 if (plan_id,plan_sha)!=(expected_id,expected_sha):fail('C19_PLAN_NOT_CURRENT_FOR_SOURCE_COMMIT')
 store=DurableMissionStore(str(w.DB))
 if store.verify_integrity().get('status')!='PASS':fail('C19_V11_JOURNAL_INTEGRITY_FAILED')
 with store._connect() as db:
  task=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,task_id)).fetchone()
  lease=db.execute('SELECT owner_id,fencing_token FROM v11_leases WHERE mission_id=?',(w.MISSION,)).fetchone()
  if not task or task['state']!='ACTIVE' or task['plan_id']!=plan_id or task['plan_sha256']!=plan_sha:fail('C19_ACTIVE_TASK_BINDING_MISMATCH')
  if not lease or lease['owner_id']!=owner_id or lease['fencing_token']!=fence:fail('C19_FENCING_TOKEN_MISMATCH')
 config=GitHubAppConfig.from_env()
 if tuple(config.repository_ids)!=(REPOSITORY_ID,):fail('C19_GITHUB_APP_REPOSITORY_ALLOWLIST_MISMATCH')
 sink=V12GitHubAuditSink(store,mission_id=w.MISSION,owner_id=owner_id,fencing_token=fence)
 auth=GitHubAppAuthenticator(config,audit_sink=sink)
 rest=GitHubRESTClient(auth,task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha,
   allowed_repository_ids=(REPOSITORY_ID,),audit_sink=sink,effect_sink=sink)
 opids=[]
 try:
  repo_op=f'C19:{task_id}:repository-scope';opids.append(repo_op)
  repo=rest.get_repository(OWNER,REPO,operation_id=repo_op)
  if int(repo.get('id',0))!=REPOSITORY_ID:fail('C19_REPOSITORY_ID_MISMATCH')
  wf_local=w.REPO/WORKFLOW_PATH
  if not wf_local.is_file():fail('C19_WORKFLOW_SOURCE_MISSING')
  wf_op=f'C19:{task_id}:workflow-source';opids.append(wf_op)
  remote=rest.get_content(OWNER,REPO,WORKFLOW_PATH,ref=branch,operation_id=wf_op)
  remote_bytes=base64.b64decode(str(remote.get('content','')).replace('\n',''))
  local_bytes=wf_local.read_bytes()
  if remote_bytes!=local_bytes:fail('C19_WORKFLOW_REMOTE_LOCAL_SOURCE_MISMATCH')
  bridge=GitHubActionsBridge(rest,owner=OWNER,repo=REPO,audit_sink=sink,task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha)
  client=RemoteReasoningClient(bridge,workflow_id=pathlib.Path(WORKFLOW_PATH).name,ref=branch,model_manifest=MODEL_MANIFEST,max_payload_bytes=500_000)
  state_path=w.OUT/'C19_LIVE_DISPATCH_STATE.json'
  binding={'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'branch':branch,'head':head,
    'model_manifest_sha256':client.manifest_sha}
  superseded=[]
  if state_path.is_file():
   prior=json.loads(state_path.read_text())
   if prior.get('task_id')==task_id:
    for k,v in binding.items():
     if prior.get(k)!=v:fail('C19_DISPATCH_STATE_BINDING_MISMATCH:'+k)
    payload_b64=prior.get('payload_b64')
    if not payload_b64:fail('C19_RETRY_PAYLOAD_NOT_DURABLE')
    raw=base64.b64decode(payload_b64,validate=True);payload=json.loads(raw);payload_sha=digest(raw)
    if prior.get('payload_sha256')!=payload_sha or payload.get('task_id')!=task_id or payload.get('plan_sha256')!=plan_sha:
     fail('C19_RETRY_PAYLOAD_BINDING_MISMATCH')
    state=prior;superseded=list(prior.get('superseded_attempts',[]))
   else:
    old_task_id=prior.get('task_id');old_run_id=prior.get('run_id')
    with store._connect() as db:
     old_task=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,old_task_id)).fetchone()
    if not old_task or old_task['state'] not in ('BLOCKED','FAILED','CANCELLED','COMPLETED'):
     fail('C19_SUPERSEDED_TASK_NOT_TERMINAL')
    old_conclusion='unknown'
    if old_run_id:
     old_op=f'C19:{task_id}:superseded-run-verify:{old_run_id}';opids.append(old_op)
     old_run=rest.request('GET',f'/repos/{OWNER}/{REPO}/actions/runs/{int(old_run_id)}',operation_id=old_op,required_permission='actions').json()
     if old_run.get('status')!='completed' or old_run.get('conclusion') not in ('success','failure'):fail('C19_SUPERSEDED_REMOTE_RUN_NOT_TERMINAL')
     old_conclusion=old_run.get('conclusion')
    superseded=list(prior.get('superseded_attempts',[]))+[{'task_id':old_task_id,'plan_id':prior.get('plan_id'),
      'plan_sha256':prior.get('plan_sha256'),'workflow_run_id':old_run_id,'conclusion':old_conclusion,
      'source_commit':prior.get('head'),'reason':'C19_PREVIOUS_TASK_SCOPE_TERMINATED_AND_REVALIDATED'}]
    envelope,payload=client.create_envelope(session_id=f'{w.MISSION}:C19:{task_id}',prompt=PROMPT,
      context={'condition_id':'C19','branch':branch,'source_commit':head,'plan_id':plan_id,
        'plan_sha256':plan_sha,'purpose':'verify remote-only reasoning and local resource budget'},task_id=task_id)
    raw=client._canonical(payload);payload_sha=digest(raw);payload_b64=base64.b64encode(raw).decode()
    if payload_sha!=envelope.payload_sha256 or len(payload_b64)>10000:fail('C19_REQUEST_ENVELOPE_INVALID')
    state={**binding,'payload_sha256':payload_sha,'payload_b64':payload_b64,'superseded_attempts':superseded,
      'dispatch_after':time.time(),'dispatch_intent_persisted':True,'dispatch_status':'PREPARED',
      'dispatch_acknowledged':False,'run_id':None}
    atomic(state_path,state)
  else:
   envelope,payload=client.create_envelope(session_id=f'{w.MISSION}:C19:{task_id}',prompt=PROMPT,
     context={'condition_id':'C19','branch':branch,'source_commit':head,'plan_id':plan_id,
       'plan_sha256':plan_sha,'purpose':'verify remote-only reasoning and local resource budget'},task_id=task_id)
   raw=client._canonical(payload);payload_sha=digest(raw);payload_b64=base64.b64encode(raw).decode()
   if payload_sha!=envelope.payload_sha256 or len(payload_b64)>10000:fail('C19_REQUEST_ENVELOPE_INVALID')
   state={**binding,'payload_sha256':payload_sha,'payload_b64':payload_b64,'superseded_attempts':[],
     'dispatch_after':time.time(),'dispatch_intent_persisted':True,'dispatch_status':'PREPARED',
     'dispatch_acknowledged':False,'run_id':None}
   atomic(state_path,state)
  run_id=state.get('run_id')
  if run_id is None:
   dispatch_op=f'C19:{task_id}:workflow-dispatch';opids.append(dispatch_op)
   if state.get('dispatch_intent_persisted') is not True:fail('C19_DISPATCH_INTENT_NOT_DURABLE')
   if state.get('dispatch_status')=='PREPARED' and not state.get('dispatch_acknowledged'):
    bridge.dispatch(pathlib.Path(WORKFLOW_PATH).name,branch,{'task_id':task_id,'payload_b64':payload_b64},operation_id=dispatch_op)
    state['dispatch_acknowledged']=True;state['dispatch_status']='DISPATCH_ACKNOWLEDGED';atomic(state_path,state)
   deadline=time.monotonic()+900;round_no=0;found=None
   while time.monotonic()<deadline:
    round_no+=1;discover_op=f'C19:{task_id}:discover-run:{round_no}';opids.append(discover_op)
    recovered=bridge.recover_run(pathlib.Path(WORKFLOW_PATH).name,branch=branch,expected_sha=head,
      dispatch_after=float(state['dispatch_after']),operation_id=discover_op)
    if recovered.get('status')=='AMBIGUOUS':fail('C19_MULTIPLE_REMOTE_RUNS_MATCH_DISPATCH')
    if recovered.get('status')=='FOUND':found=recovered['run'];break
    time.sleep(5)
   if not found:fail('C19_REMOTE_RUN_DISCOVERY_TIMEOUT')
   run_id=int(found['id']);state['run_id']=run_id;state['dispatch_status']='REMOTE_RUN_DISCOVERED';state['run_created_at']=found.get('created_at');atomic(state_path,state)
  else:run_id=int(run_id)
  deadline=time.monotonic()+900;run=None;poll=0
  while time.monotonic()<deadline:
   poll+=1;run_op=f'C19:{task_id}:run-status:{poll}';opids.append(run_op)
   run=rest.request('GET',f'/repos/{OWNER}/{REPO}/actions/runs/{run_id}',operation_id=run_op,required_permission='actions').json()
   if run.get('head_sha')!=head or run.get('head_branch')!=branch or run.get('path')!=WORKFLOW_PATH:fail('C19_REMOTE_RUN_SOURCE_BINDING_MISMATCH')
   if run.get('status')=='completed':break
   time.sleep(10)
  if not run or run.get('status')!='completed':fail('C19_REMOTE_WORKFLOW_TIMEOUT')
  if run.get('conclusion')!='success':
   log_op=f'C19:{task_id}:failed-run-logs';opids.append(log_op)
   logs=rest.get_workflow_run_logs(OWNER,REPO,run_id,operation_id=log_op)
   fail('C19_REMOTE_WORKFLOW_FAILED:'+logs[-4000:].decode(errors='replace'))
  artifact_name=f'c19-remote-reasoning-{run_id}'
  artifact=None
  for attempt in range(12):
   art_op=f'C19:{task_id}:artifacts:{attempt}';opids.append(art_op)
   artifacts=rest.list_workflow_artifacts(OWNER,REPO,run_id,operation_id=art_op)
   matches=[a for a in artifacts if a.get('name')==artifact_name and a.get('expired') is not True]
   if len(matches)>1:fail('C19_REMOTE_ARTIFACT_AMBIGUOUS')
   if matches:artifact=matches[0];break
   time.sleep(5)
  if not artifact:fail('C19_REMOTE_RESULT_ARTIFACT_MISSING')
  download_op=f'C19:{task_id}:artifact-download';opids.append(download_op)
  response=rest.request('GET',f'/repos/{OWNER}/{REPO}/actions/artifacts/{artifact["id"]}/zip',operation_id=download_op,required_permission='actions')
  artifact_bytes=response.content
  with zipfile.ZipFile(io.BytesIO(artifact_bytes)) as zf:
   names=[n for n in zf.namelist() if n.endswith('c19-result.json')]
   if len(names)!=1:fail('C19_REMOTE_RESULT_FILE_MISSING_OR_AMBIGUOUS')
   result_doc=json.loads(zf.read(names[0]))
  validated=client.validate_result(result_doc,expected_task_id=task_id,expected_plan_sha256=plan_sha)
  if result_doc.get('workflow_run_id')!=run_id or result_doc.get('request_payload_sha256')!=payload_sha or result_doc.get('source_sha')!=head:fail('C19_REMOTE_RESULT_ENVELOPE_MISMATCH')
  result=result_doc.get('result',{})
  if result.get('answer')!=42 or result.get('model_sha256')!=MODEL_MANIFEST['model_sha256']:fail('C19_REMOTE_REASONING_ORACLE_FAILED')
  logs_op=f'C19:{task_id}:workflow-logs';opids.append(logs_op)
  logs=bridge.fetch_logs(run_id,operation_id=logs_op)
  budget=ResourceBudget().snapshot()
  process_args=subprocess.run(['ps','-eo','args'],check=True,capture_output=True,text=True).stdout.splitlines()
  ResourceBudget().enforce_no_local_heavy_inference(process_args)
  if not budget.within_target_capacity or budget.artificial_reservation is not False:fail('C19_LOCAL_RESOURCE_BUDGET_EXCEEDED')
  source_paths={
   'runtime/custoszv12/c19_live_executor.py':w.RUNTIME/'custoszv12'/'c19_live_executor.py',
   'runtime/custoszv12/c06_c26_campaign_worker.py':w.RUNTIME/'custoszv12'/'c06_c26_campaign_worker.py',
   'runtime/custoszv12/condition_adapters_c06_c26.py':w.RUNTIME/'custoszv12'/'condition_adapters_c06_c26.py',
   'runtime/custoszv12/condition_adapters.json':w.RUNTIME/'custoszv12'/'condition_adapters.json',
   'runtime/louksna-agent/remote_reasoning.py':w.RUNTIME/'louksna-agent'/'remote_reasoning.py',
   'runtime/louksna-agent/resource_budget.py':w.RUNTIME/'louksna-agent'/'resource_budget.py',
   WORKFLOW_PATH:w.REPO/WORKFLOW_PATH}
  source_hashes={k:digest(v.read_bytes()) for k,v in source_paths.items()}
  # Every operation audit event must have its durable V11 outbox projection.
  event_ids=[]
  with store._connect() as db:
   for op in opids:
    rows=db.execute('SELECT event_id FROM v11_events WHERE mission_id=? AND payload_json LIKE ?',(w.MISSION,'%'+op+'%')).fetchall()
    event_ids.extend(int(x['event_id']) for x in rows)
   event_ids=sorted(set(event_ids))
   if not event_ids:fail('C19_AUDIT_EVENTS_MISSING')
   placeholders=','.join('?' for _ in event_ids)
   outbox_count=db.execute(f'SELECT COUNT(*) FROM v11_outbox WHERE event_id IN ({placeholders})',event_ids).fetchone()[0]
  all_outbox=outbox_count==len(event_ids)
  if not all_outbox:fail('C19_V11_OUTBOX_PROJECTION_INCOMPLETE')
  report={
   'schema':'louksna.c19.remote-reasoning-validation.v1','condition_id':'C19','status':'PASS',
   'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'branch':branch,'source_commit':head,
   'workflow_run_completed':True,'actions_workflow_run_id':run_id,
   'remote_model_result_received':True,'result_hash_verified':True,'request_plan_binding_verified':True,
   'no_local_heavy_inference':True,'resource_budget_within_limit':True,
   'local_inference':False,'remote_inference':True,'copilot':False,'paid_ai_inference':False,
   'model_manifest':MODEL_MANIFEST,'model_manifest_sha256':client.manifest_sha,
   'request_payload_sha256':payload_sha,'result_sha256':validated['result_sha256'],
   'workflow_logs_sha256':digest(logs),'artifacts_inventory_sha256':digest(artifact_bytes),
   'resource_budget':asdict(budget),'result':result,'superseded_attempts':superseded,
   'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True,
   'source_sha256':source_hashes,
   'operations':{'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,
     'operation_ids':opids,'v11_event_ids':event_ids,'all_events_in_v11_outbox':True,
     'no_secret_material_in_evidence':True}}
  serialized=json.dumps(report,ensure_ascii=False,sort_keys=True)
  if any(x in serialized for x in ('ghp_','github_pat_','Bearer ','BEGIN PRIVATE KEY')):fail('C19_SECRET_MATERIAL_DETECTED')
  atomic(w.OUT/'C19_REMOTE_REASONING_VALIDATION.json',report)
  print(json.dumps({'status':'PASS','condition_id':'C19','task_id':task_id,'plan_id':plan_id,
    'workflow_run_id':run_id,'result_sha256':validated['result_sha256'],
    'resource_budget_within_limit':budget.within_target_capacity,'source_commit':head},sort_keys=True))
 finally:
  auth.clear_local_token()

if __name__=='__main__':
 try:main()
 except Exception as exc:
  print(json.dumps({'status':'FAIL','condition_id':'C19','error_type':type(exc).__name__,'error':str(exc)[:4000]},sort_keys=True))
  raise
