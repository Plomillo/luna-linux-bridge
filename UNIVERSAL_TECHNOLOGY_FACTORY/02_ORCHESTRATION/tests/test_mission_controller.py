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
        for i in range(1,5):
            self.m.record_prerequisite(f"C{i:02d}", "PASS", f"sha256:{i:064x}")
        self.m.register_task("C05", "run", "EXECUTE")
        with self.assertRaises(MissionError):
            self.m.set_condition_status("C05", "PASS", "sha256:" + "e" * 64)
        self.m.set_task_status("C05", "run", "PASS", "sha256:" + "b" * 64)
        self.m.set_condition_status("C05", "AWAITING_VALIDATION", "sha256:" + "f" * 64)
        self.m.set_condition_status("C05", "PASS", "sha256:" + "f" * 64)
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


    def test_task_dependencies_gate_only_the_dependent_task(self):
        self.m.register_task("C05", "base", "PREFLIGHT")
        self.m.register_task("C05", "dependent", "PREPARE", depends_on=["base"])
        self.m.register_task("C06", "independent", "PREFLIGHT")
        ready = self.m.schedulable()
        self.assertEqual({x["task_id"] for x in ready}, {"base", "independent"})
        self.m.set_task_status("C05", "base", "PASS", "sha256:" + "d" * 64)
        self.assertIn("dependent", {x["task_id"] for x in self.m.schedulable()})

    def test_crash_recovery_requeues_only_declared_idempotent_work(self):
        self.m.register_task("C05", "safe", "PREPARE", idempotent=True)
        self.m.register_task("C05", "unsafe", "EXECUTE", idempotent=False)
        self.m.set_task_status("C05", "safe", "RUNNING")
        self.m.set_task_status("C05", "unsafe", "RUNNING")
        state = self.m.recover_interrupted()
        self.assertEqual(state["conditions"]["C05"]["tasks"]["safe"]["status"], "PENDING")
        self.assertEqual(state["conditions"]["C05"]["tasks"]["unsafe"]["status"], "BLOCKED")


    def test_c05_cannot_open_until_all_four_prerequisites_pass(self):
        for i in range(1,5):
            self.m.record_prerequisite(f"C{i:02d}", "IN_PROGRESS", "audit://historical-reconciliation")
        self.m.register_task("C05", "execute", "EXECUTE")
        with self.assertRaises(MissionError):
            self.m.set_condition_status("C05", "IN_PROGRESS")
        self.assertEqual(self.m.schedulable(), [])
        for i in range(1,5):
            self.m.record_prerequisite(f"C{i:02d}", "PASS", f"sha256:{i:064x}")
        self.m.set_condition_status("C05", "IN_PROGRESS")
        self.assertEqual(self.m.schedulable(), [{"condition":"C05","task_id":"execute","mode":"EXECUTE"}])


    def test_reopening_prior_pass_invalidates_downstream_and_requires_new_attempt(self):
        for i in range(1,5):
            self.m.record_prerequisite(f"C{i:02d}", "PASS", f"sha256:{i:064x}")
        self.m.register_task("C05", "run-1", "EXECUTE")
        self.m.set_condition_status("C05", "IN_PROGRESS")
        self.m.set_task_status("C05", "run-1", "PASS", "sha256:" + "a" * 64)
        self.m.set_condition_status("C05", "AWAITING_VALIDATION", "sha256:" + "b" * 64)
        self.m.set_condition_status("C05", "PASS", "sha256:" + "b" * 64)
        self.m.register_task("C06", "run-1", "EXECUTE")
        self.m.set_condition_status("C06", "IN_PROGRESS")
        self.m.set_task_status("C06", "run-1", "PASS", "sha256:" + "c" * 64)
        self.m.set_condition_status("C06", "AWAITING_VALIDATION", "sha256:" + "d" * 64)
        self.m.set_condition_status("C06", "PASS", "sha256:" + "d" * 64)
        self.m.set_condition_status("C05", "REOPENED", "regression://C05")
        state=self.m.status()
        self.assertEqual(state["conditions"]["C05"]["status"],"REOPENED")
        self.assertEqual(state["conditions"]["C06"]["status"],"REOPENED")
        with self.assertRaises(MissionError):
            self.m.set_condition_status("C05","PASS","sha256:" + "e" * 64)
        self.m.register_task("C05","run-2","EXECUTE")
        self.assertIn({"condition":"C05","task_id":"run-2","mode":"EXECUTE"},self.m.schedulable())
        self.m.set_task_status("C05","run-2","PASS","sha256:" + "e" * 64)
        self.m.set_condition_status("C05","AWAITING_VALIDATION","sha256:" + "f" * 64)
        self.m.set_condition_status("C05","PASS","sha256:" + "f" * 64)
        self.assertEqual(self.m.status()["conditions"]["C05"]["status"],"PASS")


    def test_execution_waits_for_m03_preparation_dag(self):
        self.m.register_task("C05","compile-v4-condition-packet","PREFLIGHT",idempotent=True)
        self.m.set_task_status("C05","compile-v4-condition-packet","PASS","sha256:"+"a"*64)
        self.m.register_task("C05","prepare-v4-dag-g0","PREPARE",depends_on=["compile-v4-condition-packet"],idempotent=True)
        self.m.register_task("C05","execute-condition","EXECUTE",depends_on=["compile-v4-condition-packet"])
        for i in range(1,5):
            self.m.record_prerequisite(f"C{i:02d}","PASS",f"sha256:{i:064x}")
        self.m.set_condition_status("C05","IN_PROGRESS")
        ready=self.m.schedulable()
        self.assertEqual(ready,[{"condition":"C05","task_id":"prepare-v4-dag-g0","mode":"PREPARE"}])
        self.m.set_task_status("C05","prepare-v4-dag-g0","PASS","sha256:"+"b"*64)
        self.assertIn({"condition":"C05","task_id":"execute-condition","mode":"EXECUTE"},self.m.schedulable())

    def test_plan_rebinding_is_rejected(self):
        with self.assertRaises(MissionError):
            self.m.initialize("other.md", "c" * 64)


    def test_execution_reconciliation_requires_github_run_evidence(self):
        controller = self.m
        controller.register_task("C05", "execute-condition", "EXECUTE", [], idempotent=False)
        controller.set_task_status("C05", "execute-condition", "RUNNING")
        with self.assertRaises(MissionError):
            controller.reconcile_task_status(
                "C05", "execute-condition", "PENDING", "no worker found"
            )
        active = controller.reconcile_task_status(
            "C05", "execute-condition", "RUNNING",
            "github-actions-reconciliation:active-run:123:https://github.com/example/run/123",
        )
        task = active["conditions"]["C05"]["tasks"]["execute-condition"]
        self.assertEqual(task["status"], "RUNNING")
        self.assertIn("active-run:123", task["evidence"])

    def test_execution_reconciliation_releases_stale_lease_only_with_no_active_run(self):
        controller = self.m
        controller.register_task("C05", "execute-condition", "EXECUTE", [], idempotent=False)
        controller.set_task_status("C05", "execute-condition", "RUNNING")
        state = controller.reconcile_task_status(
            "C05", "execute-condition", "PENDING",
            "github-actions-reconciliation:no-active-run:head:" + "a" * 40,
        )
        self.assertEqual(state["conditions"]["C05"]["tasks"]["execute-condition"]["status"], "PENDING")
        snapshot = json.loads(self.m.snapshot.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["conditions"]["C05"]["tasks"]["execute-condition"]["status"], "PENDING")


    def test_completed_c05_worker_lease_rebinds_only_to_new_active_github_run(self):
        self.m.register_task("C05", "execute-condition", "EXECUTE", [], idempotent=False)
        self.m.set_task_status("C05", "execute-condition", "RUNNING")
        self.m.reconcile_task_status(
            "C05", "execute-condition", "BLOCKED",
            "github-actions-reconciliation:completed-run:old:failure:https://github.com/example/run/old",
        )
        state = self.m.reconcile_task_status(
            "C05", "execute-condition", "RUNNING",
            "github-actions-reconciliation:active-run:new:https://github.com/example/run/new",
        )
        task = state["conditions"]["C05"]["tasks"]["execute-condition"]
        self.assertEqual(task["status"], "RUNNING")
        self.assertIn("active-run:new", task["evidence"])


if __name__ == "__main__":
    unittest.main()

