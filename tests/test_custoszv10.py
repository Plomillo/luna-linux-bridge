from __future__ import annotations
import json, tempfile, threading, unittest
from datetime import datetime, timedelta, timezone
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from custoszv9.crfu.planner import ActionSpec
from custoszv9.crfu.resources import ResourceSnapshot
from custoszv10.crfu.github_lifecycle import HeaderAwareGitHubBridge, PersistentGitHubMissionRuntime, GitHubRequestError

class FakeGitHub:
    def __init__(self):
        self.runs=[]; self.jobs={}; self.post_count=0; self.lose_next_response=False
        self.accept_but_hide_next=False; self.rate_limit_next=False
        self.run_status="completed"; self.run_conclusion="success"; self.lock=threading.RLock()
        owner=self
        class Handler(BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1"
            def log_message(self,*_args): pass
            def _json(self,status,payload,headers=None):
                raw=json.dumps(payload).encode(); self.send_response(status)
                self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(raw)))
                for k,v in (headers or {}).items(): self.send_header(k,v)
                self.end_headers(); self.wfile.write(raw)
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))))
                with owner.lock:
                    owner.post_count+=1
                    if owner.rate_limit_next:
                        owner.rate_limit_next=False
                        self._json(429,{"message":"rate limited"},{"Retry-After":"1","X-RateLimit-Remaining":"0"}); return
                    marker=body.get("inputs",{}).get("custosz_operation_key")
                    if not marker: self._json(422,{"message":"missing marker"}); return
                    run_id=9000+owner.post_count
                    now=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
                    if not owner.accept_but_hide_next:
                        owner.runs.insert(0,{"id":run_id,"display_title":"CUSTOSZ:"+marker,
                            "event":"workflow_dispatch","head_branch":body.get("ref"),"workflow_id":42,
                            "path":".github/workflows/deploy.yml@refs/heads/main","created_at":now})
                    else: owner.accept_but_hide_next=False
                    owner.jobs[run_id]=[{"id":run_id+1,"name":"deploy","status":"completed","conclusion":"success"}]
                    if owner.lose_next_response:
                        owner.lose_next_response=False; self.close_connection=True; return
                self.send_response(204); self.send_header("Content-Length","0"); self.end_headers()
            def do_GET(self):
                parsed=urlparse(self.path); parts=parsed.path.split("/")
                if parsed.path=="/repos/acme/project/actions/runs":
                    q=parse_qs(parsed.query); page=int(q.get("page",["1"])[0]); per=int(q.get("per_page",["100"])[0])
                    with owner.lock: rows=list(owner.runs)
                    start=(page-1)*per; self._json(200,{"total_count":len(rows),"workflow_runs":rows[start:start+per]}); return
                if len(parts)==7 and parts[-2]=="runs":
                    self._json(200,{"id":int(parts[-1]),"status":owner.run_status,"conclusion":owner.run_conclusion}); return
                if len(parts)==8 and parts[-3]=="runs" and parts[-1]=="jobs":
                    run_id=int(parts[-2]); q=parse_qs(parsed.query)
                    page=int(q.get("page",["1"])[0]); per=int(q.get("per_page",["100"])[0])
                    rows=owner.jobs.get(run_id,[]); start=(page-1)*per
                    self._json(200,{"total_count":len(rows),"jobs":rows[start:start+per]}); return
                self._json(404,{"message":"not found"})
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.base_url="http://127.0.0.1:%d"%self.server.server_port
    def close(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=2)

def make_task():
    deadline="2030-01-01T00:00:00Z"
    return {"task_id":"mission-001","mission_id":"mission-001","project_id":"project-test",
        "source_identity":"fixture-source","target_identity":"github:acme/project","source_state_hash":"a"*64,
        "dependency_set":[],"authorized_scope":"github:acme/project/.github/workflows/deploy.yml",
        "required_capabilities":["github.actions.dispatch"],"inputs":{},"preconditions":[],
        "permitted_effects":["workflow_dispatch"],
        "resource_budget":{"ram_required_bytes":1,"ram_reserved_bytes":0,"disk_required_bytes":1,"max_concurrency":1},
        "execution_deadline":deadline,"maximum_planning_budget":8,"maximum_retry_budget":2,
        "acceptance_criteria":["remote workflow completed successfully"],"expected_outputs":["remote_run_id"],
        "validation_strategy":"observe-run-and-all-jobs","evidence_requirements":["sqlite","hash-journal","remote-run"],
        "checkpoint_reference":"local-pre-dispatch","rollback_strategy":"hold-and-manual-reconcile",
        "completion_condition":"remote-run-success","escalation_condition":"ambiguous-remote-effect",
        "authorization_evidence_reference":"auth-ref-001"}

