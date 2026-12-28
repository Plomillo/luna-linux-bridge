import hashlib,hmac,json,pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from webhook_receiver import GitHubWebhookReceiver,WebhookHTTPHandler
def test_webhook_authentication_idempotency_and_replay_protection(tmp_path):
 secret=b"test-webhook-secret-for-luna-2026"
 body=json.dumps({"ref":"refs/heads/work/c05-v4-d15-control-repair-20261202","repository":{"full_name":"Plomillo/luna-linux-bridge"}}).encode()
 sig="sha256="+hmac.new(secret,body,hashlib.sha256).hexdigest()
 receiver=GitHubWebhookReceiver(tmp_path/"hooks.sqlite3",secret)
 headers={"X-GitHub-Delivery":"delivery-1","X-GitHub-Event":"push","X-Hub-Signature-256":sig}
 a=receiver.receive(body,headers);b=receiver.receive(body,headers)
 assert a.accepted and not a.duplicate and b.duplicate and receiver.counts()=={"total":1,"pending":1}
 with pytest.raises(PermissionError):receiver.receive(body,{**headers,"X-Hub-Signature-256":"sha256="+"0"*64})
 conflict_body=body+b" "
 conflict_sig="sha256="+hmac.new(secret,conflict_body,hashlib.sha256).hexdigest()
 with pytest.raises(RuntimeError,match="REPLAY_CONFLICT"):
  receiver.receive(conflict_body,{**headers,"X-Hub-Signature-256":conflict_sig})
def test_webhook_http_handler_rejects_wrong_method_and_bad_json(tmp_path):
 receiver=GitHubWebhookReceiver(tmp_path/"hooks.sqlite3",b"long-enough-webhook-secret")
 h=WebhookHTTPHandler(receiver)
 assert h.handle("GET","/github/webhooks",{},b"")[0]==404
 assert h.handle("POST","/github/webhooks",{"X-GitHub-Delivery":"id","X-GitHub-Event":"push","X-Hub-Signature-256":"sha256="+"0"*64},b"{}")[0]==401


@pytest.mark.parametrize("status",[200,204])
def test_c18_dispatch_accepts_github_200_and_204(status):
 from types import SimpleNamespace
 from github_rest import GitHubRESTClient
 client=object.__new__(GitHubRESTClient)
 client.auth=SimpleNamespace(granted_permissions={"workflows":"write"})
 calls=[]
 client.get_repository=lambda owner,repo,operation_id: {"id":1391334801}
 client.request=lambda method,path,**kwargs: (calls.append((method,path,kwargs)) or SimpleNamespace(status_code=status))
 client.dispatch_workflow("Plomillo","luna-linux-bridge",472133617,ref="work/c05-v4-d15-control-repair-20261202",
   operation_id="c18-dispatch-test",inputs={"task_id":"task","plan_id":"plan","plan_sha256":"a"*64})
 assert calls[0][0]=="POST"
 assert calls[0][1]=="/repos/Plomillo/luna-linux-bridge/actions/workflows/472133617/dispatches"
 assert calls[0][2]["json_body"]["ref"]=="work/c05-v4-d15-control-repair-20261202"

def test_c18_executor_writes_report_to_configured_service_report_directory():
 root=pathlib.Path(__file__).resolve().parents[1]
 source=(root/"runtime"/"custoszv12"/"c18_live_executor.py").read_text()
 assert "w.atomic_json(w.OUT/'C18_WEBHOOKS_BRIDGE_VALIDATION.json',report)" in source

def test_c18_executor_dispatches_by_workflow_filename():
 root=pathlib.Path(__file__).resolve().parents[1]
 source=(root/"runtime"/"custoszv12"/"c18_live_executor.py").read_text()
 assert "bridge.dispatch(pathlib.Path(WORKFLOW).name,branch," in source

def test_c18_actions_workflow_normalizes_repository_id_type():
 root=pathlib.Path(__file__).resolve().parents[4]
 source=(root/".github"/"workflows"/"c18-webhook-bridge.yml").read_text()
 assert "'repository_id':int(ctx['repository_id'])" in source
