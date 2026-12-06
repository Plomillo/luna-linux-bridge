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


class PublicGitHubApiTests(unittest.TestCase):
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

    def test_public_api_uses_allowlisted_url_without_gh_or_token(self):
        body = json.dumps({"full_name": agent.REPO, "private": False}).encode()
        with patch.object(agent.urllib.request, "urlopen", return_value=self.Response(body)) as opened, \
             patch.object(agent.subprocess, "run", side_effect=AssertionError("gh CLI must not be invoked")):
            result = agent.api("repos/" + agent.REPO)
        self.assertEqual(result["full_name"], agent.REPO)
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/repos/" + agent.REPO)
        self.assertEqual(request.get_header("Accept"), "application/vnd.github+json")
        self.assertIsNone(request.get_header("Authorization"))

    def test_api_rejects_repository_outside_allowlist(self):
        with self.assertRaisesRegex(ValueError, "repository outside allowlist"):
            agent.api("repos/another-owner/another-repo")

    def test_api_reports_http_errors_without_auth_fallback(self):
        error = urllib.error.HTTPError(
            "https://api.github.com/repos/" + agent.REPO,
            403, "Forbidden", {}, io.BytesIO(b'{"message":"rate limit"}')
        )
        with patch.object(agent.urllib.request, "urlopen", side_effect=error), \
             patch.object(agent.subprocess, "run", side_effect=AssertionError("no gh fallback")):
            with self.assertRaisesRegex(RuntimeError, "GitHub API HTTP 403"):
                agent.api("repos/" + agent.REPO)

    def test_api_enforces_response_size_limit(self):
        with patch.object(agent, "MAX_BODY", 8), \
             patch.object(agent.urllib.request, "urlopen", return_value=self.Response(b"123456789")):
            with self.assertRaisesRegex(RuntimeError, "exceeds size limit"):
                agent.api("repos/" + agent.REPO)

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
