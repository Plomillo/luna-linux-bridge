import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from luna_supervisor_guard import (
    queue_snapshot, read_only_snapshot, recover_stale_tasks,
    run_user_systemctl, service_state, task_lease,
)


class SupervisorLeaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.queue = self.root / "queue"
        self.state = self.root / "state"
        self.queue.mkdir()
        self.state.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write_task(self, task_id="task-1", **extra):
        task = {"task_id": task_id, "state": "RUNNING", "created_at": 100.0,
                "inference_request": {"at": 100.0},
                "last_receipt": {"at": 100.0, "server_task_id": 77},
                "checkpoint": {"at": 100.0, "round": 3, "sha256": "a" * 64},
                **extra}
        (self.queue / (task_id + ".json")).write_text(json.dumps(task))
        return task

    def test_worker_lease_is_exclusive_and_released(self):
        with task_lease(self.state, "task-1") as first:
            self.assertTrue(first)
            with task_lease(self.state, "task-1") as second:
                self.assertFalse(second)
        with task_lease(self.state, "task-1") as third:
            self.assertTrue(third)

    def test_stale_task_is_not_recovered_while_worker_lease_is_held(self):
        self.write_task()
        with task_lease(self.state, "task-1") as acquired:
            self.assertTrue(acquired)
            recovered = recover_stale_tasks(self.queue, self.state, slots=[], now=500.0)
        self.assertEqual(recovered, [])
        self.assertEqual(json.loads((self.queue / "task-1.json").read_text())["state"], "RUNNING")

    def test_stale_task_recovers_only_after_lease_and_slot_are_absent(self):
        self.write_task()
        recovered = recover_stale_tasks(self.queue, self.state, slots=[{"is_processing": False}],
                                         now=500.0, stale_after=120.0)
        self.assertEqual(len(recovered), 1)
        task = json.loads((self.queue / "task-1.json").read_text())
        self.assertEqual(task["state"], "FAILED")
        self.assertEqual(task["error"].split(":")[0], "ORPHANED_TASK_RECOVERED")
        self.assertEqual(task["checkpoint"]["sha256"], "a" * 64)
        self.assertEqual(task["recovery"]["action"], "FAILED_REQUIRES_VERIFIED_CHECKPOINT_BEFORE_RETRY")

    def test_recent_task_is_not_recovered(self):
        self.write_task()
        self.assertEqual(recover_stale_tasks(self.queue, self.state, slots=[], now=150.0), [])
        self.assertEqual(json.loads((self.queue / "task-1.json").read_text())["state"], "RUNNING")

    def test_matching_live_inference_is_not_recovered(self):
        self.write_task()
        slots = [{"is_processing": True, "id_task": 77}]
        self.assertEqual(recover_stale_tasks(self.queue, self.state, slots=slots, now=500.0), [])
        self.assertEqual(json.loads((self.queue / "task-1.json").read_text())["state"], "RUNNING")

    def test_unknown_busy_slot_fails_closed(self):
        self.write_task()
        slots = [{"is_processing": True}]
        self.assertEqual(recover_stale_tasks(self.queue, self.state, slots=slots, now=500.0), [])
        self.assertEqual(json.loads((self.queue / "task-1.json").read_text())["state"], "RUNNING")

    def test_unavailable_slots_never_recover_a_task(self):
        self.write_task()
        self.assertEqual(recover_stale_tasks(self.queue, self.state, slots=None, now=500.0), [])
        self.assertEqual(json.loads((self.queue / "task-1.json").read_text())["state"], "RUNNING")

    def test_queue_snapshot_separates_recorded_active_from_stale(self):
        self.write_task()
        snap = queue_snapshot(self.queue, now=500.0)
        self.assertEqual(snap["counts"]["recorded_active"], 1)
        self.assertEqual(snap["counts"]["stale_candidates"], 1)
        self.assertEqual(snap["stale_candidates"][0]["task_id"], "task-1")


