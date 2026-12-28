import hashlib,json,pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from remote_reasoning import RemoteReasoningClient
from resource_budget import ResourceBudget
class Bridge:
 plan_id="plan-1";plan_sha="a"*64
 def __init__(self):self.args=None
 def dispatch(self,*a,**kw):self.args=(a,kw);return {"dispatch_requested":True,"workflow_run_id":None}
def test_remote_reasoning_dispatch_is_hash_bound_and_remote_only():
 b=Bridge();m={"runner":"ubuntu-24.04","inference":"remote","model":"declared"}
 c=RemoteReasoningClient(b,workflow_id="reasoning.yml",ref="work/branch",model_manifest=m)
 out=c.dispatch(session_id="session-1",prompt="solve",context={"source_hashes":[]},operation_id="dispatch-1")
 assert out["local_inference"] is False and out["envelope"]["plan_sha256"]=="a"*64
def test_remote_reasoning_rejects_tampered_or_cross_task_result():
 b=Bridge();c=RemoteReasoningClient(b,workflow_id="reasoning.yml",ref="main",model_manifest={"model":"x"})
 result={"schema":"louksna.remote-reasoning.result.v1","task_id":"t","plan_sha256":"a"*64,
  "model_manifest_sha256":c.manifest_sha,"result":{"answer":42},"result_sha256":hashlib.sha256(c._canonical({"answer":42})).hexdigest(),"workflow_run_id":12}
 assert c.validate_result(result,expected_task_id="t",expected_plan_sha256="a"*64)["status"]=="VALIDATED"
 with pytest.raises(RuntimeError,match="BINDING"):c.validate_result(result,expected_task_id="other",expected_plan_sha256="a"*64)
 result["result"]["answer"]=41
 with pytest.raises(RuntimeError,match="HASH"):c.validate_result(result,expected_task_id="t",expected_plan_sha256="a"*64)
def test_remote_reasoning_payload_limit_is_fail_closed():
 b=Bridge();c=RemoteReasoningClient(b,workflow_id="r",ref="main",model_manifest={"x":"y"},max_payload_bytes=1024)
 with pytest.raises(ValueError,match="TOO_LARGE"):c.create_envelope(session_id="s",prompt="z"*2000,context={})
def test_resource_budget_never_reserves_to_target():
 snapshot=ResourceBudget().snapshot()
 assert snapshot.artificial_reservation is False and snapshot.target_memory_bytes==1_073_741_824
