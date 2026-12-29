#!/usr/bin/env python3
"""C21 persistent memory, attachments, V12 work queue and restart recovery E2E."""
from __future__ import annotations
import hashlib,json,os,pathlib,sys,tempfile,uuid,stat,traceback
R=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R),str(R/'custoszv12'),str(R/'louksna-agent'),'/opt/custosz/CUSTOSZV12.pyz']
import c06_c26_campaign_worker as w
from memory_store import MemoryStore,LAYERS
from attachment_store import AttachmentStore
from custoszv12.campaign_runtime import CampaignController,BoundedMissionScheduler,RecoverySupervisor
from custoszv11.crfu.durable_store import DurableMissionStore
from cryptography.fernet import Fernet

def sha(b):return hashlib.sha256(b).hexdigest()
def _count_mission_events_and_outbox(db, mission_id):
 # v11_outbox is keyed by event_id and deliberately has no mission_id column.
 events=db.execute('SELECT COUNT(*) FROM v11_events WHERE mission_id=?',(mission_id,)).fetchone()[0]
 outbox=db.execute('SELECT COUNT(*) FROM v11_outbox o JOIN v11_events e ON e.event_id=o.event_id WHERE e.mission_id=?',(mission_id,)).fetchone()[0]
 return events,outbox
def _begin_c21_fixture_condition(controller):
 # IN_PROGRESS is entered only through CampaignController.begin_condition.
 # set_state is deliberately restricted to BLOCKED/FAILED/AWAITING_VALIDATION.
 controller.begin_condition('C21')
