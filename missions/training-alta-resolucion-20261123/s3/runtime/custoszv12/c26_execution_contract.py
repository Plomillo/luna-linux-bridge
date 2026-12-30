"""C26 executor exit/report contract shared by the V12 supervisor and regression tests."""

def validate_c26_executor_completion(returncode, report, task_id, plan_id, plan_sha, branch, head):
    if not isinstance(report, dict):
        raise RuntimeError("C26_EXECUTOR_REPORT_INVALID")
    binding_ok = (
        report.get("condition_id") == "C26"
        and report.get("task_id") == task_id
        and report.get("plan_id") == plan_id
        and report.get("plan_sha256") == plan_sha
        and report.get("branch") == branch
        and report.get("source_commit") == head
    )
    if not binding_ok:
        raise RuntimeError("C26_EXECUTOR_REPORT_BINDING_MISMATCH")
    status = report.get("status")
    if status not in {"PASS", "BLOCKED"}:
        raise RuntimeError("C26_EXECUTOR_REPORT_STATUS_INVALID")
    if returncode == 0 and status != "PASS":
        raise RuntimeError("C26_EXECUTOR_ZERO_EXIT_WITH_NONPASS_REPORT")
    if returncode != 0 and status != "BLOCKED":
        raise RuntimeError("C26_EXECUTOR_NONZERO_EXIT_WITHOUT_BLOCKED_REPORT")
    return status
