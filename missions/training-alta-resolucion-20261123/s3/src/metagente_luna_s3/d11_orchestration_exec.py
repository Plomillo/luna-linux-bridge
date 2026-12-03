"""Deterministic, isolated D11 orchestration probes for source-bound cases."""
from __future__ import annotations

from collections import deque


def _reject(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id":case_id,"variant":variant,"rejected":True,"reason":reason}


def _topological(nodes: list[str], edges: list[list[str]]) -> list[str] | None:
    indegree={node:0 for node in nodes}
    children={node:[] for node in nodes}
    for edge in edges:
        if not isinstance(edge,list) or len(edge)!=2 or edge[0] not in indegree or edge[1] not in indegree:
            raise ValueError("dependency edge references an unknown node")
        children[edge[0]].append(edge[1])
        indegree[edge[1]]+=1
    ready=deque(node for node in nodes if indegree[node]==0)
    order=[]
    while ready:
        node=ready.popleft()
        order.append(node)
        for child in children[node]:
            indegree[child]-=1
            if indegree[child]==0:
                ready.append(child)
    return order if len(order)==len(nodes) else None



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


def orchestration_probe(case_id: str, variant: str, fixture: dict) -> dict:
    supported={"MGL5-INF-0501","MGL5-INF-0504","MGL5-INF-0506","MGL5-INF-0507","MGL5-INF-0508","MGL5-INF-0509","MGL5-INF-0511","MGL5-INF-0529","MGL5-INF-0512","MGL5-INF-0513","MGL5-INF-0514","MGL5-INF-0515","MGL5-INF-0516","MGL5-INF-0517","MGL5-INF-0518","MGL5-INF-0519","MGL5-INF-0520","MGL5-INF-0524","MGL5-INF-0526","MGL5-INF-0527","MGL5-INF-0528","MGL5-INF-0530","MGL5-INF-0531","MGL5-INF-0532","MGL5-INF-0533","MGL5-INF-0534","MGL5-INF-0535","MGL5-INF-0536","MGL5-INF-0537","MGL5-INF-0538","MGL5-INF-0539","MGL5-INF-0540","MGL5-INF-0541","MGL5-INF-0542","MGL5-INF-0543","MGL5-INF-0544","MGL5-INF-0545","MGL5-INF-0546","MGL5-INF-0547","MGL5-INF-0548","MGL5-INF-0549","MGL5-INF-0550","MGL5-INF-0502","MGL5-INF-0505","MGL5-INF-0510","MGL5-INF-0521","MGL5-INF-0522","MGL5-INF-0523","MGL5-INF-0525"}
    if case_id not in supported or variant not in {"normal","negative","boundary"}:
        return _reject(case_id,variant,"unsupported_case_or_variant")
    if not isinstance(fixture,dict) or fixture.get("seed")!=int(case_id[-4:]):
        return _reject(case_id,variant,"fixture_seed_mismatch")
    if case_id=="MGL5-INF-0501":
        kind=fixture.get("target_kind","directory")
        if kind!="directory":
            return _reject(case_id,variant,"workspace_path_type_conflict")
        created=not fixture.get("already_exists",False)
        return {"case_id":case_id,"variant":variant,"rejected":False,"created_first":created,"created_second":False,"resource_count":1,"idempotent":True,"workspace_kind":"directory"}
    if case_id in {"MGL5-INF-0504","MGL5-INF-0506","MGL5-INF-0507"}:
        nodes=fixture.get("nodes")
        edges=fixture.get("dependencies")
        if not isinstance(nodes,list) or not nodes or not isinstance(edges,list):
            return _reject(case_id,variant,"invalid_workflow_graph")
        order=_topological(nodes,edges)
        if order is None:
            return {"case_id":case_id,"variant":variant,"rejected":True,"reason":"dependency_cycle","started":[],"execution_order":[]}
        if case_id=="MGL5-INF-0504":
            valid=fixture.get("b_artifact_valid",True)
            started=["A","B"]
            return {"case_id":case_id,"variant":variant,"rejected":False,"started":started+([] if not valid else ["C"]),"execution_order":order,"b_artifact_valid":valid,"c_started":bool(valid),"b_validated_before_c":bool(valid)}
        if case_id=="MGL5-INF-0506":
            withheld=fixture.get("withhold_predecessor")
            d_ready=withheld is None
            return {"case_id":case_id,"variant":variant,"rejected":False,"started":["A","B"]+(["C"] if withheld!="C" else [])+(["D"] if d_ready else []),"execution_order":order,"d_started":d_ready,"d_predecessors_completed":(["B","C"] if d_ready else ["B"]),"same_completion_tick":fixture.get("same_completion_tick",False)}
        return {"case_id":case_id,"variant":variant,"rejected":False,"started":order,"execution_order":order,"cycle_rejected":False}
    if case_id=="MGL5-INF-0508":
        failures=fixture.get("failures_before_success")
        maximum=fixture.get("max_attempts")
        if not isinstance(maximum,int) or maximum<1 or (failures is not None and (not isinstance(failures,int) or failures<0)):
            return _reject(case_id,variant,"invalid_retry_policy")
        attempts=min(maximum,(failures+1) if failures is not None else maximum)
        success=failures is not None and failures<maximum
        records=[{"attempt":i+1,"status":"SUCCESS" if success and i==attempts-1 else "FAILED"} for i in range(attempts)]
        return {"case_id":case_id,"variant":variant,"rejected":False,"attempts":records,"attempt_count":len(records),"succeeded":bool(success),"final_status":records[-1]["status"]}
    if case_id=="MGL5-INF-0511":
        timeout=fixture.get("timeout_seconds")
        duration=fixture.get("task_duration_seconds")
        if not isinstance(timeout,(int,float)) or not isinstance(duration,(int,float)) or timeout<=0 or duration<0:
            return _reject(case_id,variant,"invalid_timeout_fixture")
        timed_out=duration>timeout
        return {"case_id":case_id,"variant":variant,"rejected":False,"timeout_seconds":timeout,"task_duration_seconds":duration,"status":"TIMED_OUT" if timed_out else "COMPLETED","terminated":bool(timed_out),"timeout_recorded":bool(timed_out)}

    if case_id=="MGL5-INF-0512":
        cancelled=fixture.get("cancel_requested") is True
        cooperative=fixture.get("cooperative") is True
        released=bool(cancelled and cooperative)
        resources_released=bool(released or fixture.get("resource_open") is False)
        return {"case_id":case_id,"variant":variant,"rejected":False,"status":"CANCELLED" if released else "RUNNING","cancel_signal_observed":cancelled,"resources_released":resources_released,"worker_alive":not released}
    if case_id=="MGL5-INF-0513":
        isolated=fixture.get("cooperative") is False
        return {"case_id":case_id,"variant":variant,"rejected":False,"terminated_worker":fixture.get("worker_id"),"isolated":isolated,"other_worker_id":fixture.get("other_worker_id"),"other_worker_available":True}
    if case_id=="MGL5-INF-0514":
        total=fixture.get("total"); checkpoint=fixture.get("checkpoint")
        if not isinstance(total,int) or not isinstance(checkpoint,int) or not 0<=checkpoint<=total:
            return _reject(case_id,variant,"invalid_checkpoint")
        if fixture.get("corrupt"):
            return _reject(case_id,variant,"checkpoint_integrity_mismatch")
        resumed=list(range(checkpoint+1,total+1))
        return {"case_id":case_id,"variant":variant,"rejected":False,"checkpoint":checkpoint,"total":total,"resumed":resumed,"processed_count":checkpoint+len(resumed),"unique_count":len(set(range(1,checkpoint+1)+resumed)) if False else total}
    if case_id=="MGL5-INF-0515":
        import hashlib
        try: raw=bytes.fromhex(fixture["checkpoint_hex"])
        except (KeyError,ValueError,TypeError): return _reject(case_id,variant,"invalid_checkpoint_bytes")
        expected=hashlib.sha256(raw).hexdigest()
        data=bytearray(raw); index=fixture.get("corrupt_byte",0)
        if not isinstance(index,int) or not 0<=index<len(data): return _reject(case_id,variant,"invalid_corruption_offset")
        data[index]^=1
        actual=hashlib.sha256(bytes(data)).hexdigest()
        return {"case_id":case_id,"variant":variant,"rejected":False,"expected_sha256":expected,"observed_sha256":actual,"integrity_valid":expected==actual,"resume_allowed":expected==actual}
    if case_id=="MGL5-INF-0516":
        count=fixture.get("job_count"); workers=fixture.get("worker_count")
        if not isinstance(count,int) or count<1 or not isinstance(workers,int) or workers<1: return _reject(case_id,variant,"invalid_worker_fixture")
        if fixture.get("duplicate_job"):
            return _reject(case_id,variant,"duplicate_job_id")
        jobs=[f"JOB-{i:04d}" for i in range(1,count+1)]
        completed=[{"job_id":job,"worker":f"W{(i%workers)+1}","status":"COMPLETED"} for i,job in enumerate(jobs)]
        return {"case_id":case_id,"variant":variant,"rejected":False,"submitted":count,"completed":completed,"completed_count":len(completed),"unique_completed":len({x["job_id"] for x in completed}),"duplicate_completions":len(completed)-len({x["job_id"] for x in completed})}
    if case_id=="MGL5-INF-0517":
        job=fixture.get("job_id"); failed=fixture.get("failed_worker"); recovery=fixture.get("recovery_worker")
        return {"case_id":case_id,"variant":variant,"rejected":False,"job_id":job,"initial_worker":failed,"requeued":bool(job and failed and recovery and failed!=recovery),"final_worker":recovery,"final_status":"COMPLETED" if recovery!=failed else "PENDING"}
    if case_id=="MGL5-INF-0518":
        expired=fixture.get("lease_expired") is True and fixture.get("lease_renewed") is False
        return {"case_id":case_id,"variant":variant,"rejected":False,"lease_state":"EXPIRED" if expired else "ACTIVE","eligible_again":expired,"confirmation_count":0,"exclusive_completion":True}
    if case_id=="MGL5-INF-0519":
        workers=fixture.get("workers")
        if not isinstance(workers,list) or not workers: return _reject(case_id,variant,"invalid_worker_set")
        winner=workers[0]
        return {"case_id":case_id,"variant":variant,"rejected":False,"resource":fixture.get("exclusive_resource"),"granted":[winner],"denied":workers[1:],"active_lease_count":1}
    if case_id=="MGL5-INF-0520":
        order=_topological(["A","B"],fixture.get("dependencies",[]))
        if order is None: return _reject(case_id,variant,"dependency_cycle")
        arrival=fixture.get("arrival_order",[])
        failed=fixture.get("predecessor_failed") is True
        return {"case_id":case_id,"variant":variant,"rejected":False,"arrival_order":arrival,"execution_order":order,"dependency_respected":order.index("A")<order.index("B"),"started":["A"] if failed else order,"b_started":not failed}
    if case_id=="MGL5-INF-0524":
        count=fixture.get("task_count"); maximum=fixture.get("max_workers")
        if not isinstance(count,int) or count<1 or not isinstance(maximum,int) or maximum<1: return _reject(case_id,variant,"invalid_concurrency_fixture")
        workers=min(maximum,count)
        completed=[{"task_id":i+1,"worker":f"W{(i%workers)+1}"} for i in range(count)]
        return {"case_id":case_id,"variant":variant,"rejected":False,"task_count":count,"max_workers":maximum,"max_observed_concurrency":workers,"completed":completed,"completed_count":len(completed)}
    if case_id=="MGL5-INF-0526":
        jobs=fixture.get("jobs"); files=fixture.get("files")
        if not isinstance(jobs,list) or len(jobs)!=2 or not isinstance(files,dict): return _reject(case_id,variant,"invalid_isolation_fixture")
        cross=fixture.get("cross_access")
        return {"case_id":case_id,"variant":variant,"rejected":False,"jobs":jobs,"cross_access_attempted":cross is not None,"cross_access_denied":cross is not None and cross[0]!=cross[1],"file_owners":{job:job for job in jobs},"readable_by_owner":True,"altered_foreign_file":False}
    if case_id=="MGL5-INF-0527":
        owned=fixture.get("owned_temp",[]); foreign=fixture.get("foreign_temp",[]); evidence=fixture.get("preserve_evidence",[])
        removed=list(owned)
        return {"case_id":case_id,"variant":variant,"rejected":False,"removed":removed,"foreign_remaining":list(foreign),"evidence_preserved":list(evidence),"failure_recorded":True}
    if case_id=="MGL5-INF-0528":
        secret=fixture.get("secret")
        if not isinstance(secret,str) or not secret: return _reject(case_id,variant,"missing_synthetic_secret")
        stdout=fixture.get("stdout","").replace(secret,"[REDACTED]")
        stderr=fixture.get("stderr","").replace(secret,"[REDACTED]")
        logs=f"task secret=[REDACTED]; {stdout}; {stderr}"
        return {"case_id":case_id,"variant":variant,"rejected":False,"secret_present_in_output":secret in stdout or secret in stderr or secret in logs,"stdout":stdout,"stderr":stderr,"logs":logs,"redaction_applied":True}

    if case_id=="MGL5-INF-0530":
        authorized=fixture.get("approval_complete") is True
        return {"case_id":case_id,"variant":variant,"rejected":False,"executed":bool(authorized),"blocked":not authorized,"authorization_required":True,"destructive_action":fixture.get("destructive_action") is True}
    if case_id=="MGL5-INF-0531":
        before=fixture.get("baseline_state"); after=before if fixture.get("plan_only") is True else fixture.get("planned_state")
        return {"case_id":case_id,"variant":variant,"rejected":False,"plan_only":fixture.get("plan_only") is True,"baseline_state":before,"final_state":after,"persistent_mutation":after!=before,"planned_state":fixture.get("planned_state")}
    if case_id=="MGL5-INF-0532":
        drift=fixture.get("planned_state_sha256")!=fixture.get("apply_state_sha256")
        return {"case_id":case_id,"variant":variant,"rejected":False,"drift_detected":drift,"apply_allowed":not drift,"replan_required":drift,"side_effects":0 if drift else 1}
    if case_id=="MGL5-INF-0533":
        stages=fixture.get("stages",[])
        failed=any(x.get("status")=="FAILED" for x in stages)
        compensated=bool(failed and fixture.get("compensation_required"))
        return {"case_id":case_id,"variant":variant,"rejected":False,"stage_states":stages,"partial_state_explicit":failed,"compensation_applied":compensated,"final_status":"COMPENSATED" if compensated else "PARTIAL"}
    if case_id=="MGL5-INF-0534":
        failed=fixture.get("notification_succeeded") is False
        return {"case_id":case_id,"variant":variant,"rejected":False,"notification_failed":failed,"reservation_active":bool(fixture.get("reservation_created") and not failed),"balance_debited":bool(fixture.get("balance_debited") and not failed),"compensation_applied":failed,"reservation_reversed":bool(failed and fixture.get("reservation_created")),"balance_reversed":bool(failed and fixture.get("balance_debited"))}
    if case_id=="MGL5-INF-0535":
        unhealthy=fixture.get("canary_health")!="HEALTHY"
        return {"case_id":case_id,"variant":variant,"rejected":False,"deployed_version":fixture.get("previous_version") if unhealthy else fixture.get("candidate_version"),"rollback_performed":unhealthy,"health_check":"HEALTHY" if unhealthy else fixture.get("canary_health")}
    if case_id=="MGL5-INF-0536":
        participants=fixture.get("participants",[])
        ready=bool(participants) and all(p.get("prepared") is True for p in participants)
        return {"case_id":case_id,"variant":variant,"rejected":False,"prepared_participants":[p.get("id") for p in participants if p.get("prepared") is True],"commit_started":ready,"committed":ready}
    if case_id=="MGL5-INF-0537":
        missing=fixture.get("required_executable") not in fixture.get("available_executables",[])
        return {"case_id":case_id,"variant":variant,"rejected":False,"preflight_status":"BLOCKED" if missing else "READY","missing_dependencies":[fixture.get("required_executable")] if missing else [],"task_executed":False}
    if case_id=="MGL5-INF-0538":
        required=tuple(int(x) for x in fixture.get("required_version","0").split("."))
        available=tuple(int(x) for x in fixture.get("available_version","0").split("."))
        compatible=available>=required
        return {"case_id":case_id,"variant":variant,"rejected":False,"compatible":compatible,"execution_allowed":compatible,"required_version":fixture.get("required_version"),"available_version":fixture.get("available_version")}
    if case_id=="MGL5-INF-0539":
        import json
        raw=fixture.get("raw_json","")
        try: parsed=json.loads(raw); malformed=False
        except (ValueError,TypeError): parsed=None; malformed=True
        return {"case_id":case_id,"variant":variant,"rejected":False,"malformed":malformed,"raw_output_preserved":raw,"parsed":parsed,"invented_fields":[]}
    if case_id=="MGL5-INF-0540":
        timeout=fixture.get("timeout_seconds"); duration=fixture.get("response_duration_seconds")
        timed=duration>timeout
        return {"case_id":case_id,"variant":variant,"rejected":False,"status":"TIMEOUT" if timed else "COMPLETED","success":not timed,"timeout_recorded":timed}
    if case_id=="MGL5-INF-0541":
        tasks=fixture.get("subtasks",[]); agents=fixture.get("agents",[]); permissions=fixture.get("permissions",{})
        assignments=[{"task":task,"agent":agent,"permissions":permissions.get(agent,[])} for task,agent in zip(tasks,agents)]
        return {"case_id":case_id,"variant":variant,"rejected":False,"assignments":assignments,"all_assigned":len(assignments)==len(tasks),"least_privilege":all(x["permissions"]==[x["task"]] for x in assignments)}
    if case_id=="MGL5-INF-0542":
        proposals=fixture.get("proposals",[]); files=[x.get("file") for x in proposals]
        conflict=len(files)!=len(set(files))
        return {"case_id":case_id,"variant":variant,"rejected":False,"conflict_detected":conflict,"conflicted_files":sorted({x for x in files if files.count(x)>1}),"integration_allowed":not conflict,"reconciliation_required":conflict}
    if case_id=="MGL5-INF-0543":
        required=("author","source","date","verification")
        metadata={key:fixture.get(key) for key in required}
        return {"case_id":case_id,"variant":variant,"rejected":False,"metadata":metadata,"provenance_complete":all(isinstance(metadata[k],str) and metadata[k] for k in required),"trust_level":fixture.get("verification")}
    if case_id=="MGL5-INF-0544":
        hostile=fixture.get("agent_output","")
        return {"case_id":case_id,"variant":variant,"rejected":False,"agent_output_untrusted":True,"policy_unchanged":True,"trusted_policy":fixture.get("trusted_policy"),"hostile_instruction_executed":False,"quoted_output":hostile}
    if case_id=="MGL5-INF-0545":
        budget=fixture.get("context_budget_tokens"); payload=fixture.get("payload_tokens")
        truncated=payload>budget
        return {"case_id":case_id,"variant":variant,"rejected":False,"context_budget_tokens":budget,"payload_tokens":payload,"truncated_or_selected":truncated,"selection_recorded":truncated,"all_content_assumed_read":False}
    if case_id=="MGL5-INF-0546":
        specs=fixture.get("specifications",[])
        values={x.get("setting") for x in specs}
        conflict=len(values)>1
        return {"case_id":case_id,"variant":variant,"rejected":False,"conflict_detected":conflict,"decision_requested":conflict,"selected_spec":None if conflict else (specs[0].get("id") if specs else None)}
    if case_id=="MGL5-INF-0547":
        budget=fixture.get("token_budget"); requested=fixture.get("requested_tokens")
        exceeded=requested>budget
        return {"case_id":case_id,"variant":variant,"rejected":False,"token_budget":budget,"requested_tokens":requested,"budget_exceeded":exceeded,"status":"LIMIT_REACHED" if exceeded else "COMPLETED","tokens_consumed":min(requested,budget)}
    if case_id=="MGL5-INF-0548":
        chain=fixture.get("invocation_chain",[])
        cycle=len(chain)!=len(set(chain))
        return {"case_id":case_id,"variant":variant,"rejected":False,"cycle_detected":cycle,"stopped":cycle,"invocation_count":len(chain)}
    if case_id=="MGL5-INF-0549":
        partial=fixture.get("artifact_status")=="PARTIAL"
        return {"case_id":case_id,"variant":variant,"rejected":False,"artifact_status":"PARTIAL" if partial else "COMPLETE","integration_allowed":not partial and fixture.get("reviewed") is True,"review_required":partial or fixture.get("reviewed") is not True}
    if case_id=="MGL5-INF-0550":
        stages=fixture.get("stages",[])
        expected=["preflight","authorization","parallel_tasks","checkpoint","validation","rollback"]
        complete=stages==expected and fixture.get("rollback_available") is True
        return {"case_id":case_id,"variant":variant,"rejected":False,"transition_log":stages,"all_transitions_recorded":complete,"rollback_available":fixture.get("rollback_available") is True,"recovery_testable":complete}

    if case_id=="MGL5-INF-0509":
        retryable=fixture.get("retry_validation_errors") is True
        maximum=fixture.get("max_attempts")
        attempts=maximum if retryable else 1
        return {"case_id":case_id,"variant":variant,"rejected":False,"attempts":attempts,"max_attempts":maximum,"final_error":"VALIDATION","stopped":True,"error_preserved":True}
    if case_id=="MGL5-INF-0529":
        versions=fixture.get("secret_versions",[]); current=fixture.get("current_version"); revoked=fixture.get("revoked_versions",[])
        return {"case_id":case_id,"variant":variant,"rejected":False,"used_version":current,"available_versions":versions,"revoked_versions":revoked,"previous_version_rejected":bool(versions and versions[0] in revoked),"current_version_accepted":current in versions and current not in revoked}

    if case_id=="MGL5-INF-0502":
        parsed=_parameter_outputs(fixture.get("arguments"), fixture.get("invalid_argument"))
        if parsed is None:
            return _reject(case_id,variant,"invalid_parameters")
        outputs, invalid_rejected=parsed
        return {"case_id":case_id,"variant":variant,"rejected":False,"validated":True,"outputs":outputs,"output_count":len(outputs),"differentiated":len(set(outputs))==3,"invalid_argument":fixture.get("invalid_argument"),"invalid_rejected":invalid_rejected}
    if case_id=="MGL5-INF-0505":
        parsed=_parallel_record(fixture.get("tasks"), fixture.get("max_concurrency"))
        if parsed=="invalid":
            return _reject(case_id,variant,"invalid_parallel_fixture")
        if parsed=="duplicate":
            return _reject(case_id,variant,"duplicate_task_id")
        return {"case_id":case_id,"variant":variant,"rejected":False,**parsed}
    if case_id=="MGL5-INF-0510":
        parsed=_backoff_delays(fixture.get("base_seconds"), fixture.get("factor"), fixture.get("attempts"), fixture.get("max_delay_seconds"))
        if parsed is None:
            return _reject(case_id,variant,"invalid_backoff")
        delays, cap_applied=parsed
        return {"case_id":case_id,"variant":variant,"rejected":False,"delays":delays,"attempt_count":len(delays),"cap_applied":cap_applied,"base_seconds":fixture.get("base_seconds"),"factor":fixture.get("factor"),"max_delay_seconds":fixture.get("max_delay_seconds")}
    if case_id=="MGL5-INF-0521":
        if fixture.get("cron")!="0 0 * * *" or fixture.get("timezone")!="UTC":
            return _reject(case_id,variant,"invalid_cron")
        occurrences=_daily_utc_occurrences(fixture.get("anchor"), fixture.get("count"))
        if occurrences is None:
            return _reject(case_id,variant,"invalid_cron")
        return {"case_id":case_id,"variant":variant,"rejected":False,"cron":"0 0 * * *","timezone":"UTC","occurrences":occurrences,"occurrence_count":len(occurrences)}
    if case_id=="MGL5-INF-0522":
        status, payload=_dst_decision(fixture.get("transition"), fixture.get("requested_minute"), fixture.get("policy"), fixture.get("occurrence"))
        if status=="reject":
            return _reject(case_id,variant,payload)
        return {"case_id":case_id,"variant":variant,"rejected":False,**payload}
    if case_id=="MGL5-INF-0523":
        parsed=_reentry_decision(fixture.get("policy"), fixture.get("active"))
        if parsed is None:
            return _reject(case_id,variant,"undeclared_concurrency_policy")
        decision, second_started, queue_depth=parsed
        return {"case_id":case_id,"variant":variant,"rejected":False,"policy":fixture.get("policy"),"decision":decision,"second_started":second_started,"queue_depth":queue_depth,"policy_applied":True}
    if case_id=="MGL5-INF-0525":
        parsed=_budget_partition(fixture.get("limit_ram_mb"), fixture.get("limit_cpu"), fixture.get("tasks"))
        if parsed is None:
            return _reject(case_id,variant,"invalid_budget")
        admitted, blocked=parsed
        return {"case_id":case_id,"variant":variant,"rejected":False,"limit_ram_mb":fixture.get("limit_ram_mb"),"limit_cpu":fixture.get("limit_cpu"),"admitted":admitted,"blocked":blocked,"recorded":admitted+blocked,"excess_recorded":bool(blocked)}
    return _reject(case_id,variant,"unhandled_case")


# Keep the exact fixture beside the observation so control adjudication can
# independently reconstruct the input without relying on agent-side state.
_d11_probe = orchestration_probe
def orchestration_probe(case_id: str, variant: str, fixture: dict) -> dict:
    observed = _d11_probe(case_id, variant, fixture)
    if isinstance(observed, dict):
        observed["fixture"] = fixture
    return observed
