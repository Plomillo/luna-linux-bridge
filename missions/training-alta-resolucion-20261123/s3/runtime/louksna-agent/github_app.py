"""GitHub App authentication for LOUKSNA; secrets are read only from protected files/env."""
from __future__ import annotations
import base64, datetime as dt, json, os, pathlib, re, stat, threading, time
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlparse
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

API_BASE = "https://api.github.com"
API_VERSION = "2026-03-10"

def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _sha(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)

def _utc_timestamp(value: str) -> float:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("GITHUB_TOKEN_EXPIRY_MUST_BE_TIMEZONE_AWARE")
    return parsed.timestamp()

@dataclass(frozen=True)
class GitHubAppConfig:
    app_id: str
    installation_id: str | None
    private_key_file: pathlib.Path
    repository_ids: tuple[int, ...]
    repository_full_name: str = "Plomillo/luna-linux-bridge"
    request_workflow_write: bool = False
    api_base: str = API_BASE
    required_permissions: dict[str, str] = field(default_factory=lambda: {
        "metadata": "read", "contents": "write", "pull_requests": "write", "issues": "write",
        "actions": "write", "checks": "write", "statuses": "write",
    })

    @property
    def requested_permissions(self) -> dict[str, str]:
        requested = dict(self.required_permissions)
        if self.request_workflow_write:
            requested["workflows"] = "write"
        return requested

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "GitHubAppConfig":
        env = os.environ if environ is None else environ
        names = ("LOUKSNA_GITHUB_APP_ID", "LOUKSNA_GITHUB_PRIVATE_KEY_FILE",
                 "LOUKSNA_GITHUB_REPOSITORY_IDS")
        missing = [name for name in names if not env.get(name, "").strip()]
        if missing:
            raise RuntimeError("GITHUB_APP_CONFIGURATION_MISSING:" + ",".join(missing))
        try:
            ids = tuple(sorted({int(x.strip()) for x in env["LOUKSNA_GITHUB_REPOSITORY_IDS"].split(",") if x.strip()}))
        except ValueError as exc:
            raise RuntimeError("GITHUB_REPOSITORY_IDS_INVALID") from exc
        if not ids or any(x <= 0 for x in ids):
            raise RuntimeError("GITHUB_REPOSITORY_ALLOWLIST_REQUIRED")
        installation = env.get("LOUKSNA_GITHUB_INSTALLATION_ID", "").strip() or None
        repository = env.get("LOUKSNA_GITHUB_REPOSITORY", "Plomillo/luna-linux-bridge").strip()
        if "/" not in repository or repository.startswith("/") or repository.endswith("/"):
            raise RuntimeError("GITHUB_REPOSITORY_FULL_NAME_INVALID")
        request_workflow = env.get("LOUKSNA_GITHUB_REQUEST_WORKFLOW_WRITE", "").strip().lower() in {"1","true","yes"}
        cfg = cls(env["LOUKSNA_GITHUB_APP_ID"].strip(), installation,
                  pathlib.Path(env["LOUKSNA_GITHUB_PRIVATE_KEY_FILE"]).expanduser(), ids,
                  repository, request_workflow)
        if not cfg.app_id.isdigit() or (installation is not None and not installation.isdigit()):
            raise RuntimeError("GITHUB_APP_OR_INSTALLATION_ID_INVALID")
        return cfg

    def load_private_key(self) -> rsa.RSAPrivateKey:
        try:
            metadata = self.private_key_file.stat()
        except OSError as exc:
            raise RuntimeError("GITHUB_APP_PRIVATE_KEY_UNAVAILABLE") from exc
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size < 512 or metadata.st_size > 32768:
            raise RuntimeError("GITHUB_APP_PRIVATE_KEY_FILE_INVALID")
        if os.name == "posix" and metadata.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise RuntimeError("GITHUB_APP_PRIVATE_KEY_PERMISSIONS_TOO_BROAD")
        raw = self.private_key_file.read_bytes()
        if not raw.startswith(b"-----BEGIN ") or b"PRIVATE KEY-----" not in raw[:160]:
            raise RuntimeError("GITHUB_APP_PRIVATE_KEY_FORMAT_INVALID")
        try:
            key = serialization.load_pem_private_key(raw, password=None)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("GITHUB_APP_PRIVATE_KEY_PARSE_FAILED") from exc
        if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
            raise RuntimeError("GITHUB_APP_PRIVATE_KEY_RSA_2048_REQUIRED")
        return key

