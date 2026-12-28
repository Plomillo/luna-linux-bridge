"""Audited, plan-bound GitHub REST client for the LOUKSNA GitHub App."""
from __future__ import annotations
import email.utils, hashlib, json, re, time
from typing import Any, Callable
from urllib.parse import urljoin, urlparse
import requests
from github_app import API_BASE, API_VERSION, GitHubAppAuthenticator

_SHA = re.compile(r"^[0-9a-f]{64}$")

class GitHubRESTClient:
    RETRYABLE = {429, 500, 502, 503, 504}
    def __init__(self, authenticator: GitHubAppAuthenticator, *, task_id: str, plan_id: str,
                 plan_sha256: str, allowed_repository_ids: tuple[int, ...],
                 audit_sink: Callable[[dict[str, Any]], Any], session: requests.Session | None = None,
                 sleep: Callable[[float], None] = time.sleep, max_retries: int = 3,
                 api_base: str = API_BASE, effect_sink: Any | None = None):
        if not task_id or not plan_id or not _SHA.fullmatch(plan_sha256) or not allowed_repository_ids:
            raise ValueError("GITHUB_REST_SCOPE_BINDING_INVALID")
        if audit_sink is None:
            raise RuntimeError("DURABLE_V12_AUDIT_SINK_REQUIRED")
        if max_retries < 0 or max_retries > 5:
            raise ValueError("GITHUB_RETRY_BOUND_INVALID")
        if urlparse(api_base).scheme != "https":
            raise ValueError("GITHUB_API_BASE_MUST_BE_HTTPS")
        self.auth, self.task_id, self.plan_id, self.plan_sha256 = authenticator, task_id, plan_id, plan_sha256
        self.allowed_repository_ids = frozenset(int(x) for x in allowed_repository_ids)
        self.audit_sink, self.session, self.sleep = audit_sink, session or requests.Session(), sleep
        self.max_retries, self.api_base, self.effect_sink = max_retries, api_base.rstrip("/"), effect_sink

    def _audit(self, phase: str, operation_id: str, method: str, path: str,
               outcome: str, status: int | None = None) -> None:
        self.audit_sink({"schema": "louksna.github.audit.v1", "phase": phase, "provider": "github-app",
            "task_id": self.task_id, "plan_id": self.plan_id, "plan_sha256": self.plan_sha256,
            "operation_id": operation_id, "method": method, "path": path, "outcome": outcome,
            "http_status": status, "credential_material_included": False, "timestamp": int(time.time())})

    def _url(self, path: str) -> str:
        parsed = urlparse(path)
        url = path if parsed.scheme or parsed.netloc else self.api_base + "/" + path.lstrip("/")
        target, base = urlparse(url), urlparse(self.api_base)
        if target.scheme != "https" or target.netloc != base.netloc or not target.path.startswith("/"):
            raise ValueError("GITHUB_REST_URL_OUTSIDE_API_ORIGIN")
        return url

    @staticmethod
    def _retry_delay(response: requests.Response, attempt: int) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return min(60.0, max(0.0, float(retry_after)))
            except ValueError:
                try:
                    parsed = email.utils.parsedate_to_datetime(retry_after)
                    return min(60.0, max(0.0, parsed.timestamp() - time.time()))
                except (TypeError, ValueError, OverflowError):
                    pass
        if response.headers.get("X-RateLimit-Remaining") == "0":
            reset = response.headers.get("X-RateLimit-Reset")
            if reset and reset.isdigit():
                return min(60.0, max(0.0, int(reset) - time.time()))
        return min(30.0, 0.5 * (2 ** attempt))

    def request(self, method: str, path: str, *, operation_id: str, scope: str = "READ",
                params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None,
                headers: dict[str, str] | None = None, safe_to_retry: bool = False) -> requests.Response:
        method = method.upper()
        if method not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"} or scope not in {"READ", "WRITE"}:
            raise ValueError("GITHUB_HTTP_METHOD_OR_SCOPE_INVALID")
        if not operation_id:
            raise ValueError("GITHUB_OPERATION_ID_REQUIRED")
        if scope == "WRITE" and method in {"POST", "PUT", "PATCH", "DELETE"} and self.effect_sink is None:
            raise RuntimeError("V12_DURABLE_OUTBOX_EFFECT_SINK_REQUIRED")
        if scope == "WRITE" and method in {"POST", "PUT", "PATCH", "DELETE"} and safe_to_retry and not (headers and headers.get("Idempotency-Key")):
            raise ValueError("GITHUB_WRITE_RETRY_REQUIRES_IDEMPOTENCY_KEY")
        url = self._url(path)
        token = self.auth.get_installation_token(task_id=self.task_id, plan_id=self.plan_id,
                plan_sha256=self.plan_sha256, operation_id=operation_id)
        auth_headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": API_VERSION,
                        "Authorization": "Bearer " + token}
        if headers:
            auth_headers.update(headers)
        retryable_method = method in {"GET", "HEAD"} or (scope == "READ" and safe_to_retry) or (scope == "WRITE" and safe_to_retry and bool(headers and headers.get("Idempotency-Key")))
        attempts = self.max_retries if retryable_method else 0
        idempotency_key = None
        if scope == "WRITE" and method in {"POST", "PUT", "PATCH", "DELETE"}:
            effect_material = json.dumps({"task_id": self.task_id, "plan_id": self.plan_id, "operation_id": operation_id,
                "method": method, "url": url, "body": json_body}, sort_keys=True, separators=(",", ":")).encode()
            idempotency_key = hashlib.sha256(effect_material).hexdigest()
            effect_id = hashlib.sha256((self.task_id + ":" + operation_id).encode()).hexdigest()
            self.effect_sink.prepare_effect(idempotency_key=idempotency_key, effect_id=effect_id, payload=effect_material)
        self._audit("PREPARE", operation_id, method, urlparse(url).path, "REQUEST")
        attempt = 0
        auth_refresh_attempted = False
        while attempt <= attempts:
            try:
                response = self.session.request(method, url, params=params, json=json_body, headers=auth_headers, timeout=30)
            except requests.RequestException as exc:
                self._audit("RESULT", operation_id, method, urlparse(url).path, "TRANSPORT_ERROR")
                if attempt < attempts:
                    self.sleep(min(30.0, 0.5 * (2 ** attempt)))
                    attempt += 1
                    continue
                raise RuntimeError("GITHUB_REST_TRANSPORT_ERROR") from exc
            self._audit("RESULT", operation_id, method, urlparse(url).path, "HTTP_RESPONSE", response.status_code)
            if response.status_code == 401 and retryable_method and not auth_refresh_attempted:
                self._audit("RESULT", operation_id, method, urlparse(url).path, "INSTALLATION_TOKEN_REFRESH")
                refreshed_token = self.auth.get_installation_token(task_id=self.task_id, plan_id=self.plan_id,
                    plan_sha256=self.plan_sha256, operation_id=operation_id + ":token-refresh", force_refresh=True)
                auth_headers["Authorization"] = "Bearer " + refreshed_token
                auth_refresh_attempted = True
                continue
            secondary_limit = response.status_code == 403 and (
                "Retry-After" in response.headers or response.headers.get("X-RateLimit-Remaining") == "0"
                or "secondary rate limit" in response.text.lower())
            if (response.status_code in self.RETRYABLE or secondary_limit) and attempt < attempts:
                self.sleep(self._retry_delay(response, attempt))
                attempt += 1
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"GITHUB_REST_HTTP_ERROR:{response.status_code}")
            if idempotency_key:
                try:
                    result = response.json()
                except ValueError:
                    result = {"status_code": response.status_code}
                nested_commit = result.get("commit") if isinstance(result.get("commit"), dict) else {}
                remote_id = next((str(result[k]) for k in ("id", "node_id", "sha", "ref", "url", "html_url") if result.get(k)), None)
                remote_id = remote_id or (str(nested_commit["sha"]) if nested_commit.get("sha") else None)
                if response.status_code == 204 and not remote_id:
                    remote_id = "HTTP_204:" + operation_id
                if not remote_id:
                    raise RuntimeError("GITHUB_REMOTE_EFFECT_ID_MISSING_RECONCILIATION_REQUIRED")
                self.effect_sink.adopt_effect(idempotency_key=idempotency_key, remote_id=remote_id, result=result)
            return response
        raise RuntimeError("GITHUB_REST_RETRY_EXHAUSTED")

    def paginate(self, path: str, *, operation_id: str, params: dict[str, Any] | None = None,
                 max_pages: int = 100) -> list[Any]:
        if max_pages < 1 or max_pages > 1000:
            raise ValueError("GITHUB_PAGINATION_BOUND_INVALID")
        next_url = self._url(path)
        page_params = dict(params or {})
        page_params.setdefault("per_page", 100)
        rows: list[Any] = []
        for page in range(max_pages):
            response = self.request("GET", next_url, operation_id=f"{operation_id}:page:{page+1}", params=page_params)
            payload = response.json()
            if not isinstance(payload, list):
                raise RuntimeError("GITHUB_PAGINATION_EXPECTED_ARRAY")
            rows.extend(payload)
            links = requests.utils.parse_header_links(response.headers.get("Link", ""))
            next_link = next((x.get("url") for x in links if x.get("rel") == "next"), None)
            if not next_link:
                return rows
            next_url = self._url(urljoin(next_url, next_link))
            page_params = {}
        raise RuntimeError("GITHUB_PAGINATION_PAGE_LIMIT_EXCEEDED")

    def list_repositories(self, *, operation_id: str) -> list[dict[str, Any]]:
        rows = self.paginate("/installation/repositories", operation_id=operation_id)
        selected = [x for x in rows if int(x.get("id", -1)) in self.allowed_repository_ids]
        if {int(x.get("id", -1)) for x in selected} != self.allowed_repository_ids:
            raise RuntimeError("GITHUB_INSTALLATION_REPOSITORY_ALLOWLIST_MISMATCH")
        return selected

    def get_repository(self, owner: str, repo: str, *, operation_id: str) -> dict[str, Any]:
        result = self.request("GET", f"/repos/{owner}/{repo}", operation_id=operation_id).json()
        if int(result.get("id", -1)) not in self.allowed_repository_ids:
            raise RuntimeError("GITHUB_REPOSITORY_OUTSIDE_APPROVED_ALLOWLIST")
        return result

    def get_content(self, owner: str, repo: str, path: str, *, operation_id: str, ref: str | None = None) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.request("GET", f"/repos/{owner}/{repo}/contents/{path}", operation_id=operation_id,
                            params={"ref": ref} if ref else None).json()

    def create_branch(self, owner: str, repo: str, branch: str, sha: str, *, operation_id: str) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha) or not branch or branch.startswith("-"):
            raise ValueError("GITHUB_BRANCH_INPUT_INVALID")
        return self.request("POST", f"/repos/{owner}/{repo}/git/refs", operation_id=operation_id,
                            scope="WRITE", json_body={"ref": "refs/heads/" + branch, "sha": sha}).json()
