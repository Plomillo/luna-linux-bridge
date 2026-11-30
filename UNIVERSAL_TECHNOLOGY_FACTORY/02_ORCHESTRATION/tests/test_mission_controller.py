import json
import tempfile
import unittest
from pathlib import Path

from mission_controller import MissionController, MissionError, CONDITIONS


class MissionControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.m = MissionController(self.tmp.name)
        self.m.initialize("plan.md", "a" * 64)

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_later_conditions_can_be_prepared_early(self):
        for c in CONDITIONS[1:]:
            self.m.register_task(c, "preflight", "PREFLIGHT")
        ready = self.m.schedulable()
        self.assertEqual(len(ready), 21)
        self.assertTrue(all(x["mode"] == "PREFLIGHT" for x in ready))

    def test_execution_is_strictly_sequential(self):
        self.m.register_task("C06", "run", "EXECUTE")
        self.assertEqual(self.m.schedulable(), [])
        with self.assertRaises(MissionError):
            self.m.set_condition_status("C06", "IN_PROGRESS")

    def test_blocked_task_does_not_stop_independent_preparation(self):
        self.m.register_task("C05", "blocked", "EXECUTE")
        self.m.register_task("C07", "independent", "PREPARE")
        self.m.set_task_status("C05", "blocked", "BLOCKED", "evidence://blocked")
        self.assertEqual(self.m.schedulable(), [{"condition": "C07", "task_id": "independent", "mode": "PREPARE"}])

    def test_condition_pass_requires_all_execution_tasks_and_evidence(self):
        self.m.register_task("C05", "run", "EXECUTE")
        with self.assertRaises(MissionError):
            self.m.set_condition_status("C05", "PASS", "evidence://x")
        self.m.set_task_status("C05", "run", "PASS", "sha256:" + "b" * 64)
        self.m.set_condition_status("C05", "PASS", "evidence://c05")
        self.m.register_task("C06", "run", "EXECUTE")
        self.assertEqual(self.m.schedulable(), [{"condition": "C06", "task_id": "run", "mode": "EXECUTE"}])

    def test_duplicate_registration_is_idempotent_but_conflicts_fail(self):
        self.m.register_task("C08", "inspect", "PREFLIGHT")
        self.m.register_task("C08", "inspect", "PREFLIGHT")
        with self.assertRaises(MissionError):
            self.m.register_task("C08", "inspect", "EXECUTE")

    def test_journal_tamper_fails_closed(self):
        self.m.register_task("C05", "x", "PREFLIGHT")
        with Path(self.tmp.name, "mission-events.jsonl").open("ab") as f:
            f.write(b'{"tampered":true}\n')
        with self.assertRaises((MissionError, KeyError)):
            self.m.status()

    def test_plan_rebinding_is_rejected(self):
        with self.assertRaises(MissionError):
            self.m.initialize("other.md", "c" * 64)


if __name__ == "__main__":
    unittest.main()
