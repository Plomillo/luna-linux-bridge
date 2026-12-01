import unittest
from reconcile_v4_prerequisites import validate_checkpoint_records, EXPECTED_C01_C03, EXPECTED_C04_EVIDENCE, EXPECTED_M1, EXPECTED_PROTOCOL_BLOB

class PrerequisiteReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.manifest={"mission_id":"LOUKSNA_METAGENTE_FIRST_20261123","authority":{"git_blob_sha":EXPECTED_PROTOCOL_BLOB}}
        self.counter={"counter":"4/26","passed":["C01","C02","C03","C04"],"evidence_commit":EXPECTED_C01_C03}
        self.checkpoints={
            "CP-C01":{"state":"PASS","evidence_commit":EXPECTED_C01_C03},
            "CP-C02":{"state":"PASS","evidence_commit":EXPECTED_C01_C03},
            "CP-C03":{"state":"PASS","evidence_commit":EXPECTED_C01_C03},
            "CP-C04-REOPEN":{"state":"REOPENED"},"CP-C04-REVALIDATION":{"state":"PASS"},
            "CP-C04-BLOCKED":{"state":"BLOCKED"},
            "CP-C04-DESIGNATION":{"state":"PASS","evidence_commit":EXPECTED_C04_EVIDENCE}}
        self.cp_files={
            "C01":{"state":"PASS","evidence_commit":EXPECTED_C01_C03},
            "C02":{"state":"PASS","evidence_commit":EXPECTED_C01_C03},
            "C03":{"state":"PASS","evidence_commit":EXPECTED_C01_C03},
            "C04-DESIGNATION":{"state":"PASS","evidence_commit":EXPECTED_C04_EVIDENCE,"m1_commit":EXPECTED_M1,
                "keeps":["CP-C04","CP-C04-REOPEN","CP-C04-REVALIDATION","CP-C04-BLOCKED"]}}
        self.ancestry={"C01":True,"C02":True,"C03":True,"C04_M0_TO_M1":True,
            "C04_M1_TO_TRAINING":True,"C04_DESIGNATION_EVIDENCE_TO_M1":True}
    def test_accepts_authoritative_four_checkpoint_chain(self):
        result=validate_checkpoint_records(self.manifest,self.counter,self.checkpoints,self.cp_files,self.ancestry)
        self.assertEqual([result[f"C{i:02d}"]["status"] for i in range(1,5)],["PASS"]*4)
    def test_rejects_unresolved_c04_designation(self):
        self.checkpoints["CP-C04-DESIGNATION"]["state"]="BLOCKED"
        with self.assertRaises(ValueError):
            validate_checkpoint_records(self.manifest,self.counter,self.checkpoints,self.cp_files,self.ancestry)
    def test_rejects_missing_c03_ancestry(self):
        self.ancestry["C03"]=False
        with self.assertRaises(ValueError):
            validate_checkpoint_records(self.manifest,self.counter,self.checkpoints,self.cp_files,self.ancestry)
    def test_rejects_counter_mismatch(self):
        self.counter["counter"]="5/26"
        with self.assertRaises(ValueError):
            validate_checkpoint_records(self.manifest,self.counter,self.checkpoints,self.cp_files,self.ancestry)
if __name__=="__main__": unittest.main()
