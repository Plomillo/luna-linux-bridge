import pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from approval_gate import ApprovalGate,PLAN_FIELDS
from stop_resume import StopResumeController
def full_plan():
 return {k:({"files":[]} if k in {"files","branches","dependencies","tools","operations","tests","acceptance_criteria","checkpoints","resources","risks","repair_plan"} else "value") for k in PLAN_FIELDS}
def test_material_plan_requires_hash_bound_user_approval_and_single_use(tmp_path):
 g=ApprovalGate(tmp_path/"plans.sqlite3");p=g.create_plan(full_plan(),plan_id="p",version=1)
 with pytest.raises(PermissionError):g.start_once("p",1,p["plan_sha256"])
 g.approve("p",1,p["plan_sha256"],user_id="user-1")
 run=g.start_once("p",1,p["plan_sha256"])
 with pytest.raises(PermissionError):g.start_once("p",1,p["plan_sha256"])
 assert g.finish("p",1,run["execution_id"],{"ok":True})["state"]=="COMPLETED"
def test_plan_hash_and_missing_fields_fail_closed(tmp_path):
 g=ApprovalGate(tmp_path/"p.sqlite3")
 with pytest.raises(ValueError,match="FIELDS_MISSING"):g.create_plan({"objective":"x"})
 p=g.create_plan(full_plan())
 with pytest.raises(RuntimeError,match="HASH_MISMATCH"):g.approve(p["plan_id"],1,"0"*64,user_id="x")
def test_explicit_stop_checkpoints_and_resume_without_session_coupling(tmp_path):
 calls=[]
 def cp(task):calls.append(task);return {"sha256":"a"*64}
 c=StopResumeController(tmp_path/"s.sqlite3",checkpoint_writer=cp)
 c.register("t","b"*64)
 assert c.disconnect_session("voice","t")["task_cancelled"] is False
 with pytest.raises(PermissionError):c.explicit_stop("t","adios",reason="wrong command")
 paused=c.explicit_stop("t","detener tarea",reason="user requested")
 assert paused["state"]=="PAUSED" and calls==["t"]
 resumed=c.resume("t",checkpoint_sha256="a"*64)
 assert resumed["state"]=="RESUMED" and resumed["execution_version"]==2

def test_c22_executor_uses_resume_checkpoint_sha256_parameter():
    import ast
    import pathlib
    executor = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c22_live_executor.py"
    tree = ast.parse(executor.read_text())
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "resume"
    ]
    assert len(calls) == 1
    assert any(keyword.arg == "checkpoint_sha256" for keyword in calls[0].keywords)
    assert not any(keyword.arg == "checkpoint_sha" for keyword in calls[0].keywords)

