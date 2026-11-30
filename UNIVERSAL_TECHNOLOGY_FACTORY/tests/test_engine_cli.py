import json
import unittest
from unittest.mock import patch

from UNIVERSAL_TECHNOLOGY_FACTORY.runtime import engine_cli
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_execution import EngineExecutionError, _ADAPTERS


class StandaloneEngineCliTests(unittest.TestCase):
    def test_all_27_registered_engines_have_real_execution_adapters(self):
        expected = {f"M{number:02d}" for number in range(1, 28)}
        self.assertEqual(set(engine_cli.ENGINE_IDS), expected)
        self.assertEqual(set(_ADAPTERS), expected)

    def test_every_registered_engine_can_be_selected_independently(self):
        for engine_id in engine_cli.ENGINE_IDS:
            request = {
                "mission_id": "UF-PROJ-2700",
                "payload": {"input": "bounded"},
                "authorization": {
                    "approved": True,
                    "mission_id": "UF-PROJ-2700",
                    "engine_ids": [engine_id],
                    "authorization_id": "test-explicit-approval",
                },
            }
            with self.subTest(engine_id=engine_id):
                expected = {"engine_id": engine_id, "receipt_sha256": "a" * 64}
                with patch.object(engine_cli, "execute_engine", return_value=expected) as execute:
                    self.assertEqual(engine_cli.run_engine_request(engine_id, request), expected)
                    execute.assert_called_once_with(
                        engine_id, request["mission_id"], request["payload"],
                        request["authorization"],
                    )

    def test_cli_executes_real_m23_adapter_and_returns_bound_receipt(self):
        request = {
            "mission_id": "UF-PROJ-2700",
            "payload": {"expression": "x * 3 + 2", "variables": {"x": 4}},
            "authorization": {
                "approved": True,
                "mission_id": "UF-PROJ-2700",
                "engine_ids": ["M23"],
                "authorization_id": "test-m23-approval",
            },
        }
        receipt = engine_cli.run_engine_request("M23", request)
        self.assertEqual(receipt["result"]["result_value"], 14)
        self.assertEqual(receipt["engine_id"], "M23")
        self.assertEqual(receipt["execution_authorized"], True)
        self.assertEqual(receipt["certification_status"], "NOT_CERTIFIED")
        self.assertEqual(len(receipt["receipt_sha256"]), 64)

    def test_unknown_engine_fails_closed(self):
        with self.assertRaisesRegex(EngineExecutionError, "unknown engine"):
            engine_cli.run_engine_request("M28", {})

    def test_malformed_engine_identifier_fails_closed(self):
        with self.assertRaisesRegex(EngineExecutionError, "unknown engine"):
            engine_cli.run_engine_request([], {})

    def test_non_object_request_fails_closed(self):
        with self.assertRaisesRegex(EngineExecutionError, "JSON object"):
            engine_cli.run_engine_request("M01", [])

    def test_missing_and_extra_request_fields_fail_closed(self):
        with self.assertRaisesRegex(EngineExecutionError, "missing fields"):
            engine_cli.run_engine_request("M01", {"mission_id": "UF-PROJ-2700"})
        with self.assertRaisesRegex(EngineExecutionError, "unsupported fields"):
            engine_cli.run_engine_request("M01", {
                "mission_id": "UF-PROJ-2700", "payload": {},
                "authorization": {}, "execute_shell": True,
            })

    def test_authorization_is_forwarded_not_synthesized(self):
        request = {
            "mission_id": "UF-PROJ-2700", "payload": {},
            "authorization": {"approved": False},
        }
        with patch.object(engine_cli, "execute_engine",
                          side_effect=EngineExecutionError("explicit execution approval is required")) as execute:
            with self.assertRaisesRegex(EngineExecutionError, "explicit execution approval"):
                engine_cli.run_engine_request("M01", request)
            execute.assert_called_once_with("M01", "UF-PROJ-2700", {}, {"approved": False})


if __name__ == "__main__":
    unittest.main()
