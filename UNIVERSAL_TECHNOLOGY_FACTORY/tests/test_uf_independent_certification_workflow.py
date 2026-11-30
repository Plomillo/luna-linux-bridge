from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "uf-independent-certification.yml"
PRODUCER = ROOT / ".github" / "workflows" / "uf-spec-validation.yml"


class IndependentCertificationWorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = WORKFLOW.read_text(encoding="utf-8")
        cls.producer = PRODUCER.read_text(encoding="utf-8")

    def section(self, start: str, end: str | None = None) -> str:
        value = self.source.split(start, 1)[1]
        return value.split(end, 1)[0] if end else value

    def test_privileged_workflow_is_workflow_run_only_and_main_bound(self):
        self.assertIn("workflow_run:", self.source)
        self.assertIn('workflows: ["UF specification validation"]', self.source)
        self.assertIn("types: [completed]", self.source)
        self.assertIn("github.event.workflow_run.head_branch == 'main'", self.source)
        self.assertIn("vars.UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED == 'true'", self.source)
        self.assertNotIn("pull_request:", self.source)
        self.assertNotIn("workflow_dispatch:", self.source)

    def test_only_supported_github_token_permissions_are_declared(self):
        allowed = {"actions", "checks", "contents", "deployments", "id-token",
                   "issues", "packages", "pages", "pull-requests", "repository-projects",
                   "security-events", "statuses"}
        declared = re.findall(r"^\s{6}([a-z][a-z-]+):\s*(?:read|write|none)\s*$",
                              self.source, re.MULTILINE)
        self.assertTrue(declared)
        self.assertNotIn("administration", declared)
        self.assertTrue(set(declared).issubset(allowed), set(declared) - allowed)

    def test_preflight_is_unprivileged_and_does_not_call_environment_api(self):
        preflight = self.section("  authority-chain-preflight:", "  g23-independent-readback:")
        self.assertIn("UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED", preflight)
        self.assertIn("DEFERRED_TO_ENVIRONMENT_SCOPED_JOBS", preflight)
        self.assertIn('"certification_status": "NOT_CERTIFIED"', preflight)
        self.assertNotIn("gh api", preflight)
        self.assertNotIn("administration:", preflight)

    def test_g23_configuration_is_validated_inside_its_bound_environment(self):
        g23 = self.section("  g23-independent-readback:", "  m17-verify:")
        self.assertIn("environment: uf-g23-authority", g23)
        self.assertIn("Validate G23 environment-scoped authority configuration", g23)
        for key in ("UF_G23_AWS_ROLE_ARN", "UF_G23_KMS_KEY_ARN", "UF_G23_KEY_ID",
                    "UF_G23_EVALUATOR_ID", "UF_G23_VALIDATOR_SOURCE_COMMIT",
                    "UF_G23_VALIDATOR_DISTRIBUTION_SHA256", "UF_G23_TRUST_STORE_SHA256",
                    "UF_AWS_REGION"):
            self.assertIn(key, g23)
        self.assertIn("authority-environment-policy.json", g23)
        self.assertNotIn("verify_uf_github_authority_environments.py", g23)

    def test_g23_configuration_fails_before_trusted_checkout_or_candidate_execution(self):
        g23 = self.section("  g23-independent-readback:", "  m17-verify:")
        validation = g23.index("Validate G23 environment-scoped authority configuration")
        checkout = g23.index("Checkout pinned trusted validator source")
        download = g23.index("Download and authenticate exact producer artifact archive")
        execution = g23.index("Execute read-only G23 against the exact run artifacts")
        signing = g23.index("Obtain short-lived G23 KMS credentials through GitHub OIDC")
        self.assertLess(validation, checkout)
        self.assertLess(validation, download)
        self.assertLess(validation, execution)
        self.assertLess(validation, signing)

    def test_g24_configuration_is_validated_inside_distinct_bound_environment(self):
        g24 = self.section("  g24-independent-certification:")
        self.assertIn("environment: uf-g24-authority", g24)
        self.assertIn("Validate G24 authority configuration before checkout", g24)
        self.assertLess(g24.index("Validate G24 authority configuration before checkout"),
                        g24.index("Checkout independently pinned trusted G24 authority tools"))
        self.assertIn("Validate G24 environment-scoped authority configuration", g24)
        for key in ("UF_G24_AWS_ROLE_ARN", "UF_G24_KMS_KEY_ARN", "UF_G24_KEY_ID",
                    "UF_G24_AUTHORITY_ID", "UF_G24_VALIDATOR_SOURCE_COMMIT",
                    "UF_G24_TRUST_STORE_SHA256", "UF_AWS_REGION"):
            self.assertIn(key, g24)
        self.assertIn("uf-g24-environment-policy.json", g24)
        self.assertNotIn("verify_uf_github_authority_environments.py", g24)

    def test_g23_g24_jobs_use_distinct_oidc_roles_and_keys(self):
        g23 = self.section("  g23-independent-readback:", "  m17-verify:")
        g24 = self.section("  g24-independent-certification:")
        self.assertIn("role-to-assume: ${{ vars.UF_G23_AWS_ROLE_ARN }}", g23)
        self.assertIn("role-to-assume: ${{ vars.UF_G24_AWS_ROLE_ARN }}", g24)
        self.assertIn("id-token: write", g23)
        self.assertIn("id-token: write", g24)
        self.assertIn("--kms-key-id", g23)
        self.assertIn("--kms-key-id", g24)
        self.assertNotIn("secrets.UF_", self.source)
        self.assertNotIn("PRIVATE_KEY_PEM", self.source)

    def test_m17_isolated_from_authority_environments_and_private_keys(self):
        m17 = self.section("  m17-verify:", "  g23-receipt-attestation:")
        self.assertNotIn("environment:", m17)
        self.assertNotIn("G23_PRIVATE_KEY", m17)
        self.assertNotIn("G24_PRIVATE_KEY", m17)
        self.assertIn("uf-g23-m17-trust-store.json", m17)

    def test_g23_receipt_attestation_follows_m17(self):
        attestor = self.section("  g23-receipt-attestation:", "  g24-independent-certification:")
        self.assertIn("needs: [g23-independent-readback, m17-verify]", attestor)
        self.assertIn("environment: uf-g23-authority", attestor)
        self.assertIn("Validate G23 attestation authority configuration before checkout", attestor)
        self.assertIn("G23_ROLE_ARN", attestor)
        self.assertIn("G23_KMS_KEY_ARN", attestor)
        self.assertIn("G23_TRUST_STORE_SHA256", attestor)
        self.assertIn('test -s "$RUNNER_TEMP/chain/uf-m17-verification-receipt.json"', attestor)
        self.assertLess(attestor.index("Validate G23 attestation authority configuration before checkout"),
                        attestor.index("Checkout pinned trusted attestor"))
        self.assertLess(attestor.index("Verify G23 and M17 evidence before receipt attestation"),
                        attestor.index("Obtain short-lived G23 KMS credentials through GitHub OIDC"))
        self.assertIn("attest_uf_m17_receipt.py", attestor)

    def test_g24_signs_only_after_g23_and_m17_and_verifies_scope(self):
        g24 = self.section("  g24-independent-certification:")
        self.assertIn("needs: [g23-independent-readback, m17-verify, g23-receipt-attestation]", g24)
        self.assertIn("review_uf_g24_certification.py", g24)
        self.assertIn("sign_uf_g24_certificate.py", g24)
        self.assertIn("verify_uf_g24_certificate.py", g24)
        self.assertIn("--expected-candidate-commit", g24)
        self.assertIn("--expected-manifest-sha256", g24)

    def test_producer_artifact_is_authenticated_and_commit_bound(self):
        self.assertIn("actions/artifacts/$artifact_id/zip", self.source)
        self.assertIn('actual_digest="sha256:', self.source)
        self.assertIn("Safely unpack the evidence bundle as data", self.source)
        self.assertIn('test "$candidate" = "$PRODUCER_HEAD_SHA"', self.source)

    def test_producer_workflow_still_targets_main(self):
        self.assertIn("  push:\n    branches:\n      - main", self.producer)


if __name__ == "__main__":
    unittest.main()
