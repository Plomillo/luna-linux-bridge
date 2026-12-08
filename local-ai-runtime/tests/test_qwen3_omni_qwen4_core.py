import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from qwen3_omni_qwen4_core import (CoreError, TaskStore, _chat, _json_object, execute_handoff, recover,
                             _acquire_model_operation_lock, _release_model_operation_lock,
                             _cgroup_observation, _verify_models_unloaded)


class CgroupAccountingTests(unittest.TestCase):
    def _write_model_service(self, proc_root: Path, cgroup_root: Path, pid: int, unit: str,
                             current: int = 700 * 1024**2) -> Path:
        rel = (Path("user.slice") / "user-1000.slice" / "user@1000.service" /
               "luna.slice" / "luna-models.slice")
        shared = cgroup_root / rel
        service = shared / unit
        (proc_root / str(pid)).mkdir(parents=True)
        service.mkdir(parents=True)
        (proc_root / str(pid) / "cgroup").write_text(f"0::{(rel / unit).as_posix()}\n")
        (shared / "memory.max").write_text(str(2 * 1024**3))
        (shared / "memory.current").write_text(str(current))
        (service / "memory.max").write_text(str(2 * 1024**3))
        (service / "memory.current").write_text(str(current))
        return shared

    def test_distinct_qwen_service_cgroups_resolve_to_one_shared_slice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); proc = root / "proc"; cgroups = root / "cgroup"
            q3 = self._write_model_service(proc, cgroups, 101, "luna-model-qwen3-omni.service")
            q4 = self._write_model_service(proc, cgroups, 202, "luna-model-qwen4.service")
            a = _cgroup_observation([101], proc, cgroups)
            b = _cgroup_observation([202], proc, cgroups)
            self.assertEqual(a["path"], b["path"])
            self.assertEqual(Path(a["path"]), q3)
            self.assertEqual(a["path"], str(q4))
            self.assertEqual(a["limit_bytes"], 2 * 1024**3)
            self.assertEqual(a["service_cgroups"], [str(q3 / "luna-model-qwen3-omni.service")])
            self.assertEqual(b["service_cgroups"], [str(q4 / "luna-model-qwen4.service")])

    def test_model_process_outside_shared_slice_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); proc = root / "proc"; cgroups = root / "cgroup"
            (proc / "303").mkdir(parents=True)
            (proc / "303" / "cgroup").write_text("0::/user.slice/other.service\n")
            with self.assertRaisesRegex(CoreError, "MODEL_PROCESS_OUTSIDE_SHARED_LUNA_MODELS_SLICE"):
                _cgroup_observation([303], proc, cgroups)

    def test_unload_accepts_reclaimable_file_cache_after_model_process_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            group = Path(tmp) / "luna-models.slice"; group.mkdir()
            (group / "memory.current").write_text(str(500 * 1024**2))
            (group / "memory.stat").write_text(
                f"anon {16 * 1024**2}\nfile {484 * 1024**2}\nfile_mapped 0\n")
            with patch("qwen3_omni_qwen4_core._model_processes", return_value=[]):
                result = _verify_models_unloaded(str(group))
            self.assertTrue(result["memory_released"])
            self.assertTrue(result["file_cache_reclaimable"])
            self.assertEqual(result["anonymous_memory_after_unload_bytes"], 16 * 1024**2)
            self.assertEqual(result["file_mapped_after_unload_bytes"], 0)

    def test_unload_rejects_residual_anonymous_inference_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            group = Path(tmp) / "luna-models.slice"; group.mkdir()
            (group / "memory.current").write_text(str(128 * 1024**2))
            (group / "memory.stat").write_text(
                f"anon {96 * 1024**2}\nfile {32 * 1024**2}\nfile_mapped 0\n")
            with patch("qwen3_omni_qwen4_core._model_processes", return_value=[]):
                with self.assertRaisesRegex(CoreError, "MODEL_ANONYMOUS_MEMORY_NOT_RELEASED"):
                    _verify_models_unloaded(str(group))

    def test_unload_rejects_residual_model_file_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            group = Path(tmp) / "luna-models.slice"; group.mkdir()
            (group / "memory.current").write_text(str(128 * 1024**2))
            (group / "memory.stat").write_text(
                f"anon {16 * 1024**2}\nfile {112 * 1024**2}\nfile_mapped {96 * 1024**2}\n")
            with patch("qwen3_omni_qwen4_core._model_processes", return_value=[]):
                with self.assertRaisesRegex(CoreError, "MODEL_FILE_MAPPING_REMAINS"):
                    _verify_models_unloaded(str(group))


