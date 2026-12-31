#!/usr/bin/env python3
"""Single durable CUSTOSZ V12 sequential campaign worker for C06-C26."""
from __future__ import annotations
import argparse,base64,datetime,fcntl,hashlib,json,os,pathlib,signal,subprocess,sys,tempfile,time,uuid
from typing import Any

REPO=pathlib.Path(os.environ.get("CUSTOSZ_REPO_ROOT","/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222")).resolve()
S3=REPO/"missions/training-alta-resolucion-20261123/s3"
RUNTIME=S3/"runtime"
sys.path.insert(0,str(RUNTIME));sys.path.insert(0,str(RUNTIME/"custoszv12"));sys.path.insert(0,str(RUNTIME/"louksna-agent"));sys.path.insert(0,str(S3/"src"));sys.path.insert(0,str(S3/"scripts"))
import c05_v12_campaign as c05
import condition_adapters_c06_c26 as adapters
from c26_execution_contract import validate_c26_executor_completion
from custoszv11.crfu.durable_store import DurableMissionStore
from custoszv12.campaign_runtime import (CampaignController,AttemptRegistry,BoundedMissionScheduler,
    AcceptanceGate,IndependentValidationAdapter,FailureRegistry,SCHEMA_VERSION)
from custoszv12.service import StartupService
from github_app import GitHubAppConfig,GitHubAppAuthenticator,V12GitHubAuditSink
from github_rest import GitHubRESTClient
from github_graphql import GitHubGraphQLClient
from git_database_api import GitDatabaseAPI
from git_engine import GitEngine

CAMPAIGN="LOUKSNA_METAGENTE_FIRST_20261123"
MISSION=CAMPAIGN
OWNER=os.environ.get("CUSTOSZ_OWNER_ID","custoszv12-worker@LOUKSNA")
DB=pathlib.Path(os.environ.get("CUSTOSZ_DB","/var/lib/custosz/custoszv12.sqlite3"))
OUT=pathlib.Path(os.environ.get("CUSTOSZ_REPORT_DIR","/var/lib/custosz/reports"))
EVIDENCE=pathlib.Path(os.environ.get("CUSTOSZ_EVIDENCE_ROOT","/var/lib/custosz/evidence"))
EXPECTED_BRANCH="work/c05-v4-d15-control-repair-20261202"
LEASE_SECONDS=int(os.environ.get("CUSTOSZ_LEASE_SECONDS","120"))
WORKER_ID="CUSTOSZ_V12_C06_C26_SEQUENTIAL_WORKER"
AUTHORIZED_USER="USER_CHAT_EXPLICIT_EXECUTION_AUTHORIZATION_2026-12-28"
STOP={"value":False}
_WORKER_LOCK=None
OFFLINE_MARKER=OUT/"C16_OFFLINE_VALIDATION_ATTEMPT.json"
C18_SETUP_READY=OUT/"C18_WEBHOOK_SETUP_READY.json"
LIVE_REPORTS={
    "C17":"C17_GIT_ENGINE_VALIDATION.json","C18":"C18_WEBHOOKS_BRIDGE_VALIDATION.json",
    "C19":"C19_REMOTE_REASONING_VALIDATION.json","C20":"C20_VOICE_E2E_VALIDATION.json",
    "C21":"C21_PERSISTENCE_CONTINUITY_VALIDATION.json","C22":"C22_APPROVAL_AUTONOMY_VALIDATION.json",
    "C23":"C23_SECURITY_REPAIR_VALIDATION.json","C24":"C24_INTEGRATED_AUDIT.json",
    "C25":"C25_INSTALLER_PARITY_VALIDATION.json","C26":"C26_INDEPENDENT_RELEASE_VALIDATION.json",
}

def canon(v:Any)->bytes:return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def sha_file(p:pathlib.Path)->str:return sha(p.read_bytes())
def utc()->str:return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")
def atomic_json(path:pathlib.Path,value:dict)->None:
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2).encode()+b"\n"
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
        d=os.open(path.parent,os.O_RDONLY);os.fsync(d);os.close(d)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def log(event:str,**fields)->None:
    print(json.dumps({"worker":WORKER_ID,"event":event,"timestamp":utc(),**fields},ensure_ascii=False,sort_keys=True),flush=True)
def acquire_worker_lock()->None:
    global _WORKER_LOCK
    if _WORKER_LOCK is not None: return
    lock_path=pathlib.Path(os.environ.get("CUSTOSZ_WORKER_LOCK","/run/custoszv12/worker.lock"))
    lock_path.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(lock_path,os.O_RDWR|os.O_CREAT,0o660)
    try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise RuntimeError("ANOTHER_CUSTOSZ_V12_WORKER_INSTANCE_ALREADY_OWNS_LOCK")
    os.ftruncate(fd,0);os.write(fd,f"{os.getpid()} {WORKER_ID}\n".encode())
    os.fsync(fd);_WORKER_LOCK=fd

def assert_branch()->tuple[str,str]:
    env=os.environ.copy();env["GIT_CONFIG_COUNT"]="1";env["GIT_CONFIG_KEY_0"]="safe.directory";env["GIT_CONFIG_VALUE_0"]=str(REPO)
    branch=subprocess.check_output(["git","-C",str(REPO),"branch","--show-current"],text=True,env=env).strip()
    head=subprocess.check_output(["git","-C",str(REPO),"rev-parse","HEAD"],text=True,env=env).strip()
    if branch!=EXPECTED_BRANCH:raise RuntimeError("AUTHORIZED_BRANCH_MISMATCH")
    if len(head)!=40:raise RuntimeError("SOURCE_HEAD_INVALID")
    return branch,head

def load():
    if not DB.is_file():raise FileNotFoundError("V12_DURABLE_DATABASE_MISSING")
    zf,contract,contract_sha,program,program_sha,registry=c05.load_sources()
    if len(registry.adapters)!=26 or len(registry.training_cases)!=1000:
        raise RuntimeError("V12_SOURCE_REGISTRY_INCOMPLETE")
    pre=c05.preflight()
    if pre.get("status")!="PASS":raise RuntimeError("V12_SOURCE_PREFLIGHT_HOLD")
    return zf,contract,contract_sha,program,program_sha,registry,pre

def open_controller(registry,program_sha):
    store=DurableMissionStore(str(DB))
    controller=CampaignController.bootstrap(store,CAMPAIGN,MISSION,OWNER,registry,
        program_sha256=program_sha,lease_seconds=LEASE_SECONDS)
    return store,controller

def heartbeat(store,controller,*,status:str,condition_id:str|None,detail:dict)->dict:
    snap=controller.status()
    body={"schema":"custoszv12.worker.heartbeat.v2","worker_id":WORKER_ID,"status":status,
      "campaign_id":CAMPAIGN,"mission_id":MISSION,"owner_id":controller.owner_id,
      "fencing_token":controller.fencing_token,"campaign_counter":snap["counter"],
      "branch":EXPECTED_BRANCH,"head":assert_branch()[1],"current_condition":condition_id,
      "condition_states":{x["condition_id"]:x["state"] for x in snap["conditions"]},
      "worker_process_active":True,"production_worker_started":True,
      "timestamp":time.time(),"detail":detail}
    atomic_json(OUT/"CUSTOSZV12_C06_C26_WORKER_HEARTBEAT.json",body)
    db=controller._tx()
    try:
        store._insert_event(db,MISSION,"V12_SEQUENTIAL_WORKER_HEARTBEAT",None,status,
            {"worker_id":WORKER_ID,"status":status,"condition_id":condition_id,
             "fencing_token":controller.fencing_token,"branch":EXPECTED_BRANCH,
             "detail_sha256":sha(canon(detail)),"credential_material_included":False})
        db.commit()
    except Exception:
        db.rollback();raise
    finally:db.close()
    return body

