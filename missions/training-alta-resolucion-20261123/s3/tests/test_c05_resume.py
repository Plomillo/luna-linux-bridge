import unittest

from metagente_luna_s4.c05_resume import select_reusable_rows


class C05ResumeTests(unittest.TestCase):
    def setUp(self):
        self.plans=[{"CASE_ID":"MGL5-INF-0001","normal":{"capability_id":"a","arguments":{}},
            "negative":{"capability_id":"a","arguments":{},"control_metadata":{"expect":"x"}},
            "boundary":{"capability_id":"a","arguments":{},"control_metadata":{"expect":"y"}}}]
        self.row={"CASE_ID":"MGL5-INF-0001","execution_status":"PASS","contract_status":"PASS",
            "repetitions":[{"run_id":f"run-normal-{i:04d}","execution_status":"PASS"} for i in range(3)],
            "controls":[{"run_id":"run-control-0004","execution_status":"PASS"},{"run_id":"run-control-0005","execution_status":"PASS"}],
            "independent_validation":{"status":"PASS"},
            "contract_evaluation":{"normal_repetitions_pass":True,"controls_pass":True}}
        self.ledger=[self.row]+[{"CASE_ID":f"MGL5-INF-{i:04d}","execution_status":"NOT_RUN"} for i in range(2,1001)]
    def test_reuses_only_exact_plan_and_complete_pass(self):
        result=select_reusable_rows(self.plans,self.plans,self.ledger)
        self.assertEqual(set(result),{"MGL5-INF-0001"})
    def test_invalidates_changed_plan_without_reusing_historical_pass(self):
        changed=[dict(self.plans[0])]
        changed[0]["normal"]={"capability_id":"different","arguments":{}}
        result=select_reusable_rows(changed,self.plans,self.ledger)
        self.assertEqual(result,{})
    def test_quarantines_failed_or_partial_prior_execution_for_reexecution(self):
        self.ledger[0]["execution_status"]="FAIL"
        self.assertEqual(select_reusable_rows(self.plans,self.plans,self.ledger),{})

    def test_invalidates_pass_when_persisted_producer_source_differs_from_current(self):
        import copy
        import json
        import tempfile
        from pathlib import Path

        from metagente_luna_s4.c05_resume import current_module_sha256
        row=copy.deepcopy(self.row)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for index,run in enumerate(row["repetitions"]+row["controls"]):
                relative=f"MGL5-INF-0001/{run['run_id']}/oracle.json"
                path=root/relative
                path.parent.mkdir(parents=True,exist_ok=True)
                producer=current_module_sha256("metagente_luna_s3.d08_security_exec")
                oracle=current_module_sha256("metagente_luna_s3.d08_security_oracle")
                data={
                    "producer_module":"metagente_luna_s3.d08_security_exec",
                    "producer_source_sha256":("0"*64 if index==0 else producer),
                    "oracle_module":"metagente_luna_s3.d08_security_oracle",
                    "oracle_source_sha256":oracle,
                }
                raw=json.dumps(data,sort_keys=True).encode()
                path.write_bytes(raw)
                run["artifacts"]={"oracle":{"path":relative,"sha256":__import__("hashlib").sha256(raw).hexdigest()}}
            ledger=[row]+[{"CASE_ID":f"MGL5-INF-{i:04d}","execution_status":"NOT_RUN"} for i in range(2,1001)]
            self.assertEqual(select_reusable_rows(self.plans,self.plans,ledger,evidence_root=root),{})

    def test_historical_report_uses_validator_from_the_artifact_source_revision(self):
        import os
        import sys
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from metagente_luna_s4.c05_resume import _validate_with_historical_source

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "metagente_luna_s4"
            package.mkdir()
            for module in ("controls", "independent_validator"):
                (package / f"{module}.py").write_text("VERSION = 'historical'\n", encoding="utf-8")
            (package / "c05_validator.py").write_text(
                "def validate(rows, evidence_root=None):\n"
                "    return {'validator_revision': 'historical', 'rows': len(rows)}\n",
                encoding="utf-8",
            )
            with patch.dict(sys.modules), patch.dict(
                os.environ, {"C05_VALIDATION_PYTHONPATH": directory}
            ):
                result = _validate_with_historical_source([{"CASE_ID": "MGL5-INF-0001"}], root)
        self.assertEqual(result, {"validator_revision": "historical", "rows": 1})

    def test_invalidates_all_prior_cases_when_historical_validator_sources_drift(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as historical, tempfile.TemporaryDirectory() as current:
            historical_root = Path(historical) / "metagente_luna_s4"
            current_root = Path(current) / "metagente_luna_s4"
            historical_root.mkdir()
            current_root.mkdir()
            for module in ("controls", "independent_validator", "isolation"):
                (historical_root / f"{module}.py").write_text("VERSION = 'historical'\\n", encoding="utf-8")
                (current_root / f"{module}.py").write_text("VERSION = 'current'\\n", encoding="utf-8")
            with patch.dict(os.environ, {
                "C05_VALIDATION_PYTHONPATH": historical,
                "C05_SOURCE_PYTHONPATH": current,
            }):
                result = select_reusable_rows(self.plans, self.plans, self.ledger)
        self.assertEqual(result, {})

    def test_quarantines_missing_control_run_for_reexecution(self):
        self.ledger[0]["controls"]=self.ledger[0]["controls"][:1]
        self.assertEqual(select_reusable_rows(self.plans,self.plans,self.ledger),{})
if __name__=="__main__": unittest.main()
