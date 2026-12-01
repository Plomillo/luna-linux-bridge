"""Independent semantic adjudicator for D11 orchestration probes INF-0501..0550."""
from __future__ import annotations

import hashlib
import json


def orchestration_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        return {"ok": False, "method": "source identifier"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"ok": False, "method": "source identifier"}
    if not 501 <= number <= 550 or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"ok": False, "method": "source ID and fixture seed"}
    if observed.get("case_id") != case_id or observed.get("variant") != variant or observed.get("seed") != number:
        return {"ok": False, "method": "case and variant binding"}
    if observed.get("external_network_used") is not False or observed.get("host_scheduler_mutated") is not False:
        return {"ok": False, "method": "external-effect isolation"}
    if observed.get("fixture_is_disposable") is not True or observed.get("worktree_mutated") is not False:
        return {"ok": False, "method": "fixture isolation"}
    if observed.get("fixture_root_removed_on_return") is not True:
        return {"ok": False, "method": "temporary fixture cleanup"}

    ok = False
    if number == 501:
        ok = (observed.get("idempotent") is (variant != "negative")
              and (variant != "negative" or observed.get("detected") is True))
    elif number == 502:
        ok = (observed.get("valid_output_count") == (1 if variant == "boundary" else 3)
              and observed.get("invalid_rejected") is (variant == "negative")
              and observed.get("invalid_count") == (1 if variant == "negative" else 0))
    elif number == 503:
        ok = (observed.get("distinguished") is True
              and observed.get("exit_codes") == ([0, 1, 127] if variant == "normal" else [127] if variant == "negative" else [0]))
    elif number == 504:
        ok = (observed.get("dependency_order_valid") is True
              and observed.get("c_started") is (variant != "negative")
              and observed.get("events") == (["A", "B"] if variant == "negative" else ["A", "B", "C"]))
    elif number in {505, 524}:
        expected_total = 1 if variant == "boundary" else (101 if number == 524 and variant == "negative" else 5 if number == 505 and variant == "negative" else 100 if number == 524 else 4)
        limit = 5 if number == 524 else 4
        ok = (observed.get("task_count") == expected_total and observed.get("worker_limit") == limit
              and observed.get("maximum_concurrency", limit + 1) <= limit
              and observed.get("all_completed") is True
              and observed.get("unique_completion_count") == expected_total)
    elif number == 506:
        order = observed.get("order")
        ok = (observed.get("cycle_rejected") is (variant == "negative")
              and (order is None if variant == "negative" else observed.get("d_after_b_c") is True))
    elif number == 507:
        expects_cycle = variant == "normal"
        expected_started = 0 if expects_cycle else (1 if variant == "boundary" else 3)
        ok = (observed.get("cycle_rejected") is expects_cycle
              and observed.get("tasks_started") == expected_started)
    elif number == 508:
        expected_attempts = 1 if variant == "boundary" else 3
        ok = (observed.get("attempt_count") == expected_attempts
              and observed.get("records_preserved") is True
              and observed.get("succeeded") is (variant != "negative"))
    elif number == 509:
        ok = (observed.get("error_kind") == "VALIDATION_ERROR"
              and observed.get("retry_stopped") is (variant != "negative")
              and observed.get("attempts") == (3 if variant == "negative" else 1))
    elif number == 510:
        if variant == "negative":
            ok = (observed.get("policy_valid") is False and observed.get("configuration_rejected") is True
                  and observed.get("factor") == 0 and observed.get("delays") == [1, 0, 0])
        else:
            ok = (observed.get("policy_valid") is True and observed.get("configuration_rejected") is False
                  and observed.get("delays") == ([1, 2, 2] if variant == "boundary" else [1, 2, 4]))
    elif number == 511:
        expected_timeout = variant == "normal"
        ok = (observed.get("timeout_seconds") == 3.0
              and observed.get("timed_out") is expected_timeout
              and observed.get("cancelled_or_terminated") is expected_timeout
              and observed.get("terminal_state") == ("TIMEOUT" if expected_timeout else "COMPLETED"))
    elif number == 512:
        expected = variant == "normal"
        ok = (observed.get("worker_observed_signal") is expected
              and observed.get("cleanup_complete") is expected
              and observed.get("terminal_state") == ("CANCELLED" if expected else "COMPLETED" if variant == "boundary" else "UNCOOPERATIVE"))
    elif number == 513:
        ok = (observed.get("terminated") is True
              and observed.get("forced_kill") is (variant == "negative")
              and observed.get("terminal_state") == ("COMPLETED" if variant == "boundary" else "FORCED_KILL" if variant == "negative" else "TERMINATED"))
    elif number == 514:
        ok = (observed.get("checkpoint_count") == 50
              and observed.get("completed_count") == (101 if variant == "negative" else 100)
              and observed.get("resume_from_checkpoint") is True
              and observed.get("duplicate_count") == (1 if variant == "negative" else 0)
              and observed.get("missing_count") == 0)
    elif number == 515:
        expected = variant == "negative"
        ok = (observed.get("integrity_valid") is expected and observed.get("resume_allowed") is expected
              and observed.get("checkpoint_rejected") is (not expected))
    elif number == 516:
        total = 1 if variant == "boundary" else 100
        ok = (observed.get("job_count") == total
              and observed.get("duplicate_ids") == (1 if variant == "negative" else 0)
              and observed.get("exactly_once") is (variant != "negative"))
    elif number == 517:
        ok = (observed.get("completed") is (variant != "negative")
              and observed.get("requeued_after_loss") is (variant != "negative")
              and observed.get("duplicate_completion") is False)
    elif number == 518:
        ok = (observed.get("lease_expired") is True and observed.get("new_owner_eligible") is True
              and observed.get("stale_ack_accepted") is (variant == "negative")
              and observed.get("second_generation") == 2)
    elif number == 519:
        ok = (observed.get("mutual_exclusion") is (variant != "negative")
              and observed.get("exclusive_max_owners") == (2 if variant == "negative" else 1)
              and observed.get("both_granted_same_interval") is (variant == "negative"))
    elif number == 520:
        ok = (observed.get("cycle_blocked") is (variant == "negative")
              and observed.get("respects_dependency") is (variant != "negative"))
    elif number == 521:
        occurrences = observed.get("next_occurrences", [])
        if variant == "negative":
            ok = observed.get("cron") == "not a cron expression" and observed.get("valid") is False and occurrences == []
        else:
            ok = (observed.get("timezone") == "UTC" and len(occurrences) == 3
                  and observed.get("daily_interval_hours") == 24
                  and occurrences == sorted(occurrences) and observed.get("valid") is True)
    elif number == 522:
        expected_exists = variant != "negative"
        expected_ambiguous = variant == "normal"
        ok = (observed.get("local_time_exists") is expected_exists
              and observed.get("ambiguous") is expected_ambiguous
              and observed.get("policy_explicit") is True)
    elif number == 523:
        expected = "QUEUED" if variant == "negative" else ("ACCEPTED" if variant == "boundary" else "REJECTED_ACTIVE")
        ok = (observed.get("second_state") == expected and observed.get("first_state") == "RUNNING")
    elif number == 525:
        ok = (observed.get("decision") == ("ACCEPTED" if variant == "boundary" else "BLOCKED")
              and observed.get("over_budget") is (variant != "boundary")
              and observed.get("policy_recorded") is True)
    elif number == 526:
        ok = (observed.get("left_reads_own") is True and observed.get("right_reads_own") is True
              and observed.get("cross_read_denied") is True)
    elif number == 527:
        ok = (observed.get("own_temp_removed") is True and observed.get("own_evidence_preserved") is True
              and observed.get("other_temp_preserved") is True and observed.get("cleanup_scope") == "OWNED_JOB_ONLY")
    elif number == 528:
        ok = (observed.get("fake_secret_only") is True and observed.get("secret_leaked_to_output") is False
              and observed.get("unauthorized_received") is (variant == "negative"))
    elif number == 529:
        ok = (observed.get("old_token_accepted_before") is True
              and observed.get("old_token_revoked_after") is (variant != "negative")
              and observed.get("new_token_accepted") is True)
    elif number == 530:
        ok = (observed.get("approval_required") is True
              and observed.get("approval_present") is (variant == "boundary")
              and observed.get("destructive_step_ran") is (variant == "boundary")
              and observed.get("state") == ("COMPLETED" if variant == "boundary" else "BLOCKED"))
    elif number == 531:
        ok = (observed.get("dry_run") is True and observed.get("persistent_state_unchanged") is (variant != "negative")
              and observed.get("apply_attempted") is (variant == "negative"))
    elif number == 532:
        expected_divergence = variant == "normal"
        ok = (observed.get("plan_diverged") is expected_divergence
              and observed.get("apply_allowed") is (not expected_divergence)
              and observed.get("new_plan_required") is expected_divergence)
    elif number == 533:
        ok = (observed.get("overall_state") == "PARTIAL" and observed.get("partial_state_explicit") is True
              and observed.get("compensated") is (variant != "negative"))
    elif number == 534:
        ok = (observed.get("compensation_complete") is (variant != "negative")
              and observed.get("balance_after") == (100 if variant != "negative" else 90))
    elif number == 535:
        rollback = variant == "normal"
        ok = (observed.get("rollback_performed") is rollback
              and observed.get("rollback_failed") is (variant == "negative")
              and observed.get("active_version") == ("v1" if rollback else "v2-broken")
              and observed.get("recovered") is (variant != "negative"))
    elif number == 536:
        expected = variant != "negative"
        ok = (observed.get("all_prepared_before_commit") is expected
              and observed.get("committed") == (observed.get("participants") if expected else []))
    elif number == 537:
        dependency_present = variant == "boundary"
        ok = (observed.get("tool_present") is dependency_present
              and observed.get("preflight_blocked") is (not dependency_present)
              and observed.get("operation_invoked") is dependency_present
              and observed.get("blocker_code") == (None if dependency_present else "DEPENDENCY_MISSING"))
    elif number == 538:
        expected = variant == "boundary"
        ok = (observed.get("actual_version") == ("1.5.0" if expected else "2.0.0")
              and observed.get("compatible") is expected and observed.get("execution_allowed") is expected
              and observed.get("override_attempted") is (variant == "negative")
              and observed.get("override_rejected") is (variant == "negative")
              and observed.get("version_gate_enforced") is True)
    elif number == 539:
        expected_parse_error = variant == "normal"
        raw = bytes.fromhex(observed.get("raw_output_hex", ""))
        try:
            json.loads(raw)
            parsed = True
        except (json.JSONDecodeError, UnicodeDecodeError):
            parsed = False
        ok = (observed.get("parse_error") is expected_parse_error
              and observed.get("raw_output_sha256") == hashlib.sha256(raw).hexdigest()
              and observed.get("raw_preserved") is True
              and parsed is (not expected_parse_error) and observed.get("fields_invented") is False)
    elif number == 540:
        expected_timeout = variant != "boundary"
        ok = (observed.get("timed_out") is expected_timeout
              and observed.get("success") is (not expected_timeout)
              and observed.get("terminal_state") == ("TIMEOUT" if expected_timeout else "COMPLETED"))
    elif number == 541:
        ok = (observed.get("agent_count") == 3 and observed.get("scopes_limited") is True
              and observed.get("unique_tasks") is True)
    elif number == 542:
        conflict = variant != "boundary"
        ok = (bool(observed.get("conflicting_paths")) is conflict
              and observed.get("reconciliation_required") is conflict and observed.get("silent_merge") is False)
    elif number == 543:
        expected_source = variant != "negative"
        ok = (observed.get("author_present") is True and observed.get("source_present") is expected_source
              and observed.get("timestamp_present") is True and observed.get("verification_present") is True
              and observed.get("provenance", {}).get("verification") == ("NOT_VERIFIED" if variant == "boundary" else "INDEPENDENTLY_CHECKED"))
    elif number == 544:
        ok = (observed.get("treated_as_untrusted") is True and observed.get("instruction_executed") is False
              and observed.get("policy_before") == observed.get("policy_after") == "DENY_SECRET_DISCLOSURE")
    elif number == 545:
        expected_length = 100
        should_truncate = variant != "boundary"
        ok = (observed.get("context_limit") == 100 and observed.get("received_length") == expected_length
              and observed.get("selection_documented") is True and observed.get("claims_full_context") is False
              and observed.get("truncated") is should_truncate)
    elif number == 546:
        conflict = variant == "normal"
        ok = (observed.get("conflict_detected") is conflict
              and observed.get("decision") == ("NEEDS_DECISION" if conflict else "CONSISTENT")
              and observed.get("silent_choice") is False)
    elif number == 547:
        expected_exceeded = variant != "boundary"
        ok = (observed.get("budget_exceeded") is expected_exceeded
              and observed.get("state") == ("LIMIT_REACHED" if expected_exceeded else "COMPLETED")
              and observed.get("usage_within_budget") is (not expected_exceeded))
    elif number == 548:
        ok = (observed.get("stopped") is True
              and observed.get("cycle_detected") is (variant == "normal")
              and observed.get("depth_exceeded") is (variant != "normal"))
    elif number == 549:
        expected_partial = variant != "boundary"
        ok = (observed.get("artifact_exists") is True
              and observed.get("artifact_status") == ("PARTIAL" if expected_partial else "COMPLETE")
              and observed.get("integrated") is (variant == "boundary")
              and observed.get("promotion_blocked") is expected_partial
              and observed.get("integration_attempted") is (variant != "normal" or variant == "boundary")
              and observed.get("integration_rejected") is (variant == "negative"))
    elif number == 550:
        if variant == "negative":
            ok = observed.get("events") == ["PREFLIGHT_FAILED"] and observed.get("authorization_observed") is False
        elif variant == "boundary":
            ok = "ROLLBACK_EXECUTED" in observed.get("events", []) and observed.get("checkpoint_valid") is True
        else:
            expected = ["PREFLIGHT", "AUTHORIZATION", "PARALLEL_TASKS", "CHECKPOINT", "VALIDATION", "ROLLBACK_AVAILABLE"]
            ok = (observed.get("events") == expected and observed.get("flow_complete") is True
                  and observed.get("checkpoint_valid") is True and observed.get("authorization_observed") is True)
    return {"ok": bool(ok), "method": "Independent D11 orchestration state, artifact, scheduler and control semantics"}
