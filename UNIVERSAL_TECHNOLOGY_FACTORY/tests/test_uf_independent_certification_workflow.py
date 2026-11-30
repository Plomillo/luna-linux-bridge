from __future__ import annotations

import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "uf-independent-certification.yml"
PRODUCER_WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "uf-spec-validation.yml"


class IndependentCertificationWorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = WORKFLOW.read_text(encoding="utf-8")
        cls.producer_source = PRODUCER_WORKFLOW.read_text(encoding="utf-8")

    def test_privileged_workflow_is_workflow_run_only(self):
        self.assertIn("workflow_run:", self.source)
        self.assertIn('workflows: ["UF specification validation"]', self.source)
        self.assertIn("types: [completed]", self.source)
        self.assertIn("vars.UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED == 'true'", self.source)
        self.assertIn("github.event.workflow_run.head_branch == 'main'", self.source)
        self.assertNotIn("head_branch == 'uf/certification-chain-v1'", self.source)
        self.assertIn("permissions:\n  actions: read\n  contents: read", self.source)

    def test_authority_preflight_reports_activation_and_missing_configuration(self):
        preflight = self.source.split("  authority-chain-preflight:", 1)[1].split(
            "  g23-independent-readback:", 1
        )[0]
        self.assertIn("UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED", preflight)
        self.assertIn("UF_G23_VALIDATOR_DISTRIBUTION_SHA256", preflight)
        self.assertIn("UF_G24_TRUST_STORE_SHA256", preflight)
        self.assertIn("verify_uf_github_authority_environments.py", preflight)
        self.assertIn("Checkout trusted main-branch policy verifier", preflight)
        self.assertIn("persist-credentials: false", preflight)
        self.assertIn("uf-authority-chain-preflight", preflight)
        self.assertIn('"certification_status": "NOT_CERTIFIED"', preflight)
        self.assertIn('"authority_policy_errors":', preflight)
        self.assertIn("outputs:\n      ready: ${{ steps.preflight.outputs.ready }}", self.source)
        self.assertIn("needs.authority-chain-preflight.outputs.ready == 'true'", self.source)
        self.assertIn("needs: authority-chain-preflight", self.source)

    def test_authority_jobs_verify_distinct_protected_environment_authorities(self):
        g23 = self.source.split("  g23-independent-readback:", 1)[1].split(
            "  m17-verify:", 1
        )[0]
        g24 = self.source.split("  g24-independent-certification:", 1)[1]
        for job in (g23, g24):
            self.assertIn("actions: read", job)
            self.assertIn("verify_uf_github_authority_environments.py", job)
            self.assertIn("python trusted-validator/UNIVERSAL_TECHNOLOGY_FACTORY/tools/verify_uf_github_authority_environments.py", job)
        self.assertIn("uf-authority-environment-policy.json", g23)
        self.assertIn("uf-g24-environment-authority-policy.json", g24)

    def test_candidate_commit_is_bound_to_the_exact_producer_run(self):
        binding = self.source.split(
            "      - name: Bind candidate to the completed producer run", 1
        )[1].split("      - name:", 1)[0]
        self.assertIn("github.event.workflow_run.head_sha", binding)
        self.assertIn('test "$candidate" = "$PRODUCER_HEAD_SHA"', binding)
        self.assertIn('[[ "$PRODUCER_HEAD_SHA" =~ ^[0-9a-f]{40}$ ]]', binding)

    def test_producer_runs_on_main_push(self):
        self.assertIn("  push:\n    branches:\n      - main\n      - uf/axiomatic-foundation-v1", self.producer_source)

    def test_g23_and_g24_use_distinct_protected_environments(self):
        self.assertIn("environment: uf-g23-authority", self.source)
        self.assertIn("environment: uf-g24-authority", self.source)
        self.assertIn("aws-actions/configure-aws-credentials@", self.source)
        self.assertIn("id-token: write", self.source)
        self.assertIn("--kms-key-id", self.source)
        self.assertIn("UF_G23_KMS_KEY_ARN", self.source)
        self.assertIn("UF_G24_KMS_KEY_ARN", self.source)
        self.assertIn("UF_G23_VALIDATOR_DISTRIBUTION_SHA256", self.source)
        self.assertIn("UF_G23_TRUST_STORE_SHA256", self.source)
        self.assertIn("UF_G24_TRUST_STORE_SHA256", self.source)
        self.assertNotIn("PRIVATE_KEY_PEM", self.source)
        self.assertNotIn("secrets.UF_", self.source)

    def test_m17_isolated_from_all_private_authority_keys(self):
        m17 = self.source.split("  m17-verify:", 1)[1].split(
            "  g23-receipt-attestation:", 1
        )[0]
        self.assertNotIn("environment:", m17)
        self.assertNotIn("G23_PRIVATE_KEY", m17)
        self.assertNotIn("G24_PRIVATE_KEY", m17)
        self.assertIn("persist-credentials: false", m17)
        self.assertIn("uf-g23-m17-trust-store.json", m17)

    def test_g23_receipt_attestation_runs_only_after_m17(self):
        attestor = self.source.split("  g23-receipt-attestation:", 1)[1].split(
            "  g24-independent-certification:", 1
        )[0]
        self.assertIn("needs: [g23-independent-readback, m17-verify]", attestor)
        self.assertIn("environment: uf-g23-authority", attestor)
        self.assertIn("attest_uf_m17_receipt.py", attestor)

    def test_g24_revalidates_and_verifies_its_scoped_certificate(self):
        g24 = self.source.split("  g24-independent-certification:", 1)[1]
        self.assertIn(
            "needs: [g23-independent-readback, m17-verify, g23-receipt-attestation]",
            g24,
        )
        self.assertIn("environment: uf-g24-authority", g24)
        self.assertIn("review_uf_g24_certification.py", g24)
        self.assertIn("sign_uf_g24_certificate.py", g24)
        self.assertIn("verify_uf_g24_certificate.py", g24)
        self.assertIn("UF_G24_VALIDATOR_SOURCE_COMMIT", g24)
        self.assertNotIn("secrets.UF_G23_VALIDATOR_SOURCE_COMMIT", g24)
        self.assertIn("--expected-candidate-commit", g24)
        self.assertIn("--expected-manifest-sha256", g24)

    def test_producer_artifact_is_authenticated_before_readback(self):
        self.assertIn("actions/artifacts/$artifact_id/zip", self.source)
        self.assertIn('actual_digest="sha256:', self.source)
        self.assertIn("Safely unpack the evidence bundle as data", self.source)
        self.assertIn("candidate_commit", self.source)


if __name__ == "__main__":
    unittest.main()
