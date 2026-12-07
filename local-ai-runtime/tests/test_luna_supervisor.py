import unittest
from contextlib import nullcontext
from unittest.mock import patch

import luna_supervisor as supervisor
from omni_qwen4_core import CoreError


class SupervisorIntegrationTests(unittest.TestCase):
    def test_worker_does_not_start_without_task_lease(self):
        task = {"task_id": "lease-denied"}
        with patch.object(supervisor, "task_lease", return_value=nullcontext(False)), \
             patch.object(supervisor, "_process_task_under_lease") as worker:
            self.assertFalse(supervisor.process_task(task))
        worker.assert_not_called()

    def test_worker_does_not_start_when_shared_model_lock_is_busy(self):
        task = {"task_id": "model-lock-busy"}
        with patch.object(supervisor, "task_lease", return_value=nullcontext(True)), \
             patch.object(supervisor, "_acquire_model_operation_lock",
                          side_effect=CoreError("MODEL_OPERATION_ALREADY_ACTIVE")), \
             patch.object(supervisor, "_process_task_under_lease") as worker:
            self.assertFalse(supervisor.process_task(task))
        worker.assert_not_called()

    def test_worker_releases_shared_model_lock_after_task(self):
        task = {"task_id": "model-lock-release"}
        with patch.object(supervisor, "task_lease", return_value=nullcontext(True)), \
             patch.object(supervisor, "_acquire_model_operation_lock", return_value=42), \
             patch.object(supervisor, "_release_model_operation_lock") as release, \
             patch.object(supervisor, "_process_task_under_lease", return_value=True) as worker:
            self.assertTrue(supervisor.process_task(task))
        worker.assert_called_once_with(task)
        release.assert_called_once_with(42)

    def test_stale_dispatch_does_not_wake_qwen4(self):
        task = {"task_id": "already-completed", "retry_after": None}
        with patch.object(supervisor, "competing_model_active", return_value=False), \
             patch.object(supervisor.rt, "load_task", return_value={"state": "COMPLETED"}), \
             patch.object(supervisor, "unit_active") as active, \
             patch.object(supervisor, "systemctl") as systemctl:
            self.assertFalse(supervisor._process_task_under_lease(task))
        active.assert_not_called()
        systemctl.assert_not_called()

    def test_supervisor_releases_an_already_active_idle_qwen4_after_task(self):
        task = {"task_id": "adopted-model", "retry_after": None}
        with patch.object(supervisor, "competing_model_active", return_value=False), \
             patch.object(supervisor, "unit_active", return_value=True), \
             patch.object(supervisor, "healthy", return_value=True), \
             patch.object(supervisor, "inference_busy", return_value=False), \
             patch.object(supervisor.rt, "load_task", return_value={"state": "AUTHORIZED"}), \
             patch.object(supervisor.rt, "worker") as worker, \
             patch.object(supervisor, "systemctl") as systemctl, \
             patch.object(supervisor.rt, "event") as event:
            systemctl.return_value.returncode = 0
            systemctl.return_value.stdout = "stopped"
            self.assertTrue(supervisor._process_task_under_lease(task))
        worker.assert_called_once_with("adopted-model")
        systemctl.assert_called_once()
        self.assertEqual(systemctl.call_args.args[0], "stop")
        event.assert_called_once()

    def test_competing_model_probe_fails_closed_for_unobservable_backend(self):
        with patch.object(supervisor.lifecycle, "mode", "process"), patch.object(supervisor.subprocess, "run") as run:
            self.assertTrue(supervisor.competing_model_active())
        run.assert_not_called()

    def test_automatic_retry_requires_verified_checkpoint_and_is_bounded(self):
        task = {"task_id": "retry-valid", "state": "FAILED", "automatic_retry_count": 0}
        with patch.object(supervisor.rt, "load_task", return_value=task), patch.object(supervisor.rt, "load_checkpoint", return_value={"round": 7}), patch.object(supervisor.rt, "save_task") as save, patch.object(supervisor.rt, "event") as event, patch.object(supervisor.time, "time", return_value=100.0):
            self.assertTrue(supervisor.schedule_automatic_retry("retry-valid", "transient"))
        saved = save.call_args.args[0]
        self.assertEqual(saved["state"], "AUTHORIZED")
        self.assertEqual(saved["automatic_retry_count"], 1)
        self.assertEqual(saved["retry_after"], 105.0)
        event.assert_called_once()
        self.assertEqual(event.call_args.args[0], "TASK_AUTO_RETRY_SCHEDULED")

    def test_automatic_retry_refuses_missing_checkpoint(self):
        task = {"task_id": "retry-no-checkpoint", "state": "FAILED", "automatic_retry_count": 0}
        with patch.object(supervisor.rt, "load_task", return_value=task), patch.object(supervisor.rt, "load_checkpoint", return_value=None), patch.object(supervisor.rt, "save_task") as save, patch.object(supervisor.rt, "event") as event:
            self.assertFalse(supervisor.schedule_automatic_retry("retry-no-checkpoint", "transient"))
        save.assert_not_called()
        event.assert_not_called()

    def test_recovery_retry_scans_previously_failed_orphans_with_valid_checkpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue"
            state = root / "state"
            queue.mkdir()
            state.mkdir()
            (queue / "orphan-valid.json").write_text("{}")
            (queue / "ordinary-failure.json").write_text("{}")
            tasks = {
                "orphan-valid": {
                    "task_id": "orphan-valid", "state": "FAILED",
                    "automatic_retry_count": 0,
                    "recovery": {"action": "FAILED_REQUIRES_VERIFIED_CHECKPOINT_BEFORE_RETRY"},
                },
                "ordinary-failure": {
                    "task_id": "ordinary-failure", "state": "FAILED",
                    "automatic_retry_count": 0,
                    "recovery": {"action": "MANUAL_REVIEW_REQUIRED"},
                },
            }
            with patch.object(supervisor.rt, "QUEUE", queue), patch.object(supervisor.rt, "STATE", state), patch.object(supervisor.rt, "load_task", side_effect=lambda task_id: tasks[task_id]), patch.object(supervisor.rt, "load_checkpoint", return_value={"round": 9}), patch.object(supervisor.rt, "save_task") as save, patch.object(supervisor.rt, "event") as event, patch.object(supervisor.time, "time", return_value=200.0):
                scheduled = supervisor.schedule_recovered_checkpoint_retries()
            self.assertEqual(scheduled, ["orphan-valid"])
            self.assertEqual(tasks["orphan-valid"]["state"], "AUTHORIZED")
            saved = save.call_args.args[0]
            self.assertEqual(saved["task_id"], "orphan-valid")
            self.assertEqual(saved["state"], "AUTHORIZED")
            self.assertEqual(saved["automatic_retry_count"], 1)
            self.assertEqual(event.call_args.args[0], "TASK_AUTO_RETRY_SCHEDULED")

    def test_recovery_retry_does_not_requeue_without_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue"
            state = root / "state"
            queue.mkdir()
            state.mkdir()
            (queue / "orphan-no-checkpoint.json").write_text("{}")
            task = {
                "task_id": "orphan-no-checkpoint", "state": "FAILED",
                "automatic_retry_count": 0,
                "recovery": {"action": "FAILED_REQUIRES_VERIFIED_CHECKPOINT_BEFORE_RETRY"},
            }
            with patch.object(supervisor.rt, "QUEUE", queue), patch.object(supervisor.rt, "STATE", state), patch.object(supervisor.rt, "load_task", return_value=task), patch.object(supervisor.rt, "load_checkpoint", return_value=None), patch.object(supervisor.rt, "save_task") as save, patch.object(supervisor.rt, "event") as event:
                scheduled = supervisor.schedule_recovered_checkpoint_retries()
            self.assertEqual(scheduled, [])
            save.assert_not_called()
            event.assert_not_called()

    def test_recovery_defers_when_model_observation_is_unavailable(self):
        with patch.object(supervisor, "probe_model", return_value={"healthy": False, "slots": None}), \
             patch.object(supervisor, "recover_stale_tasks", return_value=[]) as recover:
            self.assertEqual(supervisor.recover_interrupted(), [])
        self.assertIsNone(recover.call_args.kwargs["slots"])

    def test_recovery_schedules_only_tasks_returned_by_verified_reconciler(self):
        recovered = [{"task_id": "stale-1", "state": "FAILED"}]
        with patch.object(supervisor, "probe_model", return_value={"healthy": True, "slots": []}), \
             patch.object(supervisor, "recover_stale_tasks", return_value=recovered), \
             patch.object(supervisor, "schedule_automatic_retry", return_value=True) as retry:
            result = supervisor.recover_interrupted()
        self.assertEqual(result, recovered)
        retry.assert_called_once_with("stale-1", "Orphaned worker recovered from durable checkpoint")


if __name__ == "__main__":
    unittest.main()
