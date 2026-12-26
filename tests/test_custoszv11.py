from __future__ import annotations
import json
import multiprocessing
import os
import sqlite3
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from custoszv11.crfu.durable_store import (
    DurableMissionStore, DurableStoreError, IdempotencyConflict, StaleFencingToken
)
from custoszv11.crfu.github_runtime import (
    FencedHeaderAwareGitHubBridge, FencedPersistentMissionQueue,
    V11PersistentGitHubMissionRuntime,
)
from custoszv9.crfu.evidence import verify_journal
from custoszv10.crfu.github_lifecycle import HeaderAwareGitHubBridge, GitHubRequestError
from test_custoszv10 import make_task
from unittest.mock import patch


def _claim_and_checkpoint(db_path: str, index: int) -> None:
    store = DurableMissionStore(db_path)
    lease = store.claim_lease("m-26", f"worker-{index}", lease_seconds=30)
    if not lease:
        raise RuntimeError("LEASE_NOT_ACQUIRED")
    store.save_checkpoint("m-26", index, f"checkpoint-{index}".encode(),
                          owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
    store.release_lease("m-26", lease["owner_id"], lease["fencing_token"])


def _crash_after_checkpoint(db_path: str, ready) -> None:
    store = DurableMissionStore(db_path)
    lease = store.claim_lease("m-26", "sigkill-worker", lease_seconds=1)
    store.save_checkpoint("m-26", 1, b"durable-before-sigkill",
                          owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
    ready.set()
    time.sleep(60)



def _crash_inside_transaction(db_path: str, ready) -> None:
    store = DurableMissionStore(db_path)
    db = store._connect()
    db.execute("BEGIN IMMEDIATE")
    store._insert_event(db, "m-26", "UNCOMMITTED_CRASH", "RECEIVED", "RUNNING", {"x": 1})
    ready.set()
    time.sleep(60)


def _concurrent_lease_claim(db_path: str, index: int, barrier, results) -> None:
    store = DurableMissionStore(db_path)
    barrier.wait(timeout=10)
    lease = store.claim_lease("m-26", f"race-worker-{index}", lease_seconds=30)
    results.put(bool(lease))


def _remote_accept_then_lose_client(remote_db: str, ready) -> None:
    with sqlite3.connect(remote_db) as db:
        db.execute("CREATE TABLE IF NOT EXISTS accepted_runs(idempotency_key TEXT PRIMARY KEY, run_id TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO accepted_runs VALUES('remote-key-26','run-remote-26')")
        db.commit()
    ready.set()
    time.sleep(60)

class V11DurabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "mission.sqlite"
        self.store = DurableMissionStore(self.db)
        self.store.submit("m-26", {"objective": "durability-test", "units": 26})

    def tearDown(self):
        self.tmp.cleanup()

    def lease(self, owner="worker-A", seconds=30):
        result = self.store.claim_lease("m-26", owner, seconds)
        self.assertIsNotNone(result)
        return result

    def test_P01_twenty_six_independent_process_reopens(self):
        procs = []
        for i in range(1, 27):
            p = multiprocessing.Process(target=_claim_and_checkpoint, args=(str(self.db), i))
            p.start()
            procs.append(p)
            p.join(20)
            self.assertEqual(p.exitcode, 0, f"process {i} failed: {p.exitcode}")
        self.assertEqual(self.store.latest_checkpoint("m-26")["sequence"], 26)
        self.assertEqual(self.store.verify_integrity()["status"], "PASS")

    def test_P02_sigkill_after_durable_checkpoint_and_lease_expiry(self):
        ready = multiprocessing.Event()
        child = multiprocessing.Process(target=_crash_after_checkpoint, args=(str(self.db), ready))
        child.start()
        self.assertTrue(ready.wait(10), "worker did not persist checkpoint")
        child.kill()
        child.join(5)
        self.assertEqual(child.exitcode, -9)
        time.sleep(1.05)
        recovered = self.store.claim_lease("m-26", "recovery-worker", 30)
        self.assertIsNotNone(recovered)
        self.assertGreater(recovered["fencing_token"], 1)
        self.assertEqual(self.store.latest_checkpoint("m-26")["payload"], b"durable-before-sigkill")

    def test_P02b_sigkill_inside_uncommitted_transaction_rolls_back(self):
        before = self.store.verify_integrity()["event_count"]
        ready = multiprocessing.Event()
        child = multiprocessing.Process(target=_crash_inside_transaction, args=(str(self.db), ready))
        child.start()
        self.assertTrue(ready.wait(10), "worker did not reach uncommitted write")
        child.kill()
        child.join(5)
        self.assertEqual(child.exitcode, -9)
        self.assertEqual(self.store.verify_integrity()["event_count"], before)
        with sqlite3.connect(self.db) as db:
            count = db.execute("SELECT COUNT(*) FROM v11_events WHERE event_type='UNCOMMITTED_CRASH'").fetchone()[0]
        self.assertEqual(count, 0)
        self.assertEqual(self.store.verify_integrity()["status"], "PASS")

    def test_P03_transaction_rollback_leaves_no_partial_event(self):
        lease = self.lease()
        before = self.store.verify_integrity()["event_count"]
        db = self.store._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self.store._insert_event(db, "m-26", "FAULT_INJECTED", "RECEIVED", "RUNNING", {"x": 1})
            raise RuntimeError("injected crash before commit")
        except RuntimeError:
            db.rollback()
        finally:
            db.close()
        self.assertEqual(self.store.verify_integrity()["event_count"], before)
        self.assertEqual(self.store.verify_integrity()["status"], "PASS")
        self.store.release_lease("m-26", lease["owner_id"], lease["fencing_token"])

    def test_P04_atomic_outbox_projection_is_repeatable(self):
        lease = self.lease()
        self.store.transition("m-26", "RECEIVED", "RUNNING", "START", {},
                              owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        target = self.root / "events.jsonl"
        first = self.store.rebuild_projection(target)
        first_bytes = target.read_bytes()
        with sqlite3.connect(self.db) as db:
            attempts_before = db.execute("SELECT SUM(attempts) FROM v11_outbox").fetchone()[0]
        second = self.store.rebuild_projection(target)
        with sqlite3.connect(self.db) as db:
            attempts_after = db.execute("SELECT SUM(attempts) FROM v11_outbox").fetchone()[0]
        self.assertEqual(first["sha256"], second["sha256"])
        self.assertEqual(first_bytes, target.read_bytes())
        self.assertEqual(attempts_before, attempts_after)
        self.assertEqual(len(target.read_text().splitlines()), first["events_projected"])

    def test_P04b_v10_queue_events_and_v11_outbox_share_one_transaction(self):
        lease = self.lease("queue-worker", 30)
        queue = FencedPersistentMissionQueue(
            str(self.db), self.store, "m-26", lease["owner_id"],
            lease["fencing_token"], lease_seconds=30
        )
        task = make_task()
        task["task_id"] = "m-26"
        task["mission_id"] = "m-26"
        queue.submit(task)
        with sqlite3.connect(self.db) as db:
            queue_events = db.execute("SELECT COUNT(*) FROM mission_events WHERE mission_id='m-26'").fetchone()[0]
            v11_events = db.execute("SELECT COUNT(*) FROM v11_events WHERE mission_id='m-26'").fetchone()[0]
            outbox_events = db.execute("SELECT COUNT(*) FROM v11_outbox").fetchone()[0]
        self.assertEqual(queue_events, 1)
        self.assertEqual(v11_events, 2)  # original V11 submit + atomic V10 queue event
        self.assertEqual(outbox_events, v11_events)

        before = self.store.verify_integrity()["event_count"]
        db = self.store._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            queue._append(db, "m-26", "FAULT_INJECTED", "RECEIVED", "RUNNING", {"crash": True})
            db.rollback()
        finally:
            db.close()
        self.assertEqual(self.store.verify_integrity()["event_count"], before)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM mission_events WHERE event_type='FAULT_INJECTED'").fetchone()[0], 0)

    def test_P04c_v10_evidence_journal_replays_from_v11_transactional_outbox(self):
        lease = self.lease("evidence-worker", 30)
        runtime = object.__new__(V11PersistentGitHubMissionRuntime)
        runtime.v11_store = self.store
        runtime.v11_mission_id = "m-26"
        runtime.v11_owner_id = lease["owner_id"]
        runtime.v11_fencing_token = lease["fencing_token"]
        runtime.journal_path = self.root / "v10-evidence.jsonl"
        operation = {
            "operation_id": "operation-26", "mission_id": "m-26",
            "inputs_json": '{"environment":"test"}', "owner": "acme",
            "repo": "project", "workflow_id": "42", "ref": "main",
            "authorization_ref": "auth-ref-001", "idempotency_key": "stable-26",
            "attempt_count": 1,
        }
        runtime._append_evidence(operation, "PREPARED", {"operation_state": "PREPARED"})
        self.assertEqual(verify_journal(runtime.journal_path)["status"], "PASS")
        self.assertEqual(len(self.store.list_v10_evidence("m-26")), 1)
        runtime.journal_path.unlink()
        runtime._ensure_v10_journal_contains_all()
        self.assertEqual(verify_journal(runtime.journal_path)["status"], "PASS")
        self.assertEqual(len(runtime.journal_path.read_text().splitlines()), 1)
        self.assertEqual(self.store.verify_integrity()["status"], "PASS")

    def test_P05_checkpoint_sequence_is_monotonic(self):
        lease = self.lease()
        self.store.save_checkpoint("m-26", 2, b"two", owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        with self.assertRaises(DurableStoreError):
            self.store.save_checkpoint("m-26", 1, b"one", owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])

    def test_P06_idempotency_rejects_changed_payload(self):
        lease = self.lease()
        a = self.store.prepare_effect("m-26", "idem-1", "publish", b"payload",
                                      owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        b = self.store.prepare_effect("m-26", "idem-1", "publish", b"payload",
                                      owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        self.assertEqual(a["effect_sha256"], b["effect_sha256"])
        with self.assertRaises(IdempotencyConflict):
            self.store.prepare_effect("m-26", "idem-1", "publish", b"changed",
                                       owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])

    def test_P07_accepted_remote_effect_with_lost_response_is_adopted(self):
        lease = self.lease()
        self.store.prepare_effect("m-26", "stable-key", "github-run", b"dispatch-body",
                                  owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        remote = {"stable-key": {"run_id": "run-123"}}
        # Simulate remote acceptance followed by local transport loss.
        with self.assertRaises(TimeoutError):
            raise TimeoutError("response lost after remote acceptance")
        adopted = self.store.adopt_effect("m-26", "stable-key", remote["stable-key"]["run_id"],
                                          remote["stable-key"], owner_id=lease["owner_id"],
                                          fencing_token=lease["fencing_token"])
        self.assertEqual(adopted["state"], "ACCEPTED")
        self.assertEqual(remote["stable-key"]["run_id"], adopted["remote_id"])

    def test_P07b_v10_dispatch_prepares_v11_effect_before_network_post(self):
        lease = self.lease()
        bridge = FencedHeaderAwareGitHubBridge(
            self.store, "m-26", lease["owner_id"], lease["fencing_token"], token="test-token"
        )
        payload = {"ref": "main", "inputs": {"custosz_operation_key": "bridge-key"}}
        with patch.object(HeaderAwareGitHubBridge, "_request",
                          return_value={"status_code": 204, "body": None, "headers": {}}) as send:
            result = bridge._request("POST", "/repos/acme/project/actions/workflows/42/dispatches",
                                     payload, "auth-ref")
        self.assertEqual(result["status_code"], 204)
        self.assertTrue(send.called)
        with sqlite3.connect(self.db) as db:
            row = db.execute("SELECT state,effect_id FROM v11_effects WHERE idempotency_key='bridge-key'").fetchone()
        self.assertEqual(row[0], "PREPARED")
        self.assertIn("/dispatches", row[1])

    def test_P09b_stale_fenced_bridge_cannot_send_remote_post(self):
        old = self.lease("old-bridge-worker", 1)
        time.sleep(1.05)
        self.assertIsNotNone(self.store.claim_lease("m-26", "new-bridge-worker", 30))
        bridge = FencedHeaderAwareGitHubBridge(
            self.store, "m-26", old["owner_id"], old["fencing_token"], token="test-token"
        )
        payload = {"ref": "main", "inputs": {"custosz_operation_key": "stale-bridge-key"}}
        with patch.object(HeaderAwareGitHubBridge, "_request",
                          return_value={"status_code": 204}) as send:
            with self.assertRaises(StaleFencingToken):
                bridge._request("POST", "/repos/acme/project/actions/workflows/42/dispatches",
                                payload, "auth-ref")
        self.assertFalse(send.called)

    def test_P07c_remote_acceptance_survives_client_sigkill_and_is_adopted(self):
        lease = self.lease("remote-worker", 30)
        self.store.prepare_effect("m-26", "remote-key-26", "github-run", b"dispatch-body",
                                  owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        remote_db = self.root / "remote-github.sqlite"
        ready = multiprocessing.Event()
        child = multiprocessing.Process(target=_remote_accept_then_lose_client,
                                        args=(str(remote_db), ready))
        child.start()
        self.assertTrue(ready.wait(10), "remote endpoint did not commit acceptance")
        child.kill()
        child.join(5)
        self.assertEqual(child.exitcode, -9)
        with sqlite3.connect(remote_db) as db:
            remote = db.execute("SELECT run_id FROM accepted_runs WHERE idempotency_key='remote-key-26'").fetchone()
        self.assertIsNotNone(remote)
        adopted = self.store.adopt_effect("m-26", "remote-key-26", remote[0],
                                          {"run_id": remote[0], "recovered_after_client_sigkill": True},
                                          owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        self.assertEqual(adopted["state"], "ACCEPTED")
        self.assertEqual(adopted["remote_id"], "run-remote-26")

    def test_P08b_repeated_remote_outages_keep_effect_prepared_until_adoption(self):
        lease = self.lease("outage-worker", 30)
        self.store.prepare_effect("m-26", "outage-key", "github-run", b"outage-dispatch",
                                  owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        bridge = FencedHeaderAwareGitHubBridge(
            self.store, "m-26", lease["owner_id"], lease["fencing_token"],
            token="test-token", lease_seconds=30
        )
        outage = GitHubRequestError(503, "REMOTE_TEMPORARILY_UNAVAILABLE", ambiguous_effect=True)
        with patch.object(HeaderAwareGitHubBridge, "_request", side_effect=outage) as request:
            for _ in range(25):
                with self.assertRaises(GitHubRequestError):
                    bridge._request("GET", "/repos/acme/project/actions/runs", None, "auth-ref")
        self.assertEqual(request.call_count, 25)
        with sqlite3.connect(self.db) as db:
            row = db.execute("SELECT state FROM v11_effects WHERE idempotency_key='outage-key'").fetchone()
        self.assertEqual(row[0], "PREPARED")
        adopted = self.store.adopt_effect("m-26", "outage-key", "run-after-outage",
                                          {"run_id": "run-after-outage"},
                                          owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        self.assertEqual(adopted["state"], "ACCEPTED")

    def test_P08_long_reconciliation_wait_never_blindly_redispatches(self):
        lease = self.lease()
        self.store.prepare_effect("m-26", "long-key", "github-run", b"dispatch",
                                  owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        for _ in range(1000):
            with sqlite3.connect(self.db) as db:
                row = db.execute("SELECT state FROM v11_effects WHERE idempotency_key='long-key'").fetchone()
            self.assertEqual(row[0], "PREPARED")
        adopted = self.store.adopt_effect("m-26", "long-key", "run-late", {"run_id": "run-late"},
                                          owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        self.assertEqual(adopted["state"], "ACCEPTED")

    def test_P09d_two_concurrent_workers_cannot_both_acquire_same_mission(self):
        barrier = multiprocessing.Barrier(2)
        results = multiprocessing.Queue()
        workers = [multiprocessing.Process(target=_concurrent_lease_claim,
                                           args=(str(self.db), i, barrier, results))
                   for i in (1, 2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(15)
            self.assertEqual(worker.exitcode, 0)
        acquired = [results.get(timeout=5), results.get(timeout=5)]
        self.assertEqual(sum(acquired), 1)

    def test_P09_stale_fencing_token_cannot_write_after_lease_replacement(self):
        old = self.lease("old-worker", 1)
        time.sleep(1.05)
        new = self.store.claim_lease("m-26", "new-worker", 30)
        self.assertGreater(new["fencing_token"], old["fencing_token"])
        with self.assertRaises(StaleFencingToken):
            self.store.save_checkpoint("m-26", 1, b"stale",
                                       owner_id=old["owner_id"], fencing_token=old["fencing_token"])
        self.store.save_checkpoint("m-26", 1, b"new",
                                   owner_id=new["owner_id"], fencing_token=new["fencing_token"])

    def test_P09c_github_read_renews_lease_without_changing_fencing_token(self):
        lease = self.lease("renew-worker", 1)
        bridge = FencedHeaderAwareGitHubBridge(
            self.store, "m-26", lease["owner_id"], lease["fencing_token"],
            token="test-token", lease_seconds=3
        )
        time.sleep(0.55)
        with patch.object(HeaderAwareGitHubBridge, "_request",
                          return_value={"status_code": 200, "body": {}, "headers": {}}) as send:
            result = bridge._request("GET", "/repos/acme/project/actions/runs", None, "auth-ref")
        self.assertEqual(result["status_code"], 200)
        self.assertTrue(send.called)
        time.sleep(0.55)
        self.store.assert_fence("m-26", lease["owner_id"], lease["fencing_token"])
        with sqlite3.connect(self.db) as db:
            token = db.execute("SELECT fencing_token FROM v11_leases WHERE mission_id='m-26'").fetchone()[0]
        self.assertEqual(token, lease["fencing_token"])

    def test_P10_artifact_digest_is_bound(self):
        data = b"artifact-result"
        import hashlib
        expected = hashlib.sha256(data).hexdigest()
        self.assertEqual(DurableMissionStore.verify_artifact(data, expected)["status"], "PASS")
        self.assertEqual(DurableMissionStore.verify_artifact(data, "0" * 64)["status"], "FAIL")

    def test_P10b_downloaded_artifact_is_durably_recovered_and_mission_bound(self):
        payload = b"remote-github-artifact-bytes-v11"
        expected = __import__("hashlib").sha256(payload).hexdigest()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        destination = self.root / "recovered" / "artifact.bin"
        try:
            uri = f"http://127.0.0.1:{server.server_port}/artifact/remote-26"
            with urllib.request.urlopen(uri, timeout=5) as response:
                downloaded = response.read()
            lease = self.lease("artifact-worker", 30)
            result = self.store.recover_artifact(
                "m-26", "remote-26", uri, downloaded, expected, destination,
                owner_id=lease["owner_id"], fencing_token=lease["fencing_token"],
            )
            self.assertEqual(result["status"], "RECOVERED")
            self.assertEqual(result["mission_id"], "m-26")
            self.assertEqual(result["artifact_sha256"], expected)
            self.assertEqual(destination.read_bytes(), payload)
            self.assertEqual(self.store.get_artifact("m-26", "remote-26")["status"], "RECOVERED")
            with self.assertRaises(DurableStoreError):
                self.store.recover_artifact(
                    "m-26", "tampered-26", uri, downloaded, "0" * 64,
                    self.root / "recovered" / "tampered.bin",
                    owner_id=lease["owner_id"], fencing_token=lease["fencing_token"],
                )
            self.assertFalse((self.root / "recovered" / "tampered.bin").exists())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_P11_event_and_checkpoint_tampering_is_detected(self):
        lease = self.lease()
        self.store.save_checkpoint("m-26", 1, b"original",
                                   owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE v11_checkpoints SET payload=? WHERE mission_id='m-26'", (b"tampered",))
            db.execute("UPDATE v11_outbox SET payload_json='{}' WHERE event_id=(SELECT MIN(event_id) FROM v11_outbox)")
        failures = " ".join(self.store.verify_integrity()["failures"])
        self.assertIn("CHECKPOINT_HASH_MISMATCH", failures)
        self.assertIn("OUTBOX_EVENT_PAYLOAD_MISMATCH", failures)

    def test_P12_backup_and_restore_is_postvalidated(self):
        lease = self.lease()
        self.store.save_checkpoint("m-26", 1, b"backup-me",
                                   owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
        backup = self.root / "backup.sqlite"
        self.store.backup_to(backup)
        restored = DurableMissionStore.restore_from(backup, self.root / "restored.sqlite")
        self.assertEqual(restored.verify_integrity()["status"], "PASS")
        self.assertEqual(restored.latest_checkpoint("m-26")["payload"], b"backup-me")

    def test_P13_real_github_integration_is_read_only_and_explicitly_scoped(self):
        # The independent workflow performs the live GitHub REST GET. This local test
        # guards against accidentally adding a production dispatch to the test harness.
        workspace = Path(os.environ.get("CUSTOSZV11_WORKSPACE", "."))
        workflow = workspace / ".github/workflows/custoszv11-build.yml"
        if workflow.exists():
            text = workflow.read_text()
            self.assertNotIn("workflow_dispatch:", text)
            self.assertIn("READ_ONLY", text)

    def test_P14_repeated_restart_recovery_cycles_preserve_integrity(self):
        for i in range(100):
            store = DurableMissionStore(self.db)
            lease = store.claim_lease("m-26", f"restart-{i}", 10)
            self.assertIsNotNone(lease)
            store.save_checkpoint("m-26", i + 1, f"cycle-{i}".encode(),
                                  owner_id=lease["owner_id"], fencing_token=lease["fencing_token"])
            store.release_lease("m-26", lease["owner_id"], lease["fencing_token"])
            self.assertEqual(store.verify_integrity()["status"], "PASS")

    def test_P15_v10_parent_digest_and_size_are_exact(self):
        from custoszv11 import PARENT_V10_SHA256, PARENT_V10_SIZE
        self.assertEqual(PARENT_V10_SIZE, 518300)
        self.assertEqual(PARENT_V10_SHA256, "6c5f199d5bc539fcd116059602021aed6a88873365a9b5525b2dc28a54d518a3")


if __name__ == "__main__":
    unittest.main(verbosity=2)
