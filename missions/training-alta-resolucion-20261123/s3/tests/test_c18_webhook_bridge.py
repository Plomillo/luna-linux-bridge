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
