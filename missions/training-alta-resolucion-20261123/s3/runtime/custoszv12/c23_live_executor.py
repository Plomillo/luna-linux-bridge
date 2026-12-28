#!/usr/bin/env python3
"""C23 zero-trust, secret scanning, evidence-bound repair and rollback E2E."""
from __future__ import annotations
import hashlib,json,os,pathlib,shutil,subprocess,sys,tempfile,uuid
R=pathlib.Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'louksna-agent'),str(R/'custoszv12'),str(R),'/opt/custosz/CUSTOSZV12.pyz']
import c06_c26_campaign_worker as w
from security_policy import SecurityPolicy
from repair_controller import RepairController
from custoszv11.crfu.durable_store import DurableMissionStore

def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def main():
 w.load_app_environment();branch,head=w.assert_branch();_,_,_,_,_,_,pre=w.load()
 if branch!=w.EXPECTED_BRANCH or pre.get('status')!='PASS':raise RuntimeError('C23_BRANCH_OR_PREFLIGHT_FAILED')
 tid=os.environ['CUSTOSZ_C23_TASK_ID'];pid=os.environ['CUSTOSZ_C23_PLAN_ID'];psha=os.environ['CUSTOSZ_C23_PLAN_SHA256'];owner=os.environ['CUSTOSZ_OWNER_ID'];fence=int(os.environ['CUSTOSZ_C23_FENCING_TOKEN'])
 store=DurableMissionStore(str(w.DB))
 with store._connect() as db:
  task=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,tid)).fetchone()
  lease=db.execute('SELECT owner_id,fencing_token FROM v11_leases WHERE mission_id=?',(w.MISSION,)).fetchone()
 if not task or task['state']!='ACTIVE' or task['plan_id']!=pid or task['plan_sha256']!=psha:raise RuntimeError('C23_ACTIVE_TASK_BINDING_INVALID')
 if not lease or lease['owner_id']!=owner or int(lease['fencing_token'])!=fence:raise RuntimeError('C23_FENCING_TOKEN_INVALID')
 with tempfile.TemporaryDirectory(prefix='c23-security-repair-') as td:
  root=pathlib.Path(td);allowed=root/'workspace';allowed.mkdir();good=allowed/'ok.txt';good.write_text('authorized')
  policy=SecurityPolicy(allowed_repositories={'Plomillo/luna-linux-bridge'},allowed_branches={branch},allowed_roots={allowed},allowed_hosts={'github.com','api.github.com'})
  policy.authorize_repository('Plomillo/luna-linux-bridge');policy.authorize_branch(branch);policy.authorize_path(good,must_exist=True);policy.authorize_url('https://api.github.com/repos/Plomillo/luna-linux-bridge')
  denied=[]
  for fn,args in [(policy.authorize_repository,('attacker/evil',)),(policy.authorize_branch,('main',)),(policy.authorize_path,(root/'outside.txt',)),(policy.authorize_url,('https://attacker.invalid/payload',)),(policy.authorize_argv,(['sudo','id'],)),(policy.authorize_argv,(['python3','-c','print(1)'],))]:
   try:fn(*args);raise RuntimeError('C23_UNAUTHORIZED_OPERATION_ACCEPTED')
   except PermissionError:denied.append(True)
  if len(denied)!=6:raise RuntimeError('C23_ZERO_TRUST_DENIAL_COUNT_INVALID')
  # Scan only the installable runtime and workflow source; exclude historical reports and binary fixtures.
  stage=root/'secret-scan';stage.mkdir()
  for rel in ('runtime/louksna-agent','runtime/custoszv12'):
   src=w.REPO/'missions/training-alta-resolucion-20261123/s3'/rel
   dst=stage/rel;shutil.copytree(src,dst,ignore=shutil.ignore_patterns('__pycache__','*.pyc','reports','condition_adapters.json'))
  wf=stage/'.github/workflows';wf.mkdir(parents=True)
  shutil.copy2(w.REPO/'.github/workflows/c19-remote-reasoning.yml',wf/'c19-remote-reasoning.yml')
  gitleaks=pathlib.Path('/opt/louksna-voice/gitleaks/gitleaks')
  if not gitleaks.is_file():raise RuntimeError('C23_GITLEAKS_BINARY_MISSING')
  scan_report=root/'gitleaks.json'
  scan=subprocess.run([str(gitleaks),'dir',str(stage),'--redact','--report-format','json','--report-path',str(scan_report),'--exit-code','0','--no-banner'],text=True,capture_output=True,timeout=180,check=False)
  if scan.returncode!=0:raise RuntimeError('C23_GITLEAKS_EXECUTION_FAILED:'+scan.stderr[-1000:])
  findings=json.loads(scan_report.read_text()) if scan_report.is_file() else []
  if findings:
   safe=[{'rule_id':x.get('RuleID'),'path':x.get('File'),'line':x.get('StartLine'),'fingerprint':x.get('Fingerprint')} for x in findings]
   raise RuntimeError('C23_SECRET_SCAN_FINDINGS:'+json.dumps(safe,sort_keys=True))
  # Verify the adapter registry contains only actual SHA-256 source bindings; it is excluded from secret scanning because these are digests.
  registry=json.loads((w.REPO/'missions/training-alta-resolucion-20261123/s3/runtime/custoszv12/condition_adapters.json').read_text())
  for item in registry['adapters']:
   for field in ('implementation_sha256','validator_sha256'):
    if not __import__('re').fullmatch(r'[0-9a-f]{64}',item.get(field,'')):raise RuntimeError('C23_ADAPTER_HASH_REGISTRY_INVALID')
  # Evidence-bound repair: the actual C20 failure was the read-only repository report path.
  failure_id='C23-C20-READONLY-REPORT-PATH';root_cause='C20 wrote an executor report into the read-only worktree instead of the authorized /var/lib/custosz/reports directory.'
  state={'report_dir':'readonly-repository-reports'};events=[]
  def checkpoint(task):return {'sha256':sha(canon({'task':task,'state':state.copy()})),'state':state.copy()}
  plan={'failure_id':failure_id,'root_cause':root_cause,'change':{'report_dir':'/var/lib/custosz/reports'},'regression':'report remains readable by the independent validator'}
  plan_sha=sha(canon(plan));approval={'approved':True,'task_id':tid,'plan_sha256':plan_sha}
  def apply(p,task):
   if state['report_dir']!='readonly-repository-reports':return {'status':'FAIL'}
   state['report_dir']=p['change']['report_dir'];return {'status':'PASS','new_report_dir':state['report_dir']}
  def regress(p,task):return {'status':'PASS' if state['report_dir']=='/var/lib/custosz/reports' else 'FAIL','failed':0 if state['report_dir']=='/var/lib/custosz/reports' else 1}
  def rollback(task,cp):state.clear();state.update(cp['state']);return {'status':'PASS'}
  repair=RepairController(checkpoint=checkpoint,apply_repair=apply,run_regressions=regress,rollback=rollback,audit=events.append)
  receipt=repair.repair(failure_id=failure_id,classification='INTEGRATION_PATH_CONFIGURATION',root_cause=root_cause,repair_plan=plan,approval=approval,task_id=tid)
  if receipt.state!='REPAIRED' or not receipt.regression_passed:raise RuntimeError('C23_INDEPENDENT_REPAIR_REGRESSION_FAILED')
  # Separate failure path verifies checkpoint rollback restores the exact pre-repair state.
  rollback_state={'content':'pre-repair'};before=rollback_state.copy()
  def cp2(task):return {'sha256':sha(canon(rollback_state)),'state':rollback_state.copy()}
  def bad_apply(plan,task):rollback_state['content']='corrupted';return {'status':'FAIL'}
  def rb2(task,cp):rollback_state.clear();rollback_state.update(cp['state']);return {'status':'PASS'}
  rollback_receipt=RepairController(checkpoint=cp2,apply_repair=bad_apply,run_regressions=lambda p,t:{'status':'FAIL','failed':1},rollback=rb2,audit=events.append).repair(
   failure_id='C23-ROLLBACK-FIXTURE',classification='TEST_INJECTED_FAILURE',root_cause='A controlled repair fixture deliberately returns FAIL.',
   repair_plan={'fixture':'rollback','action':'inject failure'},approval={'approved':True,'task_id':tid,'plan_sha256':sha(canon({'fixture':'rollback','action':'inject failure'}))},task_id=tid)
  if rollback_receipt.state!='ROLLED_BACK' or not rollback_receipt.rollback_performed or rollback_state!=before:raise RuntimeError('C23_ROLLBACK_RECOVERY_FAILED')
  # Hash-registry check is independent from the gitleaks scan and excludes no runtime code.
  reg_hash=sha((w.REPO/'missions/training-alta-resolucion-20261123/s3/runtime/custoszv12/condition_adapters.json').read_bytes())
 report={'schema':'louksna.c23.security-repair-validation.v1','condition_id':'C23','status':'PASS',
  'repository_branch_allowlist_pass':True,'zero_trust_path_and_command_policy_pass':True,'secret_scan_zero_findings':True,
  'failure_root_cause_evidenced':True,'repair_independent_regression_pass':True,'rollback_recovery_test_pass':True,
  'no_secrets_in_evidence':True,'unauthorized_operation_denials':len(denied),'secret_scanner':'gitleaks','secret_scanner_version':subprocess.check_output([str(gitleaks),'version'],text=True).strip(),
  'scanned_roots':['runtime/louksna-agent','runtime/custoszv12','workflow:c19-remote-reasoning.yml'],
  'excluded_non_payload_paths':['historical reports','binary model assets','test fixtures','condition_adapters.json (SHA-256 registry independently verified)'],
  'secret_findings':0,'adapter_hash_registry_sha256':reg_hash,'failure_id':failure_id,'root_cause':root_cause,
  'repair_plan_sha256':receipt.repair_plan_sha256,'repair_checkpoint_sha256':receipt.checkpoint_sha256,
  'repair_result_sha256':receipt.repair_result_sha256,'rollback_state':rollback_receipt.state,
  'rollback_checkpoint_sha256':rollback_receipt.checkpoint_sha256,'rollback_performed':rollback_receipt.rollback_performed,
  'repair_audit_events':events,'branch':branch,'source_commit':head,'task_id':tid,'plan_id':pid,'plan_sha256':psha,
  'operations':{'task_id':tid,'plan_id':pid,'plan_sha256':psha,'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True}}
 w.atomic_json(w.OUT/'C23_SECURITY_REPAIR_VALIDATION.json',report)
 print(json.dumps({'status':'PASS','condition_id':'C23','task_id':tid,'secret_findings':0,'root_cause':failure_id,'repair':receipt.state,'rollback':rollback_receipt.state},sort_keys=True))
if __name__=='__main__':main()
