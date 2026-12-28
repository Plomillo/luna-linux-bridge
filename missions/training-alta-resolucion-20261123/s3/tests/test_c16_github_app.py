import base64
import datetime as dt
import json
import pathlib
import sys
import time
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENT = ROOT / "runtime" / "louksna-agent"
sys.path.insert(0, str(AGENT))
from github_app import GitHubAppConfig, GitHubAppAuthenticator
from github_rest import GitHubRESTClient
from github_graphql import GitHubGraphQLClient

PLAN_SHA = "a" * 64
class FakeResponse:
    def __init__(self, status=200, data=None, headers=None, text=""):
        self.status_code, self._data = status, data
        self.headers, self.text = headers or {}, text
    def json(self):
        return self._data
class TokenSession:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.posts, self.deletes = [], []
    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        return self.responses.pop(0)
    def delete(self, url, **kwargs):
        self.deletes.append((url, kwargs))
        return FakeResponse(204)
class RESTSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []
    def request(self, method, url, **kwargs):
        snapshot = dict(kwargs)
        snapshot["headers"] = dict(kwargs.get("headers", {}))
        self.calls.append((method, url, snapshot))
        return self.responses.pop(0)

@pytest.fixture
def config(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    path = tmp_path / "app-private-key.pem"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    path.chmod(0o600)
    cfg = GitHubAppConfig("12345", "67890", path, (987654321,))
    return cfg, key

def token_data(perms=None, token="ghs-installation-token-sensitive"):
    return {"token": token, "expires_at":
        (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        "permissions": perms or {"contents":"write","pull_requests":"write","issues":"write",
            "actions":"write","checks":"write","statuses":"write","workflows":"write"}}

def test_config_requires_all_app_material():
    with pytest.raises(RuntimeError, match="GITHUB_APP_CONFIGURATION_MISSING"):
        GitHubAppConfig.from_env({})
    env = {"LOUKSNA_GITHUB_APP_ID":"1","LOUKSNA_GITHUB_INSTALLATION_ID":"2",
           "LOUKSNA_GITHUB_PRIVATE_KEY_FILE":"/does/not/exist",
           "LOUKSNA_GITHUB_REPOSITORY_IDS":"4,5"}
    assert GitHubAppConfig.from_env(env).repository_ids == (4,5)

def test_private_key_rejects_broad_permissions(config):
    cfg, _ = config
    cfg.private_key_file.chmod(0o644)
    with pytest.raises(RuntimeError, match="PERMISSIONS_TOO_BROAD"):
        cfg.load_private_key()

def test_jwt_rs256_claims_and_signature(config):
    cfg, key = config
    auth = GitHubAppAuthenticator(cfg, session=TokenSession(), clock=lambda: 1700000000,
                                  audit_sink=lambda e: None)
    token = auth.create_app_jwt()
    h, p, sig = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    assert claims == {"iat":1699999940,"exp":1700000540,"iss":"12345"}
    key.public_key().verify(base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)),
        f"{h}.{p}".encode(), padding.PKCS1v15(), hashes.SHA256())

def test_installation_token_is_repository_scoped_cached_and_revocable(config):
    cfg, _ = config
    session, audit = TokenSession([FakeResponse(201, token_data())]), []
    auth = GitHubAppAuthenticator(cfg, session=session, audit_sink=audit.append)
    token = auth.get_installation_token(task_id="t1", plan_id="p1", plan_sha256=PLAN_SHA, operation_id="op1")
    assert token == "ghs-installation-token-sensitive"
    assert auth.get_installation_token(task_id="t1", plan_id="p1", plan_sha256=PLAN_SHA, operation_id="op2") == token
    assert len(session.posts) == 1
    body = session.posts[0][1]["json"]
    assert body["repository_ids"] == [987654321]
    assert body["permissions"] == cfg.required_permissions
    assert "ghs-installation-token-sensitive" not in json.dumps(audit)
    assert auth.revoke(task_id="t1", plan_id="p1", plan_sha256=PLAN_SHA, operation_id="op3") is True
    assert auth.token_expires_at == 0