def make_runtime(fake,db):
    bridge=HeaderAwareGitHubBridge(token="test-token"); bridge.API=fake.base_url
    return PersistentGitHubMissionRuntime(db,bridge=bridge,max_pages=5,
        max_reconciliation_seconds=120,max_dispatch_attempts=3)

def call_mission(runtime,auth_ok=True,scope_ok=True):
    operation={"owner":"acme","repo":"project","workflow_id":"42","ref":"main",
        "inputs":{"environment":"test"},"authorization_ref":"auth-ref-001"}
    action=ActionSpec("github-deploy",required_capabilities=("github.actions.dispatch",),
        permitted_effects=("workflow_dispatch",),idempotency="NON_IDEMPOTENT")
    snapshot=ResourceSnapshot(10_000_000_000,10_000_000_000,2,
        datetime.now(timezone.utc).isoformat(),"test-fixture","MEASURED")
    def auth(task):
        return {"status":"PASS" if auth_ok else "DENIED","task_id":task["task_id"]}
    def scope(_request):
        if not scope_ok: return {"status":"DENIED"}
        return {"status":"PASS","owner":"acme","repo":"project","workflow_id":"42","ref":"main",
            "authorization_ref":"auth-ref-001","allowed_operations":["workflow_dispatch"]}
    return runtime.execute_coordinated_mission(make_task(),[action],snapshot,
        available_capabilities={"github.actions.dispatch"},admissible_effects={"workflow_dispatch"},
        authorization_verifier=auth,github_scope_verifier=scope,github_operation=operation,
        github_action_id="github-deploy")