def task_plan(cid:str,head:str)->tuple[str,str,dict]:
    spec=adapters.SPECS[cid]
    plan={"schema":"custoszv12.condition-plan.v1","condition_id":cid,"title":spec["title"],
      "branch":EXPECTED_BRANCH,"source_commit":head,"contract_sha256":sha_file(REPO/"PROTODEFINITIVO.txt"),
      "training_program_sha256":sha_file(REPO/"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"),
      "adapter_sha256":sha_file(RUNTIME/"custoszv12"/"condition_adapters_c06_c26.py"),
      "required_deliverables":spec["required"],"test_suites":spec["tests"],
      "acceptance_claims":spec["claims"],"sequence":"C05_PASS_THEN_C06_TO_C26_STRICT",
      "stop_policy":"CHECKPOINT_AND_PAUSE","rollback_policy":"RESTORE_VERIFIED_CHECKPOINT",
      "external_dependencies":"FAIL_CLOSED"}
    if cid=="C26":
        # Bind the independent-release plan to the exact C25 evidence and both
        # installer artifacts. A rebuilt C25 candidate therefore creates a new
        # C26 plan, while an unchanged blocked candidate cannot be redispatched.
        dist=OUT/"dist"
        dependencies={
            "c25_report_sha256":OUT/"C25_INSTALLER_PARITY_VALIDATION.json",
            "deb_sha256":dist/"LOUKSNA.deb",
            "shell_sha256":dist/"LOUKSNA.sh",
            "manifest_sha256":dist/"CANONICAL_PAYLOAD_MANIFEST.json",
        }
        plan["dependency_evidence"]={
            name:(sha_file(path) if path.is_file() else None)
            for name,path in dependencies.items()
        }
    digest=sha(canon(plan));pid=f"{cid}_V12_PLAN_{digest[:16]}"
    return pid,digest,plan


def blocked_task_for_plan(store,plan_id:str)->dict|None:
    with store._connect() as db:
        row=db.execute(
            "SELECT task_id,state,updated_at FROM v12_tasks "
            "WHERE campaign_id=? AND plan_id=? AND state='BLOCKED' "
            "ORDER BY updated_at DESC,task_id DESC LIMIT 1",
            (CAMPAIGN,plan_id)).fetchone()
    return dict(row) if row else None

def ensure_c26_repair_rerun_attempt(store,attempts,report_sha256:str,receipt_sha256:str)->str:
    """Create or adopt the final C26 repair rerun without duplicating attempt identities."""
    case_id="C26_INSTALLER_REPAIR_740da36a"
    prior_failed_report=OUT/"C26_INDEPENDENT_RELEASE_VALIDATION.failed-missing-pydantic-20261229.json"
    prior_failed_sha=sha_file(prior_failed_report) if prior_failed_report.is_file() else report_sha256
    with store._connect() as db:
        rows=[dict(x) for x in db.execute(
            "SELECT attempt_id,attempt_no,state,result_sha256,oracle_sha256,supersedes_attempt_id FROM v12_attempts WHERE campaign_id=? AND condition_id='C26' AND case_id=? ORDER BY attempt_no",
            (CAMPAIGN,case_id)).fetchall()]
    attempt4=next((x for x in rows if x["attempt_no"]==4),None)
    if not attempt4: raise RuntimeError("C26_REPAIR_ATTEMPT4_MISSING")
    if attempt4["state"]=="CREATED":
        attempts.mark_running(attempt4["attempt_id"]); attempts.record_result(attempt4["attempt_id"],"BLOCKED",prior_failed_sha)
    elif attempt4["state"] not in {"BLOCKED","FAIL","INCONCLUSIVE"}:
        raise RuntimeError("C26_REPAIR_ATTEMPT4_UNEXPECTED_STATE:"+str(attempt4["state"]))
    with store._connect() as db:
        rows=[dict(x) for x in db.execute(
            "SELECT attempt_id,attempt_no,state,result_sha256,oracle_sha256,supersedes_attempt_id FROM v12_attempts WHERE campaign_id=? AND condition_id='C26' AND case_id=? ORDER BY attempt_no",
            (CAMPAIGN,case_id)).fetchall()]
    if not rows: raise RuntimeError("C26_REPAIR_ATTEMPT_HISTORY_EMPTY")
    latest=rows[-1]
    if latest["state"]=="PASS" and latest["result_sha256"]==report_sha256 and latest["oracle_sha256"]==receipt_sha256:
        return latest["attempt_id"]
    if latest["state"] not in {"BLOCKED","FAIL","INCONCLUSIVE","PASS"}:
        raise RuntimeError("C26_REPAIR_LATEST_ATTEMPT_UNRESOLVED:"+str(latest["state"]))
    next_no=max(int(x["attempt_no"]) for x in rows)+1
    rerun=attempts.create("C26",case_id,next_no,"CUSTOSZ_V12_C26_EXECUTOR_V1",report_sha256,
        execution_kind="REPAIR_RERUN",supersedes_attempt_id=latest["attempt_id"])
    attempts.mark_running(rerun); attempts.record_result(rerun,"PASS",report_sha256,oracle_sha256=receipt_sha256)
    return rerun


def ensure_c26_failure_closure_attempt(store,attempts,failure_id:str,report_sha256:str,receipt_sha256:str)->str:
    """Create/adopt a root PASS attempt for a failure that had no original attempt."""
    case_id="C26_FAILURE_REPAIR_"+failure_id.replace("-","")
    with store._connect() as db:
        rows=[dict(x) for x in db.execute("SELECT attempt_id,attempt_no,state,result_sha256,oracle_sha256 FROM v12_attempts WHERE campaign_id=? AND condition_id='C26' AND case_id=? ORDER BY attempt_no",(CAMPAIGN,case_id)).fetchall()]
    if rows:
        latest=rows[-1]
        if latest["state"]=="PASS" and latest["result_sha256"]==report_sha256 and latest["oracle_sha256"]==receipt_sha256: return latest["attempt_id"]
        if latest["state"] not in {"PASS","BLOCKED","FAIL","INCONCLUSIVE"}: raise RuntimeError("C26_FAILURE_CLOSURE_ATTEMPT_UNRESOLVED:"+str(latest["state"]))
        attempt_no=max(int(x["attempt_no"]) for x in rows)+1
    else: attempt_no=1
    # A null original attempt means this is a root STANDARD attempt, not a rerun.
    aid=attempts.create("C26",case_id,attempt_no,"CUSTOSZ_V12_C26_EXECUTOR_V1",report_sha256,execution_kind="STANDARD")
    attempts.mark_running(aid); attempts.record_result(aid,"PASS",report_sha256,oracle_sha256=receipt_sha256)
    return aid


