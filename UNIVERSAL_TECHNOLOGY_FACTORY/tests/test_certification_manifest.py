from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from validate_certification_manifest import validate_manifest

MANIFEST = Path(__file__).parents[1] / "uf.manifest.json"


class CertifiedBaselineManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_current_manifest_validates_certified_baseline(self) -> None:
        self.assertEqual(validate_manifest(self.data), [])

    def test_not_certified_status_is_rejected(self) -> None:
        self.data["certification_status"] = "not_certified"
        self.assertTrue(any("must be certified" in e for e in validate_manifest(self.data)))

    def test_unrecognized_release_commit_is_rejected(self) -> None:
        self.data["certification_evidence"]["release_commit"] = "0" * 40
        self.assertTrue(any("certified baseline identity" in e for e in validate_manifest(self.data)))

    def test_malformed_artifact_digest_is_rejected(self) -> None:
        self.data["certification_evidence"]["g24_certified_artifact"]["sha256"] = "bad"
        self.assertTrue(any("SHA-256 malformed" in e for e in validate_manifest(self.data)))

    def test_certification_cannot_propagate_to_mission(self) -> None:
        self.data["certification_evidence"]["scope"] = "all projects and future missions certified"
        self.assertTrue(any("restrict status to baseline" in e for e in validate_manifest(self.data)))

    def test_implementation_state_remains_separate(self) -> None:
        self.data["implementation_status"] = "certified"
        self.assertTrue(any("implementation_status must remain independent" in e for e in validate_manifest(self.data)))


if __name__ == "__main__":
    unittest.main()
