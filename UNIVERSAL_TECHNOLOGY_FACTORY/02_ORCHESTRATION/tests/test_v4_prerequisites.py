import unittest
from pathlib import Path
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



class C05SeedWorkflowRecoveryContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repository_root = Path(__file__).resolve().parents[3]
        cls.workflow = (
            repository_root / ".github" / "workflows" / "c05-seed-execution.yml"
        ).read_text(encoding="utf-8")

    def test_checkout_uses_the_selected_branch_without_literal_escape(self):
        self.assertIn(
            "ref: ${{ github.head_ref || github.ref_name }}",
            self.workflow,
        )
        self.assertNotIn(
            r"ref: \${{ github.head_ref || github.ref_name }}",
            self.workflow,
        )

    def test_failure_recovery_runs_from_repository_root(self):
        marker = "- name: Persist recoverable C05 task state after any failed gate"
        self.assertIn(marker, self.workflow)
        recovery = self.workflow.split(marker, 1)[1].split(
            "\n      - name:", 1
        )[0]
        self.assertIn("working-directory: .", recovery)
        self.assertIn(
            "PYTHONPATH: UNIVERSAL_TECHNOLOGY_FACTORY/02_ORCHESTRATION",
            recovery,
        )
        self.assertIn(
            'root=Path("UNIVERSAL_TECHNOLOGY_FACTORY/02_ORCHESTRATION/state/UF-C05-C26-V4")',
            recovery,
        )
        self.assertIn(
            "git add UNIVERSAL_TECHNOLOGY_FACTORY/02_ORCHESTRATION/state/UF-C05-C26-V4/mission-events.jsonl",
            recovery,
        )
        self.assertNotIn(
            "../../../UNIVERSAL_TECHNOLOGY_FACTORY/02_ORCHESTRATION",
            recovery,
        )
        self.assertIn(
            "C05_RECOVERY_DEFERRED_NO_CHECKED_OUT_MISSION_STATE",
            recovery,
        )
        missing_state_guard = 'if [[ ! -f "$MISSION_STATE_ROOT/mission-events.jsonl" ]]; then'
        self.assertIn(missing_state_guard, recovery)
        self.assertLess(
            recovery.index(missing_state_guard),
            recovery.index("python - <<'PY'"),
        )

    def test_historical_artifact_revalidation_checks_out_its_exact_source_revision(self):
        self.assertIn(
            "name: Checkout exact historical C05 validator source for artifact revalidation",
            self.workflow,
        )
        self.assertIn("ref: ${{ env.RESUME_SOURCE_HEAD_SHA }}", self.workflow)
        self.assertIn("path: c05-history-source", self.workflow)
        self.assertIn("missions/training-alta-resolucion-20261123/s3/fixtures", self.workflow)
        self.assertIn(
            "C05_VALIDATION_PYTHONPATH: ${{ github.workspace }}/c05-history-source/missions/training-alta-resolucion-20261123/s3/src",
            self.workflow,
        )

    def test_training_program_binding_hashes_source_in_python_without_unexported_github_env_dependency(self):
        marker = "- name: Bind C05 source commit and immutable training program"
        binding = self.workflow.split(marker, 1)[1].split(
            "- name: Resolve immutable Python base image", 1
        )[0]
        self.assertIn('export PROGRAM_SHA256_EXPECTED="$PROGRAM_SHA"', binding)
        python_binding = binding.split("python - <<'PY'")[-1].split(
            "\n          PY", 1
        )[0]
        self.assertIn("hashlib.sha256(program_path.read_bytes()).hexdigest()", python_binding)
        self.assertIn('os.environ["PROGRAM_SHA256_EXPECTED"]', python_binding)
        self.assertNotIn('os.environ["C05_SOURCE_PROGRAM_SHA256"]', python_binding)

    def test_training_program_binding_reads_the_auxiliary_checkout_from_workspace_root(self):
        marker = "- name: Bind C05 source commit and immutable training program"
        self.assertIn(marker, self.workflow)
        binding = self.workflow.split(marker, 1)[1].split(
            "\\n      - name:", 1
        )[0]
        self.assertIn(
            'PROGRAM="$GITHUB_WORKSPACE/c05-source/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"',
            binding,
        )
        self.assertIn(
            'source_path=Path(os.environ["GITHUB_WORKSPACE"])/"c05-source"/"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"',
            binding,
        )
        self.assertNotIn(
            'Path("c05-source/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt")',
            binding,
        )

class V4WorkflowRetryArtifactContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repository_root = Path(__file__).resolve().parents[3]
        cls.workflow = (
            repository_root / ".github" / "workflows" / "uf-v4-mission-link.yml"
        ).read_text(encoding="utf-8")

    def test_each_retry_attempt_uses_a_unique_append_only_artifact_namespace(self):
        self.assertIn("V4_CONDITION_PACKETS_${GITHUB_RUN_ID}_A${GITHUB_RUN_ATTEMPT}", self.workflow)
        self.assertIn("V4_PREPARATION_DAGS_${GITHUB_RUN_ID}_A${GITHUB_RUN_ATTEMPT}", self.workflow)
        self.assertIn("V4_SOURCE_RECONCILIATION_${GITHUB_RUN_ID}_A${GITHUB_RUN_ATTEMPT}.json", self.workflow)
        self.assertIn("V4_PREREQUISITE_RECONCILIATION_${GITHUB_RUN_ID}_A${GITHUB_RUN_ATTEMPT}.json", self.workflow)
        self.assertIn("V4_LINK_INDEPENDENT_VALIDATION_${GITHUB_RUN_ID}_A${GITHUB_RUN_ATTEMPT}.json", self.workflow)

