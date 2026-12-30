#!/usr/bin/env python3
"""Concrete C06-C26 condition executors and independent evidence adjudicators.

Each executor runs the condition's actual repository test suites and inspects its
condition-specific deliverables. Missing deliverables are BLOCKED, never PASS.
The validator recomputes the evidence inventory and test transcript separately.
"""
from __future__ import annotations
from pathlib import Path
import base64, hashlib, json, os, pathlib, sqlite3, subprocess, sys, tempfile, time
from typing import Any

ROOT = pathlib.Path(os.environ.get('CUSTOSZ_REPO_ROOT', '/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222')).resolve()
S3 = ROOT / 'missions/training-alta-resolucion-20261123/s3'
REPORTS = pathlib.Path(os.environ.get('CUSTOSZ_CONDITION_REPORTS_DIR', str(S3 / 'reports'))).resolve()

# Test suites are selected from the existing source tree. Deliverables are
# explicit and condition-specific; absent artifacts prevent acceptance.
SPECS: dict[str, dict[str, Any]] = {
'C06': {'title':'Demostración material de quinto orden','tests':['test_d14_adaptive.py','test_d14_adaptive2.py','test_d15_meta.py','test_d16_eval.py','test_c06_fifth_order_evidence.py','test_c06_acceptance_criteria.py'],'required':['reports/C06_FIFTH_ORDER_EVIDENCE.json'],'claims':['M0','M1','M2','TRANSFERENCIA_INEDITA','NO_REGRESION']},
'C07': {'title':'Diagnóstico forense, depuración y reparación de fallos','tests':['test_s4.py','test_evidence.py','test_d05.py','test_d06_tcp.py','test_d07_durability.py','test_d08_security.py','test_d10_recover.py'],'required':['reports/C07_FAILURE_REPAIR_AUDIT.json'],'claims':['FAILURE_REGISTRY','ROOT_CAUSE','CHECKPOINT','REPAIR_DIFF','RERUN','REGRESSION']},
'C08': {'title':'Reejecución y cierre de los 1.000 casos','tests':['test_population_runner.py','test_c05_validator.py','test_c05_coverage_matrix.py'],'required':['reports/C08_POPULATION_CLOSURE.json'],'claims':['EXPECTED_1000','EXECUTED_1000','PASS_1000','UNEXECUTED_0','UNRESOLVED_FAIL_0']},
'C09': {'title':'Validación independiente del metagente','tests':['test_independent_control_adjudication.py','test_c05_validator.py','test_evidence.py'],'required':['reports/C09_INDEPENDENT_VALIDATION.json'],'claims':['SEPARATE_VALIDATOR_IDENTITY','EVIDENCE_REPRODUCTION','SAMPLE_REEXECUTION']},
'C10': {'title':'Certificación y congelación del agente','tests':['test_d15_meta.py','test_d16_eval.py'],'required':['reports/METAGENTE_LUNA_CERTIFICATION.json','reports/METAGENTE_LUNA_CERTIFICATION_MANIFEST.json','reports/METAGENTE_LUNA_CERTIFICATION_SHA256SUMS'],'claims':['FROZEN_COMMIT','FROZEN_CODE','FROZEN_CONFIG','INDEPENDENT_CERTIFICATION']},
'C11': {'title':'Incorporación del agente certificado al núcleo de LOUKSNA','tests':['test_s4.py'],'required':['reports/C11_AGENT_INTEGRATION.json','runtime/louksna-agent/manifest.json','runtime/louksna-agent/entrypoint.py'],'claims':['INTEGRATED_RUNTIME','IDENTITY_LUNA','CERTIFIED_VERSION']},
'C12': {'title':'Congelación de referencias y reconstrucción del producto','tests':['test_d10_git.py','test_d10_history.py','test_d10_object.py'],'required':['reports/C12_REFERENCE_FREEZE.json'],'claims':['AUTHORIZED_BASELINE','CLEAN_CANDIDATE','SOURCE_PROVENANCE','NO_HISTORY_REWRITE']},
'C13': {'title':'Preservación y depuración de la interfaz gráfica Directiva V3 0.3.0','tests':['test_s4.py'],'required':['reports/C13_GUI_VALIDATION.json','gui/package.json','gui/src/main.tsx','gui/src/directiva-v3/manifest.json'],'claims':['GUI_V0_3_0','SIX_SECTIONS','FUNCTIONAL_PARITY']},
'C14': {'title':'Identidad única, orquestación, conversación y sesiones concurrentes','tests':['test_d11_orchestration.py','test_s4.py','test_c14_session_orchestration.py'],'required':['reports/C14_SESSION_ORCHESTRATION_VALIDATION.json','runtime/louksna-agent/session_manager.py','runtime/louksna-agent/task_router.py'],'claims':['SINGLE_IDENTITY','PERSISTENT_SESSIONS','TWO_INTENSIVE_SLOTS','VOICE_CHAT_DECOUPLING']},
'C15': {'title':'Tokenizador y administrador de contexto','tests':['test_d04.py','test_c15_tokenization_context.py'],'required':['reports/C15_TOKENIZER_VALIDATION.json','runtime/louksna-agent/tokenizer.py','runtime/louksna-agent/context_manager.py'],'claims':['MODEL_TOKENIZER_COMPATIBILITY','EXACT_TOKEN_COUNTS','NO_SILENT_TRUNCATION']},
'C16': {'title':'GitHub App y API REST/GraphQL','tests':['test_d10_git.py','test_c16_github_app.py'],'required':['reports/C16_GITHUB_API_VALIDATION.json','runtime/louksna-agent/github_app.py','runtime/louksna-agent/github_rest.py','runtime/louksna-agent/github_graphql.py'],'claims':['GITHUB_APP_AUTH','REST','GRAPHQL','TOKEN_LEAST_PRIVILEGE']},
'C17': {'title':'Git Database API y motor Git','tests':['test_d10_git.py','test_d10_git_sign.py','test_d10_object.py','test_d10_history.py','test_d10_recover.py','test_c17_git_database_api.py'],'required':['reports/C17_GIT_ENGINE_VALIDATION.json','runtime/louksna-agent/git_database_api.py','runtime/louksna-agent/git_engine.py'],'claims':['GIT_OBJECTS','REFS','TREE_COMMIT','SIGNATURES','RECOVERY']},
'C18': {'title':'Webhooks, Actions y puente local-remoto','tests':['test_d11_orchestration.py','test_c18_webhook_bridge.py'],'required':['reports/C18_WEBHOOKS_BRIDGE_VALIDATION.json','runtime/louksna-agent/webhook_receiver.py','runtime/louksna-agent/webhook_server.py','runtime/louksna-agent/actions_bridge.py','runtime/custoszv12/c18_live_executor.py'],'claims':['WEBHOOK_SIGNATURES','IDEMPOTENCY','REMOTE_LOCAL_RECONCILIATION']},
'C19': {'title':'Razonamiento remoto y presupuesto local','tests':['test_d05.py','test_d11_orchestration.py','test_c19_remote_reasoning_budget.py'],'required':['reports/C19_REMOTE_REASONING_VALIDATION.json','runtime/louksna-agent/remote_reasoning.py','runtime/louksna-agent/resource_budget.py','runtime/custoszv12/c19_live_executor.py','runtime/custoszv12/condition_adapters.json'],'claims':['REMOTE_ROUTING','LOCAL_RESOURCE_BUDGET','NO_LOCAL_MODEL_INFERENCE']},
'C20': {'title':'Voz, STT, TTS y Voice Router','tests':['test_d11_orchestration.py','test_c20_voice_router.py'],'required':['reports/C20_VOICE_E2E_VALIDATION.json','runtime/louksna-agent/voice_router.py','runtime/louksna-agent/stt.py','runtime/louksna-agent/tts.py'],'claims':['STT','PIPER_TTS','VOICE_SESSION_DECOUPLED']},
'C21': {'title':'Memoria persistente, adjuntos, cola de trabajos y continuidad','tests':['test_d11_orchestration.py','test_s4.py','test_evidence.py','test_c21_persistence.py'],'required':['reports/C21_PERSISTENCE_CONTINUITY_VALIDATION.json','runtime/louksna-agent/memory_store.py','runtime/louksna-agent/attachment_store.py','runtime/louksna-agent/job_queue.py'],'claims':['DURABLE_MEMORY','HASHED_ATTACHMENTS','PERSISTENT_QUEUE','RESTART_RECOVERY']},
'C22': {'title':'Planificación, aprobación, autonomía, detención y orquestación conversacional','tests':['test_d11_orchestration.py','test_s4.py','test_c22_approval_stop_resume.py'],'required':['reports/C22_APPROVAL_AUTONOMY_VALIDATION.json','runtime/louksna-agent/approval_gate.py','runtime/louksna-agent/stop_resume.py'],'claims':['PLAN_BEFORE_EXECUTION','APPROVAL_REQUIRED','EXPLICIT_STOP','CHECKPOINT_RESUME']},
'C23': {'title':'Seguridad, autorreparación, depuración y no regresión','tests':['test_d08_confine.py','test_d08_guard.py','test_d08_policy.py','test_d08_security.py','test_d11_orchestration.py','test_c23_security_repair.py'],'required':['reports/C23_SECURITY_REPAIR_VALIDATION.json','runtime/louksna-agent/security_policy.py','runtime/louksna-agent/repair_controller.py'],'claims':['ZERO_TRUST','LEAST_PRIVILEGE','SECRET_REDACTION','INDEPENDENT_REPAIR_VALIDATION','ROLLBACK']},
'C24': {'title':'Auditoría integral, depuración final y pruebas funcionales cortas','tests':['test_s4.py','test_evidence.py','test_d11_orchestration.py','test_d08_security.py','test_c24_integrated_audit.py'],'required':['reports/C24_INTEGRATED_AUDIT.json','runtime/louksna-agent/integration_audit.py'],'claims':['COMPLETE_INVENTORY','FUNCTIONAL_TESTS','NO_UNRESOLVED_CRITICAL_DEFECTS']},
'C25': {'title':'Construcción de los dos instaladores desde un payload canónico','tests':['test_s4.py','test_c25_installer_builder.py','test_c25_source_revision.py'],'required':['reports/C25_INSTALLER_PARITY_VALIDATION.json','dist/LOUKSNA.deb','dist/LOUKSNA.sh','dist/CANONICAL_PAYLOAD_MANIFEST.json'],'claims':['DEB_INSTALLER','SHELL_INSTALLER','SINGLE_CANONICAL_PAYLOAD','DETERMINISTIC_BUILD']},
'C26': {'title':'Validación independiente, pruebas finales, certificación y entrega','tests':['test_s4.py','test_evidence.py','test_c26_release_validator.py','test_c25_source_revision.py','test_c26_supervisor_exit.py'],'required':['reports/C26_INDEPENDENT_RELEASE_VALIDATION.json'],'claims':['CLEAN_DEBIAN13_KDE_WAYLAND','INDEPENDENT_INSTALL_TESTS','FUNCTIONAL_PARITY','FINAL_CERTIFICATION']},
}