class ObserverIdentityTests(unittest.TestCase):
    def test_root_runs_systemctl_in_queue_owner_session(self):
        calls = []
        class Result:
            returncode = 0
            stdout = "active\n"
            stderr = ""
        def runner(command, **kwargs):
            calls.append((command, kwargs))
            return Result()
        with patch("luna_supervisor_guard.os.geteuid", return_value=0), \
             patch("luna_supervisor_guard.pwd.getpwuid") as getpwuid:
            getpwuid.return_value.pw_name = "luna-user"
            getpwuid.return_value.pw_dir = "/home/luna-user"
            result = run_user_systemctl(1000, ["is-active", "luna-model-qwen4.service"], runner=runner)
        self.assertEqual(result.stdout.strip(), "active")
        command, kwargs = calls[0]
        self.assertEqual(command[:4], ["runuser", "-u", "luna-user", "--"])
        self.assertIn("XDG_RUNTIME_DIR=/run/user/1000", command)
        self.assertIn("DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus", command)
        self.assertIn("systemctl", command)

    def test_owner_invocation_supplies_user_dbus_environment(self):
        captured = {}
        class Result:
            returncode = 0
            stdout = "active\n"
            stderr = ""
        def runner(command, **kwargs):
            captured["command"] = command
            captured["env"] = kwargs["env"]
            return Result()
        with patch("luna_supervisor_guard.os.geteuid", return_value=1000), \
             patch.dict("luna_supervisor_guard.os.environ", {"HOME": "/home/luna"}, clear=True):
            result = run_user_systemctl(1000, ["is-active", "luna-model-qwen4.service"], runner=runner)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(captured["env"]["XDG_RUNTIME_DIR"], "/run/user/1000")
        self.assertEqual(captured["env"]["DBUS_SESSION_BUS_ADDRESS"], "unix:path=/run/user/1000/bus")

    def test_unknown_foreign_user_is_not_reported_inactive(self):
        with patch("luna_supervisor_guard.os.geteuid", return_value=2000):
            self.assertIsNone(run_user_systemctl(1000, ["is-active", "x"], runner=lambda *a, **k: self.fail()))

    def test_service_state_distinguishes_unknown_from_inactive(self):
        class Result:
            def __init__(self, code, output):
                self.returncode = code
                self.stdout = output
                self.stderr = ""
        with patch("luna_supervisor_guard.os.geteuid", return_value=1000):
            self.assertEqual(service_state(1000, "x", runner=lambda *a, **k: Result(3, "inactive\n")), "INACTIVE")
            self.assertEqual(service_state(1000, "x", runner=lambda *a, **k: Result(1, "access denied\n")), "UNKNOWN")

    def test_read_only_progress_snapshot_reports_busy_without_mutating_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = Path(tmp) / "queue"
            queue.mkdir()
            task_path = queue / "task-1.json"
            original = json.dumps({"task_id": "task-1", "state": "RUNNING",
                                   "created_at": 100.0, "checkpoint": {"round": 4}})
            task_path.write_text(original)
            before = task_path.read_bytes()
            snapshot = read_only_snapshot(
                queue, 1000,
                systemctl_reader=lambda uid, unit: "ACTIVE",
                model_reader=lambda endpoint: {
                    "healthy": True, "busy": True,
                    "slots": [{"is_processing": True, "id_task": 91, "n_decoded": 12}],
                },
                now=123.0,
            )
            self.assertEqual(snapshot["observation_mode"], "READ_ONLY")
            self.assertEqual(snapshot["overall_state"], "ACTIVE")
            self.assertEqual(snapshot["inference"]["state"], "PROCESSING")
            self.assertTrue(snapshot["inference"]["busy"])
            self.assertEqual(task_path.read_bytes(), before)

    def test_unknown_busy_counter_does_not_become_idle(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = Path(tmp) / "queue"
            queue.mkdir()
            snap = read_only_snapshot(
                queue, 1000,
                systemctl_reader=lambda uid, unit: "ACTIVE",
                model_reader=lambda endpoint: {"healthy": True, "busy": None, "slots": None},
                now=123.0,
            )
        self.assertEqual(snap["inference"]["state"], "UNKNOWN")

    def test_healthy_endpoint_is_not_called_dormant_when_service_lookup_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = Path(tmp) / "queue"
            queue.mkdir()
            snap = read_only_snapshot(
                queue, 1000,
                systemctl_reader=lambda uid, unit: "UNKNOWN",
                model_reader=lambda endpoint: {"healthy": True, "busy": False, "slots": [{"is_processing": False}]},
                now=123.0,
            )
        self.assertEqual(snap["overall_state"], "MODEL_ENDPOINT_HEALTHY_SERVICE_STATE_UNKNOWN")
        self.assertEqual(snap["inference"]["state"], "IDLE")
        self.assertIsNone(snap["task_progress_percent"])

    def test_inactive_unit_with_healthy_endpoint_is_not_called_dormant(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = Path(tmp) / "queue"
            queue.mkdir()
            snap = read_only_snapshot(
                queue, 1000,
                systemctl_reader=lambda uid, unit: "INACTIVE",
                model_reader=lambda endpoint: {"healthy": True, "busy": True, "slots": [{"is_processing": True}]},
                now=123.0,
            )
        self.assertEqual(snap["overall_state"], "MODEL_ENDPOINT_HEALTHY_SERVICE_INACTIVE")
        self.assertEqual(snap["inference"]["state"], "PROCESSING")


if __name__ == "__main__":
    unittest.main()
