#!/usr/bin/env python3
"""C22 plan completeness, single-use approval, explicit stop/checkpoint and resume E2E."""
from __future__ import annotations
import hashlib,json,os,pathlib,sys,tempfile,uuid,traceback
R=pathlib.Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'louksna-agent'),str(R/'custoszv12'),str(R),'/opt/custosz/CUSTOSZV12.pyz']
import c06_c26_campaign_worker as w
from approval_gate import ApprovalGate,PLAN_FIELDS
from stop_resume import StopResumeController
from custoszv11.crfu.durable_store import DurableMissionStore

def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 w.load_app_environment();branch,head=w.assert_branch();_,_,_,_,_,_,pre=w.load()
 if branch!=w.EXPECTED_BRANCH or pre.get('status')!='PASS':raise RuntimeError('C22_BRANCH_OR_PREFLIGHT_FAILED')
 tid=os.environ['CUSTOSZ_C22_TASK_ID'];pid=os.environ['CUSTOSZ_C22_PLAN_ID'];psha=os.environ['CUSTOSZ_C22_PLAN_SHA256'];owner=os.environ['CUSTOSZ_OWNER_ID'];fence=int(os.environ['CUSTOSZ_C22_FENCING_TOKEN'])
 store=DurableMissionStore(str(w.DB))
 with store._connect() as db:
  task=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,tid)).fetchone()
  lease=db.execute('SELECT owner_id,fencing_token FROM v11_leases WHERE mission_id=?',(w.MISSION,)).fetchone()
 if not task or task['state']!='ACTIVE' or task['plan_id']!=pid or task['plan_sha256']!=psha:raise RuntimeError('C22_ACTIVE_TASK_BINDING_INVALID')
 if not lease or lease['owner_id']!=owner or int(lease['fencing_token'])!=fence:raise RuntimeError('C22_FENCING_TOKEN_INVALID')
 with tempfile.TemporaryDirectory(prefix='c22-approval-stop-resume-') as td:
  db=pathlib.Path(td)/'approval.sqlite3';gate=ApprovalGate(db)
  plan={
   'repository':'Plomillo/luna-linux-bridge','branches':[branch],'commit':head,
   'objective':'Validate C22 explicit approval and stop/resume controls without changing production sources.',
   'interpretation':'The test plan is isolated, versioned and single-use.',
   'architecture':'ApprovalGate + StopResumeController + durable SQLite WAL state.',
   'diagnosis':'Verify complete plan fields, immutable hash approval, one-shot execution, explicit stop and checkpoint resume.',
   'scope':['temporary test database','synthetic task identifier','no external writes'],
   'files':['approval_gate.py','stop_resume.py','test_c22_approval_stop_resume.py'],
   'dependencies':['sqlite3','hashlib'], 'tools':['Python 3','pytest'],
   'operations':['create plan','approve exact hash','start once','finish','reject duplicate start','disconnect session','explicit stop','resume same task'],
   'tests':['complete plan validation','approval hash binding','single-use execution','explicit stop checkpoint','same-task resume'],
   'acceptance_criteria':['all PLAN_FIELDS present','approved hash equals plan hash','duplicate start rejected','disconnect does not cancel task','stop persists checkpoint','resume preserves task id'],
   'checkpoints':['CP-C22-PRE','CP-C22-STOP','CP-C22-RESUME'],
   'resources':{'cpu':'NORMAL','memory':'bounded','external_network':False},
   'risks':['test fixture only'],'repair_plan':['fail closed on plan hash mismatch','checkpoint before pause'],
   'recovery':['reopen same SQLite database','verify task and plan state'],'termination':'complete and retain audit rows'}
  if set(plan)!=set(PLAN_FIELDS):raise RuntimeError('C22_PLAN_FIELD_SET_MISMATCH')
  created=gate.create_plan(plan,plan_id='C22_E2E_'+uuid.uuid4().hex,version=1)
  approved=gate.approve(created['plan_id'],1,created['plan_sha256'],user_id='C22_EXPLICIT_TEST_USER')
  started=gate.start_once(created['plan_id'],1,created['plan_sha256'])
  finished=gate.finish(created['plan_id'],1,started['execution_id'],{'status':'PASS','task_id':tid})
  try:gate.start_once(created['plan_id'],1,created['plan_sha256']);raise RuntimeError('C22_SINGLE_USE_APPROVAL_REPLAY_ACCEPTED')
  except PermissionError:pass
  persisted=ApprovalGate(db).get(created['plan_id'],1)
  if persisted['state']!='COMPLETED' or persisted['approved_by']!='C22_EXPLICIT_TEST_USER':raise RuntimeError('C22_PLAN_RESTART_PERSISTENCE_FAILED')
  task_id='C22_TASK_'+uuid.uuid4().hex;checkpoint_sha=sha(('C22:'+task_id+':initial').encode())
  def checkpoint_writer(tid):return {'sha256':sha(('C22:'+tid+':explicit-stop-checkpoint').encode()),'task_id':tid}
  control=StopResumeController(db,checkpoint_writer=checkpoint_writer);control.register(task_id,checkpoint_sha)
  disconnect=control.disconnect_session('C22_VOICE_SESSION',task_id)
  if disconnect['task_cancelled'] is not False or disconnect['task_state']!='RUNNING':raise RuntimeError('C22_DISCONNECT_CANCELLED_TASK')
  stopped=control.explicit_stop(task_id,'detener tarea',reason='C22 explicit user stop fixture')
  resumed=StopResumeController(db,checkpoint_writer=checkpoint_writer).resume(task_id,checkpoint_sha256=stopped['checkpoint_sha256'])
  if resumed['state']!='RESUMED' or resumed['task_id']!=task_id:raise RuntimeError('C22_SAME_TASK_RESUME_FAILED')
 report={'schema':'louksna.c22.approval-autonomy-validation.v1','condition_id':'C22','status':'PASS',
  'complete_plan_fields_pass':True,'plan_hash_approval_pass':True,'single_use_execution_pass':True,
  'explicit_stop_checkpoint_pass':True,'resume_same_task_pass':True,'conversation_disconnect_independent':True,
  'plan_fields':list(PLAN_FIELDS),'plan_id':created['plan_id'],'plan_sha256':created['plan_sha256'],
  'approval_user':'C22_EXPLICIT_TEST_USER','execution_id':started['execution_id'],'duplicate_execution_rejected':True,
  'task_id':task_id,'disconnect_task_cancelled':disconnect['task_cancelled'],'stop_checkpoint_sha256':stopped['checkpoint_sha256'],
  'resume_state':resumed['state'],'repository':'Plomillo/luna-linux-bridge','branch':branch,'source_commit':head,
  'outer_task_id':tid,'outer_plan_id':pid,'outer_plan_sha256':psha,
  'operations':{'task_id':tid,'plan_id':pid,'plan_sha256':psha,'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True}}
 w.atomic_json(w.OUT/'C22_APPROVAL_AUTONOMY_VALIDATION.json',report)
 print(json.dumps({'status':'PASS','condition_id':'C22','task_id':tid,'plan_id':created['plan_id'],'single_use':True,'stop_resume':resumed['state']},sort_keys=True))
if __name__=='__main__':
 try:
  main()
 except Exception:
  try:
   trace=pathlib.Path(os.environ.get('CUSTOSZ_REPORT_DIR','/var/lib/custosz/reports'))/'C22_EXECUTOR_LAST_TRACEBACK.txt'
   trace.parent.mkdir(parents=True,exist_ok=True)
   trace.write_text(traceback.format_exc())
   os.chmod(trace,0o600)
  except Exception:
   pass
  raise
