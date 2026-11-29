import sys
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.engine_runtime import (
    ENGINE_SPECS,
    EngineDispatchError,
    dispatch_engine,
    dispatch_engines,
    list_engines,
)


class EngineRuntimeTests(unittest.TestCase):
    def test_registry_contains_exactly_m01_to_m27(self):
        self.assertEqual(set(ENGINE_SPECS), {f"M{i:02d}" for i in range(1, 28)})
        self.assertEqual(len(list_engines()), 27)

    def test_every_engine_has_unique_contract_and_planning_adapter(self):
        registry = list_engines()
        self.assertEqual(len({item["engine_id"] for item in registry}), 27)
        for item in registry:
            self.assertTrue(item["inputs"])
            self.assertTrue(item["outputs"])
            self.assertEqual(item["adapter_status"], "LIMITED_DETERMINISTIC_PROCESSOR_IMPLEMENTED")
            if item["engine_id"] == "M01":
                expected = "BOUNDED_SEMANTIC_INFERENCE_AVAILABLE"
            elif item["engine_id"] in {"M03", "M09", "M10", "M14", "M17"}:
                expected = "BOUNDED_IN_PROCESS_EXECUTION_AVAILABLE"
            else:
                expected = "SPECIFICATION_PROCESSING_ONLY"
            self.assertEqual(item["execution_status"], expected)
            self.assertEqual(item["certification_status"], "NOT_CERTIFIED")

    def test_all_27_engines_dispatch_with_contract_complete_payloads(self):
        for engine_id, spec in ENGINE_SPECS.items():
            payload = {field: {"provided": True} for field in spec["inputs"]}
            order = dispatch_engine(engine_id, {"mission_id": "UF-PROJ-2700", "payload": payload})
            self.assertEqual(order["engine_id"], engine_id)
            self.assertEqual(order["dispatch_mode"], "WORK_ORDER_ONLY")
            self.assertFalse(order["execution_authorized"])
            self.assertEqual(len(order["work_order_sha256"]), 64)

    def test_work_order_hash_is_stable_for_identical_inputs(self):
        context = {"mission_id": "UF-PROJ-2703", "payload": {"request": "same request"}}
        first = dispatch_engine("M01", context)
        second = dispatch_engine("M01", context)
        self.assertEqual(first["work_order_sha256"], second["work_order_sha256"])

    def test_batch_rejects_non_string_ids_without_runtime_error(self):
        with self.assertRaises(EngineDispatchError):
            dispatch_engines([["M01"]], {"mission_id": "UF-PROJ-2704", "payload": {}})

    def test_dispatch_rejects_unknown_engine(self):
        with self.assertRaises(EngineDispatchError):
            dispatch_engine("M99", {"mission_id": "UF-PROJ-2700", "payload": {}})

    def test_dispatch_rejects_missing_required_input(self):
        with self.assertRaises(EngineDispatchError):
            dispatch_engine("M01", {"mission_id": "UF-PROJ-2700", "payload": {}})

    def test_dispatch_rejects_empty_required_input(self):
        with self.assertRaises(EngineDispatchError):
            dispatch_engine("M01", {"mission_id": "UF-PROJ-2700", "payload": {"request": ""}})

    def test_dispatch_rejects_invalid_mission_id(self):
        with self.assertRaises(EngineDispatchError):
            dispatch_engine("M01", {"mission_id": "../escape", "payload": {"request": "test"}})

    def test_batch_dispatch_is_sorted_and_fail_closed(self):
        context = {"mission_id": "UF-PROJ-2701", "payload": {
            "request": "Create an application",
            "objective": "Build a safe application",
            "constraints": ["No execution"],
        }}
        batch = dispatch_engines(["M02", "M01"], context)
        self.assertEqual([order["engine_id"] for order in batch["work_orders"]], ["M01", "M02"])
        self.assertEqual(batch["dispatch_count"], 2)
        self.assertFalse(batch["execution_authorized"])
        with self.assertRaises(EngineDispatchError):
            dispatch_engines(["M01", "M01"], context)

    def test_batch_dispatch_rejects_unknown_id_without_partial_result(self):
        with self.assertRaises(EngineDispatchError):
            dispatch_engines(["M01", "M99"], {
                "mission_id": "UF-PROJ-2702", "payload": {"request": "test"}
            })


if __name__ == "__main__":
    unittest.main()
