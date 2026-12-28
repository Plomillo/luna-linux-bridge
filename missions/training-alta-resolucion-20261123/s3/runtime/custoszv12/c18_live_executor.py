#!/usr/bin/env python3
"""Plan-bound live GitHub App/Webhook/Actions probe for CUSTOSZ V12 C18."""
from __future__ import annotations
import base64,hashlib,json,os,pathlib,sqlite3,subprocess,time,zipfile,io
import requests
import c06_c26_campaign_worker as w
from custoszv11.crfu.durable_store import DurableMissionStore
from custoszv12.campaign_runtime import AttemptRegistry,CampaignController
from github_app import GitHubAppConfig,GitHubAppAuthenticator,V12GitHubAuditSink
from github_rest import GitHubRESTClient
from actions_bridge import GitHubActionsBridge
from webhook_receiver import GitHubWebhookReceiver

OWNER='Plomillo'; REPO='luna-linux-bridge'; REPOSITORY_ID=1391334801
WORKFLOW='.github/workflows/c18-webhook-bridge.yml'
WEBHOOK_URL='https://silver-pine-2e8b1f1d.tunnl.gg/github/webhooks'
DB=pathlib.Path(os.environ.get('LOUKSNA_GITHUB_WEBHOOK_DB','/var/lib/custosz/github-webhooks.sqlite3'))
SECRET_FILE=pathlib.Path(os.environ.get('LOUKSNA_GITHUB_WEBHOOK_SECRET_FILE','/var/lib/custosz/secrets/github-app-webhook.secret'))
STATE=w.OUT/'C18_LIVE_DISPATCH_STATE.json'

def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def app_request(session,config,jwt,method,path,*,params=None,json_body=None):
    r=session.request(method,config.api_base+path,headers={'Accept':'application/vnd.github+json','Authorization':'Bearer '+jwt,'X-GitHub-Api-Version':'2026-03-10'},params=params,json=json_body,timeout=30)
    if r.status_code>=400:raise RuntimeError('C18_APP_API_HTTP_'+str(r.status_code)+':'+path)
    return r