def main():
 w.load_app_environment();branch,head=w.assert_branch();_,_,contract_sha,_,program_sha,registry,pre=w.load()
 if branch!=w.EXPECTED_BRANCH or pre.get('status')!='PASS':raise RuntimeError('C21_BRANCH_OR_SOURCE_PREFLIGHT_FAILED')
 tid=os.environ['CUSTOSZ_C21_TASK_ID'];pid=os.environ['CUSTOSZ_C21_PLAN_ID'];psha=os.environ['CUSTOSZ_C21_PLAN_SHA256'];owner=os.environ['CUSTOSZ_OWNER_ID'];fence=int(os.environ['CUSTOSZ_C21_FENCING_TOKEN'])
 prod=DurableMissionStore(str(w.DB))
 with prod._connect() as db:
  row=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,tid)).fetchone()
  lease=db.execute('SELECT owner_id,fencing_token FROM v11_leases WHERE mission_id=?',(w.MISSION,)).fetchone()
  if not row or row['state']!='ACTIVE' or row['plan_id']!=pid or row['plan_sha256']!=psha:raise RuntimeError('C21_TASK_BINDING_INVALID')
  if not lease or lease['owner_id']!=owner or int(lease['fencing_token'])!=fence:raise RuntimeError('C21_FENCING_TOKEN_INVALID')
  events,outbox=_count_mission_events_and_outbox(db,w.MISSION)
 if prod.verify_integrity().get('status')!='PASS' or events!=outbox:raise RuntimeError('C21_PRODUCTION_V11_OUTBOX_RECONCILIATION_FAILED')
 with tempfile.TemporaryDirectory(prefix='c21-persistence-e2e-') as td:
  root=pathlib.Path(td);memdb=root/'memory.sqlite3';keyfile=root/'memory.key';keyfile.write_bytes(Fernet.generate_key());os.chmod(keyfile,0o600)
  memory=MemoryStore(memdb,encryption_key_file=keyfile);receipts=[]
  for i,layer in enumerate(LAYERS,1):receipts.append(memory.write(layer=layer,content={'layer':layer,'value':i},source_id='C21_E2E_FIXTURE',source_sha256=sha(b'C21_E2E_FIXTURE')))
  sensitive=memory.write(layer='L15',content={'sensitive_marker':'C21_PRIVATE_SENTINEL'},source_id='C21_E2E_FIXTURE',source_sha256=sha(b'C21_E2E_FIXTURE'),sensitivity='SENSITIVE')
  raw=sqlite3_read=__import__('sqlite3').connect(memdb).execute('SELECT content FROM memory_records WHERE record_id=?',(sensitive.record_id,)).fetchone()[0]
  if b'C21_PRIVATE_SENTINEL' in raw or not sensitive.encrypted:raise RuntimeError('C21_SENSITIVE_MEMORY_NOT_ENCRYPTED')
  del memory;memory=MemoryStore(memdb,encryption_key_file=keyfile)
  restored=[memory.read(x.record_id) for x in receipts]
  sensitive_read=memory.read(sensitive.record_id)
  if len(restored)!=15 or len({x['layer'] for x in restored})!=15 or sensitive_read['content']['sensitive_marker']!='C21_PRIVATE_SENTINEL':raise RuntimeError('C21_MEMORY_RESTART_RECOVERY_FAILED')
  if memory.verify_integrity().get('status')!='PASS':raise RuntimeError('C21_MEMORY_INTEGRITY_FAILED')
  attach_root=root/'attachments';source=root/'authorized.txt';source.write_text('LOUKSNA C21 persistent attachment fixture\n')
  attachments=AttachmentStore(attach_root);added=attachments.add(source,owner_scope='C21_TEST_TASK',allow_root=root)
  recovered=attachments.get(added['attachment_id'],owner_scope='C21_TEST_TASK')
  if sha(recovered['content'])!=added['sha256'] or recovered['content']!=source.read_bytes() or added['automatic_publication'] is not False:raise RuntimeError('C21_ATTACHMENT_HASH_ROUNDTRIP_FAILED')
  try:attachments.get(added['attachment_id'],owner_scope='OTHER_TASK');raise RuntimeError('C21_ATTACHMENT_SCOPE_ISOLATION_FAILED')
  except KeyError:pass
  # Separate durable V12 campaign proves queue and task state survive a process/controller restart.
  testdb=root/'scheduler.sqlite3';store=DurableMissionStore(str(testdb));mission='C21_TEST_MISSION';campaign='C21_TEST_CAMPAIGN';test_owner='C21_TEST_OWNER'
  controller=CampaignController.bootstrap(store,campaign,mission,test_owner,registry,program_sha256=program_sha,lease_seconds=600)
  with store._connect() as db:
   db.execute('BEGIN IMMEDIATE');db.execute("UPDATE v12_conditions SET state='PASS' WHERE campaign_id=? AND condition_id='C20'",(campaign,))
   store._insert_event(db,mission,'C21_TEST_FIXTURE_DEPENDENCY_SATISFIED','NOT_STARTED','PASS',{'condition_id':'C20','fixture_only':True});db.commit()
  scheduler=BoundedMissionScheduler(controller);plan_sha=sha(b'C21_PERSISTENT_TASK_PLAN');plan_id='C21_PERSISTENT_TASK_PLAN_V1'
  task_id=scheduler.enqueue(plan_id,plan_sha,intensity='NORMAL');scheduler.approve(task_id,'C21_TEST_USER',plan_sha)
  claimed=scheduler.claim_next()
  if not claimed or claimed['task_id']!=task_id or claimed['state']!='ACTIVE':raise RuntimeError('C21_QUEUE_CLAIM_FAILED')
  _begin_c21_fixture_condition(controller)
  cp=w.create_checkpoint_payload('C21',task_id,plan_id,plan_sha,'IN_PROGRESS',sha(b'C21_CHECKPOINT_EVIDENCE'),branch,head,contract_sha,program_sha)
  cp['campaign_id']=campaign
  controller.checkpoint('C21',1,cp)
  # New store/controller instance emulates process restart; the same fencing lease is verified.
  store2=DurableMissionStore(str(testdb));controller2=CampaignController(store2,campaign,mission,test_owner,int(controller.fencing_token),registry)
  recovery=RecoverySupervisor(store2,BoundedMissionScheduler(controller2)).inspect(campaign)
  if recovery.get('status')!='READY_FOR_EXECUTOR_RESUME' or not any(x['task_id']==task_id and x['state']=='ACTIVE' for x in recovery['tasks']):raise RuntimeError('C21_SCHEDULER_RESTART_RECOVERY_FAILED')
  if recovery.get('missing_checkpoints'):raise RuntimeError('C21_CHECKPOINT_MISSING_AFTER_RESTART')
  BoundedMissionScheduler(controller2).finish(task_id,'COMPLETED')
  if store2.verify_integrity().get('status')!='PASS':raise RuntimeError('C21_V12_STORE_INTEGRITY_FAILED')
 report={'schema':'louksna.c21.persistence-continuity-validation.v1','condition_id':'C21','status':'PASS',
  'fifteen_memory_layers_verified':True,'memory_restart_recovery_pass':True,'sensitive_memory_encrypted':True,
  'attachment_hash_roundtrip_pass':True,'scheduler_restart_recovery_pass':True,'v11_outbox_reconciled':True,
  'memory_layers':list(LAYERS),'memory_records':16,'sensitive_record_ciphertext_verified':True,
  'attachment_scope_isolation_pass':True,'attachment_sha256':added['sha256'],'scheduler_test_task_id':task_id,
  'scheduler_restart_status':recovery['status'],'v11_event_count':events,'v11_outbox_count':outbox,
  'production_v11_integrity':prod.verify_integrity(),'branch':branch,'source_commit':head,
  'task_id':tid,'plan_id':pid,'plan_sha256':psha,'source_sha256':{
    'memory_store.py':sha((w.REPO/'missions/training-alta-resolucion-20261123/s3/runtime/louksna-agent/memory_store.py').read_bytes()),
    'attachment_store.py':sha((w.REPO/'missions/training-alta-resolucion-20261123/s3/runtime/louksna-agent/attachment_store.py').read_bytes()),
    'job_queue.py':sha((w.REPO/'missions/training-alta-resolucion-20261123/s3/runtime/louksna-agent/job_queue.py').read_bytes())},
  'operations':{'task_id':tid,'plan_id':pid,'plan_sha256':psha,'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True}}
 w.atomic_json(w.OUT/'C21_PERSISTENCE_CONTINUITY_VALIDATION.json',report)
 print(json.dumps({'status':'PASS','condition_id':'C21','task_id':tid,'memory_layers':15,'attachment_sha256':added['sha256'],'scheduler_restart':recovery['status'],'v11_events':events},sort_keys=True))
if __name__=='__main__':
 try:
  main()
 except Exception:
  try:
   trace=pathlib.Path(os.environ.get('CUSTOSZ_REPORT_DIR','/var/lib/custosz/reports'))/'C21_EXECUTOR_LAST_TRACEBACK.txt'
   trace.parent.mkdir(parents=True,exist_ok=True)
   trace.write_text(traceback.format_exc())
   os.chmod(trace,0o600)
  except Exception:
   pass
  raise
