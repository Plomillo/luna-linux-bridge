import json
import tempfile
import unittest
from pathlib import Path

from runtime.telemetry import (
    TelemetryError, append_event, new_trace_id, read_ledger, verify_events,
    verify_workspace_ledger,
)


class OperationalTelemetryTests(unittest.TestCase):
    def _complete_trace(self, root, trace_id=None):
        trace_id = trace_id or new_trace_id()
        common = {
            "mission_id": "UF-PROJ-9901",
            "operation": "VERIFY_PYTHON_PRODUCT",
            "authorization_id": "TEST-OBSERVABILITY-AUTH",
            "trace_id": trace_id,
        }
        append_event(root, "pipeline.started", result="STARTED", metadata={"product_family": "F02"}, **common)
        append_event(root, "pipeline.functional_completed", result="PASS",
                     metadata={"functional_receipt_sha256": "a" * 64}, **common)
        append_event(root, "pipeline.readback_validated", result="PASS",
                     metadata={"validator": "UF-INDEPENDENT-READBACK-V1"}, **common)
        append_event(root, "pipeline.integrity_validated", result="PASS",
                     metadata={"report_sha256": "b" * 64}, **common)
        return trace_id

    def test_hash_chained_operational_lifecycle_verifies_and_summarizes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._complete_trace(root)
            report = verify_workspace_ledger(root)
            self.assertEqual(report["verification_status"], "PASS")
            self.assertEqual(report["event_count"], 4)
            self.assertEqual(report["trace_count"], 1)
            self.assertEqual(report["complete_trace_count"], 1)
            self.assertEqual(report["incomplete_trace_count"], 0)
            self.assertEqual(report["counts_by_event_type"]["pipeline.readback_validated"], 1)
            self.assertEqual(len(report["head_sha256"]), 64)
            self.assertEqual(read_ledger(root), read_ledger(root))

    def test_incomplete_pipeline_trace_is_exposed_as_operational_alert(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            trace = new_trace_id()
            append_event(root, "pipeline.started", "UF-PROJ-9901", "BUILD_INITRAMFS",
                         "OBS-AUTH", "STARTED", trace_id=trace)
            report = verify_workspace_ledger(root)
            self.assertEqual(report["incomplete_trace_count"], 1)
            self.assertEqual(report["traces"][0]["state"], "RUNNING")
            self.assertEqual(report["operational_alerts"][0]["code"], "INCOMPLETE_PIPELINE_TRACE")

    def test_rejects_tampered_hash_chain(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._complete_trace(root)
            path = root / "state" / "operational-telemetry.jsonl"
            lines = path.read_text(encoding="utf-8").splitlines()
            record = json.loads(lines[1])
            record["metadata"]["functional_receipt_sha256"] = "f" * 64
            lines[1] = json.dumps(record, sort_keys=True)
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(TelemetryError, "SHA-256"):
                read_ledger(root)

    def test_rejects_lifecycle_event_out_of_order(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            trace = new_trace_id()
            common = {"mission_id": "UF-PROJ-9901", "operation": "RUN_AUTOMATION",
                      "authorization_id": "OBS-AUTH", "trace_id": trace}
            append_event(root, "pipeline.started", result="STARTED", **common)
            append_event(root, "pipeline.readback_validated", result="PASS", **common)
            with self.assertRaisesRegex(TelemetryError, "lifecycle event order"):
                verify_workspace_ledger(root)

    def test_rejects_unsafe_symlinked_ledger(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "state"
            state.mkdir()
            target = root / "outside.jsonl"
            target.write_text("", encoding="utf-8")
            (state / "operational-telemetry.jsonl").symlink_to(target)
            with self.assertRaisesRegex(TelemetryError, "symlinked"):
                read_ledger(root)

    def test_rejects_duplicate_json_keys_in_persisted_events(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "state"
            state.mkdir()
            (state / "operational-telemetry.jsonl").write_text('{"schema_version":"1.0","schema_version":"1.0"}\n', encoding="utf-8")
            with self.assertRaisesRegex(TelemetryError, "duplicate telemetry JSON key"):
                read_ledger(root)

    def test_rejects_cross_mission_or_cross_authorization_trace(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            trace = new_trace_id()
            common = {"mission_id": "UF-PROJ-9901", "operation": "RUN_AUTOMATION",
                      "authorization_id": "OBS-AUTH", "trace_id": trace}
            append_event(root, "pipeline.started", result="STARTED", **common)
            append_event(root, "pipeline.functional_completed", result="PASS", **{
                **common, "authorization_id": "DIFFERENT-AUTH"
            })
            with self.assertRaisesRegex(TelemetryError, "changes mission or authorization"):
                verify_workspace_ledger(root)


if __name__ == "__main__":
    unittest.main()
