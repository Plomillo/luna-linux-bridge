from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
SIGNER = UF_ROOT / "tools" / "sign_uf_g23_report.py"
sys.path.insert(0, str(UF_ROOT))

from tools.sign_uf_g23_report import canonical, load_report


def make_report():
    report = {
        "schema_version": "1.0",
        "mission_id": "UF-PROJ-9299",
        "operation": "INDEPENDENT_UF_RELEASE_READBACK",
        "validator": "UF-INDEPENDENT-READBACK-V1",
        "validation_scope": "read-only manifest and evidence readback",
        "result": "PASS",
        "functional_result": "PASS",
        "candidate_commit": "a" * 40,
        "candidate_code_executed": False,
        "write_access_to_candidate": False,
        "repair_allowed": False,
        "distinct_evaluator_identity": "external-auditor:fixture",
        "validator_trust_root_sha": "b" * 64,
        "functional_receipt": {
            "path": "evidence/uf-release-evidence-manifest.json",
            "sha256": "c" * 64,
            "receipt_sha256": "c" * 64,
        },
        "checked_output_count": 2,
        "checked_outputs": [
            {"path": "artifacts/uf-release-evidence-manifest.json", "size_bytes": 4096,
             "sha256": "c" * 64, "format_check": "PASS"},
            {"path": "artifacts/uf-f01-f14-product-acceptance.json", "size_bytes": 2048,
             "sha256": "d" * 64, "format_check": "PASS"},
        ],
        "certification_status": "NOT_CERTIFIED",
        "attestation_status": "UNATTESTED",
    }
    report["report_sha256"] = hashlib.sha256(canonical(report)).hexdigest()
    return report


class UFExternalG23SignerTests(unittest.TestCase):
    def test_report_preparation_is_keyless_canonical_and_bound_to_g23_workflow(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-keyless-") as directory:
            root = Path(directory)
            source = root / "g23-unsigned.json"
            output = root / "g23-attested.json"
            source.write_text(json.dumps(make_report(), indent=2), encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(SIGNER),
                "--report", str(source),
                "--attested-report-out", str(output),
            ], check=False, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["attestation_status"], "ATTESTED")
            self.assertEqual(report["attestation_provider"], "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS")
            self.assertEqual(report["attestation_workflow_path"], ".github/workflows/uf-g23-m17-authority.yml")
            self.assertNotIn("report_signature", report)
            self.assertEqual(report["report_sha256"], hashlib.sha256(canonical({
                key: value for key, value in report.items() if key != "report_sha256"
            })).hexdigest())
            self.assertEqual(output.read_bytes(), canonical(report))
            self.assertEqual(load_report(source)["candidate_commit"], "a" * 40)

    def test_legacy_rsa_signature_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-no-rsa-") as directory:
            root = Path(directory)
            source = root / "legacy.json"
            output = root / "output.json"
            report = make_report()
            report["report_signature"] = {
                "algorithm": "RSA-PKCS1v1_5-SHA256",
                "key_id": "test",
                "signature_base64": "AA==",
            }
            source.write_text(json.dumps(report), encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(SIGNER),
                "--report", str(source),
                "--attested-report-out", str(output),
            ], check=False, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("legacy embedded RSA signatures are prohibited", result.stdout + result.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
