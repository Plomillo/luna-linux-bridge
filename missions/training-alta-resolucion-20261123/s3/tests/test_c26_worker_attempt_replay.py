import sqlite3
from pathlib import Path
import sys
S3 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(S3 / "runtime" / "custoszv12"))
sys.path.insert(0, "/opt/custosz/CUSTOSZV12.pyz")
import c06_c26_campaign_worker as worker

class FakeStore:
    def __init__(self, rows):
        self.db=sqlite3.connect(":memory:"); self.db.row_factory=sqlite3.Row
        self.db.execute("""CREATE TABLE v12_attempts(attempt_id TEXT,campaign_id TEXT,condition_id TEXT,case_id TEXT,attempt_no INTEGER,state TEXT,result_sha256 TEXT,oracle_sha256 TEXT,supersedes_attempt_id TEXT)""")
        self.db.executemany("INSERT INTO v12_attempts VALUES(?,?,?,?,?,?,?,?,?)",rows); self.db.commit()
    def _connect(self): return self.db

class FakeAttempts:
    def __init__(self,store): self.store=store; self.created=[]
    def mark_running(self,aid):
        self.store.db.execute("UPDATE v12_attempts SET state='RUNNING' WHERE attempt_id=?",(aid,)); self.store.db.commit()
    def record_result(self,aid,state,result_sha256,oracle_sha256=None):
        self.store.db.execute("UPDATE v12_attempts SET state=?,result_sha256=?,oracle_sha256=? WHERE attempt_id=?",(state,result_sha256,oracle_sha256,aid)); self.store.db.commit()
    def create(self,cid,case_id,attempt_no,executor_id,input_sha256,*,execution_kind=None,repetition_index=None,supersedes_attempt_id=None):
        aid="attempt-"+str(attempt_no)
        self.store.db.execute("INSERT INTO v12_attempts VALUES(?,?,?,?,?,?,?,?,?)",(aid,worker.CAMPAIGN,cid,case_id,attempt_no,"CREATED",None,None,supersedes_attempt_id))
        self.store.db.commit(); self.created.append((aid,attempt_no,supersedes_attempt_id,input_sha256,execution_kind)); return aid

def seed_rows(result_sha="old-result",oracle_sha="old-oracle"):
    case="C26_INSTALLER_REPAIR_740da36a"
    return [("attempt-4",worker.CAMPAIGN,"C26",case,4,"BLOCKED","blocked-result",None,"attempt-3"),
            ("attempt-5",worker.CAMPAIGN,"C26",case,5,"PASS",result_sha,oracle_sha,"attempt-4")]

def test_prior_pass_attempt_five_causes_monotonic_attempt_six_not_duplicate_five():
    store=FakeStore(seed_rows()); attempts=FakeAttempts(store)
    result=worker.ensure_c26_repair_rerun_attempt(store,attempts,"new-report","new-receipt")
    assert result=="attempt-6"
    assert attempts.created==[("attempt-6",6,"attempt-5","new-report","REPAIR_RERUN")]
    row=store.db.execute("SELECT state,result_sha256,oracle_sha256 FROM v12_attempts WHERE attempt_id='attempt-6'").fetchone()
    assert tuple(row)==("PASS","new-report","new-receipt")

def test_exact_matching_pass_receipt_is_reused_idempotently():
    store=FakeStore(seed_rows("same-report","same-receipt")); attempts=FakeAttempts(store)
    result=worker.ensure_c26_repair_rerun_attempt(store,attempts,"same-report","same-receipt")
    assert result=="attempt-5"; assert attempts.created==[]


def test_failure_closure_attempt_is_a_standard_root_attempt():
    store=FakeStore([]); attempts=FakeAttempts(store); failure_id="11111111-1111-4111-8111-111111111111"
    result=worker.ensure_c26_failure_closure_attempt(store,attempts,failure_id,"report-sha","receipt-sha")
    assert result=="attempt-1" and attempts.created==[("attempt-1",1,None,"report-sha","STANDARD")]
    row=store.db.execute("SELECT state,result_sha256,oracle_sha256 FROM v12_attempts WHERE attempt_id='attempt-1'").fetchone()
    assert tuple(row)==("PASS","report-sha","receipt-sha")

def test_exact_matching_failure_closure_attempt_is_reused():
    failure_id="22222222-2222-4222-8222-222222222222"; case="C26_FAILURE_REPAIR_"+failure_id.replace("-","")
    store=FakeStore([("attempt-1",worker.CAMPAIGN,"C26",case,1,"PASS","same-report","same-receipt",None)]); attempts=FakeAttempts(store)
    result=worker.ensure_c26_failure_closure_attempt(store,attempts,failure_id,"same-report","same-receipt")
    assert result=="attempt-1" and attempts.created==[]

def test_unresolved_failure_closure_attempt_fails_closed():
    failure_id="33333333-3333-4333-8333-333333333333"; case="C26_FAILURE_REPAIR_"+failure_id.replace("-","")
    store=FakeStore([("attempt-1",worker.CAMPAIGN,"C26",case,1,"RUNNING",None,None,None)]); attempts=FakeAttempts(store)
    try: worker.ensure_c26_failure_closure_attempt(store,attempts,failure_id,"report-sha","receipt-sha")
    except RuntimeError as exc: assert "C26_FAILURE_CLOSURE_ATTEMPT_UNRESOLVED" in str(exc)
    else: raise AssertionError("UNRESOLVED_CLOSURE_ATTEMPT_WAS_SILENTLY_REPLACED")
