import sys
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.engine_processors import process_engine
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_processors import process_engine as package_process_engine
from runtime.engine_runtime import EngineDispatchError


class EngineProcessorTests(unittest.TestCase):
    def test_processor_imports_through_repository_package_path(self):
        result = package_process_engine("M01", {"request": "Package import works"})
        self.assertEqual(result["normalized_request"], "Package import works")

    def test_m01_normalizes_text_and_flags_underspecified_qualifiers(self):
        result = process_engine("M01", {"request": "  Build   it soon.\nUse Python. "})
        self.assertEqual(result["normalized_request"], "Build it soon. Use Python.")
        self.assertEqual(len(result["ambiguities"]), 1)
        self.assertIn("soon", result["ambiguities"][0]["markers"])
        self.assertTrue(result["assumptions"])

    def test_m01_rejects_blank_request(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M01", {"request": "  "})

    def test_m02_decomposes_objective_and_turns_constraints_into_gates(self):
        result = process_engine("M02", {
            "objective": "Design API. Add tests.",
            "constraints": ["No network access", "Must be reproducible"],
        })
        self.assertEqual(len(result["work_breakdown"]["steps"]), 2)
        self.assertEqual(len(result["work_breakdown"]["acceptance_gates"]), 2)
        self.assertFalse(result["work_breakdown"]["execution_authorized"])
        self.assertTrue(all(g["status"] == "NOT_VERIFIED" for g in result["work_breakdown"]["acceptance_gates"]))

    def test_m02_accepts_multiline_constraint_text(self):
        result = process_engine("M02", {"objective": "Deliver safely", "constraints": "No execution\nNo secrets"})
        self.assertEqual(len(result["work_breakdown"]["acceptance_gates"]), 2)

    def test_m02_rejects_invalid_constraints(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M02", {"objective": "Deliver", "constraints": [""]})

    def test_m03_builds_deterministic_topological_order(self):
        result = process_engine("M03", {"components": [
            {"id": "app", "depends_on": ["lib"]},
            {"id": "cli"},
            {"id": "lib"},
        ]})
        self.assertEqual(result["dependency_inventory"]["topological_order"], ["cli", "lib", "app"])

    def test_m02_rejects_empty_constraints(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M02", {"objective": "Deliver", "constraints": []})

    def test_m03_rejects_duplicate_dependencies_after_normalization(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [
                {"id": "lib"},
                {"id": "app", "depends_on": ["lib", " lib "]},
            ]})

    def test_m03_detects_unknown_dependency(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [{"id": "app", "depends_on": ["missing"]}]})

    def test_m03_detects_dependency_cycle(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [
                {"id": "a", "depends_on": ["b"]},
                {"id": "b", "depends_on": ["a"]},
            ]})

    def test_m03_detects_duplicate_ids(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [{"id": "x"}, {"id": "x"}]})

    def test_m03_checks_declared_capability_compatibility(self):
        result = process_engine("M03", {"components": [
            {"id": "provider", "provides": {"python": "3.12"}},
            {"id": "consumer", "requires": {"python": "3.12"}},
        ]})
        self.assertEqual(result["compatibility_checks"][0]["status"], "SATISFIED")

    def test_m03_reports_unsatisfied_capability(self):
        result = process_engine("M03", {"components": [
            {"id": "consumer", "requires": {"python": "3.12"}},
        ]})
        self.assertEqual(result["compatibility_checks"][0]["status"], "UNSATISFIED")

    def test_unimplemented_engine_is_rejected(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M04", {"software_requirements": "build"})


if __name__ == "__main__":
    unittest.main()