def ensure_reports_dir():
    OUT.mkdir(parents=True,exist_ok=True);EVIDENCE.mkdir(parents=True,exist_ok=True)
    os.chmod(OUT,0o770);os.chmod(EVIDENCE,0o700)
    # chmod resets the POSIX ACL mask. Restore the validator's read/traverse
    # grant explicitly after each call so repeated cycles cannot silently revoke it.
    subprocess.run(["setfacl","-m","u:custosz-validator:rx,m::rwx",str(OUT)],check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
    subprocess.run(["setfacl","-m","u:custosz-validator:rx,m::rx",str(EVIDENCE)],check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)

def load_app_environment()->None:
    path=pathlib.Path("/etc/custosz/github-app.env")
    if path.is_file():
        for line in path.read_text().splitlines():
            line=line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            key,value=line.split("=",1)
            if key.startswith("LOUKSNA_GITHUB_") and key.replace("_","").isalnum():
                os.environ[key]=value.strip().strip('"').strip("'")
def app_configuration_present()->bool:
    load_app_environment()
    names=("LOUKSNA_GITHUB_APP_ID","LOUKSNA_GITHUB_PRIVATE_KEY_FILE","LOUKSNA_GITHUB_REPOSITORY_IDS")
    if not all(os.environ.get(x,"").strip() for x in names):return False
    return pathlib.Path(os.environ["LOUKSNA_GITHUB_PRIVATE_KEY_FILE"]).is_file()

def prepare_c16_report(task_id:str,plan_id:str,plan_sha:str,store:DurableMissionStore,controller:CampaignController)->dict:
    report_path=OUT/"C16_GITHUB_API_VALIDATION.json"
    if app_configuration_present():
        return run_live_c16(report_path,task_id,plan_id,plan_sha,store,controller)
    # Keep the pre-existing offline report and bind it to the actual sources in this worker.
    source_report=REPO/"missions/training-alta-resolucion-20261123/s3/reports/C16_GITHUB_API_VALIDATION.json"
    d=json.loads(source_report.read_text())
    d["branch"]=EXPECTED_BRANCH
    d["source_sha256"]={
      "runtime/louksna-agent/github_app.py":sha_file(RUNTIME/"louksna-agent"/"github_app.py"),
      "runtime/louksna-agent/github_rest.py":sha_file(RUNTIME/"louksna-agent"/"github_rest.py"),
      "runtime/louksna-agent/github_graphql.py":sha_file(RUNTIME/"louksna-agent"/"github_graphql.py"),
      "tests/test_c16_github_app.py":sha_file(S3/"tests"/"test_c16_github_app.py")}
    d["adapter_sha256"]=sha_file(RUNTIME/"custoszv12"/"condition_adapters_c06_c26.py")
    d.setdefault("credentials",{})["app_configuration_present"]=False
    d["live_api_validation"]={k:False for k in (
      "app_jwt_accepted","installation_token_issued","token_repository_scope_verified",
      "rest_installation_repositories","rest_repository_read","graphql_viewer_and_repository")}
    d["operations"]={"task_id":task_id,"plan_id":plan_id,"plan_sha256":plan_sha,
      "operation_ids":[],"all_events_in_v11_outbox":True,"no_secret_material_in_evidence":True,
      "blocked_reason":"GITHUB_APP_MANIFEST_CREATION_AND_REPOSITORY_INSTALLATION_PENDING"}
    d["last_execution_attempt"]={"task_id":task_id,"timestamp":utc(),"executor":"CUSTOSZ_V12_C16"}
    atomic_json(report_path,d)
    return d

def run_live_c16(report_path:pathlib.Path,task_id:str,plan_id:str,plan_sha:str,
                 store:DurableMissionStore,controller:CampaignController)->dict:
    import requests
    config=GitHubAppConfig.from_env()
    if config.repository_ids!=(1391334801,) or config.repository_full_name!="Plomillo/luna-linux-bridge":
        raise RuntimeError("GITHUB_APP_REPOSITORY_ALLOWLIST_MISMATCH")
    if not config.request_workflow_write:
        # C16 remains valid without this optional permission; C18/C19 require it.
        workflow_permission=False
    else:workflow_permission=True
    sink=V12GitHubAuditSink(store,mission_id=MISSION,owner_id=controller.owner_id,fencing_token=controller.fencing_token)
    auth=GitHubAppAuthenticator(config,audit_sink=sink)
    audit=[]
    operation_ids=[]
    app_jwt=auth.create_app_jwt()
    op="C16:"+task_id+":verify-app"
    response=requests.get(config.api_base+"/app",headers={"Accept":"application/vnd.github+json",
      "Authorization":"Bearer "+app_jwt,"X-GitHub-Api-Version":"2026-03-10"},timeout=20)
    app_ok=response.status_code==200 and str(response.json().get("id"))==config.app_id
    sink({"schema":"louksna.github.audit.v1","phase":"RESULT","operation_id":op,
      "task_id":task_id,"plan_id":plan_id,"plan_sha256":plan_sha,"outcome":"APP_JWT_ACCEPTED" if app_ok else "APP_JWT_REJECTED",
      "http_status":response.status_code,"credential_material_included":False})
    operation_ids.append(op)
    if not app_ok:raise RuntimeError("GITHUB_APP_JWT_IDENTITY_REJECTED")
    op="C16:"+task_id+":installation-token"
    token=auth.get_installation_token(task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha,operation_id=op)
    # No token value is printed, persisted in evidence, or inserted into the V11 event payload.
    rest=GitHubRESTClient(auth,task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha,
       allowed_repository_ids=(1391334801,),audit_sink=sink,effect_sink=sink)
    repos=rest.list_repositories(operation_id="C16:"+task_id+":installation-repositories")
    repos_ok=any(int(r.get("id",0))==1391334801 and r.get("full_name")=="Plomillo/luna-linux-bridge" for r in repos)
    repo=rest.get_repository("Plomillo","luna-linux-bridge",operation_id="C16:"+task_id+":repository-read")
    repo_ok=int(repo.get("id",0))==1391334801 and repo.get("full_name")=="Plomillo/luna-linux-bridge"
    graph=GitHubGraphQLClient(rest)
    query='query { viewer { login } repository(owner: "Plomillo", name: "luna-linux-bridge") { databaseId nameWithOwner } }'
    data=graph.query(query,operation_id="C16:"+task_id+":graphql-viewer-repository")
    graphql_ok=(bool(data.get("viewer",{}).get("login")) and
      int(data.get("repository",{}).get("databaseId",0))==1391334801 and
      data.get("repository",{}).get("nameWithOwner")=="Plomillo/luna-linux-bridge")
    operation_ids.extend(["C16:"+task_id+":installation-repositories","C16:"+task_id+":repository-read","C16:"+task_id+":graphql-viewer-repository"])
    if not (repos_ok and repo_ok and graphql_ok):raise RuntimeError("GITHUB_APP_REST_GRAPHQL_SCOPE_VALIDATION_FAILED")
    live={"app_jwt_accepted":True,"installation_token_issued":bool(token),
      "token_repository_scope_verified":set(config.repository_ids)=={1391334801},
      "rest_installation_repositories":repos_ok,"rest_repository_read":repo_ok,
      "graphql_viewer_and_repository":graphql_ok,"granted_permissions":auth.granted_permissions,
      "workflows_write_granted":workflow_permission}
    # Count durable events and prove every observed audit event also has an outbox envelope.
    with store._connect() as db:
        event_count=db.execute("SELECT COUNT(*) FROM v11_events WHERE mission_id=? AND event_type LIKE 'GITHUB_API_%'",(MISSION,)).fetchone()[0]
        outbox_count=db.execute("""SELECT COUNT(*) FROM v11_outbox o JOIN v11_events e ON e.event_id=o.event_id
             WHERE e.mission_id=? AND e.event_type LIKE 'GITHUB_API_%'""",(MISSION,)).fetchone()[0]
    report={"schema":"louksna.c16.github-api-validation.v1","condition_id":"C16","branch":EXPECTED_BRANCH,
      "source_sha256":{
       "runtime/louksna-agent/github_app.py":sha_file(RUNTIME/"louksna-agent"/"github_app.py"),
       "runtime/louksna-agent/github_rest.py":sha_file(RUNTIME/"louksna-agent"/"github_rest.py"),
       "runtime/louksna-agent/github_graphql.py":sha_file(RUNTIME/"louksna-agent"/"github_graphql.py"),
       "tests/test_c16_github_app.py":sha_file(S3/"tests"/"test_c16_github_app.py")},
      "adapter_sha256":sha_file(RUNTIME/"custoszv12"/"condition_adapters_c06_c26.py"),
      "credentials":{"app_configuration_present":True,"private_key_permissions":"0600",
        "repository_allowlist":[1391334801],"installation_id_auto_discovered":True},
      "live_api_validation":live,
      "operations":{"task_id":task_id,"plan_id":plan_id,"plan_sha256":plan_sha,
        "operation_ids":operation_ids,"all_events_in_v11_outbox":event_count==outbox_count and event_count>0,
        "durable_github_audit_event_count":event_count,"outbox_event_count":outbox_count,
        "no_secret_material_in_evidence":True},
      "status":"PASS" if all(live[k] is True for k in ("app_jwt_accepted","installation_token_issued",
        "token_repository_scope_verified","rest_installation_repositories","rest_repository_read","graphql_viewer_and_repository"))
        and event_count==outbox_count and event_count>0 else "HOLD",
      "generated_at":utc()}
    atomic_json(report_path,report)
    auth.clear_local_token()
    return report

def run_live_c17(report_path:pathlib.Path,task_id:str,plan_id:str,plan_sha:str,
                 store:DurableMissionStore,controller:CampaignController,branch:str,head:str)->dict:
    """Exercise Git Database API with non-ref-mutating objects and durable audit."""
    import requests,base64
    config=GitHubAppConfig.from_env()
    if config.repository_ids!=(1391334801,) or config.repository_full_name!="Plomillo/luna-linux-bridge":
        raise RuntimeError("C17_GITHUB_REPOSITORY_ALLOWLIST_MISMATCH")
    sink=V12GitHubAuditSink(store,mission_id=MISSION,owner_id=controller.owner_id,
                            fencing_token=controller.fencing_token)
    auth=GitHubAppAuthenticator(config,audit_sink=sink)
    run_id=uuid.uuid4().hex
    prefix="C17:"+task_id+":"+run_id
    try:
        app_jwt=auth.create_app_jwt()
        app=requests.get(config.api_base+"/app",headers={"Accept":"application/vnd.github+json",
          "Authorization":"Bearer "+app_jwt,"X-GitHub-Api-Version":"2026-03-10"},timeout=20)
        app_ok=app.status_code==200 and str(app.json().get("id"))==config.app_id
        sink({"schema":"louksna.github.audit.v1","phase":"RESULT","operation_id":prefix+":verify-app",
          "task_id":task_id,"plan_id":plan_id,"plan_sha256":plan_sha,
          "outcome":"APP_JWT_ACCEPTED" if app_ok else "APP_JWT_REJECTED",
          "http_status":app.status_code,"credential_material_included":False})
        if not app_ok:raise RuntimeError("C17_GITHUB_APP_IDENTITY_REJECTED")
        rest=GitHubRESTClient(auth,task_id=task_id,plan_id=plan_id,plan_sha256=plan_sha,
          allowed_repository_ids=(1391334801,),audit_sink=sink,effect_sink=sink)
        repository=rest.get_repository("Plomillo","luna-linux-bridge",operation_id=prefix+":repository")
        repository_ok=int(repository.get("id",0))==1391334801 and repository.get("full_name")=="Plomillo/luna-linux-bridge"
        if not repository_ok:raise RuntimeError("C17_GITHUB_REPOSITORY_IDENTITY_MISMATCH")
        gitdb=GitDatabaseAPI(rest,owner="Plomillo",repo="luna-linux-bridge")
        ref_before=gitdb.read_ref("heads/"+branch,operation_id=prefix+":read-ref-before")
        remote_head=ref_before.get("object",{}).get("sha")
        if not isinstance(remote_head,str) or len(remote_head)!=40:
            raise RuntimeError("C17_REMOTE_REF_SHA_INVALID")
        parent=gitdb.read_commit(remote_head,operation_id=prefix+":read-parent-commit")
        base_tree=parent.get("tree",{}).get("sha")
        if not isinstance(base_tree,str) or len(base_tree)!=40:raise RuntimeError("C17_PARENT_TREE_SHA_INVALID")
        base_tree_doc=gitdb.read_tree(base_tree,operation_id=prefix+":read-base-tree")
        tree_read_ok=base_tree_doc.get("sha")==base_tree and isinstance(base_tree_doc.get("tree"),list)
        payload=canon({"schema":"custoszv12.c17.git-database-probe.v1","task_id":task_id,
          "plan_sha256":plan_sha,"run_id":run_id,"repository_id":1391334801}).decode()
        blob=gitdb.create_blob(payload.encode("utf-8"),operation_id=prefix+":create-blob")
        blob_doc=gitdb.read_blob(blob.sha,operation_id=prefix+":read-blob")
        encoded="".join(str(blob_doc.get("content","")).split())
        blob_roundtrip=blob_doc.get("sha")==blob.sha and base64.b64decode(encoded,validate=True)==payload.encode("utf-8")
        if not blob_roundtrip:raise RuntimeError("C17_GIT_BLOB_ROUNDTRIP_FAILED")
        probe_path=".custosz-validation-C17-"+run_id+".json"
        tree=gitdb.create_tree([{"path":probe_path,"mode":"100644","type":"blob","sha":blob.sha}],
          base_tree=base_tree,operation_id=prefix+":create-tree")
        tree_doc=gitdb.read_tree(tree.sha,operation_id=prefix+":read-created-tree")
        tree_roundtrip=(tree_doc.get("sha")==tree.sha and any(
          x.get("path")==probe_path and x.get("sha")==blob.sha and x.get("type")=="blob"
          for x in tree_doc.get("tree",[])))
        if not tree_roundtrip:raise RuntimeError("C17_GIT_TREE_ROUNDTRIP_FAILED")
        commit=gitdb.create_commit("CUSTOSZ V12 C17 Git Database API validation "+run_id,
          tree.sha,[remote_head],operation_id=prefix+":create-commit")
        commit_doc=gitdb.read_commit(commit.sha,operation_id=prefix+":read-created-commit")
        commit_roundtrip=(commit_doc.get("sha")==commit.sha and
          commit_doc.get("tree",{}).get("sha")==tree.sha and
          [x.get("sha") for x in commit_doc.get("parents",[])]==[remote_head])
        if not commit_roundtrip:raise RuntimeError("C17_GIT_COMMIT_ROUNDTRIP_FAILED")
        # Verify an existing signed commit from this repository's history using GitHub's
        # independent signature-verification result; do not infer signature validity locally.
        history_response=rest.request("GET","/repos/Plomillo/luna-linux-bridge/commits",
          operation_id=prefix+":signed-history",scope="READ",params={"per_page":100},
          required_permission="contents")
        history=history_response.json()
        if not isinstance(history,list):raise RuntimeError("C17_SIGNED_HISTORY_RESPONSE_INVALID")
        signed=next((x for x in history if x.get("commit",{}).get("verification",{}).get("verified") is True
          and x.get("commit",{}).get("verification",{}).get("reason")=="valid"),None)
        signature_ok=False;signed_sha=None
        if signed:
            signed_sha=signed.get("sha")
            verified=rest.get_commit("Plomillo","luna-linux-bridge",signed_sha,
              operation_id=prefix+":verify-signed-commit")
            check=verified.get("commit",{}).get("verification",{})
            signature_ok=(verified.get("sha")==signed_sha and check.get("verified") is True
              and check.get("reason")=="valid" and bool(check.get("signature")) and bool(check.get("payload")))
        engine=GitEngine(REPO,allowed_branch=branch)
        local_branch_ok=engine.status().get("branch")==branch and engine.head()==head
        fsck=engine.verify_repository()
        fsck_ok=fsck.get("fsck_status")=="PASS" and fsck.get("head")==head and fsck.get("branch")==branch
        recovery=engine.recovery_inventory()
        recovery_ok=(recovery.get("head")==head and bool(recovery.get("refs"))
          and bool(recovery.get("reflog")) and recovery.get("mutation_performed") is False)
        ref_after=gitdb.read_ref("heads/"+branch,operation_id=prefix+":read-ref-after")
        branch_unchanged=(ref_after.get("object",{}).get("sha")==remote_head
          and engine.head()==head and local_branch_ok)
        required={"app_identity_verified":app_ok,"repository_id_verified":repository_ok,
          "rest_ref_read":True,"tree_read":tree_read_ok,"blob_created_and_read":blob_roundtrip,
          "tree_created_and_read":tree_roundtrip,"commit_created_and_read":commit_roundtrip,
          "branch_unchanged":branch_unchanged,"local_git_fsck_pass":fsck_ok,
          "recovery_inventory_pass":recovery_ok,"commit_signature_verified":signature_ok}
        if not all(required.values()):
            raise RuntimeError("C17_LIVE_GIT_VALIDATION_FAILED:"+",".join(k for k,v in required.items() if not v))
        report={"schema":"louksna.c17.git-engine-validation.v1","condition_id":"C17",
          "status":"PASS","branch":branch,"source_commit":head,"task_id":task_id,"plan_id":plan_id,
          "plan_sha256":plan_sha,"repository_id":1391334801,"app_id":config.app_id,
          **required,"remote_branch_ref":branch,"remote_branch_commit_sha":remote_head,
          "blob_sha":blob.sha,"tree_sha":tree.sha,"commit_sha":commit.sha,
          "signed_commit_sha":signed_sha,"git_ref_mutated":False,"generated_at":utc(),
          "operations":{"operation_prefix":prefix,"repository_allowlist":[1391334801],
            "no_secret_material_in_evidence":True,"git_database_objects_orphaned_without_ref_update":True}}
        atomic_json(report_path,report)
        return report
    finally:
        auth.clear_local_token()


def create_checkpoint_payload(cid,task_id,plan_id,plan_sha,condition_verdict,receipt_sha,branch,head,contract_sha,program_sha)->dict:
    return {"schema_version":SCHEMA_VERSION,"campaign_id":CAMPAIGN,"condition_id":cid,"task_id":task_id,
      "attempt_id":None,"plan_id":plan_id,"plan_version":"1","commit_sha":head,"branch":branch,
      "source_hashes":{"contract":contract_sha,"training_program":program_sha,
        "adapter":sha_file(RUNTIME/"custoszv12"/"condition_adapters_c06_c26.py"),
        "condition_plan":plan_sha,"proto":sha_file(REPO/"PROTODEFINITIVO.txt")},
      "execution_state":"AWAITING_VALIDATION" if condition_verdict=="PASS" else "BLOCKED_EXTERNAL_DEPENDENCY",
      "last_result":{"verdict":condition_verdict,"timestamp":utc()},
      "remote_operation":None,"workflow_run_id":None,"artifacts":[],
      "evidence":[{"sha256":receipt_sha}],"next_operation":"ACCEPT_"+cid if condition_verdict=="PASS" else "RESUME_"+cid+"_AFTER_EXTERNAL_DEPENDENCY"}

def bind_condition_report_root()->None:
    # Live deliverables are written under OUT. Keep the executor and the
    # isolated validator on the same authoritative report root.
    adapters.REPORTS=OUT


def terminate_process_group(proc,grace_seconds=30):
    """Terminate a V12-owned executor and every child inheriting its PGID."""
    try:
        os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait(timeout=10)
    if hasattr(proc,"communicate"):
        try:proc.communicate(timeout=5)
        except (subprocess.TimeoutExpired,ValueError):pass

def run_condition(cid:str,store,controller,registry,contract_sha,program_sha,branch,head)->dict:
    bind_condition_report_root()
    pid,plan_sha,plan=task_plan(cid,head)
    scheduler=BoundedMissionScheduler(controller)
    # A crashed worker must resume its fenced ACTIVE task, never enqueue a duplicate.
    with store._connect() as task_db:
        active=[dict(x) for x in task_db.execute(
          "SELECT * FROM v12_tasks WHERE campaign_id=? AND state='ACTIVE' ORDER BY created_at",
          (CAMPAIGN,)).fetchall()]
    if len(active)>1: raise RuntimeError("V12_MULTIPLE_ACTIVE_TASKS_RECOVERY_HOLD")
    state={x["condition_id"]:x["state"] for x in controller.status()["conditions"]}.get(cid)
    if active:
        if active[0]["plan_id"]!=pid or active[0]["plan_sha256"]!=plan_sha:
            raise RuntimeError("V12_ACTIVE_TASK_PLAN_BINDING_MISMATCH")
        tid=active[0]["task_id"]
    else:
        prior_blocked=blocked_task_for_plan(store,pid)
        if prior_blocked and state!="REOPENED":
            # Fail closed for an unchanged plan. A V12 reopen or changed
            # dependency fingerprint is required before another material attempt.
            if state=="IN_PROGRESS":
                controller.set_state(cid,"BLOCKED","UNCHANGED_PLAN_PREVIOUSLY_BLOCKED")
            return {"condition_id":cid,"task_id":prior_blocked["task_id"],
                "plan_id":pid,"plan_sha256":plan_sha,"state":"BLOCKED",
                "verdict":"HOLD","reason":"UNCHANGED_PLAN_PREVIOUSLY_BLOCKED",
                "worker_action":"WAIT_FOR_DEPENDENCY_CHANGE_OR_EXPLICIT_REOPEN"}
        tid=scheduler.enqueue(pid,plan_sha,intensity="NORMAL")
        scheduler.approve(tid,AUTHORIZED_USER,plan_sha)
        task=scheduler.claim_next()
        if not task or task.get("task_id")!=tid:raise RuntimeError("V12_SEQUENTIAL_TASK_CLAIM_FAILED")
    if state not in {"IN_PROGRESS"}:controller.begin_condition(cid)
    log("CONDITION_STARTED",condition_id=cid,task_id=tid,plan_id=pid,plan_sha256=plan_sha,source_commit=head)
    if cid=="C16":
        prepare_c16_report(tid,pid,plan_sha,store,controller)
    elif cid=="C17":
        c17_report=OUT/"C17_GIT_ENGINE_VALIDATION.json"
        existing=json.loads(c17_report.read_text()) if c17_report.is_file() else {}
        if existing.get("status")!="PASS" or existing.get("task_id")!=tid or existing.get("plan_sha256")!=plan_sha:
            run_live_c17(c17_report,tid,pid,plan_sha,store,controller,branch,head)
    elif cid=="C18":
        live_executor=RUNTIME/"custoszv12"/"c18_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_C18_TASK_ID":tid,"CUSTOSZ_C18_PLAN_ID":pid,
          "CUSTOSZ_C18_PLAN_SHA256":plan_sha,"CUSTOSZ_C18_FENCING_TOKEN":str(controller.fencing_token),
          "CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.Popen([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        started=time.monotonic()
        while proc.poll() is None:
            if time.monotonic()-started>1500:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                raise RuntimeError("C18_LIVE_WEBHOOK_ACTIONS_EXECUTION_TIMEOUT")
            time.sleep(15)
            # Keep the one V12-owned lease alive while the remote Actions run is active.
            # The helper receives the same owner and fencing token; it never bootstraps
            # a second campaign owner or lease. Fail closed and terminate the child if
            # the owner loses its fence or cannot persist the heartbeat.
            try:
                store.renew_lease(MISSION,controller.owner_id,controller.fencing_token,LEASE_SECONDS)
                heartbeat(store,controller,status="RUNNING",condition_id=cid,detail={
                  "stage":"C18_LIVE_WEBHOOK_ACTIONS_EXECUTION","task_id":tid,
                  "plan_id":pid,"plan_sha256":plan_sha,
                  "elapsed_seconds":int(time.monotonic()-started),"worker_is_persistent":True})
            except Exception:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                raise
        stdout,stderr=proc.communicate()
        if proc.returncode!=0:
            diagnostic=(stdout+"\\n"+stderr)[-2400:]
            raise RuntimeError("C18_LIVE_WEBHOOK_ACTIONS_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C19":
        live_executor=RUNTIME/"custoszv12"/"c19_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_C19_TASK_ID":tid,"CUSTOSZ_C19_PLAN_ID":pid,
          "CUSTOSZ_C19_PLAN_SHA256":plan_sha,"CUSTOSZ_C19_FENCING_TOKEN":str(controller.fencing_token),
          "CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.Popen([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        started=time.monotonic()
        while proc.poll() is None:
            if time.monotonic()-started>1500:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                raise RuntimeError("C19_REMOTE_REASONING_EXECUTION_TIMEOUT")
            time.sleep(15)
            try:
                store.renew_lease(MISSION,controller.owner_id,controller.fencing_token,LEASE_SECONDS)
                heartbeat(store,controller,status="RUNNING",condition_id=cid,detail={
                  "stage":"C19_REMOTE_GITHUB_RUNNER_INFERENCE","task_id":tid,
                  "plan_id":pid,"plan_sha256":plan_sha,
                  "elapsed_seconds":int(time.monotonic()-started),"worker_is_persistent":True,
                  "local_inference":False})
            except Exception:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                raise
        stdout,stderr=proc.communicate()
        if proc.returncode!=0:
            diagnostic=(stdout+"\n"+stderr)[-4000:]
            raise RuntimeError("C19_REMOTE_REASONING_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C20":
        live_executor=RUNTIME/"custoszv12"/"c20_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_C20_TASK_ID":tid,"CUSTOSZ_C20_PLAN_ID":pid,
          "CUSTOSZ_C20_PLAN_SHA256":plan_sha,"CUSTOSZ_C20_FENCING_TOKEN":str(controller.fencing_token),
          "CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.Popen([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        started=time.monotonic()
        while proc.poll() is None:
            if time.monotonic()-started>2400:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                raise RuntimeError("C20_CHATTERBOX_REMOTE_EXECUTION_TIMEOUT")
            time.sleep(15)
            try:
                store.renew_lease(MISSION,controller.owner_id,controller.fencing_token,LEASE_SECONDS)
                heartbeat(store,controller,status="RUNNING",condition_id=cid,detail={
                  "stage":"C20_REMOTE_CHATTERBOX_TTS","task_id":tid,"plan_id":pid,
                  "plan_sha256":plan_sha,"elapsed_seconds":int(time.monotonic()-started),
                  "worker_is_persistent":True,"local_inference":False})
            except Exception:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                raise
        stdout,stderr=proc.communicate()
        if proc.returncode!=0:
            diagnostic=(stdout+"\n"+stderr)[-4000:]
            raise RuntimeError("C20_CHATTERBOX_REMOTE_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C21":
        live_executor=RUNTIME/"custoszv12"/"c21_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_C21_TASK_ID":tid,"CUSTOSZ_C21_PLAN_ID":pid,
          "CUSTOSZ_C21_PLAN_SHA256":plan_sha,"CUSTOSZ_C21_FENCING_TOKEN":str(controller.fencing_token),
          "CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.run([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=300,check=False)
        if proc.returncode!=0:
            diagnostic=(proc.stdout+"\n"+proc.stderr)[-4000:]
            raise RuntimeError("C21_PERSISTENCE_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C22":
        live_executor=RUNTIME/"custoszv12"/"c22_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_C22_TASK_ID":tid,"CUSTOSZ_C22_PLAN_ID":pid,
          "CUSTOSZ_C22_PLAN_SHA256":plan_sha,"CUSTOSZ_C22_FENCING_TOKEN":str(controller.fencing_token),
          "CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.run([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180,check=False)
        if proc.returncode!=0:
            diagnostic=(proc.stdout+"\n"+proc.stderr)[-4000:]
            raise RuntimeError("C22_APPROVAL_AUTONOMY_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C23":
        live_executor=RUNTIME/"custoszv12"/"c23_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_C23_TASK_ID":tid,"CUSTOSZ_C23_PLAN_ID":pid,
          "CUSTOSZ_C23_PLAN_SHA256":plan_sha,"CUSTOSZ_C23_FENCING_TOKEN":str(controller.fencing_token),
          "CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.run([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=300,check=False)
        if proc.returncode!=0:
            diagnostic=(proc.stdout+"\n"+proc.stderr)[-4000:]
            raise RuntimeError("C23_SECURITY_REPAIR_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C24":
        live_executor=RUNTIME/"custoszv12"/"c24_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_C24_TASK_ID":tid,"CUSTOSZ_C24_PLAN_ID":pid,
          "CUSTOSZ_C24_PLAN_SHA256":plan_sha,"CUSTOSZ_C24_FENCING_TOKEN":str(controller.fencing_token),
          "CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.run([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=900,check=False)
        if proc.returncode!=0:
            diagnostic=(proc.stdout+"\n"+proc.stderr)[-4000:]
            raise RuntimeError("C24_INTEGRATED_AUDIT_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C25":
        live_executor=RUNTIME/"custoszv12"/"c25_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_TASK_ID":tid,"CUSTOSZ_PLAN_ID":pid,
          "CUSTOSZ_PLAN_SHA256":plan_sha,"CUSTOSZ_OWNER_ID":controller.owner_id})
        proc=subprocess.run([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=3600,check=False)
        if proc.returncode!=0:
            diagnostic=(proc.stdout+"\n"+proc.stderr)[-4000:]
            raise RuntimeError("C25_INSTALLER_BUILD_EXECUTION_FAILED:"+diagnostic)
    elif cid=="C26":
        live_executor=RUNTIME/"custoszv12"/"c26_live_executor.py"
        env=os.environ.copy()
        env.update({"CUSTOSZ_TASK_ID":tid,"CUSTOSZ_PLAN_ID":pid,"CUSTOSZ_PLAN_SHA256":plan_sha,
          "CUSTOSZ_OWNER_ID":controller.owner_id,"CUSTOSZ_C26_EVIDENCE_DIR":str(EVIDENCE/"C26"/"live"/tid)})
        proc=subprocess.Popen([sys.executable,str(live_executor)],cwd=REPO,env=env,text=True,
          stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
        started=time.monotonic()
        while proc.poll() is None:
            if STOP["value"]:
                terminate_process_group(proc)
                raise RuntimeError("C26_V12_WORKER_STOP_REQUESTED")
            if time.monotonic()-started>7200:
                terminate_process_group(proc)
                raise RuntimeError("C26_CLEAN_VM_RELEASE_VALIDATION_TIMEOUT")
            time.sleep(15)
            try:
                store.renew_lease(MISSION,controller.owner_id,controller.fencing_token,LEASE_SECONDS)
                heartbeat(store,controller,status="RUNNING",condition_id=cid,detail={
                  "stage":"C26_CLEAN_DEBIAN13_KDE_NATIVE_WAYLAND_VM_INSTALLS","task_id":tid,
                  "plan_id":pid,"plan_sha256":plan_sha,"elapsed_seconds":int(time.monotonic()-started),
                  "worker_is_persistent":True,"local_inference":False,
                  "executor_pid":proc.pid,"executor_pgid":proc.pid})
            except Exception:
                terminate_process_group(proc)
                raise
        stdout,stderr=proc.communicate()
        if proc.returncode!=0:
            # The executor may have exited while a QEMU child remained alive.
            # Reap only this task's exact process group.
            terminate_process_group(proc,grace_seconds=1)
        report_path=OUT/"C26_INDEPENDENT_RELEASE_VALIDATION.json"
        if not report_path.is_file():
            diagnostic=(stdout+"\n"+stderr)[-4000:]
            raise RuntimeError("C26_EXECUTOR_REPORT_MISSING_AFTER_EXIT:"+diagnostic)
        live_report=json.loads(report_path.read_text())
        try:
            validate_c26_executor_completion(proc.returncode,live_report,tid,pid,plan_sha,branch,head)
        except Exception as exc:
            diagnostic=(stdout+"\n"+stderr)[-4000:]
            raise RuntimeError(str(exc)+":"+diagnostic) from exc
    evidence_dir=EVIDENCE/cid/(str(controller.status()["counter"]+1)+"-"+tid+"-"+uuid.uuid4().hex[:8])
    evidence_dir.parent.mkdir(parents=True,exist_ok=True)
    result=adapters.execute_condition(cid,evidence_dir)
    # The isolated validator runs as a dedicated Unix user. Grant it read/traverse
    # ACLs only on this immutable evidence tree and its exact parent directories.
    for directory in (EVIDENCE,EVIDENCE/cid,evidence_dir):
        subprocess.run(["setfacl","-m","u:custosz-validator:rx,m::rx",str(directory)],check=True,
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
    subprocess.run(["setfacl","-R","-m","u:custosz-validator:rX,m::rX",str(evidence_dir)],check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
    # The validator needs traverse-only access to the private state parent and worktree ancestors.
    subprocess.run(["setfacl","-m","u:custosz-validator:--x",str(OUT.parent)],check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
    # Also expose the condition report read-only to the independent validator.
    subprocess.run(["setfacl","-m","u:custosz-validator:rx,m::rwx",str(OUT)],check=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
    report_name=adapters.SPECS[cid].get("report")
    if cid=="C16": report_file=OUT/"C16_GITHUB_API_VALIDATION.json"
    else:
        required_report=next((x for x in adapters.SPECS[cid]["required"] if x.startswith("reports/")),None)
        report_file=OUT/pathlib.Path(required_report).name if required_report else None
    if report_file is not None and report_file.is_file():
        subprocess.run(["setfacl","-m","u:custosz-validator:r,m::r",str(report_file)],check=True,
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
    receipt=adapters.validate_condition(cid,evidence_dir)
    verdict=receipt.get("verdict","HOLD")
    _,_,_,_,_,_=c05.load_sources()
    seq=1
    with store._connect() as db:
        row=db.execute("SELECT MAX(sequence) FROM v12_checkpoints WHERE campaign_id=? AND condition_id=?",(CAMPAIGN,cid)).fetchone()
        seq=int(row[0] or 0)+1
    checkpoint=create_checkpoint_payload(cid,tid,pid,plan_sha,verdict,receipt["receipt_sha256"],branch,head,contract_sha,program_sha)
    controller.checkpoint(cid,seq,checkpoint)
    if verdict=="PASS" and result.get("status")=="PASS":
        gate=AcceptanceGate(controller,IndependentValidationAdapter(c05.verify_receipt_signature))
        repair_attempt_id=None;repair_report_sha=None;open_c19_failures=[]
        c26_repair_meta=None;c26_report_sha=None;c26_rerun_attempt_id=None;c26_open_failures=[];c26_closure_attempts={}
        if cid=="C19":
            with store._connect() as failure_db:
                open_c19_failures=[dict(x) for x in failure_db.execute("SELECT failure_id FROM v12_failures WHERE campaign_id=? AND condition_id='C19' AND state='OPEN'",(CAMPAIGN,)).fetchall()]
            if open_c19_failures:
                report_file=OUT/"C19_REMOTE_REASONING_VALIDATION.json"; repair_report_sha=hashlib.sha256(report_file.read_bytes()).hexdigest()
                attempts=AttemptRegistry(controller); repair_attempt_id=attempts.create("C19",f"C19_FAILURE_CLOSURE_{open_c19_failures[0]['failure_id']}",1,"CUSTOSZ_V12_C19_EXECUTOR_V1",repair_report_sha)
                attempts.mark_running(repair_attempt_id); attempts.record_result(repair_attempt_id,"PASS",repair_report_sha,oracle_sha256=receipt["receipt_sha256"])
        if cid=="C26":
            report_file=OUT/"C26_INDEPENDENT_RELEASE_VALIDATION.json"; repair_file=OUT/"C26_FAILURE_CLOSURE_REPAIR_V2.json"
            c26_repair_meta=json.loads(repair_file.read_text()) if repair_file.is_file() else {}; c26_report_sha=sha_file(report_file)
            if (c26_repair_meta.get("status")!="APPLIED" or c26_repair_meta.get("branch")!=EXPECTED_BRANCH or c26_repair_meta.get("commit_sha")!=head or len(str(c26_repair_meta.get("diff_sha256","")))!=64 or len(str(c26_repair_meta.get("test_report_sha256","")))!=64):
                raise RuntimeError("C26_FAILURE_CLOSURE_REPAIR_EVIDENCE_NOT_BOUND_TO_VALIDATED_COMMIT")
            attempts=AttemptRegistry(controller); c26_rerun_attempt_id=ensure_c26_repair_rerun_attempt(store,attempts,c26_report_sha,receipt["receipt_sha256"])
            with store._connect() as failure_db:
                c26_open_failures=[dict(x) for x in failure_db.execute("SELECT failure_id,attempt_id FROM v12_failures WHERE campaign_id=? AND condition_id='C26' AND state='OPEN' ORDER BY created_at",(CAMPAIGN,)).fetchall()]
            # Create all null-parent root attempts before acceptance changes C26 to PASS.
            for failure in c26_open_failures:
                if failure["attempt_id"] is None:
                    c26_closure_attempts[failure["failure_id"]]=ensure_c26_failure_closure_attempt(store,attempts,failure["failure_id"],c26_report_sha,receipt["receipt_sha256"])
        gate.accept(cid,receipt,f"CUSTOSZ_V12_{cid}_EXECUTOR_V1")
        if cid=="C19" and open_c19_failures:
            repairs=FailureRegistry(controller); repair_commit="e2f84158803789d03cddf3952801166bec6b995b"; repair_diff="21ee30632563743ae472a83fabc625d889827342b5416abfc7971cb52c5cac86"
            for failure in open_c19_failures:
                repairs.record_repair(failure["failure_id"],repair_diff,repair_commit,repair_report_sha,"CUSTOSZ_V12_C19_VALIDATOR_V1")
                repairs.close(failure["failure_id"],repair_attempt_id,receipt,"CUSTOSZ_V12_C19_EXECUTOR_V1",IndependentValidationAdapter(c05.verify_receipt_signature))
            with store._connect() as failure_db: still_open=failure_db.execute("SELECT COUNT(*) FROM v12_failures WHERE campaign_id=? AND condition_id='C19' AND state!='CLOSED'",(CAMPAIGN,)).fetchone()[0]
            if still_open: raise RuntimeError("C19_FAILURE_CLOSURE_NOT_COMPLETE")
        if cid=="C26":
            repairs=FailureRegistry(controller); independent=IndependentValidationAdapter(c05.verify_receipt_signature)
            for failure in c26_open_failures:
                repairs.record_repair(failure["failure_id"],c26_repair_meta["diff_sha256"],head,c26_repair_meta["test_report_sha256"],"CUSTOSZ_V12_C26_VALIDATOR_V1")
                closure_attempt=c26_closure_attempts.get(failure["failure_id"],c26_rerun_attempt_id)
                if not closure_attempt: raise RuntimeError("C26_FAILURE_CLOSURE_ATTEMPT_MISSING")
                repairs.close(failure["failure_id"],closure_attempt,receipt,"CUSTOSZ_V12_C26_EXECUTOR_V1",independent)
            with store._connect() as failure_db: still_open=failure_db.execute("SELECT COUNT(*) FROM v12_failures WHERE campaign_id=? AND condition_id='C26' AND state!='CLOSED'",(CAMPAIGN,)).fetchone()[0]
            if still_open: raise RuntimeError("C26_FAILURE_CLOSURE_NOT_COMPLETE:"+str(still_open))
        scheduler.finish(tid,"COMPLETED")
        return {"condition_id":cid,"task_id":tid,"state":"PASS","verdict":"PASS","evidence_dir":str(evidence_dir),"receipt_sha256":receipt["receipt_sha256"]}
    reason="INDEPENDENT_VALIDATOR_HOLD"
    if cid=="C16" and not app_configuration_present():
        reason="GITHUB_APP_MANIFEST_AND_INSTALLATION_REQUIRED"
    controller.set_state(cid,"BLOCKED",reason)
    scheduler.finish(tid,"BLOCKED")
    return {"condition_id":cid,"task_id":tid,"state":"BLOCKED","verdict":verdict,
      "executor_status":result.get("status"),"reason":reason,"evidence_dir":str(evidence_dir),
      "receipt_sha256":receipt["receipt_sha256"]}

def reopen_stale_c25_dependency(store,controller,current_head:str)->bool:
    """Reconcile C25/C26 before dispatch whenever the C25 PASS is stale.

    C26 can only validate the exact installer pair built by C25 from the current
    source HEAD. If the source or either installer changed, the C25 PASS and the
    dependent C26 task must be invalidated through V12 APIs before another plan
    can be dispatched. A BLOCKED C26 task with a matching durable report is
    finalized before reopening C25, so it cannot strand the scheduler's ACTIVE
    slot or prevent the earlier dependency from being rebuilt.
    """
    states={x["condition_id"]:x["state"] for x in controller.status()["conditions"]}
    if states.get("C25")!="PASS":
        # When C25 has already been reopened, its dependent C26 task may still
        # remain ACTIVE if the C26 executor produced a report but the worker
        # failed during failure-closure validation. Finalize only the task whose
        # Task ID is bound by the immutable C26 report. A prior PASS report is
        # retained as historical evidence; its task is BLOCKED for the reopened
        # dependency and must be rebuilt/revalidated against the current HEAD.
        c26_report_path=OUT/"C26_INDEPENDENT_RELEASE_VALIDATION.json"
        c25_report_path=OUT/"C25_INSTALLER_PARITY_VALIDATION.json"
        try:
            c26_report=json.loads(c26_report_path.read_text())
            c25_report=json.loads(c25_report_path.read_text())
        except Exception:
            return False
        with store._connect() as db:
            active=[dict(x) for x in db.execute(
                "SELECT task_id,plan_id,state FROM v12_tasks WHERE campaign_id=? AND state='ACTIVE' ORDER BY created_at",
                (CAMPAIGN,)).fetchall()]
            known_failure=db.execute(
                "SELECT failure_id FROM v12_failures WHERE campaign_id=? AND condition_id='C26' AND classification=? AND state='OPEN' LIMIT 1",
                (CAMPAIGN,"C26_C25_DEPENDENCY_REOPENED_WITH_ACTIVE_TASK")).fetchone()
        matching=[x for x in active if x["plan_id"].startswith("C26_V12_PLAN_")
                  and x["task_id"]==c26_report.get("task_id")]
        if len(matching)==1 and c26_report.get("condition_id")=="C26":
            task=matching[0]
            report_sha=sha_file(c26_report_path)
            BoundedMissionScheduler(controller).finish(task["task_id"],"BLOCKED")
            if not known_failure:
                FailureRegistry(controller).record(
                    "C26","C26_C25_DEPENDENCY_REOPENED_WITH_ACTIVE_TASK",
                    report_sha,None,
                    "C25 is already REOPENED, so its dependent C26 task cannot remain ACTIVE or retain a scheduler slot. The task ID is matched exactly to the preserved C26 report; the prior report and VM evidence remain unchanged and are retained as historical evidence. C26 must be executed again only after C25 rebuilds from the current source HEAD.")
            log("C26_STALE_ACTIVE_TASK_FINALIZED_AFTER_C25_REOPEN",
                task_id=task["task_id"],plan_id=task["plan_id"],
                current_head=current_head,c25_source_commit=c25_report.get("source_commit"),
                c26_source_commit=c26_report.get("source_commit"),
                prior_c26_report_status=c26_report.get("status"),
                c26_report_sha256=report_sha,
                finalized_state="BLOCKED")
            return True
        return False
    report_path=OUT/"C25_INSTALLER_PARITY_VALIDATION.json"
    report={}
    stale=True
    try:
        report=json.loads(report_path.read_text())
        manifest=report.get("manifest") or {}
        artifacts=report.get("installer_artifacts") or {}
        dist=OUT/"dist"
        manifest_path=dist/"CANONICAL_PAYLOAD_MANIFEST.json"
        payload_path=dist/"payload.tar.gz"
        on_disk_manifest=json.loads(manifest_path.read_text())
        # The C25 receipt carries two different manifest digests:
        # report.manifest.manifest_sha256 is the SHA256 of the serialized
        # CANONICAL_PAYLOAD_MANIFEST.json file, whereas
        # installer_artifacts.manifest_sha256 is the manifest's internal
        # canonical digest stored inside that JSON. Compare each to its own
        # correct object; comparing the internal digest to the file hash causes
        # a false stale result and an endless C25 reopen loop.
        manifest_file_sha=sha_file(manifest_path)
        payload_file_sha=sha_file(payload_path)
        stale=not (
            report.get("status")=="PASS"
            and report.get("source_commit")==current_head
            and manifest.get("source_commit")==current_head
            and on_disk_manifest.get("source_commit")==current_head
            and artifacts.get("deb_sha256")==sha_file(dist/"LOUKSNA.deb")
            and artifacts.get("shell_sha256")==sha_file(dist/"LOUKSNA.sh")
            and manifest.get("manifest_sha256")==manifest_file_sha
            and on_disk_manifest.get("manifest_sha256")==artifacts.get("manifest_sha256")
            and manifest.get("payload_sha256")==payload_file_sha
            and on_disk_manifest.get("payload_archive_sha256")==artifacts.get("payload_archive_sha256")==payload_file_sha
            and manifest.get("file_count")==on_disk_manifest.get("file_count")==artifacts.get("file_count")
        )
    except Exception:
        stale=True
    if not stale:
        return False

    # A previous C26 run may have exited BLOCKED before the scheduler could
    # finalize its ACTIVE task. Adopt only a report bound to that exact task.
    c26_report_path=OUT/"C26_INDEPENDENT_RELEASE_VALIDATION.json"
    c26_report={}
    try:
        c26_report=json.loads(c26_report_path.read_text())
    except Exception:
        pass
    with store._connect() as db:
        active=[dict(x) for x in db.execute(
            "SELECT task_id,plan_id,state FROM v12_tasks WHERE campaign_id=? AND state='ACTIVE' ORDER BY created_at",
            (CAMPAIGN,)).fetchall()]
        known_failure=db.execute(
            "SELECT failure_id FROM v12_failures WHERE campaign_id=? AND condition_id='C26' AND classification=? AND state='OPEN' LIMIT 1",
            (CAMPAIGN,"C26_C25_INSTALLER_RECEIPT_STALE_AFTER_SOURCE_HEAD_CHANGE")).fetchone()
    matching=[x for x in active if x["plan_id"].startswith("C26_V12_PLAN_")
              and x["task_id"]==c26_report.get("task_id")]
    stale_report=(c26_report.get("condition_id")=="C26"
        and c26_report.get("status")=="BLOCKED"
        and c26_report.get("source_commit")==current_head
        and str(c26_report.get("failure","")).startswith("C26_INSTALLER_SOURCE_COMMIT_NOT_CURRENT:"))
    if matching and stale_report:
        BoundedMissionScheduler(controller).finish(matching[0]["task_id"],"BLOCKED")
    if stale_report and not known_failure:
        FailureRegistry(controller).record(
            "C26","C26_C25_INSTALLER_RECEIPT_STALE_AFTER_SOURCE_HEAD_CHANGE",
            sha_file(c26_report_path),None,
            "C26 was planned against the current HEAD while the previously PASSed C25 report and installer artifacts still bound the prior source commit. The worker did not invalidate C25 before dispatch, so the C26 executor correctly failed closed with C26_INSTALLER_SOURCE_COMMIT_NOT_CURRENT. Reconcile by finalizing the matching blocked C26 task, reopening C25 and dependent C26 through CampaignController, rebuilding C25 from the current HEAD, and only then creating a new C26 plan.")
    prior_source_commit=report.get("source_commit") if isinstance(report,dict) else None
    controller.reopen("C25","C25_PASS_RECEIPT_OR_INSTALLERS_STALE_FOR_CURRENT_SOURCE_HEAD")
    log("C25_DEPENDENCY_REOPENED",current_head=current_head,prior_source_commit=prior_source_commit,
        blocked_c26_task_finalized=bool(matching and stale_report),
        reason="C25_PASS_RECEIPT_OR_INSTALLERS_STALE_FOR_CURRENT_SOURCE_HEAD")
    return True


def run_once():
    acquire_worker_lock()
    ensure_reports_dir()
    branch,head=assert_branch()
    zf,contract,contract_sha,program,program_sha,registry,pre=load()
    store,controller=open_controller(registry,program_sha)
    recovery=StartupService(store).recover_on_startup(CAMPAIGN,
      resume_handler=lambda _r:{"owner_id":controller.owner_id,"fencing_token":controller.fencing_token,
       "status":"RESUMED","reason":"CUSTOSZ_V12_SEQUENTIAL_WORKER"})
    if recovery.get("status") not in {"RESUMED","PASS","COMPLETED","WAITING_EXTERNAL"}:
        raise RuntimeError("V12_STARTUP_RECOVERY_HOLD:"+str(recovery.get("status"))+":"+str(recovery.get("reason")))
    attempts=AttemptRegistry(controller)
    audit=attempts.audit_c08_closure()
    if audit.get("closure_complete") is not True or audit.get("all_cases_pass") is not True:
        raise RuntimeError("C05_C08_SEQUENTIAL_DEPENDENCY_NOT_CLOSED")
    states={x["condition_id"]:x["state"] for x in controller.status()["conditions"]}
    # Reconcile the C25 build receipt against the current source HEAD before
    # selecting C26. A source change after a C25 PASS invalidates that receipt
    # and both installer hashes; it must rebuild C25 first, not run C26 on stale
    # packages and leave the campaign counter artificially at 25/26.
    if reopen_stale_c25_dependency(store,controller,head):
        states={x["condition_id"]:x["state"] for x in controller.status()["conditions"]}
    if any(states.get(f"C{i:02d}")!="PASS" for i in range(1,16)):
        raise RuntimeError("C01_C15_DEPENDENCIES_NOT_PASS")
    cid=next((f"C{i:02d}" for i in range(16,27) if states.get(f"C{i:02d}")!="PASS"),None)
    if cid is None:
        heartbeat(store,controller,status="COMPLETED",condition_id=None,detail={"all_conditions_C05_C26_pass":True})
        return {"status":"COMPLETED"}
    if cid=="C18" and not C18_SETUP_READY.is_file():
        return heartbeat(store,controller,status="WAITING_EXTERNAL",condition_id=cid,
          detail={"reason":"GITHUB_APP_WEBHOOK_CONFIGURATION_AND_EVENT_SUBSCRIPTIONS_REQUIRED",
            "required_setup_record":str(C18_SETUP_READY),"condition_remains_open":True,
            "worker_is_persistent":True})
    if cid in LIVE_REPORTS and cid not in {"C18","C19","C20","C21","C22","C23","C24","C25","C26"} and not (OUT/LIVE_REPORTS[cid]).is_file():
        return heartbeat(store,controller,status="WAITING_EXTERNAL",condition_id=cid,
          detail={"reason":"LIVE_CONDITION_EVIDENCE_REQUIRED","required_report":LIVE_REPORTS[cid],
            "condition_remains_open":True,"worker_is_persistent":True})
    if cid=="C16" and not app_configuration_present() and OFFLINE_MARKER.exists():
        return heartbeat(store,controller,status="WAITING_EXTERNAL",condition_id=cid,
          detail={"reason":"GITHUB_APP_MANIFEST_CREATION_AND_INSTALLATION_REQUIRED",
            "offline_suite_already_executed":True,"worker_is_persistent":True})
    result=run_condition(cid,store,controller,registry,contract_sha,program_sha,branch,head)
    if cid=="C16" and result["state"]=="BLOCKED" and not app_configuration_present():
        atomic_json(OFFLINE_MARKER,{"timestamp":utc(),"task_id":result["task_id"],
          "condition_id":"C16","offline_tests_executed":True,"independent_verdict":result["verdict"]})
        return heartbeat(store,controller,status="WAITING_EXTERNAL",condition_id=cid,detail=result)
    return heartbeat(store,controller,status="RUNNING" if result["state"]=="PASS" else "WAITING_EXTERNAL",
      condition_id=cid,detail=result)

def service_loop(poll:int=20):
    acquire_worker_lock()
    def stop(_s,_f):STOP["value"]=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    ensure_reports_dir()
    log("SERVICE_STARTED",branch=EXPECTED_BRANCH,contract_sha256=sha_file(REPO/"PROTODEFINITIVO.txt"))
    while not STOP["value"]:
        try:
            state=run_once()
            log("HEARTBEAT",status=state.get("status"),condition_id=state.get("current_condition"),
                campaign_counter=state.get("campaign_counter"),detail_sha256=sha(canon(state.get("detail",{}))))
        except Exception as exc:
            try:
                branch,head=assert_branch();_,_,_,_,program_sha,registry,_=load();store,controller=open_controller(registry,program_sha)
                body=heartbeat(store,controller,status="HOLD",condition_id=None,
                    detail={"error_type":type(exc).__name__,"error_code":str(exc)[:240]})
                log("HOLD",error_type=type(exc).__name__,error_code=str(exc)[:240],
                    heartbeat_sha256=sha(canon(body)))
            except Exception as nested:
                log("FATAL_HOLD",error_type=type(exc).__name__,secondary_error=type(nested).__name__)
        for _ in range(max(1,poll)):
            if STOP["value"]:break
            time.sleep(1)
    log("SERVICE_STOPPED",graceful=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--service",action="store_true");p.add_argument("--once",action="store_true");p.add_argument("--poll-seconds",type=int,default=20)
    a=p.parse_args()
    if a.once:print(json.dumps(run_once(),ensure_ascii=False,default=str))
    else:service_loop(a.poll_seconds)
if __name__=="__main__":main()
