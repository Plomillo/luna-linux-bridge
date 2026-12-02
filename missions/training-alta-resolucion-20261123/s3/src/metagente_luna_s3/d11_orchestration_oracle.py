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
    return _answer(False,"unsupported D11 source case")
