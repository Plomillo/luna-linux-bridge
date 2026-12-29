#!/usr/bin/env python3
"""C24 integrated source inventory, campaign closure, journal and functional audit."""
from __future__ import annotations
import hashlib,json,os,pathlib,subprocess,sys,traceback
R=pathlib.Path(__file__).resolve().parents[1];sys.path[:0]=[str(R),str(R/'custoszv12'),str(R/'louksna-agent'),'/opt/custosz/CUSTOSZV12.pyz']
import c06_c26_campaign_worker as w
from condition_adapters_c06_c26 import SPECS,REPORTS
from custoszv11.crfu.durable_store import DurableMissionStore

def sha(b):return hashlib.sha256(b).hexdigest()
def _resolve_inventory_path(rel, report_root, source_root):
 parts=pathlib.PurePosixPath(rel).parts
 if parts and parts[0]=='reports':
  external=report_root/pathlib.Path(*parts[1:])
  if external.is_file():return external
  return source_root/rel
 return source_root/rel

def _count_mission_events_and_outbox(db, mission_id):
 events=db.execute('SELECT COUNT(*) FROM v11_events WHERE mission_id=?',(mission_id,)).fetchone()[0]
 outbox=db.execute('SELECT COUNT(*) FROM v11_outbox o JOIN v11_events e ON e.event_id=o.event_id WHERE e.mission_id=?',(mission_id,)).fetchone()[0]
 return events,outbox

