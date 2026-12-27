import importlib.util
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "luna_task_runtime.py"
spec = importlib.util.spec_from_file_location("luna_task_runtime", SRC)
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

class TaskRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.home())
        self.base = Path(self.tmp.name)
        self.workspace = self.base / "workspace"
        self.workspace.mkdir()
        self.state = self.base / "state"
        rt.STATE = self.state
        rt.QUEUE = self.state / "queue"
        rt.LEDGER = self.state / "events.jsonl"
        rt.LEDGER_LOCK = self.state / "events.lock"
        rt.task_context = {"task_id":"test-task"}

    def tearDown(self):
        self.tmp.cleanup()

    def test_submit_creates_queued_task(self):
        task = rt.submit(str(self.workspace), "Implementar una función")
        self.assertEqual(task["state"], "QUEUED")
        self.assertEqual(task["owner"], "QWEN4")
        self.assertIsNone(task["receipt"])
        self.assertEqual(rt.load_task(task["task_id"])["objective"], "Implementar una función")

    def test_workspace_must_be_under_home(self):
        with self.assertRaises(ValueError):
            rt.safe_workspace("/tmp")

    def test_read_and_write_file(self):
        result = rt.write_target(self.workspace, "src/main.py", "print('ok')\n")
        self.assertEqual(result["path"], "src/main.py")
        self.assertIn("print", rt.read_target(self.workspace, "src/main.py"))

    def test_overwrite_creates_backup(self):
        rt.write_target(self.workspace, "main.py", "old\n")
        result = rt.write_target(self.workspace, "main.py", "new\n")
        self.assertTrue(result["backup"])
        self.assertEqual(Path(result["backup"]).read_text(), "old\n")
        self.assertEqual((self.workspace / "main.py").read_text(), "new\n")

    def test_file_backup_can_be_restored_through_allowlisted_tool(self):
        rt.task_context = {"task_id":"restore-test"}
        rt.write_target(self.workspace, "restore.py", "original = True\n")
        changed = rt.write_target(self.workspace, "restore.py", "changed = True\n")
        restored = rt.invoke_tool("restore_file", {"path":"restore.py","backup":changed["backup"]}, self.workspace)
        self.assertEqual((self.workspace/"restore.py").read_text(), "original = True\n")
        self.assertTrue(restored["backup"])

    def test_rejects_traversal_and_protected_names(self):
        for name in ("../escape.py", "Louksna.md", "LEEME.txt", "CUSTOSZ/x.py", ".env", ".git/config"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                rt.write_target(self.workspace, name, "x")

    def test_rejects_environment_secret_reads(self):
        (self.workspace / ".env").write_text("TOKEN=secret\n")
        with self.assertRaises(ValueError):
            rt.read_target(self.workspace, ".env")

    def test_rejects_symlink_reads_and_writes(self):
        outside = self.base / "outside.py"
        outside.write_text("secret")
        (self.workspace / "link.py").symlink_to(outside)
        with self.assertRaises(ValueError):
            rt.read_target(self.workspace, "link.py")
        with self.assertRaises(ValueError):
            rt.write_target(self.workspace, "link.py", "overwrite")

    def test_validation_profile_is_allowlisted(self):
        with self.assertRaises(ValueError):
            rt.run_checks(self.workspace, "shell", [])
        (self.workspace / "x.py").write_text("value = 1\n")
        result = rt.run_checks(self.workspace, "python-compile", ["x.py"])
        self.assertEqual(result["exit_code"], 0)

    def test_hash_chained_ledger_detects_tampering(self):
        rt.event("ONE", {"x":1})
        lines = rt.LEDGER.read_text().splitlines()
        item = json.loads(lines[0]); item["data"]["x"] = 2
        rt.LEDGER.write_text(json.dumps(item) + "\n")
        with self.assertRaises(RuntimeError):
            rt.event("TWO", {"x":2})

    def test_worker_executes_qwen_tool_loop_and_records_receipt(self):
        (self.workspace / "input.txt").write_text("prueba de recepción\n")
        task = rt.submit(str(self.workspace), "Lee input.txt y devuelve su contenido")
        responses = [
            {"choices":[{"message":{"content":"{\"action\":\"read_file\",\"path\":\"input.txt\"}"}}]},
            {"choices":[{"message":{"content":"{\"action\":\"done\",\"result\":\"prueba de recepción\"}"}}]},
        ]
        class FakeResponse:
            status = 200
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit=-1): return json.dumps(self.payload).encode()
        requests = []
        slot_reads = {"count":0}
        def fake_urlopen(req, timeout=0):
            if req.full_url.endswith("/slots"):
                slot_reads["count"] += 1
                if slot_reads["count"] % 2 == 1:
                    return FakeResponse([{"id":0,"is_processing":False,"id_task":-1,"n_prompt_tokens":0,"n_ctx":512}])
                return FakeResponse([{"id":0,"is_processing":True,"id_task":7001,"n_prompt_tokens":1,"n_ctx":512}])
            __import__("time").sleep(0.1)
            requests.append(json.loads(req.data.decode("utf-8")))
            return FakeResponse(responses.pop(0))
        with patch.object(rt.urllib.request, "urlopen", side_effect=fake_urlopen):
            done = rt.worker(task["task_id"])
        self.assertEqual(len(requests), 2)
        self.assertTrue(all(item.get("cache_prompt") is True for item in requests))
        self.assertEqual(done["state"], "COMPLETED")
        self.assertEqual(done["receipt"]["by"], "QWEN4")
        self.assertEqual(done["receipt_count"], 2)
        self.assertEqual(done["last_receipt"]["request_sha256"], done["inference_request"]["request_sha256"])
        self.assertEqual(done["last_receipt"]["context_sha256"], done["inference_request"]["context_sha256"])
        self.assertEqual(done["last_receipt"]["ack_source"], "LIVE_INFERENCE_SLOT")
        self.assertTrue(done["last_receipt"]["response_sha256"])
        self.assertEqual(done["result"], "prueba de recepción")
        self.assertIsNotNone(rt.load_checkpoint(done))
        kinds = [json.loads(line)["kind"] for line in rt.LEDGER.read_text().splitlines()]
        self.assertLess(kinds.index("TASK_DISPATCHING"), kinds.index("QWEN4_REQUEST_SENT"))
        self.assertLess(kinds.index("QWEN4_REQUEST_SENT"), kinds.index("QWEN4_RECEIPT_CONFIRMED"))
        self.assertIn("TOOL_SUCCEEDED", kinds)
        self.assertEqual(kinds.count("QWEN4_RECEIPT_CONFIRMED"), 2)
        self.assertEqual(kinds.count("QWEN4_RESPONSE_CONFIRMED"), 2)
        self.assertLess(kinds.index("QWEN4_RECEIPT_CONFIRMED"), kinds.index("QWEN4_RESPONSE_CONFIRMED"))
        self.assertLess(kinds.index("QWEN4_RESPONSE_CONFIRMED"), kinds.index("TASK_COMPLETED"))

    def test_worker_refuses_a_preexisting_busy_qwen_slot(self):
        task = rt.submit(str(self.workspace), "No dupliques inferencia")
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self,limit=-1): return json.dumps([{"id":0,"is_processing":True,"id_task":55,"n_ctx":512}]).encode()
        with patch.object(rt.urllib.request,"urlopen",return_value=FakeResponse()) as opened:
            with self.assertRaisesRegex(RuntimeError,"slot is already busy"):
                rt.worker(task["task_id"])
        self.assertEqual(opened.call_count,1)
        failed=rt.load_task(task["task_id"])
        self.assertEqual(failed["state"],"FAILED")
        self.assertIsNone(failed["receipt"])

    def test_qwen4_agent_receipt_is_durable_before_model_wake(self):
        task = rt.submit(str(self.workspace), "Implementa una función")
        accepted = rt.accept(task["task_id"])
        self.assertEqual(accepted["state"], "AUTHORIZED")
        self.assertIsNone(accepted["receipt"])
        self.assertEqual(accepted["authorization"]["by"], "LOCAL_OPERATOR")
        self.assertIsNone(rt.load_task(task["task_id"])["receipt"])
        kinds = [json.loads(line)["kind"] for line in rt.LEDGER.read_text().splitlines()]
        self.assertLess(kinds.index("TASK_QUEUED"), kinds.index("TASK_AUTHORIZED"))
        self.assertNotIn("QWEN4_RECEIPT_CONFIRMED", kinds)

    def test_failed_task_retries_from_verified_checkpoint(self):
        task = rt.submit(str(self.workspace), "Continúa desde el checkpoint")
        task = rt.accept(task["task_id"])
        rt.persist_checkpoint(task, [{"role":"system","content":"contexto"}], 1)
        task["state"] = "FAILED"
        task["error"] = "simulated interruption"
        rt.save_task(task)
        resumed = rt.retry(task["task_id"])
        self.assertEqual(resumed["state"], "AUTHORIZED")
        self.assertIsNone(resumed["error"])
        self.assertEqual(rt.load_checkpoint(resumed)["round"], 1)

    def test_checkpoint_integrity_is_verified(self):
        task = rt.submit(str(self.workspace), "Checkpoint")
        rt.persist_checkpoint(task, [{"role":"system","content":"safe"}], 0)
        cp = rt.checkpoint_file(task["task_id"])
        wrapper = json.loads(cp.read_text())
        wrapper["payload"]["messages"][0]["content"] = "tampered"
        cp.write_text(json.dumps(wrapper))
        with self.assertRaisesRegex(RuntimeError, "integrity failure"):
            rt.load_checkpoint(task)

    def test_knowledge_tools_are_available_to_qwen(self):
        rt.knowledge.DATA = self.base / "knowledge"
        rt.knowledge.DB = rt.knowledge.DATA / "test.sqlite3"
        saved = rt.invoke_tool("remember", {"content":"preferencias persistentes","category":"test"}, self.workspace)
        self.assertEqual(saved["status"], "stored")
        found = rt.invoke_tool("recall_memory", {"query":"preferencias persistentes"}, self.workspace)
        self.assertTrue(found)
        doc = self.workspace / "guide.md"
        doc.write_text("documentación local indexable")
        ingested = rt.invoke_tool("ingest_document", {"path":str(doc)}, self.workspace)
        self.assertEqual(ingested["status"], "indexed")
        results = rt.invoke_tool("search_knowledge", {"query":"documentación indexable"}, self.workspace)
        self.assertTrue(results)
        linked = rt.invoke_tool("link_entities", {"subject":"Luna","predicate":"uses","object":"SQLite"}, self.workspace)
        self.assertEqual(linked["status"], "linked")
        graph = rt.invoke_tool("query_graph", {"entity":"Luna","direction":"out"}, self.workspace)
        self.assertEqual(graph[0]["object"], "SQLite")

    def test_qwen_action_parser_accepts_tool_field_with_params(self):
        action = rt.parse_action({"tool":"list_files","params":{"path":".github/workflows","limit":20}})
        self.assertEqual(action, {"action":"list_files","path":".github/workflows","limit":20})

    def test_qwen_action_parser_normalizes_read_file_params(self):
        action = rt.parse_action('{"action":"read_file","params":{"path":"README.md"}}')
        self.assertEqual(action, {"action":"read_file","path":"README.md"})

    def test_read_only_contract_and_tool_result_fit_qwen4_512_context(self):
        task={"objective":"PRUEBA GITHUB QWEN4, SOLO LECTURA. Usa git_status y github_actions_runs para confirmar rama y Actions. Lee README.md y un workflow pull_request hacia main. No escribas ni modifiques archivos, no hagas staging, commit, push ni PR. Devuelve repositorio, rama, SHA base, resumen de README y workflows identificados."}
        contract=rt.build_system_contract(task,self.workspace)
        self.assertNotIn(str(self.workspace), contract)
        self.assertIn("READ-ONLY", contract)
        self.assertIn("done requires a non-empty result field", contract)
        messages=[
            {"role":"system","content":contract},
            {"role":"assistant","content":'{"action":"git_status","args":{"repo":"Plomillo/luna-linux-bridge"}}'},
            {"role":"user","content":"RESULTADO DE HERRAMIENTAS: "+("x"*1200)},
        ]
        compacted=rt.compact_messages(messages)
        tokens,budget=rt.qwen4_generation_budget(compacted,requested_tokens=96,context_window=512)
        self.assertGreaterEqual(tokens,32)
        self.assertLessEqual(budget["estimated_prompt_tokens"]+tokens+16,512)
        self.assertLessEqual(len(compacted[-1]["content"]),360)

    def test_qwen_action_parser_accepts_knowledge_actions(self):
        self.assertEqual(rt.parse_action('{"action":"search_knowledge","query":"test"}')["action"], "search_knowledge")
        self.assertEqual(rt.parse_action('{"action":"link_entities","subject":"A","predicate":"uses","object":"B"}')["action"], "link_entities")

    def test_github_api_uses_existing_user_or_root_gh_auth_without_persisting_token(self):
        import io
        token = "ghp_" + ("a" * 36)
        failed = rt.subprocess.CompletedProcess([], 1, stdout="", stderr="not authenticated")
        authenticated = rt.subprocess.CompletedProcess([], 0, stdout=token + "\n", stderr="")
        with patch.object(rt.subprocess, "run", side_effect=[failed, authenticated]) as auth:
            with patch.object(rt.urllib.request, "urlopen", return_value=io.BytesIO(b'{"ok":true}')) as api:
                result = rt.github_api_get("Plomillo/luna-linux-bridge", "actions/runs")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(auth.call_count, 2)
        self.assertEqual(auth.call_args_list[0].args[0],
                         ["gh", "auth", "token", "--hostname", "github.com"])
        self.assertEqual(auth.call_args_list[1].args[0],
                         ["sudo", "-n", "-H", "gh", "auth", "token", "--hostname", "github.com"])
        request = api.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer " + token)

    def test_github_api_fails_closed_when_existing_gh_auth_is_unavailable(self):
        failed = rt.subprocess.CompletedProcess([], 1, stdout="", stderr="not authenticated")
        with patch.object(rt.subprocess, "run", return_value=failed):
            with patch.object(rt.urllib.request, "urlopen", side_effect=AssertionError("unauthenticated request")):
                with self.assertRaisesRegex(RuntimeError, "existing gh auth session required"):
                    rt.github_api_get("Plomillo/luna-linux-bridge", "actions/runs")

    def test_github_actions_runs_uses_authenticated_api_client(self):
        payload = {"workflow_runs":[{"id":77,"name":"contract","status":"completed",
            "conclusion":"success","head_branch":"luna/qwen4/test","created_at":"2026-12-06T00:00:00Z",
            "html_url":"https://github.com/Plomillo/luna-linux-bridge/actions/runs/77"}]}
        with patch.object(rt,"require_qwen_branch",return_value=("Plomillo/luna-linux-bridge","luna/qwen4/test")):
            with patch.object(rt,"github_api_get",return_value=payload) as api:
                result=rt.invoke_tool("github_actions_runs",{"limit":5},self.workspace)
        self.assertEqual(result["runs"][0]["databaseId"],77)
        self.assertEqual(result["runs"][0]["conclusion"],"success")
        api.assert_called_once_with("Plomillo/luna-linux-bridge","actions/runs",
                                    {"branch":"luna/qwen4/test","per_page":5})

    def test_github_actions_view_checks_branch_and_returns_job_steps(self):
        run={"id":88,"name":"contract","status":"completed","conclusion":"success",
             "head_branch":"luna/qwen4/test","created_at":"2026-12-06T00:00:00Z",
             "html_url":"https://github.com/Plomillo/luna-linux-bridge/actions/runs/88"}
        jobs={"jobs":[{"id":9,"name":"tests","conclusion":"success",
                       "steps":[{"name":"unit","conclusion":"success"}]}]}
        with patch.object(rt,"require_qwen_branch",return_value=("Plomillo/luna-linux-bridge","luna/qwen4/test")):
            with patch.object(rt,"github_api_get",side_effect=[run,jobs]) as api:
                with patch.object(rt,"github_command",side_effect=AssertionError("gh CLI must not be used")):
                    result=rt.invoke_tool("github_actions_view",{"run_id":88},self.workspace)
        self.assertEqual(result["jobs"][0]["steps"][0]["name"],"unit")
        self.assertEqual(api.call_count,2)

    def test_github_actions_view_rejects_run_from_another_branch(self):
        run={"id":89,"head_branch":"main"}
        with patch.object(rt,"require_qwen_branch",return_value=("Plomillo/luna-linux-bridge","luna/qwen4/test")):
            with patch.object(rt,"github_api_get",return_value=run):
                with self.assertRaisesRegex(RuntimeError,"does not belong to the current Qwen4 branch"):
                    rt.invoke_tool("github_actions_view",{"run_id":89},self.workspace)

    def test_github_api_rejects_endpoint_traversal(self):
        with self.assertRaisesRegex(ValueError,"invalid GitHub API endpoint"):
            rt.github_api_get("Plomillo/luna-linux-bridge","actions/../issues")

    def test_github_actions_runs_rejects_invalid_limit(self):
        with patch.object(rt,"require_qwen_branch",return_value=("Plomillo/luna-linux-bridge","luna/qwen4/test")):
            with self.assertRaisesRegex(ValueError,"limit must be 1..20"):
                rt.invoke_tool("github_actions_runs",{"limit":0},self.workspace)

    def test_list_files_enumerates_workflows_without_exposing_symlinks_or_secrets(self):
        folder = self.workspace / ".github" / "workflows"
        folder.mkdir(parents=True)
        (folder / "ci.yml").write_text("name: ci\\n")
        (folder / "release.yaml").write_text("name: release\\n")
        (folder / ".env").write_text("TOKEN=secret\\n")
        outside = self.base / "outside.yml"
        outside.write_text("secret workflow")
        (folder / "linked.yml").symlink_to(outside)
        result = rt.list_target(self.workspace, ".github/workflows", limit=10)
        self.assertEqual([entry["path"] for entry in result["entries"]],
                         [".github/workflows/ci.yml", ".github/workflows/release.yaml"])
        self.assertFalse(result["truncated"])
        with self.assertRaisesRegex(ValueError, "boolean"):
            rt.list_target(self.workspace, ".github/workflows", recursive="yes")

    def test_read_only_task_policy_denies_write_capable_actions(self):
        task={"objective":"PRUEBA SOLO LECTURA. No escribas ni modifiques archivos."}
        self.assertTrue(rt.task_is_read_only(task))
        self.assertTrue(rt.action_allowed_for_task(task,"read_file"))
        self.assertTrue(rt.action_allowed_for_task(task,"github_actions_runs"))
        self.assertFalse(rt.action_allowed_for_task(task,"write_file"))
        self.assertFalse(rt.action_allowed_for_task(task,"git_commit"))
        self.assertFalse(rt.action_allowed_for_task(task,"remember"))

    def test_worker_fails_closed_when_read_only_task_attempts_write(self):
        task=rt.submit(str(self.workspace),"SOLO LECTURA. No escribas archivos ni modifiques nada.")
        task["state"]="RUNNING"
        rt.save_task(task)
        responses=[
            {"choices":[{"finish_reason":"stop","message":{"content":json.dumps([
                {"action":"write_file","params":{"path":"blocked.txt","content":"must not be written"}}
            ])}}]},
            {"choices":[{"finish_reason":"stop","message":{"content":json.dumps(
                {"action":"done","result":"pretend success"}
            )}}]},
        ]
        class FakeResponse:
            status=200
            def __init__(self,payload): self.payload=payload
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self,limit=-1): return json.dumps(self.payload).encode()
        reads={"requests":0}
        def fake_urlopen(req,timeout=0):
            if req.full_url.endswith("/slots"):
                return FakeResponse([{"id":0,"is_processing":False,"id_task":-1,"n_ctx":512}])
            reads["requests"]+=1
            return FakeResponse(responses.pop(0))
        with patch.object(rt.urllib.request,"urlopen",side_effect=fake_urlopen):
            with patch.object(rt,"invoke_tool",side_effect=AssertionError("write tool must never execute")):
                with self.assertRaisesRegex(RuntimeError,"read-only task attempted"):
                    rt.worker(task["task_id"])
        self.assertFalse((self.workspace/"blocked.txt").exists())
        failed=rt.load_task(task["task_id"])
        self.assertEqual(failed["state"],"FAILED")
        self.assertIn("read-only task attempted",failed["error"])
        self.assertEqual(failed["denied_actions"][0]["action"],"write_file")
        kinds=[json.loads(line)["kind"] for line in rt.LEDGER.read_text().splitlines()]
        self.assertIn("TOOL_DENIED",kinds)

    def test_qwen4_generation_budget_adapts_to_512_token_context(self):
        messages=[{"role":"system","content":"x"*900}]
        tokens,budget=rt.qwen4_generation_budget(messages,requested_tokens=192,context_window=512)
        self.assertEqual(tokens,192)
        self.assertEqual(budget["context_window"],512)
        self.assertLessEqual(budget["estimated_prompt_tokens"]+tokens+16,512)

    def test_qwen4_generation_budget_fails_closed_before_context_overflow(self):
        with self.assertRaisesRegex(RuntimeError,"PROMPT_CONTEXT_BUDGET_EXCEEDED"):
            rt.qwen4_generation_budget([{"role":"system","content":"x"*1400}],
                                       requested_tokens=96,context_window=512)

    def test_worker_fails_before_http_when_task_context_exceeds_model_window(self):
        task=rt.submit(str(self.workspace),"x"*3000)
        task["state"]="RUNNING"
        rt.save_task(task)
        with patch.object(rt,"post_qwen_with_receipt",side_effect=AssertionError("HTTP must not be called")) as post:
            with self.assertRaisesRegex(RuntimeError,"PROMPT_CONTEXT_BUDGET_EXCEEDED"):
                rt.worker(task["task_id"])
        post.assert_not_called()
        failed=rt.load_task(task["task_id"])
        self.assertEqual(failed["state"],"FAILED")
        self.assertIn("PROMPT_CONTEXT_BUDGET_EXCEEDED",failed["error"])

    def test_action_parser_accepts_list_files(self):
        action=rt.parse_action('{"action":"list_files","path":".github/workflows","limit":3}')
        self.assertEqual(action,{"action":"list_files","path":".github/workflows","limit":3})

    def test_action_parser_rejects_unhashable_action_name_as_validation_error(self):
        with self.assertRaisesRegex(ValueError, "unregistered or missing action name"):
            rt.parse_actions(json.dumps({"action": ["read_file"], "params": {"path": "README.md"}}))

    def test_action_parser_accepts_qwen4_tool_params_envelope(self):
        raw=json.dumps({"tool":"list_files","params":{"path":".github/workflows","limit":20}})
        self.assertEqual(rt.parse_actions(raw),[{"action":"list_files","path":".github/workflows","limit":20}])

    def test_legacy_checkpoint_recovery_summarizes_successful_tool_history(self):
        summary = rt.recovered_tool_history_summary({"tool_call_history": [
            {"tool": "read_file", "status": "succeeded"},
            {"tool": "read_file", "status": "succeeded"},
            {"tool": "git_status", "status": "succeeded"},
            {"tool": "github_actions_runs", "status": "failed"},
        ]})
        self.assertIn("read_file x2", summary)
        self.assertIn("git_status x1", summary)
        self.assertNotIn("github_actions_runs", summary)
        self.assertIn("no inventes su contenido", summary)

    def test_missing_path_valueerror_is_a_non_executed_schema_error(self):
        self.assertTrue(rt.is_non_executed_schema_error(ValueError("path required")))
        self.assertTrue(rt.is_non_executed_schema_error(ValueError("query required")))
        self.assertTrue(rt.is_non_executed_schema_error("ValueError: path required"))

    def test_recovery_allowlist_restricts_read_only_actions_and_contract(self):
        task={
            "objective":"SOLO LECTURA. Consulta las ejecuciones pendientes y finaliza.",
            "recovery_objective":"Consulta github_actions_runs una vez para feature/recovery y luego done.",
            "recovery_allowed_actions":["github_actions_runs","done"],
        }
        self.assertTrue(rt.action_allowed_for_task(task,"github_actions_runs"))
        self.assertTrue(rt.action_allowed_for_task(task,"done"))
        self.assertFalse(rt.action_allowed_for_task(task,"read_file"))
        contract=rt.build_system_contract(task,self.workspace)
        self.assertIn("Allowed actions:github_actions_runs,done",contract)
        self.assertIn("Consulta github_actions_runs una vez",contract)
        self.assertNotIn("SOLO LECTURA. Consulta las ejecuciones pendientes",contract)
        self.assertNotIn("read_file",contract)
        self.assertIn("done requires a non-empty result field",contract)

    def test_recovery_contract_includes_only_signatures_for_allowed_actions(self):
        task={"objective":"READ-ONLY. Read README and one workflow.",
              "recovery_allowed_actions":["read_file","list_files","done"]}
        contract=rt.build_system_contract(task,self.workspace)
        self.assertIn("read_file path=filename",contract)
        self.assertIn("list_files path=directory",contract)
        self.assertNotIn("github_actions_runs",contract)

    def test_refresh_system_contract_preserves_compact_verified_progress(self):
        compact=("PROGRESO_VERIFICADO:\n"
                 "- Repo Plomillo/luna-linux-bridge; branch feature/recovery; HEAD 1234567.\n"
                 "- README.md and workflows verified; only github_actions_runs remains.")
        saved=[{"role":"system","content":"OLD CONTRACT"},{"role":"user","content":compact}]
        refreshed=rt.refresh_system_contract(saved,"NEW CONTRACT")
        self.assertEqual(refreshed[0]["content"],"NEW CONTRACT")
        self.assertEqual(refreshed[1]["content"],compact)

    def test_apply_recovery_summary_replaces_count_only_progress(self):
        generic="PROGRESO_VERIFICADO (no repetir acciones completadas):\\n- read_file x2; git_status x2"
        detailed=("PROGRESO_VERIFICADO (no repetir acciones completadas):\\n"
                  "- Repo Plomillo/luna-linux-bridge; branch feature/recovery; HEAD 1234567\\n"
                  "- README.md leído: encabezado # luna-linux-bridge\\n"
                  "- Pendiente: github_actions_runs una vez y done")
        messages=[
            {"role":"system","content":"READ-ONLY"},
            {"role":"user","content":generic},
            {"role":"assistant","content":"previous tool action"},
        ]
        result=rt.apply_recovery_summary(messages,{"recovery_summary":detailed})
        self.assertTrue(any(m.get("content")==detailed for m in result))
        self.assertFalse(any(m.get("content")==generic for m in result))
        self.assertTrue(any(m.get("content")=="previous tool action" for m in result))

    def test_apply_recovery_summary_replaces_stale_checkpoint_claims(self):
        stale=("PROGRESO_VERIFICADO:\\n"
               "- README.md and workflows verified; only github_actions_runs remains.")
        verified=("PROGRESO_VERIFICADO:\\n"
                  "- git_status×2 and github_actions_runs×2 succeeded.\\n"
                  "- No read_file/list_files success is recorded; README and workflow remain pending.")
        messages=[{"role":"system","content":"READ-ONLY"},{"role":"user","content":stale}]
        result=rt.apply_recovery_summary(messages,{"recovery_summary":verified})
        self.assertTrue(any(m.get("content")==verified for m in result))
        self.assertFalse(any(m.get("content")==stale for m in result))

    def test_apply_recovery_summary_accepts_legacy_verified_progress_prefix(self):
        summary="PROGRESO_VERIFICADO:\\n- Branch feature/recovery; github_actions_runs already checked."
        messages=[{"role":"system","content":"READ-ONLY"}]
        result=rt.apply_recovery_summary(messages,{"recovery_summary":summary})
        self.assertTrue(any(message.get("content")==summary for message in result))

    def test_completion_blockers_requires_successful_recovery_action(self):
        task={"unresolved_tool_failures":{},"recovery_required_actions":["github_actions_runs"],"tool_call_history":[]}
        blockers=rt.completion_blockers(task)
        self.assertEqual([item["tool"] for item in blockers],["github_actions_runs"])
        task["tool_call_history"]=[{"tool":"github_actions_runs","status":"succeeded"}]
        self.assertEqual(rt.completion_blockers(task),[])

    def test_worker_recovery_allowlist_blocks_repeated_read_without_poisoning_done(self):
        task=rt.submit(str(self.workspace),"SOLO LECTURA. Consulta GitHub y no modifiques archivos.")
        summary=("PROGRESO_VERIFICADO (no repetir acciones completadas):\n"
                 "- git_status, README.md y workflows ya verificados; solo falta github_actions_runs.")
        task.update(state="RUNNING",recovery_summary=summary,
                    recovery_objective="Consulta github_actions_runs una vez para feature/recovery y luego done.",
                    recovery_allowed_actions=["github_actions_runs","done"],
                    recovery_required_actions=["github_actions_runs"])
        rt.save_task(task)
        contract=rt.build_system_contract(task,self.workspace)
        rt.persist_checkpoint(task,[{"role":"system","content":contract},{"role":"user","content":summary}],0)
        def response(action):
            return (200,{"choices":[{"finish_reason":"stop","message":{"content":json.dumps(action)}}]})
        responses=[
            response({"action":"read_file"}),
            response({"action":"done","result":"No repetiré herramientas; finalizo."}),
            response({"action":"github_actions_runs","branch":"feature/recovery","limit":20}),
            response({"action":"done","result":"GitHub Actions verificado; no hay ejecuciones asociadas a la rama."}),
        ]
        with patch.object(rt,"post_qwen_with_receipt",side_effect=responses) as post:
            with patch.object(rt,"invoke_tool",return_value={"runs":[]}) as invoke:
                completed=rt.worker(task["task_id"])
        self.assertEqual(completed["state"],"COMPLETED")
        self.assertEqual(invoke.call_count,1)
        self.assertEqual(len(post.call_args_list),4)
        self.assertEqual(invoke.call_args.args[0],"github_actions_runs")
        self.assertEqual(completed.get("denied_actions",[]),[])
        self.assertEqual(completed["recovery_blocked_actions"][0]["action"],"read_file")
        self.assertEqual(completed.get("unresolved_tool_failures",{}),{})
        first_body=json.loads(post.call_args_list[0].args[0].data)
        first_messages=first_body["messages"]
        self.assertTrue(any(message.get("content")==summary for message in first_messages))
        system_message=first_messages[0]["content"]
        self.assertIn("Allowed actions:github_actions_runs,done",system_message)
        self.assertNotIn("read_file",system_message)

    def test_compact_messages_preserves_cumulative_verified_tool_progress(self):
        import json
        messages = [
            {"role": "system", "content": "READ-ONLY task contract"},
            {"role": "assistant", "content": '{"action":"git_status","args":{}}'},
            {"role": "user", "content": "RESULTADO DE HERRAMIENTAS: " + json.dumps([
                {"action": "git_status", "result": {"repository": "Plomillo/luna-linux-bridge",
                 "branch": "feature/probe", "status": "clean"}},
                {"action": "read_file", "result": {"path": "README.md", "content": "# Luna\nVerified README content"}},
            ]) + "\\nContinúa."},
        ]
        first = rt.compact_messages(messages)
        summary1 = next(m["content"] for m in first if m.get("role") == "user" and
                        m.get("content", "").startswith("PROGRESO_VERIFICADO"))
        self.assertIn("git_status", summary1)
        self.assertIn("feature/probe", summary1)
        self.assertIn("Verified README content", summary1)
        second = rt.compact_messages(first + [
            {"role": "assistant", "content": '{"action":"list_files","path":".github/workflows"}'},
            {"role": "user", "content": "RESULTADO DE HERRAMIENTAS: " + json.dumps([
                {"action": "list_files", "result": ["ci.yml", "release.yml"]}
            ])},
        ])
        summary2 = next(m["content"] for m in second if m.get("role") == "user" and
                        m.get("content", "").startswith("PROGRESO_VERIFICADO"))
        self.assertIn("git_status", summary2)
        self.assertIn("feature/probe", summary2)
        self.assertIn("read_file", summary2)
        self.assertIn("list_files", summary2)
        self.assertIn("ci.yml", summary2)
        tokens, budget = rt.qwen4_generation_budget(second, requested_tokens=64, context_window=512)
        self.assertGreaterEqual(tokens, 32)
        self.assertLessEqual(budget["estimated_prompt_tokens"] + tokens + 16, 512)

    def test_compact_messages_does_not_copy_arbitrary_file_contents_into_progress(self):
        import json
        messages = [
            {"role": "system", "content": "READ-ONLY task contract"},
            {"role": "assistant", "content": '{"action":"read_file","path":"private.txt"}'},
            {"role": "user", "content": "RESULTADO DE HERRAMIENTAS: " + json.dumps([
                {"action": "read_file", "result": {"path": "private.txt", "content": "DO_NOT_LEAK_THIS_CONTENT"}}
            ])},
        ]
        compacted = rt.compact_messages(messages)
        summary = next(m["content"] for m in compacted if m.get("role") == "user" and
                       m.get("content", "").startswith("PROGRESO_VERIFICADO"))
        self.assertIn("private.txt", summary)
        self.assertNotIn("DO_NOT_LEAK_THIS_CONTENT", summary)

    def test_compact_messages_truncates_plural_tool_results(self):
        raw="RESULTADO DE HERRAMIENTAS: "+json.dumps({"status":"x"*1000})
        messages=[
            {"role":"system","content":"system"},
            {"role":"assistant","content":json.dumps({"tool":"git_status"})},
            {"role":"user","content":raw},
        ]
        compacted=rt.compact_messages(messages,tool_result_chars=240)
        self.assertTrue(compacted[-1]["content"].startswith("RESULTADO DE HERRAMIENTAS: "))
        self.assertLess(len(compacted[-1]["content"]),len(raw))
        self.assertIn("[cut:",compacted[-1]["content"])
        self.assertIn("sha256=",compacted[-1]["content"])

    def test_read_only_system_contract_is_compact_and_preserves_objective(self):
        objective = "READ-ONLY: Confirm GitHub branch, README and pull_request workflows; do not modify files."
        system = rt.build_system_contract({"objective": objective}, Path("/tmp"))
        self.assertLessEqual(len(system), 650)
        self.assertIn("READ-ONLY", system)
        self.assertIn("no writes", system)
        self.assertIn(objective, system)
        self.assertIn("github_actions_runs", system)
        self.assertIn("done", system)
        self.assertIn("PROGRESO_VERIFICADO", system)

    def test_read_only_system_contract_fits_checkpoint_recovery_context(self):
        task={"objective":"SOLO LECTURA. Audita el repositorio y no modifiques archivos. "+("Contexto adicional. "*12)}
        contract=rt.build_system_contract(task,self.workspace)
        self.assertIn("READ-ONLY",contract)
        self.assertIn("github_actions_runs",contract)
        self.assertNotIn("write_file",contract)
        messages=[
            {"role":"system","content":contract},
            {"role":"assistant","content":json.dumps({"tool":"git_status"})},
            {"role":"user","content":"RESULTADO DE HERRAMIENTAS: "+("x"*900)},
        ]
        compacted=rt.compact_messages(messages)
        tokens,budget=rt.qwen4_generation_budget(compacted,requested_tokens=96,context_window=512)
        self.assertGreaterEqual(tokens,32)
        self.assertLessEqual(budget["estimated_prompt_tokens"]+tokens+16,512)
        refreshed=rt.refresh_system_contract(messages,contract)
        self.assertLessEqual(len(refreshed[-1]["content"]),240)

    def test_action_parser_accepts_fenced_arrays_and_nested_params(self):
        raw = chr(96) * 3 + "json\\n" + json.dumps([
            {"action":"read_file","params":{"path":"README.md"}},
            {"action":"git_status"}
        ]) + "\\n" + chr(96) * 3
        actions = rt.parse_actions(raw)
        self.assertEqual(actions[0], {"action":"read_file","path":"README.md"})
        self.assertEqual(actions[1], {"action":"git_status"})

    def test_action_parser_accepts_openai_tool_call_envelope(self):
        message = {"tool_calls":[{"id":"call-1","type":"function",
            "function":{"name":"read_file","arguments":json.dumps({"path":"README.md"})}}]}
        actions = rt.parse_actions(message)
        self.assertEqual(actions, [{"action":"read_file","path":"README.md"}])

    def test_action_parser_requires_done_to_be_standalone(self):
        for actions in (
            [{"action":"done","result":"finished"},{"action":"git_status"}],
            [{"action":"read_file","path":"README.md"},{"action":"done","result":"finished"}],
        ):
            with self.subTest(actions=actions):
                with self.assertRaisesRegex(ValueError,"done must be a standalone action"):
                    rt.parse_actions(json.dumps(actions))
        self.assertEqual(rt.parse_actions(json.dumps({"action":"done","result":"finished"})),
                         [{"action":"done","result":"finished"}])

    def test_worker_executes_multiple_actions_from_one_json_array_then_done(self):
        (self.workspace / "input.txt").write_text("batch action result\\n")
        task = rt.submit(str(self.workspace), "Lee input.txt y termina con el resultado")
        responses = [
            {"choices":[{"finish_reason":"stop","message":{"content":json.dumps([
                {"action":"read_file","params":{"path":"input.txt"}}
            ])}}]},
            {"choices":[{"finish_reason":"stop","message":{"content":json.dumps(
                {"action":"done","result":"batch action result"}
            )}}]},
        ]
        class FakeResponse:
            status=200
            def __init__(self,payload): self.payload=payload
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def read(self,limit=-1): return json.dumps(self.payload).encode()
        reads={"requests":0}
        def fake_urlopen(req,timeout=0):
            if req.full_url.endswith("/slots"):
                return FakeResponse([{"id":0,"is_processing":False,"id_task":-1,"n_prompt_tokens":0,"n_ctx":512}])
            reads["requests"]+=1
            return FakeResponse(responses.pop(0))
        with patch.object(rt.urllib.request,"urlopen",side_effect=fake_urlopen):
            done=rt.worker(task["task_id"])
        self.assertEqual(done["state"],"COMPLETED")
        self.assertEqual(done["result"],"batch action result")
        self.assertEqual(reads["requests"],2)
        kinds=[json.loads(line)["kind"] for line in rt.LEDGER.read_text().splitlines()]
        self.assertIn("TOOL_SUCCEEDED",kinds)
        self.assertIn("TASK_COMPLETED",kinds)

    def test_windows_lock_fallback_uses_msvcrt_contract(self):
        class FakeMsvcrt:
            LK_LOCK=1; LK_NBLCK=2; LK_UNLCK=3
            calls=[]
            @classmethod
            def locking(cls, fd, mode, count): cls.calls.append((mode,count))
        self.state.mkdir(parents=True, exist_ok=True)
        fd=os.open(self.state / "portable.lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            with patch.object(rt,"fcntl",None), patch.dict(sys.modules,{"msvcrt":FakeMsvcrt}):
                rt.lock_fd(fd,False); rt.unlock_fd(fd)
            self.assertEqual(FakeMsvcrt.calls,[(FakeMsvcrt.LK_NBLCK,1),(FakeMsvcrt.LK_UNLCK,1)])
        finally: os.close(fd)

    def test_worker_rejects_concurrent_execution(self):
        task = rt.submit(str(self.workspace), "No-op")
        lock = rt.STATE / "worker.lock"
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            rt.lock_fd(fd, False)
            with self.assertRaisesRegex(RuntimeError, "concurrent execution denied"):
                rt.worker(task["task_id"])
        finally:
            os.close(fd)

    def test_read_file_supports_bounded_line_windows(self):
        source = self.workspace / "large.py"
        source.write_text("".join(f"line-{i}\n" for i in range(1, 101)))
        result = rt.read_target_range(self.workspace, "large.py", start_line=10, end_line=12)
        self.assertEqual(result["content"], "line-10\nline-11\nline-12\n")
        self.assertEqual((result["start_line"], result["end_line"]), (10, 12))
        self.assertFalse(result["truncated"])
        self.assertEqual(result["total_bytes"], source.stat().st_size)

    def test_progress_observation_is_read_only_and_prefill_scoped(self):
        task = rt.submit(str(self.workspace), "Consultar progreso")
        rt.event("QWEN4_INFERENCE_PROGRESS", {"task_id":task["task_id"], "id":0,
            "n_prompt_tokens":100, "n_prompt_tokens_total":100, "n_prompt_tokens_processed":25, "n_prompt_tokens_cache":0})
        before_bytes = rt.LEDGER.read_bytes()
        before_mtime = rt.LEDGER.stat().st_mtime_ns
        observed = rt.status_with_observation(task["task_id"])
        after_bytes = rt.LEDGER.read_bytes()
        after_mtime = rt.LEDGER.stat().st_mtime_ns
        self.assertEqual(observed["progress_observation"]["ledger_integrity"], "VALID")
        self.assertEqual(observed["progress_observation"]["prompt_prefill_percent"], 25.0)
        self.assertEqual(observed["progress_observation"]["scope"], "PROMPT_PREFILL_ONLY_NOT_TASK_COMPLETION")
        self.assertEqual(before_bytes, after_bytes)
        self.assertEqual(before_mtime, after_mtime)

    def test_progress_observation_requires_decoded_counter_for_llama_total(self):
        task = rt.submit(str(self.workspace), "No hay total de tokens")
        rt.event("QWEN4_INFERENCE_PROGRESS", {"task_id":task["task_id"],
            "n_prompt_tokens":200, "n_prompt_tokens_processed":198, "n_prompt_tokens_cache":0})
        observed = rt.status_with_observation(task["task_id"])
        self.assertIsNone(observed["progress_observation"]["prompt_prefill_percent"])
        self.assertEqual(observed["progress_observation"]["prompt_prefill_percent_reason"], "TOTAL_PROMPT_TOKEN_COUNT_NOT_REPORTED")

    def test_progress_observation_derives_llama_input_total_from_decoded_counter(self):
        task = rt.submit(str(self.workspace), "Contadores llama.cpp")
        rt.event("QWEN4_INFERENCE_PROGRESS", {"task_id":task["task_id"],
            "n_prompt_tokens":278, "n_decoded":85, "n_prompt_tokens_processed":193,
            "n_prompt_tokens_cache":0})
        observed = rt.status_with_observation(task["task_id"])
        self.assertEqual(observed["progress_observation"]["prompt_prefill_percent"], 99.48)
        self.assertIsNone(observed["progress_observation"]["prompt_prefill_percent_reason"])

    def test_progress_observation_without_sample_has_no_percentage(self):
        task = rt.submit(str(self.workspace), "Sin inferencia todavía")
        observed = rt.status_with_observation(task["task_id"])
        self.assertIsNone(observed["progress_observation"]["latest_inference_sample"])
        self.assertIsNone(observed["progress_observation"]["prompt_prefill_percent"])

    def test_progress_observation_rejects_symlinked_state_parent(self):
        task = rt.submit(str(self.workspace), "Estado con symlink")
        real_state = self.base / "state-real"
        rt.STATE.rename(real_state)
        rt.STATE.symlink_to(real_state, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, "parent state path"):
            rt.status_with_observation(task["task_id"])

    def test_progress_observation_fails_closed_on_corrupt_ledger(self):
        task = rt.submit(str(self.workspace), "Ledger alterado")
        rt.event("QWEN4_INFERENCE_PROGRESS", {"task_id":task["task_id"],
            "n_prompt_tokens":10, "n_prompt_tokens_processed":5})
        rows = rt.LEDGER.read_text().splitlines()
        item = json.loads(rows[-1])
        item["data"]["n_prompt_tokens_processed"] = 9
        rows[-1] = json.dumps(item)
        rt.LEDGER.write_text("\n".join(rows) + "\n")
        with self.assertRaisesRegex(RuntimeError, "hash-chain failure"):
            rt.status_with_observation(task["task_id"])

    def test_invalid_progress_counters_never_produce_percentage(self):
        task = rt.submit(str(self.workspace), "Contadores inválidos")
        rt.event("QWEN4_INFERENCE_PROGRESS", {"task_id":task["task_id"],
            "n_prompt_tokens":0, "n_prompt_tokens_processed":-1})
        observed = rt.status_with_observation(task["task_id"])
        self.assertIsNone(observed["progress_observation"]["prompt_prefill_percent"])


class CheckpointRecoveryContractTests(unittest.TestCase):
    def test_legacy_tool_alias_and_nested_params_are_normalized(self):
        parsed = rt.parse_actions({
            "tool": "list_files",
            "params": {"path": ".github/workflows", "limit": 7},
        })
        self.assertEqual(parsed, [{
            "action": "list_files",
            "path": ".github/workflows",
            "limit": 7,
        }])

    def test_resumed_checkpoint_compacts_rejected_action_and_fits_context_budget(self):
        original = [
            {"role": "system", "content": "legacy contract"},
            {"role": "assistant", "content": '{"tool":"list_files","params":{"path":".github/workflows"}}'},
            {"role": "user", "content": "La respuesta anterior no cumplió el contrato de acciones. Devuelve JSON válido."},
        ]
        snapshot = json.loads(json.dumps(original))
        refreshed = rt.refresh_system_contract(original, "current contract " + ("x" * 1000))
        self.assertEqual(refreshed[0]["content"], "current contract " + ("x" * 1000))
        self.assertEqual(len(refreshed), 2)
        self.assertIn("previous action was rejected", refreshed[1]["content"])
        self.assertGreaterEqual(rt.qwen4_generation_budget(refreshed)[0], 32)
        self.assertEqual(original, snapshot)

    def test_checkpoint_refresh_preserves_latest_tool_result_bounded(self):
        messages = [
            {"role": "system", "content": "legacy"},
            {"role": "assistant", "content": '{"action":"read_file","path":"README.md"}'},
            {"role": "user", "content": "RESULTADO DE HERRAMIENTAS: " + ("x" * 1000)},
        ]
        refreshed = rt.refresh_system_contract(messages, "current")
        self.assertEqual(len(refreshed), 2)
        self.assertTrue(refreshed[1]["content"].startswith("RESULTADO DE HERRAMIENTAS:"))
        self.assertLessEqual(len(refreshed[1]["content"]), 400)

    def test_refresh_adds_system_contract_when_checkpoint_has_none(self):
        refreshed = rt.refresh_system_contract(
            [{"role": "user", "content": "Continue from checkpoint."}],
            "current contract",
        )
        self.assertEqual(refreshed, [{"role": "system", "content": "current contract"}])


if __name__ == "__main__":
    unittest.main(verbosity=2)

class CompletionGuardTests(unittest.TestCase):
    def test_done_is_blocked_while_tool_failures_remain_unresolved(self):
        task = {"unresolved_tool_failures": {
            "abc": {"tool": "read_file", "error": "FileNotFoundError"}
        }}
        self.assertEqual(rt.completion_blockers(task), [
            {"tool": "read_file", "error": "FileNotFoundError"}
        ])

    def test_done_is_allowed_after_matching_tool_retry_succeeds(self):
        task = {"unresolved_tool_failures": {
            "abc": {"tool": "read_file", "error": "FileNotFoundError"}
        }}
        task["unresolved_tool_failures"].pop("abc")
        self.assertEqual(rt.completion_blockers(task), [])


class RuntimeRecoveryRegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.home())
        self.root = Path(self.tmp.name)
        self.state = self.root / "state"
        rt.STATE = self.state
        rt.QUEUE = self.state / "queue"
        rt.LEDGER = self.state / "events.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_file_strips_spanish_imperative_only_when_clean_path_exists(self):
        target = self.root / "probe.txt"
        target.write_text("QWEN4_PROFILE_V2_LIVE_RECEIPT_OK", encoding="utf-8")
        normalized = rt.normalize_read_file_args(self.root, {"path": "Lee probe.txt"})
        self.assertEqual(normalized["path"], "probe.txt")
        self.assertEqual(rt.read_target(self.root, normalized["path"]), "QWEN4_PROFILE_V2_LIVE_RECEIPT_OK")

    def test_read_file_preserves_a_real_filename_starting_with_lee(self):
        target = self.root / "Lee probe.txt"
        target.write_text("literal filename", encoding="utf-8")
        normalized = rt.normalize_read_file_args(self.root, {"path": "Lee probe.txt"})
        self.assertEqual(normalized["path"], "Lee probe.txt")

    def test_third_identical_tool_call_is_denied(self):
        task = {}
        args = {"path": "README.md"}
        self.assertTrue(rt.register_tool_call(task, "read_file", args))
        self.assertTrue(rt.register_tool_call(task, "read_file", args))
        self.assertFalse(rt.register_tool_call(task, "read_file", args))

    def test_failed_identical_tool_call_can_be_retried_once(self):
        task = {}
        args = {"path": "README.md"}
        self.assertTrue(rt.register_tool_call(task, "read_file", args))
        self.assertTrue(rt.settle_tool_call(task, "read_file", args, "failed"))
        self.assertTrue(rt.register_tool_call(task, "read_file", args))
        self.assertTrue(rt.settle_tool_call(task, "read_file", args, "succeeded"))
        self.assertFalse(rt.register_tool_call(task, "read_file", args))

    def test_legacy_tool_history_without_outcome_does_not_count_as_success(self):
        args = {"path": "README.md"}
        signature = rt.digest({"tool": "read_file", "args": args})
        task = {"tool_call_history": [{"signature": signature, "tool": "read_file", "at": 1}]}
        self.assertTrue(rt.register_tool_call(task, "read_file", args))

    def test_manual_retry_claims_running_without_supervisor_dispatch_window(self):
        task = rt.submit(str(self.root), "Manual recovery claim")
        task["state"] = "FAILED"
        task["authorization"] = {"by": "LOCAL_OPERATOR"}
        rt.save_task(task)
        retried = rt.retry(task["task_id"], dispatch=False)
        self.assertEqual(retried["state"], "RUNNING")
        self.assertEqual(retried["authorization"]["by"], "LOCAL_OPERATOR")
        kinds = [json.loads(line)["kind"] for line in rt.LEDGER.read_text().splitlines()]
        self.assertIn("TASK_RECOVERY_CLAIMED", kinds)

    def test_legacy_schema_failures_are_reclassified_but_real_failures_remain(self):
        task = {"unresolved_tool_failures": {
            "schema": {"tool": "write_file", "error": "{'error': 'ValueError: path and content required'}"},
            "real": {"tool": "read_file", "error": "FileNotFoundError: README.md"},
        }}
        removed = rt.reclassify_legacy_tool_schema_failures(task)
        self.assertEqual([item["key"] for item in removed], ["schema"])
        self.assertNotIn("schema", task["unresolved_tool_failures"])
        self.assertIn("real", task["unresolved_tool_failures"])
        self.assertEqual(task["recovery_history"][-1]["reason"],
                         "LEGACY_TOOL_SCHEMA_VALIDATION_FAILURE_RECLASSIFIED_NO_SIDE_EFFECT")

    def test_compact_contract_preserves_objective_and_explains_filename_rule(self):
        objective = "Lee probe.txt y devuelve su contenido exacto. " + ("Requisito. " * 12)
        contract = rt.build_system_contract({"objective": objective}, self.root)
        self.assertIn(objective.strip(), contract)
        self.assertIn("Spanish imperatives", contract)
        self.assertLess(len(contract), 1200)

    def test_default_generation_budget_allows_longer_json_tool_payloads(self):
        tokens, budget = rt.qwen4_generation_budget([{"role": "system", "content": "compact contract"}], context_window=512)
        self.assertEqual(tokens, 256)
        self.assertLessEqual(budget["estimated_prompt_tokens"] + tokens + 16, 512)