def test_installation_rejects_underprivileged_app(config):
    cfg, _ = config
    perms = token_data()["permissions"]
    perms["contents"] = "read"
    auth = GitHubAppAuthenticator(cfg, session=TokenSession([FakeResponse(201, token_data(perms))]),
                                  audit_sink=lambda e: None)
    with pytest.raises(RuntimeError, match="PERMISSION_NOT_GRANTED"):
        auth.get_installation_token(task_id="t1", plan_id="p1", plan_sha256=PLAN_SHA, operation_id="op1")

def test_rest_retries_secondary_rate_limit_and_keeps_audit_secret_free(config):
    cfg, _ = config
    auth = GitHubAppAuthenticator(cfg, session=TokenSession([FakeResponse(201, token_data())]),
                                  audit_sink=lambda e: None)
    events, sleeps = [], []
    session = RESTSession([FakeResponse(403, {"message":"secondary rate limit"},
        {"Retry-After":"2"}, "secondary rate limit"), FakeResponse(200, {"id":987654321})])
    client = GitHubRESTClient(auth, task_id="t1", plan_id="p1", plan_sha256=PLAN_SHA,
        allowed_repository_ids=(987654321,), audit_sink=events.append, session=session, sleep=sleeps.append)
    assert client.request("GET","/repos/Plomillo/luna-linux-bridge",operation_id="read-1").json()["id"] == 987654321
    assert len(session.calls) == 2 and sleeps == [2.0]
    assert all("ghs-installation-token-sensitive" not in json.dumps(e) for e in events)

def test_rest_refreshes_expired_installation_token_once_for_safe_reads(config):
    cfg, _ = config
    token_session = TokenSession([
        FakeResponse(201, token_data(token="ghs-expired-token")),
        FakeResponse(201, token_data(token="ghs-refreshed-token")),
    ])
    auth = GitHubAppAuthenticator(cfg, session=token_session, audit_sink=lambda e: None)
    rest_session = RESTSession([
        FakeResponse(401, {"message":"Bad credentials"}),
        FakeResponse(200, {"id":987654321}),
    ])
    client = GitHubRESTClient(auth, task_id="t", plan_id="p", plan_sha256=PLAN_SHA,
        allowed_repository_ids=(987654321,), audit_sink=lambda e: None, session=rest_session,
        max_retries=0)
    assert client.request("GET","/repos/Plomillo/luna-linux-bridge",operation_id="refresh-read").json()["id"] == 987654321
    assert len(token_session.posts) == 2
    assert [x[2]["headers"]["Authorization"] for x in rest_session.calls] == [
        "Bearer ghs-expired-token", "Bearer ghs-refreshed-token"
    ]

def test_rest_pagination_and_origin_allowlist(config):
    cfg, _ = config
    auth = GitHubAppAuthenticator(cfg, session=TokenSession([FakeResponse(201, token_data())]),
                                  audit_sink=lambda e: None)
    s = RESTSession([
        FakeResponse(200, [{"id":1}], {"Link":'<https://api.github.com/installation/repositories?page=2>; rel="next"'}),
        FakeResponse(200, [{"id":987654321}], {})])
    c = GitHubRESTClient(auth, task_id="t", plan_id="p", plan_sha256=PLAN_SHA,
        allowed_repository_ids=(987654321,), audit_sink=lambda e: None, session=s)
    rows = c.paginate("/installation/repositories", operation_id="repos")
    assert [x["id"] for x in rows] == [1,987654321]
    with pytest.raises(ValueError, match="OUTSIDE_API_ORIGIN"):
        c.request("GET","https://example.com/steal",operation_id="bad")

def test_rest_does_not_retry_unsafe_writes(config):
    cfg, _ = config
    auth = GitHubAppAuthenticator(cfg, session=TokenSession([FakeResponse(201, token_data())]),
                                  audit_sink=lambda e: None)
    s = RESTSession([FakeResponse(503, {}, {})])
    class Effects:
        def prepare_effect(self, **kwargs): self.prepared = kwargs
        def adopt_effect(self, **kwargs): self.adopted = kwargs
    effects = Effects()
    c = GitHubRESTClient(auth, task_id="t", plan_id="p", plan_sha256=PLAN_SHA,
        allowed_repository_ids=(987654321,), audit_sink=lambda e: None, session=s, effect_sink=effects)
    with pytest.raises(RuntimeError, match="HTTP_ERROR:503"):
        c.request("POST","/repos/Plomillo/luna-linux-bridge/issues",operation_id="write-1",scope="WRITE")
    assert len(s.calls) == 1
    assert hasattr(effects, "prepared") and not hasattr(effects, "adopted")