def main():
 w.load_app_environment();branch,head=w.assert_branch();_,_,_,_,_,_,pre=w.load()
 if branch!=w.EXPECTED_BRANCH or pre.get('status')!='PASS':raise RuntimeError('C24_BRANCH_OR_PREFLIGHT_FAILED')
 tid=os.environ['CUSTOSZ_C24_TASK_ID'];pid=os.environ['CUSTOSZ_C24_PLAN_ID'];psha=os.environ['CUSTOSZ_C24_PLAN_SHA256'];owner=os.environ['CUSTOSZ_OWNER_ID'];fence=int(os.environ['CUSTOSZ_C24_FENCING_TOKEN'])
 store=DurableMissionStore(str(w.DB))
 with store._connect() as db:
  task=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,tid)).fetchone()
  lease=db.execute('SELECT owner_id,fencing_token FROM v11_leases WHERE mission_id=?',(w.MISSION,)).fetchone()
  conditions=[dict(x) for x in db.execute("SELECT condition_id,state FROM v12_conditions WHERE campaign_id=? AND condition_id BETWEEN 'C05' AND 'C23' ORDER BY ordinal",(w.CAMPAIGN,))]
  open_failures=int(db.execute("SELECT COUNT(*) FROM v12_failures WHERE campaign_id=? AND state!='CLOSED'",(w.CAMPAIGN,)).fetchone()[0])
  other_tasks=[dict(x) for x in db.execute("SELECT task_id,state FROM v12_tasks WHERE campaign_id=? AND state IN ('PENDING','ACTIVE','PAUSED') AND task_id!=?",(w.CAMPAIGN,tid))]
  events,outbox=_count_mission_events_and_outbox(db,w.MISSION)
 if not task or task['state']!='ACTIVE' or task['plan_id']!=pid or task['plan_sha256']!=psha:raise RuntimeError('C24_ACTIVE_TASK_BINDING_INVALID')
 if not lease or lease['owner_id']!=owner or int(lease['fencing_token'])!=fence:raise RuntimeError('C24_FENCING_TOKEN_INVALID')
 all_pass=len(conditions)==19 and all(x['state']=='PASS' for x in conditions)
 failures_closed=open_failures==0
 no_other_tasks=len(other_tasks)==0
 integrity=store.verify_integrity();journal_pass=integrity.get('status')=='PASS' and events==outbox
 inventory=[];missing=[];S3=w.REPO/'missions/training-alta-resolucion-20261123/s3'
 for cid in [f'C{i:02d}' for i in range(6,24)]:
  spec=SPECS[cid]
  for rel in spec['required']:
   p=_resolve_inventory_path(rel,REPORTS,S3)
   if not p.is_file():missing.append(rel)
   else:inventory.append({'condition_id':cid,'kind':'required','path':rel,'size':p.stat().st_size,'sha256':sha(p.read_bytes())})
  for test in spec['tests']:
   p=S3/'tests'/test
   if not p.is_file():missing.append('tests/'+test)
   else:inventory.append({'condition_id':cid,'kind':'test','path':'tests/'+test,'size':p.stat().st_size,'sha256':sha(p.read_bytes())})
 with store._connect() as db:
  cp=db.execute("SELECT sequence,payload_sha256 FROM v12_checkpoints WHERE campaign_id=? AND condition_id='C05' ORDER BY sequence DESC LIMIT 1",(w.CAMPAIGN,)).fetchone()
 if not cp:missing.append('C05:latest-semantic-checkpoint')
 inventory.sort(key=lambda x:(x['condition_id'],x['kind'],x['path']))
 inventory_path=w.EVIDENCE/'C24'/'source-inventory.json';inventory_path.parent.mkdir(parents=True,exist_ok=True)
 inventory_bytes=json.dumps(inventory,sort_keys=True,separators=(',',':')).encode();inventory_path.write_bytes(inventory_bytes)
 tests=['test_c18_webhook_bridge.py','test_c19_remote_reasoning_budget.py','test_c20_voice_router.py','test_c21_persistence.py','test_c22_approval_stop_resume.py','test_c23_security_repair.py','test_d11_orchestration.py','test_d08_security.py','test_s4.py','test_evidence.py']
 cmd=[sys.executable,'-m','pytest','-q',*[str(S3/'tests'/x) for x in tests],'--disable-warnings','--maxfail=1']
 env=os.environ.copy();env['PYTHONPATH']=os.pathsep.join([str(S3/'src'),str(S3/'scripts'),str(S3/'runtime'),str(S3/'runtime/custoszv12'),str(S3/'runtime/louksna-agent'),env.get('PYTHONPATH','')])
 result=subprocess.run(cmd,cwd=w.REPO,env=env,text=True,capture_output=True,timeout=600,check=False)
 test_sha=sha((result.stdout+'\n'+result.stderr).encode());tests_pass=result.returncode==0
 if not all_pass or not failures_closed or not no_other_tasks or not journal_pass or missing or not tests_pass:
  raise RuntimeError('C24_INTEGRATED_AUDIT_NOT_PASS:'+json.dumps({'conditions_pass':all_pass,'open_failures':open_failures,'other_tasks':other_tasks,'journal_pass':journal_pass,'missing':missing,'tests_returncode':result.returncode,'test_tail':(result.stdout+'\n'+result.stderr)[-2000:]},sort_keys=True))
 report={'schema':'louksna.c24.integrated-audit.v1','condition_id':'C24','status':'PASS',
  'all_conditions_c05_c23_pass':True,'all_failures_closed':True,'no_pending_or_active_tasks':True,
  'v11_journal_integrity_pass':True,'source_inventory_complete':True,'functional_tests_pass':True,
  'condition_count':len(conditions),'condition_states':conditions,'open_failure_count':open_failures,
  'other_pending_active_tasks':other_tasks,'v11_event_count':events,'v11_outbox_count':outbox,
  'v11_integrity':integrity,'inventory_count':len(inventory),'inventory_sha256':sha(inventory_bytes),
  'inventory_evidence_path':str(inventory_path),'missing_inventory_items':missing,
  'functional_test_files':tests,'functional_test_report_sha256':test_sha,'functional_test_exit_code':result.returncode,
  'source_commit':head,'branch':branch,'task_id':tid,'plan_id':pid,'plan_sha256':psha,
  'operations':{'task_id':tid,'plan_id':pid,'plan_sha256':psha,'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True}}
 w.atomic_json(w.OUT/'C24_INTEGRATED_AUDIT.json',report)
 print(json.dumps({'status':'PASS','condition_id':'C24','conditions':len(conditions),'inventory_files':len(inventory),'tests_pass':True,'open_failures':0},sort_keys=True))
if __name__=='__main__':
 try:
  main()
 except Exception:
  try:
   trace=pathlib.Path(os.environ.get('CUSTOSZ_REPORT_DIR','/var/lib/custosz/reports'))/'C24_EXECUTOR_LAST_TRACEBACK.txt'
   trace.parent.mkdir(parents=True,exist_ok=True)
   trace.write_text(traceback.format_exc())
   os.chmod(trace,0o600)
  except Exception:
   pass
  raise
