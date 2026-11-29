import sys
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from tools.diagnose import analyze_text, report, redact


class DiagnosticTriageTests(unittest.TestCase):
    def test_detects_python_traceback_and_final_exception(self):
        log = """Traceback (most recent call last):
  File "app.py", line 12, in run
    raise ValueError("bad input")
ValueError: invalid payload
"""
        findings = analyze_text(log, "sample.log")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "python_traceback")
        self.assertEqual(findings[0].severity, "critical")

    def test_detects_oom_and_missing_dependency(self):
        findings = analyze_text("Out of memory: Killed process 1234\nModuleNotFoundError: No module named 'yaml'")
        self.assertEqual({f.category for f in findings}, {"out_of_memory", "missing_dependency"})

    def test_deduplicates_repeated_signatures(self):
        findings = analyze_text("Permission denied\nPermission denied")
        self.assertEqual(len(findings), 1)

    def test_redacts_common_secret_assignments(self):
        self.assertIn("[REDACTED]", redact("api_key=supersecret"))

    def test_report_discloses_heuristic_limitations(self):
        result = report(analyze_text("FAILED test_alpha"), [])
        self.assertEqual(result["mode"], "read_only")
        self.assertTrue(result["limitations"])


if __name__ == "__main__":
    unittest.main()