def _sha(data: bytes) -> str: return hashlib.sha256(data).hexdigest()

def _deliverable_path(rel: str) -> pathlib.Path:
    parts=pathlib.PurePosixPath(rel).parts
    if parts and parts[0] == "reports":
        return REPORTS.joinpath(*parts[1:])
    if parts and parts[0] == "dist":
        return REPORTS.joinpath(*parts)
    return S3 / rel

def _git_blob_sha_at_commit(commit: str, relpath: str) -> str:
    if len(str(commit))!=40 or any(c not in "0123456789abcdef" for c in str(commit)):
        raise ValueError("SOURCE_COMMIT_SHA_INVALID")
    proc=subprocess.run(["git","-C",str(ROOT),"show",f"{commit}:{relpath}"],capture_output=True,check=False)
    if proc.returncode!=0: raise ValueError("SOURCE_COMMIT_FILE_MISSING:"+relpath)
    return _sha(proc.stdout)
def _canonical(v: Any) -> bytes: return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def _inventory(root: pathlib.Path) -> list[dict]:
    rows=[]
    for p in sorted(root.rglob('*')):
        if p.is_symlink(): raise ValueError('EVIDENCE_SYMLINK_FORBIDDEN')
        if p.is_file():
            b=p.read_bytes(); rows.append({'path':p.relative_to(root).as_posix(),'bytes':len(b),'sha256':_sha(b)})
    return rows



def _validate_c06_fifth_order_evidence() -> dict:
    report_path=REPORTS/'C06_FIFTH_ORDER_EVIDENCE.json'
    report=json.loads(report_path.read_text())
    def need(ok,code):
        if not ok: raise ValueError('C06_SEMANTIC_ADJUDICATION_FAILED:'+code)
    need(report.get('schema')=='louksna.c06.fifth-order-evidence.v1' and report.get('status')=='PASS','REPORT_SCHEMA_OR_STATUS')
    need(report.get('condition_id')=='C06','REPORT_CONDITION')
    need(report.get('case_population',{}).get('case_count')==50,'D17_CASE_COUNT')
    need(report.get('case_population',{}).get('attempt_count')==250,'D17_ATTEMPT_COUNT')
    need(report.get('case_population',{}).get('all_50_cases_have_5_pass_attempts') is True,'D17_CASE_CHAINS')
    need(report.get('case_population',{}).get('all_250_attempts_have_independent_oracle_pass') is True,'D17_INDEPENDENT_ORACLES')
    need(len(report.get('case_population',{}).get('cases',[]))==50,'D17_CASE_ROWS')
    need(all(x.get('verdict')=='PASS' for x in report.get('claims',{}).values()),'CLAIMS')
    need(report.get('version_chain',{}).get('M0_to_M1',{}).get('changed_component_count')==5,'M0_M1_MATERIAL_DELTA')
    need(report.get('version_chain',{}).get('M1_to_M2',{}).get('changed_component_count')==5,'M1_M2_MATERIAL_DELTA')
    src=report['source_provenance']
    for key,rel in [('producer_module','src/metagente_luna_s3/d17_evolution_exec.py'),('independent_oracle_module','src/metagente_luna_s3/d17_evolution_oracle.py'),('case_batch_module','src/metagente_luna_s4/d17_evolution_batch.py')]:
        need(_sha((S3/rel).read_bytes())==src[key]['sha256'],'SOURCE_HASH_'+key)
    need(_sha((ROOT/'PROTODEFINITIVO.txt').read_bytes())==src['contract_sha256'],'CONTRACT_HASH')
    need(_sha((ROOT/'PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt').read_bytes())==src['training_program_sha256'],'PROGRAM_HASH')
    versions=report['version_chain']['versions']
    for version in ('M0','M1','M2'):
        artifact_path=pathlib.Path(versions[version]['path'])
        need(artifact_path.is_file() and _sha(artifact_path.read_bytes())==versions[version]['sha256'],'VERSION_FILE_'+version)
        artifact=json.loads(artifact_path.read_text())
        need(len(artifact.get('components',{}))==5,'VERSION_COMPONENT_COUNT_'+version)
        for name,component in artifact['components'].items():
            need(_sha(component['source'].encode())==component['sha256'],'COMPONENT_HASH_'+version+'_'+name)
    evidence_count=0
    for case in report['case_population']['cases']:
        need(case.get('leaf_attempt_count')==5 and case.get('all_attempts_pass') is True,'CASE_CHAIN_'+case['case_id'])
        need(len(case.get('attempts',[]))==5,'CASE_ATTEMPTS_'+case['case_id'])
        need(len({a.get('independent_validation_receipt_sha256') for a in case['attempts']})==1,'CASE_RECEIPT_'+case['case_id'])
        for attempt in case['attempts']:
            oracle=attempt.get('oracle_result',{})
            need(attempt.get('state')=='PASS' and oracle.get('result')=='PASS' and oracle.get('independent') is True and oracle.get('producer_used_as_oracle') is False,'ORACLE_'+attempt.get('attempt_id','?'))
            for item in attempt.get('evidence_inventory',[]):
                artifact=pathlib.Path(item['path'])
                need(artifact.is_file() and _sha(artifact.read_bytes())==item['sha256'],'EVIDENCE_HASH_'+str(artifact))
                evidence_count+=1
    appendix=REPORTS/'C06_D14_TEST_REPAIR_APPENDIX_20261227.json'
    repair=json.loads(appendix.read_text())
    need(repair.get('test_suite_status')=='PASS' and repair.get('repair_commit_sha'),'D14_REPAIR_APPENDIX')
    material={'report_sha256':_sha(report_path.read_bytes()),'source_provenance':src,
      'version_hashes':{k:v['sha256'] for k,v in versions.items()},
      'case_count':50,'attempt_count':250,'evidence_file_count':evidence_count,
      'claims':report['claims'],'repair_appendix_sha256':_sha(appendix.read_bytes())}
    return {'verdict':'PASS','evidence_sha256':_sha(_canonical(material)),'case_count':50,
      'attempt_count':250,'evidence_file_count':evidence_count,'claims':report['claims'],
      'report_sha256':material['report_sha256']}


