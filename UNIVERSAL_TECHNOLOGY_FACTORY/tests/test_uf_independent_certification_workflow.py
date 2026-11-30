from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
G23_WORKFLOW = ROOT / ".github/workflows/uf-g23-m17-authority.yml"
G24_WORKFLOW = ROOT / ".github/workflows/uf-g24-independent-certification.yml"
PRODUCER = ROOT / ".github/workflows/uf-spec-validation.yml"
UF = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY"


class IndependentCertificationWorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g23 = G23_WORKFLOW.read_text(encoding="utf-8")
        cls.g24 = G24_WORKFLOW.read_text(encoding="utf-8")
        cls.producer = PRODUCER.read_text(encoding="utf-8")
        cls.attestation = (UF / "tools/verify_github_artifact_attestation.py").read_text(encoding="utf-8")
        cls.m17 = (UF / "tools/verify_uf_g23_with_m17.py").read_text(encoding="utf-8")
        cls.g24_review = (UF / "tools/review_uf_g24_certification.py").read_text(encoding="utf-8")

    def test_g23_authority_workflow_is_main_bound_and_producer_triggered(self):
        self.assertIn('workflows: ["UF specification validation"]', self.g23)
        self.assertIn("types: [completed]", self.g23)
        self.assertIn("github.event.workflow_run.head_branch == 'main'", self.g23)
        self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository", self.g23)
        self.assertIn("g23-independent-readback:", self.g23)
        self.assertIn("m17-verify:", self.g23)
        self.assertIn("ensure-g24-authority-environment:", self.g23)
        self.assertIn("environment: uf-g24-authority", self.g23)
        self.assertIn("needs: ensure-g24-authority-environment", self.g23)
        self.assertNotIn("pull_request:", self.g23)
        self.assertNotIn("workflow_dispatch:", self.g23)

    def test_g24_uses_a_distinct_main_bound_authority_workflow(self):
        self.assertIn('workflows: ["UF G23-M17 authority chain"]', self.g24)
        self.assertIn("github.event.workflow_run.head_branch == 'main'", self.g24)
        self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository", self.g24)
        self.assertIn("environment: uf-g24-authority", self.g24)
        self.assertIn("G24_AUTHORITY_ID: github-actions:Plomillo/luna-linux-bridge/.github/workflows/uf-g24-independent-certification.yml", self.g24)
        self.assertIn("G24_VALIDATOR_SOURCE_COMMIT: 136425e8166a9b812bc8d1b036368ac1e3b45d1d", self.g24)
        self.assertNotIn("vars.UF_G24_AUTHORITY_ID", self.g24)
        self.assertNotIn("vars.UF_G24_VALIDATOR_SOURCE_COMMIT", self.g24)
        self.assertNotIn("aws", self.g24.lower())
        self.assertNotIn("kms", self.g24.lower())

    def test_keyless_sigstore_permissions_are_scoped_to_signing_jobs(self):
        for workflow in (self.g23, self.g24):
            self.assertIn("id-token: write", workflow)
            self.assertIn("attestations: write", workflow)
            self.assertIn("actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6", workflow)
        self.assertIn("attestations: write", self.g23)
        self.assertNotIn("administration:", self.g23 + self.g24)

    def test_authority_validator_commits_and_identities_are_pinned_without_external_variables(self):
        pinned = "d233d7357951f04d3de895180b646f506025e475"
        self.assertIn("VALIDATOR_SOURCE_COMMIT: " + pinned, self.g23)
        self.assertIn("ref: " + pinned, self.g23)
        self.assertIn("G23_EVALUATOR_ID: github-actions:Plomillo/luna-linux-bridge/.github/workflows/uf-g23-m17-authority.yml", self.g23)
        self.assertIn("VALIDATOR_DISTRIBUTION_SHA256: 6f3c4dece45e0a30ce14130658fae902241ee4beb293ae723ae051c358870d0b", self.g23)
        self.assertNotIn("PIN_PENDING", self.g23)
        self.assertIn("ref: ${{ github.event.workflow_run.head_sha }}", self.g23)
        self.assertIn("G24_VALIDATOR_SOURCE_COMMIT: 136425e8166a9b812bc8d1b036368ac1e3b45d1d", self.g24)
        self.assertIn("ref: 136425e8166a9b812bc8d1b036368ac1e3b45d1d", self.g24)
        self.assertNotIn("vars.UF_G23_VALIDATOR_SOURCE_COMMIT", self.g23)
        self.assertNotIn("vars.UF_G23_VALIDATOR_DISTRIBUTION_SHA256", self.g23)
        self.assertNotIn("vars.UF_G23_EVALUATOR_ID", self.g23)
        self.assertNotIn("vars.UF_G24_VALIDATOR_SOURCE_COMMIT", self.g24)
        self.assertNotIn("vars.UF_G24_AUTHORITY_ID", self.g24)

    def test_g23_m17_g24_are_ordered_and_bound_to_exact_artifacts(self):
        self.assertLess(self.g23.index("g23-independent-readback:"), self.g23.index("m17-verify:"))
        self.assertIn("uf-g23-readback-attested.json", self.g23)
        publish_g23 = self.g23[self.g23.index("      - name: Publish signed G23 evidence"):]
        self.assertIn("${{ runner.temp }}/uf-release-evidence-manifest.json", publish_g23)
        self.assertNotIn("${{ runner.temp }}/evidence/uf-release-evidence-manifest.json", publish_g23)
        self.assertIn("uf-m17-verification-receipt.json", self.g23)
        m17_job = self.g23[self.g23.index("  m17-verify:"): ]
        self.assertIn("ref: ${{ github.event.workflow_run.head_sha }}", m17_job)
        self.assertIn("path: candidate", m17_job)
        self.assertIn("python candidate/UNIVERSAL_TECHNOLOGY_FACTORY/tools/verify_uf_g23_with_m17.py", m17_job)
        self.assertNotIn("ref: 136425e8166a9b812bc8d1b036368ac1e3b45d1d", m17_job)
        self.assertIn("gh attestation verify", self.attestation)
        self.assertIn("subject_sha256", self.attestation)
        self.assertIn("github_attestation_verification", self.m17)
        self.assertIn("verify_github_artifact_attestation", self.m17)
        self.assertIn("verify_github_artifact_attestation", self.g24_review)
        self.assertIn("uf-g23-readback-attested.json", self.g24)
        self.assertIn("uf-m17-verification-receipt.json", self.g24)
        self.assertIn("uf-g24-certificate.json", self.g24)

    def test_g23_and_g24_workflow_identities_are_not_interchangeable(self):
        g23_path = ".github/workflows/uf-g23-m17-authority.yml"
        g24_path = ".github/workflows/uf-g24-independent-certification.yml"
        self.assertNotEqual(g23_path, g24_path)
        self.assertIn(g23_path, (UF / "tools/sign_uf_g23_report.py").read_text(encoding="utf-8"))
        self.assertIn("Create G23 Sigstore artifact attestation", self.g23)
        self.assertIn(g24_path, (UF / "tools/sign_uf_g24_certificate.py").read_text(encoding="utf-8"))
        self.assertIn("Create distinct G24 Sigstore attestation", self.g24)

    def test_aws_kms_and_activation_switch_are_removed_from_uf_certification(self):
        paths = [
            G23_WORKFLOW, G24_WORKFLOW,
            UF / "tools/sign_uf_g23_report.py",
            UF / "tools/attest_uf_m17_receipt.py",
            UF / "tools/sign_uf_g24_certificate.py",
            UF / "tools/review_uf_g24_certification.py",
            UF / "tools/verify_uf_g24_certificate.py",
            UF / "tools/verify_github_artifact_attestation.py",
            UF / "UF_EXTERNAL_CERTIFICATION_RUNBOOK.md",
        ]
        combined = "\n".join(p.read_text(encoding="utf-8") for p in paths if p.exists()).lower()
        for forbidden in ("aws-actions/configure-aws-credentials", "aws_role_arn", "uf_aws_region",
                          "kms-key-id", "uf_g23_kms_key_arn", "uf_g24_kms_key_arn",
                          "uf_independent_authority_chain_enabled", "aws::kms"):
            self.assertNotIn(forbidden, combined)
        self.assertNotIn("--private-key", combined)
        self.assertNotIn("private_key_pem", combined)

    def test_producer_still_runs_on_main_and_builds_g23_review_bundle(self):
        self.assertIn("push:", self.producer)
        self.assertIn("- main", self.producer)
        self.assertIn("uf-g23-independent-review-bundle", self.producer)

    def test_actions_attestation_signer_is_sha_pinned(self):
        uses = re.findall(r"^\s+uses: (actions/attest@\S+)$", self.g23 + self.g24, re.MULTILINE)
        self.assertEqual(len(uses), 3)
        self.assertTrue(all(re.fullmatch(r"actions/attest@[0-9a-f]{40}", item) for item in uses))


if __name__ == "__main__":
    unittest.main()
