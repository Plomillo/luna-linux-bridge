import pathlib
import sys
import pytest

S3=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(S3/"runtime"),str(S3/"runtime/custoszv12"),
              str(S3/"runtime/louksna-agent"),"/opt/custosz/CUSTOSZV12.pyz"]
from c06_c26_campaign_worker import validate_c26_executor_completion

def report(status="BLOCKED"):
    return {"condition_id":"C26","task_id":"task-1","plan_id":"plan-1",
            "plan_sha256":"a"*64,"branch":"work/c05-v4-d15-control-repair-20261202",
            "source_commit":"b"*40,"status":status}

def test_supervisor_maps_nonzero_exit_and_bound_blocked_report_to_blocked():
    assert validate_c26_executor_completion(1,report(), "task-1","plan-1","a"*64,
        "work/c05-v4-d15-control-repair-20261202","b"*40)=="BLOCKED"

def test_supervisor_accepts_zero_exit_only_with_pass_report():
    assert validate_c26_executor_completion(0,report("PASS"), "task-1","plan-1","a"*64,
        "work/c05-v4-d15-control-repair-20261202","b"*40)=="PASS"

def test_supervisor_rejects_zero_exit_with_blocked_report():
    with pytest.raises(RuntimeError,match="ZERO_EXIT_WITH_NONPASS_REPORT"):
        validate_c26_executor_completion(0,report(), "task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)

def test_supervisor_rejects_nonzero_exit_without_blocked_report():
    with pytest.raises(RuntimeError,match="NONZERO_EXIT_WITHOUT_BLOCKED_REPORT"):
        validate_c26_executor_completion(1,report("PASS"), "task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)

def test_supervisor_rejects_task_or_plan_binding_mismatch():
    bad=report();bad["task_id"]="other-task"
    with pytest.raises(RuntimeError,match="REPORT_BINDING_MISMATCH"):
        validate_c26_executor_completion(1,bad,"task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)
