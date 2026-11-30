from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from tools import verify_uf_g23_with_m17 as launcher


class G23M17LauncherOutputTests(unittest.TestCase):
    def test_launcher_prints_real_m17_receipt_without_assuming_nested_result_field(self):
        receipt = {
            "engine_id": "M17",
            "mission_id": "UF-PROJ-91001",
            "result": {
                "engine_id": "M17",
                "certification_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW",
                "independent_validation_attestation_identity":
                    "Plomillo/luna-linux-bridge/.github/workflows/uf-g23-m17-authority.yml",
            },
            "receipt_sha256": "a" * 64,
            "certification_status": "NOT_CERTIFIED",
        }
        with tempfile.TemporaryDirectory(prefix="uf-m17-cli-output-") as directory:
            output = Path(directory) / "m17-receipt.json"
            stdout = io.StringIO()
            with patch.object(sys, "argv", [
                "verify_uf_g23_with_m17.py",
                "--g23-report", str(Path(directory) / "g23.json"),
                "--repository", "Plomillo/luna-linux-bridge",
                "--out", str(output),
            ]), patch.object(launcher, "verify_g23_with_m17", return_value=receipt), \
                    contextlib.redirect_stdout(stdout):
                self.assertEqual(launcher.main(), 0)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), receipt)
            printed = json.loads(stdout.getvalue())
            self.assertEqual(printed["engine_id"], "M17")
            self.assertEqual(printed["result"], "PASS")
            self.assertEqual(printed["certification_decision"], "ELIGIBLE_FOR_INDEPENDENT_REVIEW")
            self.assertEqual(printed["certification_status"], "NOT_CERTIFIED")


if __name__ == "__main__":
    unittest.main()