class GitHubAppAuthenticator:
    """Creates short-lived App JWTs and installation tokens; caches token only in RAM."""
    def __init__(self, config: GitHubAppConfig, *, session: requests.Session | None = None,
                 clock: Callable[[], float] = time.time, audit_sink: Callable[[dict[str, Any]], Any] | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        if audit_sink is None:
            raise RuntimeError("DURABLE_V12_AUDIT_SINK_REQUIRED")
        self.config, self.session, self.clock, self.audit_sink, self.sleep = config, session or requests.Session(), clock, audit_sink, sleep
        parsed = urlparse(config.api_base)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("GITHUB_API_BASE_MUST_BE_HTTPS")
        self._token: str | None = None
        self._installation_id: str | None = config.installation_id
        self._expires_at = 0.0
        self._permissions: dict[str, str] = {}
        self._lock = threading.RLock()

    def create_app_jwt(self) -> str:
        key = self.config.load_private_key()
        now = int(self.clock())
        header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
        payload = _b64url(json.dumps({"iat": now - 60, "exp": now + 540, "iss": self.config.app_id}, separators=(",", ":")).encode())
        unsigned = f"{header}.{payload}".encode("ascii")
        signature = key.sign(unsigned, padding.PKCS1v15(), hashes.SHA256())
        return f"{header}.{payload}.{_b64url(signature)}"

    def get_installation_id_for_repository(self, *, task_id: str, plan_id: str,
                                           plan_sha256: str, operation_id: str) -> str:
        if not operation_id:
            raise ValueError("GITHUB_OPERATION_ID_REQUIRED")
        if self._installation_id:
            return self._installation_id
        owner, repo = self.config.repository_full_name.split("/", 1)
        jwt = self.create_app_jwt()
        url = f"{self.config.api_base}/repos/{owner}/{repo}/installation"
        try:
            response = self.session.get(url, headers={"Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {jwt}", "X-GitHub-Api-Version": API_VERSION}, timeout=20)
        except requests.RequestException as exc:
            raise RuntimeError("GITHUB_APP_INSTALLATION_DISCOVERY_TRANSPORT_ERROR") from exc
        if response.status_code == 404:
            raise RuntimeError("GITHUB_APP_NOT_INSTALLED_ON_TARGET_REPOSITORY")
        if response.status_code != 200:
            raise RuntimeError(f"GITHUB_APP_INSTALLATION_DISCOVERY_REJECTED:{response.status_code}")
        try:
            data = response.json()
            installation_id = str(data["id"])
            returned_app_id = str(data.get("app_id", self.config.app_id))
        except (ValueError, KeyError, TypeError) as exc:
            raise RuntimeError("GITHUB_APP_INSTALLATION_DISCOVERY_RESPONSE_INVALID") from exc
        if not installation_id.isdigit() or returned_app_id != self.config.app_id:
            raise RuntimeError("GITHUB_APP_INSTALLATION_IDENTITY_MISMATCH")
        self._installation_id = installation_id
        self._audit(phase="RESULT", operation_id=operation_id, task_id=task_id,
            plan_id=plan_id, plan_sha256=plan_sha256, outcome="INSTALLATION_ID_DISCOVERED")
        return installation_id

    def _audit(self, *, phase: str, operation_id: str, task_id: str, plan_id: str,
               plan_sha256: str, outcome: str, status_code: int | None = None) -> None:
        self.audit_sink({"schema": "louksna.github.audit.v1", "provider": "github-app",
            "phase": phase, "operation_id": operation_id, "task_id": task_id, "plan_id": plan_id,
            "plan_sha256": plan_sha256, "outcome": outcome, "http_status": status_code,
            "credential_material_included": False, "timestamp": int(self.clock())})

    def get_installation_token(self, *, task_id: str, plan_id: str, plan_sha256: str,
                               operation_id: str, force_refresh: bool = False) -> str:
        if not task_id or not plan_id or not _sha(plan_sha256) or not operation_id:
            raise ValueError("GITHUB_OPERATION_PLAN_BINDING_REQUIRED")
        with self._lock:
            if self._token and self.clock() < self._expires_at - 120 and not force_refresh:
                return self._token
            jwt = self.create_app_jwt()
            installation_id = self.get_installation_id_for_repository(task_id=task_id, plan_id=plan_id,
                plan_sha256=plan_sha256, operation_id=operation_id + ":discover-installation")
            url = f"{self.config.api_base}/app/installations/{installation_id}/access_tokens"
            body = {"repository_ids": list(self.config.repository_ids), "permissions": self.config.requested_permissions}
            self._audit(phase="PREPARE", operation_id=operation_id, task_id=task_id, plan_id=plan_id,
                        plan_sha256=plan_sha256, outcome="INSTALLATION_TOKEN_REQUEST")
            try:
                response = self.session.post(url, headers={"Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {jwt}", "X-GitHub-Api-Version": API_VERSION},
                    json=body, timeout=20)
            except requests.RequestException as exc:
                self._audit(phase="RESULT", operation_id=operation_id, task_id=task_id, plan_id=plan_id,
                            plan_sha256=plan_sha256, outcome="TRANSPORT_ERROR")
                raise RuntimeError("GITHUB_APP_TOKEN_ENDPOINT_TRANSPORT_ERROR") from exc
            self._audit(phase="RESULT", operation_id=operation_id, task_id=task_id, plan_id=plan_id,
                        plan_sha256=plan_sha256, outcome="HTTP_RESPONSE", status_code=response.status_code)
            if response.status_code != 201:
                raise RuntimeError(f"GITHUB_APP_INSTALLATION_TOKEN_REJECTED:{response.status_code}")
            try:
                data = response.json()
                token = data["token"]
                expires = _utc_timestamp(data["expires_at"])
                granted = {str(k): str(v) for k, v in data["permissions"].items()}
                repositories = data["repositories"]
                returned_repository_ids = {int(item["id"]) for item in repositories}
            except (ValueError, KeyError, TypeError) as exc:
                raise RuntimeError("GITHUB_APP_TOKEN_RESPONSE_INVALID") from exc
            if returned_repository_ids != set(self.config.repository_ids):
                raise RuntimeError("GITHUB_APP_TOKEN_REPOSITORY_SCOPE_MISMATCH")
            for permission, level in self.config.required_permissions.items():
                if granted.get(permission) != level:
                    raise RuntimeError("GITHUB_APP_PERMISSION_NOT_GRANTED:" + permission)
            if expires <= self.clock() + 120:
                raise RuntimeError("GITHUB_APP_TOKEN_EXPIRY_TOO_SHORT")
            self._token, self._expires_at, self._permissions = token, expires, granted
            return token

    def revoke(self, *, task_id: str, plan_id: str, plan_sha256: str, operation_id: str) -> bool:
        with self._lock:
            token = self._token
            if not token:
                return False
            self._audit(phase="PREPARE", operation_id=operation_id, task_id=task_id, plan_id=plan_id,
                        plan_sha256=plan_sha256, outcome="REVOKE_INSTALLATION_TOKEN")
            response = self.session.delete(f"{self.config.api_base}/installation/token", headers={
                "Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": API_VERSION}, timeout=20)
            self._audit(phase="RESULT", operation_id=operation_id, task_id=task_id, plan_id=plan_id,
                        plan_sha256=plan_sha256, outcome="TOKEN_REVOKED" if response.status_code == 204 else "REVOKE_REJECTED",
                        status_code=response.status_code)
            if response.status_code != 204:
                raise RuntimeError(f"GITHUB_APP_TOKEN_REVOCATION_FAILED:{response.status_code}")
            self._token, self._expires_at, self._permissions = None, 0.0, {}
            return True

    @property
    def granted_permissions(self) -> dict[str, str]:
        return dict(self._permissions)

    @property
    def token_expires_at(self) -> float:
        return self._expires_at

    def clear_local_token(self) -> None:
        with self._lock:
            self._token, self._expires_at, self._permissions = None, 0.0, {}


class V12GitHubAuditSink:
    """Writes GitHub audit and remote-effect records through the existing V11 outbox."""
    def __init__(self, durable_store: Any, *, mission_id: str, owner_id: str, fencing_token: int):
        if not mission_id or not owner_id or isinstance(fencing_token, bool) or fencing_token < 1:
            raise ValueError("V12_GITHUB_AUDIT_FENCE_REQUIRED")
        self.store, self.mission_id = durable_store, mission_id
        self.owner_id, self.fencing_token = owner_id, fencing_token

    def __call__(self, event: dict[str, Any]) -> int:
        if event.get("credential_material_included") is not False:
            raise RuntimeError("GITHUB_AUDIT_SECRET_DISCLOSURE_BLOCKED")
        phase = str(event.get("phase", "EVENT"))
        event_type = "GITHUB_API_" + re.sub(r"[^A-Z0-9_]", "_", str(event.get("outcome", "EVENT")).upper())
        db = self.store._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self.store._assert_fence(db, self.mission_id, self.owner_id, self.fencing_token)
            event_id = self.store._insert_event(db, self.mission_id, event_type, None, phase, event)
            db.commit()
            return event_id
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def prepare_effect(self, *, idempotency_key: str, effect_id: str, payload: bytes) -> dict[str, Any]:
        result = self.store.prepare_effect(self.mission_id, idempotency_key, effect_id, payload,
            owner_id=self.owner_id, fencing_token=self.fencing_token)
        if "created_at" in result:
            raise RuntimeError("V12_EFFECT_EXISTS_RECONCILIATION_REQUIRED")
        return result

    def adopt_effect(self, *, idempotency_key: str, remote_id: str, result: dict[str, Any]) -> dict[str, Any]:
        safe = {k: v for k, v in result.items() if k.lower() not in {"token", "authorization", "private_key", "password"}}
        return self.store.adopt_effect(self.mission_id, idempotency_key, remote_id, safe,
            owner_id=self.owner_id, fencing_token=self.fencing_token)