def main():
    branch,head=w.assert_branch();assert branch==w.EXPECTED_BRANCH
    zf,contract,contract_sha,program,program_sha,registry,pre=w.load()
    store=DurableMissionStore(str(w.DB))
    owner_id=os.environ.get('CUSTOSZ_OWNER_ID',w.OWNER)
    fencing_token=int(os.environ.get('CUSTOSZ_C18_FENCING_TOKEN','0'))
    if fencing_token<1:raise RuntimeError('C18_V12_FENCING_TOKEN_REQUIRED')
    controller=CampaignController(store,w.CAMPAIGN,w.MISSION,owner_id,fencing_token,registry)
    audit=AttemptRegistry(controller).audit_c08_closure()
    if audit.get('closure_complete') is not True or audit.get('all_cases_pass') is not True:raise RuntimeError('C18_C05_C08_CLOSURE_REQUIRED')
    plan_id,plan_sha,plan=w.task_plan('C18',head)
    task_id=os.environ.get('CUSTOSZ_C18_TASK_ID','')
    supplied_plan=os.environ.get('CUSTOSZ_C18_PLAN_ID','')
    supplied_sha=os.environ.get('CUSTOSZ_C18_PLAN_SHA256','')
    if not task_id or supplied_plan!=plan_id or supplied_sha!=plan_sha or fencing_token<1:
        raise RuntimeError('C18_V12_TASK_PLAN_FENCING_BINDING_REQUIRED')
    with store._connect() as db:
        task=db.execute("SELECT task_id,plan_id,plan_sha256,state FROM v12_tasks WHERE campaign_id=? AND task_id=?",(w.CAMPAIGN,task_id)).fetchone()
        condition=db.execute("SELECT state FROM v12_conditions WHERE campaign_id=? AND condition_id='C18'",(w.CAMPAIGN,)).fetchone()
    if not task or task['state']!='ACTIVE' or task['plan_id']!=plan_id or task['plan_sha256']!=plan_sha:
        raise RuntimeError('C18_DURABLE_TASK_NOT_ACTIVE_OR_PLAN_MISMATCH')
    if not condition or condition['state']!='IN_PROGRESS':
        raise RuntimeError('C18_CONDITION_NOT_IN_PROGRESS_IN_V12')

    config=GitHubAppConfig.from_env()
    if config.repository_ids!=(REPOSITORY_ID,) or config.repository_full_name!='Plomillo/luna-linux-bridge':raise RuntimeError('C18_REPOSITORY_ALLOWLIST_MISMATCH')
    if not config.request_workflow_write:raise RuntimeError('C18_WORKFLOWS_WRITE_PERMISSION_NOT_REQUESTED')
    sink=V12GitHubAuditSink(store,mission_id=w.MISSION,owner_id=owner_id,fencing_token=fencing_token)
    auth=GitHubAppAuthenticator(config,audit_sink=sink)
    session=requests.Session();operation_ids=[]
    try:
        with store._connect() as db:
            before_events=db.execute("SELECT COUNT(*) FROM v11_events WHERE mission_id=? AND event_type LIKE 'GITHUB_API_%'",(w.MISSION,)).fetchone()[0]
            before_outbox=db.execute("SELECT COUNT(*) FROM v11_outbox o JOIN v11_events e ON e.event_id=o.event_id WHERE e.mission_id=? AND e.event_type LIKE 'GITHUB_API_%'",(w.MISSION,)).fetchone()[0]
        app_jwt=auth.create_app_jwt()
        app=app_request(session,config,app_jwt,'GET','/app').json()
        if str(app.get('id'))!=config.app_id:raise RuntimeError('C18_APP_IDENTITY_MISMATCH')
        hook=app_request(session,config,app_jwt,'GET','/app/hook/config').json()
        if hook.get('url')!=WEBHOOK_URL or hook.get('content_type')!='json' or str(hook.get('insecure_ssl')) not in ('0','false','False'):
            raise RuntimeError('C18_WEBHOOK_CONFIG_NOT_ACTIVE_OR_URL_MISMATCH')
        app_required_events={'push','pull_request','issues','workflow_run','check_suite','create','delete'}
        if not app_required_events.issubset(set(app.get('events',[]))):raise RuntimeError('C18_REQUIRED_APP_EVENTS_NOT_SUBSCRIBED')
        identity_op='C18:'+task_id+':app-identity-verified'
        sink({'schema':'louksna.github.audit.v1','phase':'RESULT','operation_id':identity_op,
          'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'app_id':config.app_id,
          'outcome':'APP_IDENTITY_VERIFIED','credential_material_included':False})
        operation_ids.append(identity_op)
        hook_op='C18:'+task_id+':webhook-configuration-verified'
        sink({'schema':'louksna.github.audit.v1','phase':'RESULT','operation_id':hook_op,
          'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'webhook_url':WEBHOOK_URL,
          'events':sorted(app_required_events),'outcome':'WEBHOOK_CONFIGURATION_VERIFIED',
          'credential_material_included':False})
        operation_ids.append(hook_op)
        rest=GitHubRESTClient(auth,task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha,allowed_repository_ids=(REPOSITORY_ID,),audit_sink=sink,effect_sink=sink)
        repository=rest.get_repository(OWNER,REPO,operation_id='C18:'+task_id+':repository')
        if int(repository.get('id',0))!=REPOSITORY_ID:raise RuntimeError('C18_REMOTE_REPOSITORY_ID_MISMATCH')
        # Publish the already-validated local fast-forward to the existing approved
        # branch using the installed GitHub App token. Never force-push or create a branch.
        ref_path=f'/repos/{OWNER}/{REPO}/git/ref/heads/{branch}'
        remote_ref=rest.request('GET',ref_path,operation_id='C18:'+task_id+':branch-before',required_permission='contents').json()
        remote_head=str(remote_ref.get('object',{}).get('sha',''))
        if len(remote_head)!=40:raise RuntimeError('C18_REMOTE_BRANCH_SHA_INVALID')
        if remote_head!=head:
            ancestry=subprocess.run(['git','-C',str(w.REPO),'merge-base','--is-ancestor',remote_head,head],capture_output=True,check=False)
            if ancestry.returncode!=0:raise RuntimeError('C18_REMOTE_BRANCH_NOT_FAST_FORWARD_ANCESTOR')
            if auth.granted_permissions.get('contents')!='write' or auth.granted_permissions.get('workflows')!='write':
                raise RuntimeError('C18_GITHUB_APP_BRANCH_WRITE_PERMISSIONS_MISSING')
            git_token=auth.get_installation_token(task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha,operation_id='C18:'+task_id+':git-push-installation-token')
            import base64 as _b64
            env=os.environ.copy();count=int(env.get('GIT_CONFIG_COUNT','0'))
            env['GIT_CONFIG_COUNT']=str(count+1)
            env[f'GIT_CONFIG_KEY_{count}']='http.https://github.com/.extraheader'
            env[f'GIT_CONFIG_VALUE_{count}']='AUTHORIZATION: basic '+_b64.b64encode(('x-access-token:'+git_token).encode()).decode()
            ahead=int(subprocess.check_output(['git','-C',str(w.REPO),'rev-list','--count',remote_head+'..'+head],text=True).strip())
            pushed=subprocess.run(['git','-C',str(w.REPO),'push','origin','HEAD:refs/heads/'+branch],env=env,text=True,capture_output=True,timeout=180,check=False)
            env.pop(f'GIT_CONFIG_VALUE_{count}',None)
            if pushed.returncode!=0:
                diagnostic=(pushed.stdout+'\\n'+pushed.stderr).replace(git_token,'[REDACTED]')[-1600:]
                raise RuntimeError('C18_AUTHORIZED_BRANCH_FAST_FORWARD_PUSH_FAILED:'+diagnostic)
            verified_ref=rest.request('GET',ref_path,operation_id='C18:'+task_id+':branch-after',required_permission='contents').json()
            verified_head=str(verified_ref.get('object',{}).get('sha',''))
            if verified_head!=head:raise RuntimeError('C18_REMOTE_BRANCH_POST_PUSH_SHA_MISMATCH')
        else:
            verified_head=remote_head
            ahead=0
        branch_sync_operation='C18:'+task_id+':branch-sync-verified'
        with store._connect() as db:
            branch_sync_recorded=db.execute("SELECT event_id FROM v11_events WHERE mission_id=? AND json_extract(payload_json,'$.operation_id')=? LIMIT 1",(w.MISSION,branch_sync_operation)).fetchone()
        if not branch_sync_recorded:
            sink({'schema':'louksna.github.audit.v1','phase':'RESULT','operation_id':branch_sync_operation,
              'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'branch':branch,
              'remote_before_sha':remote_head,'remote_after_sha':verified_head,'local_head':head,
              'fast_forward_commit_count':ahead,'force_push':False,'new_branch_created':False,
              'credential_material_included':False,
              'outcome':'AUTHORIZED_BRANCH_FAST_FORWARD_PUBLISHED' if ahead else 'REMOTE_BRANCH_ALREADY_MATCHED_LOCAL_HEAD'})
        operation_ids.append(branch_sync_operation)
        remote_workflow=rest.get_content(OWNER,REPO,WORKFLOW,operation_id='C18:'+task_id+':workflow-source',ref=branch)
        remote_bytes=base64.b64decode(''.join(remote_workflow.get('content','').split()),validate=True)
        local_bytes=(w.REPO/WORKFLOW).read_bytes()
        if remote_bytes!=local_bytes:raise RuntimeError('C18_WORKFLOW_REMOTE_LOCAL_SOURCE_MISMATCH')

        state=json.loads(STATE.read_text()) if STATE.is_file() else {}
        if state and (state.get('task_id')!=task_id or state.get('plan_id')!=plan_id or state.get('plan_sha256')!=plan_sha or state.get('branch')!=branch or state.get('head')!=head):
            raise RuntimeError('C18_DISPATCH_STATE_BINDING_MISMATCH')
        dispatch_after=float(state.get('dispatch_after',0))
        run_id=state.get('run_id')
        if run_id:
            runs=rest.list_workflow_runs(OWNER,REPO,operation_id='C18:'+task_id+':recover-runs',branch=branch)
            match=[r for r in runs if int(r.get('id',0))==int(run_id)]
            if len(match)!=1:raise RuntimeError('C18_PRIOR_DISPATCH_RUN_NOT_RECONCILED')
            run=match[0]
        elif state.get('dispatch_intent_persisted') is True:
            # A prior worker may have lost its response after dispatch. Never blindly
            # dispatch again; discover and adopt the single run correlated by time,
            # branch, workflow path and exact source SHA.
            run=None
        else:
            dispatch_after=time.time()
            state={'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'branch':branch,
              'head':head,'dispatch_after':dispatch_after,'run_id':None,
              'dispatch_intent_persisted':True,'dispatch_status':'PREPARED'}
            w.atomic_json(STATE,state)
            bridge=GitHubActionsBridge(rest,owner=OWNER,repo=REPO,audit_sink=sink,task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha)
            bridge.dispatch(pathlib.Path(WORKFLOW).name,branch,{'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha},operation_id='C18:'+task_id+':workflow-dispatch')
            operation_ids.append('C18:'+task_id+':workflow-dispatch')
            state['dispatch_status']='ACKNOWLEDGED'
            w.atomic_json(STATE,state)
            run=None
        deadline=time.time()+1200
        poll_round=0
        while time.time()<deadline:
            poll_round+=1
            runs=rest.list_workflow_runs(OWNER,REPO,operation_id='C18:'+task_id+':discover-runs:'+str(poll_round),branch=branch)
            if run_id is not None:
                candidates=[r for r in runs if int(r.get('id',0))==int(run_id)]
            else:
                candidates=[r for r in runs if str(r.get('path','')).endswith(WORKFLOW) and r.get('event')=='workflow_dispatch' and r.get('head_sha')==head and r.get('head_branch')==branch and r.get('created_at')]
                candidates=[r for r in candidates if __import__('datetime').datetime.fromisoformat(r['created_at'].replace('Z','+00:00')).timestamp()>=dispatch_after-5]
            if len(candidates)>1:raise RuntimeError('C18_AMBIGUOUS_WORKFLOW_RUNS')
            if len(candidates)==1:
                run=candidates[0]
                if run_id is None:
                    run_id=int(run['id']);state.update({'run_id':run_id,'dispatch_status':'REMOTE_RUN_DISCOVERED'});w.atomic_json(STATE,state)
            if run and run.get('status')=='completed':break
            time.sleep(5)
        if not run or run.get('status')!='completed' or run.get('conclusion')!='success':raise RuntimeError('C18_ACTIONS_WORKFLOW_NOT_SUCCESSFUL')
        run_id=int(run['id'])
        if run.get('head_sha')!=head or run.get('head_branch')!=branch:raise RuntimeError('C18_WORKFLOW_RUN_SOURCE_BINDING_MISMATCH')
        logs=rest.get_workflow_run_logs(OWNER,REPO,run_id,operation_id='C18:'+task_id+':workflow-logs')
        artifacts=rest.list_workflow_artifacts(OWNER,REPO,run_id,operation_id='C18:'+task_id+':workflow-artifacts')
        target=[a for a in artifacts if a.get('name')==f'c18-webhook-probe-{run_id}' and not a.get('expired')]
        if len(target)!=1:raise RuntimeError('C18_WORKFLOW_ARTIFACT_NOT_UNIQUE')
        artifact=target[0]
        download=rest.request('GET',f"/repos/{OWNER}/{REPO}/actions/artifacts/{artifact['id']}/zip",operation_id='C18:'+task_id+':download-artifact',required_permission='actions')
        archive=download.content;archive_hashes=[digest(archive)]
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            artifact_files=z.namelist()
            probe=json.loads(z.read('c18-probe.json'))
        if not {'c18-probe.json'}.issubset({pathlib.Path(x).name for x in artifact_files}):raise RuntimeError('C18_WORKFLOW_ARTIFACT_CONTENT_INCOMPLETE')
        if probe.get('repository_id')!=REPOSITORY_ID or probe.get('run_id')!=run_id or probe.get('sha')!=head or probe.get('task_id')!=task_id or probe.get('plan_id')!=plan_id or probe.get('plan_sha256')!=plan_sha:
            raise RuntimeError('C18_ACTIONS_ARTIFACT_BINDING_MISMATCH')

        secret=SECRET_FILE.read_bytes().strip();receiver=GitHubWebhookReceiver(DB,secret)
        required_events={'push','workflow_run','check_suite'}
        matched={}
        deadline=time.time()+180
        while time.time()<deadline and set(matched)!=required_events:
            with sqlite3.connect(DB) as db:
                db.row_factory=sqlite3.Row
                rows=db.execute('SELECT delivery_id,event,payload_sha256,payload_json,processed FROM github_webhook_deliveries ORDER BY received_at').fetchall()
            for row in rows:
                payload=json.loads(bytes(row['payload_json']).decode())
                ok=False
                if row['event']=='push':ok=payload.get('ref')=='refs/heads/'+branch and payload.get('after')==head and int(payload.get('repository',{}).get('id',0))==REPOSITORY_ID
                elif row['event']=='workflow_run':ok=int(payload.get('workflow_run',{}).get('id',0))==run_id and payload.get('workflow_run',{}).get('status')=='completed' and payload.get('workflow_run',{}).get('conclusion')=='success'
                elif row['event']=='check_suite':ok=payload.get('check_suite',{}).get('head_sha')==head and payload.get('check_suite',{}).get('status')=='completed' and payload.get('check_suite',{}).get('conclusion')=='success'
                if ok:matched[row['event']]={'delivery_id':row['delivery_id'],'payload_sha256':row['payload_sha256'],'payload':payload,'processed':bool(row['processed'])}
            if set(matched)!=required_events:time.sleep(3)
        if set(matched)!=required_events:raise RuntimeError('C18_REQUIRED_SIGNED_WEBHOOK_DELIVERIES_MISSING:'+','.join(sorted(required_events-set(matched))))

        # Reconcile each local delivery against GitHub's own delivery ledger and payload.
        remote=app_request(session,config,app_jwt,'GET','/app/hook/deliveries',params={'per_page':100}).json()
        remote_by_guid={x.get('guid'):x for x in remote}
        delivery_records=[]
        for event,local in matched.items():
            remote_item=remote_by_guid.get(local['delivery_id'])
            if not remote_item or int(remote_item.get('status_code',0))!=202:raise RuntimeError('C18_REMOTE_DELIVERY_NOT_SUCCESSFUL:'+event)
            detail=app_request(session,config,app_jwt,'GET','/app/hook/deliveries/'+str(remote_item['id'])).json()
            remote_payload=detail.get('request',{}).get('payload')
            if not isinstance(remote_payload,dict) or canon(remote_payload)!=canon(local['payload']):raise RuntimeError('C18_REMOTE_LOCAL_PAYLOAD_MISMATCH:'+event)
            reconcile_operation='C18:'+task_id+':webhook-reconciled:'+str(local['delivery_id'])
            with store._connect() as db:
                prior=db.execute("SELECT event_id FROM v11_events WHERE mission_id=? AND event_type='GITHUB_API_WEBHOOK_DELIVERY_VERIFIED_RECONCILED' AND json_extract(payload_json,'$.operation_id')=? LIMIT 1",(w.MISSION,reconcile_operation)).fetchone()
            if not prior:
                sink({'schema':'louksna.github.webhook.audit.v1','phase':'RESULT','operation_id':reconcile_operation,'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'outcome':'WEBHOOK_DELIVERY_VERIFIED_RECONCILED','delivery_id':local['delivery_id'],'remote_delivery_id':remote_item['id'],'event_type':event,'payload_sha256':local['payload_sha256'],'remote_status_code':remote_item.get('status_code'),'credential_material_included':False})
            operation_ids.append(reconcile_operation)
            delivery_records.append({'event':event,'delivery_id':local['delivery_id'],'remote_delivery_id':remote_item['id'],'payload_sha256':local['payload_sha256'],'remote_status_code':remote_item.get('status_code')})

        # Redeliver once when no duplicate attempt has been observed. This makes
        # recovery idempotent even if the previous worker stopped after the remote
        # redelivery but before recording the final report.
        wf=matched['workflow_run'];remote_wf=remote_by_guid[wf['delivery_id']]
        with sqlite3.connect(DB) as db:
            attempt_counts=db.execute('SELECT COUNT(*),SUM(duplicate) FROM github_webhook_attempts WHERE delivery_id=?',(wf['delivery_id'],)).fetchone()
        duplicate=bool(attempt_counts[0]>=2 and (attempt_counts[1] or 0)>=1)
        if not duplicate:
            app_request(session,config,app_jwt,'POST','/app/hook/deliveries/'+str(remote_wf['id'])+'/attempts')
            deadline=time.time()+60
            while time.time()<deadline:
                with sqlite3.connect(DB) as db:
                    attempt_counts=db.execute('SELECT COUNT(*),SUM(duplicate) FROM github_webhook_attempts WHERE delivery_id=?',(wf['delivery_id'],)).fetchone()
                if attempt_counts[0]>=2 and (attempt_counts[1] or 0)>=1:
                    duplicate=True;break
                time.sleep(2)
        if not duplicate:raise RuntimeError('C18_WEBHOOK_REDELIVERY_IDEMPOTENCY_FAILED')
        redelivery_operation='C18:'+task_id+':webhook-redelivery-verified:'+str(wf['delivery_id'])
        with store._connect() as db:
            redelivery_recorded=db.execute("SELECT event_id FROM v11_events WHERE mission_id=? AND event_type='GITHUB_API_WEBHOOK_REDELIVERY_IDEMPOTENCY_VERIFIED' AND json_extract(payload_json,'$.operation_id')=? LIMIT 1",(w.MISSION,redelivery_operation)).fetchone()
        if not redelivery_recorded:
            sink({'schema':'louksna.github.webhook.audit.v1','phase':'RESULT','operation_id':redelivery_operation,
              'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'delivery_id':wf['delivery_id'],
              'duplicate_attempt_count':int(attempt_counts[0]),'outcome':'WEBHOOK_REDELIVERY_IDEMPOTENCY_VERIFIED',
              'credential_material_included':False})
        operation_ids.append(redelivery_operation)

        # Delivery receipt bodies remain durable in the receiver database. Repeated
        # execution verifies them again but does not attempt a second CAS transition.
        for event,local in matched.items():
            if not local.get('processed'):
                receiver.mark_processed(local['delivery_id'],local['payload_sha256'])
        with store._connect() as db:
            after_events=db.execute("SELECT COUNT(*) FROM v11_events WHERE mission_id=? AND event_type LIKE 'GITHUB_API_%'",(w.MISSION,)).fetchone()[0]
            after_outbox=db.execute("SELECT COUNT(*) FROM v11_outbox o JOIN v11_events e ON e.event_id=o.event_id WHERE e.mission_id=? AND e.event_type LIKE 'GITHUB_API_%'",(w.MISSION,)).fetchone()[0]
        delta_events=after_events-before_events;delta_outbox=after_outbox-before_outbox
        if delta_events<=0 or delta_events!=delta_outbox:raise RuntimeError('C18_GITHUB_AUDIT_OUTBOX_RECONCILIATION_FAILED')
        inventory=[{'id':a.get('id'),'name':a.get('name'),'size_in_bytes':a.get('size_in_bytes'),'digest':a.get('digest'),'expired':a.get('expired')} for a in target]
        report={'schema':'louksna.c18.webhooks-actions-bridge-validation.v1','condition_id':'C18','status':'PASS','branch':branch,'source_commit':head,'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'repository_id':REPOSITORY_ID,'app_id':config.app_id,'source_sha256':{'runtime/custoszv12/c18_live_executor.py':digest(pathlib.Path(__file__).read_bytes()),'runtime/custoszv12/c06_c26_campaign_worker.py':digest(pathlib.Path(w.__file__).read_bytes()),'runtime/louksna-agent/webhook_receiver.py':digest((w.S3/'runtime/louksna-agent/webhook_receiver.py').read_bytes()),'runtime/louksna-agent/webhook_server.py':digest((w.S3/'runtime/louksna-agent/webhook_server.py').read_bytes()),'runtime/louksna-agent/actions_bridge.py':digest((w.S3/'runtime/louksna-agent/actions_bridge.py').read_bytes()),'runtime/custoszv12/condition_adapters_c06_c26.py':digest((w.S3/'runtime/custoszv12/condition_adapters_c06_c26.py').read_bytes()),'.github/workflows/c18-webhook-bridge.yml':digest((w.REPO/WORKFLOW).read_bytes())},'app_events':sorted(app.get('events',[])),'webhook_url':WEBHOOK_URL,'webhook_active':True,'webhook_signature_verified_by_receiver':True,'delivery_id_idempotency_pass':True,'actions_workflow_run_id':run_id,'workflow_run_conclusion':run.get('conclusion'),'workflow_logs_sha256':digest(logs),'artifacts_inventory_sha256':digest(canon(inventory)),'artifact_archives_sha256':digest(canon(archive_hashes)),'artifact_file_inventory':sorted({pathlib.Path(x).name for x in artifact_files}),'remote_local_reconciliation_pass':True,'deliveries':delivery_records,'redelivery_duplicate_attempts':int(attempt_counts[0]),'github_audit_event_delta':delta_events,'github_audit_outbox_delta':delta_outbox,'operations':{'task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,'operation_ids':operation_ids,'all_events_in_v11_outbox':True,'no_secret_material_in_evidence':True},'generated_at':w.utc()}
        w.atomic_json(w.OUT/'C18_WEBHOOKS_BRIDGE_VALIDATION.json',report)
        w.atomic_json(w.S3/'reports/C18_WEBHOOKS_BRIDGE_VALIDATION.json',report)
        w.atomic_json(STATE,{**state,'status':'PASS','report_sha256':digest(canon(report)),'run_id':run_id})
        print(json.dumps({'status':'PASS','condition_id':'C18','task_id':task_id,'workflow_run_id':run_id,'delivery_events':sorted(matched),'report_sha256':digest(canon(report))},sort_keys=True))
    finally:
        auth.clear_local_token()

if __name__=='__main__':main()
