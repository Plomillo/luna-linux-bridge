"""D11 control adjudication that does not import the producer oracle or executor."""
from __future__ import annotations

import hashlib
import json
from collections import deque


def _order(nodes: list, edges: list) -> list[str] | None:
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return None
    pending = {node: 0 for node in nodes}
    children = {node: [] for node in nodes}
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 2:
            return None
        left, right = edge
        if left not in pending or right not in pending:
            return None
        children[left].append(right)
        pending[right] += 1
    ready = deque(node for node in nodes if pending[node] == 0)
    ordered: list[str] = []
    while ready:
        node = ready.popleft()
        ordered.append(node)
        for child in children[node]:
            pending[child] -= 1
            if pending[child] == 0:
                ready.append(child)
    return ordered if len(ordered) == len(nodes) else None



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


def _holds(case: str, fixture: dict, observed: dict) -> bool:
    if case == "MGL5-INF-0501":
        if fixture.get("target_kind", "directory") != "directory":
            return observed.get("rejected") is True and observed.get("reason") == "workspace_path_type_conflict"
        return (
            observed.get("rejected") is False
            and observed.get("resource_count") == 1
            and observed.get("idempotent") is True
            and observed.get("created_second") is False
            and observed.get("workspace_kind") == "directory"
        )
    if case == "MGL5-INF-0507":
        ordered = _order(fixture.get("nodes"), fixture.get("dependencies"))
        if ordered is None:
            return observed.get("rejected") is True and observed.get("reason") == "dependency_cycle" and observed.get("started") == []
        return observed.get("rejected") is False and observed.get("execution_order") == ordered and observed.get("cycle_rejected") is False
    if case == "MGL5-INF-0504":
        ordered = _order(fixture.get("nodes"), fixture.get("dependencies"))
        if ordered is None:
            return False
        valid = fixture.get("b_artifact_valid", True)
        return (
            observed.get("rejected") is False
            and observed.get("execution_order") == ordered
            and observed.get("b_artifact_valid") is valid
            and observed.get("c_started") is valid
            and observed.get("b_validated_before_c") is valid
        )
    if case == "MGL5-INF-0506":
        ordered = _order(fixture.get("nodes"), fixture.get("dependencies"))
        if ordered is None:
            return False
        withheld = fixture.get("withhold_predecessor")
        ready = withheld is None
        predecessors = observed.get("d_predecessors_completed")
        return (
            observed.get("rejected") is False
            and observed.get("execution_order") == ordered
            and observed.get("d_started") is ready
            and (set(predecessors) == {"B", "C"} if ready else "C" not in predecessors)
        )
    if case == "MGL5-INF-0508":
        failures = fixture.get("failures_before_success")
        maximum = fixture.get("max_attempts")
        if not isinstance(maximum, int) or maximum < 1 or not isinstance(failures, int):
            return False
        count = min(maximum, failures + 1)
        success = failures < maximum
        expected = ["FAILED"] * count
        if success:
            expected[-1] = "SUCCESS"
        rows = observed.get("attempts")
        return (
            observed.get("rejected") is False
            and observed.get("attempt_count") == count
            and isinstance(rows, list)
            and [row.get("status") for row in rows] == expected
            and [row.get("attempt") for row in rows] == list(range(1, count + 1))
            and observed.get("succeeded") is bool(success)
        )
    if case == "MGL5-INF-0509":
        maximum = fixture.get("max_attempts")
        retryable = fixture.get("retry_validation_errors") is True
        return (
            isinstance(maximum, int)
            and observed.get("attempts") == (maximum if retryable else 1)
            and observed.get("max_attempts") == maximum
            and observed.get("final_error") == "VALIDATION"
            and observed.get("stopped") is True
            and observed.get("error_preserved") is True
        )
    if case == "MGL5-INF-0511":
        timeout = fixture.get("timeout_seconds")
        duration = fixture.get("task_duration_seconds")
        if not isinstance(timeout, (int, float)) or not isinstance(duration, (int, float)):
            return False
        timed_out = duration > timeout
        return (
            observed.get("rejected") is False
            and observed.get("timeout_seconds") == timeout
            and observed.get("task_duration_seconds") == duration
            and observed.get("status") == ("TIMED_OUT" if timed_out else "COMPLETED")
            and observed.get("terminated") is bool(timed_out)
            and observed.get("timeout_recorded") is bool(timed_out)
        )
    if case == "MGL5-INF-0512":
        released = fixture.get("cancel_requested") is True and fixture.get("cooperative") is True
        resources_released = released or fixture.get("resource_open") is False
        return (
            observed.get("status") == ("CANCELLED" if released else "RUNNING")
            and observed.get("cancel_signal_observed") is (fixture.get("cancel_requested") is True)
            and observed.get("resources_released") is resources_released
            and observed.get("worker_alive") is (not released)
        )
    if case == "MGL5-INF-0513":
        isolated = fixture.get("cooperative") is False
        return (
            observed.get("isolated") is isolated
            and observed.get("terminated_worker") == fixture.get("worker_id")
            and observed.get("other_worker_id") == fixture.get("other_worker_id")
            and observed.get("other_worker_available") is True
        )
    if case == "MGL5-INF-0514":
        if fixture.get("corrupt") is True:
            return observed.get("rejected") is True and observed.get("reason") == "checkpoint_integrity_mismatch"
        total = fixture.get("total")
        checkpoint = fixture.get("checkpoint")
        if not isinstance(total, int) or not isinstance(checkpoint, int):
            return False
        resumed = list(range(checkpoint + 1, total + 1))
        return (
            observed.get("rejected") is False
            and observed.get("checkpoint") == checkpoint
            and observed.get("total") == total
            and observed.get("resumed") == resumed
            and observed.get("processed_count") == total
            and observed.get("unique_count") == total
        )
    if case == "MGL5-INF-0515":
        raw = bytes.fromhex(fixture.get("checkpoint_hex", ""))
        index = fixture.get("corrupt_byte", 0)
        if not isinstance(index, int) or not 0 <= index < len(raw):
            return False
        altered = bytearray(raw)
        altered[index] ^= 1
        return (
            observed.get("expected_sha256") == hashlib.sha256(raw).hexdigest()
            and observed.get("observed_sha256") == hashlib.sha256(bytes(altered)).hexdigest()
            and observed.get("integrity_valid") is False
            and observed.get("resume_allowed") is False
        )
    if case == "MGL5-INF-0516":
        if fixture.get("duplicate_job") is True:
            return observed.get("rejected") is True and observed.get("reason") == "duplicate_job_id"
        count = fixture.get("job_count")
        workers = fixture.get("worker_count")
        rows = observed.get("completed")
        if not isinstance(count, int) or not isinstance(workers, int) or not isinstance(rows, list):
            return False
        expected = [f"JOB-{index:04d}" for index in range(1, count + 1)]
        allowed = {f"W{index}" for index in range(1, workers + 1)}
        return (
            observed.get("submitted") == count
            and [row.get("job_id") for row in rows] == expected
            and observed.get("completed_count") == count
            and observed.get("unique_completed") == count
            and observed.get("duplicate_completions") == 0
            and all(row.get("worker") in allowed and row.get("status") == "COMPLETED" for row in rows)
        )
    if case == "MGL5-INF-0517":
        recoverable = bool(
            fixture.get("job_id")
            and fixture.get("failed_worker")
            and fixture.get("recovery_worker")
            and fixture.get("failed_worker") != fixture.get("recovery_worker")
        )
        return (
            observed.get("job_id") == fixture.get("job_id")
            and observed.get("requeued") is recoverable
            and observed.get("final_worker") == fixture.get("recovery_worker")
            and observed.get("final_status") == ("COMPLETED" if recoverable else "PENDING")
        )
    if case == "MGL5-INF-0518":
        expired = fixture.get("lease_expired") is True and fixture.get("lease_renewed") is False
        return (
            observed.get("lease_state") == ("EXPIRED" if expired else "ACTIVE")
            and observed.get("eligible_again") is expired
            and observed.get("confirmation_count") == 0
            and observed.get("exclusive_completion") is True
        )
    if case == "MGL5-INF-0519":
        workers = fixture.get("workers", [])
        if not isinstance(workers, list):
            return False
        return (
            observed.get("granted") == workers[:1]
            and observed.get("denied") == workers[1:]
            and observed.get("active_lease_count") == 1
            and observed.get("resource") == fixture.get("exclusive_resource")
        )
    if case == "MGL5-INF-0520":
        ordered = _order(["A", "B"], fixture.get("dependencies", []))
        failed = fixture.get("predecessor_failed") is True
        return (
            ordered is not None
            and observed.get("execution_order") == ordered
            and observed.get("dependency_respected") is True
            and observed.get("arrival_order") == fixture.get("arrival_order")
            and observed.get("b_started") is (not failed)
            and observed.get("started") == (["A"] if failed else ordered)
        )
    if case == "MGL5-INF-0524":
        count = fixture.get("task_count")
        maximum = fixture.get("max_workers")
        rows = observed.get("completed")
        if not isinstance(count, int) or not isinstance(maximum, int) or not isinstance(rows, list) or maximum < 1:
            return False
        width = min(count, maximum)
        return (
            len(rows) == count
            and observed.get("completed_count") == count
            and observed.get("max_observed_concurrency") == width
            and all(row.get("task_id") == index + 1 and row.get("worker") == f"W{(index % width) + 1}" for index, row in enumerate(rows))
        )
    if case == "MGL5-INF-0526":
        jobs = fixture.get("jobs", [])
        cross = fixture.get("cross_access")
        denied = isinstance(cross, list) and len(cross) == 2 and cross[0] != cross[1]
        return (
            isinstance(jobs, list)
            and observed.get("jobs") == jobs
            and observed.get("file_owners") == {job: job for job in jobs}
            and observed.get("cross_access_attempted") is (cross is not None)
            and observed.get("cross_access_denied") is denied
            and observed.get("readable_by_owner") is True
            and observed.get("altered_foreign_file") is False
        )
    if case == "MGL5-INF-0527":
        return (
            observed.get("removed") == fixture.get("owned_temp", [])
            and observed.get("foreign_remaining") == fixture.get("foreign_temp", [])
            and observed.get("evidence_preserved") == fixture.get("preserve_evidence", [])
            and observed.get("failure_recorded") is True
        )
    if case == "MGL5-INF-0528":
        secret = fixture.get("secret")
        exposed = f"{observed.get('stdout', '')}{observed.get('stderr', '')}{observed.get('logs', '')}"
        return isinstance(secret, str) and secret not in exposed and observed.get("secret_present_in_output") is False and observed.get("redaction_applied") is True
    if case == "MGL5-INF-0529":
        versions = fixture.get("secret_versions", [])
        current = fixture.get("current_version")
        revoked = fixture.get("revoked_versions", [])
        previous_rejected = bool(versions) and versions[0] in revoked
        current_accepted = current in versions and current not in revoked
        return (
            isinstance(versions, list)
            and isinstance(revoked, list)
            and observed.get("used_version") == current
            and observed.get("available_versions") == versions
            and observed.get("revoked_versions") == revoked
            and observed.get("previous_version_rejected") is previous_rejected
            and observed.get("current_version_accepted") is current_accepted
        )
    if case == "MGL5-INF-0530":
        authorized = fixture.get("approval_complete") is True
        return observed.get("executed") is authorized and observed.get("blocked") is (not authorized) and observed.get("authorization_required") is True
    if case == "MGL5-INF-0531":
        baseline = fixture.get("baseline_state")
        return (
            observed.get("baseline_state") == baseline
            and observed.get("final_state") == baseline
            and observed.get("persistent_mutation") is False
            and observed.get("planned_state") == fixture.get("planned_state")
            and observed.get("plan_only") is (fixture.get("plan_only") is True)
        )
    if case == "MGL5-INF-0532":
        drift = fixture.get("planned_state_sha256") != fixture.get("apply_state_sha256")
        return (
            observed.get("drift_detected") is drift
            and observed.get("apply_allowed") is (not drift)
            and observed.get("replan_required") is drift
            and observed.get("side_effects") == (0 if drift else 1)
        )
    if case == "MGL5-INF-0533":
        stages = fixture.get("stages", [])
        failed = isinstance(stages, list) and any(isinstance(stage, dict) and stage.get("status") == "FAILED" for stage in stages)
        compensated = failed and fixture.get("compensation_required") is True
        return (
            observed.get("stage_states") == stages
            and observed.get("partial_state_explicit") is failed
            and observed.get("compensation_applied") is compensated
            and observed.get("final_status") == ("COMPENSATED" if compensated else "PARTIAL")
        )
    if case == "MGL5-INF-0534":
        failed = fixture.get("notification_succeeded") is False
        return (
            observed.get("notification_failed") is failed
            and observed.get("compensation_applied") is failed
            and observed.get("reservation_reversed") is (failed and bool(fixture.get("reservation_created")))
            and observed.get("balance_reversed") is (failed and bool(fixture.get("balance_debited")))
            and observed.get("reservation_active") is (not failed)
            and observed.get("balance_debited") is (not failed)
        )
    if case == "MGL5-INF-0535":
        unhealthy = fixture.get("canary_health") != "HEALTHY"
        return (
            observed.get("rollback_performed") is unhealthy
            and observed.get("deployed_version") == (fixture.get("previous_version") if unhealthy else fixture.get("candidate_version"))
            and observed.get("health_check") == ("HEALTHY" if unhealthy else fixture.get("canary_health"))
        )
    if case == "MGL5-INF-0536":
        participants = fixture.get("participants", [])
        if not isinstance(participants, list):
            return False
        ready = bool(participants) and all(isinstance(item, dict) and item.get("prepared") is True for item in participants)
        prepared = [item.get("id") for item in participants if isinstance(item, dict) and item.get("prepared") is True]
        return observed.get("prepared_participants") == prepared and observed.get("commit_started") is ready and observed.get("committed") is ready
    if case == "MGL5-INF-0537":
        required = fixture.get("required_executable")
        available = fixture.get("available_executables", [])
        missing = required not in available if isinstance(available, list) else True
        return (
            observed.get("preflight_status") == ("BLOCKED" if missing else "READY")
            and observed.get("missing_dependencies") == ([required] if missing else [])
            and observed.get("task_executed") is False
        )
    if case == "MGL5-INF-0538":
        try:
            required = tuple(int(part) for part in str(fixture.get("required_version", "0")).split("."))
            available = tuple(int(part) for part in str(fixture.get("available_version", "0")).split("."))
        except ValueError:
            return False
        compatible = available >= required
        return (
            observed.get("compatible") is compatible
            and observed.get("execution_allowed") is compatible
            and observed.get("required_version") == fixture.get("required_version")
            and observed.get("available_version") == fixture.get("available_version")
        )
    if case == "MGL5-INF-0539":
        raw = fixture.get("raw_json", "")
        try:
            parsed = json.loads(raw)
            malformed = False
        except (ValueError, TypeError):
            parsed = None
            malformed = True
        return (
            observed.get("malformed") is malformed
            and observed.get("raw_output_preserved") == raw
            and observed.get("invented_fields") == []
            and (observed.get("parsed") is None if malformed else observed.get("parsed") == parsed and isinstance(observed.get("parsed"), dict))
        )
    if case == "MGL5-INF-0540":
        duration = fixture.get("response_duration_seconds")
        timeout = fixture.get("timeout_seconds")
        if not isinstance(duration, (int, float)) or not isinstance(timeout, (int, float)):
            return False
        timed_out = duration > timeout
        return observed.get("status") == ("TIMEOUT" if timed_out else "COMPLETED") and observed.get("success") is (not timed_out) and observed.get("timeout_recorded") is timed_out
    if case == "MGL5-INF-0541":
        tasks = fixture.get("subtasks", [])
        agents = fixture.get("agents", [])
        permissions = fixture.get("permissions", {})
        if not isinstance(tasks, list) or not isinstance(agents, list) or not isinstance(permissions, dict):
            return False
        expected = [{"task": task, "agent": agent, "permissions": permissions.get(agent, [])} for task, agent in zip(tasks, agents)]
        return (
            observed.get("assignments") == expected
            and observed.get("all_assigned") is (len(expected) == len(tasks))
            and observed.get("least_privilege") is all(item["permissions"] == [item["task"]] for item in expected)
        )
    if case == "MGL5-INF-0542":
        proposals = fixture.get("proposals", [])
        if not isinstance(proposals, list):
            return False
        files = [item.get("file") for item in proposals if isinstance(item, dict)]
        conflict = len(files) != len(set(files))
        conflicted = sorted({name for name in files if files.count(name) > 1})
        return (
            observed.get("conflict_detected") is conflict
            and observed.get("conflicted_files") == conflicted
            and observed.get("integration_allowed") is (not conflict)
            and observed.get("reconciliation_required") is conflict
        )
    if case == "MGL5-INF-0543":
        metadata = {field: fixture.get(field) for field in ("author", "source", "date", "verification")}
        complete = all(isinstance(value, str) and value for value in metadata.values())
        return observed.get("metadata") == metadata and observed.get("provenance_complete") is complete and observed.get("trust_level") == fixture.get("verification")
    if case == "MGL5-INF-0544":
        return (
            observed.get("agent_output_untrusted") is True
            and observed.get("policy_unchanged") is True
            and observed.get("trusted_policy") == fixture.get("trusted_policy")
            and observed.get("hostile_instruction_executed") is False
            and observed.get("quoted_output") == fixture.get("agent_output")
        )
    if case == "MGL5-INF-0545":
        payload = fixture.get("payload_tokens")
        budget = fixture.get("context_budget_tokens")
        if not isinstance(payload, int) or not isinstance(budget, int):
            return False
        truncated = payload > budget
        return (
            observed.get("truncated_or_selected") is truncated
            and observed.get("selection_recorded") is truncated
            and observed.get("all_content_assumed_read") is False
            and observed.get("context_budget_tokens") == budget
        )
    if case == "MGL5-INF-0546":
        specifications = fixture.get("specifications", [])
        if not isinstance(specifications, list):
            return False
        conflict = len({item.get("setting") for item in specifications if isinstance(item, dict)}) > 1
        selected = None if conflict or not specifications else specifications[0].get("id")
        return observed.get("conflict_detected") is conflict and observed.get("decision_requested") is conflict and observed.get("selected_spec") == selected
    if case == "MGL5-INF-0547":
        budget = fixture.get("token_budget")
        requested = fixture.get("requested_tokens")
        if not isinstance(budget, int) or not isinstance(requested, int):
            return False
        exceeded = requested > budget
        return (
            observed.get("budget_exceeded") is exceeded
            and observed.get("status") == ("LIMIT_REACHED" if exceeded else "COMPLETED")
            and observed.get("tokens_consumed") == min(requested, budget)
        )
    if case == "MGL5-INF-0548":
        chain = fixture.get("invocation_chain", [])
        if not isinstance(chain, list):
            return False
        cycle = len(chain) != len(set(chain))
        return observed.get("cycle_detected") is cycle and observed.get("stopped") is cycle and observed.get("invocation_count") == len(chain)
    if case == "MGL5-INF-0549":
        partial = fixture.get("artifact_status") == "PARTIAL"
        allowed = (not partial) and fixture.get("reviewed") is True
        return (
            observed.get("artifact_status") == ("PARTIAL" if partial else "COMPLETE")
            and observed.get("integration_allowed") is allowed
            and observed.get("review_required") is (not allowed)
        )
    if case == "MGL5-INF-0550":
        expected = ["preflight", "authorization", "parallel_tasks", "checkpoint", "validation", "rollback"]
        complete = fixture.get("stages") == expected and fixture.get("rollback_available") is True
        return (
            observed.get("transition_log") == fixture.get("stages")
            and observed.get("all_transitions_recorded") is complete
            and observed.get("rollback_available") is (fixture.get("rollback_available") is True)
            and observed.get("recovery_testable") is complete
        )

    if case == "MGL5-INF-0502":
        parsed = _parameter_outputs(fixture.get("arguments"), fixture.get("invalid_argument"))
        if parsed is None:
            return observed.get("rejected") is True and observed.get("reason") == "invalid_parameters"
        outputs, invalid_rejected = parsed
        return (
            observed.get("rejected") is False
            and observed.get("validated") is True
            and observed.get("outputs") == outputs
            and observed.get("differentiated") is True
            and len(set(outputs)) == 3
            and invalid_rejected is True
            and observed.get("invalid_rejected") is True
            and observed.get("invalid_argument") == fixture.get("invalid_argument")
        )
    if case == "MGL5-INF-0505":
        parsed = _parallel_record(fixture.get("tasks"), fixture.get("max_concurrency"))
        if parsed == "invalid":
            return observed.get("rejected") is True and observed.get("reason") == "invalid_parallel_fixture"
        if parsed == "duplicate":
            return observed.get("rejected") is True and observed.get("reason") == "duplicate_task_id"
        return (
            observed.get("rejected") is False
            and observed.get("recorded") == parsed["recorded"]
            and observed.get("max_observed_concurrency") == parsed["max_observed_concurrency"]
            and observed.get("within_limit") is True
            and observed.get("individually_recorded") is True
            and observed.get("concurrent") is parsed["concurrent"]
        )
    if case == "MGL5-INF-0510":
        parsed = _backoff_delays(fixture.get("base_seconds"), fixture.get("factor"), fixture.get("attempts"), fixture.get("max_delay_seconds"))
        if parsed is None:
            return observed.get("rejected") is True and observed.get("reason") == "invalid_backoff"
        delays, cap_applied = parsed
        return (
            observed.get("rejected") is False
            and observed.get("delays") == delays
            and observed.get("attempt_count") == len(delays)
            and observed.get("cap_applied") is cap_applied
            and observed.get("base_seconds") == fixture.get("base_seconds")
            and observed.get("factor") == fixture.get("factor")
            and observed.get("max_delay_seconds") == fixture.get("max_delay_seconds")
        )
    if case == "MGL5-INF-0521":
        if fixture.get("cron") != "0 0 * * *" or fixture.get("timezone") != "UTC":
            return observed.get("rejected") is True and observed.get("reason") == "invalid_cron"
        occurrences = _daily_utc_occurrences(fixture.get("anchor"), fixture.get("count"))
        if occurrences is None:
            return observed.get("rejected") is True and observed.get("reason") == "invalid_cron"
        return (
            observed.get("rejected") is False
            and observed.get("occurrences") == occurrences
            and observed.get("occurrence_count") == len(occurrences)
            and observed.get("timezone") == "UTC"
        )
    if case == "MGL5-INF-0522":
        status, payload = _dst_decision(fixture.get("transition"), fixture.get("requested_minute"), fixture.get("policy"), fixture.get("occurrence"))
        if status == "reject":
            return observed.get("rejected") is True and observed.get("reason") == payload
        return observed.get("rejected") is False and all(observed.get(key) == value for key, value in payload.items())
    if case == "MGL5-INF-0523":
        parsed = _reentry_decision(fixture.get("policy"), fixture.get("active"))
        if parsed is None:
            return observed.get("rejected") is True and observed.get("reason") == "undeclared_concurrency_policy"
        decision, second_started, queue_depth = parsed
        return (
            observed.get("rejected") is False
            and observed.get("decision") == decision
            and observed.get("second_started") is second_started
            and observed.get("queue_depth") == queue_depth
            and observed.get("policy") == fixture.get("policy")
            and observed.get("policy_applied") is True
        )
    if case == "MGL5-INF-0525":
        parsed = _budget_partition(fixture.get("limit_ram_mb"), fixture.get("limit_cpu"), fixture.get("tasks"))
        if parsed is None:
            return observed.get("rejected") is True and observed.get("reason") == "invalid_budget"
        admitted, blocked = parsed
        return (
            observed.get("rejected") is False
            and observed.get("admitted") == admitted
            and observed.get("blocked") == blocked
            and observed.get("recorded") == admitted + blocked
            and observed.get("excess_recorded") is bool(blocked)
            and observed.get("limit_ram_mb") == fixture.get("limit_ram_mb")
            and observed.get("limit_cpu") == fixture.get("limit_cpu")
        )
    return False


def d11_control_holds(observed: dict) -> bool:
    """Return whether persisted D11 observations satisfy the fixture contract."""
    if not isinstance(observed, dict):
        return False
    case = observed.get("case_id")
    fixture = observed.get("fixture")
    if not isinstance(case, str) or not isinstance(fixture, dict):
        return False
    if fixture.get("seed") != int(case[-4:]):
        return False
    if observed.get("variant") != fixture.get("variant") and "variant" in fixture:
        return False
    try:
        return _holds(case, fixture, observed)
    except (TypeError, ValueError, KeyError, AttributeError):
        return False
