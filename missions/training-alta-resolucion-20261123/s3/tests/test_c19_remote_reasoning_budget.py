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


def test_c19_uses_pinned_open_source_runner_and_not_paid_ai():
 root=pathlib.Path(__file__).resolve().parents[4]
 workflow=(root/".github"/"workflows"/"c19-remote-reasoning.yml").read_text()
 assert "runs-on: ubuntu-24.04" in workflow
 assert "llama-cli" in workflow and "--file .c19/prompt.txt" in workflow
 assert "COPILOT_GITHUB_TOKEN" not in workflow and "actions/ai-inference" not in workflow
 assert "2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2" in workflow
 executor=(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"custoszv12"/"c19_live_executor.py").read_text()
 assert "'paid_ai_inference':False" in executor

def test_c19_worker_owns_live_execution_and_report_binding():
 root=pathlib.Path(__file__).resolve().parents[1]
 worker=(root/"runtime"/"custoszv12"/"c06_c26_campaign_worker.py").read_text()
 adapter=(root/"runtime"/"custoszv12"/"condition_adapters_c06_c26.py").read_text()
 executor=(root/"runtime"/"custoszv12"/"c19_live_executor.py").read_text()
 assert 'elif cid=="C19"' in worker
 assert 'cid not in {"C18","C19","C20","C21","C22","C23","C24","C25","C26"}' in worker
 assert "atomic(w.OUT/'C19_REMOTE_REASONING_VALIDATION.json',report)" in executor
 assert 'C19_SOURCE_HASH_BINDING_MISMATCH' in adapter

def test_resource_budget_rejects_local_inference_processes():
 with pytest.raises(RuntimeError,match="LOCAL_HEAVY_INFERENCE_FORBIDDEN"):
  ResourceBudget().enforce_no_local_heavy_inference(["python worker.py","llama-server --model local.gguf"])


def test_c19_adapter_registry_hashes_are_reconciled_without_reassignments():
 root=pathlib.Path(__file__).resolve().parents[1]
 registry=json.loads((root/"runtime"/"custoszv12"/"condition_adapters.json").read_text())
 module_sha=hashlib.sha256((root/"runtime"/"custoszv12"/"condition_adapters_c06_c26.py").read_bytes()).hexdigest()
 entries={x["condition_id"]:x for x in registry["adapters"]}
 assert registry["adapter_count"]==26 and len(entries)==26
 assert entries["C05"]["implementation_sha256"]==entries["C05"]["validator_sha256"]
 for n in range(6,27):
  item=entries[f"C{n:02d}"]
  assert item["executor_entrypoint"].startswith("condition_adapters_c06_c26:")
  assert item["validator_entrypoint"].startswith("condition_adapters_c06_c26:")
  assert item["implementation_sha256"]==module_sha==item["validator_sha256"]


def test_c19_remote_workflow_prompt_is_valid_python_literal():
 root=pathlib.Path(__file__).resolve().parents[4]
 workflow=(root/".github"/"workflows"/"c19-remote-reasoning.yml").read_text()
 assert "Solve the arithmetic problem." in workflow
 assert "Solve the user's arithmetic task." not in workflow

def test_c19_replans_only_after_previous_task_is_terminal():
 executor=(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"custoszv12"/"c19_live_executor.py").read_text()
 assert "C19_SUPERSEDED_TASK_NOT_TERMINAL" in executor
 assert "C19_SUPERSEDED_REMOTE_RUN_NOT_TERMINAL" in executor
 assert "payload_b64=prior.get('payload_b64')" in executor


def test_independent_validator_has_scoped_git_and_report_traversal():
 root=pathlib.Path(__file__).resolve().parents[1]
 adapter=(root/"runtime"/"custoszv12"/"condition_adapters_c06_c26.py").read_text()
 worker=(root/"runtime"/"custoszv12"/"c06_c26_campaign_worker.py").read_text()
 cli=(root/"runtime"/"custoszv12"/"condition_validator_cli.py").read_text()
 assert "condition_validator_cli.py" in adapter and "--stdin-request" in adapter
 assert str(root.parents[3]) in __import__('subprocess').check_output(
  ["git","-C",str(root),"config","--system","--get-all","safe.directory"],text=True)
 assert "CONDITION_REPORTS_PATH_NOT_AUTHORIZED" in cli
 assert 'u:custosz-validator:--x' in worker


def test_independent_validator_uses_authorized_report_mount():
 import sys
 from pathlib import Path
 sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"/"custoszv12"))
 import condition_adapters_c06_c26 as adapters
 assert adapters._deliverable_path("reports/C20_VOICE_E2E_VALIDATION.json")==adapters.REPORTS/"C20_VOICE_E2E_VALIDATION.json"
 assert adapters._deliverable_path("runtime/louksna-agent/tts.py")==adapters.S3/"runtime/louksna-agent/tts.py"
