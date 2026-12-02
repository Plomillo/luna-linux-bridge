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
    return _answer(False,"unsupported D11 source case")
