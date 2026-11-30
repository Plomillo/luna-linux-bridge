from __future__ import annotations

import re
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "uf-independent-certification.yml"
PRODUCER = ROOT / ".github" / "workflows" / "uf-spec-validation.yml"
G23_SIGNER = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY" / "tools" / "sign_uf_g23_report.py"
M17_ATTESTOR = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY" / "tools" / "attest_uf_m17_receipt.py"
G24_SIGNER = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY" / "tools" / "sign_uf_g24_certificate.py"


class IndependentCertificationWorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = WORKFLOW.read_text(encoding="utf-8")
        cls.producer = PRODUCER.read_text(encoding="utf-8")
        cls.g23_signer = G23_SIGNER.read_text(encoding="utf-8")
        cls.m17_attestor = M17_ATTESTOR.read_text(encoding="utf-8")
        cls.g24_signer = G24_SIGNER.read_text(encoding="utf-8")

    def section(self, start: str, end: str | None = None) -> str:
        value = self.source.split(start, 1)[1]
        return value.split(end, 1)[0] if end else value

    def test_privileged_workflow_is_workflow_run_only_and_main_bound(self):
        self.assertIn("workflow_run:", self.source)
        self.assertIn('workflows: ["UF specification validation"]', self.source)
        self.assertIn("types: [completed]", self.source)
        self.assertIn("github.event.workflow_run.head_branch == 'main'", self.source)
        self.assertIn("vars.UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED", self.source)
        self.assertNotIn("pull_request:", self.source)
        self.assertNotIn("workflow_dispatch:", self.source)

    def test_aws_oidc_and_kms_are_required_for_the_certification_path(self):
        for required in ("aws-actions/configure-aws-credentials@v4", "UF_G23_AWS_ROLE_ARN",
                         "UF_G24_AWS_ROLE_ARN", "UF_G23_KMS_KEY_ARN", "UF_G24_KMS_KEY_ARN",
                         "kms-key-id", "role-to-assume", "aws-region:",
                         "id-token: write", "UF_AWS_REGION"):
            self.assertIn(required, self.source)
        self.assertNotIn("PRIVATE_KEY_PEM", self.source)
        self.assertEqual(self.source.count("verify_uf_github_authority_environments.py"), 3)

    def test_only_supported_github_token_permissions_are_declared(self):
        allowed = {"actions", "checks", "contents", "deployments", "id-token",
                   "issues", "packages", "pages", "pull-requests", "repository-projects",
                   "security-events", "statuses"}
        declared = re.findall(r"^\s{6}([a-z][a-z-]+):\s*(?:read|write|none)\s*$",
                              self.source, re.MULTILINE)
        self.assertTrue(declared)
        self.assertNotIn("administration", declared)
        self.assertTrue(set(declared).issubset(allowed), set(declared) - allowed)

    def test_preflight_is_unprivileged_and_does_not_claim_certification(self):
        preflight = self.section("  authority-chain-preflight:", "  g23-independent-readback:")
        self.assertIn('"activation_gate": sys.argv[3]', preflight)
        self.assertIn("UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED", preflight)
        self.assertIn('"$ACTIVATION_ENABLED" == "true"', preflight)
        self.assertIn("REQUIRED_IN_G23_AND_G24_JOBS", preflight)
        self.assertIn('echo "ready=$ready" >> "$GITHUB_OUTPUT"', preflight)
        self.assertIn("UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED", preflight)
        self.assertIn('"certification_status": "NOT_CERTIFIED"', preflight)
        self.assertNotIn("gh api", preflight)

    def test_g23_uses_oidc_kms_and_pinned_independent_validator(self):
        g23 = self.section("  g23-independent-readback:", "  m17-verify:")
        self.assertIn("environment: uf-g23-authority", g23)
        self.assertIn("vars.UF_G23_AWS_ROLE_ARN", g23)
        self.assertIn("vars.UF_G23_KMS_KEY_ARN", g23)
        self.assertIn("vars.UF_G23_KEY_ID", g23)
        self.assertIn("--kms-key-id", g23)
        self.assertIn("UF_G23_EVALUATOR_ID", g23)
        self.assertIn("UF_G23_VALIDATOR_SOURCE_COMMIT", g23)
        self.assertIn("UF_G23_VALIDATOR_DISTRIBUTION_SHA256", g23)
        self.assertIn("UF_G23_TRUST_STORE_SHA256", g23)
        self.assertNotIn("PRIVATE_KEY_PEM", g23)

    def test_g24_uses_distinct_oidc_kms_authority(self):
        g24 = self.section("  g24-independent-certification:")
        self.assertIn("environment: uf-g24-authority", g24)
        self.assertIn("vars.UF_G24_AWS_ROLE_ARN", g24)
        self.assertIn("needs.g23-independent-readback.outputs.g23_role_arn", g24)
        self.assertIn("needs.g23-independent-readback.outputs.g23_kms_key_arn", g24)
        self.assertIn('test "$G23_KMS_KEY_ARN" != "$G24_KMS_KEY_ARN"', g24)
        self.assertIn('test "$G23_ROLE_ARN" != "$AWS_ROLE_ARN"', g24)
        self.assertIn("vars.UF_G24_KMS_KEY_ARN", g24)
        self.assertIn("vars.UF_G24_KEY_ID", g24)
        self.assertIn("--kms-key-id", g24)
        self.assertIn("UF_G24_AUTHORITY_ID", g24)
        self.assertIn("UF_G24_VALIDATOR_SOURCE_COMMIT", g24)
        self.assertIn("UF_G24_TRUST_STORE_SHA256", g24)
        self.assertNotIn("PRIVATE_KEY_PEM", g24)
        self.assertIn("verify_uf_github_authority_environments.py", g24)

    def test_g23_m17_and_g24_signing_implementations_support_kms(self):
        self.assertIn('signing.add_argument("--kms-key-id")', self.g23_signer)
        self.assertIn('signing.add_argument("--kms-key-id")', self.m17_attestor)
        self.assertIn('signing.add_argument("--kms-key-id")', self.g24_signer)
        self.assertIn("sign_with_kms", self.g23_signer)
        self.assertIn("sign_with_kms", self.m17_attestor)
        self.assertIn("sign_with_kms", self.g24_signer)
        self.assertIn("G23 RSA key must be 2048..8192 bits", self.g23_signer)
        self.assertIn("M17 receipt attestation private key does not match", self.m17_attestor)
        self.assertIn("G24 must use a distinct RSA public key from G23", self.g24_signer)

    def test_m17_remains_between_g23_and_g24_and_uses_only_g23_kms_authority(self):
        m17 = self.section("  m17-verify:", "  g23-receipt-attestation:")
        attestor = self.section("  g23-receipt-attestation:", "  g24-independent-certification:")
        g24 = self.section("  g24-independent-certification:")
        self.assertNotIn("environment:", m17)
        self.assertIn("needs: [g23-independent-readback, m17-verify]", attestor)
        self.assertIn("vars.UF_G23_AWS_ROLE_ARN", attestor)
        self.assertIn("vars.UF_G23_KMS_KEY_ARN", attestor)
        self.assertIn("--kms-key-id", attestor)
        self.assertNotIn("PRIVATE_KEY_PEM", attestor)
        self.assertIn("needs: [g23-independent-readback, m17-verify, g23-receipt-attestation]", g24)

    def test_private_signing_material_never_enters_the_workflow(self):
        self.assertNotIn("PRIVATE_KEY_PEM", self.source)
        self.assertNotIn("uf-g23-private.pem", self.source)
        self.assertNotIn("uf-g24-private.pem", self.source)
        self.assertNotIn("--private-key", self.source)

    def test_producer_artifact_is_authenticated_and_commit_bound(self):
        self.assertIn("actions/artifacts/$artifact_id/zip", self.source)
        self.assertIn('actual_digest="sha256:', self.source)
        self.assertIn("Safely unpack the evidence bundle as data", self.source)
        self.assertIn('test "$candidate" = "$PRODUCER_HEAD_SHA"', self.source)

    def test_producer_workflow_still_targets_main(self):
        self.assertIn("  push:\n    branches:\n      - main", self.producer)


    def test_g23_bundle_unpack_heredoc_is_valid_python(self):
        unpack = self.section(
            "- name: Safely unpack the evidence bundle as data",
            "- name: Bind candidate to the completed producer run",
        )
        match = re.search(r"<<'PY'\n(?P<script>.*?)\n\s+PY(?:\n|$)", unpack, re.DOTALL)
        self.assertIsNotNone(match, "G23 bundle-unpack Python heredoc must exist")
        script = textwrap.dedent(match.group("script"))
        compile(script, "g23_bundle_unpack.py", "exec")
        self.assertIn("chr(92) in item.filename", script)


    def test_g23_unpack_creates_target_and_extracts_valid_bundle(self):
        import subprocess
        import tempfile
        import zipfile
        import stat

        unpack = self.section(
            "- name: Safely unpack the evidence bundle as data",
            "- name: Bind candidate to the completed producer run",
        )
        match = re.search(r"<<'PY'\n(?P<script>.*?)\n\s+PY(?:\n|$)", unpack, re.DOTALL)
        self.assertIsNotNone(match)
        script = textwrap.dedent(match.group("script"))
        self.assertIn("target.mkdir(parents=True, exist_ok=True)", script)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bundle.zip"
            target = root / "evidence-target"  # deliberately absent
            with zipfile.ZipFile(archive, "w") as zf:
                for name in ["uf-release-evidence-manifest.json", "bundle-index.json", *[f"evidence-reports/report-{index:02}.json" for index in range(24)]]:
                    info = zipfile.ZipInfo(name)
                    info.external_attr = (stat.S_IFREG | 0o644) << 16
                    zf.writestr(info, "{}")
            result = subprocess.run(
                ["python", "-c", script, str(archive), str(target)],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((target / "uf-release-evidence-manifest.json").is_file())
            self.assertTrue((target / "bundle-index.json").is_file())
            self.assertEqual(len([p for p in target.glob("*.json") if p.name not in {"uf-release-evidence-manifest.json", "bundle-index.json"}]), 24)
            self.assertFalse((target / "evidence-reports").exists())


    def _valid_g23_bundle_members(self):
        names = [
            "uf-release-evidence-manifest.json",
            "bundle-index.json",
            *[f"evidence-reports/report-{index:02}.json" for index in range(24)],
        ]
        regular_file = (stat.S_IFREG | 0o644) << 16
        return [(name, b"{}", regular_file) for name in names]

    def _run_g23_bundle_unpack(self, members):
        unpack = self.section(
            "- name: Safely unpack the evidence bundle as data",
            "- name: Bind candidate to the completed producer run",
        )
        match = re.search(r"<<'PY'\n(?P<script>.*?)\n\s+PY(?:\n|$)", unpack, re.DOTALL)
        self.assertIsNotNone(match, "G23 bundle-unpack Python heredoc must exist")
        script = textwrap.dedent(match.group("script"))
        compile(script, "g23_bundle_unpack.py", "exec")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bundle.zip"
            target = root / "evidence-target"
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for name, payload, external_attr in members:
                    info = zipfile.ZipInfo(name)
                    info.external_attr = external_attr
                    zf.writestr(info, payload)
            result = subprocess.run(
                [sys.executable, "-c", script, str(archive), str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            return result.returncode, result.stderr, (root / "outside.json").exists()

    def test_g23_unpack_rejects_traversal_absolute_and_backslash_paths(self):
        unsafe_names = (
            "../outside.json",
            "/absolute.json",
            "evidence-reports/../outside.json",
            r"evidence-reports\outside.json",
        )
        for unsafe_name in unsafe_names:
            with self.subTest(unsafe_name=unsafe_name):
                members = self._valid_g23_bundle_members()
                members[2] = (unsafe_name, b"{}", members[2][2])
                code, stderr, escaped = self._run_g23_bundle_unpack(members)
                self.assertNotEqual(code, 0)
                self.assertIn("unsafe bundle member path", stderr)
                self.assertFalse(escaped)

    def test_g23_unpack_rejects_symlink_members(self):
        members = self._valid_g23_bundle_members()
        members[2] = (
            members[2][0],
            b"target",
            (stat.S_IFLNK | 0o777) << 16,
        )
        code, stderr, _ = self._run_g23_bundle_unpack(members)
        self.assertNotEqual(code, 0)
        self.assertIn("bundle member is not a regular file", stderr)

    def test_g23_unpack_rejects_duplicate_and_incomplete_inventories(self):
        duplicate = self._valid_g23_bundle_members()
        duplicate.append(duplicate[2])
        code, stderr, _ = self._run_g23_bundle_unpack(duplicate)
        self.assertNotEqual(code, 0)
        self.assertIn("exactly 26 unique members", stderr)

        incomplete = self._valid_g23_bundle_members()[:-1]
        code, stderr, _ = self._run_g23_bundle_unpack(incomplete)
        self.assertNotEqual(code, 0)
        self.assertIn("exactly 26 unique members", stderr)

    def test_g23_unpack_rejects_unexpected_member_locations(self):
        members = self._valid_g23_bundle_members()
        members[2] = ("unexpected/report.json", b"{}", members[2][2])
        code, stderr, _ = self._run_g23_bundle_unpack(members)
        self.assertNotEqual(code, 0)
        self.assertIn("unexpected bundle member", stderr)

    def test_g23_unpack_rejects_empty_and_oversized_members(self):
        empty = self._valid_g23_bundle_members()
        empty[2] = (empty[2][0], b"", empty[2][2])
        code, stderr, _ = self._run_g23_bundle_unpack(empty)
        self.assertNotEqual(code, 0)
        self.assertIn("bundle member size outside policy", stderr)

        oversized = self._valid_g23_bundle_members()
        oversized[2] = (oversized[2][0], b"x" * 10_000_001, oversized[2][2])
        code, stderr, _ = self._run_g23_bundle_unpack(oversized)
        self.assertNotEqual(code, 0)
        self.assertIn("bundle member size outside policy", stderr)


if __name__ == "__main__":
    unittest.main()
