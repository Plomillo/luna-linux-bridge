"""Capability-level characterization of the exact certified V10 parent."""
from __future__ import annotations
import inspect, json
from pathlib import Path
from custoszv10.crfu.github_lifecycle import PersistentGitHubMissionRuntime

source = inspect.getsource(PersistentGitHubMissionRuntime)
tests = Path(__file__).with_name("test_custoszv10.py").read_text(encoding="utf-8")
def has(text): return text in source
checks = {
 "P01_26_process_sqlite_reopen": {"status":"PARTIAL_BASELINE_EVIDENCE","reason":"SQLite WAL/FULL persistence exists; the 26-process campaign is separately exercised on V11."},
 "P02_sigkill_recovery": {"status":"NOT_PROVEN","reason":"No exact SIGKILL recovery test in V10's certified 16-test suite."},
 "P03_sqlite_transaction_recovery": {"status":"PARTIAL","reason":"BEGIN IMMEDIATE transactions exist; external journal writes are outside the same transaction."},
 "P04_transactional_outbox": {"status":"GAP_CONFIRMED","reason":"No transactional outbox exists.","capability":not has("CREATE TABLE IF NOT EXISTS v10_outbox") and not has("CREATE TABLE IF NOT EXISTS outbox")},
 "P05_checkpoint_integrity": {"status":"PASS_EXISTING_CAPABILITY","reason":"V10 stores and validates checkpoint bytes and restoration metadata.","capability":has("github_checkpoints") and has("_validate_checkpoint")},
 "P06_idempotency": {"status":"PASS_EXISTING_CAPABILITY","reason":"Stable idempotency key and unique operation identity exist.","capability":has("idempotency_key") and has("UNIQUE")},
 "P07_accepted_lost_response": {"status":"PASS_EXISTING_TEST","reason":"V10 integration test 02 covers accepted-but-lost response adoption.","capability":"test_02_lost_response_after_remote_acceptance_reconciles_without_redispatch" in tests},
 "P08_unbounded_reconciliation": {"status":"GAP_CONFIRMED","reason":"V10 has a bounded reconciliation window then MANUAL_RECONCILIATION_REQUIRED.","capability":has("max_reconciliation_seconds")},
 "P09_fencing_leases": {"status":"GAP_CONFIRMED","reason":"No lease owner, fencing token or stale-writer rejection in V10.","capability":not has("CREATE TABLE IF NOT EXISTS worker_leases") and not has("fencing_token INTEGER")},
 "P10_artifact_digest_recovery": {"status":"NOT_PROVEN","reason":"V10 lifecycle does not expose a verified remote artifact recovery contract."},
 "P11_tamper_detection": {"status":"PASS_EXISTING_CAPABILITY","reason":"V10 validates checkpoint restoration and hash-chained evidence journals.","capability":has("_validate_checkpoint") and has("verify_journal")},
 "P12_backup_restore": {"status":"GAP_CONFIRMED","reason":"V10 exposes no database backup/restore post-validation API.","capability":not has("def backup_to(") and not has("def restore_from(")},
 "P13_real_github_integration": {"status":"PASS_READ_ONLY_ONLY","reason":"V10 G23 performs a live read-only GitHub REST smoke test; no production dispatch."},
 "P14_repeated_restart_resilience": {"status":"NOT_PROVEN","reason":"V10's certified suite does not run a prolonged multi-restart campaign."},
 "P15_v10_parent_regression": {"status":"PASS_PARENT_IDENTITY","reason":"V11 builder pins V10 SHA-256 and byte-compares preserved V10 archive members."}
}
for key, value in checks.items():
    if "capability" in value and isinstance(value["capability"], bool):
        if key in {"P04_transactional_outbox","P09_fencing_leases","P12_backup_restore"}:
            assert value["capability"] is False, key
        elif key in {"P05_checkpoint_integrity","P06_idempotency","P07_accepted_lost_response","P11_tamper_detection"}:
            assert value["capability"] is True, key
report={"schema":"CUSTOSZV10_BASELINE_CHARACTERIZATION/1.0",
        "artifact_sha256":"6c5f199d5bc539fcd116059602021aed6a88873365a9b5525b2dc28a54d518a3",
        "artifact_size_bytes":518300,"checks":checks,
        "note":"Characterization is not a V10 recertification and does not transfer V10 certification to V11."}
print(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2))
