import importlib.util
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / "luna_github_agent.py"
SPEC = importlib.util.spec_from_file_location("luna_github_agent", SRC)
agent = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(agent)


class AuthenticatedGitHubApiTests(unittest.TestCase):
    class Response:
        status = 200
        def __init__(self, body):
            self.body = body
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, limit=-1):
            return self.body[:limit]

    def setUp(self):
        self.previous_token = agent._AUTH_TOKEN
        agent._AUTH_TOKEN = None

    def tearDown(self):
        agent._AUTH_TOKEN = self.previous_token

    def test_api_uses_existing_gh_auth_token_without_persisting_it(self):
        token = "ghp_test_token_not_for_logging"
        body = json.dumps({"full_name": agent.REPO, "private": False}).encode()
        auth_result = __import__("subprocess").CompletedProcess(
            ["gh", "auth", "token"], 0, token + chr(10), ""
        )
        with patch.object(agent.subprocess, "run", return_value=auth_result) as auth,               patch.object(agent.urllib.request, "urlopen", return_value=self.Response(body)) as opened:
            result = agent.api("repos/" + agent.REPO, {"per_page": 3})
        self.assertEqual(result["full_name"], agent.REPO)
        auth_args = auth.call_args.args[0]
        self.assertEqual(auth_args, ["gh", "auth", "token", "--hostname", "github.com"])
        self.assertEqual(auth.call_args.kwargs["stdin"], agent.subprocess.DEVNULL)
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/repos/" + agent.REPO + "?per_page=3")
        self.assertEqual(request.get_header("Authorization"), "Bearer " + token)
        self.assertEqual(request.get_header("Accept"), "application/vnd.github+json")

    def test_api_fails_closed_when_gh_auth_is_not_configured(self):
        import subprocess
        missing = subprocess.CompletedProcess(["gh", "auth", "token"], 1, "", "not logged in")
        with patch.object(agent.subprocess, "run", return_value=missing),               patch.object(agent.urllib.request, "urlopen") as opened:
            with self.assertRaisesRegex(RuntimeError, "GitHub authentication unavailable"):
                agent.api("repos/" + agent.REPO)
        opened.assert_not_called()

    def test_api_rejects_repository_outside_allowlist(self):
        with self.assertRaisesRegex(ValueError, "repository outside allowlist"):
            agent.api("repos/another-owner/another-repo")

    def test_api_reports_http_errors_without_public_fallback(self):
        error = urllib.error.HTTPError(
            "https://api.github.com/repos/" + agent.REPO,
            403, "Forbidden", {}, io.BytesIO(b'{"message":"rate limit"}')
        )
        with patch.object(agent, "github_auth_token", return_value="ghp_test"),               patch.object(agent.urllib.request, "urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "GitHub API HTTP 403"):
                agent.api("repos/" + agent.REPO)

    def test_api_enforces_response_size_limit(self):
        with patch.object(agent, "MAX_BODY", 8),               patch.object(agent, "github_auth_token", return_value="ghp_test"),               patch.object(agent.urllib.request, "urlopen", return_value=self.Response(b"123456789")):
            with self.assertRaisesRegex(RuntimeError, "exceeds size limit"):
                agent.api("repos/" + agent.REPO)

    def test_doctor_supports_root_owned_authenticated_audit_service(self):
        output = io.StringIO()
        with patch.object(agent.os, "geteuid", return_value=0), \\
             patch.object(agent, "api", return_value={"full_name": agent.REPO}), \\
             patch.object(agent, "health", return_value=False), \\
             patch.object(agent.sys, "argv", ["luna_github_agent.py", "doctor"]), \\
             patch("sys.stdout", output):
            self.assertEqual(agent.main(), 0)
        report = json.loads(output.getvalue())
        self.assertTrue(report["github_authenticated_api_reachable"])
        self.assertEqual(report["github_auth_source"], "gh auth")

    def test_checkpoint_chain_is_append_only_and_verifiable(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            with patch.object(agent, "STATE", state), patch.object(agent, "LEDGER", state / "checkpoints.jsonl"):
                first = agent.checkpoint("probe", {"value": 1})
                second = agent.checkpoint("probe", {"value": 2})
                lines = [json.loads(line) for line in (state / "checkpoints.jsonl").read_text().splitlines()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[1]["previous_sha256"], first["record_sha256"])
            self.assertEqual(second["previous_sha256"], first["record_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
