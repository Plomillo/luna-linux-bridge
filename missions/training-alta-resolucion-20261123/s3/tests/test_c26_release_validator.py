import pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from release_validator import IndependentReleaseValidator
def test_c26_requires_two_independent_native_wayland_clean_installations(tmp_path):
 for n in ("deb","sh","manifest"): (tmp_path/n).write_text(n)
 v=IndependentReleaseValidator(deb_path=tmp_path/"deb",shell_path=tmp_path/"sh",manifest_path=tmp_path/"manifest")
 missing=v.validate_report({})
 assert missing["status"]=="BLOCKED"
 report={"clean_vm_installations":{k:{"state":"PASS","target_os":"Debian GNU/Linux 13","desktop":"KDE Plasma","display_protocol":"Wayland","native_wayland":True} for k in ("deb","shell")},
   "functional_parity":True,"independent_environments":True}
 assert v.validate_report(report)["status"]=="PASS"
 report["clean_vm_installations"]["shell"]["display_protocol"]="X11"
 assert v.validate_report(report)["status"]=="BLOCKED"
def test_c26_no_qemu_media_means_no_installs(tmp_path):
 for n in ("deb","sh","manifest"): (tmp_path/n).write_text(n)
 v=IndependentReleaseValidator(deb_path=tmp_path/"deb",shell_path=tmp_path/"sh",manifest_path=tmp_path/"manifest")
 vm=v.inspect_virtualization()
 assert vm["clean_vm_installations"]["deb"]["state"]=="NOT_RUN" and vm["native_wayland_verified"] is False


def test_c26_v12_supervisor_accepts_only_consistent_exit_and_report():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_execution_contract import validate_c26_executor_completion

    binding = ("task-1", "plan-1", "a" * 64,
               "work/c05-v4-d15-control-repair-20261202", "b" * 40)
    blocked = {"condition_id":"C26","task_id":"task-1","plan_id":"plan-1",
               "plan_sha256":"a"*64,"branch":binding[3],"source_commit":binding[4],
               "status":"BLOCKED"}
    passed = dict(blocked, status="PASS")
    assert validate_c26_executor_completion(1, blocked, *binding) == "BLOCKED"
    assert validate_c26_executor_completion(0, passed, *binding) == "PASS"


def test_c26_v12_supervisor_rejects_zero_exit_with_blocked_report():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_execution_contract import validate_c26_executor_completion
    report={"condition_id":"C26","task_id":"task-1","plan_id":"plan-1",
        "plan_sha256":"a"*64,"branch":"work/c05-v4-d15-control-repair-20261202",
        "source_commit":"b"*40,"status":"BLOCKED"}
    with pytest.raises(RuntimeError, match="ZERO_EXIT_WITH_NONPASS_REPORT"):
        validate_c26_executor_completion(0,report,"task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)


def test_c26_v12_supervisor_rejects_nonzero_exit_without_blocked_report():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_execution_contract import validate_c26_executor_completion
    report={"condition_id":"C26","task_id":"task-1","plan_id":"plan-1",
        "plan_sha256":"a"*64,"branch":"work/c05-v4-d15-control-repair-20261202",
        "source_commit":"b"*40,"status":"PASS"}
    with pytest.raises(RuntimeError, match="NONZERO_EXIT_WITHOUT_BLOCKED_REPORT"):
        validate_c26_executor_completion(1,report,"task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)


def test_c26_v12_supervisor_rejects_report_plan_binding_mismatch():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custosz12"))
    from c26_execution_contract import validate_c26_executor_completion
    report={"condition_id":"C26","task_id":"other-task","plan_id":"plan-1",
        "plan_sha256":"a"*64,"branch":"work/c05-v4-d15-control-repair-20261202",
        "source_commit":"b"*40,"status":"BLOCKED"}
    with pytest.raises(RuntimeError, match="REPORT_BINDING_MISMATCH"):
        validate_c26_executor_completion(1,report,"task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)


def test_c26_install_clone_receives_exact_source_commit_binding():
    import pathlib
    s3 = pathlib.Path(__file__).resolve().parents[1]
    source = (s3 / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    assert "def install_on_clone(base,method,expected_head):" in source
    assert 'deb=install_on_clone(base,"deb",head)' in source
    assert 'shell=install_on_clone(base,"shell",head)' in source
    assert 'if source_commit!=expected_head:' in source
