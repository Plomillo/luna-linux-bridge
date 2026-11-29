from __future__ import annotations

import base64
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

UF_ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(UF_ROOT))

from tools import uf_kms_rsa_signing as kms


@unittest.skipUnless(__import__("shutil").which("openssl"), "OpenSSL CLI is required for KMS public-key tests")
class UFKmsRsaSigningTests(unittest.TestCase):
    def make_public_der(self, root: Path) -> bytes:
        private = root / "kms-fixture.pem"
        public = root / "kms-public.der"
        subprocess.run([
            "openssl", "genpkey", "-algorithm", "RSA",
            "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(private),
        ], check=True, capture_output=True, timeout=30)
        subprocess.run([
            "openssl", "pkey", "-in", str(private), "-pubout",
            "-outform", "DER", "-out", str(public),
        ], check=True, capture_output=True, timeout=15)
        return public.read_bytes()

    def test_kms_public_key_exports_only_public_numbers_for_enabled_signing_key(self):
        with tempfile.TemporaryDirectory(prefix="uf-kms-public-test-") as directory:
            der = self.make_public_der(Path(directory))
            responses = [
                {"KeyMetadata": {
                    "KeyUsage": "SIGN_VERIFY",
                    "KeySpec": "RSA_2048",
                    "KeyState": "Enabled",
                    "SigningAlgorithms": ["RSASSA_PKCS1_V1_5_SHA_256"],
                }},
                {"PublicKey": base64.b64encode(der).decode("ascii")},
            ]
            with patch.object(kms, "_aws_json", side_effect=responses) as aws:
                public, returned_der = kms.kms_public_key("arn:aws:kms:us-east-1:123456789012:key/test")
            self.assertEqual(returned_der, der)
            self.assertEqual(public["e"], 65537)
            self.assertGreaterEqual(int(public["n"], 16).bit_length(), 2048)
            self.assertEqual(aws.call_count, 2)
            self.assertTrue(all("private" not in str(call.args).lower() for call in aws.call_args_list))

    def test_kms_rejects_non_signing_or_non_rsa_keys_before_export(self):
        with patch.object(kms, "_aws_json", return_value={"KeyMetadata": {
            "KeyUsage": "ENCRYPT_DECRYPT",
            "KeySpec": "RSA_2048",
            "KeyState": "Enabled",
            "SigningAlgorithms": [],
        }}) as aws:
            with self.assertRaisesRegex(kms.KmsSigningError, "enabled RSA SIGN_VERIFY"):
                kms.kms_public_key("not-a-signing-key")
        self.assertEqual(aws.call_count, 1)

    def test_kms_rejects_malformed_public_key_response(self):
        responses = [
            {"KeyMetadata": {
                "KeyUsage": "SIGN_VERIFY",
                "KeySpec": "RSA_2048",
                "KeyState": "Enabled",
                "SigningAlgorithms": ["RSASSA_PKCS1_V1_5_SHA_256"],
            }},
            {"PublicKey": "not-base64"},
        ]
        with patch.object(kms, "_aws_json", side_effect=responses):
            with self.assertRaisesRegex(kms.KmsSigningError, "not valid base64"):
                kms.kms_public_key("arn:aws:kms:region:account:key/test")


if __name__ == "__main__":
    unittest.main()