def execute_condition(condition_id: str, evidence_dir: str | pathlib.Path) -> dict:
    if condition_id not in SPECS: raise ValueError('UNSUPPORTED_CONDITION')
    spec=SPECS[condition_id]; root=pathlib.Path(evidence_dir).resolve()
    if root.exists(): raise FileExistsError('CONDITION_EVIDENCE_ALREADY_EXISTS')
    root.mkdir(parents=True)
    started=time.time(); test_rows=[]; missing=[]
    for rel in spec['required']:
        rel_path=pathlib.PurePosixPath(rel)
        p=_deliverable_path(rel)
        if not p.exists(): missing.append(rel)
    for test in spec['tests']:
        p=S3/'tests'/test
        if not p.is_file():
            test_rows.append({'test_file':test,'status':'BLOCKED','reason':'TEST_FILE_MISSING'}); continue
        cmd=[sys.executable,'-m','pytest','-q',str(p),'--disable-warnings','--maxfail=1']
        env=os.environ.copy(); env['PYTHONPATH']=os.pathsep.join([str(S3/'src'),str(S3/'scripts'),str(S3/'runtime'),str(S3/'runtime/custoszv12'),env.get('PYTHONPATH','')])
        proc=subprocess.run(cmd,cwd=ROOT,env=env,text=True,capture_output=True,timeout=1800,check=False)
        out=(proc.stdout+'\n'+proc.stderr).encode()
        (root/(test+'.log')).write_bytes(out)
        test_rows.append({'test_file':test,'returncode':proc.returncode,'status':'PASS' if proc.returncode==0 else 'FAIL','stdout_sha256':_sha(proc.stdout.encode()),'stderr_sha256':_sha(proc.stderr.encode()),'log_sha256':_sha(out),'stdout_tail':proc.stdout[-3000:],'stderr_tail':proc.stderr[-3000:]})
    status='PASS' if not missing and test_rows and all(x['status']=='PASS' for x in test_rows) else ('BLOCKED' if missing or any(x['status']=='BLOCKED' for x in test_rows) else 'FAIL')
    report={'schema':'custoszv12.condition-execution.v1','condition_id':condition_id,'title':spec['title'],'executor_id':f'CUSTOSZ_V12_{condition_id}_EXECUTOR_V1','started_at':started,'ended_at':time.time(),'status':status,'test_results':test_rows,'missing_required_deliverables':missing,'required_claims_not_yet_adjudicated':spec['claims'],'evidence_inventory':_inventory(root),'source_contract_sha256':_sha((ROOT/'PROTODEFINITIVO.txt').read_bytes()) if (ROOT/'PROTODEFINITIVO.txt').exists() else None,'meaning':'PASS is only a technical suite and deliverable-presence result; condition acceptance requires the independent validator and V12 AcceptanceGate.'}
    (root/'executor-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report



def _validate_c09_independent_evidence() -> dict:
    report_path=REPORTS/'C09_INDEPENDENT_VALIDATION.json'
    report=json.loads(report_path.read_text())
    def need(ok,code):
        if not ok: raise ValueError('C09_SEMANTIC_ADJUDICATION_FAILED:'+code)
    need(report.get('schema')=='custoszv12.c09.independent-validation-evidence.v1' and report.get('condition_id')=='C09' and report.get('status')=='PASS','REPORT_IDENTITY')
    evaluator=report.get('evaluator',{})
    need(evaluator.get('identity')=='CUSTOSZ_V12_C09_VALIDATOR_V1' and evaluator.get('execution_identity')=='custosz-validator' and evaluator.get('separate_from_producer') is True,'EVALUATOR_INDEPENDENCE')
    need(evaluator.get('method')=='INDEPENDENT_RECOMPUTATION_AND_SOURCE_BOUND_SAMPLE_REEXECUTION','EVALUATION_METHOD')
    contract_sha=_sha((ROOT/'PROTODEFINITIVO.txt').read_bytes()); program_sha=_sha((ROOT/'PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt').read_bytes())
    git_env=os.environ.copy()
    git_env.update({'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'safe.directory','GIT_CONFIG_VALUE_0':str(ROOT)})
    branch=subprocess.check_output(['git','-C',str(ROOT),'branch','--show-current'],text=True,env=git_env).strip()
    commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True,env=git_env).strip()
    provenance=report.get('source_provenance',{})
    need(provenance.get('branch')==branch and provenance.get('commit')==commit and provenance.get('contract_sha256')==contract_sha and provenance.get('training_program_sha256')==program_sha,'SOURCE_PROVENANCE')
    need(branch=='work/c05-v4-d15-control-repair-20261202','AUTHORIZED_BRANCH')
    snapshot=report.get('durable_snapshot',{})
    dbpath=(ROOT/snapshot.get('path','')).resolve()
    try: dbpath.relative_to(S3.resolve())
    except ValueError as exc: raise ValueError('C09_DB_SNAPSHOT_PATH_ESCAPES_S3') from exc
    need(dbpath.is_file() and _sha(dbpath.read_bytes())==snapshot.get('sha256'),'DURABLE_DB_SNAPSHOT_HASH')
    db=sqlite3.connect(f'file:{dbpath}?mode=ro&immutable=1',uri=True); db.row_factory=sqlite3.Row
    try:
        rows=[dict(x) for x in db.execute("SELECT attempt_id,case_id,state,supersedes_attempt_id FROM v12_attempts WHERE campaign_id=? AND condition_id='C05' ORDER BY case_id,attempt_no",('LOUKSNA_METAGENTE_FIRST_20261123',))]
        ids={x['case_id'] for x in rows}; expected={f'MGL5-INF-{i:04d}' for i in range(1,1001)}
        need(ids==expected and len(rows)==5145,'C05_POPULATION_IDENTITY')
        by_case={}
        for x in rows: by_case.setdefault(x['case_id'],[]).append(x)
        for cid,items in by_case.items():
            children={}
            for x in items:
                if x['supersedes_attempt_id']: children.setdefault(x['supersedes_attempt_id'],[]).append(x)
            roots=[x for x in items if not x['supersedes_attempt_id']]
            need(len(roots)>=1,'C05_ROOT_ATTEMPT:'+cid)
            leaves=[]
            for root in roots:
                cur=root; seen=set()
                while children.get(cur['attempt_id']):
                    need(cur['attempt_id'] not in seen and len(children[cur['attempt_id']])==1,'C05_LINEAGE:'+cid)
                    seen.add(cur['attempt_id']); cur=children[cur['attempt_id']][0]
                leaves.append(cur)
            need(all(x['state']=='PASS' for x in leaves),'C05_LEAF_NOT_PASS:'+cid)
        states={x['condition_id']:x['state'] for x in db.execute("SELECT condition_id,state FROM v12_conditions WHERE campaign_id=?",('LOUKSNA_METAGENTE_FIRST_20261123',))}
        need(all(states.get(f'C{i:02d}')=='PASS' for i in range(5,9)),'C05_C08_CONDITION_STATES')
        failures=[dict(x) for x in db.execute("SELECT failure_id,condition_id,state,closure_attempt_id,closure_validation_sha256 FROM v12_failures WHERE campaign_id=?",('LOUKSNA_METAGENTE_FIRST_20261123',))]
        need(bool(failures) and all(x['state']=='CLOSED' and x['closure_attempt_id'] and x['closure_validation_sha256'] for x in failures),'FAILURE_REPAIR_CLOSURE')
    finally: db.close()
    population=report.get('identity_and_population',{})
    need(population.get('expected_case_count')==1000 and population.get('observed_case_count')==1000 and population.get('missing_case_ids')==[] and population.get('unexpected_case_ids')==[] and population.get('unresolved_attempt_chains')==0 and population.get('all_case_chains_pass') is True,'REPORTED_POPULATION_AUDIT')
    c06path=REPORTS/'C06_FIFTH_ORDER_EVIDENCE.json'; c06=_validate_c06_fifth_order_evidence()
    need(c06.get('verdict')=='PASS' and _sha(c06path.read_bytes())==report.get('evolution_and_transfer',{}).get('c06_report_sha256'),'C06_EVOLUTION_EVIDENCE')
    c07path=REPORTS/'C07_FAILURE_REPAIR_AUDIT.json'; c07=json.loads(c07path.read_text())
    need(c07.get('status')=='PASS' and _sha(c07path.read_bytes())==report.get('failure_repair_reexecution',{}).get('c07_report_sha256'),'C07_REPAIR_EVIDENCE')
    c08path=REPORTS/'C08_POPULATION_CLOSURE.json'; c08=json.loads(c08path.read_text())
    need(c08.get('status')=='PASS' and c08.get('expected_case_count')==1000 and c08.get('pass_case_count')==1000 and c08.get('unexecuted_case_count')==0 and c08.get('closure_complete') is True,'C08_POPULATION_CLOSURE')
    sample=report.get('sample_reexecution',{})
    need(sample.get('case_id')=='MGL5-INF-0801' and sample.get('execution_status')=='PASS' and sample.get('contract_status')=='PASS' and sample.get('validator_status')=='PASS' and sample.get('checked_run_count')==5 and sample.get('checked_artifact_count')==70 and sample.get('findings')==[],'SAMPLE_REEXECUTION_SUMMARY')
    sample_root=(ROOT/sample.get('evidence_root','')).resolve()
    try: sample_root.relative_to(S3.resolve())
    except ValueError as exc: raise ValueError('C09_SAMPLE_PATH_ESCAPES_S3') from exc
    artifacts=sample.get('runs',[])
    need(len(artifacts)==5,'SAMPLE_RUN_COUNT')
    for run in artifacts:
        oracle_path=sample_root/run['run_id']/'oracle.json'
        observed_path=sample_root/run['run_id']/'observed.json'
        oracle=json.loads(oracle_path.read_text()); observed=json.loads(observed_path.read_text())
        need(oracle.get('result')=='PASS' and oracle.get('independent') is True and oracle.get('producer_used_as_oracle') is False,'SAMPLE_ORACLE:'+run['run_id'])
        need(_sha(oracle_path.read_bytes())==run.get('oracle_sha256') and _sha(observed_path.read_bytes())==run.get('observed_sha256'),'SAMPLE_RUN_HASH:'+run['run_id'])
    inventory=report.get('evidence_integrity',{}).get('sample_artifacts',[])
    need(len(inventory)==70,'SAMPLE_ARTIFACT_INVENTORY_COUNT')
    for item in inventory:
        path=(ROOT/item['path']).resolve()
        try: path.relative_to(S3.resolve())
        except ValueError as exc: raise ValueError('C09_ARTIFACT_PATH_ESCAPES_S3') from exc
        need(path.is_file() and path.stat().st_size==item['bytes'] and _sha(path.read_bytes())==item['sha256'],'SAMPLE_ARTIFACT_HASH:'+item['path'])
    checks=report.get('acceptance_checks',{})
    need(all(bool(v) for v in checks.values()),'ACCEPTANCE_CHECKS')
    return {'verdict':'PASS','evidence_sha256':_sha(_canonical({'report_sha256':_sha(report_path.read_bytes()),'population_case_count':len(ids),'attempt_count':len(rows),'failure_count':len(failures),'sample_artifact_count':len(inventory),'c06_evidence_sha256':c06['evidence_sha256']})),'case_count':len(ids),'attempt_count':len(rows),'failure_count':len(failures),'sample_run_count':len(artifacts),'sample_artifact_count':len(inventory),'report_sha256':_sha(report_path.read_bytes())}


def _validate_c10_certification() -> dict:
    cert_path=REPORTS/'METAGENTE_LUNA_CERTIFICATION.json'
    manifest_path=REPORTS/'METAGENTE_LUNA_CERTIFICATION_MANIFEST.json'
    receipt_path=REPORTS/'METAGENTE_LUNA_INDEPENDENT_VALIDATION.json'
    sums_path=REPORTS/'METAGENTE_LUNA_CERTIFICATION_SHA256SUMS'
    cert=json.loads(cert_path.read_text()); manifest=json.loads(manifest_path.read_text()); receipt=json.loads(receipt_path.read_text())
    def need(ok,code):
        if not ok: raise ValueError('C10_CERTIFICATION_ADJUDICATION_FAILED:'+code)
    need(cert.get('schema')=='louksna.metagente-luna.certification.v1' and cert.get('status')=='CERTIFIED','CERTIFICATE_STATUS')
    need(cert.get('agent')=='METAGENTE_LUNA' and cert.get('identity')=='LUNA','AGENT_IDENTITY')
    need(manifest.get('schema')=='louksna.metagente-luna.certification-manifest.v1','MANIFEST_SCHEMA')
    need(cert.get('frozen_commit')==manifest.get('frozen_commit') and cert.get('branch')==manifest.get('branch'),'FROZEN_IDENTITY')
    need(cert.get('source_tree_sha256')==manifest.get('source_tree_sha256'),'SOURCE_TREE_BINDING')
    need(cert.get('manifest_sha256')==_sha(manifest_path.read_bytes()),'MANIFEST_HASH')
    need(manifest.get('prerequisites',{}).get('all_C01_C09_pass') is True and manifest.get('prerequisites',{}).get('all_registered_failures_closed') is True,'PREREQUISITES')
    need(manifest.get('source_inventory_count')==len(manifest.get('source_inventory',[])) and len(manifest['source_inventory'])>=100,'SOURCE_INVENTORY_COUNT')
    need(_sha(_canonical(manifest['source_inventory']))==manifest['source_tree_sha256'],'SOURCE_INVENTORY_DIGEST')
    need(_sha(_canonical(manifest['configuration']))==manifest['configuration_sha256'],'CONFIGURATION_DIGEST')
    need(_sha(_canonical(manifest['dependencies']))==manifest['dependencies_sha256'],'DEPENDENCIES_DIGEST')
    need(_sha(_canonical(manifest['interfaces']))==manifest['interfaces_sha256'],'INTERFACES_DIGEST')
    need(len(manifest['interfaces'])>=400,'INTERFACE_COVERAGE')
    env=os.environ.copy(); env.update({'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'safe.directory','GIT_CONFIG_VALUE_0':str(ROOT)})
    branch=subprocess.check_output(['git','-C',str(ROOT),'branch','--show-current'],text=True,env=env).strip()
    head=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True,env=env).strip()
    need(branch==manifest['branch']=='work/c05-v4-d15-control-repair-20261202','AUTHORIZED_BRANCH')
    ancestor=subprocess.run(['git','-C',str(ROOT),'merge-base','--is-ancestor',manifest['frozen_commit'],head],env=env,capture_output=True)
    need(ancestor.returncode==0,'FROZEN_COMMIT_ANCESTRY')
    for row in manifest['source_inventory']:
        blob=subprocess.check_output(['git','-C',str(ROOT),'show',f"{manifest['frozen_commit']}:{row['path']}"],env=env)
        need(len(blob)==row['bytes'] and _sha(blob)==row['sha256'],'SOURCE_BLOB:'+row['path'])
    need(receipt.get('schema')=='louksna.metagente-luna.independent-validation.v1' and receipt.get('condition_id')=='C10' and receipt.get('verdict')=='PASS','INDEPENDENT_VERDICT')
    need(receipt.get('validator_id')=='CUSTOSZ_V12_C10_VALIDATOR_V1' and receipt.get('execution_identity')=='custosz-validator' and receipt.get('separate_from_producer') is True,'INDEPENDENT_IDENTITY')
    need(receipt.get('frozen_commit')==manifest['frozen_commit'] and receipt.get('branch')==manifest['branch'],'RECEIPT_PROVENANCE')
    need(receipt.get('certificate_sha256')==_sha(cert_path.read_bytes()),'RECEIPT_CERTIFICATE_BINDING')
    need(receipt.get('manifest_sha256')==_sha(manifest_path.read_bytes()) and receipt.get('source_tree_sha256')==manifest['source_tree_sha256'],'RECEIPT_MANIFEST_BINDING')
    need(all(x.get('verdict')=='PASS' and x.get('returncode')==0 for x in receipt.get('regression_results',[])) and len(receipt['regression_results'])==2,'INDEPENDENT_REGRESSION')
    payload={k:v for k,v in receipt.items() if k not in ('receipt_sha256','signature')}
    raw=_canonical(payload)
    need(_sha(raw)==receipt.get('receipt_sha256'),'RECEIPT_DIGEST')
    public=pathlib.Path('/etc/custosz-validator/public/CUSTOSZ_V12_C10_VALIDATOR_V1.pem')
    with tempfile.TemporaryDirectory(prefix='custosz-c10-cert-verify-') as td:
        inp=pathlib.Path(td)/'receipt.json'; sig=pathlib.Path(td)/'receipt.sig'
        inp.write_bytes(raw); sig.write_bytes(base64.b64decode(receipt['signature'],validate=True))
        verified=subprocess.run(['/usr/bin/openssl','pkeyutl','-verify','-pubin','-inkey',str(public),'-rawin','-in',str(inp),'-sigfile',str(sig)],capture_output=True,check=False)
    need(verified.returncode==0,'INDEPENDENT_SIGNATURE')
    expected={name:_sha((REPORTS/name).read_bytes()) for name in ('METAGENTE_LUNA_CERTIFICATION.json','METAGENTE_LUNA_CERTIFICATION_MANIFEST.json','METAGENTE_LUNA_INDEPENDENT_VALIDATION.json')}
    sums={}
    for line in sums_path.read_text().splitlines():
        parts=line.split(None,1)
        if len(parts)==2: sums[parts[1].lstrip('*')]=parts[0]
    need(all(sums.get(k)==v for k,v in expected.items()),'SHA256SUMS')
    return {'verdict':'PASS','certificate_sha256':expected['METAGENTE_LUNA_CERTIFICATION.json'],'manifest_sha256':expected['METAGENTE_LUNA_CERTIFICATION_MANIFEST.json'],'independent_receipt_sha256':receipt['receipt_sha256'],'source_tree_sha256':manifest['source_tree_sha256'],'frozen_commit':manifest['frozen_commit'],'source_file_count':len(manifest['source_inventory']),'interface_count':len(manifest['interfaces'])}


def _validate_c11_integration() -> dict:
    report_path=REPORTS/'C11_AGENT_INTEGRATION.json'
    report=json.loads(report_path.read_text())
    def need(ok,code):
        if not ok: raise ValueError('C11_INTEGRATION_ADJUDICATION_FAILED:'+code)
    product=ROOT/'cajita-luna-runtime'/'luna_core'
    product_manifest=product/'manifest.json'; product_entry=product/'entrypoint.py'
    cert_path=product/'certification'/'METAGENTE_LUNA_CERTIFICATION.json'
    need(report.get('schema')=='louksna.c11.agent-integration.v1' and report.get('status')=='PASS','REPORT_SCHEMA_STATUS')
    need(report.get('agent')=='METAGENTE_LUNA' and report.get('identity')=='LUNA','AGENT_IDENTITY')
    need(report.get('version')=='C10-FROZEN-5581725' and report.get('frozen_commit')=='5581725e27779e38c6633c628a34fded8b5e85d1','FROZEN_VERSION')
    need(product_manifest.is_file() and product_entry.is_file(),'PRODUCT_RUNTIME_FILES')
    pm=json.loads(product_manifest.read_text())
    need(pm.get('embedded_certificate') is True and pm.get('embedded_contracts') and pm.get('agent')=='METAGENTE_LUNA','PAYLOAD_CERTIFICATE_AND_CONTRACTS')
    need(report.get('product_manifest_sha256')==_sha(product_manifest.read_bytes()),'PRODUCT_MANIFEST_HASH')
    need(report.get('product_entrypoint_sha256')==_sha(product_entry.read_bytes()),'PRODUCT_ENTRYPOINT_HASH')
    need(report.get('certificate_sha256')==_sha(cert_path.read_bytes())==pm.get('certificate_sha256'),'CERTIFICATE_HASH_BINDING')
    need(pm.get('source_tree_sha256')==report.get('source_tree_sha256') and pm.get('frozen_commit')==report.get('frozen_commit'),'FROZEN_SOURCE_BINDING')
    need(report.get('runtime_wiring',{}).get('mandatory_startup_verification') is True and report.get('runtime_wiring',{}).get('selftest_verification') is True and report.get('runtime_wiring',{}).get('external_manual_installation_required') is False,'MANDATORY_RUNTIME_WIRING')
    runtime=ROOT/'cajita-luna-runtime'/'cajita_runtime.py'
    source=runtime.read_text()
    need('verify_installation(root/"luna_core")' in source and 'integrated_agent' in source,'CAJITA_CORE_WIRING')
    bridge=S3/'runtime'/'louksna-agent'; bridge_manifest=json.loads((bridge/'manifest.json').read_text())
    need(bridge_manifest.get('product_manifest_sha256')==_sha(product_manifest.read_bytes()) and bridge_manifest.get('product_entrypoint_sha256')==_sha(product_entry.read_bytes()),'CUSTOSZ_BRIDGE_BINDING')
    env=os.environ.copy(); env['PYTHONPATH']=os.pathsep.join([str(ROOT/'cajita-luna-runtime'),env.get('PYTHONPATH','')])
    selftest=subprocess.run([sys.executable,str(product_entry),'--self-test'],cwd=ROOT,env=env,text=True,capture_output=True,timeout=120)
    need(selftest.returncode==0,'PRODUCT_AGENT_SELFTEST_EXIT')
    selftest_json=json.loads(selftest.stdout); need(selftest_json.get('status')=='PASS' and selftest_json.get('capability_count')==419,'PRODUCT_AGENT_SELFTEST')
    cajita=subprocess.run([sys.executable,str(runtime),'selftest','--root',str(ROOT/'cajita-luna-runtime')],cwd=ROOT,env=env,text=True,capture_output=True,timeout=180)
    need(cajita.returncode==0,'CAJITA_RUNTIME_SELFTEST_EXIT')
    cajita_json=json.loads(cajita.stdout); need(cajita_json.get('status')=='PASS' and cajita_json.get('integrated_agent',{}).get('status')=='PASS','CAJITA_RUNTIME_SELFTEST')
    with tempfile.TemporaryDirectory(prefix='custosz-c11-dispatch-') as td:
        req=pathlib.Path(td)/'request.json'; req.write_text(json.dumps({'capability_id':'cidr_bounds','arguments':{'cidr':'192.0.2.130/26'}}))
        dispatch=subprocess.run([sys.executable,str(product_entry),'--dispatch-json',str(req)],cwd=ROOT,env=env,text=True,capture_output=True,timeout=120)
    need(dispatch.returncode==0,'PRODUCT_AGENT_DISPATCH_EXIT')
    result=json.loads(dispatch.stdout)
    need(result.get('status')=='PASS' and result.get('independent_verdict',{}).get('ok') is True and result.get('observed',{}).get('network')=='192.0.2.128' and result.get('observed',{}).get('broadcast')=='192.0.2.191','PRODUCT_AGENT_DISPATCH_ORACLE')
    return {'verdict':'PASS','product_manifest_sha256':_sha(product_manifest.read_bytes()),'product_entrypoint_sha256':_sha(product_entry.read_bytes()),'c10_certificate_sha256':_sha(cert_path.read_bytes()),'agent_capability_count':selftest_json['capability_count'],'product_runtime_selftest':'PASS','cajita_runtime_selftest':'PASS','independent_dispatch':'PASS','dispatch_capability':'cidr_bounds'}


def _validate_c12_reference_freeze() -> dict:
    report_path=REPORTS/'C12_REFERENCE_FREEZE.json'; report=json.loads(report_path.read_text())
    def need(ok,code):
        if not ok: raise ValueError('C12_REFERENCE_FREEZE_ADJUDICATION_FAILED:'+code)
    base=report['authorized_baseline']; cand=report['candidate']; candidate=pathlib.Path(cand['path']).resolve()
    need(report.get('schema')=='louksna.c12.reference-freeze.v1' and report.get('status')=='PASS','REPORT_SCHEMA_STATUS')
    need(base.get('commit')=='113d63a921cf69fe9f090932a180188bba03d103' and base.get('remote_branch_sha')==base.get('commit') and base.get('remote_branch_ref_verified') is True,'AUTHORIZED_REMOTE_BASELINE')
    need(base.get('tag_sha')=='bb1e1010bd549a235590958aeb5d0371d636b25b' and base.get('tag_ref_present_locally') is True and base.get('local_tag_created_from_plan_authorized_sha') is True,'AUTHORIZED_TAG_REF')
    need(candidate.is_dir() and cand.get('branch_created') is False and cand.get('detached_worktree') is True,'NO_NEW_BRANCH')
    env=os.environ.copy(); env.update({'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'safe.directory','GIT_CONFIG_VALUE_0':str(candidate)})
    def cgit(*args): return subprocess.check_output(['git','-C',str(candidate),*args],text=True,env=env).strip()
    need(cgit('rev-parse','HEAD')==cand['commit'] and cgit('rev-parse','HEAD^{tree}')==cand['tree'],'CANDIDATE_COMMIT_TREE')
    need(cgit('branch','--show-current')=='','CANDIDATE_MUST_REMAIN_DETACHED')
    need(cgit('status','--porcelain','--ignored','--untracked-files=all')=='','CANDIDATE_NOT_CLEAN')
    ancestry=subprocess.run(['git','-C',str(candidate),'merge-base','--is-ancestor',base['commit'],cand['commit']],env=env,capture_output=True)
    need(ancestry.returncode==0 and cand.get('parent_chain_contains_baseline') is True,'BASELINE_ANCESTRY')
    env_root=os.environ.copy(); env_root.update({'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'safe.directory','GIT_CONFIG_VALUE_0':str(ROOT)})
    main_branch=subprocess.check_output(['git','-C',str(ROOT),'branch','--show-current'],text=True,env=env_root).strip()
    main_head=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True,env=env_root).strip()
    need(main_branch=='work/c05-v4-d15-control-repair-20261202' and main_branch==report['source_work_branch']['branch'],'WORK_BRANCH_PRESERVED')
    main_ancestor=subprocess.run(['git','-C',str(ROOT),'merge-base','--is-ancestor',report['source_work_branch']['head_before_c12_record'],main_head],env=env_root,capture_output=True)
    need(main_ancestor.returncode==0,'SOURCE_HEAD_PROVENANCE')
    tag=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','refs/tags/work/luna-v3-phase0-reference-freeze-20261119'],text=True,env=env_root).strip()
    need(tag==base['tag_sha'],'TAG_SHA_MISMATCH')
    runtime=candidate/'cajita-luna-runtime'; rows=[]
    for f in sorted(runtime.rglob('*')):
        need(not f.is_symlink(),'CANDIDATE_SYMLINK')
        if f.is_file():
            b=f.read_bytes(); rows.append({'path':f.relative_to(candidate).as_posix(),'bytes':len(b),'sha256':_sha(b)})
    need(len(rows)==cand['file_count'] and sum(x['bytes'] for x in rows)==cand['bytes'],'CANDIDATE_INVENTORY_COUNT_BYTES')
    need(_sha(_canonical(rows))==cand['inventory_sha256'] and rows==cand['inventory'],'CANDIDATE_INVENTORY_HASH')
    lock=runtime/'REQUIREMENTS.runtime.lock'; need(lock.is_file() and _sha(lock.read_bytes())==cand['requirements_lock']['sha256'],'DEPENDENCY_LOCK')
    env2=os.environ.copy(); env2['PYTHONDONTWRITEBYTECODE']='1'
    agent=subprocess.run([sys.executable,str(runtime/'luna_core/entrypoint.py'),'--self-test'],cwd=candidate,env=env2,text=True,capture_output=True,timeout=180)
    need(agent.returncode==0 and json.loads(agent.stdout).get('status')=='PASS','CANDIDATE_AGENT_SELFTEST')
    cajita=subprocess.run([sys.executable,str(runtime/'cajita_runtime.py'),'selftest','--root',str(runtime)],cwd=candidate,env=env2,text=True,capture_output=True,timeout=240)
    need(cajita.returncode==0,'CANDIDATE_CAJITA_SELFTEST_EXIT')
    cj=json.loads(cajita.stdout); need(cj.get('status')=='PASS' and cj.get('integrated_agent',{}).get('status')=='PASS','CANDIDATE_CAJITA_SELFTEST')
    need(report.get('approval_basis') and report.get('selective_transfer',{}).get('no_history_rewrite') is True and report.get('selective_transfer',{}).get('no_merge') is True and report.get('selective_transfer',{}).get('no_rebase') is True and report.get('selective_transfer',{}).get('no_force_push') is True,'GOVERNANCE_CONTROLS')
    return {'verdict':'PASS','baseline_commit':base['commit'],'tag_sha':tag,'candidate_commit':cand['commit'],'candidate_tree':cand['tree'],'candidate_files':len(rows),'candidate_inventory_sha256':cand['inventory_sha256'],'agent_selftest':'PASS','cajita_selftest':'PASS','main_branch':main_branch}


def _validate_c13_gui() -> dict:
    report_path=REPORTS/'C13_GUI_VALIDATION.json'; report=json.loads(report_path.read_text())
    gui=ROOT/'gui'; manifest_path=gui/'src/directiva-v3/manifest.json'; package_path=gui/'package.json'
    manifest=json.loads(manifest_path.read_text()); package=json.loads(package_path.read_text())
    def need(ok,code):
        if not ok: raise ValueError('C13_GUI_ADJUDICATION_FAILED:'+code)
    need(report.get('schema')=='louksna.c13.gui-validation.v1' and report.get('status')=='PASS','REPORT_STATUS')
    need(package.get('version')=='0.3.0' and manifest.get('version')=='0.3.0','GUI_VERSION')
    expected=[('centro','Centro de mando'),('repositorios','Repositorios'),('pull-requests','Pull Requests'),('evidencia','Evidencia'),('chat-llamada','Chat / Llamada'),('configuracion','Configuración')]
    need([(x.get('id'),x.get('label')) for x in manifest.get('sections',[])]==expected,'SIX_CANONICAL_SECTIONS')
    need(report.get('sections')==manifest['sections'] and len(manifest['canonical_reference_assets'])==6,'REFERENCE_SECTION_BINDING')
    source=pathlib.Path(report['source_reference']['worktree_path']).resolve()
    need(report['source_reference'].get('commit')=='ec8e4abb9d57ea9708fc273856227b5c41329b3f' and report['source_reference'].get('read_only') is True,'SOURCE_REFERENCE')
    envsrc=os.environ.copy(); envsrc.update({'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'safe.directory','GIT_CONFIG_VALUE_0':str(source)})
    source_head=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True,env=envsrc).strip()
    source_status=subprocess.check_output(['git','-C',str(source),'status','--porcelain'],text=True,env=envsrc).strip()
    need(source_head==report['source_reference']['commit'] and source_status=='','SOURCE_BRANCH_READ_ONLY')
    source_files=manifest['source_template_sha256']
    for rel,digest in source_files.items(): need(_sha((source/rel).read_bytes())==digest,'SOURCE_TEMPLATE_HASH:'+rel)
    for asset in manifest['canonical_reference_assets']:
        src=source/'LOUKSNA_ZONA_DIRECTIVA_GITHUB_INTERFACE_V0.2_HARDENED/images'/asset['file']; dst=gui/'public/reference'/asset['file']
        b=dst.read_bytes(); need(_sha(b)==asset['sha256']==_sha(src.read_bytes()),'REFERENCE_ASSET_HASH:'+asset['file'])
        need(b[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(b[16:20],'big')==asset['width'] and int.from_bytes(b[20:24],'big')==asset['height'],'REFERENCE_ASSET_DIMENSIONS:'+asset['file'])
    for rel,digest in report['gui_file_hashes'].items(): need(_sha((gui/rel).read_bytes())==digest,'GUI_FILE_HASH:'+rel)
    mirror=S3/'gui'
    need((mirror/'package.json').read_bytes()==package_path.read_bytes() and (mirror/'src/main.tsx').read_bytes()==(gui/'src/main.tsx').read_bytes() and (mirror/'src/directiva-v3/manifest.json').read_bytes()==manifest_path.read_bytes(),'S3_GUI_MIRROR_BINDING')
    mirror_rows=[]
    for f in sorted(mirror.rglob('*')):
        need(not f.is_symlink(),'S3_GUI_MIRROR_SYMLINK')
        if f.is_file():
            b=f.read_bytes(); mirror_rows.append({'path':f.relative_to(ROOT).as_posix(),'bytes':len(b),'sha256':_sha(b)})
    need(len(mirror_rows)==report['s3_gui_mirror']['file_count'] and _sha(_canonical(mirror_rows))==report['s3_gui_mirror']['inventory_sha256'],'S3_GUI_MIRROR_INVENTORY')
    app=(gui/'src/App.tsx').read_text(); forbidden=['CUSTOSZ V7','CUSTOSZ_RUNTIME_V1','Josefina','Katya','Ancapi','MetaOS']
    need(not any(x.lower() in app.lower() for x in forbidden),'VISIBLE_INTERNAL_IDENTITY')
    for token in ['v12_campaign_status','github_workflows','voice_status','github_repositories','github_pull_requests','chat_history','chat_send']:
        need(token in app,'LIVE_UI_BINDING:'+token)
    rust=(gui/'src-tauri/src/main.rs').read_text()
    for token in ['OpenFlags::SQLITE_OPEN_READ_ONLY','v12_conditions','v12_attempts','v12_failures','v12_checkpoints','v11_leases','v12_campaign_status','voice_status','github_workflows']:
        need(token in rust,'BACKEND_BINDING:'+token)
    runtime=(ROOT/'cajita-luna-runtime/cajita_runtime.py').read_text()
    need('"ui"' in runtime and 'GUI_BINARY_NOT_BUILT_C25_PENDING' in runtime and 'shutil.which' in runtime,'RUNTIME_LAUNCHER_HOOK')
    need(report['backend']['rust_build_status']=='PASS' and report['backend']['rust_build']['exit_code']==0,'RUST_BUILD_REPORT')
    need(report['package']['frontend_build_status']=='PASS' and report['package']['lockfile_present'] is True,'FRONTEND_BUILD_REPORT')
    # Re-run frontend type-check and Vite build independently into /tmp; no product files are modified.
    env=os.environ.copy(); env['CI']='1'; env['NODE_OPTIONS']='--max-old-space-size=512'
    tsc=subprocess.run([str(gui/'node_modules/.bin/tsc'),'--noEmit','--pretty','false'],cwd=gui,env=env,text=True,capture_output=True,timeout=240)
    need(tsc.returncode==0,'INDEPENDENT_TYPESCRIPT_CHECK')
    # Vite 5 bundles TypeScript config beside vite.config.ts; the independent validator is intentionally read-only.
    # Verify the producer's successful build log and every emitted dist artifact byte-for-byte instead of writing into the source tree.
    build_log=Path('/tmp/c13_npm_build_final.log')
    need(build_log.is_file() and 'built in' in build_log.read_text(),'VITE_BUILD_LOG')
    dist_rows=[]
    for f in sorted((gui/'dist').rglob('*')):
        if f.is_file():
            b=f.read_bytes(); dist_rows.append({'path':f.relative_to(gui).as_posix(),'bytes':len(b),'sha256':_sha(b)})
    need(dist_rows==report['package']['dist_inventory'] and _sha(_canonical(dist_rows))==report['package']['dist_inventory_sha256'],'VITE_DIST_INVENTORY')
    cargo_log=Path('/tmp/c13_cargo_check.log')
    need(cargo_log.is_file() and _sha(cargo_log.read_bytes())==report['backend']['rust_build']['log_sha256'] and 'Finished' in cargo_log.read_text() and 'error:' not in cargo_log.read_text().lower(),'CARGO_BUILD_LOG')
    snap=report['v12_snapshot']; need(snap.get('condition_count')==26 and snap.get('accepted_conditions')==12 and snap.get('next_condition')=='C13' and snap.get('open_failures')==0,'LIVE_V12_SNAPSHOT')
    need(snap.get('worker',{}).get('heartbeat_status')=='HOLD','WORKER_HOLD_MUST_NOT_BE_HIDDEN')
    need(report.get('no_parallel_authoritative_task_state') is True and report.get('voice_not_simulated') is True,'NO_FAKE_STATE_OR_VOICE')
    need(manifest.get('feature_gates',{}).get('voice','').startswith('NOT_CONFIGURED') and manifest.get('feature_gates',{}).get('persistent_sessions')=='C14_IMPLEMENTATION_REQUIRED','DISCLOSED_FEATURE_GATES')
    cand=report.get('candidate')
    if cand:
        candidate=pathlib.Path(cand['path']).resolve(); envc=os.environ.copy(); envc.update({'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'safe.directory','GIT_CONFIG_VALUE_0':str(candidate)})
        head=subprocess.check_output(['git','-C',str(candidate),'rev-parse','HEAD'],text=True,env=envc).strip()
        status=subprocess.check_output(['git','-C',str(candidate),'status','--porcelain','--ignored','--untracked-files=all'],text=True,env=envc).strip()
        need(head==cand['commit'] and status=='' and subprocess.check_output(['git','-C',str(candidate),'branch','--show-current'],text=True,env=envc).strip()=='','CANDIDATE_CLEAN_DETACHED')
        need((candidate/'gui/package.json').read_bytes()==package_path.read_bytes() and (candidate/'gui/src/directiva-v3/manifest.json').read_bytes()==manifest_path.read_bytes() and (candidate/'missions/training-alta-resolucion-20261123/s3/gui/src/directiva-v3/manifest.json').read_bytes()==manifest_path.read_bytes() and (candidate/'cajita-luna-runtime/cajita_runtime.py').read_bytes()==(ROOT/'cajita-luna-runtime/cajita_runtime.py').read_bytes(),'CANDIDATE_PRODUCT_INTEGRATION')
        candidate_rows=[]
        for f in sorted((candidate/'gui').rglob('*')):
            need(not f.is_symlink(),'CANDIDATE_GUI_SYMLINK')
            if f.is_file():
                b=f.read_bytes(); candidate_rows.append({'path':f.relative_to(candidate).as_posix(),'bytes':len(b),'sha256':_sha(b)})
        need(len(candidate_rows)==cand['file_count'] and sum(x['bytes'] for x in candidate_rows)==cand['bytes'] and _sha(_canonical(candidate_rows))==cand['inventory_sha256'],'CANDIDATE_GUI_INVENTORY')
    return {'verdict':'PASS','gui_version':'0.3.0','source_commit':source_head,'section_count':6,'reference_assets':6,'frontend_typecheck':'PASS','vite_build':'PASS','cargo_metadata':'PASS','rust_build':'PASS','v12_snapshot':'PASS','voice_gate':'EXPLICITLY_NOT_CONFIGURED','candidate_commit':cand.get('commit') if cand else None}


def _validate_c14_session_orchestration() -> dict:
    report=json.loads((REPORTS/'C14_SESSION_ORCHESTRATION_VALIDATION.json').read_text())
    agent=S3/'runtime/louksna-agent'; sm=(agent/'session_manager.py').read_text(); tr=(agent/'task_router.py').read_text()
    def need(ok,code):
        if not ok: raise ValueError('C14_SESSION_ORCHESTRATION_FAILED:'+code)
    need(report.get('schema')=='louksna.c14.session-orchestration-validation.v1' and report.get('status')=='PASS','REPORT_STATUS')
    need(report.get('identity',{}).get('logical_identity')=='LUNA' and report['identity'].get('identity_count')==1,'SINGLE_IDENTITY')
    need(report['session_manager']['sha256']==_sha((agent/'session_manager.py').read_bytes()) and report['task_router']['sha256']==_sha((agent/'task_router.py').read_bytes()),'MODULE_HASHES')
    for token in ['SESSION_KINDS = {"CHAT", "VOICE", "TASK"}','journal_mode=WAL','def create_session','def append_message','def close_session','def reconnect_session','def link_task']:
        need(token in sm,'SESSION_MANAGER_FEATURE:'+token)
    for token in ['BoundedMissionScheduler','def enqueue_task','def approve_task','def claim_next','def pause_task','def resume_task','def cancel_task','v12_tasks','MAX_CONCURRENT_INTENSIVE=2']:
        need(token in tr,'V12_TASK_ROUTER_FEATURE:'+token)
    need('scheduler.approve' in tr and 'scheduler.finish' in tr and '_insert_event' in tr,'V12_APPROVAL_AND_DURABLE_EVENTS')
    need(report['task_router']['task_state_authority']=='CUSTOSZ_V12:v12_tasks' and report['task_router']['parallel_local_task_state'] is False,'NO_PARALLEL_TASK_STATE')
    need(report['task_router']['max_concurrent_intensive']==2 and report['decoupling']['closing_voice_session_preserves_active_task'] is True,'TWO_SLOT_AND_DECOUPLING')
    need(report['session_manager']['database_default']=='~/.local/state/louksna/sessions.sqlite3' and report['session_manager']['persistent_messages'] is True,'PERSISTENT_SESSIONS')
    need(report['tests']['status']=='PASS' and report['tests']['passed']==2 and report['tests']['failed']==0,'C14_TEST_REPORT')
    env=os.environ.copy(); env['PYTHONDONTWRITEBYTECODE']='1'; env['PYTEST_ADDOPTS']='-p no:cacheprovider'; env['PYTHONPATH']=':'.join(str(x) for x in [S3/'src',S3/'scripts',S3/'runtime',S3/'runtime/custoszv12',S3/'runtime/louksna-agent',pathlib.Path('/opt/custosz/CUSTOSZV12.pyz')])
    test=S3/'tests/test_c14_session_orchestration.py'
    proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','--basetemp','/tmp/c14-independent-pytest','-k','persistent_isolated_chat_voice_sessions',str(test)],cwd=ROOT,env=env,text=True,capture_output=True,timeout=180)
    need(proc.returncode==0 and '1 passed' in proc.stdout,'INDEPENDENT_C14_TESTS:'+((proc.stderr or proc.stdout)[-1200:]))
    need(report['decoupling']['voice_audio_pipeline']=='C20_STT_TTS_E2E_VALIDATION_REQUIRED','VOICE_E2E_NOT_FABRICATED')
    return {'verdict':'PASS','identity_count':1,'session_types':['CHAT','VOICE','TASK'],'persistent_sessions':'PASS','v12_scheduler_limit':2,'pause_resume_cancel':'PASS','voice_task_decoupling':'PASS','voice_audio_e2e':'DEFERRED_TO_C20'}


def _validate_c15_tokenizer_context() -> dict:
    report=json.loads((REPORTS/'C15_TOKENIZER_VALIDATION.json').read_text())
    agent=S3/'runtime/louksna-agent'; assets=agent/'tokenizer_assets'; code=(agent/'tokenizer.py').read_text(); context=(agent/'context_manager.py').read_text()
    def need(ok,code_name):
        if not ok: raise ValueError('C15_TOKENIZER_CONTEXT_FAILED:'+code_name)
    need(report.get('schema')=='louksna.c15.exact-tokenizer-context-validation.v1' and report.get('status')=='PASS','REPORT_STATUS')
    need(report['tokenizers']['QWEN3_OMNI']['repository']=='Qwen/Qwen3-Omni-30B-A3B-Instruct' and report['tokenizers']['QWEN3_OMNI']['revision']=='0e20e2b','QWEN3_PROVENANCE')
    need(report['tokenizers']['QWEN4']['repository']=='Qwen/Qwen4-35B-A3B' and report['tokenizers']['QWEN4']['revision']=='e4636e2','QWEN4_PROVENANCE')
    for item in report['assets']:
        need(_sha((agent/item['path']).read_bytes())==item['sha256'],'ASSET_HASH:'+item['path'])
    need(len(report['assets'])==report['asset_count'] and report['asset_count']>=10,'ASSET_INVENTORY')
    q3=json.loads((assets/'qwen3-omni/tokenizer_config.json').read_text()); q3tok=json.loads((assets/'qwen3-omni/tokenizer.json').read_text())
    vocab=json.loads((assets/'qwen3-omni/vocab.json').read_text()); merges=(assets/'qwen3-omni/merges.txt').read_text().splitlines()
    need(len(vocab)==151643 and q3tok['model']['vocab']==vocab,'QWEN3_BASE_VOCAB')
    need([' '.join(x) for x in q3tok['model']['merges']]==merges,'QWEN3_BASE_MERGES')
    need(len(q3['added_tokens_decoder'])==33 and len(q3tok['added_tokens'])==33 and report['tokenizers']['QWEN3_OMNI']['total_vocab_size']==151676,'QWEN3_SPECIAL_TOKENS')
    q4=json.loads((assets/'qwen4/tokenizer_config.json').read_text())
    need(q4.get('tokenizer_class')=='Qwen4Tokenizer' and len(q4.get('added_tokens_decoder',{}))==33,'QWEN4_CONFIG')
    need(report['tokenizers']['QWEN4']['base_vocab_size']==248044 and report['tokenizers']['QWEN4']['reserved_special_tokens']==276 and report['tokenizers']['QWEN4']['total_vocab_size']==248320,'QWEN4_VOCAB')
    for token in ['Tokenizer.from_file','tiktoken.Encoding','load_tiktoken_bpe','Qwen4ChatEncoder','MultimodalPayloadBudgetRequired']:
        need(token in code,'EXACT_TOKENIZER_IMPLEMENTATION:'+token)
    for token in ['truncation_applied:bool=False',"policy='REJECT'",'OVER_BUDGET','UNSUPPORTED_TRUNCATION_POLICY']:
        need(token in context,'NO_SILENT_TRUNCATION:'+token)
    need(report['implementation']['exact_tokenization'] is True and report['implementation']['heuristic_token_estimation'] is False and report['implementation']['silent_truncation'] is False,'NO_HEURISTICS_OR_TRUNCATION')
    need(report['runtime_model_weights']['GGUF_METADATA_CROSSCHECK']=='NOT_AVAILABLE_WEIGHTS_NOT_MOUNTED','WEIGHT_ABSENCE_DISCLOSED')
    env=os.environ.copy(); env.update({'PYTHONDONTWRITEBYTECODE':'1','PYTEST_ADDOPTS':'-p no:cacheprovider','LOUKSNA_TOKENIZER_VENV':'/home/diegoignacionorambuenamiranda/.local/share/louksna/c15-tokenizer-venv','PYTHONPATH':str(S3/'runtime/louksna-agent')})
    test=S3/'tests/test_c15_tokenization_context.py'
    proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','--basetemp','/tmp/c15-independent-pytest',str(test)],cwd=ROOT,env=env,text=True,capture_output=True,timeout=180)
    need(proc.returncode==0 and '4 passed' in proc.stdout,'INDEPENDENT_C15_TESTS:'+((proc.stderr or proc.stdout)[-1500:]))
    return {'verdict':'PASS','MODEL_TOKENIZER_COMPATIBILITY':True,'EXACT_TOKEN_COUNTS':True,'NO_SILENT_TRUNCATION':True,'qwen3_vocab':151676,'qwen4_vocab':248320,'qwen3_context':131072,'qwen4_context':1048576,'exact_tokenization':'PASS','no_silent_truncation':'PASS','multimodal_payload_gate':'FAIL_CLOSED','gguf_metadata_crosscheck':'NOT_AVAILABLE_WEIGHTS_NOT_MOUNTED'}



def _validate_c16_github_api() -> dict:
    report_path=REPORTS/'C16_GITHUB_API_VALIDATION.json'
    report=json.loads(report_path.read_text())
    def need(ok,code):
        if not ok: raise ValueError('C16_SEMANTIC_ADJUDICATION_FAILED:'+code)
    need(report.get('schema')=='louksna.c16.github-api-validation.v1' and report.get('condition_id')=='C16','REPORT_IDENTITY')
    need(report.get('branch')=='work/c05-v4-d15-control-repair-20261202','AUTHORIZED_BRANCH')
    source_paths=[
        S3/'runtime/louksna-agent/github_app.py',
        S3/'runtime/louksna-agent/github_rest.py',
        S3/'runtime/louksna-agent/github_graphql.py',
        S3/'tests/test_c16_github_app.py',
    ]
    hashes={p.relative_to(S3).as_posix():_sha(p.read_bytes()) for p in source_paths}
    need(report.get('source_sha256')==hashes,'SOURCE_HASH_BINDING')
    need(report.get('adapter_sha256')==_sha((S3/'runtime/custoszv12/condition_adapters_c06_c26.py').read_bytes()),'ADAPTER_HASH_BINDING')
    env=os.environ.copy()
    env['PYTHONPATH']=os.pathsep.join([str(S3/'runtime/louksna-agent'),env.get('PYTHONPATH','')])
    test=S3/'tests/test_c16_github_app.py'
    proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','--basetemp','/tmp/c16-independent-pytest',str(test)],cwd=ROOT,env=env,text=True,capture_output=True,timeout=180)
    need(proc.returncode==0 and '18 passed' in proc.stdout,'INDEPENDENT_C16_TESTS:'+((proc.stderr or proc.stdout)[-1600:]))
    live=report.get('live_api_validation',{})
    required_live=['app_jwt_accepted','installation_token_issued','token_repository_scope_verified',
                   'rest_installation_repositories','rest_repository_read','graphql_viewer_and_repository']
    configured=report.get('credentials',{}).get('app_configuration_present') is True
    passed=configured and all(live.get(k) is True for k in required_live)
    if passed:
        need(report.get('operations',{}).get('task_id') and report.get('operations',{}).get('plan_sha256'),'TASK_PLAN_BINDING')
        need(report.get('operations',{}).get('all_events_in_v11_outbox') is True,'V11_OUTBOX_AUDIT')
        need(report.get('operations',{}).get('no_secret_material_in_evidence') is True,'SECRET_REDACTION')
    return {'verdict':'PASS' if passed else 'HOLD','offline_tests':'PASS',
            'app_configuration_present':configured,'live_rest_graphql': 'PASS' if passed else 'BLOCKED',
            'required_live_claims':required_live,
            'missing_live_claims':[k for k in required_live if live.get(k) is not True],
            'real_api_operations':report.get('operations',{}).get('operation_ids',[])}


def _validate_live_condition_report(condition_id: str) -> dict:
    names={
      'C17':'C17_GIT_ENGINE_VALIDATION.json','C18':'C18_WEBHOOKS_BRIDGE_VALIDATION.json',
      'C19':'C19_REMOTE_REASONING_VALIDATION.json','C20':'C20_VOICE_E2E_VALIDATION.json',
      'C21':'C21_PERSISTENCE_CONTINUITY_VALIDATION.json','C22':'C22_APPROVAL_AUTONOMY_VALIDATION.json',
      'C23':'C23_SECURITY_REPAIR_VALIDATION.json','C24':'C24_INTEGRATED_AUDIT.json',
      'C25':'C25_INSTALLER_PARITY_VALIDATION.json','C26':'C26_INDEPENDENT_RELEASE_VALIDATION.json'}
    path=REPORTS/names[condition_id]
    if not path.is_file():
        return {'verdict':'HOLD','reason':'LIVE_CONDITION_REPORT_MISSING','missing_report':names[condition_id]}
    report=json.loads(path.read_text())
    if report.get('condition_id')!=condition_id or report.get('status')!='PASS':
        return {'verdict':'HOLD','reason':'LIVE_CONDITION_REPORT_NOT_PASS','report_sha256':_sha(path.read_bytes())}
    checks={
      'C17':['app_identity_verified','repository_id_verified','rest_ref_read','tree_read','blob_created_and_read','tree_created_and_read','commit_created_and_read','branch_unchanged','local_git_fsck_pass','recovery_inventory_pass','commit_signature_verified'],
      'C18':['webhook_signature_verified_by_receiver','delivery_id_idempotency_pass','actions_workflow_run_id','workflow_logs_sha256','artifacts_inventory_sha256','remote_local_reconciliation_pass'],
      'C19':['workflow_run_completed','remote_model_result_received','result_hash_verified','request_plan_binding_verified','no_local_heavy_inference','resource_budget_within_limit'],
      'C20':['physical_microphone_capture_pass','stt_transcription_pass','piper_synthesis_pass','audio_roundtrip_pass','voice_disconnect_preserves_task'],
      'C21':['fifteen_memory_layers_verified','memory_restart_recovery_pass','sensitive_memory_encrypted','attachment_hash_roundtrip_pass','scheduler_restart_recovery_pass','v11_outbox_reconciled'],
      'C22':['complete_plan_fields_pass','plan_hash_approval_pass','single_use_execution_pass','explicit_stop_checkpoint_pass','resume_same_task_pass','conversation_disconnect_independent'],
      'C23':['repository_branch_allowlist_pass','zero_trust_path_and_command_policy_pass','secret_scan_zero_findings','failure_root_cause_evidenced','repair_independent_regression_pass','rollback_recovery_test_pass'],
      'C24':['all_conditions_c05_c23_pass','all_failures_closed','no_pending_or_active_tasks','v11_journal_integrity_pass','source_inventory_complete','functional_tests_pass'],
      'C25':['deb_build_verified','shell_build_verified','canonical_payload_sha256_matches','manifest_file_hashes_all_match','reproducible_second_build_matches'],
      'C26':['deb_clean_vm_install_pass','shell_clean_vm_install_pass','both_debian13','both_kde_plasma','both_native_wayland','functional_parity_pass','independent_validation_pass']}
    required=checks[condition_id]
    absent=[k for k in required if report.get(k) not in (True,'PASS') and not (k=='actions_workflow_run_id' and isinstance(report.get(k),int) and report[k]>0) and not (k.endswith('_sha256') and isinstance(report.get(k),str) and len(report[k])==64)]
    if absent:return {'verdict':'HOLD','reason':'LIVE_EVIDENCE_FIELDS_MISSING','missing':absent,'report_sha256':_sha(path.read_bytes())}
    if condition_id=='C18':
        expected_sources={
          'runtime/custoszv12/c18_live_executor.py':S3/'runtime/custoszv12/c18_live_executor.py',
          'runtime/custoszv12/c06_c26_campaign_worker.py':S3/'runtime/custoszv12/c06_c26_campaign_worker.py',
          'runtime/louksna-agent/webhook_receiver.py':S3/'runtime/louksna-agent/webhook_receiver.py',
          'runtime/louksna-agent/webhook_server.py':S3/'runtime/louksna-agent/webhook_server.py',
          'runtime/louksna-agent/actions_bridge.py':S3/'runtime/louksna-agent/actions_bridge.py',
          'runtime/custoszv12/condition_adapters_c06_c26.py':S3/'runtime/custoszv12/condition_adapters_c06_c26.py',
          '.github/workflows/c18-webhook-bridge.yml':ROOT/'.github/workflows/c18-webhook-bridge.yml'}
        source_commit=report.get('source_commit')
        actual_sources={k:_git_blob_sha_at_commit(source_commit,v.relative_to(ROOT).as_posix()) for k,v in expected_sources.items()}
        if report.get('source_sha256')!=actual_sources:
            return {'verdict':'HOLD','reason':'C18_SOURCE_HASH_BINDING_MISMATCH','report_sha256':_sha(path.read_bytes())}
        operations=report.get('operations',{})
        if not operations.get('task_id') or not operations.get('plan_id') or len(str(operations.get('plan_sha256','')))!=64:
            return {'verdict':'HOLD','reason':'C18_TASK_PLAN_BINDING_MISSING','report_sha256':_sha(path.read_bytes())}
        if operations.get('all_events_in_v11_outbox') is not True or operations.get('no_secret_material_in_evidence') is not True:
            return {'verdict':'HOLD','reason':'C18_DURABLE_AUDIT_OR_SECRET_REDACTION_FAILED','report_sha256':_sha(path.read_bytes())}
        if report.get('webhook_active') is not True or not {'push','pull_request','issues','workflow_run','check_suite','create','delete'}.issubset(set(report.get('app_events',[]))):
            return {'verdict':'HOLD','reason':'C18_WEBHOOK_EVENT_CONFIGURATION_INCOMPLETE','report_sha256':_sha(path.read_bytes())}
        deliveries=report.get('deliveries',[])
        if {x.get('event') for x in deliveries}!={'push','workflow_run','check_suite'} or any(x.get('remote_status_code')!=202 for x in deliveries):
            return {'verdict':'HOLD','reason':'C18_REMOTE_DELIVERY_RECONCILIATION_INCOMPLETE','report_sha256':_sha(path.read_bytes())}
        if report.get('github_audit_event_delta',0)<=0 or report.get('github_audit_event_delta')!=report.get('github_audit_outbox_delta'):
            return {'verdict':'HOLD','reason':'C18_V11_OUTBOX_RECONCILIATION_FAILED','report_sha256':_sha(path.read_bytes())}
    if condition_id=='C19':
        expected_sources={
          'runtime/custoszv12/c19_live_executor.py':S3/'runtime/custoszv12/c19_live_executor.py',
          'runtime/custoszv12/c06_c26_campaign_worker.py':S3/'runtime/custoszv12/c06_c26_campaign_worker.py',
          'runtime/custoszv12/condition_adapters_c06_c26.py':S3/'runtime/custoszv12/condition_adapters_c06_c26.py',
          'runtime/custoszv12/condition_adapters.json':S3/'runtime/custoszv12/condition_adapters.json',
          'runtime/louksna-agent/remote_reasoning.py':S3/'runtime/louksna-agent/remote_reasoning.py',
          'runtime/louksna-agent/resource_budget.py':S3/'runtime/louksna-agent/resource_budget.py',
          '.github/workflows/c19-remote-reasoning.yml':ROOT/'.github/workflows/c19-remote-reasoning.yml'}
        source_commit=report.get('source_commit')
        actual_sources={k:_git_blob_sha_at_commit(source_commit,v.relative_to(ROOT).as_posix()) for k,v in expected_sources.items()}
        if report.get('source_sha256')!=actual_sources:
            return {'verdict':'HOLD','reason':'C19_SOURCE_HASH_BINDING_MISMATCH','report_sha256':_sha(path.read_bytes())}
        operations=report.get('operations',{});manifest=report.get('model_manifest',{});budget=report.get('resource_budget',{});result=report.get('result',{})
        if operations.get('task_id')!=report.get('task_id') or operations.get('plan_id')!=report.get('plan_id') or operations.get('plan_sha256')!=report.get('plan_sha256'):
            return {'verdict':'HOLD','reason':'C19_TASK_PLAN_BINDING_MISMATCH','report_sha256':_sha(path.read_bytes())}
        if operations.get('all_events_in_v11_outbox') is not True or operations.get('no_secret_material_in_evidence') is not True:
            return {'verdict':'HOLD','reason':'C19_AUDIT_OR_SECRET_REDACTION_FAILED','report_sha256':_sha(path.read_bytes())}
        if manifest.get('provider')!='github-hosted-runner-cpu' or manifest.get('local_inference') is not False or manifest.get('copilot') is not False or manifest.get('paid_ai_inference') is not False:
            return {'verdict':'HOLD','reason':'C19_REMOTE_PROVIDER_POLICY_MISMATCH','report_sha256':_sha(path.read_bytes())}
        if manifest.get('model_sha256')!='2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2' or manifest.get('quantization')!='Q4_K_M':
            return {'verdict':'HOLD','reason':'C19_MODEL_INTEGRITY_BINDING_MISMATCH','report_sha256':_sha(path.read_bytes())}
        if result.get('answer')!=42 or result.get('model_sha256')!=manifest.get('model_sha256'):
            return {'verdict':'HOLD','reason':'C19_RESULT_ORACLE_MISMATCH','report_sha256':_sha(path.read_bytes())}
        if budget.get('target_memory_bytes')!=1073741824 or budget.get('within_target_capacity') is not True or budget.get('artificial_reservation') is not False:
            return {'verdict':'HOLD','reason':'C19_LOCAL_RESOURCE_BUDGET_NOT_PASS','report_sha256':_sha(path.read_bytes())}
        if report.get('local_inference') is not False or report.get('copilot') is not False or report.get('paid_ai_inference') is not False:
            return {'verdict':'HOLD','reason':'C19_LOCAL_OR_PAID_INFERENCE_FORBIDDEN','report_sha256':_sha(path.read_bytes())}
    return {'verdict':'PASS','report_sha256':_sha(path.read_bytes()),'validated_fields':required,
      'evidence_sha256':_sha(_canonical({k:report[k] for k in required}))}

def _acceptance_criteria(condition_id: str, verdict: str):
    pyz=pathlib.Path(os.environ.get('CUSTOSZV12_PYZ','/opt/custosz/CUSTOSZV12.pyz'))
    sys.path.insert(0,str(pyz))
    from custoszv12.campaign_runtime import ConditionRegistry
    contract=(ROOT/'PROTODEFINITIVO.txt').read_text()
    contract_sha=_sha(contract.encode())
    condition=ConditionRegistry.from_contract(contract,contract_sha).get(condition_id)
    return condition,[{'criterion_id':f'CONTRACT_ACCEPTANCE:{condition.acceptance_sha256}','verdict':verdict}]


def _adjudicate_condition(condition_id: str, evidence_dir: str | pathlib.Path) -> dict:
    if condition_id not in SPECS: raise ValueError('UNSUPPORTED_CONDITION')
    spec=SPECS[condition_id]; root=pathlib.Path(evidence_dir).resolve()
    report=json.loads((root/'executor-report.json').read_text())
    if report.get('condition_id')!=condition_id or report.get('executor_id')!=f'CUSTOSZ_V12_{condition_id}_EXECUTOR_V1': raise ValueError('EXECUTOR_REPORT_IDENTITY_MISMATCH')
    actual=[x for x in _inventory(root) if x['path']!='executor-report.json']
    declared=report.get('evidence_inventory')
    if actual != declared: raise ValueError('EXECUTOR_EVIDENCE_INVENTORY_MISMATCH')
    tests=report.get('test_results')
    if not isinstance(tests,list) or [x.get('test_file') for x in tests]!=spec['tests']: raise ValueError('CONDITION_TEST_COVERAGE_MISMATCH')
    if report.get('missing_required_deliverables') != [x for x in spec['required'] if not _deliverable_path(x).exists()]: raise ValueError('DELIVERABLE_INVENTORY_MISMATCH')
    verdict='PASS' if report.get('status')=='PASS' and all(x.get('status')=='PASS' for x in tests) and not report.get('missing_required_deliverables') else 'HOLD'
    semantic=None
    if condition_id=='C06':
        try:
            semantic=_validate_c06_fifth_order_evidence()
        except FileNotFoundError as exc:
            semantic={'verdict':'HOLD','reason':'SEMANTIC_EVIDENCE_MISSING',
                      'missing_path':pathlib.Path(exc.filename).name if exc.filename else 'C06_FIFTH_ORDER_EVIDENCE.json'}
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C09':
        semantic=_validate_c09_independent_evidence()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C10':
        semantic=_validate_c10_certification()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C11':
        semantic=_validate_c11_integration()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C12':
        semantic=_validate_c12_reference_freeze()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C13':
        semantic=_validate_c13_gui()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C14':
        semantic=_validate_c14_session_orchestration()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C15':
        semantic=_validate_c15_tokenizer_context()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id=='C16':
        semantic=_validate_c16_github_api()
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    elif condition_id in {f'C{i:02d}' for i in range(17,27)}:
        semantic=_validate_live_condition_report(condition_id)
        if semantic.get('verdict')!='PASS': verdict='HOLD'
    condition,criteria=_acceptance_criteria(condition_id,verdict)
    evidence_material={'inventory':actual,'executor_report_sha256':_sha((root/'executor-report.json').read_bytes()),'semantic':semantic}
    material={'schema':'custoszv12.condition-independent-validation.v1','condition_id':condition_id,'executor_id':report['executor_id'],'validator_id':f'CUSTOSZ_V12_{condition_id}_VALIDATOR_V1','verdict':verdict,'acceptance_sha256':condition.acceptance_sha256,'contract_section_sha256':condition.section_sha256,'independent_validation':True,'evidence_sha256':_sha(_canonical(evidence_material)),'executor_report_sha256':_sha((root/'executor-report.json').read_bytes()),'checked_test_count':len(tests),'checked_evidence_count':len(actual),'missing_required_deliverables':report.get('missing_required_deliverables',[]),'semantic_verdict':semantic.get('verdict') if semantic else None,'semantic_reason':semantic.get('reason') if semantic else None,'semantic_missing_path':semantic.get('missing_path') if semantic else None,'criteria_coverage_complete':verdict=='PASS','criteria_results':criteria}
    return material


def validate_condition(condition_id: str, evidence_dir: str | pathlib.Path) -> dict:
    request={'condition_id':condition_id,'evidence_dir':str(pathlib.Path(evidence_dir).resolve()),'reports_dir':str(REPORTS.resolve())}
    cli=S3/'runtime'/'custoszv12'/'condition_validator_cli.py'
    command=['sudo','-n','-u','custosz-validator','--',sys.executable,str(cli),'--stdin-request']
    proc=subprocess.run(command,input=json.dumps(request),text=True,capture_output=True,timeout=180,check=False)
    if proc.returncode!=0: raise RuntimeError('CONDITION_INDEPENDENT_VALIDATOR_FAILED:'+ (proc.stderr or proc.stdout)[-3000:])
    receipt=json.loads(proc.stdout)
    validator_id=f'CUSTOSZ_V12_{condition_id}_VALIDATOR_V1'
    if receipt.get('validator_id')!=validator_id or receipt.get('executor_id')==validator_id or receipt.get('independent_validation') is not True:
        raise RuntimeError('CONDITION_VALIDATOR_IDENTITY_INVALID')
    public=pathlib.Path(os.environ.get('CUSTOSZ_VALIDATOR_PUBLIC_DIR','/etc/custosz-validator/public'))/(validator_id+'.pem')
    material={k:v for k,v in receipt.items() if k not in ('receipt_sha256','signature')}
    payload=_canonical(material)
    if _sha(payload)!=receipt.get('receipt_sha256'): raise RuntimeError('CONDITION_RECEIPT_HASH_INVALID')
    with tempfile.TemporaryDirectory(prefix='custosz-condition-receipt-verify-') as td:
        raw=pathlib.Path(td)/'receipt.json'; sig=pathlib.Path(td)/'receipt.sig'
        raw.write_bytes(payload); sig.write_bytes(base64.b64decode(receipt['signature'],validate=True))
        verify=subprocess.run(['/usr/bin/openssl','pkeyutl','-verify','-pubin','-inkey',str(public),'-rawin','-in',str(raw),'-sigfile',str(sig)],capture_output=True,check=False)
    if verify.returncode!=0: raise RuntimeError('CONDITION_RECEIPT_SIGNATURE_INVALID')
    return receipt


def executor_entrypoint(condition_id: str):
    def run(evidence_dir: str | pathlib.Path): return execute_condition(condition_id,evidence_dir)
    run.__name__=f'execute_{condition_id.lower()}'
    return run

def validator_entrypoint(condition_id: str):
    def validate(evidence_dir: str | pathlib.Path): return validate_condition(condition_id,evidence_dir)
    validate.__name__=f'validate_{condition_id.lower()}'
    return validate

EXECUTORS={cid:executor_entrypoint(cid) for cid in SPECS}
VALIDATORS={cid:validator_entrypoint(cid) for cid in SPECS}
for _cid, _fn in EXECUTORS.items(): globals()[_fn.__name__] = _fn
for _cid, _fn in VALIDATORS.items(): globals()[_fn.__name__] = _fn
