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
                headers: dict[str, str] | None = None, safe_to_retry: bool = False,
                required_permission: str | None = None, permission_level: str = "read") -> requests.Response:
        method = method.upper()
        if method not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"} or scope not in {"READ", "WRITE"}:
            raise ValueError("GITHUB_HTTP_METHOD_OR_SCOPE_INVALID")
        if not operation_id:
            raise ValueError("GITHUB_OPERATION_ID_REQUIRED")
        if permission_level not in {"read", "write"}:
            raise ValueError("GITHUB_PERMISSION_LEVEL_INVALID")
        if scope == "WRITE" and method in {"POST", "PUT", "PATCH", "DELETE"} and self.effect_sink is None:
            raise RuntimeError("V12_DURABLE_OUTBOX_EFFECT_SINK_REQUIRED")
        if scope == "WRITE" and method in {"POST", "PUT", "PATCH", "DELETE"} and safe_to_retry and not (headers and headers.get("Idempotency-Key")):
            raise ValueError("GITHUB_WRITE_RETRY_REQUIRES_IDEMPOTENCY_KEY")
        url = self._url(path)
        token = self.auth.get_installation_token(task_id=self.task_id, plan_id=self.plan_id,
                plan_sha256=self.plan_sha256, operation_id=operation_id)
        if required_permission:
            granted = self.auth.granted_permissions.get(required_permission)
            if granted not in ({"read", "write"} if permission_level == "read" else {"write"}):
                raise RuntimeError("GITHUB_PERMISSION_NOT_GRANTED:" + required_permission + ":" + permission_level)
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
        # GitHub's GET /installation/repositories response is an envelope:
        # {"total_count": N, "repositories": [...]} rather than a bare array.
        rows = self.paginate_object("/installation/repositories", collection_key="repositories",
                                    operation_id=operation_id)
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
                            params={"ref": ref} if ref else None,
                            required_permission="contents").json()

    def create_branch(self, owner: str, repo: str, branch: str, sha: str, *, operation_id: str) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha) or not branch or branch.startswith("-"):
            raise ValueError("GITHUB_BRANCH_INPUT_INVALID")
        return self.request("POST", f"/repos/{owner}/{repo}/git/refs", operation_id=operation_id,
                            scope="WRITE", required_permission="contents", permission_level="write",
                            json_body={"ref": "refs/heads/" + branch, "sha": sha}).json()


    def paginate_object(self, path: str, *, collection_key: str, operation_id: str,
                        params: dict[str, Any] | None = None, max_pages: int = 100) -> list[Any]:
        if not collection_key or max_pages < 1 or max_pages > 1000:
            raise ValueError("GITHUB_PAGINATION_BOUND_INVALID")
        next_url = self._url(path)
        page_params = dict(params or {})
        page_params.setdefault("per_page", 100)
        rows: list[Any] = []
        for page in range(max_pages):
            response = self.request("GET", next_url, operation_id=f"{operation_id}:page:{page+1}",
                                    params=page_params)
            payload = response.json()
            items = payload.get(collection_key) if isinstance(payload, dict) else None
            if not isinstance(items, list):
                raise RuntimeError("GITHUB_PAGINATION_COLLECTION_INVALID:" + collection_key)
            rows.extend(items)
            links = requests.utils.parse_header_links(response.headers.get("Link", ""))
            next_link = next((x.get("url") for x in links if x.get("rel") == "next"), None)
            if not next_link:
                return rows
            next_url = self._url(urljoin(next_url, next_link))
            page_params = {}
        raise RuntimeError("GITHUB_PAGINATION_PAGE_LIMIT_EXCEEDED")

    def get_commit(self, owner: str, repo: str, ref: str, *, operation_id: str) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.request("GET", f"/repos/{owner}/{repo}/commits/{ref}", operation_id=operation_id,
                            required_permission="contents").json()

    def compare_commits(self, owner: str, repo: str, base: str, head: str, *,
                        operation_id: str) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.request("GET", f"/repos/{owner}/{repo}/compare/{base}...{head}",
                            operation_id=operation_id, required_permission="contents").json()

    def write_content(self, owner: str, repo: str, path: str, *, message: str, content_base64: str,
                      operation_id: str, branch: str | None = None, existing_sha: str | None = None) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        if not path or path.startswith("/") or ".." in path.split("/") or not message or not content_base64:
            raise ValueError("GITHUB_CONTENT_WRITE_INPUT_INVALID")
        body: dict[str, Any] = {"message": message, "content": content_base64}
        if branch:
            body["branch"] = branch
        if existing_sha:
            if not re.fullmatch(r"[0-9a-f]{40}", existing_sha):
                raise ValueError("GITHUB_CONTENT_BLOB_SHA_INVALID")
            body["sha"] = existing_sha
        return self.request("PUT", f"/repos/{owner}/{repo}/contents/{path}", operation_id=operation_id,
                            scope="WRITE", required_permission="contents", permission_level="write",
                            json_body=body).json()

    def create_issue(self, owner: str, repo: str, *, title: str, body: str,
                     operation_id: str, labels: list[str] | None = None) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        if not title.strip():
            raise ValueError("GITHUB_ISSUE_TITLE_REQUIRED")
        data = {"title": title, "body": body}
        if labels:
            data["labels"] = labels
        return self.request("POST", f"/repos/{owner}/{repo}/issues", operation_id=operation_id,
                            scope="WRITE", required_permission="issues", permission_level="write",
                            json_body=data).json()

    def list_issues(self, owner: str, repo: str, *, operation_id: str,
                    state: str = "open") -> list[dict[str, Any]]:
        if state not in {"open", "closed", "all"}:
            raise ValueError("GITHUB_ISSUE_STATE_INVALID")
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.paginate(f"/repos/{owner}/{repo}/issues", operation_id=operation_id, params={"state": state})

    def update_issue(self, owner: str, repo: str, number: int, *, operation_id: str,
                     changes: dict[str, Any]) -> dict[str, Any]:
        if isinstance(number, bool) or number < 1 or not changes or not set(changes) <= {
            "title", "body", "state", "state_reason", "labels", "assignees", "milestone"
        }:
            raise ValueError("GITHUB_ISSUE_UPDATE_INVALID")
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.request("PATCH", f"/repos/{owner}/{repo}/issues/{number}", operation_id=operation_id,
                            scope="WRITE", required_permission="issues", permission_level="write",
                            json_body=changes).json()

    def list_pull_requests(self, owner: str, repo: str, *, operation_id: str,
                           state: str = "open") -> list[dict[str, Any]]:
        if state not in {"open", "closed", "all"}:
            raise ValueError("GITHUB_PULL_REQUEST_STATE_INVALID")
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.paginate(f"/repos/{owner}/{repo}/pulls", operation_id=operation_id, params={"state": state})

    def create_pull_request(self, owner: str, repo: str, *, title: str, head: str, base: str,
                            body: str, operation_id: str, draft: bool = False) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        if not title.strip() or not head or not base or head == base:
            raise ValueError("GITHUB_PULL_REQUEST_INPUT_INVALID")
        return self.request("POST", f"/repos/{owner}/{repo}/pulls", operation_id=operation_id,
            scope="WRITE", required_permission="pull_requests", permission_level="write",
            json_body={"title": title, "head": head, "base": base, "body": body, "draft": bool(draft)}).json()

    def list_pull_request_reviews(self, owner: str, repo: str, number: int, *,
                                  operation_id: str) -> list[dict[str, Any]]:
        if isinstance(number, bool) or number < 1:
            raise ValueError("GITHUB_PULL_REQUEST_NUMBER_INVALID")
        return self.paginate(f"/repos/{owner}/{repo}/pulls/{number}/reviews", operation_id=operation_id)

    def list_workflow_runs(self, owner: str, repo: str, *, operation_id: str,
                           branch: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        params = {k: v for k, v in {"branch": branch, "status": status}.items() if v is not None}
        return self.paginate_object(f"/repos/{owner}/{repo}/actions/runs", collection_key="workflow_runs",
                                    operation_id=operation_id, params=params)

    def list_workflow_jobs(self, owner: str, repo: str, run_id: int, *,
                           operation_id: str) -> list[dict[str, Any]]:
        if isinstance(run_id, bool) or run_id < 1:
            raise ValueError("GITHUB_WORKFLOW_RUN_ID_INVALID")
        return self.paginate_object(f"/repos/{owner}/{repo}/actions/runs/{run_id}/jobs",
                                    collection_key="jobs", operation_id=operation_id)

    def list_workflow_artifacts(self, owner: str, repo: str, run_id: int, *,
                                operation_id: str) -> list[dict[str, Any]]:
        if isinstance(run_id, bool) or run_id < 1:
            raise ValueError("GITHUB_WORKFLOW_RUN_ID_INVALID")
        return self.paginate_object(f"/repos/{owner}/{repo}/actions/runs/{run_id}/artifacts",
                                    collection_key="artifacts", operation_id=operation_id)

    def get_workflow_run_logs(self, owner: str, repo: str, run_id: int, *,
                              operation_id: str, max_bytes: int = 50 * 1024 * 1024) -> bytes:
        if isinstance(run_id, bool) or run_id < 1 or max_bytes < 1:
            raise ValueError("GITHUB_WORKFLOW_LOG_BOUND_INVALID")
        response = self.request("GET", f"/repos/{owner}/{repo}/actions/runs/{run_id}/logs",
                                operation_id=operation_id)
        if len(response.content) > max_bytes:
            raise RuntimeError("GITHUB_WORKFLOW_LOG_SIZE_LIMIT_EXCEEDED")
        return response.content

    def list_check_runs(self, owner: str, repo: str, ref: str, *,
                        operation_id: str) -> list[dict[str, Any]]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.paginate_object(f"/repos/{owner}/{repo}/commits/{ref}/check-runs",
                                    collection_key="check_runs", operation_id=operation_id)

    def list_check_suites(self, owner: str, repo: str, ref: str, *,
                          operation_id: str) -> list[dict[str, Any]]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.paginate_object(f"/repos/{owner}/{repo}/commits/{ref}/check-suites",
                                    collection_key="check_suites", operation_id=operation_id)

    def get_commit_status(self, owner: str, repo: str, ref: str, *,
                          operation_id: str) -> dict[str, Any]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.request("GET", f"/repos/{owner}/{repo}/commits/{ref}/status",
                            operation_id=operation_id, required_permission="statuses").json()

    def dispatch_workflow(self, owner: str, repo: str, workflow_id: str | int, *,
                          ref: str, operation_id: str, inputs: dict[str, str] | None = None) -> None:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        if self.auth.granted_permissions.get("workflows") != "write":
            raise RuntimeError("GITHUB_PERMISSION_NOT_GRANTED:workflows:write")
        if not str(workflow_id) or not ref:
            raise ValueError("GITHUB_WORKFLOW_DISPATCH_INPUT_INVALID")
        response = self.request("POST", f"/repos/{owner}/{repo}/actions/workflows/{workflow_id}/dispatches",
            operation_id=operation_id, scope="WRITE", required_permission="actions", permission_level="write",
            json_body={"ref": ref, "inputs": inputs or {}})
        if response.status_code not in (200,204):
            raise RuntimeError("GITHUB_WORKFLOW_DISPATCH_UNEXPECTED_STATUS")

    def list_releases(self, owner: str, repo: str, *, operation_id: str) -> list[dict[str, Any]]:
        self.get_repository(owner, repo, operation_id=operation_id + ":repository-scope")
        return self.paginate(f"/repos/{owner}/{repo}/releases", operation_id=operation_id)