class CUSTOSZV10LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name); self.fake=FakeGitHub()
    def tearDown(self):
        self.fake.close(); self.temp.cleanup()
    def test_01_complete_dispatch_observe_jobs_and_close_mission(self):
        runtime=make_runtime(self.fake,self.root/"mission.sqlite"); result=call_mission(runtime)
        self.assertEqual(result["status"],"COMPLETED",result)
        self.assertEqual(result["operation"]["state"],"REMOTE_SUCCEEDED")
        self.assertTrue(result["operation"]["remote_run_id"]); self.assertEqual(self.fake.post_count,1)
        self.assertEqual(runtime.queue.get("mission-001")["state"],"COMPLETED")
        self.assertEqual(runtime.queue.verify_event_chain()["status"],"PASS")
    def test_02_lost_response_after_remote_acceptance_reconciles_without_redispatch(self):
        self.fake.lose_next_response=True; runtime=make_runtime(self.fake,self.root/"mission.sqlite")
        result=call_mission(runtime); self.assertEqual(result["status"],"COMPLETED",result)
        self.assertEqual(self.fake.post_count,1); self.assertEqual(result["operation"]["attempt_count"],1)
    def test_03_restart_rehydrates_and_resumes_without_new_post(self):
        self.fake.run_status="in_progress"; db=self.root/"mission.sqlite"; first=make_runtime(self.fake,db)
        started=call_mission(first); self.assertEqual(started["status"],"WAITING_FOR_EVENT",started)
        self.assertEqual(self.fake.post_count,1); self.fake.run_status="completed"
        second=make_runtime(self.fake,db); resumed=second.resume_pending()
        self.assertEqual(resumed["status"],"PASS",resumed); self.assertEqual(second.queue.get("mission-001")["state"],"READY")
        finished=call_mission(second); self.assertEqual(finished["status"],"COMPLETED",finished)
        self.assertEqual(self.fake.post_count,1)
    def test_04_repeated_completed_mission_is_idempotent(self):
        runtime=make_runtime(self.fake,self.root/"mission.sqlite")
        self.assertEqual(call_mission(runtime)["status"],"COMPLETED")
        self.assertTrue(call_mission(runtime).get("terminal")); self.assertEqual(self.fake.post_count,1)
    def test_05_ambiguous_dispatch_without_visible_run_never_blindly_retries(self):
        self.fake.lose_next_response=True; self.fake.accept_but_hide_next=True
        runtime=make_runtime(self.fake,self.root/"mission.sqlite"); a=call_mission(runtime); b=call_mission(runtime)
        self.assertEqual(a["status"],"WAITING_FOR_EVENT",a); self.assertEqual(b["status"],"WAITING_FOR_EVENT",b)
        self.assertEqual(self.fake.post_count,1)
        self.assertEqual(runtime.operation_for_mission("mission-001")["state"],"RECONCILIATION_REQUIRED")
    def test_06_scope_denial_prevents_remote_side_effect(self):
        result=call_mission(make_runtime(self.fake,self.root/"mission.sqlite"),scope_ok=False)
        self.assertEqual(result["status"],"DENIED",result); self.assertEqual(self.fake.post_count,0)
    def test_07_task_authorization_denial_prevents_remote_side_effect(self):
        result=call_mission(make_runtime(self.fake,self.root/"mission.sqlite"),auth_ok=False)
        self.assertEqual(result["status"],"DENIED",result); self.assertEqual(self.fake.post_count,0)
    def test_08_rate_limit_retry_is_bounded_after_retry_after(self):
        self.fake.rate_limit_next=True; runtime=make_runtime(self.fake,self.root/"mission.sqlite")
        first=call_mission(runtime); self.assertEqual(first["status"],"WAITING_FOR_EVENT",first)
        self.assertEqual(self.fake.post_count,1)
        with closing(runtime._connect()) as db:
            db.execute("UPDATE github_operations SET retry_after_utc=?",
                ((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat().replace("+00:00","Z"),))
        second=call_mission(runtime); self.assertEqual(second["status"],"COMPLETED",second)
        self.assertEqual(self.fake.post_count,2)
    def test_09_pagination_finds_run_on_second_page(self):
        runtime=make_runtime(self.fake,self.root/"mission.sqlite"); task=make_task()
        operation={"owner":"acme","repo":"project","workflow_id":"42","ref":"main",
            "inputs":{"environment":"test"},"authorization_ref":"auth-ref-001"}
        key,_opid,markers=runtime._operation_identity(task["task_id"],operation)
        now=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
        with self.fake.lock:
            self.fake.runs=[{"id":i+1,"display_title":"unrelated","event":"workflow_dispatch",
                "head_branch":"main","workflow_id":42,"path":".github/workflows/deploy.yml@refs/heads/main",
                "created_at":now} for i in range(100)]
            self.fake.runs.append({"id":9999,"display_title":"CUSTOSZ:"+key,"event":"workflow_dispatch",
                "head_branch":"main","workflow_id":42,"path":".github/workflows/deploy.yml@refs/heads/main","created_at":now})
        stub={"owner":"acme","repo":"project","workflow_id":"42","ref":"main",
            "inputs_json":json.dumps(markers),"authorization_ref":"auth-ref-001",
            "idempotency_key":key,"dispatch_started_at":now}
        self.assertEqual([x["id"] for x in runtime._find_matching_runs(stub)],[9999])
    def test_10_duplicate_remote_matches_require_manual_hold(self):
        runtime=make_runtime(self.fake,self.root/"mission.sqlite"); task=make_task()
        operation={"owner":"acme","repo":"project","workflow_id":"42","ref":"main",
            "inputs":{"environment":"test"},"authorization_ref":"auth-ref-001"}
        key,opid,markers=runtime._operation_identity(task["task_id"],operation)
        runtime._create_operation(task["task_id"],operation,markers,key,opid)
        now=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
        with closing(runtime._connect()) as db:
            db.execute("UPDATE github_operations SET dispatch_started_at=? WHERE operation_id=?",(now,opid))
        runtime._set_operation(opid,"RECONCILIATION_REQUIRED")
        with self.fake.lock:
            self.fake.runs=[{"id":i,"display_title":"CUSTOSZ:"+key,"event":"workflow_dispatch",
                "head_branch":"main","workflow_id":42,"path":".github/workflows/deploy.yml@refs/heads/main",
                "created_at":now} for i in (500,501)]
        outcome=runtime._reconcile(runtime._get_operation(opid))
        self.assertEqual(outcome["state"],"MANUAL_RECONCILIATION_REQUIRED")
        self.assertEqual(self.fake.post_count,0)
    def test_11_checkpoint_tamper_blocks_resume(self):
        self.fake.run_status="in_progress"; db=self.root/"mission.sqlite"; runtime=make_runtime(self.fake,db)
        self.assertEqual(call_mission(runtime)["status"],"WAITING_FOR_EVENT")
        with closing(runtime._connect()) as connection:
            connection.execute("UPDATE github_checkpoints SET payload=?",(b"tampered-checkpoint",))
        recovered=make_runtime(self.fake,db).resume_pending()
        self.assertEqual(recovered["status"],"HOLD",recovered); self.assertEqual(self.fake.post_count,1)
    def test_12_retry_after_is_recorded_without_sleep_inside_worker(self):
        self.fake.rate_limit_next=True; runtime=make_runtime(self.fake,self.root/"mission.sqlite")
        result=call_mission(runtime); self.assertEqual(result["status"],"WAITING_FOR_EVENT",result)
        op=runtime.operation_for_mission("mission-001")
        self.assertEqual(op["state"],"SAFE_RETRY_WAIT"); self.assertIsNotNone(op["retry_after_utc"])
        self.assertEqual(self.fake.post_count,1)


    def test_13_single_persistent_worker_executes_queued_mission(self):
        runtime=make_runtime(self.fake,self.root/"mission.sqlite")
        task=make_task()
        runtime.queue.submit(task)
        action=ActionSpec("github-deploy",required_capabilities=("github.actions.dispatch",),
            permitted_effects=("workflow_dispatch",),idempotency="NON_IDEMPOTENT")
        snapshot=ResourceSnapshot(10_000_000_000,10_000_000_000,2,
            datetime.now(timezone.utc).isoformat(),"worker-test","MEASURED")
        def resolver(_task):
            return {
                "actions":[action],"snapshot":snapshot,
                "available_capabilities":{"github.actions.dispatch"},
                "admissible_effects":{"workflow_dispatch"},
                "authorization_verifier":lambda value: {"status":"PASS","task_id":value["task_id"]},
                "github_scope_verifier":lambda _value: {
                    "status":"PASS","owner":"acme","repo":"project","workflow_id":"42",
                    "ref":"main","authorization_ref":"auth-ref-001",
                    "allowed_operations":["workflow_dispatch"]},
                "github_operation":{"owner":"acme","repo":"project","workflow_id":"42",
                    "ref":"main","inputs":{"environment":"test"},"authorization_ref":"auth-ref-001"},
                "github_action_id":"github-deploy",
            }
        result=runtime.run_worker_once(resolver)
        self.assertEqual(result["status"],"PASS",result)
        self.assertEqual(result["worker"],"CUSTOSZV10_SINGLE_PROCESS")
        self.assertEqual(runtime.queue.get("mission-001")["state"],"COMPLETED")
        self.assertEqual(self.fake.post_count,1)


    def test_14_pagination_cap_never_claims_remote_absence_or_complete_jobs(self):
        runtime=make_runtime(self.fake,self.root/"mission.sqlite")
        runtime.max_pages=1
        now=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
        with self.fake.lock:
            self.fake.runs=[{"id":i+1,"display_title":"unrelated","event":"workflow_dispatch",
                "head_branch":"main","workflow_id":42,"path":".github/workflows/deploy.yml",
                "created_at":now} for i in range(101)]
            self.fake.jobs[7000]=[{"id":i,"status":"completed","conclusion":"success"} for i in range(101)]
        op={"owner":"acme","repo":"project","workflow_id":"42","ref":"main",
            "idempotency_key":"f"*64,"dispatch_started_at":now}
        with self.assertRaises(GitHubRequestError):
            runtime._find_matching_runs(op)
        with self.assertRaises(GitHubRequestError):
            runtime._collect_jobs(op,7000)


    def test_15_existing_remote_run_is_adopted_after_local_sqlite_loss(self):
        runtime=make_runtime(self.fake,self.root/"fresh-mission.sqlite")
        task=make_task()
        operation={"owner":"acme","repo":"project","workflow_id":"42","ref":"main",
            "inputs":{"environment":"test"},"authorization_ref":"auth-ref-001"}
        key,_operation_id,_marker_inputs=runtime._operation_identity(task["task_id"],operation)
        now=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
        run_id=88001
        with self.fake.lock:
            self.fake.runs=[{"id":run_id,"display_title":"CUSTOSZ:"+key,
                "event":"workflow_dispatch","head_branch":"main","workflow_id":42,
                "path":".github/workflows/deploy.yml@refs/heads/main","created_at":now}]
            self.fake.jobs[run_id]=[{"id":run_id+1,"name":"deploy","status":"completed","conclusion":"success"}]
        result=call_mission(runtime)
        self.assertEqual(result["status"],"COMPLETED",result)
        self.assertEqual(result["operation"]["state"],"REMOTE_SUCCEEDED")
        self.assertEqual(result["operation"]["remote_run_id"],run_id)
        self.assertEqual(self.fake.post_count,0)
        self.assertIn("EXISTING_REMOTE_RUN_ADOPTED_BEFORE_REDISPATCH",
                      runtime.journal_path.read_text(encoding="utf-8"))

    def test_16_incomplete_pre_dispatch_scan_blocks_post(self):
        runtime=make_runtime(self.fake,self.root/"mission.sqlite")
        runtime.max_pages=1
        now=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
        with self.fake.lock:
            self.fake.runs=[{"id":i+1,"display_title":"unrelated","event":"workflow_dispatch",
                "head_branch":"main","workflow_id":42,"path":".github/workflows/deploy.yml",
                "created_at":now} for i in range(101)]
        result=call_mission(runtime)
        self.assertEqual(result["status"],"WAITING_FOR_EVENT",result)
        self.assertEqual(self.fake.post_count,0)
        operation=runtime.operation_for_mission("mission-001")
        self.assertEqual(operation["state"],"RECONCILIATION_REQUIRED")
        self.assertEqual(operation["attempt_count"],0)
        self.assertIn("REMOTE_ABSENCE_NOT_PROVEN",operation["last_error_json"])

if __name__=="__main__":
    unittest.main(verbosity=2)
