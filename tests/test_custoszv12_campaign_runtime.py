from __future__ import annotations
import hashlib
import re
import tempfile
import unittest
from pathlib import Path

from custoszv11.crfu.durable_store import DurableMissionStore, DurableStoreError, canonical
from custoszv12 import (
    AcceptanceGate, AttemptRegistry, BoundedMissionScheduler, CampaignController,
    CheckpointSchema, ConditionRegistry, FailureRegistry, IndependentValidationAdapter,
    RecoverySupervisor, StartupService,
)

def h(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()

def contract_fixture() -> str:
    return "\n".join(
        f"## C{i:02d} — Condición {i:02d}\n\nObjetivo verificable.\n\n**Aceptación:** evidencia íntegra y validación independiente PASS.\n\n**Checkpoint obligatorio:** CP-C{i:02d}.\n"
        for i in range(1,27)
    )

class CampaignRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=DurableMissionStore(Path(self.tmp.name)/"custosz.db")
        self.contract=contract_fixture()
        root=Path(__file__).resolve().parents[1]
        self.program=(root/"custoszv12/contracts/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt").read_text(encoding="utf-8")
        self.program_sha256=h(self.program.encode("utf-8"))
        self.registry=ConditionRegistry.from_contract(self.contract,h(self.contract.encode()),
            training_program_text=self.program,training_program_sha256=self.program_sha256)
        for i in range(1,27):
            self.registry.bind_adapter(f"C{i:02d}","agent","independent")
        self.c=CampaignController.bootstrap(
            self.store,"campaign-test","mission-test","worker-test",self.registry,
            program_sha256=self.program_sha256,lease_seconds=3600
        )
    def tearDown(self):
        self.tmp.cleanup()

    def receipt(self,cid,executor="agent",validator="independent"):
        item=self.registry.get(cid)
        receipt={
            "validator_id":validator,"executor_id":executor,"verdict":"PASS",
            "acceptance_sha256":item.acceptance_sha256,
            "contract_section_sha256":item.section_sha256,
            "evidence_sha256":h(("evidence-"+cid).encode()),
            "independent_validation":True,"criteria_coverage_complete":True,
            "criteria_results":[{"criterion_id":"CONTRACT_ACCEPTANCE:"+item.acceptance_sha256,"verdict":"PASS"}],
            "signature":"fixture-signature",
        }
        receipt["receipt_sha256"]=h(canonical({k:v for k,v in receipt.items() if k!="signature"}).encode("utf-8"))
        return receipt

    def save_checkpoint(self,cid):
        payload={
          "schema_version":"1.1","campaign_id":"campaign-test","condition_id":cid,
          "task_id":"task-"+cid,"attempt_id":None,"plan_id":"plan-"+cid,"plan_version":"1",
          "commit_sha":"a"*40,"branch":"feature/test","source_hashes":{"contract":h(b"contract")},
          "execution_state":"IN_PROGRESS","last_result":None,"remote_operation":None,
          "workflow_run_id":None,"artifacts":[],"evidence":[{"sha256":h(("evidence-"+cid).encode())}],
          "next_operation":"validate-condition"
        }
        return self.c.checkpoint(cid,1,payload)

    def record_c05_result(self,attempts,aid,state,result_sha256,oracle_sha256):
        with self.store._connect() as db:
            row=db.execute("SELECT case_id,case_manifest_sha256 FROM v12_attempts WHERE attempt_id=?",(aid,)).fetchone()
        case=self.registry.training_by_id[row["case_id"]]
        fixture_sha=h(case.fixture_id.encode())
        log_sha=h(("log-"+aid).encode())
        manifest={
          "schema":"custoszv12.c05.result-manifest.v1","run_id":"test-run-"+aid,
          "case_manifest_sha256":row["case_manifest_sha256"],"fixture_id":case.fixture_id,"fixture_sha256":fixture_sha,
          "environment":{"name":"unit-test","sha256":h(b"environment")},
          "action":case.source_operation,"logs":[{"uri":"logs/"+aid+".txt","sha256":log_sha}],
          "exit_code":0 if state=="PASS" else 1,"metrics":{"duration_ms":1},
          "evidence":[{"kind":"fixture","uri":"fixtures/"+case.fixture_id,"sha256":fixture_sha},
                      {"kind":"logs","uri":"logs/"+aid+".txt","sha256":log_sha},
                      {"kind":"oracle","uri":"oracle/"+aid+".json","sha256":oracle_sha256}],
          "result_sha256":result_sha256,"oracle_result":{"verdict":state,"sha256":oracle_sha256}
        }
        return attempts.record_result(aid,state,result_sha256,oracle_sha256,result_manifest=manifest)

    def test_exact_contract_and_training_program_sources(self):
        root=Path(__file__).resolve().parents[1]
        contract=(root/"custoszv12/contracts/PROTODEFINITIVO.txt").read_text(encoding="utf-8")
        registry=ConditionRegistry.from_contract(contract,h(contract.encode("utf-8")))
        self.assertEqual(len(registry.items),26)
        program=(root/"custoszv12/contracts/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt").read_text(encoding="utf-8")
        ids=set(re.findall(r"MGL5-INF-\d{4}",program))
        expected={f"MGL5-INF-{i:04d}" for i in range(1,1001)}
        self.assertEqual(ids,expected)

    def test_c05_attempt_requires_contractual_repetition_identity(self):
        attempts=AttemptRegistry(self.c)
        with self.assertRaises(ValueError):
            attempts.create("C05","MGL5-INF-0001",1,"agent",h(b"input"),
                            execution_kind="NORMAL_REPETITION",repetition_index=None)
        with self.assertRaises(ValueError):
            attempts.create("C05","MGL5-INF-0001",1,"agent",h(b"input"),
                            execution_kind="NORMAL_REPETITION",repetition_index=2)

    def test_campaign_bootstrap_requires_all_26_executor_validator_bindings(self):
        registry=ConditionRegistry.from_contract(self.contract,h(self.contract.encode()))
        with self.assertRaises(DurableStoreError):
            CampaignController.bootstrap(self.store,"campaign-unbound","mission-unbound","worker",registry,
                program_sha256=h(b"program"),lease_seconds=3600)
        with self.assertRaises(ValueError):
            self.registry.bind_adapter("C01","replacement-executor","independent")

    def test_registry_is_exactly_26_and_ordered(self):
        self.assertEqual(len(self.registry.items),26)
        self.assertEqual(self.registry.items[0].condition_id,"C01")
        self.assertEqual(self.registry.items[-1].condition_id,"C26")
        with self.assertRaises(ValueError):
            ConditionRegistry.from_contract("## C01 — only one",h(b"x"))
        with self.assertRaises(ValueError):
            ConditionRegistry.from_contract(self.contract,h(b"wrong-contract-hash"))

    def test_no_skip_and_counter_only_after_independent_acceptance(self):
        with self.assertRaises(DurableStoreError):
            self.c.begin_condition("C02")
        self.c.begin_condition("C01")
        with self.assertRaises(DurableStoreError):
            self.c._accept("C01",self.receipt("C01",validator="agent"))
        gate=AcceptanceGate(self.c,IndependentValidationAdapter(lambda r: True))
        with self.assertRaisesRegex(DurableStoreError,"CONDITION_CHECKPOINT_REQUIRED_BEFORE_PASS"):
            gate.accept("C01",self.receipt("C01"),executor_id="agent")
        self.save_checkpoint("C01")
        self.assertEqual(gate.accept("C01",self.receipt("C01"),executor_id="agent"),1)
        self.assertEqual(self.c.status()["counter"],1)
        self.c.begin_condition("C02")
        self.save_checkpoint("C02")
        self.assertEqual(gate.accept("C02",self.receipt("C02"),executor_id="agent"),2)

    def test_acceptance_rejects_unregistered_criterion_id(self):
        self.c.begin_condition("C01")
        self.save_checkpoint("C01")
        receipt=self.receipt("C01")
        receipt["criteria_results"]=[{"criterion_id":"criterion-1","verdict":"PASS"}]
        receipt.pop("receipt_sha256")
        receipt["receipt_sha256"]=h(canonical({k:v for k,v in receipt.items() if k!="signature"}).encode("utf-8"))
        with self.assertRaisesRegex(DurableStoreError,"ACCEPTANCE_CRITERIA_ID_SET_MISMATCH"):
            AcceptanceGate(self.c,IndependentValidationAdapter(lambda r: True)).accept("C01",receipt,executor_id="agent")

    def test_reopen_cascades_and_recalculates_counter(self):
        gate=AcceptanceGate(self.c,IndependentValidationAdapter(lambda r: True))
        self.c.begin_condition("C01"); self.save_checkpoint("C01"); gate.accept("C01",self.receipt("C01"),executor_id="agent")
        self.c.begin_condition("C02"); self.save_checkpoint("C02"); gate.accept("C02",self.receipt("C02"),executor_id="agent")
        self.assertEqual(self.c.reopen("C01","regression discovered"),0)
        self.assertEqual([x["state"] for x in self.c.status()["conditions"][:2]],["REOPENED","REOPENED"])

    def test_semantic_checkpoint_rejects_scope_mismatch(self):
        self.c.begin_condition("C01")
        payload={
          "schema_version":"1.1","campaign_id":"campaign-test","condition_id":"C01",
          "task_id":"task-1","attempt_id":None,"plan_id":"plan-1","plan_version":"1",
          "commit_sha":"a"*40,"branch":"feature/test","source_hashes":{"contract":h(b"contract")},
          "execution_state":"IN_PROGRESS","last_result":None,"remote_operation":None,
          "workflow_run_id":None,"artifacts":[],"evidence":[{"sha256":h(b"evidence")}],
          "next_operation":"execute-case"
        }
        encoded=CheckpointSchema.encode(payload)
        self.assertEqual(CheckpointSchema.decode(encoded)["condition_id"],"C01")
        self.assertEqual(self.c.checkpoint("C01",1,payload),h(encoded))
        self.assertEqual(self.store.latest_checkpoint(self.c.mission_id)["sha256"],h(encoded))
        bad=dict(payload); bad["condition_id"]="C02"
        with self.assertRaises(ValueError): self.c.checkpoint("C01",2,bad)

    def test_attempt_identity_and_immutable_result(self):
        self.c.begin_condition("C01")
        attempts=AttemptRegistry(self.c)
        aid=attempts.create("C01","MGL5-INF-0001",1,"agent",h(b"input"))
        attempts.mark_running(aid)
        attempts.record_result(aid,"FAIL",h(b"failed-result"))
        with self.assertRaises(DurableStoreError):
            attempts.record_result(aid,"PASS",h(b"changed-result"))

    def test_scheduler_requires_approval_caps_two_intensive_and_allows_normal(self):
        q=BoundedMissionScheduler(self.c)
        ids=[q.enqueue(f"plan-{i}",h(f"plan-{i}".encode())) for i in range(3)]
        normal=q.enqueue("normal-plan",h(b"normal-plan"),intensity="NORMAL")
        self.assertIsNone(q.claim_next())
        for i,tid in enumerate(ids): q.approve(tid,"user",h(f"plan-{i}".encode()))
        q.approve(normal,"user",h(b"normal-plan"))
        first=q.claim_next(); second=q.claim_next()
        self.assertEqual(first["slot"],1); self.assertEqual(second["slot"],2)
        normal_claim=q.claim_next()
        self.assertEqual(normal_claim["task_id"],normal)
        self.assertIsNone(normal_claim["slot"])
        self.assertEqual(q.snapshot()["active_intensive"],2)
        self.assertEqual(q.snapshot()["active_total"],3)
        q.finish(normal,"COMPLETED")
        q.finish(ids[0],"COMPLETED")
        self.assertEqual(q.claim_next()["task_id"],ids[2])

    def test_failure_and_repair_are_append_only(self):
        self.c.begin_condition("C01")
        attempts=AttemptRegistry(self.c)
        original=attempts.create("C01","case-1",1,"agent",h(b"original-input"))
        attempts.mark_running(original)
        attempts.record_result(original,"FAIL",h(b"original-failure"))
        f=FailureRegistry(self.c)
        fid=f.record("C01","TEST_FAILURE",h(b"failure"),attempt_id=original,root_cause="reproduced")
        rid=f.record_repair(fid,h(b"diff"),"a"*40,h(b"tests"),"independent")
        rerun=attempts.create("C01","case-1",2,"agent",h(b"rerun-input"),
                              execution_kind="REPAIR_RERUN",supersedes_attempt_id=original)
        attempts.mark_running(rerun)
        attempts.record_result(rerun,"PASS",h(b"rerun-result"))
        f.close(fid,rerun,self.receipt("C01"),"agent",IndependentValidationAdapter(lambda r:True))
        with self.store._connect() as db:
            closed=db.execute("SELECT state,closure_attempt_id,closure_validation_sha256 FROM v12_failures WHERE failure_id=?",(fid,)).fetchone()
        self.assertTrue(rid); self.assertEqual(closed["state"],"CLOSED")
        self.assertEqual(closed["closure_attempt_id"],rerun); self.assertIsNotNone(closed["closure_validation_sha256"])

    def test_c05_attempt_ledger_tracks_three_repetitions_controls_and_oracle(self):
        gate=AcceptanceGate(self.c,IndependentValidationAdapter(lambda r: True))
        for i in range(1,5):
            cid=f"C{i:02d}"
            self.c.begin_condition(cid)
            self.save_checkpoint(cid)
            gate.accept(cid,self.receipt(cid),executor_id="agent")
        self.c.begin_condition("C05")
        attempts=AttemptRegistry(self.c)
        roots={}
        for rep in (1,2,3):
            aid=attempts.create("C05","MGL5-INF-0001",rep,"agent",h(f"normal-{rep}".encode()),
                                execution_kind="NORMAL_REPETITION",repetition_index=rep)
            roots[rep]=aid
            attempts.mark_running(aid)
            self.record_c05_result(attempts,aid,"FAIL" if rep==1 else "PASS",h(f"result-{rep}".encode()),h(f"oracle-{rep}".encode()))
        for attempt_no,kind in ((4,"NEGATIVE_CONTROL"),(5,"BOUNDARY_CONTROL")):
            aid=attempts.create("C05","MGL5-INF-0001",attempt_no,"agent",h(kind.encode()),
                                execution_kind=kind)
            attempts.mark_running(aid)
            self.record_c05_result(attempts,aid,"PASS",h((kind+"-result").encode()),h((kind+"-oracle").encode()))
        rerun=attempts.create("C05","MGL5-INF-0001",6,"agent",h(b"repair-rerun"),
                              execution_kind="REPAIR_RERUN",supersedes_attempt_id=roots[1])
        attempts.mark_running(rerun)
        self.record_c05_result(attempts,rerun,"PASS",h(b"repair-result"),h(b"repair-oracle"))
        audit=attempts.audit_c05_population()
        self.assertEqual(audit["observed_case_count"],1)
        self.assertEqual(audit["incomplete_cases"],[])
        self.assertEqual(audit["repair_or_reexecution_count"],1)
        self.assertEqual(len(audit["missing_case_ids"]),999)
        self.assertFalse(audit["population_complete"])
        with self.assertRaises(DurableStoreError):
            AcceptanceGate(self.c,IndependentValidationAdapter(lambda r:True)).accept("C05",self.receipt("C05"),executor_id="agent")

    def test_c05_records_failures_but_c08_requires_all_final_pass(self):
        gate=AcceptanceGate(self.c,IndependentValidationAdapter(lambda r: True))
        for i in range(1,5):
            cid=f"C{i:02d}"
            self.c.begin_condition(cid)
            self.save_checkpoint(cid)
            gate.accept(cid,self.receipt(cid),executor_id="agent")
        self.c.begin_condition("C05")
        attempts=AttemptRegistry(self.c)
        normal={}
        for rep,state in ((1,"FAIL"),(2,"PASS"),(3,"PASS")):
            aid=attempts.create("C05","MGL5-INF-0001",rep,"agent",h(f"normal-{rep}".encode()),
                                execution_kind="NORMAL_REPETITION",repetition_index=rep)
            normal[rep]=aid
            attempts.mark_running(aid)
            self.record_c05_result(attempts,aid,state,h(f"result-{rep}".encode()),h(f"oracle-{rep}".encode()))
        for attempt_no,kind in ((4,"NEGATIVE_CONTROL"),(5,"BOUNDARY_CONTROL")):
            aid=attempts.create("C05","MGL5-INF-0001",attempt_no,"agent",h(kind.encode()),
                                execution_kind=kind)
            attempts.mark_running(aid)
            self.record_c05_result(attempts,aid,"PASS",h((kind+"-result").encode()),h((kind+"-oracle").encode()))
        before=attempts.audit_c05_population(expected_case_ids={"MGL5-INF-0001"})
        self.assertTrue(before["execution_complete"])
        self.assertFalse(before["all_cases_pass"])
        self.assertEqual(before["historical_failure_attempts"],1)
        self.assertFalse(attempts.audit_c08_closure(expected_case_ids={"MGL5-INF-0001"})["closure_complete"])
        rerun=attempts.create("C05","MGL5-INF-0001",6,"agent",h(b"repair-rerun"),
                              execution_kind="REPAIR_RERUN",supersedes_attempt_id=normal[1])
        attempts.mark_running(rerun)
        self.record_c05_result(attempts,rerun,"PASS",h(b"repair-result"),h(b"repair-oracle"))
        after=attempts.audit_c08_closure(expected_case_ids={"MGL5-INF-0001"})
        self.assertTrue(after["closure_complete"])
        self.assertTrue(after["all_cases_pass"])
        self.assertEqual(after["historical_failure_attempts"],1)

    def test_c05_population_audit_uses_exact_1000_ids(self):
        audit=AttemptRegistry(self.c).audit_c05_population()
        self.assertEqual(audit["expected_count"],1000)
        self.assertEqual(audit["observed_case_count"],0)
        self.assertEqual(len(audit["missing_case_ids"]),1000)
        self.assertFalse(audit["population_complete"])

    def test_prepared_remote_effect_is_held_when_reconciliation_is_ambiguous(self):
        self.store.prepare_effect(self.c.mission_id,"op-key-1","workflow_dispatch",b'{"inputs":{}}',
            owner_id=self.c.owner_id,fencing_token=self.c.fencing_token)
        q=BoundedMissionScheduler(self.c)
        report=RecoverySupervisor(self.store,q).inspect("campaign-test",remote_reconciler=lambda effect:"UNKNOWN")
        self.assertEqual(report["remote"][0]["action"],"HOLD")
        self.assertFalse(report["blind_redispatch"])

    def test_startup_resume_requires_live_v11_fencing_lease(self):
        self.c.begin_condition("C01")
        payload={
          "schema_version":"1.1","campaign_id":"campaign-test","condition_id":"C01",
          "task_id":"task-startup","attempt_id":None,"plan_id":"plan-startup","plan_version":"1",
          "commit_sha":"a"*40,"branch":"feature/test","source_hashes":{"contract":h(b"contract")},
          "execution_state":"IN_PROGRESS","last_result":None,"remote_operation":None,
          "workflow_run_id":None,"artifacts":[],"evidence":[{"sha256":h(b"evidence")}],
          "next_operation":"resume-condition"
        }
        self.c.checkpoint("C01",1,payload)
        service=StartupService(self.store)
        report=service.recover_on_startup("campaign-test",resume_handler=lambda inventory:{
            "status":"RESUMED","owner_id":self.c.owner_id,"fencing_token":self.c.fencing_token
        })
        self.assertEqual(report["status"],"RESUMED")
        self.assertTrue(report["execution_resumed"])
        self.assertFalse(report["automatic_redispatch"])

    def test_recovery_detects_interrupted_running_attempt_and_holds(self):
        self.c.begin_condition("C01")
        self.save_checkpoint("C01")
        attempts=AttemptRegistry(self.c)
        aid=attempts.create("C01","case-1",1,"agent",h(b"input"))
        attempts.mark_running(aid)
        report=RecoverySupervisor(self.store,None).inspect("campaign-test")
        self.assertEqual(report["status"],"HOLD_INCOMPLETE_ATTEMPT_REQUIRES_RECONCILIATION")
        self.assertEqual(report["attempts"][0]["attempt_id"],aid)
        startup=StartupService(self.store).recover_on_startup("campaign-test")
        self.assertEqual(startup["status"],"HOLD_INCOMPLETE_ATTEMPT_REQUIRES_RECONCILIATION")
        self.assertFalse(startup["execution_resumed"])

    def test_recovery_and_startup_fail_closed_inventory(self):
        self.c.begin_condition("C01")
        q=BoundedMissionScheduler(self.c)
        report=RecoverySupervisor(self.store,q).inspect("campaign-test")
        self.assertEqual(report["status"],"HOLD_MISSING_SEMANTIC_CHECKPOINT")
        startup=StartupService(self.store).recover_on_startup("campaign-test")
        self.assertEqual(startup["startup"],"RECOVERY_INVENTORY_COMPLETE")
        self.assertFalse(startup["automatic_redispatch"])

if __name__ == "__main__":
    unittest.main()
