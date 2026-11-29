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


def environment(*reviewer_ids: int, prevent_self_review: bool = True):
    return {
        "protection_rules": [{
            "type": "required_reviewers",
            "prevent_self_review": prevent_self_review,
            "reviewers": [
                {"type": "User", "reviewer": {"id": reviewer_id}}
                for reviewer_id in reviewer_ids
            ],
        }]
    }


class UFAuthorityEnvironmentPolicyTests(unittest.TestCase):
    def test_accepts_disjoint_direct_reviewers_with_self_review_disabled(self):
        result = MODULE.validate_environment_policies(
            environment(101, 102), environment(201, 202)
        )
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["reviewer_sets_disjoint"])

    def test_rejects_reviewer_overlap_between_g23_and_g24(self):
        with self.assertRaisesRegex(MODULE.EnvironmentPolicyError, "overlap"):
            MODULE.validate_environment_policies(
                environment(101, 102), environment(102, 201)
            )

    def test_rejects_missing_required_reviewer_protection(self):
        with self.assertRaisesRegex(MODULE.EnvironmentPolicyError, "required_reviewers"):
            MODULE.validate_environment_policies(
                {"protection_rules": []}, environment(201)
            )

    def test_rejects_self_approval(self):
        with self.assertRaisesRegex(MODULE.EnvironmentPolicyError, "prevent_self_review"):
            MODULE.validate_environment_policies(
                environment(101, prevent_self_review=False), environment(201)
            )

    def test_rejects_team_reviewers_when_membership_overlap_is_unverifiable(self):
        team_environment = {"protection_rules": [{
            "type": "required_reviewers",
            "prevent_self_review": True,
            "reviewers": [{"type": "Team", "reviewer": {"id": 77}}],
        }]}
        with self.assertRaisesRegex(MODULE.EnvironmentPolicyError, "direct GitHub users"):
            MODULE.validate_environment_policies(team_environment, environment(201))


if __name__ == "__main__":
    unittest.main()
