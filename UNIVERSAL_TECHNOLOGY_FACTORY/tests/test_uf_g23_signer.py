from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.engine_execution import EngineExecutionError, _verify_m17_report_signature, execute_engine

SIGNER = UF_ROOT / "tools" / "sign_uf_g23_report.py"


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI is required for G23/M17 RSA handoff tests")
class UFExternalG23SignerTests(unittest.TestCase):
    def make_unsigned_report(self):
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
                {
                    "path": "artifacts/uf-release-evidence-manifest.json",
                    "size_bytes": 4096,
                    "sha256": "c" * 64,
                    "format_check": "PASS",
                },
                {
                    "path": "artifacts/uf-f01-f14-product-acceptance.json",
                    "size_bytes": 2048,
                    "sha256": "d" * 64,
                    "format_check": "PASS",
                },
            ],
            "certification_status": "NOT_CERTIFIED",
            "attestation_status": "UNATTESTED",
        }
        report["report_sha256"] = hashlib.sha256(canonical(report)).hexdigest()
        return report

    def test_external_signer_output_is_accepted_by_m17_out_of_band_trust_store(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-signer-test-") as directory:
            root = Path(directory)
            private_key = root / "g23-private.pem"
            unsigned_path = root / "g23-unsigned.json"
            signed_path = root / "g23-signed.json"
            trust_path = root / "m17-trust.json"
            subprocess.run([
                "openssl", "genpkey", "-algorithm", "RSA",
                "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(private_key),
            ], check=True, capture_output=True, timeout=30)
            private_key.chmod(0o600)
            unsigned_path.write_text(json.dumps(self.make_unsigned_report(), indent=2), encoding="utf-8")
            signer_run = subprocess.run([
                sys.executable, str(SIGNER),
                "--report", str(unsigned_path),
                "--private-key", str(private_key),
                "--key-id", "uf-g23-test-key",
                "--signed-report-out", str(signed_path),
                "--m17-trust-store-out", str(trust_path),
            ], check=False, capture_output=True, text=True, timeout=45)
            self.assertEqual(signer_run.returncode, 0, signer_run.stdout + signer_run.stderr)
            signed = json.loads(signed_path.read_text(encoding="utf-8"))
            trust = json.loads(trust_path.read_text(encoding="utf-8"))
            self.assertEqual(signed["attestation_status"], "ATTESTED")
            self.assertEqual(signed["report_signature"]["key_id"], "uf-g23-test-key")
            self.assertEqual(set(trust), {"uf-g23-test-key"})
            with patch.dict(os.environ, {"UF_M17_TRUSTED_RSA_KEYS": json.dumps(trust)}):
                self.assertEqual(_verify_m17_report_signature(signed), "uf-g23-test-key")
                evidence_content = json.dumps({
                    "candidate_commit": signed["candidate_commit"],
                    "manifest_sha256": signed["functional_receipt"]["sha256"],
                }, sort_keys=True, separators=(",", ":"))
                mission = signed["mission_id"]
                m17 = execute_engine("M17", mission, {
                    "mission_id": mission,
                    "claims": ["candidate_release_evidence_integrity"],
                    "evidence": [{
                        "claim": "candidate_release_evidence_integrity",
                        "content": evidence_content,
                        "sha256": hashlib.sha256(evidence_content.encode("utf-8")).hexdigest(),
                    }],
                    "independent_validation": signed,
                }, {
                    "approved": True, "mission_id": mission,
                    "engine_ids": ["M17"], "authorization_id": "UF-G23-SIGNER-INTEROP-TEST",
                })["result"]
                self.assertEqual(m17["certification_decision"], "ELIGIBLE_FOR_INDEPENDENT_REVIEW")
                self.assertEqual(m17["certification_status"], "NOT_CERTIFIED")
                self.assertTrue(m17["independent_validation_report_signature_verified"])

                tampered = dict(signed)
                tampered["functional_result"] = "FAIL"
                with self.assertRaisesRegex(EngineExecutionError, "signature verification failed"):
                    _verify_m17_report_signature(tampered)

    def test_signer_rejects_an_untrusted_or_unsigned_result_transition(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-signer-negative-") as directory:
            root = Path(directory)
            private_key = root / "g23-private.pem"
            report_path = root / "report.json"
            signed_path = root / "signed.json"
            trust_path = root / "trust.json"
            subprocess.run([
                "openssl", "genpkey", "-algorithm", "RSA",
                "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(private_key),
            ], check=True, capture_output=True, timeout=30)
            private_key.chmod(0o600)
            report = self.make_unsigned_report()
            report["attestation_status"] = "ATTESTED"
            report.pop("report_sha256")
            report["report_sha256"] = hashlib.sha256(canonical(report)).hexdigest()
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(SIGNER),
                "--report", str(report_path),
                "--private-key", str(private_key),
                "--key-id", "uf-g23-test-key",
                "--signed-report-out", str(signed_path),
                "--m17-trust-store-out", str(trust_path),
            ], capture_output=True, text=True, timeout=45)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(signed_path.exists())
            self.assertFalse(trust_path.exists())


if __name__ == "__main__":
    unittest.main()