class BoundedInferenceRequestTests(unittest.TestCase):
    def test_chat_request_has_explicit_generation_budget(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message": {"content": "{}"}}]
        }).encode()
        with patch("qwen3_omni_qwen4_core.urllib.request.urlopen", return_value=response) as open_url:
            self.assertEqual(_chat("http://127.0.0.1:9932", "system", "user", max_tokens=73), "{}")
        request = open_url.call_args.args[0]
        self.assertEqual(json.loads(request.data)["max_tokens"], 73)

    def test_chat_rejects_unbounded_or_invalid_generation_budgets(self):
        for value in (0, 513, -1, True, 1.5):
            with self.subTest(value=value), self.assertRaisesRegex(CoreError, "MAX_TOKENS_OUT_OF_RANGE"):
                _chat("http://127.0.0.1:9932", "system", "user", max_tokens=value)


class CorePersistenceTests(unittest.TestCase):
    def test_model_operation_lock_is_exclusive_across_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("qwen3_omni_qwen4_core.CORE_HOME", Path(tmp)):
                first = _acquire_model_operation_lock()
                try:
                    with self.assertRaisesRegex(CoreError, "MODEL_OPERATION_ALREADY_ACTIVE"):
                        _acquire_model_operation_lock()
                finally:
                    _release_model_operation_lock(first)
                second = _acquire_model_operation_lock()
                _release_model_operation_lock(second)

    def test_handoff_lock_conflict_does_not_stop_another_model_operation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            store = TaskStore(root / "queue.sqlite3")
            with patch("qwen3_omni_qwen4_core._acquire_model_operation_lock",
                       side_effect=CoreError("MODEL_OPERATION_ALREADY_ACTIVE")), \
                 patch("qwen3_omni_qwen4_core._run_launcher") as launcher, \
                 patch("qwen3_omni_qwen4_core.EVIDENCE", root / "evidence"):
                result = execute_handoff("Do not interrupt another task", workspace, store)
            self.assertEqual(result["status"], "FAIL_CLOSED")
            self.assertIn("MODEL_OPERATION_ALREADY_ACTIVE", result["error"])
            launcher.assert_not_called()

    def test_handoff_refuses_to_stop_a_preexisting_model_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            store = TaskStore(root / "queue.sqlite3")
            with patch("qwen3_omni_qwen4_core.CORE_HOME", root / "core"), \
                 patch("qwen3_omni_qwen4_core.EVIDENCE", root / "evidence"), \
                 patch("qwen3_omni_qwen4_core._model_processes", return_value=[
                     (123, ["llama-server", "--model", "Qwen4-35B-A3B-AD-IQ2-Quality.gguf"])
                 ]), \
                 patch("qwen3_omni_qwen4_core._run_launcher") as launcher:
                result = execute_handoff("Do not interrupt active Qwen4", workspace, store)
            self.assertEqual(result["status"], "FAIL_CLOSED")
            self.assertIn("PREEXISTING_TARGET_MODEL_PROCESSES_REMAIN", result["error"])
            launcher.assert_not_called()

    def test_queue_and_checkpoint_survive_store_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "queue.sqlite3"
            first = TaskStore(db)
            first.create("task-1", "add a feature")
            first.transition("task-1", "QWEN3_OMNI_ACTIVE", payload={"model": "Qwen3-Omni"})
            first.transition("task-1", "PACKET_PERSISTED", "packet_json",
                             {"objective": "add feature", "acceptance_criteria": ["test"]})
            second = TaskStore(db)
            recovered = recover("task-1", second)
            self.assertEqual(recovered["state"], "PACKET_PERSISTED")
            self.assertEqual(recovered["packet"]["objective"], "add feature")
            self.assertEqual([e["state"] for e in recovered["events"]],
                             ["RECEIVED", "QWEN3_OMNI_ACTIVE", "PACKET_PERSISTED"])

    def test_handoff_requires_real_ack_and_persists_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            import subprocess
            subprocess.run(["git", "init", "-q"], cwd=workspace, check=True)
            (workspace / "README.md").write_text("before\n")
            subprocess.run(["git", "add", "README.md"], cwd=workspace, check=True)
            subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com",
                            "commit", "-qm", "initial"], cwd=workspace, check=True)
            store = TaskStore(root / "queue.sqlite3")
            packet = {"objective": "append a line", "instructions": ["edit README"],
                      "context": "repo", "requirements": ["preserve first line"],
                      "acceptance_criteria": ["second line exists"], "task_id": "ignored"}
            ack = {"received": True, "understood": True, "task_id": "task-x",
                   "objective": "append a line", "requirements_count": 1,
                   "acceptance_criteria_count": 1, "blockers": []}
            patch_text = ("diff --git a/README.md b/README.md\n"
                          "--- a/README.md\n+++ b/README.md\n"
                          "@@ -1 +1,2 @@\n before\n+after\n")
            responses = [json.dumps(packet), json.dumps(ack),
                         json.dumps({"status": "PATCH_READY", "summary": "added line",
                                     "unified_diff": patch_text, "verification_plan": ["cat README.md"],
                                     "risks": []})]
            def fake_chat(*args, **kwargs):
                return responses.pop(0)
            with patch("qwen3_omni_qwen4_core.uuid.uuid4", return_value="task-x"), \
                 patch("qwen3_omni_qwen4_core._run_launcher", return_value="ok"), \
                 patch("qwen3_omni_qwen4_core._wait_endpoint", side_effect=["http://127.0.0.1:8081",
                                                                     "http://127.0.0.1:8082"]), \
                 patch("qwen3_omni_qwen4_core._verify_model_memory", return_value={
                     "path": "/sys/fs/cgroup/luna-model-2g", "limit_bytes": 2147483648,
                     "current_bytes": 1024, "within_2_gib": True, "model_pids": [123]}), \
                 patch("qwen3_omni_qwen4_core._chat", side_effect=fake_chat), \
                 patch("qwen3_omni_qwen4_core._model_processes", return_value=[]), \
                 patch("qwen3_omni_qwen4_core._verify_models_unloaded", return_value={"memory_released": True}), \
                 patch("qwen3_omni_qwen4_core._model_processes", return_value=[]), \
                 patch("qwen3_omni_qwen4_core.EVIDENCE", root / "evidence"):
                result = execute_handoff("Implement append line", workspace, store)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual((workspace / "README.md").read_text(), "before\nafter\n")
            self.assertEqual(store.get(result["task_id"])["state"], "COMPLETED")
            self.assertTrue((root / "evidence" / f"{result['task_id']}.packet.json").is_file())
            self.assertTrue((root / "evidence" / f"{result['task_id']}.ack.json").is_file())
            self.assertTrue((root / "evidence" / f"{result['task_id']}.result.json").is_file())

    def test_handoff_fails_closed_when_qwen4_does_not_acknowledge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            store = TaskStore(root / "queue.sqlite3")
            responses = [json.dumps({"objective": "x", "instructions": ["x"], "context": "x",
                                     "requirements": ["x"], "acceptance_criteria": ["x"]}),
                         json.dumps({"received": False, "understood": False, "task_id": "wrong"})]
            with patch("qwen3_omni_qwen4_core._run_launcher", return_value="ok"), \
                 patch("qwen3_omni_qwen4_core._wait_endpoint", side_effect=["http://127.0.0.1:8081",
                                                                     "http://127.0.0.1:8082"]), \
                 patch("qwen3_omni_qwen4_core._verify_model_memory", return_value={
                     "path": "/sys/fs/cgroup/luna-model-2g", "limit_bytes": 2147483648,
                     "current_bytes": 1024, "within_2_gib": True, "model_pids": [123]}), \
                 patch("qwen3_omni_qwen4_core._chat", side_effect=responses), \
                 patch("qwen3_omni_qwen4_core._model_processes", return_value=[]), \
                 patch("qwen3_omni_qwen4_core._verify_models_unloaded", return_value={"memory_released": True}), \
                 patch("qwen3_omni_qwen4_core.EVIDENCE", root / "evidence"):
                result = execute_handoff("Do task", workspace, store)
            self.assertEqual(result["status"], "FAIL_CLOSED")
            self.assertIn("RECEIPT_OR_UNDERSTANDING", result["error"])
            self.assertEqual(store.get(result["task_id"])["state"], "FAILED")

    def test_handoff_rejects_independent_model_cgroups(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            store = TaskStore(root / "queue.sqlite3")
            packet = {"objective": "x", "instructions": ["x"], "context": "x",
                      "requirements": ["x"], "acceptance_criteria": ["x"]}
            memory_qwen3_omni = {"path": "/sys/fs/cgroup/qwen3-omni", "limit_bytes": 2147483648,
                           "current_bytes": 1024, "within_2_gib": True, "model_pids": [123]}
            memory_qwen4 = {"path": "/sys/fs/cgroup/qwen4", "limit_bytes": 2147483648,
                            "current_bytes": 1024, "within_2_gib": True, "model_pids": [456]}
            with patch("qwen3_omni_qwen4_core._run_launcher", return_value="ok"), \
                 patch("qwen3_omni_qwen4_core._wait_endpoint", side_effect=["http://127.0.0.1:8081",
                                                                     "http://127.0.0.1:8082"]), \
                 patch("qwen3_omni_qwen4_core._verify_model_memory", side_effect=[memory_qwen3_omni, memory_qwen4]), \
                 patch("qwen3_omni_qwen4_core._chat_observed", return_value=(json.dumps(packet), {"sample_count": 2})), \
                 patch("qwen3_omni_qwen4_core._model_processes", return_value=[]), \
                 patch("qwen3_omni_qwen4_core.EVIDENCE", root / "evidence"):
                result = execute_handoff("Do task", workspace, store)
            self.assertEqual(result["status"], "FAIL_CLOSED")
            self.assertIn("SAME_SHARED_CGROUP", result["error"])
            self.assertEqual(store.get(result["task_id"])["state"], "FAILED")

    def test_resume_continues_from_persisted_qwen3_omni_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            import subprocess
            subprocess.run(["git", "init", "-q"], cwd=workspace, check=True)
            (workspace / "README.md").write_text("before\n")
            subprocess.run(["git", "add", "README.md"], cwd=workspace, check=True)
            subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com",
                            "commit", "-qm", "initial"], cwd=workspace, check=True)
            store = TaskStore(root / "queue.sqlite3")
            task_id = "resume-task"
            store.create(task_id, "append a line")
            memory = {"path": "/sys/fs/cgroup/shared-models", "limit_bytes": 2147483648,
                      "current_bytes": 1024, "within_2_gib": True, "model_pids": [321]}
            store.transition(task_id, "QWEN3_OMNI_ACTIVE", payload={"memory": memory})
            packet = {"task_id": task_id, "objective": "append a line",
                      "instructions": ["append after first line"], "context": "README.md",
                      "requirements": ["preserve first line"],
                      "acceptance_criteria": ["second line is present"]}
            store.transition(task_id, "PACKET_PERSISTED", "packet_json", packet)
            ack = {"received": True, "understood": True, "task_id": task_id,
                   "objective": "append a line", "requirements_count": 1,
                   "acceptance_criteria_count": 1, "blockers": []}
            patch_text = ("diff --git a/README.md b/README.md\n"
                          "--- a/README.md\n+++ b/README.md\n"
                          "@@ -1 +1,2 @@\n before\n+after\n")
            execution = {"status": "PATCH_READY", "summary": "added line",
                         "unified_diff": patch_text, "verification_plan": ["git diff --check"],
                         "risks": []}
            with patch("qwen3_omni_qwen4_core._run_launcher", return_value="ok"), \
                 patch("qwen3_omni_qwen4_core._wait_endpoint", return_value="http://127.0.0.1:8082"), \
                 patch("qwen3_omni_qwen4_core._verify_model_memory", return_value=memory), \
                 patch("qwen3_omni_qwen4_core._chat", side_effect=[json.dumps(ack), json.dumps(execution)]), \
                 patch("qwen3_omni_qwen4_core._verify_models_unloaded", return_value={"memory_released": True}), \
                 patch("qwen3_omni_qwen4_core._model_processes", return_value=[]), \
                 patch("qwen3_omni_qwen4_core.EVIDENCE", root / "evidence"):
                from qwen3_omni_qwen4_core import resume_task
                result = resume_task(task_id, workspace, store)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual((workspace / "README.md").read_text(), "before\nafter\n")
            self.assertEqual(store.get(task_id)["state"], "COMPLETED")
            self.assertTrue((root / "evidence" / f"{task_id}.recovery.json").is_file())



    def test_rejects_skipped_state_transitions(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TaskStore(Path(tmp) / "queue.sqlite3")
            store.create("task-state", "request")
            with self.assertRaisesRegex(CoreError, "INVALID_STATE_TRANSITION"):
                store.transition("task-state", "COMPLETED")
            self.assertEqual(store.get("task-state")["state"], "RECEIVED")

    def test_checkpoint_payload_is_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TaskStore(Path(tmp) / "queue.sqlite3")
            store.create("task-checkpoint", "request")
            store.transition("task-checkpoint", "QWEN3_OMNI_ACTIVE")
            packet = {"objective": "original", "requirements": ["one"]}
            store.transition("task-checkpoint", "PACKET_PERSISTED", "packet_json", packet)
            with self.assertRaisesRegex(CoreError, "IMMUTABLE_CHECKPOINT_CONFLICT"):
                store.transition("task-checkpoint", "QWEN4_ACTIVE", "packet_json",
                                 {"objective": "rewritten", "requirements": ["one"]})
            self.assertEqual(store.get("task-checkpoint")["packet"], packet)


    def test_result_checkpoint_allows_only_monotonic_evidence_enrichment(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TaskStore(Path(tmp) / "queue.sqlite3")
            store.create("task-result", "request")
            store.transition("task-result", "QWEN3_OMNI_ACTIVE")
            store.transition("task-result", "PACKET_PERSISTED", "packet_json", {"objective": "x"})
            store.transition("task-result", "QWEN4_ACTIVE")
            execution = {"execution": {"patch": "diff"}, "model": "qwen4"}
            store.transition("task-result", "PATCH_READY", "result_json", execution)
            enriched = {**execution, "verification": [{"returncode": 0}]}
            store.transition("task-result", "PATCH_APPLIED", "result_json", enriched)
            self.assertEqual(store.get("task-result")["result"], enriched)
            with self.assertRaisesRegex(CoreError, "IMMUTABLE_CHECKPOINT_CONFLICT"):
                store.transition("task-result", "COMPLETED", "result_json",
                                 {**enriched, "execution": {"patch": "changed"}})

    def test_completed_task_is_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TaskStore(Path(tmp) / "queue.sqlite3")
            store.create("task-terminal", "request")
            store.transition("task-terminal", "QWEN3_OMNI_ACTIVE")
            store.transition("task-terminal", "PACKET_PERSISTED", "packet_json",
                             {"objective": "x"})
            store.transition("task-terminal", "QWEN4_ACTIVE")
            store.transition("task-terminal", "PATCH_READY", "result_json", {"patch": "x"})
            store.transition("task-terminal", "PATCH_APPLIED")
            store.transition("task-terminal", "COMPLETED")
            with self.assertRaisesRegex(CoreError, "INVALID_STATE_TRANSITION"):
                store.transition("task-terminal", "FAILED")
            self.assertEqual(store.get("task-terminal")["state"], "COMPLETED")


class JsonResponseContractTests(unittest.TestCase):
    def test_accepts_markdown_json_fence_and_nested_objects(self):
        fence = chr(96) * 3
        raw = fence + 'json\n{"task":{"id":"x","meta":{"note":"brace } inside string"}}}\n' + fence
        parsed = _json_object(raw, "TEST")
        self.assertEqual(parsed["task"]["meta"]["note"], "brace } inside string")

    def test_accepts_one_object_surrounded_by_prose(self):
        parsed = _json_object('Result follows:\n{"ok":true,"items":[{"n":1}]}\nFinished.', "TEST")
        self.assertEqual(parsed, {"ok": True, "items": [{"n": 1}]})

    def test_rejects_two_top_level_objects_as_ambiguous(self):
        with self.assertRaisesRegex(CoreError, "AMBIGUOUS_JSON"):
            _json_object('{"ok":true} and {"ok":false}', "TEST")

    def test_rejects_malformed_nested_json(self):
        with self.assertRaisesRegex(CoreError, "NOT_JSON"):
            _json_object('prefix {"outer":{"inner":}} suffix', "TEST")

    def test_rejects_array_even_when_valid_json(self):
        with self.assertRaisesRegex(CoreError, "NOT_OBJECT"):
            _json_object('[{"ok":true}]', "TEST")

    def test_rejects_empty_and_non_string_payloads(self):
        for raw in ("", "   ", None):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(CoreError, "NOT_JSON"):
                    _json_object(raw, "TEST")


if __name__ == "__main__":
    unittest.main()
