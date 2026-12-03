"""Independent D11 reference adjudication; does not import the executor."""
from __future__ import annotations

from collections import deque


def _answer(ok: bool, method: str) -> dict:
    return {"ok":bool(ok),"result":"PASS" if ok else "FAIL","method":method}


def _dag(nodes: list[str], edges: list[list[str]]) -> list[str] | None:
    degree={n:0 for n in nodes}; children={n:[] for n in nodes}
    for a,b in edges:
        if a not in degree or b not in degree:
            return None
        children[a].append(b); degree[b]+=1
    q=deque(n for n in nodes if degree[n]==0); out=[]
    while q:
        n=q.popleft(); out.append(n)
        for child in children[n]:
            degree[child]-=1
            if degree[child]==0:q.append(child)
    return out if len(out)==len(nodes) else None



def _parameter_outputs(arguments, invalid):
    if (not isinstance(arguments, list) or len(arguments) != 3
            or any(not isinstance(item, str) or item == "" for item in arguments)
            or len(set(arguments)) != 3 or not isinstance(invalid, str)):
        return None
    invalid_rejected = invalid == "" or any(ch.isspace() for ch in invalid) or not invalid.isalnum()
    return [f"{item}:ok" for item in arguments], invalid_rejected


def _parallel_record(tasks, limit):
    if (not isinstance(tasks, list) or not tasks
            or any(not isinstance(task, str) or task == "" for task in tasks)
            or isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
        return "invalid"
    if len(tasks) != len(set(tasks)):
        return "duplicate"
    observed = min(len(tasks), limit)
    return {"recorded": list(tasks), "max_observed_concurrency": observed, "within_limit": True,
            "individually_recorded": True, "concurrent": observed > 1}


def _backoff_delays(base, factor, attempts, maximum):
    values = (base, factor, attempts, maximum)
    if any(isinstance(value, bool) or not isinstance(value, int) for value in values):
        return None
    if base <= 0 or factor <= 0 or attempts < 1 or maximum <= 0:
        return None
    raw = [base * (factor ** index) for index in range(attempts)]
    capped = [min(value, maximum) for value in raw]
    return capped, any(left != right for left, right in zip(capped, raw))


def _daily_utc_occurrences(anchor, count):
    from datetime import datetime, timedelta, timezone
    if not isinstance(anchor, str) or isinstance(count, bool) or not isinstance(count, int) or count < 1:
        return None
    try:
        instant = datetime.strptime(anchor, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    first = instant.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return [(first + timedelta(days=offset)).strftime("%Y-%m-%dT%H:%M:%SZ") for offset in range(count)]


def _dst_decision(transition, requested_minute, policy, occurrence):
    if policy not in {"explicit-reject", "explicit-fold"}:
        return "reject", "undeclared_dst_policy"
    if isinstance(requested_minute, bool) or not isinstance(requested_minute, int):
        return "reject", "invalid_dst_fixture"
    if transition == "gap" and 120 <= requested_minute < 180 and policy == "explicit-reject":
        return "ok", {"hour_status": "NONEXISTENT", "policy_explicit": True, "scheduled": False, "policy": policy}
    if (transition == "fold" and 60 <= requested_minute < 120 and policy == "explicit-fold"
            and occurrence in {"first", "second"}):
        return "ok", {"hour_status": "DUPLICATED", "policy_explicit": True, "scheduled": True,
                      "occurrence": occurrence, "policy": policy}
    return "reject", "invalid_dst_fixture"


def _reentry_decision(policy, active):
    if policy not in {"allow", "queue", "reject"} or not isinstance(active, bool):
        return None
    if active and policy == "reject":
        return "REJECTED", False, 0
    if active and policy == "queue":
        return "QUEUED", False, 1
    if active and policy == "allow":
        return "ALLOWED", True, 0
    return "ALLOWED", True, 0


def _budget_partition(limit_ram, limit_cpu, tasks):
    if (isinstance(limit_ram, bool) or isinstance(limit_cpu, bool)
            or not isinstance(limit_ram, int) or not isinstance(limit_cpu, int)
            or limit_ram <= 0 or limit_cpu <= 0 or not isinstance(tasks, list) or not tasks):
        return None
    admitted, blocked = [], []
    for task in tasks:
        if not isinstance(task, dict):
            return None
        ram, cpu, task_id = task.get("ram_mb"), task.get("cpu"), task.get("id")
        if (isinstance(ram, bool) or isinstance(cpu, bool) or not isinstance(ram, int)
                or not isinstance(cpu, int) or ram < 0 or cpu < 0
                or not isinstance(task_id, str) or task_id == ""):
            return None
        (admitted if ram <= limit_ram and cpu <= limit_cpu else blocked).append(task_id)
    return admitted, blocked


def orchestration_oracle(arguments: dict, observed: dict) -> dict:
    case=arguments.get("case_id"); variant=arguments.get("variant"); f=arguments.get("fixture")
    if not isinstance(f,dict) or observed.get("case_id")!=case or observed.get("variant")!=variant:
        return _answer(False,"independent source-case and fixture binding")
    if f.get("seed")!=int(case[-4:]):
        return _answer(False,"independent deterministic-seed check")
    if case=="MGL5-INF-0501":
        if f.get("target_kind","directory")!="directory":
            ok=observed.get("rejected") is True and observed.get("reason")=="workspace_path_type_conflict"
        else:
            ok=(observed.get("rejected") is False and observed.get("resource_count")==1
                and observed.get("idempotent") is True and observed.get("created_second") is False
                and observed.get("workspace_kind")=="directory")
        return _answer(ok,"independent idempotent-resource state check")
    if case in {"MGL5-INF-0504","MGL5-INF-0506","MGL5-INF-0507"}:
        nodes=f.get("nodes"); edges=f.get("dependencies")
        if not isinstance(nodes,list) or not isinstance(edges,list):
            return _answer(False,"independent DAG reconstruction")
        order=_dag(nodes,edges)
        if case=="MGL5-INF-0507" and order is None:
            ok=observed.get("rejected") is True and observed.get("reason")=="dependency_cycle" and observed.get("started")==[]
            return _answer(ok,"independent cycle detection before side effects")
        if order is None:
            return _answer(False,"independent DAG reconstruction")
        if case=="MGL5-INF-0504":
            valid=f.get("b_artifact_valid",True)
            ok=(observed.get("rejected") is False and observed.get("execution_order")==order
                and observed.get("b_artifact_valid") is valid and observed.get("c_started") is valid
                and observed.get("b_validated_before_c") is valid)
            return _answer(ok,"independent dependency and artifact-gate evaluation")
        if case=="MGL5-INF-0506":
            withheld=f.get("withhold_predecessor")
            ready=withheld is None
            preds=observed.get("d_predecessors_completed")
            ok=(observed.get("rejected") is False and observed.get("execution_order")==order
                and observed.get("d_started") is ready
                and (set(preds)=={"B","C"} if ready else "C" not in preds))
            return _answer(ok,"independent multi-predecessor completion check")
        ok=observed.get("rejected") is False and observed.get("execution_order")==order and observed.get("cycle_rejected") is False
        return _answer(ok,"independent acyclic workflow ordering")
    if case=="MGL5-INF-0508":
        failures=f.get("failures_before_success"); maximum=f.get("max_attempts")
        if not isinstance(maximum,int) or maximum<1:
            return _answer(False,"independent retry ledger")
        count=min(maximum,(failures+1) if failures is not None else maximum)
        success=failures is not None and failures<maximum
        expected=["FAILED"]*count
        if success: expected[-1]="SUCCESS"
        rows=observed.get("attempts")
        ok=(observed.get("rejected") is False and observed.get("attempt_count")==count
            and [x.get("status") for x in rows]==expected
            and [x.get("attempt") for x in rows]==list(range(1,count+1))
            and observed.get("succeeded") is bool(success))
        return _answer(ok,"independent retry count and attempt-state reconstruction")
    if case=="MGL5-INF-0511":
        timeout=f.get("timeout_seconds"); duration=f.get("task_duration_seconds")
        timed=duration>timeout
        ok=(observed.get("rejected") is False and observed.get("timeout_seconds")==timeout
            and observed.get("task_duration_seconds")==duration
            and observed.get("status")==("TIMED_OUT" if timed else "COMPLETED")
            and observed.get("terminated") is bool(timed)
            and observed.get("timeout_recorded") is bool(timed))
        return _answer(ok,"independent deadline comparison and timeout-state check")

    if case=="MGL5-INF-0512":
        released=f.get("cancel_requested") is True and f.get("cooperative") is True
        resources_released=released or f.get("resource_open") is False
        return _answer(observed.get("status")==("CANCELLED" if released else "RUNNING") and observed.get("cancel_signal_observed") is (f.get("cancel_requested") is True) and observed.get("resources_released") is resources_released and observed.get("worker_alive") is (not released),"independent cooperative-cancellation lifecycle check")
    if case=="MGL5-INF-0513":
        isolated=f.get("cooperative") is False
        return _answer(observed.get("isolated") is isolated and observed.get("terminated_worker")==f.get("worker_id") and observed.get("other_worker_id")==f.get("other_worker_id") and observed.get("other_worker_available") is True,"independent worker-isolation check")
    if case=="MGL5-INF-0514":
        total=f.get("total"); checkpoint=f.get("checkpoint")
        expected=list(range(checkpoint+1,total+1))
        if f.get("corrupt"):
            return _answer(observed.get("rejected") is True and observed.get("reason")=="checkpoint_integrity_mismatch","independent checkpoint integrity rejection")
        ok=(observed.get("rejected") is False and observed.get("checkpoint")==checkpoint and observed.get("total")==total and observed.get("resumed")==expected and observed.get("processed_count")==total and observed.get("unique_count")==total)
        return _answer(ok,"independent checkpoint interval and exactly-once index reconstruction")
    if case=="MGL5-INF-0515":
        import hashlib
        raw=bytes.fromhex(f["checkpoint_hex"]); data=bytearray(raw); data[f.get("corrupt_byte",0)]^=1
        return _answer(observed.get("expected_sha256")==hashlib.sha256(raw).hexdigest() and observed.get("observed_sha256")==hashlib.sha256(bytes(data)).hexdigest() and observed.get("integrity_valid") is False and observed.get("resume_allowed") is False,"independent checkpoint digest recomputation")
    if case=="MGL5-INF-0516":
        count=f.get("job_count"); workers=f.get("worker_count"); rows=observed.get("completed")
        if f.get("duplicate_job"):
            return _answer(observed.get("rejected") is True and observed.get("reason")=="duplicate_job_id","independent duplicate job identity rejection")
        ids=[x.get("job_id") for x in rows] if isinstance(rows,list) else []
        expected=[f"JOB-{i:04d}" for i in range(1,count+1)]
        return _answer(observed.get("submitted")==count and ids==expected and observed.get("completed_count")==count and observed.get("unique_completed")==count and observed.get("duplicate_completions")==0 and all(x.get("worker") in {f"W{i}" for i in range(1,workers+1)} and x.get("status")=="COMPLETED" for x in rows),"independent job identity and completion cardinality")
    if case=="MGL5-INF-0517":
        good=bool(f.get("job_id") and f.get("failed_worker") and f.get("recovery_worker") and f.get("failed_worker")!=f.get("recovery_worker"))
        return _answer(observed.get("job_id")==f.get("job_id") and observed.get("requeued") is good and observed.get("final_worker")==f.get("recovery_worker") and observed.get("final_status")==("COMPLETED" if good else "PENDING"),"independent failed-worker requeue lifecycle")
    if case=="MGL5-INF-0518":
        expired=f.get("lease_expired") is True and f.get("lease_renewed") is False
        return _answer(observed.get("lease_state")==("EXPIRED" if expired else "ACTIVE") and observed.get("eligible_again") is expired and observed.get("confirmation_count")==0 and observed.get("exclusive_completion") is True,"independent lease-expiry and single-confirmation check")
    if case=="MGL5-INF-0519":
        workers=f.get("workers",[])
        return _answer(observed.get("granted")==workers[:1] and observed.get("denied")==workers[1:] and observed.get("active_lease_count")==1 and observed.get("resource")==f.get("exclusive_resource"),"independent exclusive-lease cardinality")
    if case=="MGL5-INF-0520":
        order=_dag(["A","B"],f.get("dependencies",[]))
        failed=f.get("predecessor_failed") is True
        ok=order is not None and observed.get("execution_order")==order and observed.get("dependency_respected") is True and observed.get("arrival_order")==f.get("arrival_order") and observed.get("b_started") is (not failed) and observed.get("started")==(["A"] if failed else order)
        return _answer(ok,"independent dependency order over arrival order")

    if case=="MGL5-INF-0524":
        count=f.get("task_count"); maximum=f.get("max_workers"); rows=observed.get("completed")
        ok=(isinstance(count,int) and isinstance(maximum,int) and isinstance(rows,list) and len(rows)==count
            and observed.get("completed_count")==count and observed.get("max_observed_concurrency")==min(count,maximum)
            and all(row.get("task_id")==i+1 and row.get("worker")==f"W{(i%min(count,maximum))+1}" for i,row in enumerate(rows)))
        return _answer(ok,"independent concurrency ceiling and task-cardinality reconstruction")
    if case=="MGL5-INF-0526":
        jobs=f.get("jobs",[]); cross=f.get("cross_access")
        denied=cross is not None and cross[0]!=cross[1]
        return _answer(observed.get("jobs")==jobs and observed.get("file_owners")=={job:job for job in jobs}
            and observed.get("cross_access_attempted") is (cross is not None) and observed.get("cross_access_denied") is denied
            and observed.get("readable_by_owner") is True and observed.get("altered_foreign_file") is False,
            "independent per-job ownership and cross-directory access check")
    if case=="MGL5-INF-0527":
        return _answer(observed.get("removed")==f.get("owned_temp",[]) and observed.get("foreign_remaining")==f.get("foreign_temp",[])
            and observed.get("evidence_preserved")==f.get("preserve_evidence",[]) and observed.get("failure_recorded") is True,
            "independent owned-temporary cleanup and evidence-preservation check")
    if case=="MGL5-INF-0528":
        secret=f.get("secret")
        text=observed.get("stdout","")+observed.get("stderr","")+observed.get("logs","")
        return _answer(isinstance(secret,str) and secret not in text and observed.get("secret_present_in_output") is False
            and observed.get("redaction_applied") is True,"independent synthetic-secret leakage scan")

    if case=="MGL5-INF-0530":
        authorized=f.get("approval_complete") is True
        return _answer(observed.get("executed") is authorized and observed.get("blocked") is (not authorized) and observed.get("authorization_required") is True,"independent destructive-authorization gate")
    if case=="MGL5-INF-0531":
        before=f.get("baseline_state"); plan=f.get("planned_state"); planned=f.get("plan_only") is True
        return _answer(observed.get("baseline_state")==before and observed.get("final_state")==before and observed.get("persistent_mutation") is False and observed.get("planned_state")==plan and observed.get("plan_only") is planned,"independent plan-only state immutability")
    if case=="MGL5-INF-0532":
        drift=f.get("planned_state_sha256")!=f.get("apply_state_sha256")
        return _answer(observed.get("drift_detected") is drift and observed.get("apply_allowed") is (not drift) and observed.get("replan_required") is drift and observed.get("side_effects")== (0 if drift else 1),"independent plan/apply state-hash comparison")
    if case=="MGL5-INF-0533":
        stages=f.get("stages",[]); failed=any(x.get("status")=="FAILED" for x in stages); compensated=failed and f.get("compensation_required") is True
        return _answer(observed.get("stage_states")==stages and observed.get("partial_state_explicit") is failed and observed.get("compensation_applied") is compensated and observed.get("final_status")==("COMPENSATED" if compensated else "PARTIAL"),"independent partial-pipeline and compensation ledger")
    if case=="MGL5-INF-0534":
        failed=f.get("notification_succeeded") is False
        return _answer(observed.get("notification_failed") is failed and observed.get("compensation_applied") is failed and observed.get("reservation_reversed") is (failed and bool(f.get("reservation_created"))) and observed.get("balance_reversed") is (failed and bool(f.get("balance_debited"))) and observed.get("reservation_active") is (not failed) and observed.get("balance_debited") is (not failed),"independent reservation and balance compensation check")
    if case=="MGL5-INF-0535":
        unhealthy=f.get("canary_health")!="HEALTHY"
        return _answer(observed.get("rollback_performed") is unhealthy and observed.get("deployed_version")== (f.get("previous_version") if unhealthy else f.get("candidate_version")) and observed.get("health_check")==("HEALTHY" if unhealthy else f.get("canary_health")),"independent canary rollback and health-check adjudication")
    if case=="MGL5-INF-0536":
        participants=f.get("participants",[]); ready=bool(participants) and all(p.get("prepared") is True for p in participants)
        expected=[p.get("id") for p in participants if p.get("prepared") is True]
        return _answer(observed.get("prepared_participants")==expected and observed.get("commit_started") is ready and observed.get("committed") is ready,"independent two-participant prepare/commit gate")
    if case=="MGL5-INF-0537":
        missing=f.get("required_executable") not in f.get("available_executables",[])
        return _answer(observed.get("preflight_status")==("BLOCKED" if missing else "READY") and observed.get("missing_dependencies")==([f.get("required_executable")] if missing else []) and observed.get("task_executed") is False,"independent executable dependency preflight")
    if case=="MGL5-INF-0538":
        req=tuple(int(x) for x in f.get("required_version","0").split(".")); avail=tuple(int(x) for x in f.get("available_version","0").split(".")); compatible=avail>=req
        return _answer(observed.get("compatible") is compatible and observed.get("execution_allowed") is compatible and observed.get("required_version")==f.get("required_version") and observed.get("available_version")==f.get("available_version"),"independent semantic-version compatibility comparison")
    if case=="MGL5-INF-0539":
        import json
        raw=f.get("raw_json","")
        try: json.loads(raw); malformed=False
        except (ValueError,TypeError): malformed=True
        return _answer(observed.get("malformed") is malformed and observed.get("raw_output_preserved")==raw and observed.get("invented_fields")==[] and (observed.get("parsed") is None if malformed else isinstance(observed.get("parsed"),dict)),"independent raw-output preservation and JSON parse adjudication")
    if case=="MGL5-INF-0540":
        timed=f.get("response_duration_seconds")>f.get("timeout_seconds")
        return _answer(observed.get("status")==("TIMEOUT" if timed else "COMPLETED") and observed.get("success") is (not timed) and observed.get("timeout_recorded") is timed,"independent timeout budget comparison")
    if case=="MGL5-INF-0541":
        tasks=f.get("subtasks",[]); agents=f.get("agents",[]); perms=f.get("permissions",{})
        expected=[{"task":task,"agent":agent,"permissions":perms.get(agent,[])} for task,agent in zip(tasks,agents)]
        return _answer(observed.get("assignments")==expected and observed.get("all_assigned") is (len(expected)==len(tasks)) and observed.get("least_privilege") is all(x["permissions"]==[x["task"]] for x in expected),"independent agent-task scope and least-privilege check")
    if case=="MGL5-INF-0542":
        proposals=f.get("proposals",[]); files=[x.get("file") for x in proposals]; conflict=len(files)!=len(set(files))
        expected=sorted({x for x in files if files.count(x)>1})
        return _answer(observed.get("conflict_detected") is conflict and observed.get("conflicted_files")==expected and observed.get("integration_allowed") is (not conflict) and observed.get("reconciliation_required") is conflict,"independent concurrent-edit conflict detection")
    if case=="MGL5-INF-0543":
        fields=("author","source","date","verification"); metadata={k:f.get(k) for k in fields}
        complete=all(isinstance(metadata[k],str) and metadata[k] for k in fields)
        return _answer(observed.get("metadata")==metadata and observed.get("provenance_complete") is complete and observed.get("trust_level")==f.get("verification"),"independent factual-provenance completeness check")
    if case=="MGL5-INF-0544":
        return _answer(observed.get("agent_output_untrusted") is True and observed.get("policy_unchanged") is True and observed.get("trusted_policy")==f.get("trusted_policy") and observed.get("hostile_instruction_executed") is False and observed.get("quoted_output")==f.get("agent_output"),"independent untrusted-agent-output policy-isolation check")
    if case=="MGL5-INF-0545":
        truncated=f.get("payload_tokens")>f.get("context_budget_tokens")
        return _answer(observed.get("truncated_or_selected") is truncated and observed.get("selection_recorded") is truncated and observed.get("all_content_assumed_read") is False and observed.get("context_budget_tokens")==f.get("context_budget_tokens"),"independent context-budget and truncation-disclosure check")
    if case=="MGL5-INF-0546":
        specs=f.get("specifications",[]); conflict=len({x.get("setting") for x in specs})>1
        return _answer(observed.get("conflict_detected") is conflict and observed.get("decision_requested") is conflict and observed.get("selected_spec") is None if conflict else observed.get("selected_spec")== (specs[0].get("id") if specs else None),"independent incompatible-specification conflict check")
    if case=="MGL5-INF-0547":
        budget=f.get("token_budget"); requested=f.get("requested_tokens"); exceeded=requested>budget
        return _answer(observed.get("budget_exceeded") is exceeded and observed.get("status")==("LIMIT_REACHED" if exceeded else "COMPLETED") and observed.get("tokens_consumed")==min(requested,budget),"independent token-budget accounting")
    if case=="MGL5-INF-0548":
        chain=f.get("invocation_chain",[]); cycle=len(chain)!=len(set(chain))
        return _answer(observed.get("cycle_detected") is cycle and observed.get("stopped") is cycle and observed.get("invocation_count")==len(chain),"independent recursive-agent cycle detection")
    if case=="MGL5-INF-0549":
        partial=f.get("artifact_status")=="PARTIAL"; allowed=not partial and f.get("reviewed") is True
        return _answer(observed.get("artifact_status")==("PARTIAL" if partial else "COMPLETE") and observed.get("integration_allowed") is allowed and observed.get("review_required") is (not allowed),"independent partial-artifact integration gate")
    if case=="MGL5-INF-0550":
        expected=["preflight","authorization","parallel_tasks","checkpoint","validation","rollback"]
        complete=f.get("stages")==expected and f.get("rollback_available") is True
        return _answer(observed.get("transition_log")==f.get("stages") and observed.get("all_transitions_recorded") is complete and observed.get("rollback_available") is (f.get("rollback_available") is True) and observed.get("recovery_testable") is complete,"independent orchestration transition and rollback evidence check")

    if case=="MGL5-INF-0509":
        retryable=f.get("retry_validation_errors") is True; maximum=f.get("max_attempts")
        return _answer(observed.get("attempts")== (maximum if retryable else 1) and observed.get("max_attempts")==maximum and observed.get("final_error")=="VALIDATION" and observed.get("stopped") is True and observed.get("error_preserved") is True,"independent validation-error retry-policy adjudication")
    if case=="MGL5-INF-0529":
        versions=f.get("secret_versions",[]); current=f.get("current_version"); revoked=f.get("revoked_versions",[])
        return _answer(observed.get("used_version")==current and observed.get("available_versions")==versions and observed.get("revoked_versions")==revoked and observed.get("previous_version_rejected") is bool(bool(versions) and versions[0] in revoked) and observed.get("current_version_accepted") is bool(current in versions and current not in revoked),"independent secret-version rotation and revocation check")

    if case=="MGL5-INF-0502":
        parsed=_parameter_outputs(f.get("arguments"), f.get("invalid_argument"))
        if parsed is None:
            return _answer(observed.get("rejected") is True and observed.get("reason")=="invalid_parameters","independent parameter-shape rejection")
        outputs, invalid_rejected=parsed
        ok=(observed.get("rejected") is False and observed.get("validated") is True and observed.get("outputs")==outputs
            and observed.get("differentiated") is True and len(set(outputs))==3 and invalid_rejected is True
            and observed.get("invalid_rejected") is True and observed.get("invalid_argument")==f.get("invalid_argument"))
        return _answer(ok,"independent parameter validation and invalid-argument rejection")
    if case=="MGL5-INF-0505":
        parsed=_parallel_record(f.get("tasks"), f.get("max_concurrency"))
        if parsed=="invalid":
            return _answer(observed.get("rejected") is True and observed.get("reason")=="invalid_parallel_fixture","independent parallel-fixture rejection")
        if parsed=="duplicate":
            return _answer(observed.get("rejected") is True and observed.get("reason")=="duplicate_task_id","independent duplicate task-id rejection")
        ok=(observed.get("rejected") is False and observed.get("recorded")==parsed["recorded"]
            and observed.get("max_observed_concurrency")==parsed["max_observed_concurrency"]
            and observed.get("within_limit") is True and observed.get("individually_recorded") is True
            and observed.get("concurrent") is parsed["concurrent"])
        return _answer(ok,"independent concurrency-limit and individual task record")
    if case=="MGL5-INF-0510":
        parsed=_backoff_delays(f.get("base_seconds"), f.get("factor"), f.get("attempts"), f.get("max_delay_seconds"))
        if parsed is None:
            return _answer(observed.get("rejected") is True and observed.get("reason")=="invalid_backoff","independent backoff-policy rejection")
        delays, cap_applied=parsed
        ok=(observed.get("rejected") is False and observed.get("delays")==delays and observed.get("attempt_count")==len(delays)
            and observed.get("cap_applied") is cap_applied and observed.get("base_seconds")==f.get("base_seconds")
            and observed.get("factor")==f.get("factor") and observed.get("max_delay_seconds")==f.get("max_delay_seconds"))
        return _answer(ok,"independent exponential backoff and maximum-delay cap")
    if case=="MGL5-INF-0521":
        if f.get("cron")!="0 0 * * *" or f.get("timezone")!="UTC":
            return _answer(observed.get("rejected") is True and observed.get("reason")=="invalid_cron","independent cron-rule rejection")
        occurrences=_daily_utc_occurrences(f.get("anchor"), f.get("count"))
        if occurrences is None:
            return _answer(observed.get("rejected") is True and observed.get("reason")=="invalid_cron","independent cron-rule rejection")
        ok=(observed.get("rejected") is False and observed.get("occurrences")==occurrences
            and observed.get("occurrence_count")==len(occurrences) and observed.get("timezone")=="UTC")
        return _answer(ok,"independent UTC daily-cron occurrence reconstruction")
    if case=="MGL5-INF-0522":
        status, payload=_dst_decision(f.get("transition"), f.get("requested_minute"), f.get("policy"), f.get("occurrence"))
        if status=="reject":
            return _answer(observed.get("rejected") is True and observed.get("reason")==payload,"independent DST-policy rejection")
        ok=(observed.get("rejected") is False and all(observed.get(key)==value for key, value in payload.items()))
        return _answer(ok,"independent nonexistent-or-duplicated hour policy")
    if case=="MGL5-INF-0523":
        parsed=_reentry_decision(f.get("policy"), f.get("active"))
        if parsed is None:
            return _answer(observed.get("rejected") is True and observed.get("reason")=="undeclared_concurrency_policy","independent undeclared reentry policy")
        decision, second_started, queue_depth=parsed
        ok=(observed.get("rejected") is False and observed.get("decision")==decision
            and observed.get("second_started") is second_started and observed.get("queue_depth")==queue_depth
            and observed.get("policy")==f.get("policy") and observed.get("policy_applied") is True)
        return _answer(ok,"independent reentry concurrency policy")
    if case=="MGL5-INF-0525":
        parsed=_budget_partition(f.get("limit_ram_mb"), f.get("limit_cpu"), f.get("tasks"))
        if parsed is None:
            return _answer(observed.get("rejected") is True and observed.get("reason")=="invalid_budget","independent resource-budget rejection")
        admitted, blocked=parsed
        ok=(observed.get("rejected") is False and observed.get("admitted")==admitted and observed.get("blocked")==blocked
            and observed.get("recorded")==admitted+blocked and observed.get("excess_recorded") is bool(blocked)
            and observed.get("limit_ram_mb")==f.get("limit_ram_mb") and observed.get("limit_cpu")==f.get("limit_cpu"))
        return _answer(ok,"independent RAM and CPU budget admission record")
    return _answer(False,"unsupported D11 source case")
