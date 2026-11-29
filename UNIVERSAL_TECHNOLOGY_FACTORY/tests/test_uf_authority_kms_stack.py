from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY" / "security" / "uf-authority-kms-stack.template.json"


class UFAuthorityKmsStackContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]

    def test_g23_and_g24_use_distinct_non_exportable_rsa_signing_keys(self):
        for name in ("G23Key", "G24Key"):
            resource = self.resources[name]
            self.assertEqual(resource["Type"], "AWS::KMS::Key")
            self.assertEqual(resource["DeletionPolicy"], "Retain")
            self.assertEqual(resource["UpdateReplacePolicy"], "Retain")
            props = resource["Properties"]
            self.assertEqual(props["KeySpec"], "RSA_2048")
            self.assertEqual(props["KeyUsage"], "SIGN_VERIFY")
            self.assertFalse(props["MultiRegion"])
        self.assertNotEqual(
            self.resources["G23Key"]["Properties"]["Description"],
            self.resources["G24Key"]["Properties"]["Description"],
        )

    def test_oidc_roles_are_environment_scoped_and_separate(self):
        expected = {
            "G23Role": "repo:${GitHubOwner}/${GitHubRepository}:environment:uf-g23-authority",
            "G24Role": "repo:${GitHubOwner}/${GitHubRepository}:environment:uf-g24-authority",
        }
        for name, subject in expected.items():
            role = self.resources[name]
            self.assertEqual(role["Type"], "AWS::IAM::Role")
            trust = role["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]
            self.assertEqual(trust["Principal"]["Federated"], {"Ref": "OidcProviderArn"})
            self.assertEqual(trust["Action"], "sts:AssumeRoleWithWebIdentity")
            self.assertEqual(trust["Condition"]["StringEquals"]["token.actions.githubusercontent.com:aud"], "sts.amazonaws.com")
            self.assertEqual(trust["Condition"]["StringEquals"]["token.actions.githubusercontent.com:sub"], {"Fn::Sub": subject})
        self.assertNotEqual(expected["G23Role"], expected["G24Role"])
        self.assertEqual(self.template["Parameters"]["GitHubOwner"]["Default"], "Plomillo")
        self.assertEqual(self.template["Parameters"]["GitHubRepository"]["Default"], "luna-linux-bridge")

    def test_each_role_can_sign_only_with_its_own_kms_key(self):
        for role_name, key_name in (("G23Role", "G23Key"), ("G24Role", "G24Key")):
            policy = self.resources[role_name]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"][0]
            self.assertEqual(set(policy["Action"]), {"kms:DescribeKey", "kms:GetPublicKey", "kms:Sign"})
            self.assertEqual(policy["Resource"], {"Fn::GetAtt": [key_name, "Arn"]})
            self.assertNotEqual(policy["Resource"], {"Fn::GetAtt": ["G23Key" if key_name == "G24Key" else "G24Key", "Arn"]})

    def test_stack_exports_only_public_configuration_identifiers(self):
        outputs = self.template["Outputs"]
        for key in ("G23RoleArn", "G23KmsKeyArn", "G23KmsKeyId", "G24RoleArn", "G24KmsKeyArn", "G24KmsKeyId"):
            self.assertIn(key, outputs)
        serialized = json.dumps(self.template)
        self.assertNotIn("PRIVATE_KEY", serialized)
        self.assertNotIn("PEM", serialized)


if __name__ == "__main__":
    unittest.main()
