from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY" / "tools" / "verify_uf_github_authority_environments.py"
SPEC = importlib.util.spec_from_file_location("uf_authority_env_policy", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def environment(name: str):
    return {"name": name}


class UFAuthorityEnvironmentPolicyTests(unittest.TestCase):
    def test_accepts_distinct_g23_and_g24_authority_environments_without_human_reviewers(self):
        result = MODULE.validate_authority_environments(
            environment("uf-g23-authority"), environment("uf-g24-authority")
        )
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["authority_environments_distinct"])
        self.assertFalse(result["manual_human_reviewers_required"])
        self.assertEqual(set(result["authorities"]), {"G23", "G24"})

    def test_rejects_g23_environment_misidentified_as_g24(self):
        with self.assertRaisesRegex(MODULE.EnvironmentPolicyError, "G23"):
            MODULE.validate_authority_environments(
                environment("uf-g24-authority"), environment("uf-g24-authority")
            )

    def test_rejects_g24_environment_misidentified_as_g23(self):
        with self.assertRaisesRegex(MODULE.EnvironmentPolicyError, "G24"):
            MODULE.validate_authority_environments(
                environment("uf-g23-authority"), environment("uf-g23-authority")
            )

    def test_rejects_missing_environment_identity(self):
        with self.assertRaisesRegex(MODULE.EnvironmentPolicyError, "expected environment"):
            MODULE.validate_authority_environments({}, environment("uf-g24-authority"))


if __name__ == "__main__":
    unittest.main()