def test_write_requires_existing_v12_outbox_sink(config):
    cfg, _ = config
    auth = GitHubAppAuthenticator(cfg, session=TokenSession([FakeResponse(201, token_data())]),
                                  audit_sink=lambda e: None)
    c = GitHubRESTClient(auth, task_id="t", plan_id="p", plan_sha256=PLAN_SHA,
        allowed_repository_ids=(987654321,), audit_sink=lambda e: None,
        session=RESTSession([FakeResponse(201, {"ref":"refs/heads/c16-probe"})]))
    with pytest.raises(RuntimeError, match="V12_DURABLE_OUTBOX_EFFECT_SINK_REQUIRED"):
        c.request("POST","/repos/Plomillo/luna-linux-bridge/git/refs",operation_id="write",scope="WRITE")

def test_v12_audit_sink_uses_existing_outbox_and_effect_registry(tmp_path):
    sys.path.insert(0, "/opt/custosz/CUSTOSZV12.pyz")
    from custoszv11.crfu.durable_store import DurableMissionStore
    from github_app import V12GitHubAuditSink
    store = DurableMissionStore(str(tmp_path / "v12.sqlite3"))
    mission = "C16-OUTBOX-TEST"
    store.submit(mission, {"runtime":"CUSTOSZV12","campaign_id":"C16-TEST"})
    lease = store.claim_lease(mission, "test-worker", 300)
    sink = V12GitHubAuditSink(store, mission_id=mission, owner_id="test-worker",
                              fencing_token=lease["fencing_token"])
    event_id = sink({"phase":"RESULT","outcome":"HTTP_RESPONSE","credential_material_included":False,
                     "task_id":"t1","plan_id":"p1","plan_sha256":PLAN_SHA,"operation_id":"o1"})
    prepared = sink.prepare_effect(idempotency_key="c16-effect-key", effect_id="c16-effect",
                                   payload=b'{"operation":"create-test-ref"}')
    with pytest.raises(RuntimeError, match="V12_EFFECT_EXISTS_RECONCILIATION_REQUIRED"):
        sink.prepare_effect(idempotency_key="c16-effect-key", effect_id="c16-effect",
                            payload=b'{"operation":"create-test-ref"}')
    adopted = sink.adopt_effect(idempotency_key="c16-effect-key", remote_id="refs/heads/c16-test",
                                result={"ref":"refs/heads/c16-test","token":"must-not-persist"})
    with store._connect() as db:
        outbox = db.execute("SELECT status,payload_json FROM v11_outbox WHERE event_id=?", (event_id,)).fetchone()
        effect = db.execute("SELECT state,remote_id,result_json FROM v11_effects WHERE idempotency_key='c16-effect-key'").fetchone()
    assert outbox["status"] == "PENDING" and "credential_material_included" in outbox["payload_json"]
    assert prepared["state"] == "PREPARED" and adopted["state"] == "ACCEPTED"
    assert effect["state"] == "ACCEPTED" and effect["remote_id"] == "refs/heads/c16-test"
    assert "must-not-persist" not in effect["result_json"]

def test_graphql_queries_and_rejects_mutations(config):
    cfg, _ = config
    auth = GitHubAppAuthenticator(cfg, session=TokenSession([FakeResponse(201, token_data())]),
                                  audit_sink=lambda e: None)
    s = RESTSession([FakeResponse(200, {"data":{"viewer":{"login":"Plomillo"}}})])
    c = GitHubRESTClient(auth, task_id="t", plan_id="p", plan_sha256=PLAN_SHA,
        allowed_repository_ids=(987654321,), audit_sink=lambda e: None, session=s)
    gql = GitHubGraphQLClient(c)
    assert gql.query("query { viewer { login } }", operation_id="gql-1")["viewer"]["login"] == "Plomillo"
    with pytest.raises(RuntimeError, match="MUTATION_NOT_ENABLED"):
        gql.query("mutation { createRef(input: {}) { clientMutationId } }", operation_id="gql-2")
    with pytest.raises(RuntimeError, match="MUTATION_NOT_ENABLED"):
        gql.query("# comment before operation\nmutation { deleteRef(input: {}) { clientMutationId } }",
                  operation_id="gql-3")
